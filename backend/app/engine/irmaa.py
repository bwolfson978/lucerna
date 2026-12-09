"""Medicare IRMAA (Income-Related Monthly Adjustment Amount) calculations.

IRMAA adds surcharges to Medicare Part B and Part D premiums when MAGI
exceeds income thresholds. Critically, IRMAA uses MAGI from 2 years prior
to the surcharge year (a Roth conversion in 2026 affects 2028 Medicare costs).

The tiers are in the year's rules (``app.engine.rules``).
"""

from __future__ import annotations

import numpy as np

from app.engine.rules import IrmaaRules
from app.engine.types import FilingStatus

__all__ = [
    "lookback_threshold_scale",
    "MEDICARE_START_AGE",
    "IRMAA_LOOKBACK_YEARS",
    "calculate_irmaa",
    "irmaa_surcharge_loss",
    "vectorized_irmaa_surcharge_loss",
    "irmaa_tier_index",
]

MEDICARE_START_AGE = 65
IRMAA_LOOKBACK_YEARS = 2

_PERSONS = {FilingStatus.MFJ: 2, FilingStatus.SINGLE: 1}


def lookback_threshold_scale(inflation_rate: float) -> float:
    """IRMAA tiers in the surcharge year, relative to the MAGI year that sets them.

    Amounts are in today's dollars (see ``app.engine.inflation``). The tiers rise
    with inflation, and a year's MAGI is compared with the tiers two years later,
    so in that year's dollars they sit two years of inflation higher.
    """
    return (1 + inflation_rate) ** IRMAA_LOOKBACK_YEARS


# Every function takes the year's IRMAA rules, whose tiers give the annual
# surcharge per person on Medicare (for MFJ the household pays it for each
# spouse on Medicare), and ``threshold_scale`` (see ``lookback_threshold_scale``):
# the tiers are multiplied by it before MAGI is compared with them.


def _thresholds(irmaa: IrmaaRules, filing_status: FilingStatus) -> np.ndarray:
    tiers = irmaa.tiers
    return np.array(
        [t.mfj_max if filing_status == FilingStatus.MFJ else t.single_max for t in tiers]
    )


def _costs(irmaa: IrmaaRules) -> np.ndarray:
    return np.array([t.annual_per_person for t in irmaa.tiers])


def irmaa_tier_index(
    irmaa: IrmaaRules, magi: float, filing_status: FilingStatus, threshold_scale: float = 1.0
) -> int:
    """Return the 0-based IRMAA tier index for a given MAGI."""
    idx = int(np.searchsorted(_thresholds(irmaa, filing_status), magi / threshold_scale, "left"))
    return min(idx, len(irmaa.tiers) - 1)


def calculate_irmaa(
    irmaa: IrmaaRules,
    magi: float,
    filing_status: FilingStatus,
    threshold_scale: float = 1.0,
    persons: int | None = None,
) -> float:
    """Annual IRMAA household surcharge for a given MAGI.

    Returns the total annual surcharge for the ``persons`` on Medicare (default: both
    spouses for MFJ, one person for SINGLE). Part B and Part D.
    """
    idx = irmaa_tier_index(irmaa, magi, filing_status, threshold_scale)
    return irmaa.tiers[idx].annual_per_person * _persons(filing_status, persons)


def vectorized_irmaa(
    irmaa: IrmaaRules,
    magis: np.ndarray,
    filing_status: FilingStatus,
    threshold_scale: float = 1.0,
    persons: int | None = None,
) -> np.ndarray:
    """``calculate_irmaa`` for an array of incomes."""
    thresholds = _thresholds(irmaa, filing_status)
    tiers = np.searchsorted(thresholds, np.asarray(magis, dtype=float) / threshold_scale, "left")
    tiers = np.clip(tiers, 0, len(irmaa.tiers) - 1)
    return _costs(irmaa)[tiers] * _persons(filing_status, persons)


def _persons(filing_status: FilingStatus, persons: int | None) -> int:
    return _PERSONS[filing_status] if persons is None else persons


def irmaa_surcharge_loss(
    irmaa: IrmaaRules,
    base_magi: float,
    conversion: float,
    filing_status: FilingStatus,
    threshold_scale: float = 1.0,
    persons: int | None = None,
) -> float:
    """Marginal IRMAA cost of adding `conversion` on top of `base_magi`.

    Step-function: zero unless the conversion crosses an IRMAA tier boundary.
    """
    return calculate_irmaa(
        irmaa, base_magi + conversion, filing_status, threshold_scale, persons
    ) - calculate_irmaa(irmaa, base_magi, filing_status, threshold_scale, persons)


def vectorized_irmaa_surcharge_loss(
    irmaa: IrmaaRules,
    base_magi: float,
    conversions: np.ndarray,
    filing_status: FilingStatus,
    threshold_scale: float = 1.0,
    persons: int | None = None,
) -> np.ndarray:
    """Vectorized marginal IRMAA cost for an array of conversion amounts.

    Used by the DP pre-computation loop. Returns an array of annual IRMAA
    surcharge costs, one per conversion amount.
    """
    thresholds = _thresholds(irmaa, filing_status) * threshold_scale
    persons = _persons(filing_status, persons)

    base_tier = irmaa_tier_index(irmaa, base_magi, filing_status, threshold_scale)
    base_cost = irmaa.tiers[base_tier].annual_per_person

    total_magi = base_magi + conversions
    tier_indices = np.searchsorted(thresholds, total_magi, side="left")
    tier_indices = np.clip(tier_indices, 0, len(irmaa.tiers) - 1)
    return (_costs(irmaa)[tier_indices] - base_cost) * persons
