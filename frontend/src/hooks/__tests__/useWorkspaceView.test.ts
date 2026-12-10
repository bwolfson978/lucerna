import { act, renderHook } from "@testing-library/react";
import { useWorkspaceView } from "../useWorkspaceView";

const results = { r_1: {} };

function setup({ isDemo = false, address = "/calculator" } = {}) {
  window.history.replaceState(null, "", address);
  const onLeaveConversation = vi.fn();
  const hook = renderHook(
    (props: { results: Record<string, unknown> }) =>
      useWorkspaceView({ isDemo, results: props.results, onLeaveConversation }),
    { initialProps: { results } }
  );
  return { ...hook, onLeaveConversation };
}

// jsdom's history.back() fires popstate later; deliver it at once with the entry it lands on.
function goBack() {
  act(() => {
    window.history.replaceState(null, "", "/calculator");
    window.dispatchEvent(new PopStateEvent("popstate", { state: null }));
  });
}

beforeEach(() => {
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => {
    cb(0);
    return 0;
  });
  vi.spyOn(window.history, "back").mockImplementation(() => {});
});

afterEach(() => vi.restoreAllMocks());

describe("useWorkspaceView", () => {
  it("opens results as a history entry at the top, and tells the tour", () => {
    const { result, onLeaveConversation } = setup();
    act(() => result.current.openResults("r_1"));
    expect(result.current.view).toEqual({ kind: "results", id: "r_1" });
    expect(window.history.state).toEqual({ lucernaResults: "r_1" });
    expect(window.location.search).toBe("?view=results&result=r_1");
    expect(window.scrollTo).toHaveBeenCalledWith({ top: 0 });
    expect(onLeaveConversation).toHaveBeenCalled();
  });

  it("replaces one view with the next, so Back still returns to the conversation", () => {
    const { result } = setup();
    act(() => result.current.openResults("r_1"));
    const length = window.history.length;
    act(() => result.current.openView({ kind: "details", section: "income" }));
    expect(window.history.length).toBe(length);
    expect(window.history.state).toEqual({ lucernaDetails: "income" });
  });

  it("goes Back to the conversation where the person left it", () => {
    window.scrollY = 420;
    const { result } = setup();
    act(() => result.current.openResults("r_1"));
    act(() => result.current.closeView());
    expect(window.history.back).toHaveBeenCalled();
    goBack();
    expect(result.current.view).toEqual({ kind: "conversation" });
    expect(window.scrollTo).toHaveBeenLastCalledWith({ top: 420 });
  });

  it("lands on the newest message when leaving a view for a new one", () => {
    const { result } = setup();
    act(() => result.current.openResults("r_1"));
    act(() => result.current.closeForNewMessage());
    goBack();
    expect(window.scrollTo).toHaveBeenLastCalledWith({
      top: document.documentElement.scrollHeight,
    });
  });

  it("does nothing for a new message on the conversation itself", () => {
    const { result } = setup();
    act(() => result.current.closeForNewMessage());
    expect(window.history.back).not.toHaveBeenCalled();
    expect(result.current.view).toEqual({ kind: "conversation" });
  });

  it("closes a view with no history entry of its own in place", () => {
    const { result } = setup({ address: "/calculator?view=results&result=r_9" });
    act(() => window.history.replaceState(null, "", "/calculator"));
    act(() => result.current.closeView());
    expect(window.history.back).not.toHaveBeenCalled();
    expect(result.current.view).toEqual({ kind: "conversation" });
  });

  it("follows Forward to a view's entry", () => {
    const { result } = setup();
    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate", { state: { lucernaResults: "r_1" } }));
    });
    expect(result.current.view).toEqual({ kind: "results", id: "r_1" });
  });

  it("reopens results on reload once the conversation has them", () => {
    const { result, rerender } = setup({
      address: "/calculator?view=results&result=r_2",
    });
    expect(result.current.view).toEqual({ kind: "conversation" });
    rerender({ results: { ...results, r_2: {} } });
    expect(result.current.view).toEqual({ kind: "results", id: "r_2" });
    expect(window.history.state).toEqual({ lucernaResults: "r_2" });
  });

  it("reopens the details view on reload, except in the demo", () => {
    const { result } = setup({ address: "/calculator?view=details&section=income" });
    expect(result.current.view).toEqual({ kind: "details", section: "income" });
    expect(window.history.state).toEqual({ lucernaDetails: "income" });
    const demo = setup({ isDemo: true, address: "/demo?view=details" });
    expect(demo.result.current.view).toEqual({ kind: "conversation" });
  });

  it("opens a link's results with the conversation underneath", () => {
    const { result } = setup({ address: "/calculator?saved=abc" });
    act(() => result.current.arriveAtResults("saved-abc", "?view=results&result=saved-abc"));
    expect(result.current.view).toEqual({ kind: "results", id: "saved-abc" });
    expect(window.history.state).toEqual({ lucernaResults: "saved-abc" });
    expect(window.location.search).toBe("?view=results&result=saved-abc");
  });
});
