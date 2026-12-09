"use client";

import { BracketChart, type BracketChartYear } from "./BracketChart";
import type { BracketFill, BracketFillYear } from "./schema.gen";

/** Fields a year's bar lacks in data from earlier releases. */
type AddedLater = "withdrawal" | "taxable_social_security" | "extra_deduction";

/**
 * The tax bracket chart's data at the optimal schedule (backend app/tools/views.py
 * bracket_fill_view; the web app gets the same with each full result). The chart also
 * draws data from earlier releases, kept in saved scenarios and past conversations: a
 * year there may lack the withdrawal, the taxable part of Social Security and the 65+
 * deductions (drawn as none), and say "income" or nothing pays the tax.
 */
export interface BracketFillData extends Omit<BracketFill, "years"> {
  years: (Omit<BracketFillYear, AddedLater | "tax_from"> &
    Partial<Pick<BracketFillYear, AddedLater>> & {
      tax_from?: BracketFillYear["tax_from"] | "income";
    })[];
}

const isNumber = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const isOptionalNumber = (v: unknown) => v === undefined || isNumber(v);

/**
 * Whether a payload is chart data in this shape. Checks every field the chart reads, so
 * data from an older or newer server (or a conversation saved before a change) is
 * rejected and the card falls back instead of the chart throwing.
 */
export function isBracketFillData(value: unknown): value is BracketFillData {
  const v = value as BracketFillData | undefined;
  return (
    !!v &&
    typeof v === "object" &&
    isNumber(v.standard_deduction) &&
    Array.isArray(v.brackets) &&
    v.brackets.length > 0 &&
    v.brackets.every(
      (b) => !!b && isNumber(b.rate) && isNumber(b.min) && (b.max === null || isNumber(b.max))
    ) &&
    Array.isArray(v.years) &&
    v.years.every(
      (y) =>
        !!y &&
        isNumber(y.year) &&
        isNumber(y.income) &&
        isNumber(y.rmd) &&
        isOptionalNumber(y.withdrawal) &&
        isOptionalNumber(y.taxable_social_security) &&
        isNumber(y.conversion) &&
        isOptionalNumber(y.extra_deduction) &&
        isNumber(y.tax)
    )
  );
}

/** The chart's bars for this data. */
export function bracketChartYears(data: BracketFillData): BracketChartYear[] {
  return data.years.map((y) => ({
    year: y.year,
    age: y.age,
    income: y.income,
    rmdAmount: y.rmd,
    withdrawal: y.withdrawal,
    socialSecurity: y.taxable_social_security,
    conversion: y.conversion,
    extraDeduction: y.extra_deduction,
  }));
}

/** The results page's bracket chart, with its legend and added-tax row, from tool data. */
export function BracketFillChart({
  data,
  framed = true,
  stableMaxGrossAmount,
}: {
  data: BracketFillData;
  /** Draw its own card with a title. Off when embedded in another card. */
  framed?: boolean;
  /** Fix the vertical scale (see BracketChart), e.g. while a slider changes the data. */
  stableMaxGrossAmount?: number;
}) {
  return (
    <div
      className={framed ? "card flex flex-col gap-3" : "flex flex-col gap-3"}
      data-ui="bracket-fill"
    >
      {framed && (
        <h3 className="text-h3 text-text-primary">How conversions fill your tax brackets</h3>
      )}
      <BracketChart
        years={bracketChartYears(data)}
        brackets={data.brackets}
        standardDeduction={data.standard_deduction}
        addedTax={data.years.map((y) => y.tax)}
        stableMaxGrossAmount={stableMaxGrossAmount}
        fixedHeight
      />
    </div>
  );
}
