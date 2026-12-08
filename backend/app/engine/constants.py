"""Shared constants for the optimization engine.

Centralizes magic numbers and configuration values that were previously
scattered across multiple modules.
"""

__all__ = [
    "ROUNDING_RESOLUTION",
    "RETIREMENT_SPENDING_RATE",
    "DISPLAY_BRACKET_CAP",
    "NUMERIC_INFINITY",
    "IMPROVEMENT_THRESHOLD",
    "LARGE_BALANCE_THRESHOLD",
    "LARGE_INCOME_VARIATION",
    "HIGH_GROWTH_RATE",
    "LOW_GROWTH_RATE",
    "LONG_RETIREMENT_YEARS",
    "BRACKET_FULL_THRESHOLD",
    "IRMAA_NEAR_THRESHOLD",
    "round_to_resolution",
    "OUTSIDE_TAX_DRAG",
]

# Conversion rounding — all final conversion amounts are rounded to this
# resolution for clean display and to avoid false precision.
ROUNDING_RESOLUTION = 100  # dollars

# Default retirement spending as a fraction of total retirement balance
# (the "4% rule").
RETIREMENT_SPENDING_RATE = 0.04

# Yearly return lost to tax on money invested outside the retirement accounts: about
# 2% of the balance paid out a year as dividends and interest, taxed at about 20%.
# Money in the accounts grows without it, which is what paying a conversion's tax
# from savings buys (see ``formal/lean/Lucerna/TaxPayment.lean``).
OUTSIDE_TAX_DRAG = 0.004

# Display cap for the infinite top tax bracket in visualizations.
# Used in bracket fill analysis and chart rendering.
DISPLAY_BRACKET_CAP = 500_000  # dollars above bracket min

# Large finite number used as a stand-in for infinity in numpy operations
# (np.inf causes issues with some vectorized comparisons).
NUMERIC_INFINITY = 1e18

# Early-stopping threshold for scipy multi-restart optimization.
# If a subsequent restart improves NPV by less than this fraction, stop.
IMPROVEMENT_THRESHOLD = 0.001  # 0.1%

# Sensitivity thresholds used in the reasoning trace.
LARGE_BALANCE_THRESHOLD = 500_000  # dollars
LARGE_INCOME_VARIATION = 50_000  # dollars
HIGH_GROWTH_RATE = 0.08
LOW_GROWTH_RATE = 0.05
LONG_RETIREMENT_YEARS = 30

# Bracket fill analysis: consider a bracket "fully filled" when remaining
# capacity is below this threshold.
BRACKET_FULL_THRESHOLD = 100  # dollars

# Reasoning trace: income within this much below an IRMAA tier boundary counts
# as stopping at that boundary.
IRMAA_NEAR_THRESHOLD = 5_000  # dollars

# Reasoning trace: the traditional balance counts as fully converted when what is
# left after the last conversion is below this share of today's balance.
FULLY_CONVERTED_SHARE = 0.01


def round_to_resolution(amount: float) -> float:
    """Round a dollar amount to the nearest ROUNDING_RESOLUTION."""
    return round(amount / ROUNDING_RESOLUTION) * ROUNDING_RESOLUTION
