"""Spending before 59½: when it is reached and what the penalties come to."""

from app.engine.cashflow import (
    has_early_spending,
    walk,
)
from app.engine.early_withdrawal import (
    EARLY_WITHDRAWAL_PENALTY,
    age_59_half,
)
from app.engine.report.year_detail import (
    build_year_detail,
)
from app.engine.types import (
    EarlyWithdrawalSummary,
    ScenarioInput,
    YearDetail,
)

_MONTHS = (  # noqa: SIM905
    "January February March April May June July August September October November December"
).split()


def build_early_withdrawal_summary(
    scenario: ScenarioInput, yearly_detail: list[YearDetail], conversions: list[float]
) -> EarlyWithdrawalSummary | None:
    """When 59½ is reached and what spending before then pays in penalties, with and
    without the conversions, for the AI explanation layer."""
    if not has_early_spending(scenario):
        return None
    year, month = age_59_half(scenario)
    no_conversion, _, _, _ = build_year_detail(scenario, [0.0] * len(conversions))
    with_conv = sum(d.early_withdrawal_penalty for d in yearly_detail)
    without_conv = sum(d.early_withdrawal_penalty for d in no_conversion)
    free = [flow.roth_free for flow in walk(scenario, conversions).timeline()]
    reached = f"{_MONTHS[month - 1]} {year}" if scenario.birth_month else str(year)
    return EarlyWithdrawalSummary(
        **{
            "age_59_half_year": year,
            "age_59_half_month": month if scenario.birth_month else None,
            "penalty_rate": EARLY_WITHDRAWAL_PENALTY,
            "total_penalty_with_conversion": round(with_conv, 2),
            "total_penalty_no_conversion": round(without_conv, 2),
            "penalty_by_year": [
                {"year": d.year, "penalty": d.early_withdrawal_penalty}
                for d in yearly_detail
                if d.early_withdrawal_penalty > 0
            ],
            "penalty_free_roth_by_year": [
                {"year": scenario.timeline[t].year, "amount": round(amount, 2)}
                for t, amount in enumerate(free)
                if amount > 0
            ],
            "not_modeled": ["rule of 55", "72(t) substantially equal payments"],
            "explanation": (
                f"Withdrawals from retirement accounts before age 59½ (reached {reached}) "
                f"pay a {EARLY_WITHDRAWAL_PENALTY:.0%} additional tax. Conversions are not "
                "penalized. Before 59½ the analysis pays for spending with penalty-free Roth "
                "money first: the existing Roth balance, then conversions at least five years "
                "old. Early withdrawal penalties total "
                f"${with_conv:,.0f} with the conversion schedule and ${without_conv:,.0f} "
                "without conversions, in today's dollars, added up as paid."
            ),
        }
    )
