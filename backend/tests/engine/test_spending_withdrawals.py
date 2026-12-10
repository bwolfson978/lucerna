"""The traditional withdrawal that funds spending counts toward a year's income."""

import pytest

from app.engine.irmaa import calculate_irmaa
from app.engine.optimizer import optimize
from app.engine.rules import rules_for
from app.engine.tax import calculate_federal_tax
from app.engine.types import (
    ConversionTaxSource,
    FilingStatus,
    HealthcareInput,
    PlanYear,
    ScenarioInput,
)

# Tests use one year's rules, so a new year's file does not move them
RULES = rules_for(2026)


def _gap_years(healthcare=None, spending=60_000, age=60, balance=800_000, **overrides):
    """Retired at 60 with no outside income until a pension at 65."""
    return ScenarioInput(
        age=age,
        filing_status=FilingStatus.MFJ,
        timeline=[
            PlanYear(year=2026 + t, gross_income=0 if age + t < 65 else 30_000)
            for t in range(90 - age + 1)
        ],
        traditional_ira_balance=balance,
        drawdown_start_age=age,
        default_drawdown=spending,
        healthcare=healthcare,
        **overrides,
    )


def test_year_detail_shows_where_spending_comes_from():
    """The withdrawal covers the $60,000 of spending and the tax on itself. Savings
    pay the tax a conversion adds, so the withdrawal is the same with or without one."""
    result = optimize(_gap_years())
    first = result.yearly_detail[0]
    assert first.income == 0
    assert first.spending == 60_000
    withdrawal = first.spending_from_traditional
    tax = calculate_federal_tax(RULES.federal, withdrawal, FilingStatus.MFJ)
    assert withdrawal - tax == pytest.approx(60_000, abs=0.01)
    assert first.total_tax - first.tax_paid_from_savings == pytest.approx(tax, abs=0.01)
    assert first.tax_paid_from_savings == pytest.approx(first.tax_cost, abs=0.01)
    assert first.spending_from_roth == 0


@pytest.mark.parametrize("source", list(ConversionTaxSource))
def test_conversion_is_taxed_on_top_of_the_withdrawal(source):
    """The conversion is the top slice of the year's income. Its tax comes out of
    savings, or the withdrawal grows to pay it: either way spending stays at $60,000."""
    result = optimize(_gap_years(balance=1_500_000, conversion_tax_source=source))
    first = result.yearly_detail[0]
    conversion = first.conversion
    assert conversion > 0
    fs = FilingStatus.MFJ
    withdrawal = first.spending_from_traditional
    expected = calculate_federal_tax(
        RULES.federal, withdrawal + conversion, fs
    ) - calculate_federal_tax(RULES.federal, withdrawal, fs)
    assert first.federal_tax_cost == pytest.approx(expected, abs=1)
    from_savings = first.tax_paid_from_savings
    assert from_savings == (
        pytest.approx(expected, abs=1) if source == ConversionTaxSource.SAVINGS else 0
    )
    assert withdrawal - (first.total_tax - from_savings) == pytest.approx(60_000, abs=0.01)


def test_the_accounts_fund_no_spending_before_withdrawals_begin():
    """Before the age withdrawals begin the accounts fund no spending, even with a
    spending figure and no income: the household lives on money outside them."""
    result = optimize(_gap_years().model_copy(update={"drawdown_start_age": 63}))
    for t, detail in enumerate(result.yearly_detail[:6]):
        if t < 3:
            assert detail.spending is None
            assert detail.spending_from_traditional == 0
            assert detail.spending_from_roth == 0
        else:
            assert detail.spending == 60_000
            assert detail.spending_from_traditional > 0


def test_aca_income_includes_the_withdrawal():
    result = optimize(_gap_years(healthcare=HealthcareInput(household_size=2)))
    first = result.aca_subsidy_impact[0]
    withdrawal = result.yearly_detail[0].spending_from_traditional
    assert withdrawal > 60_000
    assert first.magi_without_conversion == pytest.approx(withdrawal, abs=0.01)
    assert first.subsidy_without_conversion > 0


def test_irmaa_income_includes_the_withdrawal():
    # Spending large enough that the withdrawal alone crosses the first IRMAA tier
    result = optimize(_gap_years(spending=250_000, age=64, balance=3_000_000))
    projection = result.irmaa_projection_no_conversion
    assert projection is not None
    first = projection.yearly_detail[0]
    assert first.magi >= 250_000
    assert first.irmaa_annual_cost == calculate_irmaa(RULES.irmaa, first.magi, FilingStatus.MFJ)


def test_default_aca_years_skip_income_over_the_cliff():
    scenario = ScenarioInput(
        age=58,
        filing_status=FilingStatus.MFJ,
        timeline=[
            *(PlanYear(year=2026 + t, gross_income=140_000) for t in range(4)),
            *(PlanYear(year=2030 + t, gross_income=20_000) for t in range(29)),
        ],
        traditional_ira_balance=500_000,
        drawdown_start_age=62,
        default_drawdown=40_000,
        healthcare=HealthcareInput(household_size=2),
    )
    result = optimize(scenario)
    assert [d.year for d in result.aca_subsidy_impact] == [2030, 2031, 2032]
