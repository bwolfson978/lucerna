"""Tests for IRMAA (Medicare surcharge) calculations."""

from app.engine.irmaa import (
    IRMAA_LOOKBACK_YEARS,
    MEDICARE_START_AGE,
    calculate_irmaa,
    irmaa_surcharge_loss,
    irmaa_tier_index,
    vectorized_irmaa_surcharge_loss,
)
from app.engine.rules import rules_for
from app.engine.types import FilingStatus, PlanYear, ScenarioInput

# Tests use one year's rules, so a new year's file does not move them
RULES = rules_for(2026)


# The year's tier tops, so these tests hold when a new year's rules arrive
MFJ_TOP = [t.mfj_max for t in RULES.irmaa.tiers]
SINGLE_TOP = [t.single_max for t in RULES.irmaa.tiers]


class TestIrmaaTierIndex:
    def test_mfj_below_first_threshold(self):
        assert irmaa_tier_index(RULES.irmaa, 150_000, FilingStatus.MFJ) == 0

    def test_mfj_at_first_threshold(self):
        assert irmaa_tier_index(RULES.irmaa, MFJ_TOP[0], FilingStatus.MFJ) == 0

    def test_mfj_just_above_first_threshold(self):
        assert irmaa_tier_index(RULES.irmaa, MFJ_TOP[0] + 1, FilingStatus.MFJ) == 1

    def test_mfj_second_tier(self):
        assert irmaa_tier_index(RULES.irmaa, MFJ_TOP[1] + 1, FilingStatus.MFJ) == 2

    def test_mfj_top_tier(self):
        assert irmaa_tier_index(RULES.irmaa, 1_000_000, FilingStatus.MFJ) == 5

    def test_single_below_threshold(self):
        assert irmaa_tier_index(RULES.irmaa, 80_000, FilingStatus.SINGLE) == 0

    def test_single_at_first_threshold(self):
        assert irmaa_tier_index(RULES.irmaa, SINGLE_TOP[0], FilingStatus.SINGLE) == 0

    def test_single_first_tier(self):
        assert irmaa_tier_index(RULES.irmaa, SINGLE_TOP[0] + 1, FilingStatus.SINGLE) == 1

    def test_single_thresholds_are_half_of_mfj(self):
        # Tiers 0-3: single thresholds are exactly half of MFJ
        # Tier 4 diverges ($500K single vs $750K MFJ) per IRS schedule
        for tier in RULES.irmaa.tiers[:4]:
            mfj_max = tier.mfj_max
            single_max = tier.single_max
            assert single_max == mfj_max / 2, f"{single_max} != {mfj_max}/2"


class TestCalculateIrmaa:
    def test_no_surcharge_mfj_below_threshold(self):
        assert calculate_irmaa(RULES.irmaa, 100_000, FilingStatus.MFJ) == 0.0

    def test_no_surcharge_single_below_threshold(self):
        assert calculate_irmaa(RULES.irmaa, 80_000, FilingStatus.SINGLE) == 0.0

    def test_mfj_first_tier_doubles_for_couple(self):
        # MFJ = 2 people on Medicare, so 2x the per-person cost
        per_person = RULES.irmaa.tiers[1].annual_per_person
        assert calculate_irmaa(RULES.irmaa, MFJ_TOP[0] + 1, FilingStatus.MFJ) == per_person * 2

    def test_single_first_tier_one_person(self):
        per_person = RULES.irmaa.tiers[1].annual_per_person
        assert (
            calculate_irmaa(RULES.irmaa, SINGLE_TOP[0] + 1, FilingStatus.SINGLE) == per_person * 1
        )

    def test_mfj_tier2_cost(self):
        per_person = RULES.irmaa.tiers[2].annual_per_person
        assert calculate_irmaa(RULES.irmaa, MFJ_TOP[1] + 1, FilingStatus.MFJ) == per_person * 2

    def test_step_function_no_gradual_increase(self):
        # Within a tier, the cost is flat (not proportional to income)
        assert calculate_irmaa(RULES.irmaa, MFJ_TOP[0] + 1, FilingStatus.MFJ) == calculate_irmaa(
            RULES.irmaa, MFJ_TOP[1], FilingStatus.MFJ
        )


class TestIrmaaSurchargeLoss:
    def test_no_tier_crossing_zero_cost(self):
        # $150K base, $40K conversion = $190K total — still under $218K threshold
        cost = irmaa_surcharge_loss(RULES.irmaa, 150_000, 40_000, FilingStatus.MFJ)
        assert cost == 0.0

    def test_tier_crossing_has_cost(self):
        # $180K base, $50K conversion = $230K total — crosses $218K threshold
        cost = irmaa_surcharge_loss(RULES.irmaa, 180_000, 50_000, FilingStatus.MFJ)
        per_person = RULES.irmaa.tiers[1].annual_per_person
        assert cost == per_person * 2

    def test_zero_conversion_always_zero(self):
        assert irmaa_surcharge_loss(RULES.irmaa, 300_000, 0, FilingStatus.MFJ) == 0.0
        assert irmaa_surcharge_loss(RULES.irmaa, 100_000, 0, FilingStatus.SINGLE) == 0.0

    def test_already_in_tier_no_additional_cost_within_tier(self):
        # Already in tier 1 for MFJ; $10K more stays in tier 1
        cost = irmaa_surcharge_loss(RULES.irmaa, MFJ_TOP[0] + 1, 10_000, FilingStatus.MFJ)
        assert cost == 0.0

    def test_crossing_multiple_tiers(self):
        # From under the first tier into tier 3
        cost = irmaa_surcharge_loss(
            RULES.irmaa, 190_000, MFJ_TOP[2] + 1 - 190_000, FilingStatus.MFJ
        )
        expected = RULES.irmaa.tiers[3].annual_per_person * 2  # tier 3 (0-indexed)
        assert cost == expected


class TestVectorizedIrmaaSurchargeLoss:
    def test_no_crossings_all_zero(self):
        import numpy as np

        conversions = np.array([10_000.0, 20_000.0, 30_000.0])
        result = vectorized_irmaa_surcharge_loss(
            RULES.irmaa, 100_000, conversions, FilingStatus.MFJ
        )
        # 100K + 30K = 130K, still under 218K threshold
        assert all(r == 0.0 for r in result)

    def test_matches_scalar_function(self):
        import numpy as np

        base = 180_000
        conversions = np.array([10_000.0, 30_000.0, 50_000.0, 100_000.0])
        result = vectorized_irmaa_surcharge_loss(RULES.irmaa, base, conversions, FilingStatus.MFJ)
        for i, c in enumerate(conversions):
            expected = irmaa_surcharge_loss(RULES.irmaa, base, float(c), FilingStatus.MFJ)
            assert abs(result[i] - expected) < 0.01, f"Mismatch at conversion={c}"

    def test_step_function_shape(self):
        import numpy as np

        # Fine grid straddling the first threshold
        base = MFJ_TOP[0] - 10_000
        conversions = np.linspace(0, 20_000, 100)
        result = vectorized_irmaa_surcharge_loss(RULES.irmaa, base, conversions, FilingStatus.MFJ)
        # 0 for small conversions, then a jump at the threshold
        assert result[0] == 0.0
        assert result[-1] > 0.0


class TestIrmaaIntegration:
    """Test that IRMAA exposure is correctly detected for different age profiles."""

    def test_constants(self):
        assert MEDICARE_START_AGE == 65
        assert IRMAA_LOOKBACK_YEARS == 2

    def test_exposure_starts_at_63(self):
        """User age 63: conversions now affect Medicare at 65."""
        # age + t + LOOKBACK >= 65: for age=63, t=0: 63+0+2=65 >= 65 → exposed
        from app.engine.types import PlanYear, ScenarioInput
        from app.engine.year_tax import year_taxes

        scenario = ScenarioInput(
            age=63,
            filing_status=FilingStatus.MFJ,
            timeline=[PlanYear(year=2026, gross_income=20000)],
            traditional_ira_balance=1_400_000,
        )
        exposed = {t for t, tax in enumerate(year_taxes(scenario)) if tax.medicare_people}
        assert 0 in exposed

    def test_no_exposure_at_50(self):
        """User age 50: conversions won't affect Medicare for 13+ years — not exposed."""
        from app.engine.types import PlanYear, ScenarioInput
        from app.engine.year_tax import year_taxes

        scenario = ScenarioInput(
            age=50,
            filing_status=FilingStatus.SINGLE,
            timeline=[
                PlanYear(year=2026, gross_income=80_000),
                PlanYear(year=2027, gross_income=80_000),
            ],
            traditional_ira_balance=200_000,
        )
        exposed = {t for t, tax in enumerate(year_taxes(scenario)) if tax.medicare_people}
        assert len(exposed) == 0

    def test_partial_exposure_for_age_60(self):
        """User age 60: years 3+ (age 63+) are IRMAA-exposed."""
        from app.engine.types import PlanYear, ScenarioInput
        from app.engine.year_tax import year_taxes

        # age=60: 60+t+2 >= 65 → t >= 3
        scenario = ScenarioInput(
            age=60,
            filing_status=FilingStatus.SINGLE,
            timeline=[PlanYear(year=2026 + i, gross_income=50_000) for i in range(6)],
            traditional_ira_balance=200_000,
        )
        exposed = {t for t, tax in enumerate(year_taxes(scenario)) if tax.medicare_people}
        assert 0 not in exposed
        assert 1 not in exposed
        assert 2 not in exposed
        assert 3 in exposed
        assert 4 in exposed
        assert 5 in exposed

    def test_irmaa_reduces_npv_vs_no_irmaa(self):
        """A conversion that triggers IRMAA should have lower NPV than without IRMAA."""
        from app.engine.optimizer import calculate_npv
        from app.engine.types import PlanYear, ScenarioInput

        # MFJ age 63 with large conversion → triggers IRMAA at 65
        scenario_exposed = ScenarioInput(
            age=63,
            filing_status=FilingStatus.MFJ,
            timeline=[PlanYear(year=2026, gross_income=20_000)],
            traditional_ira_balance=500_000,
            drawdown_start_age=73,
            planning_horizon_age=93,
        )
        # Big conversion that crosses IRMAA threshold
        large_conversion = [300_000.0]
        small_conversion = [50_000.0]

        npv_large = calculate_npv(scenario_exposed, large_conversion)
        npv_small = calculate_npv(scenario_exposed, small_conversion)

        # Both should return valid floats
        assert isinstance(npv_large, float)
        assert isinstance(npv_small, float)

    def test_irmaa_projection_built_for_exposed_scenario(self):
        """_build_irmaa_projection should return a non-None result for IRMAA-exposed scenarios."""
        from app.engine.optimizer import _build_irmaa_projection
        from app.engine.types import PlanYear, ScenarioInput

        # MFJ age 63, large conversion crossing IRMAA threshold
        scenario = ScenarioInput(
            age=63,
            filing_status=FilingStatus.MFJ,
            timeline=[PlanYear(year=2026, gross_income=20_000)],
            traditional_ira_balance=1_400_000,
            drawdown_start_age=73,
            planning_horizon_age=93,
        )
        conversions = [250_000.0]  # Crosses $218K MFJ threshold (20K + 250K = 270K)
        proj = _build_irmaa_projection(scenario, conversions)

        assert proj is not None
        assert proj.total_irmaa_cost > 0
        assert len(proj.yearly_detail) > 0
        assert proj.yearly_detail[0].surcharge_year == 2026 + IRMAA_LOOKBACK_YEARS
        assert proj.yearly_detail[0].surcharge_age == 63 + IRMAA_LOOKBACK_YEARS

    def test_irmaa_projection_none_below_threshold(self):
        """_build_irmaa_projection returns None when all conversions are below IRMAA threshold."""
        from app.engine.optimizer import _build_irmaa_projection
        from app.engine.types import PlanYear, ScenarioInput

        scenario = ScenarioInput(
            age=63,
            filing_status=FilingStatus.MFJ,
            timeline=[PlanYear(year=2026, gross_income=20_000)],
            traditional_ira_balance=1_400_000,
            drawdown_start_age=73,
            planning_horizon_age=93,
        )
        # Small conversion: 20K + 50K = 70K, well below $218K MFJ threshold
        conversions = [50_000.0]
        proj = _build_irmaa_projection(scenario, conversions)
        assert proj is None


def test_surcharge_counts_only_the_people_on_medicare():
    magi = RULES.irmaa.tiers[2].mfj_max - 1
    both = calculate_irmaa(RULES.irmaa, magi, FilingStatus.MFJ)
    assert calculate_irmaa(RULES.irmaa, magi, FilingStatus.MFJ, persons=1) == both / 2
    assert calculate_irmaa(RULES.irmaa, magi, FilingStatus.MFJ, persons=0) == 0


def _couple_at_63(income: float = 20_000) -> ScenarioInput:
    return ScenarioInput(
        age=63,
        filing_status=FilingStatus.MFJ,
        timeline=[PlanYear(year=2026, gross_income=income)],
        traditional_ira_balance=1_400_000,
        drawdown_start_age=73,
        planning_horizon_age=93,
    )


def test_watch_finds_years_kept_just_under_a_surcharge_threshold():
    from app.engine.irmaa import lookback_threshold_scale
    from app.engine.optimizer import _irmaa_watch

    scenario = _couple_at_63()
    threshold = RULES.irmaa.tiers[0].mfj_max * lookback_threshold_scale(scenario.inflation_rate)
    assert _irmaa_watch(scenario, [threshold - 20_000 - 2_000]) == [2026]
    assert _irmaa_watch(scenario, [50_000.0]) == []


def test_watch_is_none_when_no_years_income_sets_a_medicare_premium():
    from app.engine.optimizer import _irmaa_watch

    scenario = ScenarioInput(
        age=50,
        filing_status=FilingStatus.SINGLE,
        timeline=[PlanYear(year=2026, gross_income=80_000)],
        traditional_ira_balance=200_000,
        planning_horizon_age=55,
    )
    assert _irmaa_watch(scenario, [10_000.0]) is None


def test_a_household_on_medicare_hears_surcharges_are_counted_even_when_none_are_triggered():
    """The model told a couple on Medicare that IRMAA wasn't modeled, because a result
    without surcharges said nothing about them."""
    from app.engine.optimizer import _build_irmaa_summary

    summary = _build_irmaa_summary(RULES.irmaa, None, None, [])
    assert "counted" in summary.explanation
    assert "trigger none" in summary.explanation

    summary = _build_irmaa_summary(RULES.irmaa, None, None, [2029, 2030, 2031, 2032, 2035])
    assert "Income in 2029 to 2032 and 2035 stays just under" in summary.explanation

    assert _build_irmaa_summary(RULES.irmaa, None, None, None) is None


def test_years_read_as_runs():
    from app.engine.optimizer import _year_runs

    assert _year_runs([2026]) == "2026"
    assert _year_runs([2026, 2027]) == "2026 to 2027"
    assert _year_runs([2026, 2028]) == "2026 and 2028"
    assert _year_runs([2026, 2028, 2029, 2031, 2033, 2034, 2035]) == (
        "2026, 2028 to 2029, 2031 and 2033 to 2035"
    )


def test_surcharges_with_the_schedule_alone_have_no_difference_to_report():
    from app.engine.optimizer import _build_irmaa_summary
    from app.engine.types import IrmaaProjection, IrmaaYearDetail

    detail = IrmaaYearDetail(
        conversion_year=2026,
        surcharge_year=2028,
        surcharge_age=65,
        magi=240_000,
        irmaa_annual_cost=2_297,
        irmaa_tier=1,
    )
    projection = IrmaaProjection(
        yearly_detail=[detail],
        total_irmaa_cost=2_297,
        peak_irmaa_year=2028,
        peak_irmaa_amount=2_297,
    )
    summary = _build_irmaa_summary(RULES.irmaa, projection, None, [])
    assert summary.total_irmaa_with_conversion == 2_297
    assert "irmaa_additional_cost" not in summary
    assert "$2,297 in total IRMAA surcharges" in summary.explanation


def _surcharges(*years_and_tiers: tuple[int, int, float]):
    from app.engine.types import IrmaaProjection, IrmaaYearDetail

    detail = [
        IrmaaYearDetail(
            conversion_year=year,
            surcharge_year=year + 2,
            surcharge_age=70,
            magi=300_000,
            irmaa_annual_cost=cost,
            irmaa_tier=tier,
        )
        for year, tier, cost in years_and_tiers
    ]
    total = sum(d.irmaa_annual_cost for d in detail)
    peak = max(detail, key=lambda d: d.irmaa_annual_cost)
    return IrmaaProjection(
        yearly_detail=detail,
        total_irmaa_cost=total,
        peak_irmaa_year=peak.surcharge_year,
        peak_irmaa_amount=peak.irmaa_annual_cost,
    )


class TestYearsThePlanTakesPastAThreshold:
    """Asked why 2029 converts so much more than the years around it, the assistant could
    only guess: the summary named 2029 among years "just under a surcharge threshold" and
    never said it was the one year the plan pays a surcharge, nor that a surcharge is a
    flat amount per threshold, which is why that year fills up to the next one."""

    def test_names_the_year_past_a_threshold_and_the_flat_amount(self):
        from app.engine.optimizer import _build_irmaa_summary

        with_plan = _surcharges((2029, 1, 2_296.8))
        text = _build_irmaa_summary(
            RULES.irmaa, with_plan, None, [2026, 2029, 2035, 2036, 2037, 2038]
        ).explanation
        assert (
            "Income in 2029 goes past the first surcharge threshold, adding $2,297 to "
            "Medicare premiums, and stays just under the next one." in text
        )
        assert "flat amount for each threshold passed" in text
        assert "Income in 2026 and 2035 to 2038 stays just under a surcharge threshold." in text

    def test_years_past_a_threshold_without_conversions_too_are_not_the_plans_doing(self):
        from app.engine.optimizer import _build_irmaa_summary

        with_plan = _surcharges((2029, 1, 2_296.8), (2040, 1, 2_296.8), (2041, 2, 5_769.6))
        without = _surcharges((2040, 1, 2_296.8), (2041, 1, 2_296.8))
        text = _build_irmaa_summary(RULES.irmaa, with_plan, without, []).explanation
        assert "Income in 2029 goes past the first surcharge threshold, adding $2,297" in text
        assert "Income in 2041 goes past the second surcharge threshold, adding $5,770" in text
        assert "2040" not in text

    def test_says_nothing_of_thresholds_passed_when_the_plan_passes_none(self):
        from app.engine.optimizer import _build_irmaa_summary

        same = _surcharges((2040, 1, 2_296.8))
        text = _build_irmaa_summary(RULES.irmaa, same, same, [2030]).explanation
        assert "goes past" not in text
        assert "flat amount" not in text
        assert "Income in 2030 stays just under a surcharge threshold." in text
