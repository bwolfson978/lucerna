import { act, renderHook } from "@testing-library/react";
import posthog from "posthog-js";
import { EMPTY_DRAFT } from "@/lib/scenario/draft";
import { startsOpen, usePanel } from "../usePanel";

vi.mock("posthog-js", () => ({ default: { capture: vi.fn() } }));

const PANEL_KEY = "lucerna:scenario-panel:v1";
const draftKey = "test:draft";

function onScreen(desktop: boolean) {
  window.matchMedia = vi.fn().mockReturnValue({ matches: desktop }) as never;
}

function setup(isDemo = false) {
  return renderHook(() => usePanel({ isDemo, draftKey }));
}

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  vi.mocked(posthog.capture).mockClear();
});

describe("startsOpen", () => {
  it("follows the visitor's choice, else opens for the demo or a scenario with values", () => {
    expect(startsOpen(false, true, { birth_year: 1974 })).toBe(false);
    expect(startsOpen(true, false, null)).toBe(true);
    expect(startsOpen(null, true, null)).toBe(true);
    expect(startsOpen(null, false, null)).toBe(false);
    expect(startsOpen(null, false, EMPTY_DRAFT)).toBe(false);
    expect(startsOpen(null, false, { birth_year: 1974 })).toBe(true);
  });
});

describe("usePanel", () => {
  it("starts open when this tab already has a scenario", () => {
    sessionStorage.setItem(draftKey, JSON.stringify({ birth_year: 1974 }));
    expect(setup().result.current.open).toBe(true);
  });

  it("opens when the assistant fills the scenario in, until the visitor chooses", () => {
    const { result } = setup();
    expect(result.current.open).toBe(false);
    act(() => result.current.offer());
    expect(result.current.open).toBe(true);
    expect(result.current.animate).toBe(true);
    act(() => result.current.hide());
    act(() => result.current.offer());
    expect(result.current.open).toBe(false);
    expect(localStorage.getItem(PANEL_KEY)).toBe("closed");
    expect(posthog.capture).toHaveBeenCalledWith("scenario_panel_toggled", {
      open: false,
      from: "hide",
    });
  });

  it("keeps a choice made on an earlier visit", () => {
    localStorage.setItem(PANEL_KEY, "closed");
    const { result } = setup(true);
    expect(result.current.open).toBe(false);
    act(() => result.current.offer());
    expect(result.current.open).toBe(false);
  });

  it("shows the panel on desktop and brings focus to it", () => {
    onScreen(true);
    const { result } = setup();
    act(() => result.current.show("bar"));
    expect(result.current.open).toBe(true);
    expect(result.current.revealKey).toBe(1);
    expect(result.current.sheetOpen).toBe(false);
    expect(localStorage.getItem(PANEL_KEY)).toBe("open");
    expect(posthog.capture).toHaveBeenCalledWith("scenario_panel_toggled", {
      open: true,
      from: "bar",
    });
  });

  it("shows the sheet on phones, and closes it", () => {
    onScreen(false);
    const { result } = setup();
    act(() => result.current.show("intro"));
    expect(result.current.sheetOpen).toBe(true);
    expect(result.current.open).toBe(false);
    expect(posthog.capture).toHaveBeenCalledWith("scenario_sheet_opened", { from: "intro" });
    act(() => result.current.closeSheet());
    expect(result.current.sheetOpen).toBe(false);
  });
});
