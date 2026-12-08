import type { ResultCardData, ResultDetails } from "@lucerna/ui";
import type { ScenarioDraft } from "@/lib/scenario/draft";
export type FilingStatus = "single" | "married_filing_jointly";

export interface PlanYear {
  year: number;
  gross_income: number;
  drawdown?: number | null;
  /** Social Security included in gross_income; only its taxable part is taxed. */
  social_security?: number | null;
  notes?: string;
  state?: string | null;
}

// Backward-compat alias
export type YearlyIncome = PlanYear;

export interface ConversionPreferences {
  max_annual_tax_cost?: number | null;
  min_conversion_years?: number | null;
  max_conversion_per_year?: number | null;
  max_conversion_total?: number | null;
}

export interface HealthcareInput {
  household_size?: number;
  monthly_slcsp_premium?: number;
  aca_coverage_years?: number[] | null;
  has_employer_coverage_after?: number | null;
}

/** What pays the tax on conversions: savings outside the retirement accounts, or the accounts. */
export type ConversionTaxSource = "savings" | "accounts";

export interface ScenarioInput {
  /** Age the user turns in the plan's first year. */
  age: number;
  filing_status: FilingStatus;
  /** Spouse's age in the plan's first year (joint filers). Null: same as `age`. */
  spouse_age?: number | null;
  /** Month the owner was born (1-12), for the year they reach 59½. */
  birth_month?: number | null;
  timeline: PlanYear[]; // was income_timeline
  traditional_ira_balance: number;
  roth_ira_balance?: number;
  drawdown_start_age?: number; // was retirement_age
  default_drawdown?: number | null; // was annual_retirement_spending
  /** Omitted means savings. */
  conversion_tax_source?: ConversionTaxSource;
  planning_horizon_age?: number; // was years_in_retirement (now absolute age)
  annual_growth_rate?: number;
  /** Yearly inflation; every amount is in today's dollars. Omitted means none. */
  inflation_rate?: number;
  conversion_preferences?: ConversionPreferences | null;
  healthcare?: HealthcareInput | null;
  state?: string | null;
  retirement_state?: string | null;
  custom_state_rate?: number | null;
}

export interface BracketFillResult {
  bracket_rate: number;
  bracket_min: number;
  bracket_max: number;
  bracket_capacity: number;
  filled_by_income: number;
  filled_by_conversion: number;
  remaining_capacity: number;
  tax_in_bracket: number;
}

export interface ScenarioComparison {
  label: string;
  conversion_amount: number;
  npv: number;
  tax_on_conversion: number;
  difference_from_optimal: number;
  estimated_savings?: number;
  yearly_conversions?: number[];
  years?: number[];
}

export interface AcaSubsidyDetail {
  year: number;
  magi_without_conversion: number;
  magi_with_conversion: number;
  subsidy_without_conversion: number;
  subsidy_with_conversion: number;
  subsidy_lost: number;
  federal_tax_cost: number;
  combined_cost: number;
  combined_marginal_rate: number;
  income_pct_fpl: number;
  hits_cliff: boolean;
}

export interface RmdYearDetail {
  year: number;
  age: number;
  trad_balance_start: number;
  rmd_amount: number;
  actual_distribution: number;
  tax_on_distribution: number;
  effective_rate: number;
}

export interface RmdProjection {
  rmd_start_age: number;
  rmd_start_year: number;
  yearly_detail: RmdYearDetail[];
  total_rmd_taxes: number;
  peak_rmd_amount: number;
  peak_rmd_year: number;
}

export interface IrmaaYearDetail {
  conversion_year: number;
  surcharge_year: number;
  surcharge_age: number;
  magi: number;
  irmaa_annual_cost: number;
  irmaa_tier: number;
}

export interface IrmaaProjection {
  yearly_detail: IrmaaYearDetail[];
  total_irmaa_cost: number;
  peak_irmaa_year: number;
  peak_irmaa_amount: number;
}

export interface ReasoningTrace {
  binding_constraint: string;
  marginal_benefit_at_optimal: number;
  /** What $1,000 more would cost in the first conversion year, bracket by bracket. */
  cost_of_converting_more: {
    year: number;
    extra_conversion: number;
    additional_tax: number;
    federal_tax_by_bracket: { bracket: string; amount_taxed: number; tax: number }[];
    state_tax?: number;
    schedule_stops_in_bracket?: string;
    room_left_in_that_bracket?: number;
    next_bracket?: string;
    taxable_income_added?: number;
    explanation: string;
  };
  cost_and_benefit_of_conversions: {
    average_tax_rate: number;
    tax_paid: number;
    future_tax_avoided: number;
    dollars?: string;
  };
  sensitivity_notes: string[];
  summary_points: {
    whatToConvert: string;
    whyThisAmount: string;
    howMuchYouSave: string;
    keyTradeoff: string;
  };
  aca_impact?: AcaSubsidyDetail[] | null;
  aca_summary?: {
    total_subsidy_lost: number;
    tax_on_conversions_in_marketplace_years: number;
    total_combined_cost: number;
    effective_combined_rate: number;
    years_with_subsidy_loss: number;
    years_hitting_cliff: number;
    explanation: string;
    worst_year_note?: string;
  } | null;
  rmd_summary?: {
    rmd_start_age: number;
    total_rmd_taxes_no_conversion: number;
    peak_rmd_no_conversion: number;
    peak_rmd_year_no_conversion: number;
    total_rmd_taxes_with_conversion: number;
    peak_rmd_with_conversion: number;
    rmd_tax_savings: number;
    peak_rmd_reduction: number;
    explanation: string;
  } | null;
  irmaa_summary?: {
    total_irmaa_no_conversion?: number;
    peak_irmaa_no_conversion?: number;
    total_irmaa_with_conversion?: number;
    peak_irmaa_with_conversion?: number;
    irmaa_additional_cost?: number;
    explanation: string;
  } | null;
}

export interface YearlyDetail {
  year: number;
  income: number;
  conversion: number;
  tax_cost: number;
  federal_tax_cost?: number;
  state_tax_cost?: number;
  effective_rate?: number;
  /** Federal taxable income that year, after deductions, with the conversion. */
  taxable_income?: number;
  marginal_bracket: string | number;
  state_marginal_rate?: number;
  subsidy_lost?: number;
  combined_cost?: number;
  combined_rate?: number;
}

export interface TimelineChartPoint {
  year: number;
  income: number;
  conversion: number;
  bracket_boundaries: number[];
}

export interface ConversionCurvePoint {
  total_cap: number;
  yearly_conversions: number[];
  yearly_bracket_fill: BracketFillResult[][];
  yearly_detail: YearlyDetail[];
  total_tax: number;
  npv: number;
  yearly_rmd_amounts: number[];
}

export interface OptimizationResult {
  yearly_conversions: number[];
  total_conversion: number;
  total_tax_on_conversions: number;
  overall_effective_rate: number;
  estimated_lifetime_tax_savings: number;
  npv_at_optimal: number;
  npv_at_zero: number;
  /** Tax, lost ACA subsidy and IRMAA the conversions cost, in today's value. */
  conversion_cost_today?: number;
  yearly_detail: YearlyDetail[];
  yearly_bracket_fill: BracketFillResult[][];
  scenarios: ScenarioComparison[];
  reasoning_trace: ReasoningTrace;
  traditional_at_retirement: number;
  roth_at_retirement: number;
  timeline_chart: TimelineChartPoint[];
  /** Empty in the browser: the slider's points are in `display`. */
  conversion_curve: ConversionCurvePoint[];
  unconstrained_npv?: number | null;
  unconstrained_conversions?: number[] | null;
  aca_subsidy_impact?: AcaSubsidyDetail[] | null;
  total_subsidy_lost?: number | null;
  subsidy_cliff_income?: number | null;
  npv_without_aca?: number | null;
  rmd_projection?: RmdProjection | null;
  rmd_projection_no_conversion?: RmdProjection | null;
  irmaa_projection?: IrmaaProjection | null;
  irmaa_projection_no_conversion?: IrmaaProjection | null;
  input: ScenarioInput;
  /** What the result card and results page show, built by the server (backend
   * app/tools/views.py result_display). Absent only on results stored by an older tab. */
  display?: { card: ResultCardData; view: ResultDetails };
}

// ── Saved scenario types ───────────────────────────────────────────────────

export interface SavedScenario {
  id: string;
  name: string;
  created_at: string;
  /** When it was last saved: a scenario is overwritten as the person keeps working on it. */
  updated_at: string;
  filing_status: FilingStatus;
  num_years: number;
  estimated_savings: number;
  ira_balance: number;
}

export interface SavedScenarioDetail {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  inputs: ScenarioInput;
  /** The scenario as the form's draft, to keep working on it (null if it can't be rebuilt). */
  draft: Partial<ScenarioDraft> | null;
  /** OptimizationResult without conversion_curve or reasoning_trace. */
  result: Omit<OptimizationResult, "conversion_curve" | "reasoning_trace"> & {
    conversion_curve: [];
    reasoning_trace: null;
  };
}

export interface DemoPersona {
  name: string;
  age: number;
  occupation: string;
  previous_salary: string;
  situation: string;
  milestones: {
    // was income_timeline
    year: number;
    income: string;
    event: string;
  }[];
  ira_balance: string;
  filing_status: string;
  key_insight: string;
}

export interface DemoResponse {
  persona: DemoPersona;
  input: ScenarioInput;
  result: OptimizationResult;
}
