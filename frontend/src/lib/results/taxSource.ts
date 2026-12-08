import type { BracketFillData } from "@lucerna/ui";
import { formatCurrency } from "@/lib/utils/formatting";

type Years = BracketFillData["years"];

const taxFrom = (years: Years, source: Years[number]["tax_from"]) =>
  years.filter((y) => y.tax_from === source).reduce((sum, y) => sum + y.tax, 0);

/**
 * One sentence on what the plan assumes pays the tax on the conversions shown. The
 * scenario says what pays it: savings outside the retirement accounts, or the accounts.
 *
 * A result saved before the scenario said what pays the tax has income pay it while the
 * household is working and the accounts after that. Null when nothing is converted, or
 * for a result saved before the engine recorded any of this.
 */
export function taxSourceNote(years: Years): string | null {
  const converting = years.filter((y) => y.conversion > 0);
  if (converting.length === 0 || converting.some((y) => !y.tax_from)) return null;

  if (converting.every((y) => y.tax_from === "savings")) {
    return "This plan assumes the tax on conversions is paid from savings outside your retirement accounts.";
  }

  const fromIncome = taxFrom(converting, "income");
  const fromAccounts = taxFrom(converting, "accounts");

  if (fromIncome > 0 && fromAccounts > 0) {
    return `${formatCurrency(fromIncome)} of the tax comes out of your income before you start drawing on your accounts. Your account withdrawals pay the rest, on top of your spending.`;
  }
  if (fromIncome > 0) {
    return "The tax comes out of your income in the years you convert, so everything you convert stays invested.";
  }
  if (converting.every((y) => y.tax_from === "accounts")) {
    return "This plan assumes the tax on conversions is paid from your retirement accounts, with larger withdrawals in the years you convert.";
  }
  return null;
}
