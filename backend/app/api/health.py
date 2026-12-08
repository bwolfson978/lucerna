"""Can the website assistant reach Claude right now?

``GET /health/assistant`` answers 200 when one tiny request to the assistant's model
succeeds, and 503 with the cause when it doesn't. The assistant itself turns a rejected
key, an unpaid account or an outage into a quiet "assistant unavailable" so the rest of
the site keeps working, which also means nobody hears about it. This is where to ask: a
daily GitHub Actions run (``assistant-health.yml``) calls it on production and fails when
the answer is not 200.

It is separate from ``/health`` on purpose. Railway watches that one to decide whether a
deploy is alive, and an Anthropic outage must not take the whole service down with it.

The path is public, so the answer is kept for a while: however often it is called, the
model is asked at most once per ``FAILED_TTL_S``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.agent.model import ModelUnavailable, get_model_client

logger = logging.getLogger(__name__)

router = APIRouter()

# A good answer stands for five minutes. A bad one for one minute, so the check turns
# green soon after the fix and a retry a little later is a real second try.
OK_TTL_S = 300.0
FAILED_TTL_S = 60.0


class AssistantHealth(BaseModel):
    status: Literal["ok", "unavailable"]
    # Why not, as the model client reports it: "401 authentication_error" for a key that
    # has expired or been deleted, "402 billing_error", "APIConnectionError" and so on.
    reason: str | None = None


_answer: AssistantHealth | None = None
_good_until = 0.0
# One request asks; the ones that arrive meanwhile wait for its answer.
_asking = asyncio.Lock()


def forget() -> None:
    """Drop the kept answer (tests)."""
    global _answer, _asking
    _answer = None
    _asking = asyncio.Lock()


async def _ask() -> AssistantHealth:
    try:
        await get_model_client().ping()
    except ModelUnavailable as err:
        logger.warning("assistant health check failed: %s", err)
        return AssistantHealth(status="unavailable", reason=str(err))
    return AssistantHealth(status="ok")


async def assistant_health() -> AssistantHealth:
    global _answer, _good_until
    async with _asking:
        if _answer is None or time.monotonic() >= _good_until:
            _answer = await _ask()
            ttl = OK_TTL_S if _answer.status == "ok" else FAILED_TTL_S
            _good_until = time.monotonic() + ttl
        return _answer


@router.get("/health/assistant", response_model=AssistantHealth, response_model_exclude_none=True)
async def get_assistant_health(response: Response) -> AssistantHealth:
    health = await assistant_health()
    if health.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return health
