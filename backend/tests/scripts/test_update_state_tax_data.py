"""Tests for the state tax data update tool."""

from pathlib import Path

from app.engine.rules import newest_rules_file
from scripts.update_state_tax_data import (
    NO_TAX_STATES,
    build_scaffold,
    load_current_data,
    validate_against_current,
)

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


class TestLoadCurrentData:
    def test_loads_existing_json(self):
        data = load_current_data()
        assert "metadata" in data
        assert "federal" in data
        assert "states" in data
        assert data["metadata"]["tax_year"] == int(newest_rules_file().stem)

    def test_has_all_states(self):
        data = load_current_data()
        states = data["states"]
        # 50 states + DC = 51
        assert len(states) == 51

    def test_no_tax_states_present(self):
        data = load_current_data()
        for code in NO_TAX_STATES:
            assert code in data["states"], f"Missing no-tax state: {code}"
            assert data["states"][code]["has_income_tax"] is False


class TestValidateAgainstCurrent:
    def test_no_warnings_for_identical_data(self):
        data = load_current_data()
        warnings = validate_against_current(data, data)
        assert len(warnings) == 0

    def test_detects_missing_state(self):
        current = load_current_data()
        new_data = load_current_data()
        del new_data["states"]["CA"]
        warnings = validate_against_current(new_data, current)
        assert any("MISSING STATE: CA" in w for w in warnings)

    def test_detects_new_state(self):
        current = load_current_data()
        new_data = load_current_data()
        new_data["states"]["ZZ"] = {"name": "Fictional", "has_income_tax": True}
        warnings = validate_against_current(new_data, current)
        assert any("NEW STATE: ZZ" in w for w in warnings)

    def test_detects_tax_type_change(self):
        current = load_current_data()
        new_data = load_current_data()
        # Change CA from progressive to flat
        new_data["states"]["CA"]["tax_type"] = "flat"
        warnings = validate_against_current(new_data, current)
        assert any("TAX TYPE CHANGED: CA" in w for w in warnings)

    def test_detects_large_rate_change(self):
        current = load_current_data()
        new_data = load_current_data()
        # Bump CA top rate by 5 percentage points
        ca_brackets = new_data["states"]["CA"]["brackets"]["single"]
        ca_brackets[-1]["rate"] = 0.183  # 18.3% (from 13.3%)
        warnings = validate_against_current(new_data, current)
        assert any("LARGE RATE CHANGE: CA" in w for w in warnings)


class TestBuildScaffold:
    def test_scaffold_has_correct_year(self):
        scaffold = build_scaffold(2099)
        assert scaffold["metadata"]["tax_year"] == 2099

    def test_scaffold_preserves_state_count(self):
        current = load_current_data()
        scaffold = build_scaffold(2099)
        assert len(scaffold["states"]) == len(current["states"])

    def test_scaffold_preserves_federal_brackets(self):
        current = load_current_data()
        scaffold = build_scaffold(2099)
        assert scaffold["federal"]["brackets"] == current["federal"]["brackets"]

    def test_scaffold_metadata_notes_review_needed(self):
        scaffold = build_scaffold(2099)
        assert (
            "Review" in scaffold["metadata"]["notes"] or "review" in scaffold["metadata"]["notes"]
        )
