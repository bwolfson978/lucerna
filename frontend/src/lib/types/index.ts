import type {
  FilingStatus,
  OptimizationResult as ServerOptimizationResult,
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
  ConversionCurvePoint,
  ConversionPreferences,
  ConversionTaxSource,
  FilingStatus,
  HealthcareInput,
  IrmaaProjection,
  IrmaaYearDetail,
  PlanYear,
  ReasoningTrace,
  RmdProjection,
  RmdSummary,
  RmdYearDetail,
  ScenarioComparison,
  ScenarioInput,
  TimelineChartRow,
  YearDetail,
} from "@lucerna/ui";

export interface OptimizationResult extends ServerOptimizationResult {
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
