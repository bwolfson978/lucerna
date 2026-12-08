import type { BracketFillData } from "@lucerna/ui";
import { formatCurrency } from "@/lib/utils/formatting";

type Years = BracketFillData["years"];

const taxFrom = (years: Years, source: Years[number]["tax_from"]) =>
  years.filter((y) => y.tax_from === source).reduce((sum, y) => sum + y.tax, 0);

/**
 * One or two sentences on what pays the tax on the conversions shown, and how much the
 * plan takes from savings outside the retirement accounts. The scenario says what pays
 * the tax: savings, or the accounts. Before the age withdrawals begin the accounts fund
 * no spending either, so spending that income does not cover counts as savings used.
 *
 * A result saved before the scenario said what pays the tax has income pay it while the
 * household is working and the accounts after that. Null when nothing is converted, or
 * for a result saved before the engine recorded any of this.
 *
 * `taxCost` is the total tax as shown beside the note; the years' own figures are
 * rounded one by one and can add up a dollar or two off it.
 */
export function taxSourceNote(years: Years, taxCost?: number): string | null {
  const converting = years.filter((y) => y.conversion > 0);
  if (converting.length === 0 || converting.some((y) => !y.tax_from)) return null;

  const spending = years.reduce((sum, y) => sum + (y.spending_from_savings ?? 0), 0);
  const fromSavings = taxCost ?? taxFrom(converting, "savings");

  if (converting.every((y) => y.tax_from === "savings")) {
    if (spending > 0) {
      return `This plan uses ${formatCurrency(fromSavings + spending)} of savings outside your retirement accounts: ${formatCurrency(fromSavings)} for the tax on conversions and ${formatCurrency(spending)} for spending before withdrawals begin.`;
    }
    return `This plan uses ${formatCurrency(fromSavings)} of savings outside your retirement accounts to pay the tax on conversions, so everything you convert stays invested.`;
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
    const accounts =
      "Your retirement accounts pay the tax on conversions, with larger withdrawals in the years you convert.";
    return spending > 0
      ? `${accounts} Spending before withdrawals begin uses ${formatCurrency(spending)} of savings outside the accounts.`
      : accounts;
  }
  return null;
}
