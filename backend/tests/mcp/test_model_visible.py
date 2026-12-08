"""What a model reads from the MCP server, pinned exactly: the tool list and the text of
each tool's result. Claude, ChatGPT and the website assistant all read these same bytes.

Result text is compact JSON, so the order of its keys and which keys are left out are part
of what the model reads. The snapshots in ``__snapshots__/test_model_visible/`` hold both.

A failure here means every model is about to be told something different. If that is the
point of your change, run ``python -m pytest tests/mcp/test_model_visible.py
--snapshot-update`` and review the diff. If you were only restructuring code, the diff
should be empty.
"""

import json
from unittest.mock import MagicMock

import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import CallToolResult

from app import error_tracking
from app.mcp import server
from app.mcp.limits import AnalysisLimiter, AnalysisLimits, current_caller
from app.mcp.server import mcp
from app.tools import feedback
from scripts.generate_view_fixtures import CHANGES, LABEL, SCENARIO, SOCIAL_SECURITY_SCENARIO
from tests.mcp import test_account

pytestmark = pytest.mark.usefixtures("in_2026")

# Sign-in switched on and an in-memory store, as the account tests set them up.
issuer = test_account.issuer
store = test_account.store

# Retired at 58 on marketplace insurance: withdrawals before 59½ and ACA subsidies, which
# add their own parts to the reasoning.
EARLY_RETIREE = {
    "birth_year": 1968,
    "birth_month": 3,
    "filing_status": "single",
    "current_income": 0,
    "traditional_balance": 1_200_000,
    "roth_balance": 100_000,
    "retirement_age": 58,
    "retirement_spending": 60_000,
    "state": "OR",
    "include_aca": True,
}
# Part-time work on marketplace insurance with a large balance: converting costs some of
# the subsidy now and brings Medicare surcharges later.
LARGE_BALANCE_ON_ACA = {
    "birth_year": 1966,
    "birth_month": 3,
    "filing_status": "single",
    "current_income": 30_000,
    "current_income_end_age": 64,
    "traditional_balance": 2_500_000,
    "retirement_age": 65,
    "include_aca": True,
}
BORN_ONLY = {"birth_year": 1966, "filing_status": "married_filing_jointly"}

CALLS = [
    ("prepare-missing-values", "prepare_scenario", {"scenario": BORN_ONLY}),
    ("prepare-ready", "prepare_scenario", {"scenario": SCENARIO}),
    ("prepare-unknown-state", "prepare_scenario", {"scenario": {**SCENARIO, "state": "ZZ"}}),
    (
        "analyze-not-confirmed",
        "analyze_roth_conversions",
        {"scenario": SCENARIO, "user_confirmed": False},
    ),
    (
        "analyze-missing-values",
        "analyze_roth_conversions",
        {"scenario": BORN_ONLY, "user_confirmed": True},
    ),
    (
        "analyze-married-moving-state",
        "analyze_roth_conversions",
        {"scenario": SCENARIO, "user_confirmed": True},
    ),
    (
        "analyze-social-security",
        "analyze_roth_conversions",
        {"scenario": SOCIAL_SECURITY_SCENARIO, "user_confirmed": True},
    ),
    (
        "analyze-early-retiree-on-aca",
        "analyze_roth_conversions",
        {"scenario": EARLY_RETIREE, "user_confirmed": True},
    ),
    (
        "analyze-large-balance-on-aca",
        "analyze_roth_conversions",
        {"scenario": LARGE_BALANCE_ON_ACA, "user_confirmed": True},
    ),
    (
        "compare-retire-at-62",
        "compare_roth_scenarios",
        {"scenario": SCENARIO, "changes": CHANGES, "label": LABEL},
    ),
    ("brackets-federal", "get_tax_brackets", {"filing_status": "single"}),
    (
        "brackets-state-with-retirement-rule",
        "get_tax_brackets",
        {"filing_status": "married_filing_jointly", "state": "CO"},
    ),
    ("brackets-state-without-tax", "get_tax_brackets", {"filing_status": "single", "state": "TX"}),
    ("brackets-unknown-state", "get_tax_brackets", {"filing_status": "single", "state": "ZZ"}),
    ("methodology-rmds", "explain_methodology", {"topic": "rmds"}),
]


def as_read(result: CallToolResult) -> dict:
    """A tool result as a model reads it: one block of text holding compact JSON.

    Parsing keeps the order of the keys, and writing the parsed value back out gives the
    same text, so pinning the value pins the text byte for byte."""
    [block] = result.content
    data = json.loads(block.text)
    assert json.dumps(data, separators=(",", ":")) == block.text
    return {"is_error": bool(result.isError), "text": data}


async def call(tool: str, arguments: dict | None = None, caller: str | None = None) -> dict:
    # The caller is read in the server's task, which copies the context it starts in.
    token = current_caller.set(caller)
    try:
        async with create_connected_server_and_client_session(mcp) as session:
            return as_read(await session.call_tool(tool, arguments or {}))
    finally:
        current_caller.reset(token)


async def test_tool_list(pinned):
    """Names, titles, descriptions, input schemas, annotations and ``_meta``, as listed."""
    async with create_connected_server_and_client_session(mcp) as session:
        listed = await session.list_tools()
    tools = [
        tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in listed.tools
    ]
    assert tools == pinned


@pytest.mark.parametrize(
    ("tool", "arguments"), [pytest.param(tool, args, id=name) for name, tool, args in CALLS]
)
async def test_result_text(tool, arguments, pinned):
    assert await call(tool, arguments) == pinned


async def test_result_text_at_the_daily_limit(monkeypatch, pinned):
    limits = AnalysisLimits(
        per_anonymous_caller_per_day=0,
        per_user_per_day=100,
        anonymous_per_day=3000,
        max_concurrent=2,
        queue_seconds=10,
    )
    monkeypatch.setattr(server, "_analysis_limiter", AnalysisLimiter(limits))
    # A scenario no other test runs, so its result is not already cached.
    scenario = {**SCENARIO, "traditional_balance": 901_000}
    limited = await call(
        "analyze_roth_conversions",
        {"scenario": scenario, "user_confirmed": True},
        caller="ip:198.51.100.7",
    )
    assert limited == pinned


async def test_feedback_result_text(monkeypatch, pinned):
    monkeypatch.setattr(error_tracking, "_client", MagicMock())
    monkeypatch.setattr(feedback, "limiter", feedback.FeedbackLimiter(per_caller=2, per_day=2))
    assert await call("send_feedback", {"message": "Very clear"}) == pinned(name="sent")
    reported = await call(
        "report_problem",
        {"what_happened": "The chart is blank", "expected": "A chart", "email": "pat@example.com"},
    )
    assert reported == pinned(name="reported-with-email")
    assert await call("send_feedback", {"message": "One more"}) == pinned(name="too-many")


async def test_account_result_text_without_sign_in(issuer, pinned):
    assert await call("list_saved_scenarios", caller="ip:198.51.100.7") == pinned


async def test_account_result_text(issuer, store, pinned):
    saved = await call(
        "save_scenario", {"scenario": SCENARIO, "name": "Moving to Arizona"}, "user:u1"
    )
    assert saved == pinned(name="saved")
    assert await call("list_saved_scenarios", caller="user:u1") == pinned(name="listed")
    saved_id = saved["text"]["saved_id"]
    opened = await call("open_saved_scenario", {"saved_id": saved_id}, "user:u1")
    assert opened == pinned(name="opened")
    missing = await call("open_saved_scenario", {"saved_id": saved_id}, "user:u2")
    assert missing == pinned(name="not-yours")
