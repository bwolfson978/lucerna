import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  EMPTY_DRAFT,
  REQUIRED_FIELDS,
  applyDraftPatch,
  hasDraftValues,
  incomeSourceErrors,
  isDraftReady,
  missingFields,
  normalizeDraft,
  syncTimeline,
  type ScenarioDraft,
} from "../draft";

interface Fixture {
  build: { name: string; start_year: number; draft: Partial<ScenarioDraft>; timeline: unknown }[];
  missing: { name: string; draft: Partial<ScenarioDraft>; missing: string[] }[];
}

const fixture: Fixture = JSON.parse(
  readFileSync(resolve(process.cwd(), "../shared/fixtures/scenario-draft-cases.json"), "utf8")
);

/** Drop nulls and empty notes so TS output compares with Python's exclude_none dump. */
function clean(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(clean);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value)
        .filter(([k, v]) => v != null && !(k === "notes" && v === ""))
        .map(([k, v]) => [k, clean(v)])
    );
  }
  return value;
}

describe("scenario draft parity with the backend", () => {
  // The income by year the page shows before any request is the one the server projects.
  it.each(fixture.build.map((c) => [c.name, c] as const))("projects %s", (_name, c) => {
    const draft = syncTimeline(normalizeDraft(c.draft), null, c.start_year);
    expect(clean(draft.timeline)).toEqual(clean(c.timeline));
  });

  it.each(fixture.missing.map((c) => [c.name, c] as const))("missing fields: %s", (_name, c) => {
    expect(missingFields(normalizeDraft(c.draft))).toEqual(c.missing);
  });
});

describe("normalizeDraft", () => {
  it("re-projects a timeline saved before inflation was modeled", () => {
    const saved = syncTimeline(
      normalizeDraft({
        birth_year: 1981,
        birth_month: 6,
        filing_status: "single",
        current_income: 100000,
        traditional_balance: 200000,
        retirement_age: 48,
        income_growth_rate_pct: 0,
        inflation_pct: 0,
        planning_horizon_age: 50,
      }),
      null,
      2026
    );
    const { inflation_pct: _dropped, ...legacy } = saved;
    const loaded = normalizeDraft(legacy);
    expect(loaded.inflation_pct).toBe(2.5);
    expect(loaded.timeline.map((y) => y.gross_income)).toEqual([100000, 97561, 95181, 0, 0, 0]);
    // A draft that has inflation keeps its timeline as saved
    expect(normalizeDraft(saved).timeline).toEqual(saved.timeline);
  });

  it("reads an income source saved with a yearly amount as a monthly one", () => {
    const loaded = normalizeDraft({
      income_sources: [
        { kind: "pension", owner: "you", label: null, amount: 24000, start_age: 65 },
      ],
    });
    expect(loaded.income_sources).toEqual([
      { kind: "pension", owner: "you", label: null, monthly_amount: 2000, start_age: 65 },
    ]);
  });
});

describe("applyDraftPatch", () => {
  const base = applyDraftPatch(
    EMPTY_DRAFT,
    {
      birth_year: 1981,
      birth_month: 6,
      filing_status: "single",
      current_income: 100000,
      traditional_balance: 200000,
      retirement_age: 48,
      income_growth_rate_pct: 0,
      inflation_pct: 0,
      planning_horizon_age: 50,
    },
    2026
  );

  it("generates the timeline once base inputs are present", () => {
    expect(base.timeline.map((y) => y.year)).toEqual([2026, 2027, 2028, 2029, 2030, 2031]);
    expect(base.timeline.map((y) => y.gross_income)).toEqual([100000, 100000, 100000, 0, 0, 0]);
    expect(isDraftReady(base)).toBe(true);
  });

  it("adds income sources to the years they cover", () => {
    const withSs = applyDraftPatch(
      base,
      {
        income_sources: [
          { kind: "social_security", owner: "you", monthly_amount: 2500, start_age: 49 },
        ],
      },
      2026
    );
    expect(withSs.timeline.map((y) => y.gross_income)).toEqual([
      100000, 100000, 100000, 0, 30000, 30000,
    ]);
  });

  it("blocks a run when a source ends before it starts", () => {
    const bad = applyDraftPatch(
      base,
      {
        income_sources: [
          { kind: "pension", owner: "you", monthly_amount: 1, start_age: 49, end_age: 48 },
        ],
      },
      2026
    );
    expect(incomeSourceErrors(bad)).toEqual(["Pension ends before it starts"]);
    expect(isDraftReady(bad)).toBe(false);
  });

  it("keeps edited rows unless base inputs change", () => {
    const edited = applyDraftPatch(
      base,
      {
        timeline: base.timeline.map((y) => (y.year === 2027 ? { ...y, gross_income: 5 } : y)),
      },
      2026
    );
    const unrelated = applyDraftPatch(edited, { roth_balance: 10 }, 2026);
    expect(unrelated.timeline[1].gross_income).toBe(5);
    const rebased = applyDraftPatch(unrelated, { current_income: 90000 }, 2026);
    expect(rebased.timeline[1].gross_income).toBe(90000);
  });

  it("regenerates the timeline when inflation changes", () => {
    const inflated = applyDraftPatch(base, { inflation_pct: 2.5 }, 2026);
    // No raises: pay falls by inflation in today's dollars
    expect(inflated.timeline.map((y) => y.gross_income)).toEqual([100000, 97561, 95181, 0, 0, 0]);
  });

  it("choosing a state also sets the retirement state", () => {
    const next = applyDraftPatch(base, { state: "CA" }, 2026);
    expect(next.retirement_state).toBe("CA");
    const moved = applyDraftPatch(next, { retirement_state: "TX" }, 2026);
    expect(moved).toMatchObject({ state: "CA", retirement_state: "TX" });
  });

  it("knows when a draft has user values", () => {
    expect(hasDraftValues(EMPTY_DRAFT)).toBe(false);
    expect(hasDraftValues(base)).toBe(true);
  });

  it("projects a cleared plan age and inflation on their defaults", () => {
    const cleared = applyDraftPatch(
      base,
      { planning_horizon_age: null, inflation_pct: null },
      2026
    );
    expect(cleared.timeline).toHaveLength(90 - cleared.age! + 1);
    expect(cleared.timeline[1].gross_income).toBe(97561);
  });
});

describe("what the model declares", () => {
  it("starts a new draft from the model's defaults", () => {
    expect(EMPTY_DRAFT).toMatchObject({
      birth_year: null,
      filing_status: null,
      income_growth_rate_pct: 3,
      conversion_tax_source: "savings",
      planning_horizon_age: 90,
      investment_return_pct: 7,
      inflation_pct: 2.5,
      include_aca: false,
      household_size: 1,
      monthly_slcsp_premium: 620,
      income_sources: [],
      timeline: [],
    });
  });

  it("needs the same fields the server does, in the order it asks for them", () => {
    expect(REQUIRED_FIELDS).toEqual([
      "birth_year",
      "birth_month",
      "filing_status",
      "current_income",
      "traditional_balance",
      "retirement_age",
    ]);
    expect(
      missingFields({ ...EMPTY_DRAFT, filing_status: "married_filing_jointly" }).slice(0, 4)
    ).toEqual(["birth_year", "birth_month", "spouse_birth_year", "spouse_birth_month"]);
  });
});
