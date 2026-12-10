/**
 * Scenario draft: the inputs shared by the conversation and the form.
 *
 * The draft mirrors the calculator form field for field. The assistant fills it
 * through the backend's update_scenario tool; the form edits it directly. The server
 * turns a complete draft into engine input (backend/app/tools/draft.py); nothing here
 * does. What stays in the browser is what the page shows before any request: the
 * projected income by year, and whether the scenario is ready to run. The cases in
 * shared/fixtures/scenario-draft-cases.json hold both equal to the server's.
 */

import {
  NEW_SCENARIO_DRAFT,
  SCENARIO_FIELDS,
  type FieldDescription,
  type ScenarioDraft as ServerScenarioDraft,
  type StoredIncomeSource,
  withMonthlyAmount,
} from "@lucerna/ui";
import type { ConversionTaxSource, PlanYear } from "@/lib/types";
import {
  generateTimeline,
  mergeTimeline,
  sourceLabel,
  type IncomeSource,
} from "@/lib/utils/timeline";

export type { IncomeSource } from "@/lib/utils/timeline";

/** The draft as the server defines it (backend app/tools/draft.py ScenarioDraft). Income
 * sources the form adds may leave out the fields that are not set. */
export interface ScenarioDraft extends Omit<ServerScenarioDraft, "income_sources"> {
  income_sources: IncomeSource[];
}

export type DraftPatch = Partial<ScenarioDraft>;

/** A draft as kept in storage or sent over the network, possibly by an earlier release. */
export type StoredDraft = Partial<Omit<ScenarioDraft, "income_sources">> & {
  income_sources?: StoredIncomeSource[];
};

/** A new draft, and what a setting falls back to once it has been cleared. */
const DEFAULTS = NEW_SCENARIO_DRAFT;
export const EMPTY_DRAFT: ScenarioDraft = DEFAULTS;

export type RequiredField = keyof typeof SCENARIO_FIELDS;

/** When the plan needs a field: always, when filing jointly, or not at all. */
const neededFor = (name: RequiredField) => (SCENARIO_FIELDS[name] as FieldDescription).needed;
const SHOWN = Object.keys(SCENARIO_FIELDS) as RequiredField[];

/** Required before the optimizer can run, in the order the server asks for them. */
export const REQUIRED_FIELDS = SHOWN.filter((name) => neededFor(name) === "always");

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
const taxSourceOf = (value: StoredDraft | null | undefined): ConversionTaxSource =>
  value?.conversion_tax_source === "accounts" ? "accounts" : "savings";

/**
 * Fill in any fields missing from a draft that came from storage or the network. A draft
 * saved before inflation was modeled gets the default inflation and a fresh timeline, since
 * its incomes were projected without it (rows with a note or a state override are kept).
 * Income sources saved with a yearly amount get the monthly amount instead.
 */
export function normalizeDraft(value: StoredDraft | null | undefined): ScenarioDraft {
  const draft: ScenarioDraft = {
    ...EMPTY_DRAFT,
    ...(value ?? {}),
    income_sources: (value?.income_sources ?? []).map(withMonthlyAmount),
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
      planningHorizonAge: draft.planning_horizon_age ?? DEFAULTS.planning_horizon_age,
      sources: draft.income_sources,
      baseEndAge: draft.current_income_end_age,
      inflationPct: draft.inflation_pct ?? DEFAULTS.inflation_pct,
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
  const joint = draft.filing_status === "married_filing_jointly";
  return SHOWN.filter((name) => {
    const needed = neededFor(name);
    if (needed !== "always" && !(needed === "jointly" && joint)) return false;
    const value = draft[name];
    return value == null || (name === "traditional_balance" && (value as number) <= 0);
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
