/* eslint-disable */
// Generated from shared/schema/lucerna.schema.json. Do not edit.
// The definitions are the Pydantic models in backend/app. To change a type, change its
// model, then run `python -m scripts.export_schema` in backend/ and `npm run gen:types`
// in mcp-views/.
import type { ScenarioDraft } from "./schema.gen";

/** How a scenario field is shown, as its model declares it (backend app/tools/draft.py). */
export interface FieldDescription {
  /** Its name on the form and on the summary card. */
  label: string;
  /** How it reads in a sentence, for a field the plan needs. */
  phrase?: string;
  /** The plan cannot run without it: always, or when filing jointly. */
  needed?: "always" | "jointly";
  /** The least and the most it can be. */
  min?: number;
  max?: number;
}

/** A new draft: every field at its default. */
export const NEW_SCENARIO_DRAFT = {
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
  inflation_pct: 2.5,
  include_aca: false,
  household_size: 1,
  monthly_slcsp_premium: 620,
  employer_coverage_year: null,
  income_sources: [],
  timeline: [],
} satisfies ScenarioDraft;

/** The scenario fields that are shown, in the model's order. */
export const SCENARIO_FIELDS = {
  birth_year: {
    label: "Born",
    phrase: "year you were born",
    needed: "always",
    min: 1900,
    max: 2100,
  },
  birth_month: { label: "Born", phrase: "month you were born", needed: "always", min: 1, max: 12 },
  spouse_birth_year: {
    label: "Spouse born",
    phrase: "year your spouse was born",
    needed: "jointly",
    min: 1900,
    max: 2100,
  },
  spouse_birth_month: {
    label: "Spouse born",
    phrase: "month your spouse was born",
    needed: "jointly",
    min: 1,
    max: 12,
  },
  filing_status: { label: "Filing status", phrase: "filing status", needed: "always" },
  state: { label: "State" },
  retirement_state: { label: "Retirement state" },
  custom_state_rate_pct: { label: "State tax rate", min: 0, max: 20 },
  current_income: {
    label: "Earned income this year",
    phrase: "earned income this year",
    needed: "always",
    min: 0,
  },
  current_income_end_age: { label: "Earned income ends at age", min: 0, max: 120 },
  income_growth_rate_pct: { label: "Yearly income growth" },
  traditional_balance: {
    label: "Traditional IRA/401(k) balance",
    phrase: "traditional IRA/401(k) balance",
    needed: "always",
    min: 0,
  },
  roth_balance: { label: "Roth IRA/401(k) balance", min: 0 },
  retirement_age: {
    label: "Withdrawals begin at age",
    phrase: "age withdrawals begin",
    needed: "always",
    min: 1,
    max: 120,
  },
  retirement_spending: { label: "Yearly spending in retirement", min: 0 },
  conversion_tax_source: { label: "Conversion tax paid from" },
  planning_horizon_age: { label: "Plan through age", min: 50, max: 120 },
  investment_return_pct: { label: "Investment return" },
  inflation_pct: { label: "Inflation", min: 0, max: 10 },
  include_aca: { label: "ACA marketplace" },
  household_size: { label: "Household size", min: 1 },
  monthly_slcsp_premium: { label: "Monthly benchmark premium", min: 0 },
  employer_coverage_year: { label: "Employer coverage resumes" },
} satisfies Partial<Record<keyof ScenarioDraft, FieldDescription>>;
