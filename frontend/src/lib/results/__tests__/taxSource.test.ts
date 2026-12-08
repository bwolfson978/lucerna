import { describe, expect, it } from "vitest";
import { taxSourceNote } from "../taxSource";

const year = (
  conversion: number,
  tax: number,
  tax_from?: "savings" | "income" | "accounts",
  spending_from_savings?: number
): Parameters<typeof taxSourceNote>[0][number] => ({
  year: 2026,
  age: 60,
  income: 0,
  rmd: 0,
  conversion,
  tax,
  tax_from,
  spending_from_savings,
});

describe("taxSourceNote", () => {
  it("says how much tax savings pay", () => {
    expect(
      taxSourceNote([year(40_000, 4_800, "savings", 0), year(60_000, 7_200, "savings", 0)])
    ).toBe(
      "This plan uses $12,000 of savings outside your retirement accounts to pay the tax on conversions, so everything you convert stays invested."
    );
  });

  it("uses the total shown beside it, so the two figures agree to the dollar", () => {
    expect(
      taxSourceNote([year(40_000, 4_800, "savings", 0), year(60_000, 7_200, "savings", 0)], 11_998)
    ).toBe(
      "This plan uses $11,998 of savings outside your retirement accounts to pay the tax on conversions, so everything you convert stays invested."
    );
  });

  it("adds spending that savings cover before withdrawals begin", () => {
    expect(
      taxSourceNote([
        year(40_000, 4_800, "savings", 70_000),
        year(0, 0, "savings", 70_000),
        year(60_000, 7_200, "savings", 0),
      ])
    ).toBe(
      "This plan uses $152,000 of savings outside your retirement accounts: $12,000 for the tax on conversions and $140,000 for spending before withdrawals begin."
    );
  });

  it("says the accounts pay when the scenario has them pay", () => {
    expect(
      taxSourceNote([year(40_000, 4_800, "accounts", 0), year(60_000, 7_200, "accounts", 0)])
    ).toBe(
      "Your retirement accounts pay the tax on conversions, with larger withdrawals in the years you convert."
    );
  });

  it("still counts spending from savings when the accounts pay the tax", () => {
    expect(
      taxSourceNote([year(40_000, 4_800, "accounts", 70_000), year(60_000, 7_200, "accounts", 0)])
    ).toBe(
      "Your retirement accounts pay the tax on conversions, with larger withdrawals in the years you convert. Spending before withdrawals begin uses $70,000 of savings outside the accounts."
    );
  });

  it("says income pays while working, for a result from before the choice", () => {
    expect(taxSourceNote([year(40_000, 4_800, "income"), year(0, 0, "accounts")])).toBe(
      "The tax comes out of your income in the years you convert, so everything you convert stays invested."
    );
  });

  it("says the accounts pay once they fund spending, for a result from before the choice", () => {
    expect(taxSourceNote([year(0, 0, "income"), year(60_000, 7_200, "accounts")])).toBe(
      "Your retirement accounts pay the tax on conversions, with larger withdrawals in the years you convert."
    );
  });

  it("splits the tax when both kinds of year convert", () => {
    expect(
      taxSourceNote([
        year(40_000, 4_800, "income"),
        year(20_000, 2_400, "income"),
        year(60_000, 7_200, "accounts"),
      ])
    ).toBe(
      "$7,200 of the tax comes out of your income before you start drawing on your accounts. Your account withdrawals pay the rest, on top of your spending."
    );
  });

  it("says nothing when nothing is converted", () => {
    expect(taxSourceNote([year(0, 0, "income"), year(0, 0, "accounts")])).toBeNull();
  });

  it("says nothing for a result saved before the engine recorded it", () => {
    expect(taxSourceNote([year(40_000, 4_800), year(60_000, 7_200)])).toBeNull();
  });
});
