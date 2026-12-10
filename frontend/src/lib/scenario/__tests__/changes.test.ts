import { EMPTY_DRAFT, type ScenarioDraft } from "../draft";
import { changedFields, detailChanges, draftKey, draftReplaced, unmarkChanged } from "../changes";
import { scenarioStatus } from "@/components/conversation/ScenarioPanel";

const READY: ScenarioDraft = {
  ...EMPTY_DRAFT,
  birth_year: new Date().getFullYear() - 52,
  birth_month: 6,
  filing_status: "married_filing_jointly",
  spouse_birth_year: new Date().getFullYear() - 52,
  spouse_birth_month: 3,
  current_income: 90000,
  traditional_balance: 600000,
  retirement_age: 60,
  timeline: [{ year: 2026, gross_income: 90000 }],
};

describe("changedFields", () => {
  it("lists the shown fields that differ", () => {
    expect(changedFields(EMPTY_DRAFT, { ...EMPTY_DRAFT, birth_year: 1974, state: "CA" })).toEqual([
      "birth_year",
      "state",
    ]);
    // The timeline isn't a value in the panel.
    expect(changedFields(READY, { ...READY, timeline: [] })).toEqual([]);
  });
});

describe("detailChanges", () => {
  it("counts a state and its retirement state as one detail", () => {
    const after = { ...EMPTY_DRAFT, state: "CA", retirement_state: "NV", birth_year: 1974 };
    expect(detailChanges(EMPTY_DRAFT, after)).toEqual({ count: 2, allNew: true });
  });

  it("counts a value replacing a default as added", () => {
    expect(detailChanges(EMPTY_DRAFT, { ...EMPTY_DRAFT, planning_horizon_age: 93 }).allNew).toBe(
      true
    );
  });

  it("says when a value was replaced rather than added", () => {
    expect(detailChanges(READY, { ...READY, retirement_age: 58 })).toEqual({
      count: 1,
      allNew: false,
    });
  });

  it("counts the values one row of the panel shows as one detail", () => {
    const after = {
      ...EMPTY_DRAFT,
      birth_year: 1974,
      birth_month: 5,
      current_income: 90000,
      current_income_end_age: 62,
      include_aca: true,
      household_size: 2,
      monthly_slcsp_premium: 700,
      state: "custom",
      custom_state_rate_pct: 4,
    };
    expect(detailChanges(EMPTY_DRAFT, after)).toEqual({ count: 4, allNew: true });
  });

  it("leaves out what the panel has no row for", () => {
    const after = { ...READY, age: 53, employer_coverage_year: 2030 };
    expect(changedFields(READY, after)).toEqual([]);
  });
});

describe("draftKey", () => {
  it("ignores key order and empty values", () => {
    const reordered = Object.fromEntries(Object.entries(READY).reverse()) as ScenarioDraft;
    const { state: _state, ...withoutState } = READY;
    expect(draftKey(reordered)).toBe(draftKey(READY));
    expect(draftKey(withoutState as ScenarioDraft)).toBe(draftKey(READY));
    expect(draftKey({ ...READY, birth_year: 1973 })).not.toBe(draftKey(READY));
  });
});

describe("scenarioStatus", () => {
  it("names what's still needed, then whether the last run is current", () => {
    expect(scenarioStatus(EMPTY_DRAFT, null).text).toBe("Add your details");
    expect(scenarioStatus({ ...READY, retirement_age: null }, null).text).toBe(
      "Still needed: age withdrawals begin"
    );
    expect(
      scenarioStatus({ ...READY, traditional_balance: null, spouse_birth_month: null }, null).text
    ).toBe("Still needed: month your spouse was born, traditional IRA/401(k) balance");
    expect(scenarioStatus(READY, null)).toEqual({ tone: "ready", text: "Ready to run" });
    expect(scenarioStatus(READY, draftKey(READY))).toEqual({ tone: "done", text: "Up to date" });
    expect(scenarioStatus({ ...READY, birth_year: 1973 }, draftKey(READY)).tone).toBe("stale");
  });
});

describe("draftReplaced", () => {
  it("marks and announces the values a new draft fills in", () => {
    const { draft, highlight, announcement } = draftReplaced(EMPTY_DRAFT, {
      ...EMPTY_DRAFT,
      birth_year: 1974,
      state: "CA",
    });
    expect(draft.birth_year).toBe(1974);
    expect(highlight).toEqual(["birth_year", "state"]);
    expect(announcement).toBe("Added 2 details to your scenario");
  });

  it("keeps the draft in its normal form and stays quiet when nothing changed", () => {
    const partial = { birth_year: 1974 } as unknown as ScenarioDraft;
    const once = draftReplaced(EMPTY_DRAFT, partial).draft;
    expect(once).toEqual({ ...EMPTY_DRAFT, birth_year: 1974 });
    expect(draftReplaced(once, partial)).toEqual({
      draft: once,
      highlight: [],
      announcement: null,
    });
  });
});

describe("unmarkChanged", () => {
  it("drops the marks on values the person changed and keeps the rest", () => {
    const after = { ...READY, state: "NY" };
    expect(unmarkChanged(["state", "birth_year"], READY, after)).toEqual(["birth_year"]);
    expect(unmarkChanged(["birth_year"], READY, READY)).toEqual(["birth_year"]);
  });
});
