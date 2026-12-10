"""Tests for the ACA premium tax credit calculator and subsidy-aware optimization.

Tests cover:
1. FPL calculation for various household sizes
2. Applicable percentage interpolation across tiers
3. Subsidy calculation (basic cases, cliff, edge cases)
4. Subsidy loss from Roth conversions
5. Combined marginal rate (federal tax + subsidy loss)
6. Integration with the optimizer (subsidy-aware NPV)
"""

import numpy as np
import pytest

from app.engine.aca import (
    _applicable_percentage,
    calculate_aca_subsidy,
    calculate_subsidy_loss,
    federal_poverty_level,
    find_subsidy_cliff_income,
)
from app.engine.cashflow import calculate_npv
from app.engine.optimizer import optimize
from app.engine.rules import rules_for
from app.engine.types import (
    FilingStatus,
    HealthcareInput,
    OptimizationResult,
    PlanYear,
    ScenarioInput,
)

# Tests use one year's rules, so a new year's file does not move them
RULES = rules_for(2026)


# The year's figures, so these tests hold when a new year's rules arrive
FIRST = RULES.aca.poverty_line.first_person
EACH = RULES.aca.poverty_line.each_additional_person
BANDS = RULES.aca.applicable_percentages


class TestFederalPovertyLevel:
    def test_one_person(self):
        assert federal_poverty_level(RULES.aca, 1) == FIRST

    def test_each_added_person_adds_the_same(self):
        for size in range(1, 8):
            assert federal_poverty_level(RULES.aca, size) == FIRST + EACH * (size - 1)

    def test_an_empty_household_counts_as_one(self):
        assert federal_poverty_level(RULES.aca, 0) == FIRST


class TestApplicablePercentage:
    def test_below_100_fpl_returns_none(self):
        """Below 100% FPL is Medicaid range."""
        assert _applicable_percentage(RULES.aca, 50) is None

    def test_above_400_fpl_returns_none(self):
        """Above 400% FPL is the cliff: no subsidy."""
        assert _applicable_percentage(RULES.aca, 401) is None

    def test_each_band_starts_and_ends_at_its_percentages(self):
        for band in BANDS:
            low, high = band.from_percent_of_poverty, band.to_percent_of_poverty
            # A boundary belongs to the band below it, so step just inside
            assert _applicable_percentage(RULES.aca, low + 1e-9) == pytest.approx(band.start)
            assert _applicable_percentage(RULES.aca, high) == pytest.approx(band.end)

    def test_interpolates_within_a_band(self):
        band = BANDS[-2]
        middle = (band.from_percent_of_poverty + band.to_percent_of_poverty) / 2
        assert _applicable_percentage(RULES.aca, middle) == pytest.approx(
            (band.start + band.end) / 2
        )

    def test_the_table_covers_100_to_400(self):
        assert BANDS[0].from_percent_of_poverty == 100
        assert BANDS[-1].to_percent_of_poverty == 400
        assert _applicable_percentage(RULES.aca, 100) == pytest.approx(BANDS[0].start)

    # The IRS tables, as published: (income as % of the poverty line, percentage)
    @pytest.mark.parametrize(
        ("year", "points"),
        [
            # Rev. Proc. 2025-25, section .01
            (
                2026,
                [
                    (120, 0.0210),
                    (140, 0.0314 + (7 / 17) * 0.0105),
                    (175, 0.0419 + 0.5 * 0.0241),
                    (225, 0.0660 + 0.5 * 0.0184),
                    (275, 0.0844 + 0.5 * 0.0152),
                    (350, 0.0996),
                ],
            ),
            # Rev. Proc. 2026-26, section .01
            (
                2027,
                [
                    (120, 0.0215),
                    (140, 0.0323 + (7 / 17) * 0.0107),
                    (175, 0.0430 + 0.5 * 0.0248),
                    (225, 0.0678 + 0.5 * 0.0188),
                    (275, 0.0866 + 0.5 * 0.0156),
                    (350, 0.1022),
                ],
            ),
        ],
    )
    def test_matches_the_irs_table(self, year, points):
        aca = rules_for(year).aca
        for percent, expected in points:
            assert _applicable_percentage(aca, percent) == pytest.approx(expected)


class TestCalculateAcaSubsidy:
    def test_zero_income_no_subsidy(self):
        """Income of $0 is below 100% FPL — no subsidy."""
        subsidy = calculate_aca_subsidy(RULES.aca, 0, 1, 620)
        assert subsidy == 0.0

    def test_above_cliff_no_subsidy(self):
        """Income above 400% FPL: no subsidy."""
        cliff = find_subsidy_cliff_income(RULES.aca, 1)
        subsidy = calculate_aca_subsidy(RULES.aca, cliff + 1, 1, 620)
        assert subsidy == 0.0

    def test_low_income_gets_large_subsidy(self):
        """At 100% FPL the household pays the lowest percentage of its income."""
        subsidy = calculate_aca_subsidy(RULES.aca, FIRST, 1, 620)
        assert subsidy == pytest.approx(620 * 12 - FIRST * BANDS[0].start)

    def test_higher_income_smaller_subsidy(self):
        """Higher income should produce a smaller subsidy."""
        sub_low = calculate_aca_subsidy(RULES.aca, 20000, 1, 620)
        sub_high = calculate_aca_subsidy(RULES.aca, 40000, 1, 620)
        assert sub_low > sub_high

    def test_larger_household_higher_threshold(self):
        """Same income with larger household = more FPL room = bigger subsidy."""
        sub_single = calculate_aca_subsidy(RULES.aca, 40000, 1, 620)
        sub_family = calculate_aca_subsidy(RULES.aca, 40000, 4, 620)
        # Family FPL is higher, so same income is a lower % of FPL
        assert sub_family >= sub_single

    def test_subsidy_never_negative(self):
        """Even if expected contribution > SLCSP, subsidy should be 0, not negative."""
        # Very high income just below cliff with cheap plan
        subsidy = calculate_aca_subsidy(RULES.aca, 60000, 1, 200)
        assert subsidy >= 0


class TestSubsidyLoss:
    def test_no_conversion_no_loss(self):
        """Zero conversion should cause zero subsidy loss."""
        loss = calculate_subsidy_loss(RULES.aca, 30000, 0, 1, 620)
        assert loss == 0.0

    def test_conversion_reduces_subsidy(self):
        """A conversion that increases MAGI should reduce the subsidy."""
        loss = calculate_subsidy_loss(RULES.aca, 30000, 10000, 1, 620)
        assert loss > 0

    def test_conversion_pushing_over_cliff(self):
        """A conversion that pushes income above 400% FPL should cause maximum loss."""
        base = find_subsidy_cliff_income(RULES.aca, 1) - 7000
        loss = calculate_subsidy_loss(RULES.aca, base, 10000, 1, 620)
        # Loses the whole subsidy it had
        assert loss == pytest.approx(calculate_aca_subsidy(RULES.aca, base, 1, 620))

    def test_conversion_within_same_tier(self):
        """A small conversion within the same tier should cause proportional loss."""
        loss_small = calculate_subsidy_loss(RULES.aca, 30000, 1000, 1, 620)
        loss_large = calculate_subsidy_loss(RULES.aca, 30000, 5000, 1, 620)
        assert loss_large > loss_small


class TestSubsidyCliffIncome:
    def test_single_person(self):
        assert find_subsidy_cliff_income(RULES.aca, 1) == FIRST * 4

    def test_household_of_four(self):
        assert find_subsidy_cliff_income(RULES.aca, 4) == (FIRST + 3 * EACH) * 4


class TestOptimizerWithACA:
    """Integration tests: optimizer should account for ACA subsidy loss."""

    def _early_retiree_scenario(self, healthcare: HealthcareInput | None = None):
        """A 55-year-old early retiree on ACA marketplace."""
        return ScenarioInput(
            age=55,
            filing_status=FilingStatus.SINGLE,
            timeline=[
                PlanYear(year=2026, gross_income=25000),
                PlanYear(year=2027, gross_income=25000),
                PlanYear(year=2028, gross_income=25000),
            ],
            traditional_ira_balance=300000,
            roth_ira_balance=50000,
            drawdown_start_age=65,
            planning_horizon_age=90,
            annual_growth_rate=0.07,
            healthcare=healthcare,
        )

    def test_aca_aware_result_has_subsidy_fields(self):
        """When healthcare inputs are provided, result should include ACA data."""
        scenario = self._early_retiree_scenario(
            healthcare=HealthcareInput(household_size=1, monthly_slcsp_premium=620),
        )
        result = optimize(scenario)
        assert result.aca_subsidy_impact is not None
        assert result.total_subsidy_lost is not None
        assert result.subsidy_cliff_income is not None
        assert result.npv_without_aca is not None

    def test_no_healthcare_no_aca_fields(self):
        """Without healthcare inputs, ACA fields should be None."""
        scenario = self._early_retiree_scenario(healthcare=None)
        result = optimize(scenario)
        assert result.aca_subsidy_impact is None
        assert result.total_subsidy_lost is None

    def test_aca_aware_converts_less_than_tax_only(self):
        """With ACA subsidies at stake, optimizer should convert less.

        For a low-income early retiree on ACA, the subsidy loss makes
        large conversions less attractive, so the optimizer should be
        more conservative.
        """
        scenario_no_aca = self._early_retiree_scenario(healthcare=None)
        scenario_with_aca = self._early_retiree_scenario(
            healthcare=HealthcareInput(household_size=1, monthly_slcsp_premium=620),
        )

        result_no_aca = optimize(scenario_no_aca)
        result_with_aca = optimize(scenario_with_aca)

        # ACA-aware should convert equal or less (subsidy loss is an additional cost)
        assert (
            result_with_aca.total_conversion <= result_no_aca.total_conversion + 100
        )  # rounding tolerance

    def test_aca_subsidy_detail_per_year(self):
        """Each ACA coverage year should have a detailed subsidy breakdown."""
        scenario = self._early_retiree_scenario(
            healthcare=HealthcareInput(household_size=1, monthly_slcsp_premium=620),
        )
        result = optimize(scenario)
        assert len(result.aca_subsidy_impact) == 3  # 3 timeline years
        for detail in result.aca_subsidy_impact:
            assert detail.year in [2026, 2027, 2028]
            assert detail.magi_without_conversion >= 0
            assert detail.magi_with_conversion >= detail.magi_without_conversion

    def test_reasoning_trace_includes_aca(self):
        """Reasoning trace should include ACA impact when healthcare is provided."""
        scenario = self._early_retiree_scenario(
            healthcare=HealthcareInput(household_size=1, monthly_slcsp_premium=620),
        )
        result = optimize(scenario)
        assert result.reasoning_trace.aca_impact is not None
        assert result.reasoning_trace.aca_summary is not None
        assert result.reasoning_trace.aca_summary.explanation

    def test_sensitivity_notes_mention_aca(self):
        """Sensitivity notes should mention ACA when healthcare is provided."""
        scenario = self._early_retiree_scenario(
            healthcare=HealthcareInput(household_size=1, monthly_slcsp_premium=620),
        )
        result = optimize(scenario)
        aca_notes = [n for n in result.reasoning_trace.sensitivity_notes if "ACA" in n]
        assert len(aca_notes) > 0

    def test_aca_coverage_years_filter(self):
        """Only specified ACA coverage years should have subsidy impact."""
        scenario = self._early_retiree_scenario(
            healthcare=HealthcareInput(
                household_size=1,
                monthly_slcsp_premium=620,
                aca_coverage_years=[2026, 2027],  # Not 2028
            ),
        )
        result = optimize(scenario)
        aca_years = {d.year for d in result.aca_subsidy_impact}
        assert 2026 in aca_years
        assert 2027 in aca_years
        assert 2028 not in aca_years

    def test_employer_coverage_after_filter(self):
        """Years after employer coverage resumes should not have ACA impact."""
        scenario = self._early_retiree_scenario(
            healthcare=HealthcareInput(
                household_size=1,
                monthly_slcsp_premium=620,
                has_employer_coverage_after=2028,
            ),
        )
        result = optimize(scenario)
        aca_years = {d.year for d in result.aca_subsidy_impact}
        assert 2026 in aca_years
        assert 2027 in aca_years
        assert 2028 not in aca_years

    def test_npv_includes_aca_cost(self):
        """NPV with ACA should be different from NPV without ACA for same conversions."""
        scenario_with_aca = self._early_retiree_scenario(
            healthcare=HealthcareInput(household_size=1, monthly_slcsp_premium=620),
        )
        scenario_no_aca = self._early_retiree_scenario(healthcare=None)

        conversions = [30000.0, 30000.0, 0.0]
        none = [0.0, 0.0, 0.0]
        change_with = calculate_npv(scenario_with_aca, conversions) - calculate_npv(
            scenario_with_aca, none
        )
        change_without = calculate_npv(scenario_no_aca, conversions) - calculate_npv(
            scenario_no_aca, none
        )

        # The same conversions are worth less with coverage: the lost subsidy is a cost
        assert change_with < change_without
        # And the subsidy the household does receive counts as money it keeps
        assert calculate_npv(scenario_with_aca, none) > calculate_npv(scenario_no_aca, none)

    def test_mfj_household(self):
        """MFJ with household size 2 should work correctly."""
        scenario = ScenarioInput(
            age=55,
            filing_status=FilingStatus.MFJ,
            timeline=[
                PlanYear(year=2026, gross_income=50000),
                PlanYear(year=2027, gross_income=50000),
            ],
            traditional_ira_balance=400000,
            roth_ira_balance=50000,
            drawdown_start_age=65,
            planning_horizon_age=90,
            annual_growth_rate=0.07,
            healthcare=HealthcareInput(
                household_size=2,
                monthly_slcsp_premium=1100,  # ~$1100/month for a couple
            ),
        )
        result = optimize(scenario)
        assert isinstance(result, OptimizationResult)
        assert result.aca_subsidy_impact is not None
        assert result.subsidy_cliff_income == (FIRST + EACH) * 4

    def test_yearly_detail_includes_aca_fields(self):
        """Per-year detail should include subsidy_lost and combined_cost."""
        scenario = self._early_retiree_scenario(
            healthcare=HealthcareInput(household_size=1, monthly_slcsp_premium=620),
        )
        result = optimize(scenario)
        for detail in result.yearly_detail:
            # Years with ACA coverage should have subsidy fields
            if detail.conversion > 0:
                assert detail.subsidy_lost is not None
                assert detail.combined_cost is not None
                assert detail.combined_rate is not None


def test_vectorized_subsidy_matches_the_scalar_one():
    """Every band of the table, its edges, and both ends of eligibility."""
    from app.engine.aca import vectorized_aca_subsidy

    fpl = federal_poverty_level(RULES.aca, 2)
    percents = [50, 99.9, 100, 125, 150, 175, 200, 225, 250, 275, 300, 350, 400, 400.1, 500]
    magis = [fpl * p / 100 for p in percents]
    vectorized = vectorized_aca_subsidy(RULES.aca, np.array(magis), 2, 1500)
    scalar = [calculate_aca_subsidy(RULES.aca, m, 2, 1500) for m in magis]
    assert vectorized.tolist() == pytest.approx(scalar, abs=1e-9)
    assert scalar[0] == scalar[1] == scalar[-1] == scalar[-2] == 0.0
    assert all(s > 0 for s in scalar[2:-2])
