"""The web assistant's MCP toolbox: tool listing and the browser events tool results become."""

import datetime

import pytest

from app.agent.events import wire
from app.agent.toolbox import (
    STATUS_REPLYING,
    ToolContext,
    open_toolbox,
    status_running,
    status_starting,
)
from app.tools.draft import ScenarioDraft

THIS_YEAR = datetime.date.today().year

SCENARIO = {
    "birth_year": THIS_YEAR - 52,
    "birth_month": 6,
    "filing_status": "married_filing_jointly",
    "spouse_birth_year": THIS_YEAR - 52,
    "spouse_birth_month": 3,
    "current_income": 90000,
    "traditional_balance": 600000,
    "retirement_age": 60,
}


def ctx() -> ToolContext:
    return ToolContext(draft=ScenarioDraft(), start_year=2026)


async def test_lists_only_the_server_tools():
    async with open_toolbox() as toolbox:
        names = [t["name"] for t in toolbox.definitions]
        # The model gets no tool whose job is to draw something.
        assert "show" not in names
        assert {"prepare_scenario", "analyze_roth_conversions", "compare_roth_scenarios"} <= set(
            names
        )
        # The website saves scenarios itself; account tools are for other clients.
        assert not {"save_scenario", "list_saved_scenarios", "open_saved_scenario"} & set(names)
        for tool in toolbox.definitions:
            assert tool["input_schema"]["type"] == "object"
            assert "title" not in tool["input_schema"]


def sent(context: ToolContext) -> list[dict]:
    """The events a tool call queued, as the browser gets them."""
    return [wire(e) for e in context.events]


async def test_mcp_results_become_browser_events():
    context = ctx()
    async with open_toolbox() as toolbox:
        content, is_error = await toolbox.call("prepare_scenario", {"scenario": SCENARIO}, context)
        assert not is_error and content["ready_to_run"]
        assert context.draft.age == 52
        # A complete scenario is put in front of the user without the model asking.
        assert [e["type"] for e in sent(context)] == ["draft", "part"]
        summary = sent(context)[-1]["part"]
        assert summary["kind"] == "scenario_summary"
        assert summary["draft"]["retirement_age"] == 60
        assert summary["draft_hash"] == content["draft_hash"]

        content, is_error = await toolbox.call(
            "analyze_roth_conversions", {"scenario": SCENARIO, "user_confirmed": True}, context
        )
        assert not is_error
        result_event = next(e for e in sent(context) if e["type"] == "result")
        assert result_event["result"]["estimated_lifetime_tax_savings"] > 0
        assert "conversion_curve" not in content  # the model gets the summary only

        content, is_error = await toolbox.call(
            "compare_roth_scenarios",
            {"scenario": SCENARIO, "changes": {"retirement_age": 58}, "label": "Retire at 58"},
            context,
        )
        assert not is_error
        variant = next(
            e for e in sent(context) if e.get("result_id") == content["variant_result_id"]
        )
        assert variant["draft"]["retirement_age"] == 58
        compare_part = sent(context)[-1]["part"]
        assert compare_part["kind"] == "mcp_app"
        assert compare_part["resource_uri"] == "ui://roth-conversions/scenario-compare.html"
        assert context.draft.retirement_age == 60  # a what-if never changes the scenario


async def test_errors():
    context = ctx()
    async with open_toolbox() as toolbox:
        assert (await toolbox.call("nope", {}, context))[1] is True
        assert (await toolbox.call("show", {"kind": "suggestions"}, context))[1] is True
        assert (await toolbox.call("prepare_scenario", {"scenario": {"birth_year": "x"}}, context))[
            1
        ]
        assert sent(context) == []


async def test_an_incomplete_scenario_shows_no_summary():
    context = ctx()
    partial = {k: v for k, v in SCENARIO.items() if k != "retirement_age"}
    async with open_toolbox() as toolbox:
        content, is_error = await toolbox.call("prepare_scenario", {"scenario": partial}, context)
        assert not is_error and not content["ready_to_run"]
        assert [e["type"] for e in sent(context)] == ["draft"]


async def test_ui_tool_results_become_mcp_app_parts():
    context = ctx()
    async with open_toolbox() as toolbox:
        assert toolbox.ui_tools == {
            "prepare_scenario": "ui://roth-conversions/scenario-summary.html",
            "analyze_roth_conversions": "ui://roth-conversions/result-card.html",
            "compare_roth_scenarios": "ui://roth-conversions/scenario-compare.html",
        }
        # This host renders the scenario summary natively, so no View part for it.
        await toolbox.call("prepare_scenario", {"scenario": SCENARIO}, context)
        assert not [e for e in sent(context) if e.get("part", {}).get("kind") == "mcp_app"]
        content, is_error = await toolbox.call(
            "analyze_roth_conversions", {"scenario": SCENARIO, "user_confirmed": True}, context
        )
    assert not is_error
    part = next(e["part"] for e in sent(context) if e.get("part", {}).get("kind") == "mcp_app")
    assert part["resource_uri"] == "ui://roth-conversions/result-card.html"
    assert part["tool_input"]["user_confirmed"] is True
    view_data = part["tool_result"]
    assert view_data["structuredContent"]["result_id"] == content["result_id"]
    # Full results stay with the host; the View gets only its chart series.
    assert set(view_data["_meta"]) == {"lucerna/view"}
    # The model gets the text content, which carries the same summary.
    assert content["estimated_lifetime_tax_savings_todays_dollars"] > 0


class _FakeSession:
    def __init__(self, tools):
        self._tools = tools

    async def list_tools(self):
        from types import SimpleNamespace

        return SimpleNamespace(tools=self._tools)

    async def call_tool(self, name, arguments, meta=None):  # pragma: no cover - not reached
        raise AssertionError("should not be called")


async def test_visibility_scopes_tools_to_model_or_app():
    from mcp.types import Tool

    from app.agent.toolbox import McpToolbox

    schema = {"type": "object", "properties": {}}
    tools = [
        Tool(name="both", inputSchema=schema),
        Tool(name="app_only", inputSchema=schema, _meta={"ui": {"visibility": ["app"]}}),
        Tool(name="model_only", inputSchema=schema, _meta={"ui": {"visibility": ["model"]}}),
    ]
    toolbox = McpToolbox(_FakeSession(tools))
    await toolbox.load()
    names = [t["name"] for t in toolbox.definitions]
    assert "app_only" not in names and {"both", "model_only"} <= set(names)
    # The model can't reach an app-only tool, and a View can't reach a model-only one.
    content, is_error = await toolbox.call("app_only", {}, ctx())
    assert is_error and "Unknown tool" in content["error"]
    import pytest

    with pytest.raises(PermissionError):
        await toolbox.call_from_app("model_only", {})


async def test_http_mode_sends_the_internal_token(monkeypatch):
    """Over HTTP (AGENT_MCP_URL), the agent's calls carry the internal token so the
    server's per-IP limit doesn't count the backend calling itself."""
    from contextlib import asynccontextmanager

    import mcp.client.streamable_http as streamable_http

    from app.agent import toolbox as toolbox_module
    from app.mcp.server import INTERNAL_HEADER

    seen = {}

    @asynccontextmanager
    async def fake_client(url, *, http_client=None, **_):
        seen["url"] = url
        seen["header"] = http_client.headers.get(INTERNAL_HEADER)
        raise RuntimeError("stop here")
        yield  # pragma: no cover

    monkeypatch.setattr(streamable_http, "streamable_http_client", fake_client)
    monkeypatch.setenv("AGENT_MCP_URL", "http://localhost:8000/mcp")
    monkeypatch.setenv("MCP_INTERNAL_TOKEN", "s3cret")
    with pytest.raises(RuntimeError, match="stop here"):
        async with toolbox_module.open_toolbox():
            pass  # pragma: no cover
    assert seen == {"url": "http://localhost:8000/mcp", "header": "s3cret"}


def test_status_line_names_the_tool_while_its_arguments_arrive():
    assert status_starting("analyze_roth_conversions") == "Running the optimizer"
    assert status_starting("a_tool_added_later") == "Working"
    assert STATUS_REPLYING == "Writing a reply"


@pytest.mark.parametrize(
    ("name", "arguments", "line"),
    [
        (
            "analyze_roth_conversions",
            {"scenario": SCENARIO},
            f"Running the optimizer for 2026 to {THIS_YEAR - 52 + 90}",
        ),
        (
            "compare_roth_scenarios",
            {"scenario": SCENARIO, "changes": {"retirement_age": 58}, "label": "Retire at 58"},
            "Comparing with \u201cRetire at 58\u201d",
        ),
        (
            "get_tax_brackets",
            {"filing_status": "single"},
            "Looking up tax brackets for single filers",
        ),
        (
            "get_tax_brackets",
            {"filing_status": "married_filing_jointly", "state": "ca"},
            "Looking up tax brackets for joint filers in California",
        ),
        (
            "explain_methodology",
            {"topic": "irmaa"},
            "Checking the methodology: Medicare Surcharges (IRMAA)",
        ),
        ("prepare_scenario", {"scenario": SCENARIO}, "Updating your scenario"),
    ],
)
def test_status_line_says_what_a_running_tool_is_looking_up(name, arguments, line):
    assert status_running(name, arguments, 2026) == line


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        # Arguments the tool itself will turn down, or that say nothing specific.
        ("analyze_roth_conversions", {"scenario": {"filing_status": "single"}}),
        ("analyze_roth_conversions", {"scenario": {"birth_year": "last spring"}}),
        ("analyze_roth_conversions", None),
        ("compare_roth_scenarios", {"scenario": SCENARIO, "changes": {}}),
        ("compare_roth_scenarios", {"label": "What-if"}),
        ("compare_roth_scenarios", {"label": ["Retire at 58"]}),
        ("get_tax_brackets", {"filing_status": "head_of_household"}),
        ("explain_methodology", {"topic": "astrology"}),
        ("explain_methodology", "irmaa"),
    ],
)
def test_status_line_falls_back_to_the_tool_name_line(name, arguments):
    assert status_running(name, arguments, 2026) == status_starting(name)


def test_status_line_leaves_out_a_state_it_does_not_know():
    line = status_running("get_tax_brackets", {"filing_status": "single", "state": "ZZ"}, 2026)
    assert line == "Looking up tax brackets for single filers"
