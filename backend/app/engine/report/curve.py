"""The conversion curve behind the savings slider: a point for each total, from the
bracket-fill schedules the search valued, with the search's own schedule on it.

Each point's yearly rows come from ``build_year_detail``, the same rows the result
shows, so the slider and the result always agree.
"""

from app.engine.cashflow import calculate_npv
from app.engine.constants import ROUNDING_RESOLUTION
from app.engine.report.year_detail import build_year_detail
from app.engine.search import Searched
from app.engine.search.heuristic import Candidate, candidate
from app.engine.search.steps import finalize_conversions
from app.engine.types import ConversionCurvePoint, ScenarioInput

ENVELOPE_SPAN = 0.5


def curve_point(scenario: ScenarioInput, found: Candidate) -> ConversionCurvePoint:
    """A curve point with the yearly rows for its schedule."""
    yearly_detail, yearly_bracket_fill, total_tax, _ = build_year_detail(
        scenario, found.conversions
    )
    return ConversionCurvePoint(
        total_cap=found.total_cap,
        yearly_conversions=found.conversions,
        yearly_bracket_fill=yearly_bracket_fill,
        yearly_detail=yearly_detail,
        total_tax=round(total_tax, 2),
        npv=found.npv,
        yearly_rmd_amounts=[d.rmd for d in yearly_detail],
    )


def build_curve_point(
    scenario: ScenarioInput, cap: float, conversions: list[float]
) -> ConversionCurvePoint:
    """The curve point for ``conversions`` as the account can fund them."""
    return curve_point(scenario, candidate(scenario, cap, conversions))


def conversion_curve(scenario: ScenarioInput, found: Searched) -> list[ConversionCurvePoint]:
    """The search's candidates as curve points, with its own schedule on the curve."""
    curve = [curve_point(scenario, c) for c in found.candidates]
    return _with_optimal_schedule(
        scenario, curve, found.conversions, envelope=not found.within_limits
    )


def _with_optimal_schedule(
    scenario: ScenarioInput,
    curve: list[ConversionCurvePoint],
    final_conversions: list[float],
    *,
    envelope: bool = True,
) -> list[ConversionCurvePoint]:
    """Put the optimizer's own schedule on the conversion curve.

    The curve strategy builds each point its own way, so near the optimal total its
    points can sit well below the optimizer's answer and the slider dips just beside
    the optimum. The optimal schedule becomes a point of its own, and points near it
    keep whichever is better: their own allocation or the optimal schedule scaled to
    their total (both real allocations of that total). Skipped with ``envelope=False``
    (user preferences), where a scaled-up schedule could break a per-year limit.
    """
    total = sum(final_conversions)
    if not curve or total <= 0:
        return curve
    points = []
    for point in curve:
        cap = point.total_cap
        if abs(cap - total) < 1:
            continue
        if envelope and abs(cap - total) <= total * ENVELOPE_SPAN and cap > 0:
            scaled = finalize_conversions(scenario, [c * cap / total for c in final_conversions])
            fits = abs(sum(scaled) - cap) <= ROUNDING_RESOLUTION * len(scaled)
            if fits and calculate_npv(scenario, scaled) > point.npv + 1.0:
                point = build_curve_point(scenario, cap, scaled)
        points.append(point)
    points.append(build_curve_point(scenario, round(total, 2), list(final_conversions)))
    return sorted(points, key=lambda p: p.total_cap)
