import { act, renderHook } from "@testing-library/react";
import { EMPTY_DRAFT, type ScenarioDraft } from "@/lib/scenario/draft";
import { draftKey } from "@/lib/scenario/changes";
import { useScenarioDraft } from "../useScenarioDraft";

const keys = { draft: "test:draft", ran: "test:ran" };
const filled: ScenarioDraft = { ...EMPTY_DRAFT, birth_year: 1974, state: "CA" };

function setup() {
  const onFilled = vi.fn();
  const hook = renderHook(() => useScenarioDraft({ keys, onFilled }));
  return { ...hook, onFilled };
}

beforeEach(() => sessionStorage.clear());

describe("useScenarioDraft", () => {
  it("picks up this tab's draft and its last run after a reload", () => {
    sessionStorage.setItem(keys.draft, JSON.stringify({ birth_year: 1974 }));
    sessionStorage.setItem(keys.ran, JSON.stringify("ran-key"));
    const { result } = setup();
    expect(result.current.draft).toEqual({ ...EMPTY_DRAFT, birth_year: 1974 });
    expect(result.current.getDraft()).toEqual(result.current.draft);
    expect(result.current.ranKey).toBe("ran-key");
  });

  it("marks, announces and keeps what the assistant fills in, and opens the panel", () => {
    const { result, onFilled } = setup();
    act(() => result.current.replace(filled));
    expect(result.current.draft).toEqual(filled);
    expect(result.current.highlight).toEqual(["birth_year", "state"]);
    expect(result.current.announcement).toBe("Added 2 details to your scenario");
    expect(onFilled).toHaveBeenCalledTimes(1);
    expect(JSON.parse(sessionStorage.getItem(keys.draft)!)).toEqual(filled);
  });

  it("leaves the panel alone when the assistant's draft changes nothing", () => {
    const { result, onFilled } = setup();
    act(() => result.current.replace(EMPTY_DRAFT));
    expect(result.current.highlight).toEqual([]);
    expect(result.current.announcement).toBe("");
    expect(onFilled).not.toHaveBeenCalled();
  });

  it("drops the mark on a value once the person edits it, in the panel or the form", () => {
    const { result } = setup();
    act(() => result.current.replace(filled));
    act(() => result.current.edit({ state: "NY" }));
    expect(result.current.draft.state).toBe("NY");
    expect(result.current.highlight).toEqual(["birth_year"]);
    act(() => result.current.change({ ...result.current.getDraft(), birth_year: 1975 }));
    expect(result.current.highlight).toEqual([]);
  });

  it("clears every mark when the person sends a message", () => {
    const { result } = setup();
    act(() => result.current.replace(filled));
    act(() => result.current.clearHighlight());
    expect(result.current.highlight).toEqual([]);
  });

  it("remembers which draft last ran, and forgets it for a new scenario", () => {
    const { result } = setup();
    act(() => result.current.markRan(filled));
    expect(result.current.ranKey).toBe(draftKey(filled));
    expect(JSON.parse(sessionStorage.getItem(keys.ran)!)).toBe(draftKey(filled));
    act(() => result.current.forgetRan());
    expect(result.current.ranKey).toBeNull();
    expect(sessionStorage.getItem(keys.ran)).toBeNull();
  });

  it("answers the latest draft at once, before React renders it", () => {
    const { result } = setup();
    act(() => {
      result.current.update(filled);
      expect(result.current.getDraft()).toEqual(filled);
    });
  });
});
