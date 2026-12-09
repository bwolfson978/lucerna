"""Two assistant turns on the website, pinned exactly: what the model is sent (its tools,
and the history with each tool result as it reads it) and every event the browser gets.

The model is scripted, so nothing here depends on a model's choices. A failure means the
website's model or its browser is about to receive something different. If that is the
point of your change, run ``python -m pytest tests/agent/test_turn_pinned.py
--snapshot-update`` and review the diff. If you were only restructuring code, the diff
should be empty.
"""

from app.agent.events import wire
from app.agent.loop import run_turn
from app.tools.draft import ScenarioDraft
from tests.agent.fakes import ScriptedModelClient, text, tool_use

# A short plan, to keep the snapshot readable: 62 this year, planning to 75.
SCENARIO = {
    "birth_year": 1964,
    "birth_month": 9,
    "filing_status": "single",
    "current_income": 70_000,
    "traditional_balance": 800_000,
    "roth_balance": 40_000,
    "retirement_age": 65,
    "state": "CO",
    "planning_horizon_age": 75,
}


def outline(value):
    """The keys of a large payload, in order, or how many items a list has. What is inside
    is fixed elsewhere: tool result text by its models (app/tools/outputs.py) and in the
    history below, chart and card data by the fixtures."""
    if isinstance(value, dict):
        return {"keys": list(value)}
    return {"items": len(value)} if isinstance(value, list) else value


def for_snapshot(event: dict) -> dict:
    """An event as sent to the browser, with the full engine result and a View's tool
    result cut down to their outlines."""
    if event["type"] == "result":
        return {**event, "result": outline(event["result"])}
    if event["type"] == "part" and event["part"]["kind"] == "mcp_app":
        tool_result = {key: outline(value) for key, value in event["part"]["tool_result"].items()}
        return {**event, "part": {**event["part"], "tool_result": tool_result}}
    return event


async def turn(client, said: str, history: list[dict], draft: ScenarioDraft) -> list[dict]:
    return [
        wire(event)
        async for event in run_turn(
            client=client, history=history, text=said, draft=draft, start_year=2026
        )
    ]


async def test_a_scenario_is_prepared_then_run_and_compared(pinned, in_2026):
    intake = ScriptedModelClient(
        [
            [tool_use("t1", "prepare_scenario", {"scenario": SCENARIO})],
            [text("Here is your scenario. Check it and run the numbers.")],
        ]
    )
    first = await turn(intake, "I'm 62, single, in Colorado.", [], ScenarioDraft())
    draft = ScenarioDraft.model_validate(next(e for e in first if e["type"] == "draft")["draft"])

    analysis = ScriptedModelClient(
        [
            [
                tool_use(
                    "t2", "analyze_roth_conversions", {"scenario": SCENARIO, "user_confirmed": True}
                )
            ],
            [
                tool_use(
                    "t3",
                    "compare_roth_scenarios",
                    {
                        "scenario": SCENARIO,
                        "changes": {"retirement_age": 63},
                        "label": "Stop at 63",
                    },
                )
            ],
            [text("The analysis shows converting in the years before Social Security starts.")],
        ],
        follow_ups=["What if my investments return 5%?"],
    )
    said = "Looks right. Run the numbers, and compare stopping work at 63."
    second = await turn(analysis, said, first[-1]["messages"], draft)

    assert {
        "tools_the_model_is_given": intake.calls[0]["tools"],
        "first_turn_events": [for_snapshot(event) for event in first],
        "second_turn_events": [for_snapshot(event) for event in second],
    } == pinned
