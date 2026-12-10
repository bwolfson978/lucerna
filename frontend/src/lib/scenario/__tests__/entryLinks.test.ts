import {
  asksForNewScenario,
  savedLink,
  savedResults,
  scenarioLink,
  withoutNewScenario,
} from "../entryLinks";

describe("entry links", () => {
  it("asks for a new scenario, and drops the request once handled", () => {
    expect(asksForNewScenario("?new=1")).toBe(true);
    expect(asksForNewScenario("?saved=abc")).toBe(false);
    expect(withoutNewScenario("https://x.test/calculator?new=1&a=b")).toBe("/calculator?a=b");
    expect(withoutNewScenario("https://x.test/calculator?new=1")).toBe("/calculator");
  });

  it("reads the scenario a full results link carries", () => {
    expect(scenarioLink("?view=results&scenario=s1&label=Mine&result=r_1")).toEqual({
      scenario: "s1",
      label: "Mine",
      known: "r_1",
    });
    expect(scenarioLink("?view=results&scenario=s1")).toEqual({
      scenario: "s1",
      label: null,
      known: null,
    });
    expect(scenarioLink("?scenario=s1")).toBeNull();
    expect(scenarioLink("?view=results")).toBeNull();
  });

  it("reads a saved scenario link and where its results open", () => {
    expect(savedLink("?saved=abc")).toBe("abc");
    expect(savedLink("?view=results")).toBeNull();
    expect(savedResults("abc")).toEqual({
      id: "saved-abc",
      url: "?view=results&result=saved-abc&saved=abc",
    });
  });
});
