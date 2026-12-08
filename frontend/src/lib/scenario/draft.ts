/**
 * Scenario draft: the inputs shared by the conversation and the form.
 *
 * The draft mirrors the calculator form field for field. The assistant fills it
 * through the backend's update_scenario tool; the form edits it directly. Both
 * turn a complete draft into a ScenarioInput with the same rules.
 *
 * Reference implementation: backend/app/tools/draft.py. The parity cases in
 * shared/fixtures/scenario-draft-cases.json keep the two in lockstep.
 */

import type {
  ConversionTaxSource,
  FilingStatus,
  HealthcareInput,
  PlanYear,
  ScenarioInput,
} from "@/lib/types";
import {
  DEFAULT_PLANNING_HORIZON_AGE,
  generateTimeline,
  mergeTimeline,
  sourceLabel,
  type IncomeSource,
} from "@/lib/utils/timeline";

export type { IncomeSource } from "@/lib/utils/timeline";

export interface ScenarioDraft {
  birth_year: number | null;
  /** 1 (January) to 12. */
  birth_month: number | null;
  /** Required when filing jointly. */
  spouse_birth_year: number | null;
  spouse_birth_month: number | null;
  /** Age the user turns in the plan's first year, worked out from `birth_year`. */
  age: number | null;
  filing_status: FilingStatus | null;
  /** State code, "custom", or null for federal only. */
  state: string | null;
  /** State in retirement. Null means the same as `state`. */
  retirement_state: string | null;
  custom_state_rate_pct: number | null;
  current_income: number | null;
  /** Last age current income is earned. Null: the year before retirement, or for life. */
  current_income_end_age: number | null;
  income_growth_rate_pct: number | null;
  traditional_balance: number | null;
  roth_balance: number | null;
  /** Age withdrawals from retirement accounts begin. */
  retirement_age: number | null;
  /** Household spending after tax once drawdowns start; accounts cover what income doesn't, and the tax. */
  retirement_spending: number | null;
  /** What pays the tax on conversions: savings outside the accounts, or the accounts. */
  conversion_tax_source: ConversionTaxSource;
  planning_horizon_age: number | null;
  investment_return_pct: number | null;
  /** Yearly inflation, percent. Every amount is in today's dollars. */
  inflation_pct: number | null;
  include_aca: boolean;
  household_size: number | null;
  monthly_slcsp_premium: number | null;
  employer_coverage_year: number | null;
  income_sources: IncomeSource[];
  timeline: PlanYear[];
}

export type DraftPatch = Partial<ScenarioDraft>;

export const DEFAULT_INFLATION_PCT = 2.5;

export const EMPTY_DRAFT: ScenarioDraft = {
  birth_year: null,
  birth_month: null,
  spouse_birth_year: null,
  spouse_birth_month: null,
  age: null,
  filing_status: null,
  state: null,
  retirement_state: null,
  custom_state_rate_pct: null,
  current_income: null,
  current_income_end_age: null,
  income_growth_rate_pct: 3,
  traditional_balance: null,
  roth_balance: null,
  retirement_age: null,
  retirement_spending: null,
  conversion_tax_source: "savings",
  planning_horizon_age: 90,
  investment_return_pct: 7,
  inflation_pct: DEFAULT_INFLATION_PCT,
  include_aca: false,
  household_size: 1,
  monthly_slcsp_premium: 620,
  employer_coverage_year: null,
  income_sources: [],
  timeline: [],
};

export const REQUIRED_FIELDS = [
  "birth_year",
  "birth_month",
  "filing_status",
  "current_income",
  "traditional_balance",
  "retirement_age",
] as const;

/** Also required when filing jointly. */
export const SPOUSE_FIELDS = ["spouse_birth_year", "spouse_birth_month"] as const;

export type RequiredField = (typeof REQUIRED_FIELDS)[number] | (typeof SPOUSE_FIELDS)[number];

const TIMELINE_BASE_FIELDS = [
  "age",
  "retirement_age",
  "current_income",
  "income_growth_rate_pct",
  "current_income_end_age",
  "planning_horizon_age",
  "income_sources",
  "inflation_pct",
] as const;

/** What pays the conversion tax. A draft saved before it was asked has savings, the default. */
const taxSourceOf = (value: Partial<ScenarioDraft> | null | undefined): ConversionTaxSource =>
  value?.conversion_tax_source === "accounts" ? "accounts" : "savings";

/**
 * Fill in any fields missing from a draft that came from storage or the network. A draft
 * saved before inflation was modeled gets the default inflation and a fresh timeline, since
 * its incomes were projected without it (rows with a note or a state override are kept).
 */
export function normalizeDraft(value: Partial<ScenarioDraft> | null | undefined): ScenarioDraft {
  const draft: ScenarioDraft = {
    ...EMPTY_DRAFT,
    ...(value ?? {}),
    income_sources: value?.income_sources ?? [],
    timeline: value?.timeline ?? [],
    conversion_tax_source: taxSourceOf(value),
  };
  if (draft.birth_year == null && draft.age != null) {
    // Saved before birth dates were asked for: the age was the first year's.
    const year = draft.timeline[0]?.year ?? new Date().getFullYear();
    draft.birth_year = year - draft.age;
  }
  if (value && !("inflation_pct" in value) && draft.timeline.length > 0) {
    return syncTimeline(draft, null, draft.timeline[0].year);
  }
  return draft;
}

/** Regenerate the timeline when the inputs it depends on changed (pinned rows survive). */
export function syncTimeline(
  draft: ScenarioDraft,
  previous: ScenarioDraft | null,
  startYear: number
): ScenarioDraft {
  draft = { ...draft, age: ageInYear(draft.birth_year, startYear) };
  if (
    previous &&
    TIMELINE_BASE_FIELDS.every(
      (f) => JSON.stringify(draft[f] ?? null) === JSON.stringify(previous[f] ?? null)
    )
  )
    return draft;
  if (draft.age == null || draft.retirement_age == null || draft.current_income == null) {
    return { ...draft, timeline: [] };
  }
  const fresh = projectedTimeline(draft, startYear);
  return {
    ...draft,
    timeline: draft.timeline.length === 0 ? fresh : mergeTimeline(fresh, draft.timeline),
  };
}

/** The age someone born in `birthYear` turns in `year`, or null if out of range. */
export function ageInYear(birthYear: number | null, year: number): number | null {
  if (birthYear == null) return null;
  const age = year - birthYear;
  return age >= 0 && age <= 120 ? age : null;
}

/** The timeline a complete draft projects before any per-year edits. */
export function projectedTimeline(draft: ScenarioDraft, startYear: number): PlanYear[] {
  return generateTimeline(
    draft.age!,
    draft.retirement_age!,
    draft.current_income!,
    draft.income_growth_rate_pct ?? 0,
    startYear,
    {
      planningHorizonAge: draft.planning_horizon_age ?? DEFAULT_PLANNING_HORIZON_AGE,
      sources: draft.income_sources,
      baseEndAge: draft.current_income_end_age,
      inflationPct: draft.inflation_pct ?? DEFAULT_INFLATION_PCT,
    }
  );
}

/** Problems with income sources that block a run. */
export function incomeSourceErrors(draft: ScenarioDraft): string[] {
  return draft.income_sources
    .filter((src) => src.end_age != null && src.end_age < src.start_age)
    .map((src) => `${sourceLabel(src)} ends before it starts`);
}

/** Apply a form edit. Choosing a state also sets the retirement state, as the form always has. */
export function applyDraftPatch(
  draft: ScenarioDraft,
  patch: DraftPatch,
  startYear: number
): ScenarioDraft {
  const next: ScenarioDraft = { ...draft, ...patch };
  if ("state" in patch && !("retirement_state" in patch)) {
    next.retirement_state = patch.state ?? null;
  }
  if ("timeline" in patch) return next;
  return syncTimeline(next, draft, startYear);
}

export function missingFields(draft: ScenarioDraft): RequiredField[] {
  const required: RequiredField[] =
    draft.filing_status === "married_filing_jointly"
      ? [...REQUIRED_FIELDS.slice(0, 2), ...SPOUSE_FIELDS, ...REQUIRED_FIELDS.slice(2)]
      : [...REQUIRED_FIELDS];
  return required.filter((name) => {
    const value = draft[name];
    if (value == null) return true;
    if (name === "traditional_balance" && (value as number) <= 0) return true;
    return false;
  });
}

export function isDraftReady(draft: ScenarioDraft): boolean {
  return (
    missingFields(draft).length === 0 &&
    draft.timeline.length > 0 &&
    draft.timeline.every((y) => y.gross_income >= 0) &&
    incomeSourceErrors(draft).length === 0 &&
    birthYearErrors(draft).length === 0
  );
}

/** Birth years after the plan's first year. */
export function birthYearErrors(draft: ScenarioDraft): string[] {
  const year = draft.timeline[0]?.year ?? new Date().getFullYear();
  return (["birth_year", "spouse_birth_year"] as const)
    .filter((f) => draft[f] != null && draft[f]! > year)
    .map((f) => `${f} ${draft[f]} is after ${year}`);
}

/** True when the user has entered anything beyond the defaults. */
export function hasDraftValues(draft: ScenarioDraft): boolean {
  return (
    REQUIRED_FIELDS.some((f) => draft[f] != null) ||
    draft.roth_balance != null ||
    draft.state != null ||
    draft.retirement_spending != null ||
    draft.income_sources.length > 0 ||
    draft.timeline.length > 0
  );
}

/** Engine input for a complete draft (port of the form's submit handler). */
export function buildScenarioInput(draft: ScenarioDraft): ScenarioInput {
  const missing = missingFields(draft);
  if (missing.length > 0) throw new Error(`Scenario is not ready: missing ${missing.join(", ")}`);
  const healthcare: HealthcareInput | null = draft.include_aca
    ? {
        household_size: draft.household_size ?? 1,
        monthly_slcsp_premium: draft.monthly_slcsp_premium || 620,
        has_employer_coverage_after: draft.employer_coverage_year,
      }
    : null;
  const startYear = draft.timeline[0].year;
  const joint = draft.filing_status === "married_filing_jointly";
  return {
    age: startYear - draft.birth_year!,
    filing_status: draft.filing_status!,
    spouse_age: joint ? startYear - draft.spouse_birth_year! : null,
    birth_month: draft.birth_month,
    timeline: draft.timeline,
    traditional_ira_balance: draft.traditional_balance!,
    roth_ira_balance: draft.roth_balance ?? 0,
    drawdown_start_age: draft.retirement_age!,
    planning_horizon_age: draft.planning_horizon_age ?? 90,
    default_drawdown: draft.retirement_spending || null,
    conversion_tax_source: draft.conversion_tax_source,
    annual_growth_rate: (draft.investment_return_pct ?? 7) / 100,
    inflation_rate: (draft.inflation_pct ?? DEFAULT_INFLATION_PCT) / 100,
    healthcare,
    state: draft.state,
    retirement_state:
      draft.retirement_state != null && draft.retirement_state !== draft.state
        ? draft.retirement_state
        : null,
    custom_state_rate:
      draft.state === "custom" && draft.custom_state_rate_pct
        ? draft.custom_state_rate_pct / 100
        : null,
  };
}
