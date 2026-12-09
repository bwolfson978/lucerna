"""The schedule compared with simpler ones: no conversions, and others the result lists."""

from app.engine.cashflow import (
    calculate_npv,
)
from app.engine.report.year_detail import build_year_detail
from app.engine.types import (
    ScenarioComparison,
    ScenarioInput,
)


def build_scenarios(
    scenario: ScenarioInput,
    final_conversions: list[float],
    total_tax: float,
    npv_at_optimal: float,
    npv_at_zero: float,
) -> list[ScenarioComparison]:
    """Build scenario comparisons (no conversion, optimal, full conversion)."""
    n_years = len(scenario.timeline)
    max_balance = scenario.traditional_ira_balance
    total_conversion = sum(final_conversions)
    timeline_years = [yi.year for yi in scenario.timeline]

    full_conversions = [max_balance] + [0.0] * (n_years - 1)
    npv_at_full = calculate_npv(scenario, full_conversions)

    # What the account can fund in year one, and the tax on it
    tax_full = build_year_detail(scenario, full_conversions)[2]

    return [
        ScenarioComparison(
            label="No conversion",
            conversion_amount=0,
            npv=npv_at_zero,
            tax_on_conversion=0,
            difference_from_optimal=npv_at_zero - npv_at_optimal,
            estimated_savings=0.0,
            yearly_conversions=[0.0] * n_years,
            years=timeline_years,
        ),
        ScenarioComparison(
            label="Highest estimated savings",
            conversion_amount=total_conversion,
            npv=npv_at_optimal,
            tax_on_conversion=total_tax,
            difference_from_optimal=0,
            estimated_savings=npv_at_optimal - npv_at_zero,
            yearly_conversions=list(final_conversions),
            years=timeline_years,
        ),
        ScenarioComparison(
            label="Full conversion (year 1)",
            conversion_amount=max_balance,
            npv=npv_at_full,
            tax_on_conversion=tax_full,
            difference_from_optimal=npv_at_full - npv_at_optimal,
            estimated_savings=npv_at_full - npv_at_zero,
            yearly_conversions=[max_balance] + [0.0] * (n_years - 1),
            years=timeline_years,
        ),
    ]


# Curve points within this fraction of the optimal total also try the optimal schedule,
# scaled to their total.
