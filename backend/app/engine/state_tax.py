"""State income tax calculations, with each state's rules in ``app.engine.rules``.

Source: Tax Foundation, State Individual Income Tax Rates and Brackets,
verified against official state department of revenue publications.
"""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.engine.constants import NUMERIC_INFINITY
from app.engine.rules import RULES, Bracket, RetirementIncome, StateRules
from app.engine.types import FilingStatus

__all__ = [
    "resolve_state_for_year",
    "calculate_state_tax",
    "get_state_marginal_rate",
    "vectorized_state_tax",
    "retirement_rule",
    "retirement_exclusion",
]

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


def _get_state_data(state: str) -> StateRules | None:
    """The state's rules, or None if it has no entry."""
    return RULES.states.get(state)


def state_name(state: str) -> str:
    """The state's full name, or the code itself when it has no entry."""
    data = _get_state_data(state)
    return data.name if data else state


def _load_indexing() -> dict[str, dict]:
    """Which states index their brackets and deduction (data/state_inflation_indexing.json)."""
    with open(_DATA_DIR / "state_inflation_indexing.json") as f:
        return json.load(f)["states"]


_INDEXING = _load_indexing()


def _indexed(state: str, part: str) -> bool:
    """Whether the state adjusts ``part`` ("brackets" or "deduction") for inflation.
    Unknown counts as not indexed."""
    return bool(_INDEXING.get(state, {}).get(part))


def _get_deduction(state: str, filing_status: FilingStatus, fixed_scale: float = 1.0) -> float:
    """Get the standard deduction for a state, in today's dollars.

    A deduction fixed in law is worth ``fixed_scale`` of its face value
    (see ``app.engine.inflation``).
    """
    state_data = _get_state_data(state)
    deductions = state_data.standard_deduction if state_data else None
    if deductions is None or filing_status not in deductions:
        return _get_federal_deduction(filing_status)
    deduction = deductions[filing_status]
    return deduction if _indexed(state, "deduction") else deduction * fixed_scale


def _get_federal_deduction(filing_status: FilingStatus) -> float:
    """Get the federal standard deduction from loaded data."""
    return RULES.federal.standard_deduction[filing_status]


def _get_brackets(
    state: str, filing_status: FilingStatus, fixed_scale: float = 1.0
) -> list[Bracket] | None:
    """Get the bracket list for a state and filing status, in today's dollars.

    Thresholds fixed in law are worth ``fixed_scale`` of their face value.
    """
    state_data = _get_state_data(state)
    if not state_data or not state_data.has_income_tax or not state_data.brackets:
        return None
    bracket_list = state_data.brackets[filing_status]
    if fixed_scale == 1.0 or _indexed(state, "brackets"):
        return bracket_list
    return _scaled_brackets(state, filing_status, fixed_scale)


@lru_cache(maxsize=4096)
def _scaled_brackets(state: str, filing_status: FilingStatus, fixed_scale: float) -> list[Bracket]:
    """A state's bracket thresholds multiplied by ``fixed_scale``."""
    return [
        Bracket(min=b.min * fixed_scale, max=b.max * fixed_scale, rate=b.rate)
        for b in RULES.states[state].brackets[filing_status]
    ]


# ==============================================
# Core Functions
# ==============================================


def resolve_state_for_year(
    year_state: str | None,
    scenario_state: str | None,
) -> str | None:
    """Resolve the effective state for a given year.

    Priority: year-level override > scenario default > None.
    """
    return year_state if year_state is not None else scenario_state


def calculate_state_tax(
    gross_income: float,
    state: str,
    filing_status: FilingStatus = FilingStatus.SINGLE,
    custom_rate: float | None = None,
    fixed_scale: float = 1.0,
) -> float:
    """Calculate state income tax using progressive brackets.

    For "custom" state, applies a flat rate to income above the federal
    standard deduction. Returns 0.0 for None or unknown states.
    ``fixed_scale`` shrinks thresholds the state doesn't index for inflation
    (see ``app.engine.inflation``).
    """
    if not state or state == "none":
        return 0.0

    if state == "custom":
        if custom_rate is None or custom_rate <= 0:
            return 0.0
        deduction = _get_federal_deduction(filing_status)
        taxable = max(0.0, gross_income - deduction)
        return taxable * custom_rate

    brackets = _get_brackets(state, filing_status, fixed_scale)
    if brackets is None:
        return 0.0

    deduction = _get_deduction(state, filing_status, fixed_scale)
    taxable_income = max(0.0, gross_income - deduction)

    tax = 0.0
    for bracket in brackets:
        if taxable_income <= bracket.min:
            break
        taxable_in_bracket = min(taxable_income, bracket.max) - bracket.min
        tax += taxable_in_bracket * bracket.rate

    return tax


def get_state_marginal_rate(
    gross_income: float,
    state: str,
    filing_status: FilingStatus = FilingStatus.SINGLE,
    custom_rate: float | None = None,
    fixed_scale: float = 1.0,
) -> float:
    """Get the state marginal tax rate at a given gross income level."""
    if not state or state == "none":
        return 0.0

    if state == "custom":
        if custom_rate is None or custom_rate <= 0:
            return 0.0
        deduction = _get_federal_deduction(filing_status)
        return custom_rate if gross_income > deduction else 0.0

    brackets = _get_brackets(state, filing_status, fixed_scale)
    if brackets is None:
        return 0.0

    deduction = _get_deduction(state, filing_status, fixed_scale)
    taxable_income = max(0.0, gross_income - deduction)

    for bracket in brackets:
        if taxable_income >= bracket.min and taxable_income < bracket.max:
            return bracket.rate

    return brackets[-1].rate


def vectorized_state_tax(
    gross_incomes: np.ndarray,
    state: str,
    filing_status: FilingStatus = FilingStatus.SINGLE,
    custom_rate: float | None = None,
    fixed_scale: float = 1.0,
) -> np.ndarray:
    """Calculate state income tax for an array of gross incomes.

    Vectorized equivalent of calculate_state_tax for numpy arrays.
    """
    if not state or state == "none":
        return np.zeros_like(gross_incomes)

    if state == "custom":
        if custom_rate is None or custom_rate <= 0:
            return np.zeros_like(gross_incomes)
        deduction = _get_federal_deduction(filing_status)
        taxable = np.maximum(0.0, gross_incomes - deduction)
        return taxable * custom_rate

    brackets = _get_brackets(state, filing_status, fixed_scale)
    if brackets is None:
        return np.zeros_like(gross_incomes)

    deduction = _get_deduction(state, filing_status, fixed_scale)
    taxable = np.maximum(0.0, gross_incomes - deduction)

    tax = np.zeros_like(taxable)
    for bracket in brackets:
        bracket_max = bracket.max
        if bracket_max == float("inf"):
            bracket_max = NUMERIC_INFINITY
        in_bracket = np.minimum(taxable, bracket_max) - bracket.min
        in_bracket = np.maximum(0.0, in_bracket)
        tax += in_bracket * bracket.rate

    return tax


# ==============================================
# Retirement income rules
# ==============================================
#
# Some states exempt part or all of traditional IRA and 401(k) money: what is
# withdrawn and, in most of them, what is converted to a Roth. Each rule lives
# in the state's ``retirement_income`` entry in the JSON, with its sources:
#
#   tiers     [{min_age, amount}]: the highest tier the age reaches applies.
#             amount null means unlimited; a dict gives it per filing status.
#   indexed   true when the state adjusts the amounts for inflation each year;
#             false when they are fixed in statute.
#   phaseout  {filing_status: [start, end]}: the exclusion shrinks linearly to
#             zero as federal AGI goes from start to end.
#
# Only rules that cover Roth conversions are modeled, because the engine taxes
# a year's IRA money as one amount. A per-person amount is counted once, for
# the account owner, since the engine tracks one combined traditional balance.


def retirement_rule(state: str | None) -> RetirementIncome | None:
    """The state's retirement income rule, or None when IRA money is fully taxed."""
    data = _get_state_data(state) if state else None
    return data.retirement_income if data else None


def retirement_exclusion(
    state: str | None,
    filing_status: FilingStatus,
    age: float,
    ira_income,
    phaseout_income=0.0,
    fixed_scale: float = 1.0,
):
    """Part of ``ira_income`` (IRA and 401(k) withdrawals and conversions) the
    state leaves untaxed at ``age``. ``phaseout_income`` is the income the
    rule's phase-out is measured on. Scalars or numpy arrays.

    ``fixed_scale`` is today's value of a dollar fixed in law that year: amounts
    of a rule that isn't ``indexed`` shrink by it as prices rise.
    """
    rule = retirement_rule(state)
    scalar = not np.ndim(ira_income)
    if rule is None:
        return 0.0 if scalar else np.zeros_like(np.asarray(ira_income, dtype=float))
    ira = np.maximum(0.0, np.asarray(ira_income, dtype=float))
    scale = 1.0 if rule.indexed else fixed_scale
    cap = 0.0
    for tier in rule.tiers:
        if age >= tier.min_age:
            amount = tier.amount
            if isinstance(amount, dict):
                amount = amount[filing_status]
            cap = float("inf") if amount is None else float(amount) * scale
    excluded = np.minimum(ira, cap)
    phaseout = rule.phaseout
    if phaseout and cap > 0:
        start, end = (bound * scale for bound in phaseout[filing_status])
        measure = np.asarray(phaseout_income, dtype=float)
        excluded = excluded * np.clip((end - measure) / (end - start), 0.0, 1.0)
    return float(excluded) if scalar else excluded
