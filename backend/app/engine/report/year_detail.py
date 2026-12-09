"""What each year of a finished schedule looks like: tax, ACA, Medicare surcharges and
the bracket fill, and what the conversions cost when they happen."""

from app.engine.aca import (
    calculate_aca_subsidy,
    federal_poverty_level,
)
from app.engine.cashflow import (
    Plan,
    YearFlow,
    plan_for,
)
from app.engine.irmaa import (
    IRMAA_LOOKBACK_YEARS,
    calculate_irmaa,
    irmaa_tier_index,
)
from app.engine.tax import analyze_bracket_fill
from app.engine.tax_cost import (
    combined_marginal_rate,
    federal_tax_on_conversion,
    state_tax_on_conversion,
)
from app.engine.types import (
    AcaSubsidyDetail,
    BracketFillResult,
    ScenarioInput,
    YearDetail,
)


def _subsidy_lost(plan: Plan, flow: YearFlow) -> tuple[float, float]:
    """ACA premium credit without and with the year's conversion, which is the top
    slice of the year's income."""
    hc = plan.scenario.healthcare
    if not flow.rule.aca or hc is None:
        return 0.0, 0.0
    without = calculate_aca_subsidy(
        flow.rule.tax.rules.aca, flow.base_income, hc.household_size, hc.monthly_slcsp_premium
    )
    return without, flow.subsidy


def _irmaa_added(plan: Plan, flow: YearFlow) -> float:
    """Medicare surcharge the year's conversion adds, two years on."""
    tax = flow.rule.tax
    if tax.medicare_people <= 0 or flow.conversion <= 0:
        return 0.0
    without = calculate_irmaa(
        tax.rules.irmaa,
        tax.agi(flow.base_income),
        plan.scenario.filing_status,
        tax.irmaa_scale,
        tax.medicare_people,
    )
    return max(0.0, flow.irmaa - without)


def value_and_cost_today(
    scenario: ScenarioInput, yearly_conversions: list[float]
) -> tuple[float, float]:
    """Value of a conversion schedule, plus what the conversions cost when they
    happen (tax, lost ACA subsidy, IRMAA), brought back to today the same way."""
    plan = plan_for(scenario)
    walked = plan.walk(yearly_conversions)
    upfront_cost = 0.0
    for flow in walked.timeline():
        if flow.conversion <= 0:
            continue
        tax = flow.rule.tax.total
        cost = flow.tax - tax(flow.base_income)
        without, with_conversion = _subsidy_lost(plan, flow)
        cost += max(0.0, without - with_conversion)
        upfront_cost += cost * plan.discount(flow.rule.index)
        upfront_cost += _irmaa_added(plan, flow) * plan.discount(
            flow.rule.index + IRMAA_LOOKBACK_YEARS
        )
    return walked.value, upfront_cost


def build_year_detail(
    scenario: ScenarioInput,
    conversions: list[float],
) -> tuple[list[YearDetail], list[list[BracketFillResult]], float, list[AcaSubsidyDetail] | None]:
    """Build per-year detail and bracket fill data for a given conversion schedule.

    The conversion is the top slice of what the year is taxed on: its tax, lost ACA
    subsidy and added IRMAA are measured on top of income, the RMD and the
    traditional withdrawal that funds the year's spending and tax.
    """
    plan = plan_for(scenario)
    hc = scenario.healthcare
    yearly_detail = []
    yearly_bracket_fill: list[list[BracketFillResult]] = []
    total_tax = 0.0
    aca_details: list[AcaSubsidyDetail] | None = [] if hc else None

    for flow in plan.walk(conversions).timeline():
        rule = flow.rule
        yt = rule.tax
        base, added = flow.base_income, flow.conversion

        fed_cost = federal_tax_on_conversion(base, added, scenario.filing_status, yt)
        state_cost = state_tax_on_conversion(
            base, added, yt.state, scenario.filing_status, scenario.custom_state_rate, yt
        )
        tax_cost = fed_cost + state_cost
        total_tax += tax_cost

        eff_rate = tax_cost / added if added > 0 else 0.0
        marginal = combined_marginal_rate(
            base,
            added,
            scenario.filing_status,
            state=yt.state,
            custom_state_rate=scenario.custom_state_rate,
            year=yt,
        )
        fed_marginal = yt.federal_bracket(base + added)

        irmaa_tier = 0
        if yt.medicare_people > 0:
            irmaa_tier = irmaa_tier_index(
                yt.rules.irmaa, yt.agi(base + added), scenario.filing_status, yt.irmaa_scale
            )

        detail: dict = {
            "year": rule.year,
            "income": rule.income,
            "rmd": round(flow.rmd, 2),
            "conversion": added,
            # After-tax spending the household funds this year (None while working),
            # and the withdrawals that pay for it and for the year's tax
            "spending": None if rule.budget is None else round(rule.budget, 2),
            "spending_from_traditional": round(flow.trad_draw, 2),
            "spending_from_roth": round(flow.spending_from_roth, 2),
            "spending_shortfall": round(flow.shortfall, 2),
            "early_withdrawal_penalty": round(flow.penalty, 2),
            # The year's whole income tax bill, and the conversion's part of it
            "total_tax": round(flow.tax, 2),
            "tax_cost": round(tax_cost, 2),
            "federal_tax_cost": round(fed_cost, 2),
            "state_tax_cost": round(state_cost, 2),
            "tax_paid_from_savings": round(flow.conversion_tax_from_savings, 2),
            "effective_rate": round(eff_rate, 4),
            # What the federal brackets apply to, conversion and withdrawals included
            "taxable_income": round(yt.taxable_income(base + added), 2),
            # Under the standard deduction the conversion is not taxed federally at all
            "marginal_bracket": "0%"
            if yt.under_standard_deduction(
                base + added, yt.rules.federal.standard_deduction[scenario.filing_status]
            )
            else f"{fed_marginal:.0%}",
            "state_marginal_rate": round(
                marginal - fed_marginal,
                4,
            ),
            "irmaa_cost": round(_irmaa_added(plan, flow), 2),
            "irmaa_tier": irmaa_tier,
        }

        if hc and rule.aca:
            subsidy_without, subsidy_with = _subsidy_lost(plan, flow)
            subsidy_lost = max(0.0, subsidy_without - subsidy_with)
            combined_cost_val = tax_cost + subsidy_lost
            combined_rate_val = combined_cost_val / added if added > 0 else 0.0
            fpl = federal_poverty_level(yt.rules.aca, hc.household_size)
            income_pct_fpl = ((base + added) / fpl) * 100
            # The conversion pushes income over 400% FPL and wipes out a subsidy
            # the household would otherwise get
            hits_cliff = income_pct_fpl > 400 and subsidy_without > 0

            detail["subsidy_lost"] = round(subsidy_lost, 2)
            detail["combined_cost"] = round(combined_cost_val, 2)
            detail["combined_rate"] = round(combined_rate_val, 4)

            aca_details.append(
                AcaSubsidyDetail(
                    year=rule.year,
                    magi_without_conversion=base,
                    magi_with_conversion=base + added,
                    subsidy_without_conversion=round(subsidy_without, 2),
                    subsidy_with_conversion=round(subsidy_with, 2),
                    subsidy_lost=round(subsidy_lost, 2),
                    federal_tax_cost=round(tax_cost, 2),
                    combined_cost=round(combined_cost_val, 2),
                    combined_marginal_rate=round(combined_rate_val, 4),
                    income_pct_fpl=round(income_pct_fpl, 1),
                    hits_cliff=hits_cliff,
                )
            )

        yearly_detail.append(YearDetail(**detail))
        yearly_bracket_fill.append(
            analyze_bracket_fill(yt.rules.federal, base, added, scenario.filing_status)
        )

    return yearly_detail, yearly_bracket_fill, total_tax, aca_details
