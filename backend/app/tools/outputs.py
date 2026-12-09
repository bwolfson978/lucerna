"""What the tools hand back: the text a model reads, the cards' data and the charts' data.

Each model here is written whole by the server, and its field order is the order of
the keys in the JSON a model reads (``tests/mcp/test_model_visible.py`` pins that text).
A field that the text leaves out when it has nothing to say is ``only_when_set``.
Amounts are whole dollars, so they are ``int``: a ``float`` field would write 1000 as
1000.0.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from app.engine.types import (
    AcaSummary,
    CostAndBenefit,
    CostOfConvertingMore,
    EarlyWithdrawalSummary,
    IrmaaSummary,
    OptimizationResult,
    RmdSummary,
    SummaryPoints,
    only_when_set,
)

# --------------------------------------------------------------------------
# The scenario as prepare_scenario describes it
# --------------------------------------------------------------------------


class TimelineYear(BaseModel):
    """One year of the projected income; ``note`` marks a year the user described."""

    year: int
    gross_income: float
    note: str | None = only_when_set()


class ScenarioDescription(BaseModel):
    """What a model needs about a scenario: the values to pass to the next tool call, the
    projected timeline, and what is still missing."""

    # The stateless scenario: only the values the user gave or the tools filled in
    scenario: dict[str, Any]
    timeline: list[TimelineYear]
    missing_required: list[str]
    why_birth_date: str | None = only_when_set()
    problems: list[str]
    ready_to_run: bool
    draft_hash: str


# --------------------------------------------------------------------------
# An analysis, as analyze_roth_conversions returns it and the result card shows it
# --------------------------------------------------------------------------


class ScheduleYear(BaseModel):
    """One year of the conversion schedule, today's dollars."""

    year: int
    income: int
    conversion: int
    # The same conversion in that year's own dollars, when inflation makes it differ
    conversion_in_that_years_dollars: int | None = only_when_set()
    tax_on_conversion: int
    taxable_income: int
    marginal_bracket: str
    rmd: int | None = only_when_set()
    spending_from_traditional: int | None = only_when_set()
    spending_from_roth: int | None = only_when_set()


class Balances(BaseModel):
    traditional: int
    roth: int


class Alternative(BaseModel):
    label: str
    total_conversion: int
    estimated_lifetime_tax_savings: int


class ResultReasoning(BaseModel):
    """The engine's reasoning trace, as a model reads it."""

    binding_constraint: str
    cost_of_converting_more: CostOfConvertingMore
    cost_and_benefit_of_conversions: CostAndBenefit
    summary_points: SummaryPoints
    sensitivity_notes: list[str]
    rmd_summary: RmdSummary | None = only_when_set()
    irmaa_summary: IrmaaSummary | None = only_when_set()
    aca_summary: AcaSummary | None = only_when_set()
    early_withdrawal_summary: EarlyWithdrawalSummary | None = only_when_set()


class Assumptions(BaseModel):
    """What the analysis assumed, in words a model can repeat."""

    amounts_in: str
    investment_return: float
    inflation: float
    planning_horizon_age: int
    # Yearly spending, or "4% rule" when the scenario gives none
    retirement_spending: float | str
    spending_is: str
    conversion_tax_paid_from: str
    savings_outside_the_accounts: str
    later_amounts_valued_today_at: str
    state: str
    retirement_state: str


class ResultSummary(BaseModel):
    """Everything a model needs to explain a result, without the chart data. The result
    card reads the same object."""

    result_id: str
    estimated_lifetime_tax_savings_todays_dollars: int
    total_conversion: int
    total_tax_on_conversions: int
    average_tax_rate_on_conversions: float
    years_with_conversions: int
    schedule_by_year: list[ScheduleYear]
    balances_at_retirement: Balances
    alternatives: list[Alternative]
    reasoning: ResultReasoning
    assumptions: Assumptions
    aca_total_subsidy_lost: int | None = only_when_set()


class Analysis(ResultSummary):
    """analyze_roth_conversions' result: the summary, the scenario to pass on, and the
    link to the full results on the website."""

    scenario: dict[str, Any]
    full_results_url: str


# --------------------------------------------------------------------------
# A what-if, as compare_roth_scenarios returns it and its card shows it
# --------------------------------------------------------------------------


class SavingsCompared(BaseModel):
    current: int
    what_if: int
    difference: int


class TaxBreakdown(BaseModel):
    """Savings split into what the conversions cost and what they avoid, today's dollars:
    savings = avoided_later - paid_now."""

    paid_now: int
    avoided_later: int


class TaxBreakdownCompared(BaseModel):
    current: TaxBreakdown
    what_if: TaxBreakdown


class AmountCompared(BaseModel):
    current: int
    what_if: int


class YearCompared(BaseModel):
    year: int
    current: int
    what_if: int


class Comparison(BaseModel):
    """The scenario and a what-if side by side, today's dollars."""

    label: str
    base_result_id: str
    variant_result_id: str
    estimated_lifetime_tax_savings: SavingsCompared
    tax_breakdown: TaxBreakdownCompared
    total_conversion: AmountCompared
    total_tax_on_conversions: AmountCompared
    conversions_by_year: list[YearCompared]
    what_if_reasoning: SummaryPoints


class WhatIf(Comparison):
    """compare_roth_scenarios' result: the comparison, the what-if as a scenario to adopt,
    and the link to its full results on the website."""

    what_if_scenario: dict[str, Any]
    what_if_full_results_url: str


# --------------------------------------------------------------------------
# Chart data the result card and results page draw (app/tools/views.py)
# --------------------------------------------------------------------------


class BracketFillYear(BaseModel):
    """One year's bar in the tax bracket chart, whole dollars."""

    year: int
    age: int
    # Income from outside the accounts (wages, pensions), without Social Security
    income: int
    # Required minimum distribution that year
    rmd: int
    # Traditional withdrawal that funds spending, beyond the required one
    withdrawal: int
    # The part of Social Security that is taxed at this year's income
    taxable_social_security: int
    conversion: int
    # Deductions at 65 and over on top of the standard one
    extra_deduction: int
    # All the tax the conversion adds that year, federal and state
    tax: int
    # What pays that tax: savings outside the retirement accounts, or the accounts
    tax_from: Literal["savings", "accounts"]


class TaxBracketLine(BaseModel):
    """A federal bracket in taxable income; ``max`` is None for the top bracket."""

    rate: float
    min: int
    max: int | None


class BracketFill(BaseModel):
    """The tax bracket chart at the optimal schedule."""

    years: list[BracketFillYear]
    brackets: list[TaxBracketLine]
    standard_deduction: int


class CurvePoint(BaseModel):
    """One total the card's slider can move to, with each year's parts of the chart that
    change with the amount converted."""

    # Total converted across all years
    total: int
    # Estimated lifetime tax savings in today's dollars, as the headline
    savings: int
    # Tax on the conversions
    tax: int
    # One per plan year
    conversions: list[int]
    rmds: list[int]
    withdrawals: list[int]
    taxable_social_security: list[int]
    extra_deductions: list[int]
    # Each year's tax on its conversion, federal and state, adding up to ``tax``
    taxes: list[int]


class ConversionCurve(BaseModel):
    points: list[CurvePoint]


class ResultView(BaseModel):
    """The chart data a result's View and the web app's results page draw."""

    bracket_fill: BracketFill
    curve: ConversionCurve | None = only_when_set()


class ResultDisplay(BaseModel):
    """What the shared result card shows for a result: its data (``card``) and its charts
    (``view``)."""

    card: ResultSummary
    view: ResultView


class BrowserResult(OptimizationResult):
    """A full engine result as the web app receives it (app/tools/views.py
    browser_result): the result, without the conversion curve, plus what the result card
    and results page show for it, so the web app doesn't rebuild that itself."""

    display: ResultDisplay
