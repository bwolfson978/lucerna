"""Who pays the tax: what must always be true (formal/lean/Lucerna/TaxPayment.lean).

The Lean model proves three things about a small world with one flat tax rate. A
conversion whose tax comes out of the retirement accounts shows neither a gain nor a
loss, whatever the investment return (`accounts_neutral`). One whose tax is paid
from savings outside the accounts gains exactly the growth of the tax payment that
the accounts shelter and savings would not have had (`savings_gain`), and nothing
if savings grew like the accounts (`savings_neutral`). The earlier valuation broke
this (`old_breaks_neutrality`). And only one withdrawal leaves a given budget after
tax (`gross_up_unique`). These tests replay them against the real engine, along with
the rows of the proposal's "what must always be true" table that they stand for.
"""

import pytest

import app.engine.cashflow as cashflow
from app.engine.cashflow import plan_for
from app.engine.optimizer import calculate_npv, optimize
from app.engine.types import ConversionTaxSource, FilingStatus, PlanYear, ScenarioInput
from app.engine.year_tax import YearTax, year_tax

FLAT_RATE = 0.20


@pytest.fixture
def flat_tax(monkeypatch):
    """Every dollar of income is taxed at one flat rate, in every year."""
    monkeypatch.setattr(YearTax, "federal", lambda self, income: FLAT_RATE * income)
    monkeypatch.setattr(YearTax, "state_tax", lambda self, income: 0.0 * income)
    monkeypatch.setattr(YearTax, "total", lambda self, income: FLAT_RATE * income)


def _retired(**overrides) -> ScenarioInput:
    """A retired household, 60 to 62: past 59½, before Medicare's income lookback and
    RMDs, with the plan ending in its last timeline year."""
    defaults = dict(
        age=60,
        filing_status=FilingStatus.SINGLE,
        timeline=[PlanYear(year=2026 + i, gross_income=10_000, drawdown=50_000) for i in range(3)],
        traditional_ira_balance=1_000_000,
        roth_ira_balance=200_000,
        drawdown_start_age=60,
        planning_horizon_age=62,
        annual_growth_rate=0.07,
    )
    defaults.update(overrides)
    return ScenarioInput(**defaults)


def _working(**overrides) -> ScenarioInput:
    """A working household, 50 to 54, that draws nothing from its accounts."""
    defaults = dict(
        age=50,
        filing_status=FilingStatus.SINGLE,
        timeline=[PlanYear(year=2026 + i, gross_income=100_000) for i in range(5)],
        traditional_ira_balance=600_000,
        roth_ira_balance=50_000,
        drawdown_start_age=55,
        planning_horizon_age=54,
        annual_growth_rate=0.07,
    )
    defaults.update(overrides)
    return ScenarioInput(**defaults)


ACCOUNTS = ConversionTaxSource.ACCOUNTS
SAVINGS = ConversionTaxSource.SAVINGS

RETIRED_SCHEDULES = [[100_000, 0, 0], [50_000, 150_000, 0]]
WORKING_SCHEDULES = [[80_000, 0, 0, 0, 0], [0, 40_000, 0, 120_000, 0]]


def _sheltered_growth(scenario: ScenarioInput, conversions: list[float]) -> float:
    """Today's value of what paying the tax from savings gains at a flat rate: each
    tax payment would have grown at the savings' return, and the money it leaves in
    the accounts grows at the full return (`savings_gain`: a * c * (G - H))."""
    plan = plan_for(scenario)
    return sum(
        flow.conversion_tax_from_savings
        * (plan.discount(flow.rule.index) - plan.outside_discount(flow.rule.index))
        for flow in plan.walk(conversions).timeline()
    )


class TestFlatRate:
    """If every dollar were taxed at one flat rate, moving money between the accounts
    gains nothing by itself. Only what pays the tax can make a difference."""

    @pytest.mark.parametrize("conversions", RETIRED_SCHEDULES)
    def test_paid_from_the_accounts_in_retirement_nothing_is_gained(self, flat_tax, conversions):
        scenario = _retired(conversion_tax_source=ACCOUNTS)
        without = calculate_npv(scenario, [0.0, 0.0, 0.0])
        assert calculate_npv(scenario, conversions) == pytest.approx(without, abs=1.0)

    @pytest.mark.parametrize("conversions", RETIRED_SCHEDULES)
    def test_paid_from_the_accounts_while_working_nothing_is_gained(self, flat_tax, conversions):
        """Past 59½ a working household can take the tax out of the accounts too: a
        withdrawal on top of the conversion pays it, and income still covers spending."""
        scenario = _working(
            age=60,
            timeline=[PlanYear(year=2026 + i, gross_income=100_000) for i in range(3)],
            drawdown_start_age=63,
            planning_horizon_age=62,
            conversion_tax_source=ACCOUNTS,
        )
        without = calculate_npv(scenario, [0.0] * 3)
        assert calculate_npv(scenario, conversions) == pytest.approx(without, abs=1.0)
        for flow in plan_for(scenario).walk(conversions).timeline():
            assert flow.conversion_tax_from_savings == 0
            assert flow.outside == pytest.approx(0.0, abs=0.01)
            if flow.conversion > 0:
                assert flow.trad_draw > 0

    def test_paid_from_the_accounts_before_59_and_a_half_costs_the_penalty(self, flat_tax):
        """The withdrawal that pays the tax is an early one, so the conversion loses
        the 10% penalty on it and gains nothing back."""
        scenario = _working(conversion_tax_source=ACCOUNTS, roth_ira_balance=0)
        conversions = [80_000, 0, 0, 0, 0]
        first = plan_for(scenario).walk(conversions).flows[0]
        assert first.penalty == pytest.approx(0.10 * first.trad_draw, abs=0.01)
        assert first.penalty > 0
        lost = calculate_npv(scenario, [0.0] * 5) - calculate_npv(scenario, conversions)
        assert lost == pytest.approx(first.penalty, rel=0.01)

    def test_before_59_and_a_half_roth_money_that_is_free_to_take_pays_first(self, flat_tax):
        """Roth contributions can come out at any age, so they pay the tax before a
        penalized withdrawal does, and nothing is lost."""
        scenario = _working(conversion_tax_source=ACCOUNTS)
        conversions = [80_000, 0, 0, 0, 0]
        first = plan_for(scenario).walk(conversions).flows[0]
        assert first.roth_free == pytest.approx(FLAT_RATE * 80_000, abs=0.01)
        assert first.penalty == 0
        without = calculate_npv(scenario, [0.0] * 5)
        assert calculate_npv(scenario, conversions) == pytest.approx(without, abs=1.0)

    @pytest.mark.parametrize("growth", [0.03, 0.07, 0.10])
    def test_at_any_investment_return(self, flat_tax, growth):
        scenario = _retired(annual_growth_rate=growth, conversion_tax_source=ACCOUNTS)
        without = calculate_npv(scenario, [0.0, 0.0, 0.0])
        assert calculate_npv(scenario, [200_000, 0, 0]) == pytest.approx(without, abs=1.0)

    @pytest.mark.parametrize(
        "scenario, schedules",
        [(_retired(), RETIRED_SCHEDULES), (_working(), WORKING_SCHEDULES)],
        ids=["retired", "working"],
    )
    def test_paid_from_savings_the_gain_is_the_sheltered_growth(
        self, flat_tax, scenario, schedules
    ):
        """Savings pay the tax, so everything converted stays invested. The gain is
        the growth on the tax payment that savings would have lost to yearly tax,
        and not a dollar more."""
        assert scenario.conversion_tax_source == SAVINGS
        without = calculate_npv(scenario, [0.0] * len(scenario.timeline))
        for conversions in schedules:
            gain = calculate_npv(scenario, conversions) - without
            assert gain > 0
            assert gain == pytest.approx(_sheltered_growth(scenario, conversions), abs=1.0)

    @pytest.mark.parametrize(
        "scenario, schedules",
        [(_retired(), RETIRED_SCHEDULES), (_working(), WORKING_SCHEDULES)],
        ids=["retired", "working"],
    )
    def test_if_savings_grew_like_the_accounts_nothing_is_gained(
        self, flat_tax, monkeypatch, scenario, schedules
    ):
        monkeypatch.setattr(cashflow, "OUTSIDE_TAX_DRAG", 0.0)
        without = calculate_npv(scenario, [0.0] * len(scenario.timeline))
        for conversions in schedules:
            assert calculate_npv(scenario, conversions) == pytest.approx(without, abs=1.0)

    def test_savings_are_never_worth_more_than_the_accounts(self):
        """A dollar outside the accounts is worth a dollar today and a little less
        than an account dollar in every later year."""
        plan = plan_for(_retired(planning_horizon_age=90))
        years = len(plan.years)
        assert plan.outside_discount(years) == pytest.approx(plan.discount(years))
        for t in range(years):
            assert plan.outside_discount(t) < plan.discount(t)
            assert plan.outside_discount(t) > 0.8 * plan.discount(t)


def _after_tax_spending(scenario: ScenarioInput, detail: dict, t: int) -> float:
    """What the household has left to spend in year ``t``: income and withdrawals,
    less the year's whole tax bill (conversion included) and any penalty, plus the
    part of that bill savings outside the accounts paid."""
    taxed = (
        detail["income"]
        + detail["rmd"]
        + detail["conversion"]
        + detail["spending_from_traditional"]
    )
    return (
        detail["income"]
        + detail["rmd"]
        + detail["spending_from_traditional"]
        + detail["spending_from_roth"]
        - detail["early_withdrawal_penalty"]
        - year_tax(scenario, t).total(taxed)
        + detail["tax_paid_from_savings"]
    )


BUDGET = 90_000


@pytest.fixture(scope="module", params=list(ConversionTaxSource))
def retired_couple(request):
    scenario = ScenarioInput(
        age=62,
        filing_status=FilingStatus.MFJ,
        timeline=[PlanYear(year=2026 + i, gross_income=20_000) for i in range(8)],
        traditional_ira_balance=1_800_000,
        roth_ira_balance=150_000,
        drawdown_start_age=62,
        default_drawdown=BUDGET,
        planning_horizon_age=69,
        annual_growth_rate=0.07,
        conversion_tax_source=request.param,
    )
    return scenario, optimize(scenario)


class TestSpendingIsAfterTax:
    """Withdrawals leave the household its budget after every tax bill is paid."""

    def test_without_conversions_each_year_nets_the_budget(self, retired_couple):
        scenario, optimized = retired_couple
        no_conversion = optimized.conversion_curve[0]
        assert no_conversion.total_cap == 0
        for t, detail in enumerate(no_conversion.yearly_detail):
            assert _after_tax_spending(scenario, detail, t) == pytest.approx(BUDGET, abs=2.0)

    def test_a_conversion_year_nets_the_same_budget(self, retired_couple):
        """The conversion's tax comes out of what the scenario names (savings outside
        the accounts, or the accounts), not out of nowhere and not out of what the
        household spends."""
        scenario, optimized = retired_couple
        converting = [
            point for point in optimized.conversion_curve if 200_000 <= point.total_cap <= 900_000
        ]
        assert converting
        for point in converting[::10]:
            assert sum(d["conversion"] for d in point.yearly_detail) > 0
            for t, detail in enumerate(point.yearly_detail):
                assert detail.get("spending_shortfall", 0) == 0
                assert _after_tax_spending(scenario, detail, t) == pytest.approx(BUDGET, abs=2.0)
                paid = detail["tax_paid_from_savings"]
                if scenario.conversion_tax_source == ConversionTaxSource.SAVINGS:
                    assert paid == pytest.approx(detail["tax_cost"], abs=1.0)
                else:
                    assert paid == 0


def test_there_is_no_discount_rate_setting():
    """Amounts are brought back to today at the investment return, so there is no
    discount rate that could make a plan look better or worse. A scenario saved
    with one still loads, and the rate changes nothing."""
    plain = optimize(_retired())
    for rate in (0.03, 0.07):
        saved = optimize(ScenarioInput(**_retired().model_dump(), discount_rate=rate))
        assert saved.yearly_conversions == plain.yearly_conversions
        assert saved.estimated_lifetime_tax_savings == plain.estimated_lifetime_tax_savings


def test_no_withdrawal_is_larger_than_its_account():
    """A household that runs out of traditional money draws on Roth, and nothing goes
    below zero."""
    scenario = _retired(traditional_ira_balance=60_000, roth_ira_balance=400_000)
    optimized = optimize(scenario)
    trad, roth = scenario.traditional_ira_balance, scenario.roth_ira_balance
    for detail in optimized.yearly_detail:
        out_of_trad = detail["rmd"] + detail["conversion"] + detail["spending_from_traditional"]
        assert out_of_trad <= trad + 0.01
        trad = (trad - out_of_trad) * (1 + scenario.real_growth_rate)
        assert detail["spending_from_roth"] <= roth + detail["conversion"] + 0.01
        roth = (roth + detail["conversion"] - detail["spending_from_roth"]) * (
            1 + scenario.real_growth_rate
        )
