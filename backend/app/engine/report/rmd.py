"""Required minimum distributions with and without the conversions."""

from app.engine.cashflow import (
    walk,
)
from app.engine.rmd import rmd_start_age
from app.engine.types import (
    RmdProjection,
    RmdSummary,
    RmdYearDetail,
    ScenarioInput,
)


def build_rmd_projection(
    scenario: ScenarioInput,
    conversions: list[float],
) -> RmdProjection | None:
    """Project RMD amounts and taxes across the full plan (timeline + post-timeline)."""
    yearly_detail: list[RmdYearDetail] = []
    total_rmd_taxes = 0.0

    for flow in walk(scenario, conversions).flows:
        if flow.rmd <= 0:
            continue
        rule = flow.rule
        # The RMD plus anything withdrawn on top of it, taxed on top of income
        distribution = flow.rmd + flow.trad_draw
        tax = float(rule.tax.total(rule.income + distribution)) - rule.tax_on_income
        yearly_detail.append(
            RmdYearDetail(
                year=rule.year,
                age=rule.age,
                trad_balance_start=round(flow.trad_start, 2),
                rmd_amount=round(flow.rmd, 2),
                actual_distribution=round(distribution, 2),
                tax_on_distribution=round(tax, 2),
                effective_rate=round(tax / distribution, 4),
            )
        )
        total_rmd_taxes += tax

    if not yearly_detail:
        return None

    peak_detail = max(yearly_detail, key=lambda d: d.rmd_amount)

    return RmdProjection(
        rmd_start_age=rmd_start_age(scenario.age, scenario.timeline[0].year),
        rmd_start_year=yearly_detail[0].year,
        yearly_detail=yearly_detail,
        total_rmd_taxes=round(total_rmd_taxes, 2),
        peak_rmd_amount=peak_detail.rmd_amount,
        peak_rmd_year=peak_detail.year,
    )


def build_rmd_summary(
    with_conversion: RmdProjection | None,
    without_conversion: RmdProjection | None,
) -> RmdSummary | None:
    """Build a human-readable summary of RMD impact for the AI explanation layer."""
    if with_conversion is None and without_conversion is None:
        return None

    summary: dict = {}

    if without_conversion:
        summary["rmd_start_age"] = without_conversion.rmd_start_age
        summary["rmd_start_year"] = without_conversion.rmd_start_year
        summary["total_rmd_taxes_no_conversion"] = without_conversion.total_rmd_taxes
        summary["peak_rmd_no_conversion"] = without_conversion.peak_rmd_amount
        summary["peak_rmd_year_no_conversion"] = without_conversion.peak_rmd_year

    if with_conversion:
        summary["total_rmd_taxes_with_conversion"] = with_conversion.total_rmd_taxes
        summary["peak_rmd_with_conversion"] = with_conversion.peak_rmd_amount

    if with_conversion and without_conversion:
        tax_savings = without_conversion.total_rmd_taxes - with_conversion.total_rmd_taxes
        peak_reduction = without_conversion.peak_rmd_amount - with_conversion.peak_rmd_amount
        summary["rmd_tax_savings"] = round(tax_savings, 2)
        summary["peak_rmd_reduction"] = round(peak_reduction, 2)

        if tax_savings > 0:
            summary["explanation"] = (
                f"Converting now reduces your future Required Minimum Distributions. "
                f"Without conversion, RMDs starting at age {without_conversion.rmd_start_age} "
                f"would peak at ${without_conversion.peak_rmd_amount:,.0f}/year. "
                f"With the recommended conversions, peak RMDs drop to "
                f"${with_conversion.peak_rmd_amount:,.0f}/year, saving an estimated "
                f"${tax_savings:,.0f} in total RMD taxes over retirement."
            )
        else:
            summary["explanation"] = (
                f"RMDs will begin at age {without_conversion.rmd_start_age}. "
                f"The recommended conversion schedule already accounts for future "
                f"RMD obligations in the tax optimization."
            )
    elif without_conversion:
        summary["explanation"] = (
            f"Without any Roth conversions, Required Minimum Distributions starting "
            f"at age {without_conversion.rmd_start_age} will force taxable withdrawals "
            f"peaking at ${without_conversion.peak_rmd_amount:,.0f}/year."
        )

    return RmdSummary(**summary)
