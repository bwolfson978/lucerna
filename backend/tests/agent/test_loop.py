"""Agent loop: event stream, tool dispatch, history shape and failure handling."""

import datetime
import json

from app.agent.events import wire
from app.agent.loop import (
    MAX_MODEL_CALLS_PER_TURN,
    build_user_turn,
    count_user_messages,
    last_seen_draft_hash,
    run_turn,
)
from app.agent.prompts import PROMPT_VERSION, SYSTEM_PROMPT
from app.tools import core
from app.tools.draft import ScenarioDraft
from app.tools.models import ScenarioUpdate
from tests.agent.fakes import UNAVAILABLE, ScriptedModelClient, text, tool_use

THIS_YEAR = datetime.date.today().year

READY = {
    "birth_year": THIS_YEAR - 52,
    "birth_month": 6,
    "filing_status": "married_filing_jointly",
    "spouse_birth_year": THIS_YEAR - 52,
    "spouse_birth_month": 3,
    "current_income": 90000,
    "traditional_balance": 600000,
    "retirement_age": 60,
}


async def collect(client, text_in="hello", history=None, draft=None, on_usage=None):
    events = []
    async for event in run_turn(
        client=client,
        history=history or [],
        text=text_in,
        draft=draft or ScenarioDraft(),
        start_year=2026,
        on_usage=on_usage,
    ):
        events.append(wire(event))
    return events


def done_messages(events):
    assert events[-1]["type"] == "done"
    return events[-1]["messages"]


def assert_well_formed(messages):
    """Roles alternate and every tool_use has a matching tool_result next."""
    assert messages[0]["role"] == "user"
    for prev, nxt in zip(messages, messages[1:], strict=False):
        assert prev["role"] != nxt["role"]
        uses = [b["id"] for b in prev["content"] if b.get("type") == "tool_use"]
        if uses:
            results = [b["tool_use_id"] for b in nxt["content"] if b.get("type") == "tool_result"]
            assert results == uses


async def test_text_only_turn_streams_and_returns_history():
    client = ScriptedModelClient([[text("Hi there.")]])
    usage = []
    events = await collect(client, on_usage=lambda model, u: usage.append((model, u)))
    assert [e["type"] for e in events] == ["text_delta", "done"]
    messages = done_messages(events)
    assert messages[0] == {"role": "user", "content": [{"type": "text", "text": "hello"}]}
    assert messages[1]["role"] == "assistant"
    assert client.calls[0]["system"] == SYSTEM_PROMPT
    assert usage and usage[0][0] == "claude-sonnet-5-5"


async def test_full_intake_and_run_flow():
    client = ScriptedModelClient(
        [
            [tool_use("t1", "prepare_scenario", {"scenario": READY})],
            [text("Check your scenario and tap Run the numbers.")],
        ],
        follow_ups=["What if I retire at 58?"],
    )
    events = await collect(client, text_in="I'm 52...")
    # No result yet, and the scenario is waiting to be checked: no follow-up questions.
    assert client.task_calls == []
    types = [e["type"] for e in events]
    assert "draft" in types
    parts = [e["part"]["kind"] for e in events if e["type"] == "part"]
    assert parts == ["scenario_summary"]
    messages = done_messages(events)
    assert_well_formed(messages)
    draft = ScenarioDraft.model_validate(next(e for e in events if e["type"] == "draft")["draft"])

    run_client = ScriptedModelClient(
        [
            [
                tool_use(
                    "t3", "analyze_roth_conversions", {"scenario": READY, "user_confirmed": True}
                )
            ],
            [text("The analysis shows...")],
        ]
    )
    events = await collect(run_client, text_in="Run the numbers", history=messages, draft=draft)
    result_event = next(e for e in events if e["type"] == "result")
    assert isinstance(result_event["result"], dict)  # serialized for the wire
    assert result_event["result"]["estimated_lifetime_tax_savings"] > 0
    json.dumps(events)  # everything is JSON-serializable
    tool_result = done_messages(events)[2]["content"][0]
    assert tool_result["type"] == "tool_result"
    assert result_event["result_id"] in tool_result["content"]


async def test_status_line_follows_the_turn():
    """Each tool call gets its own line once its arguments are in, and the line moves on
    to the reply when the tools have answered."""
    client = ScriptedModelClient(
        [
            [
                text("Let me check both."),
                tool_use("t1", "get_tax_brackets", {"filing_status": "single"}),
                tool_use("t2", "explain_methodology", {"topic": "rmds"}),
            ],
            [text("Here is what I found.")],
        ]
    )
    events = await collect(client)
    assert [e.get("status") or e.get("text") for e in events if e["type"] != "done"] == [
        "Let me check both.",
        "Looking up tax brackets",
        "Checking the methodology",
        "Looking up tax brackets for single filers",
        "Checking the methodology: Required Minimum Distributions",
        "Writing a reply",
        "Here is what I found.",
    ]
    assert [e["type"] for e in events] == [
        "text_delta",
        "tool_start",
        "tool_start",
        "status",
        "status",
        "status",
        "text_delta",
        "done",
    ]


async def test_tool_errors_are_returned_to_the_model():
    client = ScriptedModelClient(
        [
            [
                tool_use(
                    "t1",
                    "analyze_roth_conversions",
                    {"scenario": {"birth_year": THIS_YEAR - 5}, "user_confirmed": True},
                )
            ],
            [text("I need more info.")],
        ]
    )
    events = await collect(client)
    result = done_messages(events)[2]["content"][0]
    assert result["is_error"] is True
    assert "missing" in json.loads(result["content"])["error"]


async def test_model_unavailable_yields_error_and_empty_history():
    events = await collect(ScriptedModelClient([UNAVAILABLE]))
    assert events[0]["type"] == "error" and events[0]["code"] == "unavailable"
    assert done_messages(events) == []


async def test_refusal_drops_the_exchange():
    events = await collect(ScriptedModelClient([([text("partial")], "refusal")]))
    assert any(e["type"] == "error" and e["code"] == "refusal" for e in events)
    assert done_messages(events) == []


async def test_truncated_tool_call_gets_an_error_result():
    client = ScriptedModelClient(
        [
            (
                [tool_use("t1", "prepare_scenario", {"scenario": {"birth_year": THIS_YEAR - 5}})],
                "max_tokens",
            ),
            [text("Sorry, retrying.")],
        ]
    )
    events = await collect(client)
    messages = done_messages(events)
    assert_well_formed(messages)
    assert messages[2]["content"][0]["is_error"] is True
    assert not any(e["type"] == "draft" for e in events)  # the tool never ran


async def test_runaway_tool_loop_is_capped_and_closed():
    turns = [
        [tool_use(f"t{i}", "get_tax_brackets", {"filing_status": "single"})] for i in range(20)
    ]
    client = ScriptedModelClient(turns)
    events = await collect(client)
    messages = done_messages(events)
    assert len(client.calls) == MAX_MODEL_CALLS_PER_TURN
    assert messages[-1]["role"] == "assistant"
    assert_well_formed(messages)


async def test_scenario_state_injected_only_when_draft_changed():
    draft = core.draft_from_scenario(ScenarioUpdate(**READY), 2026)
    turn = build_user_turn("hi", draft, [], 2026)
    assert turn["content"][0]["text"].startswith("<scenario_state>")
    assert turn["content"][-1]["text"] == "hi"

    history = [turn, {"role": "assistant", "content": [text("ok")]}]
    assert last_seen_draft_hash(history) == core.describe_draft(draft, 2026).draft_hash
    assert len(build_user_turn("again", draft, history, 2026)["content"]) == 1

    assert len(build_user_turn("hi", ScenarioDraft(), [], 2026)["content"]) == 1  # nothing entered


def test_history_helpers():
    history = [
        {"role": "user", "content": [text("a")]},
        {"role": "assistant", "content": [tool_use("t1", "get_tax_brackets", {"year": 2026})]},
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}],
        },
        {"role": "assistant", "content": [text("b")]},
        {"role": "user", "content": "plain string"},
    ]
    assert count_user_messages(history) == 2


def test_prompt_rules():
    assert "you should" in SYSTEM_PROMPT  # the rule itself names the phrase to avoid
    assert "—" not in SYSTEM_PROMPT
    assert len(PROMPT_VERSION) == 12


# --- Follow-up questions (app.agent.suggestions) ---------------------------------------


def run_the_numbers(follow_ups=None) -> ScriptedModelClient:
    return ScriptedModelClient(
        [
            [
                tool_use(
                    "t1", "analyze_roth_conversions", {"scenario": READY, "user_confirmed": True}
                )
            ],
            [text("The analysis shows a schedule over eight years.")],
        ],
        follow_ups=follow_ups,
    )


async def result_history() -> tuple[list[dict], ScenarioDraft]:
    """A conversation that already has a result."""
    events = await collect(run_the_numbers(), text_in="Run the numbers")
    draft = ScenarioDraft.model_validate(next(e for e in events if e["type"] == "draft")["draft"])
    return done_messages(events), draft


async def test_follow_up_questions_come_after_the_answer_about_a_result():
    client = run_the_numbers(follow_ups=["What if I retire at 58?", " Why not convert more? "])
    usage = []
    events = await collect(
        client, text_in="Run the numbers", on_usage=lambda model, u: usage.append(model)
    )
    # On screen: the card, the answer, then the chips. Nothing follows the chips but done.
    assert [e["type"] for e in events][-3:] == ["text_delta", "part", "done"]
    assert events[-2]["part"] == {
        "kind": "suggestions",
        "suggestions": ["What if I retire at 58?", "Why not convert more?"],
    }
    # The task model read the scenario, what the person sent and the reply it follows.
    prompt = client.task_calls[0]["prompt"]
    assert '"retirement_age":60' in prompt
    assert "- Run the numbers" in prompt
    assert "The analysis shows a schedule over eight years." in prompt
    # Its cost counts toward the spend cap, and the chips never enter the stored history.
    assert usage == ["claude-sonnet-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
    assert "What if I retire at 58?" not in json.dumps(done_messages(events))


async def test_follow_up_questions_on_a_later_answer_about_the_result():
    history, draft = await result_history()
    client = ScriptedModelClient(
        [
            [tool_use("t2", "explain_methodology", {"topic": "rmds"})],
            [text("Required distributions start at 75 for you.")],
        ],
        follow_ups=["How do RMDs change the schedule?"],
    )
    events = await collect(client, text_in="What about RMDs?", history=history, draft=draft)
    assert events[-2]["part"]["suggestions"] == ["How do RMDs change the schedule?"]
    assert "- Run the numbers\n- What about RMDs?" in client.task_calls[0]["prompt"]


async def test_no_follow_up_questions_when_the_turn_changed_the_scenario():
    history, draft = await result_history()
    client = ScriptedModelClient(
        [
            [tool_use("t2", "prepare_scenario", {"scenario": {**READY, "retirement_age": 58}})],
            [text("Updated. Check your scenario and tap Run the numbers.")],
        ],
        follow_ups=["What if I retire at 56?"],
    )
    events = await collect(client, text_in="Make it 58", history=history, draft=draft)
    assert client.task_calls == []
    assert [e["part"]["kind"] for e in events if e["type"] == "part"] == ["scenario_summary"]


async def test_no_follow_up_questions_when_the_analysis_failed():
    client = ScriptedModelClient(
        [
            [tool_use("t1", "analyze_roth_conversions", {"scenario": {}, "user_confirmed": True})],
            [text("I need a few more details first.")],
        ],
        follow_ups=["What if I retire at 58?"],
    )
    events = await collect(client, text_in="Run the numbers")
    assert client.task_calls == []
    assert [e["type"] for e in events][-2:] == ["text_delta", "done"]


async def test_a_reply_stands_without_follow_up_questions_when_the_task_model_fails():
    for failure in (UNAVAILABLE, RuntimeError("bad schema"), []):
        client = run_the_numbers(follow_ups=failure)
        events = await collect(client, text_in="Run the numbers")
        assert len(client.task_calls) == 1
        assert not [e for e in events if e["type"] == "error"]
        assert "suggestions" not in [e["part"]["kind"] for e in events if e["type"] == "part"]
        assert done_messages(events)[-1]["content"][0]["text"].startswith("The analysis shows")


async def test_unusable_follow_up_questions_are_dropped():
    client = run_the_numbers(
        follow_ups=[
            "",
            "What if I retire at 58?",
            "What if I retire at 58?",
            "x" * 81,
            "A \u2014 B?",
            7,
        ]
        + [f"Question {n}?" for n in range(6)]
    )
    events = await collect(client, text_in="Run the numbers")
    assert events[-2]["part"]["suggestions"] == [
        "What if I retire at 58?",
        "Question 0?",
        "Question 1?",
        "Question 2?",
    ]
