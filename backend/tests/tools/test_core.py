"""Tool core: scenario updates, the stateless scenario format, results and reference data."""

from pathlib import Path

import pytest

from app.engine.rules import rules_for
from app.engine.types import FilingStatus, ScenarioInput
from app.tools import core
from app.tools.draft import ScenarioDraft, generate_timeline
from app.tools.models import MethodologyTopic, ScenarioUpdate

# Tests use one year's rules, so a new year's file does not move them
RULES = rules_for(2026)


REPO = Path(__file__).resolve().parents[3]

READY = ScenarioUpdate(
    birth_year=1974,
    birth_month=6,
    filing_status="married_filing_jointly",
    spouse_birth_year=1975,
    spouse_birth_month=2,
    current_income=90000,
    traditional_balance=600000,
    retirement_age=60,
)


def ready_draft() -> ScenarioDraft:
    return core.draft_from_scenario(READY, 2026)


def test_update_covers_every_draft_field():
    """Anything the form can set, a tool call can set too."""
    draft_fields = set(ScenarioDraft.model_fields) - {"timeline", "age"}
    update_fields = set(ScenarioUpdate.model_fields) - {"income_changes"}
    assert draft_fields == update_fields


def test_methodology_topics_match_content():
    ids = [t["id"] for t in core.methodology_topics()]
    assert sorted(ids) == sorted(t.value for t in MethodologyTopic)


def test_frontend_methodology_copy_is_identical():
    backend = REPO / "backend" / "app" / "content" / "methodology.json"
    frontend = REPO / "frontend" / "src" / "content" / "methodology.json"
    if not frontend.exists():
        pytest.skip("frontend not checked out")
    assert backend.read_text() == frontend.read_text()
    assert "—" not in backend.read_text()


# --------------------------------------------------------------------------
# Updates and the stateless scenario
# --------------------------------------------------------------------------


def test_describe_reports_missing_and_ready():
    partial = core.draft_from_scenario(
        ScenarioUpdate(birth_year=1974, birth_month=6, filing_status="single"), 2026
    )
    described = core.describe_draft(partial, 2026)
    assert described.missing_required == [
        "current_income",
        "traditional_balance",
        "retirement_age",
    ]
    assert described.ready_to_run is False
    assert core.describe_draft(ready_draft(), 2026).ready_to_run is True


RETIRED = ScenarioUpdate(
    birth_year=1960,
    birth_month=6,
    filing_status="married_filing_jointly",
    spouse_birth_year=1960,
    spouse_birth_month=6,
    state="FL",
    current_income=0,
    traditional_balance=2_600_000,
    roth_balance=80_000,
    retirement_age=65,
    retirement_spending=130_000,
    income_sources=[
        {"kind": "social_security", "owner": "you", "monthly_amount": 3_500, "start_age": 67},
        {"kind": "social_security", "owner": "spouse", "monthly_amount": 2_500, "start_age": 67},
    ],
)


def test_retiree_with_no_work_income_is_ready_and_runs():
    """$0 income from work is a valid answer, not a missing one (bug review #5)."""
    draft = core.draft_from_scenario(RETIRED, 2026)
    described = core.describe_draft(draft, 2026)
    assert described.missing_required == []
    assert described.ready_to_run is True
    assert draft.timeline[0].gross_income == 0
    assert draft.timeline[1].social_security == 72_000

    scenario, result = core.run_draft(draft)
    assert scenario.timeline[0].gross_income == 0
    # With no other income the first year has the most low-bracket room to convert.
    first = result.yearly_detail[0]
    assert first.conversion > 0
    assert result.reasoning_trace is not None

    # The stateless scenario round-trips without turning every $0 year into an income change.
    assert "income_changes" not in core.scenario_from_draft(draft, 2026)


def test_zero_work_income_is_accepted_by_the_tool_schema():
    assert ScenarioUpdate(current_income=0).current_income == 0
    with pytest.raises(ValueError):
        ScenarioUpdate(current_income=-1)


def test_income_changes_inside_and_directly_after_timeline():
    draft = core.apply_update(
        ready_draft(),
        ScenarioUpdate(
            income_changes=[
                {"year": 2028, "gross_income": 20000, "note": "Sabbatical"},
                {"year": 2034, "gross_income": 10000, "note": "Part-time", "state": "tx"},
            ]
        ),
        2026,
    )
    rows = {r.year: r for r in draft.timeline}
    assert rows[2028].gross_income == 20000 and rows[2028].notes == "Sabbatical"
    assert rows[2034].state == "TX"  # 2034 extends the 2026-2033 projection


def test_income_change_outside_timeline_is_an_error():
    with pytest.raises(core.ToolError, match="outside the timeline"):
        core.apply_update(
            ready_draft(),
            ScenarioUpdate(income_changes=[{"year": 2100, "gross_income": 1, "note": "x"}]),
            2026,
        )


@pytest.mark.parametrize(
    ("given", "state", "retirement_state"),
    [("ca", "CA", "CA"), ("none", None, None), ("Custom", "custom", "custom")],
)
def test_state_normalization(given, state, retirement_state):
    draft = core.apply_update(ScenarioDraft(), ScenarioUpdate(state=given), 2026)
    assert (draft.state, draft.retirement_state) == (state, retirement_state)


def test_unknown_state_is_an_error():
    with pytest.raises(core.ToolError, match="Unknown state"):
        core.apply_update(ScenarioDraft(), ScenarioUpdate(state="ZZ"), 2026)


def test_scenario_round_trip_keeps_form_edits():
    draft = core.apply_update(
        ready_draft(),
        ScenarioUpdate(income_changes=[{"year": 2030, "gross_income": 1, "note": "Leave"}]),
        2026,
    )
    # A form edit without a note, and a per-year state override.
    draft.timeline[1] = draft.timeline[1].model_copy(update={"gross_income": 5})
    draft.timeline[2] = draft.timeline[2].model_copy(update={"state": "NY"})
    scenario = core.scenario_from_draft(draft, 2026)
    rebuilt = core.draft_from_scenario(ScenarioUpdate.model_validate(scenario), 2026)
    assert [(r.year, r.gross_income, r.state) for r in rebuilt.timeline] == [
        (r.year, r.gross_income, r.state) for r in draft.timeline
    ]
    assert rebuilt.timeline[1].notes == core.EDITED_NOTE


def test_plain_projection_needs_no_income_changes():
    assert "income_changes" not in core.scenario_from_draft(ready_draft(), 2026)


def test_website_input_round_trips_with_inflation():
    inputs = core.scenario_input(ready_draft())
    scenario = core.scenario_from_input(inputs, 2026)
    assert scenario["inflation_pct"] == 2.5
    assert scenario["income_growth_rate_pct"] == 3
    assert "income_changes" not in scenario


def test_website_input_saved_before_inflation_gets_the_default():
    """Its incomes were projected without inflation: only real edits carry over."""
    timeline = generate_timeline(52, 60, 90000, 3, 2026)
    timeline[3] = timeline[3].model_copy(update={"gross_income": 10, "notes": "Leave"})
    inputs = ScenarioInput.model_validate(
        {
            "age": 52,
            "filing_status": "married_filing_jointly",
            "timeline": [row.model_dump() for row in timeline],
            "traditional_ira_balance": 600000,
            "drawdown_start_age": 60,
        }
    )
    scenario = core.scenario_from_input(inputs, 2026)
    assert "inflation_pct" not in scenario
    assert scenario["income_growth_rate_pct"] == 3
    assert [c["year"] for c in scenario["income_changes"]] == [2029]
    draft = core.draft_from_scenario(ScenarioUpdate.model_validate(scenario), 2026)
    assert draft.inflation_pct == 2.5


# --------------------------------------------------------------------------
# Results and reference data
# --------------------------------------------------------------------------


def test_run_draft_and_summary():
    scenario, result = core.run_draft(ready_draft())
    summary = core.summarize_result(result, core.result_id_for(scenario))
    assert summary.result_id.startswith("r_")
    assert summary.estimated_lifetime_tax_savings_todays_dollars > 0
    with pytest.raises(core.ToolError, match="missing"):
        core.run_draft(ScenarioDraft())


# Retired at 60 with no income, spending $70,000, drawing on the accounts from 63
LIVING_ON_SAVINGS = dict(
    birth_year=1966,
    birth_month=5,
    filing_status="single",
    current_income=0,
    traditional_balance=900000,
    retirement_age=63,
    retirement_spending=70000,
)


@pytest.mark.parametrize("source", ["savings", "accounts"])
def test_summary_says_what_pays_the_conversion_tax(source):
    """The scenario says what pays the conversion tax, and the summary passes that on."""
    draft = core.apply_update(
        ScenarioDraft(), ScenarioUpdate(**LIVING_ON_SAVINGS, conversion_tax_source=source), 2026
    )
    scenario, result = core.run_draft(draft)
    assert scenario.conversion_tax_source == source
    assert core.scenario_from_draft(draft, 2026)["conversion_tax_source"] == source
    summary = core.summarize_result(result, core.result_id_for(scenario))
    assert any(row.conversion for row in summary.schedule_by_year)
    paid_from = summary.assumptions.conversion_tax_paid_from
    assert ("savings outside" if source == "savings" else "retirement accounts") in paid_from


def test_tax_source_defaults_to_savings_and_survives_a_round_trip():
    draft = ready_draft()
    assert draft.conversion_tax_source == "savings"
    changed = core.apply_update(draft, ScenarioUpdate(conversion_tax_source="accounts"), 2026)
    scenario = ScenarioUpdate(**core.scenario_from_draft(changed, 2026))
    again = core.draft_from_scenario(scenario, 2026)
    assert again.conversion_tax_source == "accounts"
    inputs = core.scenario_input(again)
    assert core.scenario_from_input(inputs, 2026)["conversion_tax_source"] == "accounts"


def test_summary_gives_later_conversions_in_that_years_dollars():
    scenario, result = core.run_draft(ready_draft())
    summary = core.summarize_result(result, core.result_id_for(scenario))
    assert summary.assumptions.inflation == pytest.approx(0.025)
    assert summary.assumptions.amounts_in == "today's dollars"
    later = [(t, row) for t, row in enumerate(summary.schedule_by_year) if t > 0 and row.conversion]
    assert later
    for t, row in later:
        want = round(result.yearly_conversions[t] * 1.025**t)
        assert row.conversion_in_that_years_dollars == want
    assert summary.schedule_by_year[0].conversion_in_that_years_dollars is None
    assert "conversion_in_that_years_dollars" not in summary.schedule_by_year[0].model_dump()


def test_compare_results():
    base_input, base = core.run_draft(ready_draft())
    variant_draft = core.apply_update(ready_draft(), ScenarioUpdate(retirement_age=58), 2026)
    variant_input, variant = core.run_draft(variant_draft)
    comparison = core.compare_results(
        base,
        variant,
        core.result_id_for(base_input),
        core.result_id_for(variant_input),
        "Retire at 58",
    )
    assert comparison.base_result_id != comparison.variant_result_id
    assert comparison.estimated_lifetime_tax_savings.difference == pytest.approx(
        variant.estimated_lifetime_tax_savings - base.estimated_lifetime_tax_savings, abs=1
    )
    for side, result in (("current", base), ("what_if", variant)):
        breakdown = getattr(comparison.tax_breakdown, side)
        assert breakdown.paid_now > 0
        # The two bars net to the headline savings.
        assert breakdown.avoided_later - breakdown.paid_now == round(
            result.estimated_lifetime_tax_savings
        )


def test_reference_data():
    brackets = core.tax_brackets(RULES, FilingStatus.SINGLE, "TX")
    assert brackets["state"] == {"code": "TX", "has_income_tax": False}
    assert brackets["federal"]["brackets_on_taxable_income"][0]["rate"] == 0.10
    assert "IRMAA" in core.methodology_text("irmaa")
    with pytest.raises(core.ToolError):
        core.tax_brackets(RULES, FilingStatus.SINGLE, "ZZ")


def test_state_brackets_and_retirement_rule():
    out = core.tax_brackets(RULES, FilingStatus.MFJ, "al")
    assert out["tax_year"] == RULES.year
    top = RULES.federal.brackets[FilingStatus.MFJ][-1]
    assert out["federal"]["brackets_on_taxable_income"][-1] == {
        "rate": top.rate,
        "income_from": top.min,
        "income_to": None,
    }
    state = out["state"]
    assert state["code"] == "AL" and state["has_income_tax"] is True
    alabama = RULES.states["AL"]
    assert state["standard_deduction"] == alabama.standard_deduction[FilingStatus.MFJ]
    first = alabama.brackets[FilingStatus.MFJ][0]
    assert state["brackets_on_taxable_income"][0] == {
        "rate": first.rate,
        "income_from": 0,
        "income_to": first.max,
    }
    assert state["retirement_income"]["exclusions_by_age"] == [
        {"from_age": 65, "max_excluded_per_year": 6000}
    ]
    unlimited = core.tax_brackets(RULES, FilingStatus.SINGLE, "IL")["state"]["retirement_income"]
    assert unlimited["exclusions_by_age"] == [{"from_age": 0, "max_excluded_per_year": "no limit"}]
    no_rule = core.tax_brackets(RULES, FilingStatus.SINGLE, "CA")["state"]["retirement_income"]
    assert no_rule == {
        "summary": "IRA and 401(k) withdrawals and Roth conversions are taxed in full."
    }


def test_result_cache_returns_same_object(sample_single_input):
    scenario: ScenarioInput = sample_single_input()
    assert core.run_optimization(scenario) is core.run_optimization(scenario)


def test_compare_shows_a_year_only_one_side_plans_as_no_conversion():
    """A plan that runs further out has years the other doesn't: the shorter plan
    converts nothing in them, whichever side it is on."""
    short_input, short = core.run_draft(ready_draft())
    longer = core.apply_update(ready_draft(), ScenarioUpdate(planning_horizon_age=95), 2026)
    long_input, long = core.run_draft(longer)
    ids = core.result_id_for(short_input), core.result_id_for(long_input)
    planned = {d.year for d in short.yearly_detail}

    forward = core.compare_results(short, long, *ids, "To 95").conversions_by_year
    backward = core.compare_results(long, short, *reversed(ids), "To 90").conversions_by_year
    later = [y for y in forward if y.year not in planned]
    assert later and all(y.current == 0 for y in later)
    assert all(y.what_if == 0 for y in backward if y.year not in planned)


def test_a_scenario_from_before_monthly_amounts_still_opens():
    """A shared link or a `scenario` from an earlier release gives sources a yearly amount."""
    old = ScenarioUpdate.model_validate(
        {"income_sources": [{"kind": "pension", "amount": 24_000, "start_age": 65}]}
    )
    draft = core.draft_from_scenario(old, 2026)
    assert draft.income_sources[0].monthly_amount == 2_000
