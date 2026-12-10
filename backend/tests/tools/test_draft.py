"""Scenario draft rules: timeline generation, merging, readiness and the engine input."""

import json
from pathlib import Path

import pytest

from app.engine.types import PlanYear
from app.tools.draft import (
    IncomeSource,
    ScenarioDraft,
    build_scenario_input,
    draft_hash,
    generate_timeline,
    merge_timeline,
    missing_fields,
    monthly_from_yearly,
    shown,
    source_label,
    sync_timeline,
    validation_errors,
)

FIXTURES = Path(__file__).resolve().parents[3] / "shared" / "fixtures" / "scenario-draft-cases.json"


def complete(**overrides) -> ScenarioDraft:
    values = dict(
        birth_year=1981,
        birth_month=6,
        filing_status="single",
        current_income=85000,
        traditional_balance=250000,
        retirement_age=65,
    )
    values.update(overrides)
    draft = ScenarioDraft(**values)
    sync_timeline(draft, None, 2026)
    return draft


def test_timeline_runs_through_the_plan_with_income_until_retirement():
    rows = generate_timeline(45, 48, 100000, 3, 2026, planning_horizon_age=50)
    assert [r.year for r in rows] == [2026, 2027, 2028, 2029, 2030, 2031]
    assert [r.gross_income for r in rows] == [100000, 103000, 106090, 0, 0, 0]


def test_retired_timeline_keeps_income_for_life():
    rows = generate_timeline(66, 60, 30000, 0, 2026, planning_horizon_age=90)
    assert len(rows) == 25
    assert {r.gross_income for r in rows} == {30000}
    assert len(generate_timeline(95, 60, 30000, 0, 2026, planning_horizon_age=90)) == 1


def test_sources_add_to_income_over_their_age_range():
    sources = [
        IncomeSource(kind="social_security", monthly_amount=40000 / 12, start_age=67),
        IncomeSource(
            kind="pension", owner="spouse", monthly_amount=10000 / 12, start_age=65, end_age=66
        ),
    ]
    rows = generate_timeline(63, 73, 20000, 0, 2026, 70, sources, base_end_age=64)
    assert [r.gross_income for r in rows] == [
        20000,
        20000,
        10000,
        10000,
        40000,
        40000,
        40000,
        40000,
    ]


def test_source_without_end_age_runs_to_plan_end():
    sources = [IncomeSource(kind="other", label="Rental", monthly_amount=1000, start_age=50)]
    rows = generate_timeline(48, 50, 50000, 0, 2026, 52, sources)
    assert [r.gross_income for r in rows] == [50000, 50000, 12000, 12000, 12000]


def test_source_ending_before_it_starts_is_an_error():
    draft = complete(
        income_sources=[IncomeSource(kind="pension", monthly_amount=100, start_age=70, end_age=65)]
    )
    assert validation_errors(draft) == ["income source 'Pension' ends before it starts"]


def test_source_label_names_spouse():
    src = IncomeSource(kind="social_security", owner="spouse", monthly_amount=1, start_age=67)
    assert source_label(src) == "Social Security (spouse)"


def test_merge_keeps_rows_with_notes_or_state():
    fresh = generate_timeline(45, 48, 100000, 0, 2026, planning_horizon_age=47)
    existing = [
        PlanYear(year=2026, gross_income=1),
        PlanYear(year=2027, gross_income=2, notes="Sabbatical"),
        PlanYear(year=2028, gross_income=3, state="TX"),
    ]
    merged = merge_timeline(fresh, existing)
    assert [r.gross_income for r in merged] == [100000, 2, 3]


def test_sync_only_regenerates_when_base_inputs_change():
    draft = complete()
    draft.timeline[0] = PlanYear(year=2026, gross_income=1)  # edited without a note
    previous = draft.model_copy(deep=True)
    draft.traditional_balance = 300000
    sync_timeline(draft, previous, 2026)
    assert draft.timeline[0].gross_income == 1

    draft.current_income = 90000
    sync_timeline(draft, previous, 2026)
    assert draft.timeline[0].gross_income == 90000


def test_sync_clears_timeline_when_inputs_missing():
    draft = complete()
    previous = draft.model_copy(deep=True)
    draft.retirement_age = None
    sync_timeline(draft, previous, 2026)
    assert draft.timeline == []


def test_missing_fields_and_build_errors():
    assert missing_fields(ScenarioDraft()) == [
        "birth_year",
        "birth_month",
        "filing_status",
        "current_income",
        "traditional_balance",
        "retirement_age",
    ]
    with pytest.raises(ValueError, match="missing birth_year"):
        build_scenario_input(ScenarioDraft())


def test_a_traditional_balance_of_nothing_is_still_missing():
    assert missing_fields(complete(traditional_balance=0)) == ["traditional_balance"]
    assert missing_fields(complete(traditional_balance=1)) == []


def test_joint_filers_need_the_spouse_birth_date():
    draft = complete(filing_status="married_filing_jointly")
    assert missing_fields(draft) == ["spouse_birth_year", "spouse_birth_month"]
    draft = complete(
        filing_status="married_filing_jointly", spouse_birth_year=1984, spouse_birth_month=11
    )
    assert missing_fields(draft) == []
    scenario = build_scenario_input(draft)
    assert (scenario.age, scenario.spouse_age) == (45, 42)


def test_age_is_the_age_turned_in_the_first_year():
    draft = complete(birth_year=1960, birth_month=12)
    assert draft.age == 66
    assert build_scenario_input(draft).age == 66


def test_a_birth_year_after_the_plan_starts_is_an_error():
    draft = complete(birth_year=2030)
    assert "birth_year 2030 is after 2026" in validation_errors(draft)


def test_a_draft_saved_with_only_an_age_gets_a_birth_year():
    """Drafts from before birth dates were asked for: the age was the first year's."""
    legacy = ScenarioDraft.model_validate(
        {"age": 66, "timeline": [{"year": 2026, "gross_income": 0}]}
    )
    assert (legacy.birth_year, legacy.birth_month) == (1960, None)
    assert "birth_month" in missing_fields(legacy)


def test_invalid_state_is_reported():
    draft = complete(state="ZZ")
    assert validation_errors(draft) == ["state 'ZZ' is not a supported state code"]


def test_build_maps_form_semantics():
    draft = complete(
        state="CA",
        retirement_state="CA",
        retirement_spending=0,
        roth_balance=None,
        investment_return_pct=6,
    )
    scenario = build_scenario_input(draft)
    assert scenario.retirement_state is None
    assert scenario.default_drawdown is None
    assert scenario.roth_ira_balance == 0
    assert scenario.annual_growth_rate == pytest.approx(0.06)
    assert scenario.drawdown_start_age == 65


def test_a_cleared_setting_falls_back_to_its_default():
    """Emptying a setting in the form leaves null in the draft: the plan runs on the
    default the model declares for it, the one a new draft starts with."""
    draft = complete(
        planning_horizon_age=None,
        investment_return_pct=None,
        inflation_pct=None,
        include_aca=True,
        household_size=None,
        monthly_slcsp_premium=0,
    )
    scenario = build_scenario_input(draft)
    assert scenario.planning_horizon_age == 90
    assert len(scenario.timeline) == 90 - 45 + 1
    assert scenario.annual_growth_rate == pytest.approx(0.07)
    assert scenario.inflation_rate == pytest.approx(0.025)
    assert scenario.healthcare.household_size == 1
    assert scenario.healthcare.monthly_slcsp_premium == 620


def test_a_setting_the_person_chose_is_kept():
    draft = complete(
        planning_horizon_age=95,
        inflation_pct=0,
        include_aca=True,
        household_size=3,
        monthly_slcsp_premium=480,
    )
    scenario = build_scenario_input(draft)
    assert scenario.planning_horizon_age == 95
    assert scenario.inflation_rate == 0
    assert (scenario.healthcare.household_size, scenario.healthcare.monthly_slcsp_premium) == (
        3,
        480,
    )


def test_each_field_says_how_it_is_shown():
    """The label, the wording in a sentence and whether the plan needs it are declared
    on the field, once, for the form, the summary card and the list of what is missing."""
    assert shown("retirement_age") == {
        "label": "Withdrawals begin at age",
        "phrase": "age withdrawals begin",
        "needed": "always",
    }
    assert shown("spouse_birth_month")["needed"] == "jointly"
    assert shown("roth_balance") == {"label": "Roth IRA/401(k) balance"}
    assert shown("age") == {}  # worked out, never shown


def test_a_needed_field_has_its_wording_for_a_sentence():
    needed = [name for name in ScenarioDraft.model_fields if "needed" in shown(name)]
    assert needed == [
        "birth_year",
        "birth_month",
        "spouse_birth_year",
        "spouse_birth_month",
        "filing_status",
        "current_income",
        "traditional_balance",
        "retirement_age",
    ]
    phrases = [shown(name).get("phrase") for name in needed]
    assert all(phrases) and len(set(phrases)) == len(phrases)


def test_draft_hash_changes_with_values():
    assert draft_hash(complete()) == draft_hash(complete())
    assert draft_hash(complete()) != draft_hash(complete(birth_year=1980))


def test_shared_parity_fixture_matches_reference():
    """The fixture the frontend tests against must reflect the current Python rules."""
    data = json.loads(FIXTURES.read_text())
    for case in data["build"]:
        draft = ScenarioDraft(**case["draft"])
        sync_timeline(draft, None, case["start_year"])
        scenario = build_scenario_input(draft).model_dump(mode="json", exclude_none=True)
        assert scenario == case["scenario"], case["name"]
    for case in data["missing"]:
        assert missing_fields(ScenarioDraft(**case["draft"])) == case["missing"], case["name"]


def test_the_browsers_draft_alone_gives_each_shared_cases_engine_input():
    """The web app sends its draft with the timeline the person sees, as JSON, and the
    server builds the engine input from that alone: the input the browser used to build."""
    for case in json.loads(FIXTURES.read_text())["build"]:
        sent = json.dumps({**case["draft"], "timeline": case["timeline"]})
        scenario = build_scenario_input(ScenarioDraft.model_validate_json(sent))
        assert scenario.model_dump(mode="json", exclude_none=True) == case["scenario"], case["name"]


def test_a_source_is_monthly_and_adds_twelve_months_a_year():
    sources = [IncomeSource(kind="social_security", monthly_amount=2500, start_age=67)]
    rows = generate_timeline(66, 66, 0, 0, 2026, 67, sources)
    assert [(r.gross_income, r.social_security) for r in rows] == [(0, None), (30000, 30000)]


def test_a_source_saved_with_a_yearly_amount_reads_as_monthly():
    saved = {"kind": "pension", "owner": "you", "amount": 24000, "start_age": 65}
    assert IncomeSource.model_validate(saved).monthly_amount == 2000
    draft = ScenarioDraft.model_validate({"income_sources": [saved]})
    assert draft.income_sources[0].monthly_amount == 2000


@pytest.mark.parametrize(
    "source",
    [
        None,
        [("amount", 1)],
        {"kind": "pension", "monthly_amount": 1000},
        {"kind": "pension", "monthly_amount": 1000, "amount": 99},
    ],
)
def test_a_source_that_is_not_a_yearly_one_is_left_as_it_is(source):
    assert monthly_from_yearly(source) == source
