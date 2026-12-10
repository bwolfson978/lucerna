import { describe, expect, it } from "vitest";
import {
  CONVERSATION,
  detailsInAddress,
  historyEntry,
  isViewEntry,
  resultsInAddress,
  viewFromHistory,
  type View,
} from "../views";

describe("views as history entries", () => {
  it("opens results at their own address", () => {
    expect(historyEntry({ kind: "results", id: "r_1" }, "/calculator")).toEqual({
      state: { lucernaResults: "r_1" },
      url: "?view=results&result=r_1",
    });
  });

  it("opens details at a section, or all of them", () => {
    expect(historyEntry({ kind: "details", section: "health" }, "/calculator")).toEqual({
      state: { lucernaDetails: "health" },
      url: "?view=details&section=health",
    });
    expect(historyEntry({ kind: "details" }, "/calculator")).toEqual({
      state: { lucernaDetails: "all" },
      url: "?view=details",
    });
  });

  it("returns the conversation to the page's own address", () => {
    expect(historyEntry(CONVERSATION, "/demo")).toEqual({ state: {}, url: "/demo" });
  });

  it.each<View>([
    { kind: "results", id: "r_1" },
    { kind: "details", section: "income" },
    { kind: "details" },
    CONVERSATION,
  ])("reads back the view it wrote: %o", (view) => {
    expect(viewFromHistory(historyEntry(view, "/calculator").state)).toEqual(view);
  });

  it("reads an entry it didn't write as the conversation", () => {
    expect(viewFromHistory(null)).toEqual(CONVERSATION);
    expect(viewFromHistory({ other: 1 })).toEqual(CONVERSATION);
  });

  it("tells a view's entry from the conversation's", () => {
    expect(isViewEntry({ lucernaResults: "r_1" })).toBe(true);
    expect(isViewEntry({ lucernaDetails: "all" })).toBe(true);
    expect(isViewEntry({})).toBe(false);
    expect(isViewEntry(null)).toBe(false);
  });
});

describe("reopening a view on reload", () => {
  it("finds the results the address names", () => {
    expect(resultsInAddress("?view=results&result=r_1")).toBe("r_1");
    expect(resultsInAddress("?view=results")).toBeNull();
    expect(resultsInAddress("?result=r_1")).toBeNull();
  });

  it("finds the details view and its section", () => {
    expect(detailsInAddress("?view=details&section=income")).toEqual({
      kind: "details",
      section: "income",
    });
    expect(detailsInAddress("?view=details")).toEqual({ kind: "details", section: undefined });
    expect(detailsInAddress("?view=results&result=r_1")).toBeNull();
  });
});
