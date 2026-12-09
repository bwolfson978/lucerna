import datetime
import json
import os

# A shell with an Anthropic key needs the models named (app.config); tests never call a
# real model, so placeholders do.
os.environ.setdefault("AGENT_MODEL", "test-agent-model")
os.environ.setdefault("AGENT_TASK_MODEL", "test-task-model")

import pytest
import time_machine
from httpx import ASGITransport, AsyncClient
from syrupy.extensions.json import JSONSnapshotExtension

from app.engine.types import FilingStatus, PlanYear, ScenarioInput
from app.main import app


class OrderedJson(JSONSnapshotExtension):
    """One JSON file per snapshot, with dict keys in the order they were given. syrupy's
    own JSON files sort the keys, and key order is part of the text a model reads."""

    def serialize(self, data, **kwargs):
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


@pytest.fixture
def pinned(snapshot):
    """Compare with a committed snapshot, exactly (``__snapshots__/`` beside the test).
    To change one on purpose, run that test file with ``--snapshot-update`` and review
    the diff: a change that only restructures code leaves it empty."""
    return snapshot.use_extension(OrderedJson)


@pytest.fixture
def in_2026():
    """The tools read today's date for a plan's first year and for when limits reset.
    Pinned output needs a fixed day."""
    with time_machine.travel(datetime.datetime(2026, 6, 15, 12, tzinfo=datetime.UTC)):
        yield


@pytest.fixture
async def async_client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def sample_single_input():
    """Factory — single filer, single-year timeline."""

    def _make(**overrides):
        defaults = dict(
            age=45,
            filing_status=FilingStatus.SINGLE,
            timeline=[PlanYear(year=2026, gross_income=85000)],
            traditional_ira_balance=250000,
            roth_ira_balance=0,
            drawdown_start_age=65,
            planning_horizon_age=90,
            annual_growth_rate=0.07,
        )
        defaults.update(overrides)
        return ScenarioInput(**defaults)

    return _make


@pytest.fixture
def sample_low_income_year(sample_single_input):
    """Factory: one low-income year and a balance large enough that converting pays.

    ``sample_single_input`` earns $85,000 on a $250,000 balance, so its conversions
    would be taxed at more than its later withdrawals and the engine makes none.
    """

    def _make(**overrides):
        defaults = dict(
            timeline=[PlanYear(year=2026, gross_income=20_000)],
            traditional_ira_balance=900_000,
        )
        defaults.update(overrides)
        return sample_single_input(**defaults)

    return _make


@pytest.fixture
def sample_mfj_input():
    """Factory — MFJ, multi-year timeline."""

    def _make(**overrides):
        defaults = dict(
            age=50,
            filing_status=FilingStatus.MFJ,
            timeline=[
                PlanYear(year=2026, gross_income=150000),
                PlanYear(year=2027, gross_income=150000),
            ],
            traditional_ira_balance=500000,
            roth_ira_balance=50000,
            drawdown_start_age=65,
            planning_horizon_age=90,
            annual_growth_rate=0.07,
        )
        defaults.update(overrides)
        return ScenarioInput(**defaults)

    return _make
