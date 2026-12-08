"""Model access for the agent loop.

``ModelClient`` is the seam between the loop and the Anthropic API. It offers two
calls:

- ``stream``: one turn of the main model, streamed as text deltas, tool-start
  notices and the final assistant message as plain dicts.
- ``task``: one short structured answer from a small, fast model, for side jobs
  that should not occupy the main model (today: the follow-up questions offered
  under a reply, see ``app.agent.suggestions``).

It also offers ``ping``, one tiny request that proves the credentials still work
(``GET /health/assistant``, see ``app.api.health``).

Tests and offline development swap in other implementations.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Protocol

from app.agent import tracing
from app.config import settings

MODEL = settings().agent_model
EFFORT = settings().agent_effort
MAX_TOKENS = 16000

TASK_MODEL = settings().agent_task_model
TASK_MAX_TOKENS = 1024
# A side job never holds up the turn for long: past this it is dropped.
TASK_TIMEOUT_S = 8.0
# The health check's one-token request. Long enough for a slow day, short enough that the
# check answers well inside a minute even with its one retry.
PING_TIMEOUT_S = 20.0

# Server-side refusal fallback: the API re-runs a declined request on a suitable
# model inside the same call.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class ModelTurn:
    content: list[dict]
    stop_reason: str | None
    usage: dict = field(default_factory=dict)
    model: str = MODEL


@dataclass
class TextDelta:
    text: str


@dataclass
class ToolStart:
    name: str


@dataclass
class Final:
    turn: ModelTurn


StreamEvent = TextDelta | ToolStart | Final


@dataclass
class TaskReply:
    """What the task model returned: the parsed JSON, empty when it gave none."""

    data: dict
    usage: dict = field(default_factory=dict)
    model: str = TASK_MODEL


def api_key() -> str | None:
    """The Anthropic API key.

    ``LUCERNA_ANTHROPIC_API_KEY`` is a fallback for environments that reserve
    ``ANTHROPIC_API_KEY``, such as Claude Code cloud sessions.
    """
    config = settings()
    return config.anthropic_api_key or config.lucerna_anthropic_api_key or None


def has_credentials() -> bool:
    return bool(api_key() or settings().anthropic_auth_token)


class ModelUnavailable(Exception):
    """The model can't be reached (no key, outage, rate limit). The UI keeps the scenario editable and runnable without it."""


class ModelClient(Protocol):
    def stream(
        self, *, system: str, tools: list[dict], messages: list[dict]
    ) -> AsyncIterator[StreamEvent]: ...

    async def task(self, *, system: str, prompt: str, schema: dict) -> TaskReply: ...

    async def ping(self) -> None: ...


class AnthropicModelClient:
    def __init__(self) -> None:
        import anthropic

        self._anthropic = anthropic
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key(),
            timeout=120.0,
            max_retries=2,
            open_telemetry=tracing.anthropic_open_telemetry(),
        )

    async def stream(
        self, *, system: str, tools: list[dict], messages: list[dict]
    ) -> AsyncIterator[StreamEvent]:
        with _outages_as_unavailable(self._anthropic):
            async with self._client.beta.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=system,
                tools=tools,
                messages=messages,
                output_config={"effort": EFFORT},
                cache_control={"type": "ephemeral"},
                betas=[_FALLBACK_BETA],
                fallbacks="default",
            ) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield TextDelta(event.text)
                    elif (
                        event.type == "content_block_start"
                        and event.content_block.type == "tool_use"
                    ):
                        yield ToolStart(event.content_block.name)
                final = await stream.get_final_message()

        usage = final.usage.to_dict(mode="json") if final.usage else {}
        yield Final(
            ModelTurn(
                content=[block.to_dict(mode="json") for block in final.content],
                stop_reason=final.stop_reason,
                usage=usage,
                model=final.model,
            )
        )

    async def task(self, *, system: str, prompt: str, schema: dict) -> TaskReply:
        with _outages_as_unavailable(self._anthropic):
            message = await self._client.with_options(
                timeout=TASK_TIMEOUT_S, max_retries=0
            ).messages.create(
                model=TASK_MODEL,
                max_tokens=TASK_MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": schema},
                },
            )
        # A refusal or a reply cut off at max_tokens leaves no usable JSON.
        text = "".join(block.text for block in message.content if block.type == "text")
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        return TaskReply(
            data=data if isinstance(data, dict) else {},
            usage=message.usage.to_dict(mode="json") if message.usage else {},
            model=message.model,
        )

    async def ping(self) -> None:
        """Ask the assistant's model for one token, to prove that the key is accepted, the
        account can pay and the model is still served. Any refusal raises ModelUnavailable
        with its cause, a 400 included: for this check, down is down."""
        try:
            await self._client.with_options(timeout=PING_TIMEOUT_S, max_retries=1).messages.create(
                model=MODEL,
                max_tokens=1,
                messages=[{"role": "user", "content": "ping"}],
            )
        except self._anthropic.APIStatusError as err:
            raise ModelUnavailable(f"{err.status_code} {err.type}") from err
        except self._anthropic.APIError as err:  # no response at all: network, timeout
            raise ModelUnavailable(type(err).__name__) from err


@contextmanager
def _outages_as_unavailable(anthropic) -> Iterator[None]:
    """Turn the API failures we can't fix from here (no access, rate limit, network,
    timeout, server error) into ModelUnavailable. Anything else is our bug and raises."""
    try:
        yield
    except (
        anthropic.AuthenticationError,
        anthropic.PermissionDeniedError,
        anthropic.RateLimitError,
        anthropic.APIConnectionError,  # includes timeouts
    ) as err:
        raise ModelUnavailable(type(err).__name__) from err
    except anthropic.APIStatusError as err:
        if err.status_code >= 500 or err.status_code == 529:
            raise ModelUnavailable(f"status {err.status_code}") from err
        raise


_default_client: ModelClient | None = None


def get_model_client() -> ModelClient:
    """The process-wide model client. Raises ModelUnavailable when none is configured."""
    global _default_client
    if _default_client is not None:
        return _default_client
    if settings().agent_offline:
        from app.agent.offline import OfflineModelClient

        _default_client = OfflineModelClient()
        return _default_client
    if not has_credentials():
        raise ModelUnavailable("No Anthropic credentials configured")
    _default_client = AnthropicModelClient()
    return _default_client


def set_model_client(client: ModelClient | None) -> None:
    """Override the client (tests, offline development)."""
    global _default_client
    _default_client = client
