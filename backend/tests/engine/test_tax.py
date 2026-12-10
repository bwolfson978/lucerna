"""Tests for the federal tax bracket calculator.

calculate_federal_tax takes gross income and subtracts the standard deduction
internally. Incomes are set relative to the year's rules, so the worked
examples hold for any tax year.
"""

import pytest

from app.engine.rules import rules_for
from app.engine.tax import analyze_bracket_fill, calculate_federal_tax, get_marginal_rate
from app.engine.types import FilingStatus

# Tests use one year's rules, so a new year's file does not move them
RULES = rules_for(2026)


DEDUCTION = RULES.federal.standard_deduction
TOP_OF_10 = {fs: RULES.federal.brackets[fs][0].max for fs in FilingStatus}


class TestCalculateFederalTax:
    def test_zero_income(self):
        assert calculate_federal_tax(RULES.federal, 0) == 0

    def test_below_standard_deduction(self):
        assert calculate_federal_tax(RULES.federal, DEDUCTION[FilingStatus.SINGLE] - 1) == 0

    @pytest.mark.parametrize("status", list(FilingStatus))
    def test_in_10_percent_only(self, status):
        """$3,900 of taxable income, all at 10%."""
        assert calculate_federal_tax(
            RULES.federal, DEDUCTION[status] + 3900, status
        ) == pytest.approx(390)

    @pytest.mark.parametrize("status", list(FilingStatus))
    def test_spanning_10_and_12(self, status):
        """The whole 10% bracket, then $20,000 at 12%."""
        income = DEDUCTION[status] + TOP_OF_10[status] + 20000
        expected = TOP_OF_10[status] * 0.10 + 20000 * 0.12
        assert calculate_federal_tax(RULES.federal, income, status) == pytest.approx(expected)

    def test_mfj_lower_tax_than_single_at_same_income(self):
        """MFJ brackets are wider — same gross income should yield lower tax."""
        income = 100000
        tax_single = calculate_federal_tax(RULES.federal, income, FilingStatus.SINGLE)
        tax_mfj = calculate_federal_tax(RULES.federal, income, FilingStatus.MFJ)
        assert tax_mfj < tax_single


class TestGetMarginalRate:
    def test_below_deduction_is_10_percent(self):
        """Income below standard deduction → taxable = 0 → 10% bracket."""
        rate = get_marginal_rate(RULES.federal, 10000, FilingStatus.SINGLE)
        assert rate == 0.10

    @pytest.mark.parametrize("index,rate", [(1, 0.12), (2, 0.22)])
    def test_inside_a_bracket(self, index, rate):
        bracket = RULES.federal.brackets[FilingStatus.SINGLE][index]
        income = DEDUCTION[FilingStatus.SINGLE] + (bracket.min + bracket.max) / 2
        assert get_marginal_rate(RULES.federal, income, FilingStatus.SINGLE) == rate

    def test_mfj_rate_lower_at_same_income(self):
        """MFJ has wider brackets, so marginal rate may be lower."""
        rate_single = get_marginal_rate(RULES.federal, 100000, FilingStatus.SINGLE)
        rate_mfj = get_marginal_rate(RULES.federal, 100000, FilingStatus.MFJ)
        assert rate_mfj <= rate_single


class TestBracketFill:
    def test_conversion_fills_brackets(self):
        """$20K income + $40K conversion should fill 10% and spill into 12%."""
        results = analyze_bracket_fill(RULES.federal, 20000, 40000, FilingStatus.SINGLE)
        assert len(results) >= 2
        assert results[0].filled_by_income > 0
        assert results[0].filled_by_conversion >= 0
        assert results[1].filled_by_conversion > 0

    def test_zero_conversion(self):
        """Zero conversion should show no conversion fill."""
        results = analyze_bracket_fill(RULES.federal, 50000, 0, FilingStatus.SINGLE)
        for r in results:
            assert r.filled_by_conversion == 0

    def test_bracket_rates_ascending(self):
        """Bracket rates should be in ascending order."""
        results = analyze_bracket_fill(RULES.federal, 50000, 100000, FilingStatus.SINGLE)
        rates = [r.bracket_rate for r in results]
        assert rates == sorted(rates)
