import type {
  ConversionCurvePoint as ServerConversionCurvePoint,
  FilingStatus,
  OptimizationResult as ServerOptimizationResult,
  ReasoningTrace as ServerReasoningTrace,
  ResultCardData,
  ResultDetails,
  ScenarioInput,
} from "@lucerna/ui";
import type { ScenarioDraft } from "@/lib/scenario/draft";

// The scenario and the result are defined once, by the backend's Pydantic models.
// These are generated from them (ui/src/schema.gen.ts); nothing here is a hand copy.
export type {
  AcaSubsidyDetail,
  BracketFillResult,
  ConversionPreferences,
  ConversionTaxSource,
  FilingStatus,
  HealthcareInput,
  IrmaaProjection,
  IrmaaYearDetail,
  PlanYear,
  RmdProjection,
  RmdYearDetail,
  ScenarioComparison,
  ScenarioInput,
} from "@lucerna/ui";

// The parts below have no model on the server yet (it builds them as plain dicts), so
// their shapes are still written here.

type UntypedReasoning =
  | "cost_of_converting_more"
  | "cost_and_benefit_of_conversions"
  | "summary_points"
  | "aca_summary"
  | "rmd_summary"
  | "irmaa_summary";

export interface ReasoningTrace extends Omit<ServerReasoningTrace, UntypedReasoning> {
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
  summary_points: {
    whatToConvert: string;
    whyThisAmount: string;
    howMuchYouSave: string;
    keyTradeoff: string;
  };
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

export interface ConversionCurvePoint extends Omit<ServerConversionCurvePoint, "yearly_detail"> {
  yearly_detail: YearlyDetail[];
}

export interface OptimizationResult extends Omit<
  ServerOptimizationResult,
  "yearly_detail" | "timeline_chart" | "reasoning_trace" | "conversion_curve"
> {
  yearly_detail: YearlyDetail[];
  reasoning_trace: ReasoningTrace;
  timeline_chart: TimelineChartPoint[];
  /** Empty in the browser: the slider's points are in `display`. */
  conversion_curve: ConversionCurvePoint[];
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
