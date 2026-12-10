"""Federal income tax bracket calculations, with the rules in ``app.engine.rules``."""

import numpy as np

from app.engine.constants import DISPLAY_BRACKET_CAP, NUMERIC_INFINITY
from app.engine.rules import FederalRules
from app.engine.types import BracketFillResult, FilingStatus

__all__ = [
    "calculate_federal_tax",
    "get_marginal_rate",
    "vectorized_federal_tax",
    "analyze_bracket_fill",
]


def calculate_federal_tax(
    federal: FederalRules,
    gross_income: float,
    filing_status: FilingStatus = FilingStatus.SINGLE,
) -> float:
    """Calculate federal income tax using progressive brackets.

    Takes gross income and subtracts the standard deduction internally.
    """
    deduction = federal.standard_deduction[filing_status]
    taxable_income = max(0, gross_income - deduction)
    brackets = federal.brackets[filing_status]

    tax = 0.0
    for bracket in brackets:
        if taxable_income <= bracket.min:
            break
        taxable_in_bracket = min(taxable_income, bracket.max) - bracket.min
        tax += taxable_in_bracket * bracket.rate

    return tax


def get_marginal_rate(
    federal: FederalRules,
    gross_income: float,
    filing_status: FilingStatus = FilingStatus.SINGLE,
) -> float:
    """Get the marginal tax rate at a given gross income level."""
    deduction = federal.standard_deduction[filing_status]
    taxable_income = max(0, gross_income - deduction)
    brackets = federal.brackets[filing_status]

    for bracket in brackets:
        if taxable_income >= bracket.min and taxable_income < bracket.max:
            return bracket.rate

    return brackets[-1].rate


def vectorized_federal_tax(
    federal: FederalRules,
    gross_incomes: np.ndarray,
    filing_status: FilingStatus = FilingStatus.SINGLE,
) -> np.ndarray:
    """Calculate federal income tax for an array of gross incomes.

    Vectorized equivalent of calculate_federal_tax for numpy arrays.
    """
    deduction = federal.standard_deduction[filing_status]
    taxable = np.maximum(0.0, gross_incomes - deduction)
    brackets = federal.brackets[filing_status]

    tax = np.zeros_like(taxable)
    for bracket in brackets:
        bracket_max = bracket.max
        # Use a large finite number instead of inf for numpy compatibility
        if bracket_max == float("inf"):
            bracket_max = NUMERIC_INFINITY
        in_bracket = np.minimum(taxable, bracket_max) - bracket.min
        in_bracket = np.maximum(0.0, in_bracket)
        tax += in_bracket * bracket.rate

    return tax


def analyze_bracket_fill(
    federal: FederalRules,
    base_income: float,
    conversion_amount: float,
    filing_status: FilingStatus = FilingStatus.SINGLE,
) -> list[BracketFillResult]:
    """Generate bracket fill analysis for the bracket visualization."""
    deduction = federal.standard_deduction[filing_status]
    base_taxable = max(0, base_income - deduction)
    total_taxable = max(0, base_income + conversion_amount - deduction)
    brackets = federal.brackets[filing_status]

    results = []
    for bracket in brackets:
        if bracket.max == float("inf"):
            capacity = float(DISPLAY_BRACKET_CAP)
        else:
            capacity = bracket.max - bracket.min

        filled_by_income = max(0, min(base_taxable, bracket.max) - bracket.min)
        total_filled = max(0, min(total_taxable, bracket.max) - bracket.min)
        filled_by_conversion = total_filled - filled_by_income
        remaining = max(0, capacity - total_filled)
        tax_in_bracket = total_filled * bracket.rate

        display_max = (
            bracket.max if bracket.max != float("inf") else bracket.min + DISPLAY_BRACKET_CAP
        )

        results.append(
            BracketFillResult(
                bracket_rate=bracket.rate,
                bracket_min=bracket.min,
                bracket_max=display_max,
                bracket_capacity=capacity,
                filled_by_income=filled_by_income,
                filled_by_conversion=filled_by_conversion,
                remaining_capacity=remaining,
                tax_in_bracket=tax_in_bracket,
            )
        )

        if total_taxable <= bracket.max:
            break

    return results
