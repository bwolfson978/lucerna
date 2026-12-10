import type { IncomeSource as ServerIncomeSource } from "./schema.gen";

/** Income that runs across a range of the user's ages (backend app/tools/draft.py
 * IncomeSource). The server's draft writes every field; a tool's `scenario` and a source
 * the form just added leave `label` and `end_age` out when they are not set. */
export type IncomeSource = Omit<ServerIncomeSource, "label" | "end_age"> &
  Partial<Pick<ServerIncomeSource, "label" | "end_age">>;
export type IncomeKind = IncomeSource["kind"];

/** A source as stored before amounts were monthly: a yearly `amount` instead. Saved
 * scenarios, shared links and past conversations can still hold one. */
export type StoredIncomeSource =
  | IncomeSource
  | (Omit<IncomeSource, "monthly_amount"> & { amount: number });

/** The source with a monthly amount, whichever way it was stored (backend
 * app/tools/draft.py monthly_from_yearly). */
export function withMonthlyAmount(src: StoredIncomeSource): IncomeSource {
  if ("monthly_amount" in src) return src;
  const { amount, ...rest } = src;
  return { ...rest, monthly_amount: amount / 12 };
}

/** What the source pays over a year: twelve months of it. */
export const yearlyAmount = (src: IncomeSource): number => src.monthly_amount * 12;

const KIND_LABELS: Record<IncomeKind, string> = {
  social_security: "Social Security",
  pension: "Pension",
  other: "Other income",
};

/** Display name, e.g. "Social Security (spouse)". */
export function incomeSourceLabel(src: IncomeSource): string {
  const name = src.label || KIND_LABELS[src.kind];
  return src.owner === "spouse" ? `${name} (spouse)` : name;
}

/** When it is paid, e.g. "from 67" or "from 60 to 64". */
export function incomeSourceAges(src: IncomeSource): string {
  return src.end_age == null ? `from ${src.start_age}` : `from ${src.start_age} to ${src.end_age}`;
}
