"""The engine's entry point: search for the schedule, then report on it.

``search`` (``app/engine/search/``) finds the schedule worth the most, and
``build_result`` (``app/engine/report/``) describes it. Both walk the plan through the
one year step in ``cashflow.py``.
"""

from app.engine.report.result import build_result
from app.engine.retirement import resolve_states
from app.engine.search import search
from app.engine.types import OptimizationResult, ScenarioInput


def optimize(scenario: ScenarioInput) -> OptimizationResult:
    """Find the optimal multi-year conversion schedule and describe it."""
    resolved = resolve_states(scenario)
    return build_result(scenario, resolved, search(resolved))
