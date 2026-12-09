"""Medicare surcharges (IRMAA) with and without the conversions, and how the reasoning
trace describes them."""

from app.engine.cashflow import (
    walk,
)
from app.engine.irmaa import (
    IRMAA_LOOKBACK_YEARS,
    irmaa_tier_index,
)
from app.engine.report.trace import just_under_irmaa_threshold
from app.engine.rules import IrmaaRules
from app.engine.types import (
    IrmaaProjection,
    IrmaaSummary,
    IrmaaYearDetail,
    ScenarioInput,
)


def build_irmaa_projection(
    scenario: ScenarioInput,
    conversions: list[float],
) -> IrmaaProjection | None:
    """Build IRMAA surcharge projection for a given conversion schedule."""
    yearly_detail: list[IrmaaYearDetail] = []
    for flow in walk(scenario, conversions).timeline():
        if flow.irmaa <= 0:
            continue
        rule = flow.rule
        # Income, RMD, conversion and the traditional withdrawal for spending and tax
        magi = rule.tax.agi(flow.taxed_income)
        yearly_detail.append(
            IrmaaYearDetail(
                conversion_year=rule.year,
                surcharge_year=rule.year + IRMAA_LOOKBACK_YEARS,
                surcharge_age=rule.age + IRMAA_LOOKBACK_YEARS,
                magi=round(magi, 2),
                irmaa_annual_cost=round(flow.irmaa, 2),
                irmaa_tier=irmaa_tier_index(
                    rule.tax.rules.irmaa, magi, scenario.filing_status, rule.tax.irmaa_scale
                ),
            )
        )

    if not yearly_detail:
        return None

    total_cost = sum(d.irmaa_annual_cost for d in yearly_detail)
    peak = max(yearly_detail, key=lambda d: d.irmaa_annual_cost)

    return IrmaaProjection(
        yearly_detail=yearly_detail,
        total_irmaa_cost=round(total_cost, 2),
        peak_irmaa_year=peak.surcharge_year,
        peak_irmaa_amount=peak.irmaa_annual_cost,
    )


def irmaa_watch(scenario: ScenarioInput, conversions: list[float]) -> list[int] | None:
    """Years whose income lands just under a Medicare surcharge (IRMAA) threshold it is
    exposed to, or None when no year's income sets anyone's Medicare premium."""
    exposed = [f for f in walk(scenario, conversions).timeline() if f.rule.tax.medicare_people]
    if not exposed:
        return None
    return [
        f.rule.year
        for f in exposed
        if just_under_irmaa_threshold(scenario, f.rule.index, f.rule.tax.agi(f.taxed_income))
    ]


def _year_runs(years: list[int]) -> str:
    """Years as runs: [2029, 2030, 2031, 2035] reads "2029 to 2031 and 2035"."""
    runs: list[list[int]] = []
    for year in years:
        if runs and year == runs[-1][-1] + 1:
            runs[-1].append(year)
        else:
            runs.append([year])
    spans = [str(r[0]) if len(r) == 1 else f"{r[0]} to {r[-1]}" for r in runs]
    return spans[0] if len(spans) == 1 else ", ".join(spans[:-1]) + " and " + spans[-1]


def build_irmaa_summary(
    irmaa: IrmaaRules,
    with_conversion: IrmaaProjection | None,
    without_conversion: IrmaaProjection | None,
    just_under: list[int] | None,
) -> IrmaaSummary | None:
    """Build a human-readable summary of IRMAA impact for the AI explanation layer.

    ``just_under`` is ``irmaa_watch`` of the schedule: None when no one in the household
    is on Medicare in a year whose income sets their premium. Otherwise the summary says
    surcharges were counted, even when none are triggered, so the explanation never has to
    guess whether they were modeled.
    """
    if with_conversion is None and without_conversion is None and just_under is None:
        return None

    summary: dict = {}

    if without_conversion:
        summary["total_irmaa_no_conversion"] = without_conversion.total_irmaa_cost
        summary["peak_irmaa_no_conversion"] = without_conversion.peak_irmaa_amount

    if with_conversion:
        summary["total_irmaa_with_conversion"] = with_conversion.total_irmaa_cost
        summary["peak_irmaa_with_conversion"] = with_conversion.peak_irmaa_amount

    if with_conversion and without_conversion:
        additional = with_conversion.total_irmaa_cost - without_conversion.total_irmaa_cost
        summary["irmaa_additional_cost"] = round(additional, 2)

    summary["explanation"] = _irmaa_explanation(
        irmaa, with_conversion, just_under, _thresholds_passed(with_conversion, without_conversion)
    )
    return IrmaaSummary(**summary)


_ORDINALS = ["first", "second", "third", "fourth", "fifth"]


def _thresholds_passed(
    with_conversion: IrmaaProjection | None, without_conversion: IrmaaProjection | None
) -> dict[int, list[IrmaaYearDetail]]:
    """The years the schedule takes past a surcharge threshold that income without
    conversions stays under, by the highest threshold passed."""
    if with_conversion is None:
        return {}
    without = without_conversion.yearly_detail if without_conversion else []
    tier_without = {d.conversion_year: d.irmaa_tier for d in without}
    passed: dict[int, list[IrmaaYearDetail]] = {}
    for d in with_conversion.yearly_detail:
        if d.irmaa_tier > tier_without.get(d.conversion_year, 0):
            passed.setdefault(d.irmaa_tier, []).append(d)
    return passed


def _passed_sentences(passed: dict[int, list[IrmaaYearDetail]], just_under: list[int]) -> list[str]:
    sentences = []
    for tier, details in sorted(passed.items()):
        years = [d.conversion_year for d in details]
        cost = sum(d.irmaa_annual_cost for d in details)
        sentence = (
            f"Income in {_year_runs(years)} goes past the {_ORDINALS[tier - 1]} surcharge "
            f"threshold, adding ${cost:,.0f} to Medicare premiums"
        )
        if all(year in just_under for year in years):
            sentence += ", and stays just under the next one"
        sentences.append(sentence + ".")
    if passed:
        sentences.append(
            "A surcharge is a flat amount for each threshold passed, not a share of each "
            "extra dollar, so once a year's income is past one, converting more that year "
            "adds no surcharge until the next threshold."
        )
    return sentences


def _irmaa_explanation(
    irmaa: IrmaaRules,
    with_conversion: IrmaaProjection | None,
    just_under: list[int] | None,
    passed: dict[int, list[IrmaaYearDetail]],
) -> str:
    # A projection exists only when some year has a surcharge
    if with_conversion:
        explanation = (
            f"Medicare surcharges (IRMAA) are triggered when income exceeds "
            f"${irmaa.tiers[0].mfj_max:,.0f} (MFJ) "
            f"or ${irmaa.tiers[0].single_max:,.0f} (single). The recommended conversions are projected to incur "
            f"${with_conversion.total_irmaa_cost:,.0f} in total IRMAA surcharges, "
            f"factored into the optimization."
        )
    else:
        explanation = (
            "Medicare surcharges (IRMAA) are counted as a cost of converting. "
            "The recommended conversions are projected to trigger none."
        )
    sentences = _passed_sentences(passed, just_under or [])
    passed_years = {d.conversion_year for details in passed.values() for d in details}
    under_only = [year for year in just_under or [] if year not in passed_years]
    if under_only:
        sentences.append(
            f"Income in {_year_runs(under_only)} stays just under a surcharge threshold."
        )
    return " ".join([explanation, *sentences])
