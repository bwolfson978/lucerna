"""GET /health/assistant: can the website assistant reach Claude right now?"""

import asyncio

import pytest

from app.agent.model import ModelUnavailable, set_model_client
from app.api import health


class _Client:
    """A model client whose ``ping`` succeeds, or fails with what it was given."""

    def __init__(self, error: Exception | None = None, hold: asyncio.Event | None = None):
        self.error = error
        self.hold = hold
        self.pings = 0

    async def ping(self) -> None:
        self.pings += 1
        if self.hold:
            await self.hold.wait()
        if self.error:
            raise self.error


@pytest.fixture
def clock(monkeypatch):
    """The module's clock, moved by hand."""
    now = [1_000.0]
    monkeypatch.setattr(health.time, "monotonic", lambda: now[0])
    return now


@pytest.fixture(autouse=True)
def fresh():
    health.forget()
    yield
    health.forget()
    set_model_client(None)


async def test_ok_when_the_model_answers(async_client):
    client = _Client()
    set_model_client(client)
    response = await async_client.get("/health/assistant")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert client.pings == 1


async def test_503_with_the_reason_when_the_model_refuses(async_client):
    set_model_client(_Client(error=ModelUnavailable("401 authentication_error")))
    response = await async_client.get("/health/assistant")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "reason": "401 authentication_error"}


async def test_503_when_no_credentials_are_configured(async_client, monkeypatch):
    set_model_client(None)
    for name in ("ANTHROPIC_API_KEY", "LUCERNA_ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("AGENT_OFFLINE", raising=False)
    response = await async_client.get("/health/assistant")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "reason": "No Anthropic credentials configured",
    }


async def test_a_good_answer_is_reused_for_five_minutes(async_client, clock):
    client = _Client()
    set_model_client(client)
    await async_client.get("/health/assistant")
    clock[0] += health.OK_TTL_S - 1
    assert (await async_client.get("/health/assistant")).status_code == 200
    assert client.pings == 1
    clock[0] += 1
    await async_client.get("/health/assistant")
    assert client.pings == 2


async def test_a_failure_is_reused_for_one_minute_so_a_fix_shows_soon(async_client, clock):
    assert health.FAILED_TTL_S == 60 < health.OK_TTL_S == 300
    broken = _Client(error=ModelUnavailable("401 authentication_error"))
    set_model_client(broken)
    await async_client.get("/health/assistant")
    clock[0] += health.FAILED_TTL_S - 1
    assert (await async_client.get("/health/assistant")).status_code == 503
    assert broken.pings == 1

    # The key is replaced. The old answer still stands until its minute is up.
    fixed = _Client()
    set_model_client(fixed)
    assert (await async_client.get("/health/assistant")).status_code == 503
    clock[0] += 1
    assert (await async_client.get("/health/assistant")).status_code == 200
    assert fixed.pings == 1


async def test_requests_arriving_together_share_one_ping(async_client):
    hold = asyncio.Event()
    client = _Client(hold=hold)
    set_model_client(client)
    requests = [asyncio.create_task(async_client.get("/health/assistant")) for _ in range(5)]
    await asyncio.sleep(0.01)
    hold.set()
    responses = await asyncio.gather(*requests)
    assert [r.status_code for r in responses] == [200] * 5
    assert client.pings == 1


async def test_the_plain_health_check_never_asks_the_model(async_client):
    """Railway watches /health to decide whether a deploy is alive. An Anthropic outage
    must not take the whole service down with it."""
    client = _Client(error=ModelUnavailable("status 529"))
    set_model_client(client)
    response = await async_client.get("/health")
    assert response.status_code == 200
    assert client.pings == 0
