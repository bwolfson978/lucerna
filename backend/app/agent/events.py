"""What the website assistant sends the browser during a turn, one server-sent event at a
time (POST /api/agent). Each event is a model tagged by ``type``, and a ``part`` event's
part is tagged by ``kind``; ``AgentEvent`` is the union the browser reads, exported to
TypeScript with the other models. ``tests/agent/test_turn_pinned.py`` pins two turns of
them exactly.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel

from app.engine.types import only_when_set
from app.tools.draft import ScenarioDraft
from app.tools.outputs import BrowserResult


def _tag_required(schema: dict[str, Any]) -> None:
    """The tag has a default so code can leave it out, but it is always written."""
    tag = "type" if "type" in schema["properties"] else "kind"
    schema["required"] = [tag, *[k for k in schema.get("required", []) if k != tag]]


class _Tagged(BaseModel):
    model_config = ConfigDict(json_schema_extra=_tag_required)


# --------------------------------------------------------------------------
# Parts: things the assistant asks the page to show
# --------------------------------------------------------------------------


class ScenarioSummaryPart(_Tagged):
    """The scenario is ready to run: the card for the person to check it."""

    kind: Literal["scenario_summary"] = "scenario_summary"
    draft: ScenarioDraft
    draft_hash: str


class SuggestionsPart(_Tagged):
    """Follow-up questions under the reply."""

    kind: Literal["suggestions"] = "suggestions"
    suggestions: list[str]


class McpToolResult(BaseModel):
    """A tools/call result as an MCP App View receives it."""

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    meta: dict[str, Any] | None = only_when_set(alias="_meta")
    content: list[dict[str, Any]]
    structuredContent: dict[str, Any] | None = only_when_set()  # noqa: N815 (MCP's name)
    isError: bool  # noqa: N815 (MCP's name)


class McpAppPart(_Tagged):
    """A tool result rendered by the MCP server's own View (MCP Apps)."""

    kind: Literal["mcp_app"] = "mcp_app"
    resource_uri: str
    tool_name: str
    tool_input: dict[str, Any]
    tool_result: McpToolResult


AgentPart = Annotated[
    ScenarioSummaryPart | SuggestionsPart | McpAppPart, Field(discriminator="kind")
]


# --------------------------------------------------------------------------
# Events
# --------------------------------------------------------------------------


class TextDeltaEvent(_Tagged):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolStartEvent(_Tagged):
    type: Literal["tool_start"] = "tool_start"
    name: str
    status: str


class StatusEvent(_Tagged):
    """The line beside the progress dot moved on (a tool is running, the reply is next)."""

    type: Literal["status"] = "status"
    text: str


class DraftEvent(_Tagged):
    """The scenario changed: the page's draft and what it still needs."""

    type: Literal["draft"] = "draft"
    draft: ScenarioDraft
    missing: list[str]


class ResultEvent(_Tagged):
    """A full result for the page to keep; a what-if's carries the scenario behind it."""

    type: Literal["result"] = "result"
    result_id: str
    label: str
    result: BrowserResult
    draft: ScenarioDraft | None = only_when_set()


class PartEvent(_Tagged):
    type: Literal["part"] = "part"
    part: AgentPart


ErrorCode = Literal["unavailable", "conversation_limit", "daily_limit", "refusal", "too_long"]


class ErrorEvent(_Tagged):
    type: Literal["error"] = "error"
    code: ErrorCode
    message: str


class DoneEvent(_Tagged):
    """The turn is over. ``messages`` is the turn in Messages API format, for the page to
    send back as history; ``trace_id`` names the reply for a rating, when there is one."""

    type: Literal["done"] = "done"
    messages: list[dict[str, Any]]
    trace_id: str | None = only_when_set()


Event = Annotated[
    TextDeltaEvent
    | ToolStartEvent
    | StatusEvent
    | DraftEvent
    | ResultEvent
    | PartEvent
    | ErrorEvent
    | DoneEvent,
    Field(discriminator="type"),
]


class AgentEvent(RootModel[Event]):
    """Any event of a turn, as the browser reads it."""


def wire(event: BaseModel) -> dict[str, Any]:
    """An event as the browser gets it."""
    return event.model_dump(mode="json")
