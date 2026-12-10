"""Scenario draft: the partially filled inputs shared by the conversation and the form.

The draft mirrors the calculator form field for field. The conversation fills it
through the ``prepare_scenario`` MCP tool; the form edits the same object in the browser.
Only this module turns a complete draft into a ``ScenarioInput``: the tools, shared links
and the web app's own run (``POST /api/optimize/draft``) all come through here, so a
scenario gives identical results whichever mode produced it. The browser keeps two things
it shows before any request, the projected income by year and what is still missing
(``frontend/src/lib/scenario/draft.ts``); the cases in
``shared/fixtures/scenario-draft-cases.json`` hold those equal to this module's.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import math
from typing import Literal

from pydantic import Field, model_validator

from app.engine.rules import TaxRules, rules_for
from app.engine.types import (
    ConversionTaxSource,
    FilingStatus,
    HealthcareInput,
    PlanYear,
    ScenarioInput,
    WrittenWhole,
)

# Shown with missing birth fields, so the user knows why we ask.
BIRTH_REASON = "Some parts of the analysis depend on the month and year you were born."

# Inputs that regenerate the income timeline when they change (matches the form).
_TIMELINE_BASE_FIELDS = (
    "age",
    "retirement_age",
    "current_income",
    "income_growth_rate_pct",
    "current_income_end_age",
    "planning_horizon_age",
    "income_sources",
    "inflation_pct",
)

DEFAULT_PLANNING_HORIZON_AGE = 90


def current_year() -> int:
    return datetime.date.today().year


def current_rules() -> TaxRules:
    """The rules a plan starting this year uses."""
    return rules_for(current_year())


# Valid state codes come from the same data file the engine uses.
VALID_STATES: frozenset[str] = frozenset(current_rules().states) | {"custom"}


IncomeKind = Literal["social_security", "pension", "other"]


def monthly_from_yearly(source):
    """An income source saved, linked or passed back before amounts were monthly has a
    yearly ``amount``: the same source with its ``monthly_amount`` instead."""
    if not isinstance(source, dict) or "amount" not in source or "monthly_amount" in source:
        return source
    rest = {key: value for key, value in source.items() if key != "amount"}
    yearly = source["amount"]
    return {**rest, "monthly_amount": yearly / 12 if isinstance(yearly, int | float) else yearly}


class IncomeSource(WrittenWhole):
    """A stream of income across a range of ages, such as Social Security or a pension.

    Its amount is monthly, as on a Social Security statement or a pension letter; the
    plan's years take twelve of it.
    """

    kind: IncomeKind = "other"
    owner: Literal["you", "spouse"] = "you"
    label: str | None = Field(default=None, max_length=40)
    monthly_amount: float = Field(ge=0, description="Monthly amount in dollars")
    start_age: int = Field(ge=0, le=120, description="The user's age in the first year")
    end_age: int | None = Field(
        default=None, ge=0, le=120, description="The user's age in the last year. Null = plan end."
    )

    @model_validator(mode="before")
    @classmethod
    def _monthly(cls, data):
        return monthly_from_yearly(data)

    @property
    def yearly_amount(self) -> float:
        return self.monthly_amount * 12


def _shown(
    label: str,
    phrase: str | None = None,
    needed: Literal["always", "jointly"] | None = None,
    default=None,
    **limits,
):
    """A scenario field with how it is shown, declared once.

    ``label`` names it on the form and on the summary card. ``phrase`` is how it reads
    in a sentence ("Still needed: year you were born"). ``needed`` marks a field the
    optimizer cannot run without: always, or when filing jointly. These are exported
    with the field's default and limits (``scripts/export_schema.py``), so the browser
    reads this declaration instead of keeping its own.
    """
    given = {"label": label, "phrase": phrase, "needed": needed}
    how = {key: value for key, value in given.items() if value is not None}
    return Field(default=default, json_schema_extra=how, **limits)


class ScenarioDraft(WrittenWhole):
    """Scenario inputs as the user gives them. ``None`` means not provided yet.

    The fields the plan needs are asked for in the order they stand here.
    """

    birth_year: int | None = _shown("Born", "year you were born", "always", ge=1900, le=2100)
    birth_month: int | None = _shown("Born", "month you were born", "always", ge=1, le=12)
    spouse_birth_year: int | None = _shown(
        "Spouse born", "year your spouse was born", "jointly", ge=1900, le=2100
    )
    spouse_birth_month: int | None = _shown(
        "Spouse born", "month your spouse was born", "jointly", ge=1, le=12
    )
    # Age the user turns in the plan's first year, worked out from ``birth_year``
    age: int | None = Field(default=None, ge=0, le=120)
    filing_status: FilingStatus | None = _shown("Filing status", "filing status", "always")
    state: str | None = _shown(
        "State", description="State code, 'custom', or null for federal only"
    )
    retirement_state: str | None = _shown(
        "Retirement state", description="State in retirement. Null means same as `state`."
    )
    custom_state_rate_pct: float | None = _shown("State tax rate", ge=0, le=20)
    current_income: float | None = _shown(
        "Earned income this year", "earned income this year", "always", ge=0
    )
    current_income_end_age: int | None = _shown("Earned income ends at age", ge=0, le=120)
    income_growth_rate_pct: float | None = _shown("Yearly income growth", default=3)
    traditional_balance: float | None = _shown(
        "Traditional IRA/401(k) balance", "traditional IRA/401(k) balance", "always", ge=0
    )
    roth_balance: float | None = _shown("Roth IRA/401(k) balance", ge=0)
    retirement_age: int | None = _shown(
        "Withdrawals begin at age", "age withdrawals begin", "always", ge=1, le=120
    )
    retirement_spending: float | None = _shown("Yearly spending in retirement", ge=0)
    # What pays the tax on conversions: savings outside the accounts, or the accounts
    conversion_tax_source: ConversionTaxSource = _shown(
        "Conversion tax paid from", default=ConversionTaxSource.SAVINGS
    )
    planning_horizon_age: int | None = _shown(
        "Plan through age", default=DEFAULT_PLANNING_HORIZON_AGE, ge=50, le=120
    )
    investment_return_pct: float | None = _shown("Investment return", default=7)
    inflation_pct: float | None = _shown("Inflation", default=2.5, ge=0, le=10)
    include_aca: bool = _shown("ACA marketplace", default=False)
    household_size: int | None = _shown("Household size", default=1, ge=1)
    monthly_slcsp_premium: float | None = _shown("Monthly benchmark premium", default=620, ge=0)
    employer_coverage_year: int | None = _shown("Employer coverage resumes")
    income_sources: list[IncomeSource] = []
    timeline: list[PlanYear] = []

    @model_validator(mode="before")
    @classmethod
    def _birth_year_from_age(cls, data):
        """Drafts saved before birth dates were asked for have only an age: the age in
        the timeline's first year (or this year), which gives the birth year."""
        if isinstance(data, dict) and data.get("age") is not None and not data.get("birth_year"):
            timeline = data.get("timeline") or []
            first = timeline[0] if timeline else None
            year = first.get("year") if isinstance(first, dict) else getattr(first, "year", None)
            data = {**data, "birth_year": (year or current_year()) - data["age"]}
        return data


def shown(name: str) -> dict[str, str]:
    """The label, phrase and need of the field called ``name``. Empty for one never shown."""
    return ScenarioDraft.model_fields[name].json_schema_extra or {}


def _set_or_default(draft: ScenarioDraft, name: str):
    """A setting's value, or the default a new draft has once it has been cleared."""
    value = getattr(draft, name)
    return ScenarioDraft.model_fields[name].default if value is None else value


def generate_timeline(
    age: int,
    retirement_age: int,
    base_income: float,
    growth_pct: float,
    start_year: int,
    planning_horizon_age: int = DEFAULT_PLANNING_HORIZON_AGE,
    sources: list[IncomeSource] | None = None,
    base_end_age: int | None = None,
    inflation_pct: float = 0.0,
) -> list[PlanYear]:
    """Project income from today through the plan's last year (port of ``generateTimeline``).

    Every amount is in today's dollars (see ``app.engine.inflation``). Current income
    runs until ``base_end_age``: by default the year before retirement, or the whole
    plan for someone already retired. It gets raises of ``growth_pct``, so it grows by
    the raise less inflation. Each income source adds twelve months of its amount for
    the ages it covers: Social Security and other income keep up with inflation, and a pension
    stays at its stated amount, so it shrinks by inflation. Social Security is also
    recorded on its own so only its taxable part is taxed.
    """
    length = max(1, planning_horizon_age - age + 1)
    if base_end_age is None:
        base_end_age = retirement_age - 1 if retirement_age > age else planning_horizon_age
    real_growth = (1 + growth_pct / 100) / (1 + inflation_pct / 100)
    rows = []
    for i in range(length):
        year_age = age + i
        income = base_income * real_growth**i if year_age <= base_end_age else 0.0
        social_security = 0.0
        for src in sources or []:
            end = planning_horizon_age if src.end_age is None else src.end_age
            if src.start_age <= year_age <= end:
                if src.kind == "pension":
                    income += src.yearly_amount / (1 + inflation_pct / 100) ** i
                else:
                    income += src.yearly_amount
                if src.kind == "social_security":
                    social_security += src.yearly_amount
        row = PlanYear(year=start_year + i, gross_income=_js_round(income))
        if social_security > 0:
            row.social_security = _js_round(social_security)
        rows.append(row)
    return rows


_KIND_LABELS = {"social_security": "Social Security", "pension": "Pension", "other": "Other income"}


def source_label(src: IncomeSource) -> str:
    """Display name, e.g. "Social Security (spouse)"."""
    name = src.label or _KIND_LABELS[src.kind]
    return f"{name} (spouse)" if src.owner == "spouse" else name


def projected_timeline(draft: ScenarioDraft, start_year: int) -> list[PlanYear]:
    """The timeline a complete draft projects before any per-year edits."""
    return generate_timeline(
        draft.age,
        draft.retirement_age,
        draft.current_income,
        draft.income_growth_rate_pct or 0,
        start_year,
        _set_or_default(draft, "planning_horizon_age"),
        draft.income_sources,
        draft.current_income_end_age,
        _set_or_default(draft, "inflation_pct"),
    )


def merge_timeline(fresh: list[PlanYear], existing: list[PlanYear]) -> list[PlanYear]:
    """Keep rows the user customized (a note or a state override), regenerate the rest."""
    pinned = {row.year: row for row in existing if row.notes or row.state is not None}
    return [pinned.get(row.year, row) for row in fresh]


def sync_age(draft: ScenarioDraft, start_year: int) -> None:
    """Set ``age`` to the age the user turns in ``start_year`` (mutates ``draft``)."""
    draft.age = None if draft.birth_year is None else start_year - draft.birth_year
    if draft.age is not None and not 0 <= draft.age <= 120:
        draft.age = None


def sync_timeline(draft: ScenarioDraft, previous: ScenarioDraft | None, start_year: int) -> None:
    """Regenerate the timeline when the inputs it depends on change (mutates ``draft``)."""
    sync_age(draft, start_year)
    if previous is not None and all(
        getattr(draft, f) == getattr(previous, f) for f in _TIMELINE_BASE_FIELDS
    ):
        return
    if draft.age is None or draft.retirement_age is None or draft.current_income is None:
        draft.timeline = []
        return
    fresh = projected_timeline(draft, start_year)
    draft.timeline = merge_timeline(fresh, draft.timeline) if draft.timeline else fresh


def missing_fields(draft: ScenarioDraft) -> list[str]:
    """Fields the optimizer cannot run without, in the order the conversation asks for them."""
    whom = {"always"} | ({"jointly"} if draft.filing_status == FilingStatus.MFJ else set())
    missing = []
    for name in ScenarioDraft.model_fields:
        value = getattr(draft, name)
        if shown(name).get("needed") in whom and (
            value is None or (name == "traditional_balance" and value <= 0)
        ):
            missing.append(name)
    return missing


def validation_errors(draft: ScenarioDraft) -> list[str]:
    """Problems that block a run beyond missing fields (mirrors the form's checks)."""
    errors = []
    year = draft.timeline[0].year if draft.timeline else current_year()
    for field in ("birth_year", "spouse_birth_year"):
        value = getattr(draft, field)
        if value is not None and value > year:
            errors.append(f"{field} {value} is after {year}")
    for field in ("state", "retirement_state"):
        value = getattr(draft, field)
        if value is not None and value not in VALID_STATES:
            errors.append(f"{field} '{value}' is not a supported state code")
    if not draft.timeline and not missing_fields(draft):
        errors.append("timeline is empty")
    if any(row.gross_income < 0 for row in draft.timeline):
        errors.append("timeline income cannot be negative")
    for src in draft.income_sources:
        if src.end_age is not None and src.end_age < src.start_age:
            errors.append(f"income source '{source_label(src)}' ends before it starts")
    return errors


def build_scenario_input(draft: ScenarioDraft) -> ScenarioInput:
    """Turn a complete draft into engine input (port of the form's submit handler)."""
    missing = missing_fields(draft)
    errors = validation_errors(draft)
    if missing or errors:
        raise ValueError(
            "Scenario is not ready: " + ", ".join([*(f"missing {m}" for m in missing), *errors])
        )
    healthcare = (
        HealthcareInput(
            household_size=_set_or_default(draft, "household_size"),
            # No premium, or one of 0, means the benchmark was never entered.
            monthly_slcsp_premium=draft.monthly_slcsp_premium
            or ScenarioDraft.model_fields["monthly_slcsp_premium"].default,
            has_employer_coverage_after=draft.employer_coverage_year,
        )
        if draft.include_aca
        else None
    )
    retirement_state = (
        draft.retirement_state
        if draft.retirement_state is not None and draft.retirement_state != draft.state
        else None
    )
    start_year = draft.timeline[0].year
    joint = draft.filing_status == FilingStatus.MFJ
    return ScenarioInput(
        age=start_year - draft.birth_year,
        filing_status=draft.filing_status,
        spouse_age=start_year - draft.spouse_birth_year if joint else None,
        birth_month=draft.birth_month,
        timeline=draft.timeline,
        traditional_ira_balance=draft.traditional_balance,
        roth_ira_balance=draft.roth_balance or 0,
        drawdown_start_age=draft.retirement_age,
        planning_horizon_age=_set_or_default(draft, "planning_horizon_age"),
        default_drawdown=draft.retirement_spending or None,
        conversion_tax_source=draft.conversion_tax_source,
        annual_growth_rate=_set_or_default(draft, "investment_return_pct") / 100,
        inflation_rate=_set_or_default(draft, "inflation_pct") / 100,
        healthcare=healthcare,
        state=draft.state,
        retirement_state=retirement_state,
        custom_state_rate=(
            draft.custom_state_rate_pct / 100
            if draft.state == "custom" and draft.custom_state_rate_pct
            else None
        ),
    )


def draft_hash(draft: ScenarioDraft) -> str:
    payload = json.dumps(draft.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def _js_round(value: float) -> float:
    """Math.round semantics (half rounds up), so both sides produce identical incomes."""
    return float(math.floor(value + 0.5))
