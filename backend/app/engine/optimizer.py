import numpy as np
from scipy.optimize import minimize

from app.engine.cashflow import (
    calculate_npv,
    fundable_conversions,
    has_early_spending,
    plan_for,
)
from app.engine.constants import (
    IMPROVEMENT_THRESHOLD,
    ROUNDING_RESOLUTION,
    round_to_resolution,
)
from app.engine.curve_strategy import build_curve_point, generate_conversion_curve
from app.engine.dp import dp_optimize
from app.engine.early_withdrawal import (
    CONVERSION_SEASONING_YEARS,
)
from app.engine.heuristic import greedy_bracket_fill
from app.engine.report.result import build_result
from app.engine.retirement import resolve_states
from app.engine.state_tax import resolve_state_for_year
from app.engine.tax_cost import (
    federal_tax_on_conversion,
    state_tax_on_conversion,
)
from app.engine.types import (
    ConversionCurvePoint,
    OptimizationResult,
    ScenarioInput,
)
from app.engine.year_tax import year_tax


def _objective(x: np.ndarray, scenario: ScenarioInput) -> float:
    """Negative NPV for minimization."""
    return -calculate_npv(scenario, x.tolist())


def _run_scipy(
    scenario: ScenarioInput,
    bounds: list[tuple[float, float]],
    constraints: list[dict],
) -> list[float]:
    """Run scipy SLSQP with multiple restarts. Returns best conversion schedule."""
    n_years = len(scenario.timeline)
    max_balance = scenario.traditional_ira_balance

    greedy = greedy_bracket_fill(scenario)
    uniform = [max_balance / n_years] * n_years
    zero = [0.0] * n_years

    starting_points = [greedy, uniform, zero]
    maxiter = min(200, max(50, 300 // max(1, n_years)))

    best_npv = float("-inf")
    best_conversions = greedy
    had_success = False

    for x0 in starting_points:
        x0_arr = np.array(x0, dtype=float)
        for i, (lo, hi) in enumerate(bounds):
            x0_arr[i] = np.clip(x0_arr[i], lo, hi)
        if np.sum(x0_arr) > max_balance:
            x0_arr = x0_arr * (max_balance / np.sum(x0_arr))

        try:
            result = minimize(
                _objective,
                x0_arr,
                args=(scenario,),
                method="SLSQP",
                bounds=bounds,
                constraints=constraints,
                options={"maxiter": maxiter, "ftol": 1e-8},
            )
            candidate_npv = -result.fun
            if candidate_npv > best_npv:
                if had_success and best_npv > 0:
                    improvement = (candidate_npv - best_npv) / best_npv
                    if improvement < IMPROVEMENT_THRESHOLD:
                        break
                best_npv = candidate_npv
                best_conversions = result.x.tolist()
            if result.success:
                had_success = True
        except Exception:
            continue

    return best_conversions


def _finalize_conversions(
    raw: list[float], max_balance: float, growth_rate: float = 0.0
) -> list[float]:
    """Round to nearest ROUNDING_RESOLUTION, enforce non-negative and within balance."""
    remaining = max_balance
    final = []
    for c in raw:
        c = max(0.0, min(c, remaining))
        c = round_to_resolution(c)
        c = min(c, remaining)
        final.append(c)
        remaining = (remaining - c) * (1 + growth_rate)
    return final


def _build_constrained_params(
    scenario: ScenarioInput,
    prefs,
    unconstrained_conversions: list[float],
) -> tuple[list[tuple[float, float]], list[dict]]:
    """Build scipy bounds and constraints from user preferences."""
    n_years = len(scenario.timeline)
    max_balance = scenario.traditional_ira_balance

    upper = max_balance
    if prefs.max_conversion_per_year is not None:
        upper = min(upper, prefs.max_conversion_per_year)

    bounds = [(0.0, upper) for _ in range(n_years)]

    constraints = [
        {"type": "ineq", "fun": lambda x: max_balance - np.sum(x)},
    ]

    if prefs.max_annual_tax_cost is not None:
        cap = prefs.max_annual_tax_cost
        for t in range(n_years):
            income_t = scenario.timeline[t].gross_income
            filing_status = scenario.filing_status
            yr_state = resolve_state_for_year(scenario.timeline[t].state, scenario.state)
            custom_rate = scenario.custom_state_rate

            def _tax_constraint(
                x,
                _t=t,
                _income=income_t,
                _fs=filing_status,
                _cap=cap,
                _yr_state=yr_state,
                _custom_rate=custom_rate,
                _yt=year_tax(scenario, t),
            ):
                cost = federal_tax_on_conversion(_income, x[_t], _fs, _yt)
                cost += state_tax_on_conversion(_income, x[_t], _yr_state, _fs, _custom_rate, _yt)
                return _cap - cost

            constraints.append({"type": "ineq", "fun": _tax_constraint})

    if prefs.max_conversion_total is not None:
        total_cap = prefs.max_conversion_total
        constraints.append(
            {"type": "ineq", "fun": lambda x, _cap=total_cap: _cap - np.sum(x)},
        )

    if prefs.min_conversion_years is not None:
        min_years = min(prefs.min_conversion_years, n_years)
        total_unconstrained = sum(unconstrained_conversions)
        if total_unconstrained > 0:
            year_indices = sorted(
                range(n_years),
                key=lambda t: scenario.timeline[t].gross_income,
            )
            target_years = year_indices[:min_years]
            floor = total_unconstrained / (min_years * 3)
            floor = min(floor, max_balance / min_years)
            bounds = list(bounds)
            for t in target_years:
                lo, hi = bounds[t]
                bounds[t] = (max(lo, floor), hi)

    return bounds, constraints


def _has_active_preferences(scenario: ScenarioInput) -> bool:
    """Check if any conversion preferences are set."""
    prefs = scenario.conversion_preferences
    if prefs is None:
        return False
    return (
        prefs.max_annual_tax_cost is not None
        or prefs.min_conversion_years is not None
        or prefs.max_conversion_per_year is not None
        or prefs.max_conversion_total is not None
    )


ENVELOPE_SPAN = 0.5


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
    balance = scenario.traditional_ira_balance
    points = []
    for point in curve:
        cap = point.total_cap
        if abs(cap - total) < 1:
            continue
        if envelope and abs(cap - total) <= total * ENVELOPE_SPAN and cap > 0:
            scaled = _finalize_conversions(
                [c * cap / total for c in final_conversions], balance, scenario.real_growth_rate
            )
            fits = abs(sum(scaled) - cap) <= ROUNDING_RESOLUTION * len(scaled)
            if fits and calculate_npv(scenario, scaled) > point.npv + 1.0:
                point = build_curve_point(scenario, cap, scaled)
        points.append(point)
    points.append(build_curve_point(scenario, round(total, 2), list(final_conversions)))
    return sorted(points, key=lambda p: p.total_cap)


def _with_conversion_ladder(scenario: ScenarioInput, conversions: list[float]) -> list[float]:
    """Try converting enough to pay for spending five years later, before 59½.

    A conversion becomes penalty-free money five years on (a Roth conversion
    ladder). The DP only credits that approximately, so this tries ladders of
    several sizes on top of the schedule and keeps the best by exact NPV. Returns
    ``conversions`` itself when nothing beats it.
    """
    if not has_early_spending(scenario):
        return conversions
    plan = plan_for(scenario)
    n_years = plan.n_timeline
    # Spending each year takes from the accounts with the penalty when nothing is converted
    penalized = [flow.trad_draw + flow.roth_draw for flow in plan.no_conversion.timeline()]
    caps: dict[int, float] = {}
    for t in range(n_years - CONVERSION_SEASONING_YEARS):
        later = t + CONVERSION_SEASONING_YEARS
        if penalized[later] > 0 and plan.years[later].penalty_rate > 0:
            caps[t] = penalized[later]
    if not caps:
        return conversions
    retired = [t for t in caps if plan.years[t].budget is not None]
    best, best_npv = conversions, calculate_npv(scenario, conversions)
    for years in {tuple(retired), tuple(caps)}:
        for step in range(1, 11):
            share = step / 10
            candidate = list(conversions)
            for t in years:
                candidate[t] = max(candidate[t], share * caps[t])
            npv = calculate_npv(scenario, candidate)
            if npv > best_npv + 1.0:
                best, best_npv = candidate, npv
    return best


# The search's traditional grid has this many points up to today's balance (see dp.py)
_GRID_POINTS_TO_BALANCE = 160


# A conversion has to earn its place: one that adds less than this per dollar
# converted (a hundredth of a percent) is left out. Real differences are whole
# percentage points of tax, so this only separates "no gain" from "a gain".
_IDLE_GAIN_PER_DOLLAR = 1e-4


def _refine_within_grid(scenario: ScenarioInput, conversions: list[float]) -> list[float]:
    """Settle each year's conversion between the search's grid points, and drop
    conversions that gain nothing.

    The search places every conversion on a grid, about $16,000 apart for a $2.6M
    balance, so a year can sit half a step from where it should. And where a
    household pays the same rate now as later, converting changes nothing, so the
    search has no reason to prefer any amount there and returns an arbitrary one.

    This first leaves out each year's conversion that the plan is no worse without,
    then moves one year at a time up or down by a shrinking step and keeps what the
    exact value prefers, taking the smaller conversion when the two are equal.
    Returns ``conversions`` itself when nothing beats it.
    """
    plan = plan_for(scenario)
    grid_step = scenario.traditional_ira_balance / _GRID_POINTS_TO_BALANCE
    best, best_value = conversions, plan.walk(conversions).value

    def try_move(t: int, amount: float) -> bool:
        nonlocal best, best_value
        candidate = list(best)
        candidate[t] = amount
        value = plan.walk(candidate).value
        change = amount - best[t]
        if change < 0:
            accepted = value >= best_value + _IDLE_GAIN_PER_DOLLAR * change
        else:
            accepted = value > best_value + max(1.0, _IDLE_GAIN_PER_DOLLAR * change)
        if accepted:
            best, best_value = candidate, value
        return accepted

    def drop_idle() -> None:
        # Leaving one out can make another idle, so go round until none is
        for _ in range(plan.n_timeline):
            if not any([best[t] > 0 and try_move(t, 0.0) for t in range(plan.n_timeline)]):
                break

    drop_idle()
    for step in (grid_step, grid_step / 2, grid_step / 4, grid_step / 8):
        if step < ROUNDING_RESOLUTION:
            break
        for _ in range(3):
            moved = False
            for t in range(plan.n_timeline):
                if (
                    best[t] > 0
                    and try_move(t, max(0.0, best[t] - step))
                    or try_move(t, best[t] + step)
                ):
                    moved = True
            if not moved:
                break
    drop_idle()
    return best


# A simpler schedule may give up at most this much of the value, in dollars and as a
# share of the savings over not converting, whichever is smaller
_SIMPLER_COSTS_AT_MOST = 100.0
_SIMPLER_SHARE_OF_SAVINGS = 0.01


def _runs(conversions: list[float]) -> list[list[int]]:
    """The unbroken runs of years with a conversion, as lists of year indexes."""
    runs: list[list[int]] = []
    for t, amount in enumerate(conversions):
        if amount <= 0:
            continue
        if runs and runs[-1][-1] == t - 1:
            runs[-1].append(t)
        else:
            runs.append([t])
    return runs


def _alike_groups(conversions: list[float], step: float) -> list[list[list[int]]]:
    """Each run split into groups of neighboring years whose amounts are within a
    grid step or a tenth of each other."""
    split = []
    for run in _runs(conversions):
        groups = [[run[0]]]
        for t in run[1:]:
            a, b = conversions[t - 1], conversions[t]
            if abs(a - b) <= max(step, 0.1 * max(a, b)):
                groups[-1].append(t)
            else:
                groups.append([t])
        split.append(groups)
    return split


def _strays(conversions: list[float], step: float) -> list[tuple[list[int], list[int]]]:
    """Each stray with the group it could join, last first. A stray is a run after
    the first one, or a group under a grid step that trails a run."""
    strays = []
    runs = _alike_groups(conversions, step)
    for i, groups in enumerate(runs):
        if i > 0:
            strays.append(([t for g in groups for t in g], runs[i - 1][-1]))
        if len(groups) > 1 and max(conversions[t] for t in groups[-1]) < step:
            strays.append((groups[-1], groups[-2]))
    return sorted(strays, key=lambda pair: -pair[0][0])


def _changed(conversions: list[float], years: list[int], change) -> list[float]:
    """``conversions`` with ``change`` applied to the amount in each of ``years``."""
    return [change(c) if t in years else c for t, c in enumerate(conversions)]


class _Simplifier:
    """Keeps the simplest schedule found so far that is worth at least ``floor``."""

    def __init__(self, scenario: ScenarioInput, conversions: list[float]):
        self.plan = plan_for(scenario)
        self.step = scenario.traditional_ira_balance / _GRID_POINTS_TO_BALANCE
        self.best = list(conversions)
        self.value = self.plan.walk(self.best).value
        savings = self.value - self.plan.walk([0.0] * self.plan.n_timeline).value
        allowance = min(_SIMPLER_COSTS_AT_MOST, _SIMPLER_SHARE_OF_SAVINGS * max(savings, 0.0))
        self.floor = self.value - allowance

    def take(self, candidates: list[list[float]], at_least: float) -> bool:
        """Keep the best of ``candidates`` if it is worth at least ``at_least``."""
        value, candidate = max(
            ((self.plan.walk(c).value, c) for c in candidates), key=lambda pair: pair[0]
        )
        if value < at_least:
            return False
        self.best, self.value = candidate, value
        return True

    def fold_strays(self) -> None:
        """Fold each stray into the group before it, or leave it out."""
        for _ in range(len(self.best)):
            for stray, group in _strays(self.best, self.step):
                moved = sum(self.best[t] for t in stray) / len(group)
                dropped = _changed(self.best, stray, lambda c: 0.0)
                folded = _changed(dropped, group, lambda c, moved=moved: c + moved)
                if self.take([dropped, folded], self.floor):
                    break
            else:
                return

    def even_groups(self) -> None:
        """Give each group of alike neighbors their average."""
        for groups in _alike_groups(self.best, self.step):
            for group in groups:
                mean = sum(self.best[t] for t in group) / len(group)
                self.take([_changed(self.best, group, lambda c, mean=mean: mean)], self.floor)

    def tune_groups(self) -> None:
        """Move each group up or down together while the value gains."""
        groups = [g for run in _alike_groups(self.best, self.step) for g in run]
        for size in (self.step, self.step / 2, self.step / 4, self.step / 8):
            if size < ROUNDING_RESOLUTION:
                return
            for group, sign in ((g, s) for g in groups for s in (1, -1)):
                shift = sign * size
                while self.take(
                    [_changed(self.best, group, lambda c, shift=shift: max(0.0, c + shift))],
                    self.value + 1.0,
                ):
                    pass


def _simplify_schedule(scenario: ScenarioInput, conversions: list[float]) -> list[float]:
    """Prefer the simplest of the schedules worth about the same.

    Where converting this year or that one is worth the same to within a few dollars
    (years the tax code treats alike, or a rate now equal to the rate later), the
    search has no reason to prefer one and lands anywhere within its grid steps. The
    schedule then shows uneven amounts in alike years and lone conversions years after
    the main block, which read as a bug.

    This folds stray conversions into the group before them or leaves them out, gives
    neighboring years with similar amounts their average, then moves each such group
    up or down together while the exact value improves, twice over. A change is kept
    only if the schedule stays within a small allowance of the value it started with.
    Returns ``conversions`` itself when nothing simpler fits.
    """
    simplifier = _Simplifier(scenario, conversions)
    for _ in range(2):
        simplifier.fold_strays()
        simplifier.even_groups()
        simplifier.tune_groups()
    return simplifier.best if simplifier.best != list(conversions) else conversions


def optimize(scenario: ScenarioInput) -> OptimizationResult:
    """Find the optimal multi-year conversion schedule."""
    original = scenario
    scenario = resolve_states(scenario)
    len(scenario.timeline)
    max_balance = scenario.traditional_ira_balance

    dp_result = dp_optimize(scenario)
    unconstrained_conversions = dp_result.yearly_conversions
    unconstrained_npv = dp_result.npv

    if _has_active_preferences(scenario):
        prefs = scenario.conversion_preferences
        constrained_bounds, constrained_constraints = _build_constrained_params(
            scenario,
            prefs,
            unconstrained_conversions,
        )
        raw_constrained = _run_scipy(scenario, constrained_bounds, constrained_constraints)
        final_conversions = _finalize_conversions(
            raw_constrained, max_balance, scenario.real_growth_rate
        )
    else:
        final_conversions = unconstrained_conversions

    total_conversion = sum(final_conversions)

    conversion_curve = generate_conversion_curve(scenario, curve_max=total_conversion)

    # Defense-in-depth: the bracket-fill curve evaluates calculate_npv at
    # every cap point, so its peak is always an authoritative NPV value.
    # If it strictly beats the DP result (possible on coarse grids or in
    # edge cases not yet covered by the 2D DP), promote it.
    # Only for unconstrained scenarios — the curve ignores user preferences
    # (max_per_year, tax caps, etc.) and must not override constraint-
    # respecting scipy results.
    if conversion_curve and not _has_active_preferences(scenario):
        best_curve_point = max(conversion_curve, key=lambda p: p.npv)
        current_npv = calculate_npv(scenario, final_conversions)
        if best_curve_point.npv > current_npv + 1.0:
            final_conversions = _finalize_conversions(
                list(best_curve_point.yearly_conversions),
                max_balance,
                scenario.real_growth_rate,
            )
            total_conversion = sum(final_conversions)

    if not _has_active_preferences(scenario):
        laddered = _with_conversion_ladder(scenario, final_conversions)
        if laddered is not final_conversions:
            final_conversions = _finalize_conversions(
                laddered, max_balance, scenario.real_growth_rate
            )
            total_conversion = sum(final_conversions)

        refined = _simplify_schedule(scenario, _refine_within_grid(scenario, final_conversions))
        if refined is not final_conversions:
            final_conversions = _finalize_conversions(
                refined, max_balance, scenario.real_growth_rate
            )
            total_conversion = sum(final_conversions)

    # The answer lists what the account can fund (it is taxed and valued that way)
    final_conversions = fundable_conversions(scenario, final_conversions)
    total_conversion = sum(final_conversions)

    conversion_curve = _with_optimal_schedule(
        scenario,
        conversion_curve,
        final_conversions,
        envelope=not _has_active_preferences(scenario),
    )

    unconstrained = None
    if _has_active_preferences(scenario) and unconstrained_conversions != final_conversions:
        unconstrained = (unconstrained_conversions, unconstrained_npv)
    return build_result(original, scenario, final_conversions, conversion_curve, unconstrained)
