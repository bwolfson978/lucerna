"""Unified conversion tax cost calculations.

Eliminates the duplicated pattern of computing
  tax(income + conversion) - tax(income)
that previously appeared in optimizer.py, dp.py, curve_strategy.py, trace.py,
and aca.py. All modules now call through this single module for conversion
cost calculations.
"""

__all__ = [
    "federal_tax_on_conversion",
    "state_tax_on_conversion",
    "total_conversion_cost",
    "combined_marginal_rate",
]


from dataclasses import replace

from app.engine.aca import calculate_subsidy_loss
from app.engine.types import FilingStatus, HealthcareInput
from app.engine.year_tax import YearTax

# Dollars added to measure a marginal state rate
MARGINAL_STEP = 100.0

# Every function takes ``year``: the timeline year's YearTax, with the year's rules,
# which taxes only the taxable part of Social Security and applies the 65+ deduction.


def federal_tax_on_conversion(
    base_income: float,
    conversion: float,
    filing_status: FilingStatus,
    year: YearTax,
) -> float:
    """Federal tax cost of converting `conversion` on top of `base_income`."""
    return year.federal(base_income + conversion) - year.federal(base_income)


def state_tax_on_conversion(
    base_income: float,
    conversion: float,
    state: str | None,
    filing_status: FilingStatus,
    custom_state_rate: float | None,
    year: YearTax,
) -> float:
    """State tax cost of a conversion. Returns 0 if no state is provided."""
    if not state:
        return 0.0
    year = replace(year, state=state, custom_state_rate=custom_state_rate)
    return year.state_tax(base_income + conversion) - year.state_tax(base_income)


def total_conversion_cost(
    base_income: float,
    conversion: float,
    filing_status: FilingStatus,
    state: str | None = None,
    custom_state_rate: float | None = None,
    healthcare: HealthcareInput | None = None,
    is_aca_year: bool = False,
    *,
    year: YearTax,
) -> float:
    """Total marginal cost of a Roth conversion (federal + state + ACA subsidy loss)."""
    cost = federal_tax_on_conversion(base_income, conversion, filing_status, year)
    cost += state_tax_on_conversion(
        base_income, conversion, state, filing_status, custom_state_rate, year
    )

    if healthcare and is_aca_year and conversion > 0:
        cost += calculate_subsidy_loss(
            year.rules.aca,
            base_income,
            conversion,
            healthcare.household_size,
            healthcare.monthly_slcsp_premium,
        )

    return cost


def combined_marginal_rate(
    base_income: float,
    conversion: float,
    filing_status: FilingStatus,
    state: str | None = None,
    custom_state_rate: float | None = None,
    *,
    year: YearTax,
) -> float:
    """Combined federal + state marginal rate at the given income + conversion level."""
    income = base_income + conversion
    rate = year.federal_bracket(income)
    if state:
        # Measured on the year's own state tax, so exempt income (Social
        # Security, IRA money in some states) adds nothing
        year = replace(year, state=state, custom_state_rate=custom_state_rate)
        step = MARGINAL_STEP
        rate += (year.state_tax(income + step) - year.state_tax(income)) / step
    return rate
