"""The year's tax rules: one file per tax year, checked by ``TaxRules`` when it loads."""

import json

import pytest
from pydantic import ValidationError

import app.engine.rules as rules
from app.engine.demo import DEMO_SCENARIO
from app.engine.rules import (
    RULES_DIR,
    TaxRules,
    load_all_rules,
    load_rules,
    newest_rules_file,
    plan_rules,
    rules_for,
)
from app.engine.types import FilingStatus

DATA = json.loads((RULES_DIR / "2026.json").read_text())
RULES = rules_for(2026)


def _broken(change) -> dict:
    data = json.loads(json.dumps(DATA))
    change(data)
    return data


class TestWhichYear:
    @pytest.fixture
    def years(self, monkeypatch):
        """Two years of rules, told apart by their year."""
        by_year = {
            2026: RULES,
            2028: RULES.model_copy(
                update={"metadata": RULES.metadata.model_copy(update={"tax_year": 2028})}
            ),
        }
        monkeypatch.setattr(rules, "_BY_YEAR", by_year)

    @pytest.mark.parametrize(
        ("start", "used"),
        [(2026, 2026), (2027, 2026), (2028, 2028), (2040, 2028), (2020, 2026)],
    )
    def test_the_year_or_the_newest_before_it(self, years, start, used):
        assert rules_for(start).year == used

    def test_a_plan_uses_its_first_year(self, years):
        # Starts in 2027, so 2026's rules, even though 2028's exist from its second year
        timeline = [
            y.model_copy(update={"year": 2027 + t}) for t, y in enumerate(DEMO_SCENARIO.timeline)
        ]
        assert plan_rules(DEMO_SCENARIO.model_copy(update={"timeline": timeline})).year == 2026
        assert plan_rules(DEMO_SCENARIO).year == 2026

    def test_every_file_loads(self, tmp_path):
        for year in (2026, 2027):
            data = json.loads(json.dumps(DATA))
            data["metadata"]["tax_year"] = year
            (tmp_path / f"{year}.json").write_text(json.dumps(data))
        assert {y: r.year for y, r in load_all_rules(tmp_path).items()} == {2026: 2026, 2027: 2027}


class TestTheFile:
    def test_every_state_and_dc(self):
        assert len(RULES.states) == 51
        assert sum(s.has_income_tax for s in RULES.states.values()) == 42

    def test_whole_dollars_stay_whole(self):
        # Tool results quote these; 16100 must not turn into 16100.0
        assert isinstance(RULES.federal.standard_deduction[FilingStatus.SINGLE], int)
        assert RULES.federal.brackets[FilingStatus.SINGLE][-1].max == float("inf")


class TestNewestFile:
    def test_picks_the_highest_year_and_skips_other_names(self, tmp_path):
        for name in ("2026.json", "2028.json", "2027.json", "draft.json"):
            (tmp_path / name).write_text("{}")
        assert newest_rules_file(tmp_path).name == "2028.json"

    def test_an_empty_folder_stops_startup(self, tmp_path):
        with pytest.raises(RuntimeError, match="No tax rules"):
            newest_rules_file(tmp_path)

    def test_the_file_name_must_be_its_year(self, tmp_path):
        path = tmp_path / "2027.json"
        path.write_text(json.dumps(DATA))
        with pytest.raises(ValueError, match="2027.json holds tax year 2026"):
            load_rules(path)


def _gap(d):
    d["federal"]["brackets"]["single"][2]["min"] += 1


def _falling_rate(d):
    d["states"]["CA"]["brackets"]["single"][1]["rate"] = 0.001


def _open_top(d):
    d["federal"]["brackets"]["married_filing_jointly"][-1]["max"] = 1_000_000


def _not_from_zero(d):
    d["states"]["NY"]["brackets"]["single"][0]["min"] = 100


def _missing_status(d):
    del d["federal"]["additional_deduction_65"]["single"]


def _state_without_brackets(d):
    del d["states"]["AL"]["brackets"]


def _state_without_deduction(d):
    del d["states"]["NY"]["standard_deduction"]["married_filing_jointly"]


def _irmaa_falls(d):
    d["irmaa"]["tiers"][2]["mfj_max"] = 1


def _irmaa_no_top(d):
    d["irmaa"]["tiers"][-1]["single_max"] = 900_000


def _misspelled(d):
    d["aca"]["poverty_line"]["first_persn"] = 1


def _rate_as_percent(d):
    d["federal"]["brackets"]["single"][0]["rate"] = 10


def _bad_date(d):
    d["metadata"]["last_updated"] = "April 9"


@pytest.mark.parametrize(
    "change,message",
    [
        (_gap, "each bracket must start where the last ends"),
        (_falling_rate, "rates must not fall"),
        (_open_top, 'max must be "inf"'),
        (_not_from_zero, "brackets must start at 0"),
        (_missing_status, "needs single and married_filing_jointly"),
        (_state_without_brackets, "Alabama brackets needs single"),
        (_state_without_deduction, "New York standard_deduction needs single"),
        (_irmaa_falls, "must rise"),
        (_irmaa_no_top, 'end at "inf"'),
        (_misspelled, "Extra inputs are not permitted"),
        (_rate_as_percent, "less than 1"),
        (_bad_date, "last_updated"),
    ],
)
def test_a_mistake_in_the_file_is_caught(change, message):
    with pytest.raises(ValidationError, match=message):
        TaxRules.model_validate(_broken(change))


class TestSeniorDeduction:
    @pytest.mark.parametrize(
        "year,applies", [(2024, False), (2025, True), (2028, True), (2029, False)]
    )
    def test_applies_only_in_its_years(self, year, applies):
        assert RULES.federal.senior_deduction.applies_in(year) is applies
