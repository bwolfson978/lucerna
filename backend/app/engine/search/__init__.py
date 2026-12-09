"""The search layer: finds the conversion schedule worth the most.

The grid search (``dp.py``) proposes a schedule. With the person's limits set, the
solver finds the best schedule within them, and that is the answer. Without limits,
each step in ``STEPS`` takes the schedule and returns a better one, or the same one.

Nothing here builds the result: that is the report layer, which may import this one.
"""

from collections.abc import Callable
from dataclasses import dataclass

from app.engine.cashflow import calculate_npv, fundable_conversions
from app.engine.search.dp import dp_optimize
from app.engine.search.heuristic import Candidate, curve_candidates
from app.engine.search.steps import (
    finalize_conversions,
    has_limits,
    settle,
    solve_within_limits,
    with_conversion_ladder,
)
from app.engine.types import ScenarioInput

Step = Callable[[ScenarioInput, list[float], list[Candidate]], list[float]]


def best_candidate(
    scenario: ScenarioInput, conversions: list[float], candidates: list[Candidate]
) -> list[float]:
    """The best bracket-fill schedule, when it is worth more than a dollar more. Every
    candidate is valued exactly, so this catches what the grid's coarseness misses."""
    if not candidates:
        return conversions
    best = max(candidates, key=lambda c: c.npv)
    if best.npv > calculate_npv(scenario, conversions) + 1.0:
        return list(best.conversions)
    return conversions


STEPS: tuple[Step, ...] = (
    best_candidate,  # the bracket-fill curve
    lambda s, c, _: with_conversion_ladder(s, c),
    lambda s, c, _: settle(s, c),  # between grid points
)


@dataclass(frozen=True)
class Searched:
    """The schedule found, as the account can fund it, and what the report needs."""

    conversions: list[float]
    candidates: list[Candidate]
    within_limits: bool
    # The schedule and value without the person's limits, when they changed the answer
    unconstrained: tuple[list[float], float] | None


def search(scenario: ScenarioInput) -> Searched:
    """Find the schedule worth the most for a scenario whose states are resolved."""
    grid = dp_optimize(scenario)
    limited = has_limits(scenario)
    conversions = grid.yearly_conversions
    if limited:
        conversions = solve_within_limits(scenario, conversions)
    candidates = curve_candidates(scenario, curve_max=sum(conversions))
    for step in () if limited else STEPS:
        changed = step(scenario, conversions, candidates)
        if changed is not conversions:
            conversions = finalize_conversions(scenario, changed)
    # The answer lists what the account can fund (it is taxed and valued that way)
    conversions = fundable_conversions(scenario, conversions)
    unconstrained = None
    if limited and grid.yearly_conversions != conversions:
        unconstrained = (grid.yearly_conversions, grid.npv)
    return Searched(conversions, candidates, limited, unconstrained)
