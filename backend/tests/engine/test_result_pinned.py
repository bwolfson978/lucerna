"""Whole optimizer results, pinned exactly, for households that reach every part of
the engine: each search step, the constrained solver, ACA, early withdrawals, a state
move and conversion tax paid from the accounts.

A failure here means the engine now answers differently. If that is the point of your
change, run ``python -m pytest tests/engine/test_result_pinned.py --snapshot-update``
and review the diff. If you were only moving code, the diff should be empty.
"""

import hashlib
import json

import pytest

from app.engine.optimizer import optimize
from app.engine.types import (
    ConversionPreferences,
    ConversionTaxSource,
    FilingStatus,
    HealthcareInput,
    PlanYear,
    ScenarioInput,
)
from scripts.generate_landing_situations import SITUATIONS


def _timeline(incomes: list[float]) -> list[PlanYear]:
    return [PlanYear(year=2026 + i, gross_income=v) for i, v in enumerate(incomes)]


HOUSEHOLDS: dict[str, ScenarioInput] = {
    **SITUATIONS,
    "limits": SITUATIONS["before-social-security"].model_copy(
        update={
            "conversion_preferences": ConversionPreferences(
                max_conversion_per_year=60_000, min_conversion_years=3
            )
        }
    ),
    "aca": ScenarioInput(
        age=56,
        filing_status=FilingStatus.MFJ,
        spouse_age=54,
        timeline=_timeline([40_000] * 9 + [58_000] * 12),
        traditional_ira_balance=700_000,
        drawdown_start_age=70,
        planning_horizon_age=90,
        healthcare=HealthcareInput(household_size=2),
        state="CO",
    ),
    "early-spending": ScenarioInput(
        age=50,
        filing_status=FilingStatus.SINGLE,
        timeline=_timeline([0] * 17 + [30_000] * 15),
        traditional_ira_balance=600_000,
        roth_ira_balance=80_000,
        drawdown_start_age=51,
        planning_horizon_age=90,
    ),
    "state-move-accounts-pay": ScenarioInput(
        age=60,
        filing_status=FilingStatus.SINGLE,
        timeline=_timeline([90_000] * 3 + [20_000] * 4 + [45_000] * 15),
        traditional_ira_balance=900_000,
        drawdown_start_age=63,
        planning_horizon_age=90,
        state="CA",
        retirement_state="NV",
        conversion_tax_source=ConversionTaxSource.ACCOUNTS,
    ),
}


def _pinned_form(result: dict) -> dict:
    """The result as stored: every field as is, except the conversion curve (about 4 MB
    per result), which is held by its length and a digest of its exact JSON."""
    curve = json.dumps(result["conversion_curve"], sort_keys=True).encode()
    return result | {
        "conversion_curve": {
            "points": len(result["conversion_curve"]),
            "sha256": hashlib.sha256(curve).hexdigest(),
        }
    }


@pytest.mark.parametrize("name", HOUSEHOLDS)
def test_result(name, pinned):
    assert _pinned_form(optimize(HOUSEHOLDS[name]).model_dump(mode="json")) == pinned
