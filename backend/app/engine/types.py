from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.engine.inflation import fixed_dollar_scale, real_rate


class WrittenWhole(BaseModel):
    """A model the server writes with every field in it. Its JSON Schema, and so the
    generated TypeScript, lists a field with a default as always present."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class FilingStatus(StrEnum):
    SINGLE = "single"
    MFJ = "married_filing_jointly"


class ConversionTaxSource(StrEnum):
    """What pays the tax on a conversion."""

    # Money outside the retirement accounts: income, cash or other savings
    SAVINGS = "savings"
    # A larger withdrawal from the retirement accounts in the year of the conversion
    ACCOUNTS = "accounts"


class PlanYear(BaseModel):
    """A single year in the planning timeline. Amounts are in today's dollars."""

    year: int
    gross_income: float = Field(ge=0)
    drawdown: float | None = Field(
        default=None,
        ge=0,
        description=(
            "What comes out of the accounts this year before tax, with no conversion. "
            "The year's budget is what that and the income leave after tax. "
            "None = the scenario's spending rule from drawdown_start_age on."
        ),
    )
    notes: str = Field(default="", description="Optional user notes for this year")
    state: str | None = Field(
        default=None, description="State override for this year. None = use scenario default."
    )
    social_security: float | None = Field(
        default=None,
        ge=0,
        description=(
            "Part of gross_income that is Social Security benefits. Only the taxable "
            "part (up to 85%) is taxed federally, and most states don't tax it."
        ),
    )


# Backward-compat alias — remove once all callers are updated
YearlyIncome = PlanYear


class ConversionPreferences(BaseModel):
    """Optional user constraints on the conversion schedule."""

    max_annual_tax_cost: float | None = Field(
        default=None, ge=0, description="Maximum tax the user can pay per year on conversions"
    )
    min_conversion_years: int | None = Field(
        default=None,
        ge=1,
        le=15,
        description="Minimum number of years to spread conversions across",
    )
    max_conversion_per_year: float | None = Field(
        default=None, ge=0, description="Maximum conversion amount in any single year"
    )
    max_conversion_total: float | None = Field(
        default=None, ge=0, description="Maximum total conversion across all years"
    )


class HealthcareInput(BaseModel):
    """ACA marketplace healthcare inputs for subsidy-aware optimization.

    Most users know their household size. The SLCSP premium can be looked
    up on healthcare.gov — we provide a reasonable default (~$620/month
    for a single 40-year-old, 2026 national average estimate) so users
    can get started immediately and refine later.
    """

    household_size: int = Field(
        default=1, ge=1, description="Number of people in the tax household"
    )
    monthly_slcsp_premium: float = Field(
        default=620.0,
        ge=0,
        description=(
            "Monthly premium for the Second Lowest Cost Silver Plan. "
            "Look this up on healthcare.gov or your 1095-A form."
        ),
    )
    aca_coverage_years: list[int] | None = Field(
        default=None,
        description=(
            "Calendar years when ACA marketplace coverage is needed. "
            "If not provided, defaults to the years before 65 whose income is at or "
            "below 400% of the federal poverty level (above it there is no subsidy)."
        ),
    )
    has_employer_coverage_after: int | None = Field(
        default=None,
        description=(
            "Calendar year when employer coverage resumes. ACA subsidy "
            "impact is only modeled for years before this. If not provided, "
            "ACA impact is modeled for all timeline years."
        ),
    )


class ScenarioInput(BaseModel):
    """All inputs needed to run the multi-year optimization."""

    # Personal
    age: int = Field(ge=0, le=120, description="Age in the plan's first year")
    filing_status: FilingStatus
    spouse_age: int | None = Field(
        default=None,
        ge=0,
        le=120,
        description="Spouse's age in the plan's first year (joint filers). None = same as `age`.",
    )
    birth_month: int | None = Field(
        default=None,
        ge=1,
        le=12,
        description="Month the owner was born (1-12), for the year they reach 59½. None = midyear.",
    )

    # Planning timeline (replaces income_timeline)
    timeline: list[PlanYear] = Field(
        min_length=1,
        description=(
            "Year-by-year plan. gross_income is the year's income before any conversion. "
            "drawdown (if set) is what comes out of the accounts that year before tax. "
            "The optimizer finds the best conversion schedule across all years."
        ),
    )

    # Retirement accounts
    traditional_ira_balance: float = Field(
        ge=0, description="Traditional IRA + rollover 401k balance"
    )
    roth_ira_balance: float = Field(default=0, ge=0, description="Existing Roth IRA balance")

    # Drawdown parameters (with defaults)
    drawdown_start_age: int = Field(
        default=65,
        ge=1,
        le=120,
        description=(
            "Age from which the accounts fund spending and the tax on it. Before it the "
            "household lives on income and savings outside the accounts."
        ),
    )
    conversion_tax_source: ConversionTaxSource = Field(
        default=ConversionTaxSource.SAVINGS,
        description=(
            "What pays the tax on conversions: 'savings' (money outside the retirement "
            "accounts, so the whole amount converted stays invested) or 'accounts' (a larger "
            "withdrawal from the retirement accounts that year, with the early withdrawal "
            "penalty before 59½)."
        ),
    )
    default_drawdown: float | None = Field(
        default=None,
        ge=0,
        description=(
            "Yearly household spending after tax, from drawdown_start_age on. Income covers "
            "part of it and the accounts the rest, plus the year's tax. Defaults to the 4% rule."
        ),
    )
    planning_horizon_age: int = Field(
        default=90,
        ge=50,
        le=120,
        description="Age at end of plan. Traditional money left is valued at that year's marginal rate.",
    )

    # Investment return, as usually quoted: before inflation. It is also what brings
    # amounts back to today. Money outside the accounts earns it less the yearly tax
    # on its returns (``OUTSIDE_TAX_DRAG``).
    annual_growth_rate: float = Field(default=0.07, description="Yearly investment return")
    inflation_rate: float = Field(
        default=0.0,
        ge=0,
        le=0.15,
        description=(
            "Yearly inflation. Amounts are in today's dollars; the engine turns the return "
            "into an after-inflation rate and shrinks thresholds the law doesn't index. "
            "0 means no inflation."
        ),
    )

    # Conversion preferences (optional constraints)
    conversion_preferences: ConversionPreferences | None = None

    # Healthcare / ACA subsidy inputs (optional — enables subsidy-aware optimization)
    healthcare: HealthcareInput | None = None

    # State tax inputs (optional — enables state tax modeling)
    state: str | None = Field(
        default=None,
        description="Default state of residence for working years. None = federal only.",
    )
    retirement_state: str | None = Field(
        default=None,
        description="State of residence in retirement. Defaults to `state` if not set.",
    )
    custom_state_rate: float | None = Field(
        default=None,
        ge=0,
        le=0.20,
        description="Custom flat state tax rate (used when state='custom')",
    )

    @property
    def real_growth_rate(self) -> float:
        """Investment return after inflation, which balances grow at in today's dollars."""
        return real_rate(self.annual_growth_rate, self.inflation_rate)

    def people_at_least(self, age: int, t: int) -> int:
        """How many people in the household are at least ``age`` in plan year ``t``."""
        count = int(self.age + t >= age)
        if self.filing_status == FilingStatus.MFJ:
            spouse = self.age if self.spouse_age is None else self.spouse_age
            count += int(spouse + t >= age)
        return count

    def fixed_dollar_scale(self, t: float) -> float:
        """Today's value, in plan year ``t``, of a dollar amount fixed in law."""
        return fixed_dollar_scale(self.inflation_rate, t)


class BracketFillResult(BaseModel):
    """How a single tax bracket is filled by income and conversion."""

    bracket_rate: float
    bracket_min: float
    bracket_max: float
    bracket_capacity: float
    filled_by_income: float
    filled_by_conversion: float
    remaining_capacity: float
    tax_in_bracket: float


class ScenarioComparison(WrittenWhole):
    """A single scenario for comparison (no conversion, optimal, full, etc.)."""

    label: str
    conversion_amount: float
    npv: float
    tax_on_conversion: float
    difference_from_optimal: float
    estimated_savings: float = 0.0
    yearly_conversions: list[float] = Field(default_factory=list)
    years: list[int] = Field(default_factory=list)


class AcaSubsidyDetail(BaseModel):
    """Per-year ACA subsidy impact for a given conversion schedule."""

    year: int
    magi_without_conversion: float
    magi_with_conversion: float
    subsidy_without_conversion: float
    subsidy_with_conversion: float
    subsidy_lost: float
    federal_tax_cost: float
    combined_cost: float
    combined_marginal_rate: float
    income_pct_fpl: float
    hits_cliff: bool


class IrmaaYearDetail(BaseModel):
    """Per-year IRMAA surcharge detail for a given conversion schedule."""

    conversion_year: int
    surcharge_year: int
    surcharge_age: int
    magi: float
    irmaa_annual_cost: float
    irmaa_tier: int


class IrmaaProjection(BaseModel):
    """Summary of projected IRMAA surcharges across the timeline."""

    yearly_detail: list[IrmaaYearDetail]
    total_irmaa_cost: float
    peak_irmaa_year: int
    peak_irmaa_amount: float


def _only_when_set(**kwargs):
    """A field the server leaves out of a row or summary when it has nothing to say."""
    return Field(default=None, exclude_if=lambda value: value is None, **kwargs)


class YearDetail(BaseModel):
    """One year of a conversion schedule, as the engine works it out."""

    year: int
    income: float
    rmd: float
    conversion: float
    # After-tax spending the household funds this year (None while working), and the
    # withdrawals that pay for it and for the year's tax
    spending: float | None
    spending_from_traditional: float
    spending_from_roth: float
    spending_shortfall: float
    early_withdrawal_penalty: float
    # The year's whole income tax bill, and the conversion's part of it
    total_tax: float
    tax_cost: float
    federal_tax_cost: float
    state_tax_cost: float
    tax_paid_from_savings: float
    effective_rate: float
    # What the federal brackets apply to, conversion and withdrawals included
    taxable_income: float
    # Under the standard deduction the conversion is not taxed federally at all ("0%")
    marginal_bracket: str
    state_marginal_rate: float
    irmaa_cost: float
    irmaa_tier: int
    # Marketplace years only
    subsidy_lost: float | None = _only_when_set()
    combined_cost: float | None = _only_when_set()
    combined_rate: float | None = _only_when_set()


class TimelineChartRow(BaseModel):
    """A year of the income timeline chart: income, RMD and conversion stacked, with the
    year's bracket tops."""

    year: int
    income: float
    rmd: float
    conversion: float
    bracket_boundaries: list[float]


class BracketTaxed(BaseModel):
    bracket: str
    amount_taxed: int
    tax: int


class CostOfConvertingMore(BaseModel):
    """What $1,000 more would cost in the first conversion year, bracket by bracket.
    Every rate in it is a real federal bracket, never a blend."""

    year: int
    extra_conversion: int
    additional_tax: int
    federal_tax_by_bracket: list[BracketTaxed]
    state_tax: int | None = _only_when_set()
    schedule_stops_in_bracket: str | None = _only_when_set()
    room_left_in_that_bracket: int | None = _only_when_set()
    next_bracket: str | None = _only_when_set()
    taxable_income_added: int | None = _only_when_set()
    explanation: str


class CostAndBenefit(BaseModel):
    """What the conversions cost now and avoid later; avoided minus paid is the savings."""

    average_tax_rate: float
    tax_paid: float
    future_tax_avoided: float
    dollars: str


class SummaryPoints(BaseModel):
    what_to_convert: str
    why_this_amount: str
    how_much_you_save: str
    key_tradeoff: str


class AcaSummary(BaseModel):
    total_subsidy_lost: float
    tax_on_conversions_in_marketplace_years: float
    total_combined_cost: float
    effective_combined_rate: float
    years_with_subsidy_loss: int
    years_hitting_cliff: int
    explanation: str
    worst_year_note: str | None = _only_when_set()


class RmdSummary(BaseModel):
    """RMDs with and without the conversions. Each side's figures are there only when
    that side has RMDs."""

    rmd_start_age: int | None = _only_when_set()
    rmd_start_year: int | None = _only_when_set()
    total_rmd_taxes_no_conversion: float | None = _only_when_set()
    peak_rmd_no_conversion: float | None = _only_when_set()
    peak_rmd_year_no_conversion: int | None = _only_when_set()
    total_rmd_taxes_with_conversion: float | None = _only_when_set()
    peak_rmd_with_conversion: float | None = _only_when_set()
    rmd_tax_savings: float | None = _only_when_set()
    peak_rmd_reduction: float | None = _only_when_set()
    explanation: str | None = _only_when_set()


class IrmaaSummary(BaseModel):
    """Medicare surcharges with and without the conversions."""

    total_irmaa_no_conversion: float | None = _only_when_set()
    peak_irmaa_no_conversion: float | None = _only_when_set()
    total_irmaa_with_conversion: float | None = _only_when_set()
    peak_irmaa_with_conversion: float | None = _only_when_set()
    irmaa_additional_cost: float | None = _only_when_set()
    explanation: str


class YearAmount(BaseModel):
    year: int
    amount: float


class YearPenalty(BaseModel):
    year: int
    penalty: float


class EarlyWithdrawalSummary(BaseModel):
    """When 59½ is reached and what spending before then pays in penalties."""

    age_59_half_year: int
    # None when the birth month isn't known
    age_59_half_month: int | None
    penalty_rate: float
    total_penalty_with_conversion: float
    total_penalty_no_conversion: float
    penalty_by_year: list[YearPenalty]
    penalty_free_roth_by_year: list[YearAmount]
    not_modeled: list[str]
    explanation: str


class ReasoningTrace(WrittenWhole):
    """Structured explanation of WHY the optimal amount is what it is.
    This feeds the AI explanation layer."""

    binding_constraint: str
    marginal_benefit_at_optimal: float

    cost_of_converting_more: CostOfConvertingMore
    cost_and_benefit_of_conversions: CostAndBenefit

    sensitivity_notes: list[str]

    summary_points: SummaryPoints

    # ACA subsidy impact (populated when healthcare inputs are provided)
    aca_impact: list[AcaSubsidyDetail] | None = None
    aca_summary: AcaSummary | None = None

    # RMD impact analysis
    rmd_summary: RmdSummary | None = None

    # IRMAA impact analysis
    irmaa_summary: IrmaaSummary | None = None

    # Withdrawals before 59½ (populated when the plan spends from the accounts before then)
    early_withdrawal_summary: EarlyWithdrawalSummary | None = None


class RmdYearDetail(BaseModel):
    """Per-year RMD projection for a given conversion schedule."""

    year: int
    age: int
    trad_balance_start: float
    rmd_amount: float
    actual_distribution: float
    tax_on_distribution: float
    effective_rate: float


class RmdProjection(BaseModel):
    """Summary of projected RMD impact across retirement."""

    rmd_start_age: int
    rmd_start_year: int
    yearly_detail: list[RmdYearDetail]
    total_rmd_taxes: float
    peak_rmd_amount: float
    peak_rmd_year: int


class NPVCurvePoint(BaseModel):
    conversion_amount: float
    npv: float


class ConversionCurvePoint(WrittenWhole):
    """Pre-computed optimizer result at a specific total conversion cap.
    Powers the interactive slider on the frontend."""

    total_cap: float
    yearly_conversions: list[float]
    yearly_bracket_fill: list[list[BracketFillResult]]
    yearly_detail: list[YearDetail]
    total_tax: float
    npv: float
    yearly_rmd_amounts: list[float] = Field(default_factory=list)


class OptimizationResult(WrittenWhole):
    """Complete output from the multi-year optimizer."""

    # The answer: conversion amount per year
    yearly_conversions: list[float]  # One amount per year in timeline
    total_conversion: float

    # Key metrics
    total_tax_on_conversions: float
    overall_effective_rate: float
    estimated_lifetime_tax_savings: float  # vs. no conversion
    npv_at_optimal: float
    npv_at_zero: float
    # Tax, lost ACA subsidy and IRMAA paid because of the conversions, brought back
    # to today. Savings plus this is what the conversions avoid later, in today's dollars.
    conversion_cost_today: float = 0.0

    # Per-year detail
    yearly_detail: list[YearDetail]

    # Bracket visualization data (per year)
    yearly_bracket_fill: list[list[BracketFillResult]]

    # Scenario comparisons
    scenarios: list[ScenarioComparison]

    # AI explanation data
    reasoning_trace: ReasoningTrace

    # Balance projections
    traditional_at_retirement: float
    roth_at_retirement: float

    # Income timeline chart data (income + conversion stacked bars with bracket lines)
    timeline_chart: list[TimelineChartRow]

    # Pre-computed conversion curve for interactive slider
    conversion_curve: list["ConversionCurvePoint"] = Field(default_factory=list)

    # Unconstrained comparison (populated when conversion_preferences are active)
    unconstrained_npv: float | None = None
    unconstrained_conversions: list[float] | None = None

    # ACA subsidy impact (populated when healthcare inputs are provided)
    aca_subsidy_impact: list[AcaSubsidyDetail] | None = None
    total_subsidy_lost: float | None = None
    subsidy_cliff_income: float | None = None
    npv_without_aca: float | None = None  # NPV from tax-only optimization for comparison

    # RMD projection (always computed — RMDs are mandatory)
    rmd_projection: RmdProjection | None = None
    rmd_projection_no_conversion: RmdProjection | None = None

    # IRMAA projection (populated when user will be on Medicare during the timeline)
    irmaa_projection: IrmaaProjection | None = None
    irmaa_projection_no_conversion: IrmaaProjection | None = None

    # Input echo
    input: ScenarioInput
