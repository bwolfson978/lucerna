"""Tools with MCP App Views render through shared components (ui/), natively in the web
app and inside the Views. Their data is typed by the models in app/tools/outputs.py, and
shared/fixtures/view-data.json holds one call of each for the frontend tests. Regenerate
the fixture with `python -m scripts.generate_view_fixtures` after changing a payload."""

import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.tools.outputs import Analysis, ResultView, ScenarioDescription, WhatIf
from scripts.generate_view_fixtures import (
    SCENARIO,
    SOCIAL_SECURITY_OUTPUT,
    SOCIAL_SECURITY_SCENARIO,
)

FIXTURE = Path(__file__).resolve().parents[3] / "shared" / "fixtures" / "view-data.json"


def _payloads(path: Path) -> list[tuple[type[BaseModel], dict]]:
    fixture = json.loads(path.read_text())
    analysis = fixture["analyze_roth_conversions"]
    payloads = [
        (Analysis, analysis["structured_content"]),
        (ResultView, analysis["view_meta"]),
    ]
    if "compare_roth_scenarios" in fixture:
        payloads += [
            (WhatIf, fixture["compare_roth_scenarios"]["structured_content"]),
            (ScenarioDescription, fixture["prepare_scenario"]["structured_content"]),
        ]
    return payloads


@pytest.mark.parametrize("path", [FIXTURE, SOCIAL_SECURITY_OUTPUT], ids=["main", "social"])
def test_fixture_payloads_are_what_the_models_write(path):
    """Each payload reads back through its model unchanged: no key missing, none extra,
    and whole-dollar amounts written as whole numbers. So the fixture the frontend tests
    use has the shape the tools send."""
    for model, payload in _payloads(path):
        written = model.model_validate(payload).model_dump(mode="json")
        assert json.dumps(written) == json.dumps(payload), model.__name__


def test_fixture_is_consistent():
    fixture = json.loads(FIXTURE.read_text())
    analysis = fixture["analyze_roth_conversions"]
    assert analysis["structured_content"]["result_id"] == analysis["result_id"]
    assert fixture["scenario"] == SCENARIO
    view = analysis["view_meta"]
    assert [y["year"] for y in view["bracket_fill"]["years"]] == [
        r["year"] for r in analysis["structured_content"]["schedule_by_year"]
    ]
    assert fixture["prepare_scenario"]["structured_content"]["ready_to_run"] is True


def test_social_security_fixture_shows_its_point():
    """The second fixture is the bracket chart's Social Security case, for stories and
    frontend tests. The benefit's taxable part does grow with the amount converted."""
    fixture = json.loads(SOCIAL_SECURITY_OUTPUT.read_text())
    assert fixture["scenario"] == SOCIAL_SECURITY_SCENARIO
    analysis = fixture["analyze_roth_conversions"]
    points = analysis["view_meta"]["curve"]["points"]
    first_year = [p["taxable_social_security"][0] for p in points if p["conversions"][0] > 0]
    assert points[0]["taxable_social_security"][0] < min(first_year)
    assert any(y["extra_deduction"] > 0 for y in analysis["view_meta"]["bracket_fill"]["years"])


def test_card_button_messages_are_ones_the_agents_handle():
    """Card buttons send these chat messages (ui/src/messages.ts); the prompts and the
    offline model recognize them."""
    from app.agent.prompts import SYSTEM_PROMPT
    from app.mcp.server import INSTRUCTIONS

    messages = (FIXTURE.parents[2] / "ui" / "src" / "messages.ts").read_text()
    assert '"Looks right. Run the numbers."' in messages
    assert "what-if as my scenario" in messages
    assert "Apply to my scenario" in SYSTEM_PROMPT
    assert "Looks right. Run the numbers." in INSTRUCTIONS
