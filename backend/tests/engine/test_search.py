"""Tests for the search's steps that are not covered through whole results."""

from app.engine.cashflow import calculate_npv
from app.engine.search import best_candidate
from app.engine.search.heuristic import Candidate
from app.engine.types import FilingStatus, PlanYear, ScenarioInput


def _scenario() -> ScenarioInput:
    return ScenarioInput(
        age=60,
        filing_status=FilingStatus.SINGLE,
        timeline=[PlanYear(year=2026, gross_income=30_000)],
        traditional_ira_balance=200_000,
        roth_ira_balance=0,
        drawdown_start_age=65,
        planning_horizon_age=90,
        annual_growth_rate=0.05,
    )


class TestBestCandidate:
    """A bracket-fill schedule replaces the current one only when it is worth more
    than a dollar more, so values that differ by rounding never swap schedules."""

    def _pick(self, worth_more_by: float) -> list[float]:
        scenario = _scenario()
        current = [10_000.0]
        npv = calculate_npv(scenario, current) + worth_more_by
        return best_candidate(scenario, current, [Candidate(20_000, [20_000.0], npv)])

    def test_worth_more_than_a_dollar_more_replaces(self):
        assert self._pick(1.5) == [20_000.0]

    def test_worth_exactly_a_dollar_more_keeps(self):
        assert self._pick(1.0) == [10_000.0]

    def test_worth_less_keeps(self):
        assert self._pick(-50.0) == [10_000.0]

    def test_no_candidates_keeps(self):
        scenario = _scenario()
        assert best_candidate(scenario, [10_000.0], []) == [10_000.0]
