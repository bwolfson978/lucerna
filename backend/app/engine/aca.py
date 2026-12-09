"""ACA Premium Tax Credit calculator.

Models the interaction between Roth conversions and ACA marketplace subsidies.
Roth conversions increase MAGI, which can reduce or eliminate the premium tax
credit — making the "true cost" of a conversion higher than just the federal
tax. This module calculates that hidden cost.

The poverty line and the applicable percentages are in the year's rules
(``app.engine.rules``).
"""

import numpy as np

from app.engine.irmaa import MEDICARE_START_AGE
from app.engine.rules import RULES
from app.engine.types import FilingStatus, ScenarioInput

__all__ = [
    "aca_coverage_years",
    "federal_poverty_level",
    "calculate_aca_subsidy",
    "calculate_subsidy_loss",
    "vectorized_subsidy_loss",
    "find_subsidy_cliff_income",
    "calculate_combined_marginal_rate",
]


def federal_poverty_level(household_size: int) -> float:
    """Return the 100% FPL for a given household size (48 contiguous states)."""
    line = RULES.aca.poverty_line
    return line.first_person + line.each_additional_person * max(0, household_size - 1)


def _applicable_percentage(income_as_pct_fpl: float) -> float | None:
    """Return the applicable contribution percentage for a given FPL%.

    Returns None if the household is above 400% FPL (no subsidy) or
    below 100% FPL (Medicaid range, not eligible for PTC).
    """
    if income_as_pct_fpl < 100 or income_as_pct_fpl > 400:
        return None

    for band in RULES.aca.applicable_percentages:
        if income_as_pct_fpl <= band.to_percent_of_poverty:
            # Linear interpolation within the band
            fpl_min = band.from_percent_of_poverty
            position = (income_as_pct_fpl - fpl_min) / (band.to_percent_of_poverty - fpl_min)
            return band.start + position * (band.end - band.start)

    return None


def calculate_aca_subsidy(
    magi: float,
    household_size: int,
    monthly_slcsp_premium: float,
) -> float:
    """Calculate the annual ACA premium tax credit (subsidy).

    Args:
        magi: Modified Adjusted Gross Income. For Roth conversion purposes,
              this is gross_income + conversion_amount.
        household_size: Number of people in the tax household.
        monthly_slcsp_premium: Monthly premium for the Second Lowest Cost
                               Silver Plan in the user's area. Users can
                               find this on healthcare.gov or their 1095-A.

    Returns:
        Annual premium tax credit (subsidy). Zero if income is above 400% FPL
        or below 100% FPL, or if the expected contribution exceeds the premium.
    """
    fpl = federal_poverty_level(household_size)
    income_pct_fpl = (magi / fpl) * 100

    applicable_pct = _applicable_percentage(income_pct_fpl)
    if applicable_pct is None:
        return 0.0

    annual_slcsp = monthly_slcsp_premium * 12
    expected_contribution = magi * applicable_pct
    subsidy = max(0.0, annual_slcsp - expected_contribution)

    return subsidy


def calculate_subsidy_loss(
    base_income: float,
    conversion_amount: float,
    household_size: int,
    monthly_slcsp_premium: float,
) -> float:
    """Calculate how much ACA subsidy is lost due to a Roth conversion.

    This is the "hidden cost" of the conversion — the amount by which
    the premium tax credit decreases when MAGI increases by the
    conversion amount.

    Returns:
        The dollar amount of annual subsidy lost (>= 0).
    """
    subsidy_without = calculate_aca_subsidy(
        base_income,
        household_size,
        monthly_slcsp_premium,
    )
    subsidy_with = calculate_aca_subsidy(
        base_income + conversion_amount,
        household_size,
        monthly_slcsp_premium,
    )
    return max(0.0, subsidy_without - subsidy_with)


def vectorized_aca_subsidy(
    magis: np.ndarray,
    household_size: int,
    monthly_slcsp_premium: float,
) -> np.ndarray:
    """``calculate_aca_subsidy`` for an array of incomes."""
    fpl = federal_poverty_level(household_size)
    annual_slcsp = monthly_slcsp_premium * 12
    magis = np.asarray(magis, dtype=float)
    pct_fpls = (magis / fpl) * 100
    subsidies = np.zeros_like(magis)

    for band in reversed(RULES.aca.applicable_percentages):
        # Reversed, so an income on a band boundary takes the lower band, as the
        # scalar version does
        fpl_min, fpl_max = band.from_percent_of_poverty, band.to_percent_of_poverty
        mask = (pct_fpls >= fpl_min) & (pct_fpls <= fpl_max)
        if not np.any(mask):
            continue
        position = (pct_fpls[mask] - fpl_min) / (fpl_max - fpl_min)
        applicable_pct = band.start + position * (band.end - band.start)
        expected_contribution = magis[mask] * applicable_pct
        subsidies[mask] = np.maximum(0.0, annual_slcsp - expected_contribution)

    # No credit under 100% of the poverty level (Medicaid range) or over 400%
    return np.where((pct_fpls >= 100) & (pct_fpls <= 400), subsidies, 0.0)


def vectorized_subsidy_loss(
    base_income: float,
    conversion_amounts: np.ndarray,
    household_size: int,
    monthly_slcsp_premium: float,
) -> np.ndarray:
    """Vectorized version of calculate_subsidy_loss for numpy arrays.

    Computes subsidy loss for a single base_income across many conversion
    amounts simultaneously.
    """
    sub_without = calculate_aca_subsidy(base_income, household_size, monthly_slcsp_premium)
    subs_with = vectorized_aca_subsidy(
        base_income + np.asarray(conversion_amounts, dtype=float),
        household_size,
        monthly_slcsp_premium,
    )
    return np.maximum(0.0, sub_without - subs_with)


def find_subsidy_cliff_income(
    household_size: int,
) -> float:
    """Return the income at which ACA subsidies drop to zero (400% FPL)."""
    return federal_poverty_level(household_size) * 4.0


def calculate_combined_marginal_rate(
    base_income: float,
    conversion_amount: float,
    household_size: int,
    monthly_slcsp_premium: float,
    filing_status: FilingStatus,
) -> float:
    """Calculate the combined marginal rate including federal tax + ACA subsidy loss.

    This is the ACA-specific "true cost" as a percentage of the conversion
    amount: (federal_tax + subsidy_loss) / conversion_amount.

    Note: This differs from ``tax_cost.combined_marginal_rate`` which computes
    federal + state marginal rates (without ACA). Use this function when you
    need the ACA-aware cost; use ``tax_cost.combined_marginal_rate`` when you
    need the federal + state marginal rate.
    """
    if conversion_amount <= 0:
        return 0.0

    from app.engine.tax_cost import federal_tax_on_conversion

    fed_cost = federal_tax_on_conversion(base_income, conversion_amount, filing_status)

    subsidy_loss = calculate_subsidy_loss(
        base_income,
        conversion_amount,
        household_size,
        monthly_slcsp_premium,
    )

    return (fed_cost + subsidy_loss) / conversion_amount


def aca_coverage_years(scenario: ScenarioInput) -> set[int]:
    """Calendar years the household buys marketplace coverage.

    Explicit ``aca_coverage_years`` win. With ``has_employer_coverage_after``,
    every year before employer coverage resumes (a gap that starts now).
    Otherwise every year whose income alone is at or below 400% of the federal
    poverty level: a year above it gets no subsidy with or without a conversion
    (and is usually a working year with employer coverage), so leaving it out
    changes no result and keeps it out of the ACA summary. Medicare replaces
    marketplace coverage at 65 in every case.
    """
    hc = scenario.healthcare
    if hc is None:
        return set()

    before_medicare = {
        y.year for t, y in enumerate(scenario.timeline) if scenario.age + t < MEDICARE_START_AGE
    }
    if hc.aca_coverage_years is not None:
        return set(hc.aca_coverage_years) & before_medicare
    if hc.has_employer_coverage_after is not None:
        return {y for y in before_medicare if y < hc.has_employer_coverage_after}
    cliff = find_subsidy_cliff_income(hc.household_size)
    return {
        y.year for y in scenario.timeline if y.year in before_medicare and y.gross_income <= cliff
    }
