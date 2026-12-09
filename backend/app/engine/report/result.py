"""The whole result for a schedule the search has chosen."""

from app.engine.aca import (
    find_subsidy_cliff_income,
)
from app.engine.cashflow import (
    calculate_npv,
    walk,
)
from app.engine.report.early_withdrawal import build_early_withdrawal_summary
from app.engine.report.irmaa import build_irmaa_projection, build_irmaa_summary, irmaa_watch
from app.engine.report.rmd import build_rmd_projection, build_rmd_summary
from app.engine.report.scenarios import build_scenarios
from app.engine.report.trace import generate_reasoning_trace
from app.engine.report.year_detail import (
    build_year_detail,
    value_and_cost_today,
)
from app.engine.retirement import post_timeline_start
from app.engine.rules import plan_rules
from app.engine.types import (
    ConversionCurvePoint,
    OptimizationResult,
    ScenarioInput,
    TimelineChartRow,
)


def build_result(
    original: ScenarioInput,
    scenario: ScenarioInput,
    final_conversions: list[float],
    conversion_curve: list[ConversionCurvePoint],
    unconstrained: tuple[list[float], float] | None,
) -> OptimizationResult:
    """The result for ``final_conversions``. ``scenario`` is ``original`` with its states
    resolved; ``unconstrained`` is the schedule and value without the person's limits, when
    they set limits and the schedule differs."""
    n_years = len(scenario.timeline)
    total_conversion = sum(final_conversions)

    npv_at_optimal, upfront_cost = value_and_cost_today(scenario, final_conversions)
    npv_at_zero = calculate_npv(scenario, [0.0] * n_years)

    yearly_detail, yearly_bracket_fill, total_tax, aca_details = build_year_detail(
        scenario,
        final_conversions,
    )

    flows = walk(scenario, final_conversions).flows
    timeline_chart = [
        TimelineChartRow(
            year=flow.rule.year,
            income=flow.rule.income,
            rmd=round(flow.rmd, 2),
            conversion=flow.conversion,
            bracket_boundaries=[b.bracket_max for b in yearly_bracket_fill[t]],
        )
        for t, flow in enumerate(flows[:n_years])
    ]

    # Balances when drawdowns begin ("at retirement"), or after the timeline if later
    drawdown_offset = scenario.drawdown_start_age - scenario.age
    if 0 < drawdown_offset < n_years:
        trad_balance = flows[drawdown_offset].trad_start
        roth_balance = flows[drawdown_offset].roth_start
    else:
        before_withdrawals = flows[max(n_years, post_timeline_start(scenario)) - 1]
        trad_balance = before_withdrawals.trad_end
        roth_balance = before_withdrawals.roth_end

    overall_eff_rate = total_tax / total_conversion if total_conversion > 0 else 0.0

    scenarios = build_scenarios(
        scenario,
        final_conversions,
        total_tax,
        npv_at_optimal,
        npv_at_zero,
    )

    reasoning = generate_reasoning_trace(
        scenario,
        final_conversions,
        yearly_bracket_fill,
        aca_details=aca_details,
        lifetime_savings=npv_at_optimal - npv_at_zero,
        conversion_cost_today=upfront_cost,
    )

    npv_without_aca = None
    total_subsidy_lost = None
    cliff_income = None
    if scenario.healthcare and aca_details:
        scenario_no_aca = scenario.model_copy(update={"healthcare": None})
        npv_without_aca = round(calculate_npv(scenario_no_aca, final_conversions), 2)
        total_subsidy_lost = round(sum(d.subsidy_lost for d in aca_details), 2)
        cliff_income = round(
            find_subsidy_cliff_income(plan_rules(scenario).aca, scenario.healthcare.household_size),
            2,
        )

    rmd_projection = build_rmd_projection(scenario, final_conversions)
    rmd_projection_no_conv = build_rmd_projection(scenario, [0.0] * n_years)

    reasoning.rmd_summary = build_rmd_summary(rmd_projection, rmd_projection_no_conv)

    irmaa_projection = build_irmaa_projection(scenario, final_conversions)
    irmaa_projection_no_conv = build_irmaa_projection(scenario, [0.0] * n_years)
    reasoning.irmaa_summary = build_irmaa_summary(
        plan_rules(scenario).irmaa,
        irmaa_projection,
        irmaa_projection_no_conv,
        irmaa_watch(scenario, final_conversions),
    )
    reasoning.early_withdrawal_summary = build_early_withdrawal_summary(
        scenario, yearly_detail, final_conversions
    )

    return OptimizationResult(
        yearly_conversions=final_conversions,
        total_conversion=total_conversion,
        total_tax_on_conversions=round(total_tax, 2),
        overall_effective_rate=round(overall_eff_rate, 4),
        estimated_lifetime_tax_savings=round(npv_at_optimal - npv_at_zero, 2),
        npv_at_optimal=round(npv_at_optimal, 2),
        npv_at_zero=round(npv_at_zero, 2),
        conversion_cost_today=round(upfront_cost, 2),
        yearly_detail=yearly_detail,
        yearly_bracket_fill=yearly_bracket_fill,
        scenarios=scenarios,
        reasoning_trace=reasoning,
        traditional_at_retirement=round(trad_balance, 2),
        roth_at_retirement=round(roth_balance, 2),
        timeline_chart=timeline_chart,
        conversion_curve=conversion_curve,
        unconstrained_npv=round(unconstrained[1], 2) if unconstrained else None,
        unconstrained_conversions=unconstrained[0] if unconstrained else None,
        aca_subsidy_impact=aca_details,
        total_subsidy_lost=total_subsidy_lost,
        subsidy_cliff_income=cliff_income,
        npv_without_aca=npv_without_aca,
        rmd_projection=rmd_projection,
        rmd_projection_no_conversion=rmd_projection_no_conv,
        irmaa_projection=irmaa_projection,
        irmaa_projection_no_conversion=irmaa_projection_no_conv,
        input=original,
    )
