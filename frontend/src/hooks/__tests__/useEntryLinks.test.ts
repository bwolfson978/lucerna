import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import { sampleOptimizationResult } from "@/test/fixtures/optimization-result";
import { EMPTY_DRAFT } from "@/lib/scenario/draft";
import { useEntryLinks, type EntryLinkOptions } from "../useEntryLinks";

vi.mock("posthog-js", () => ({ default: { capture: vi.fn() } }));

const API = "http://localhost:8000";
const KEY = "test:conversation";
const linkedDraft = { ...EMPTY_DRAFT, birth_year: 1974 };

function options(overrides: Partial<EntryLinkOptions> = {}): EntryLinkOptions {
  return {
    isDemo: false,
    conversationKey: KEY,
    auth: { isLoaded: true, isSignedIn: true, getToken: async () => "token" },
    reset: vi.fn(),
    addResult: vi.fn(),
    updateDraft: vi.fn(),
    markRan: vi.fn(),
    forgetRan: vi.fn(),
    startNew: vi.fn(),
    adopt: vi.fn(),
    arriveAtResults: vi.fn(),
    ...overrides,
  };
}

function open(address: string, overrides: Partial<EntryLinkOptions> = {}) {
  window.history.replaceState(null, "", address);
  const opts = options(overrides);
  const hook = renderHook((o: EntryLinkOptions) => useEntryLinks(o), { initialProps: opts });
  return { ...hook, opts };
}

// This tab already holds the result, as after a reload.
function rememberResult(id: string) {
  sessionStorage.setItem(
    KEY,
    JSON.stringify({ messages: [], apiMessages: [], results: { [id]: { label: "x" } } })
  );
}

beforeEach(() => sessionStorage.clear());

describe("a new scenario link", () => {
  it("starts from a blank form and a new saved copy, then drops the request", () => {
    const { opts } = open("/calculator?new=1");
    expect(opts.reset).toHaveBeenCalled();
    expect(opts.startNew).toHaveBeenCalled();
    expect(opts.forgetRan).toHaveBeenCalled();
    expect(opts.updateDraft).toHaveBeenCalledWith(EMPTY_DRAFT);
    expect(window.location.search).toBe("");
  });

  it("is ignored in the demo", () => {
    const { opts } = open("/demo?new=1", { isDemo: true });
    expect(opts.reset).not.toHaveBeenCalled();
  });
});

describe("a full results link", () => {
  const ADDRESS = "/calculator?view=results&scenario=s1&label=Mine";

  it("runs the scenario it carries and opens its results", async () => {
    const asked: unknown[] = [];
    server.use(
      http.post(`${API}/api/scenario-links/open`, async ({ request }) => {
        asked.push(await request.json());
        return HttpResponse.json({
          result_id: "r_link",
          label: "Mine",
          draft: linkedDraft,
          result: sampleOptimizationResult,
        });
      })
    );
    const { result, opts } = open(ADDRESS);
    expect(result.current.linkStatus).toBe("loading");
    await waitFor(() => expect(result.current.linkStatus).toBe("idle"));
    expect(asked).toEqual([{ scenario: "s1", label: "Mine" }]);
    expect(opts.updateDraft).toHaveBeenCalledWith(linkedDraft);
    expect(opts.markRan).toHaveBeenCalledWith(linkedDraft);
    expect(opts.addResult).toHaveBeenCalledWith(expect.objectContaining({ result_id: "r_link" }));
    const [id, url] = vi.mocked(opts.arriveAtResults).mock.calls[0];
    expect(id).toBe("r_link");
    expect(new URL(url).searchParams.get("result")).toBe("r_link");
    expect(new URL(url).searchParams.get("scenario")).toBe("s1");
  });

  it("says so when the link can't be opened", async () => {
    server.use(
      http.post(`${API}/api/scenario-links/open`, () => new HttpResponse(null, { status: 400 }))
    );
    const { result, opts } = open(ADDRESS);
    await waitFor(() => expect(result.current.linkStatus).toBe("error"));
    expect(opts.arriveAtResults).not.toHaveBeenCalled();
  });

  it("isn't run again on a reload of its results", () => {
    rememberResult("r_link");
    const { result, opts } = open(`${ADDRESS}&result=r_link`);
    expect(result.current.linkStatus).toBe("idle");
    expect(opts.addResult).not.toHaveBeenCalled();
  });
});

describe("a saved scenario link", () => {
  function savedRow(draft: unknown) {
    server.use(
      http.get(`${API}/api/scenarios/abc`, () =>
        HttpResponse.json({
          id: "abc",
          name: "Saved",
          created_at: "2026-10-13T00:00:00Z",
          updated_at: "2026-10-13T00:00:00Z",
          inputs: sampleOptimizationResult.input,
          result: {},
          draft,
        })
      )
    );
  }

  it("re-runs the saved scenario, keeps working on its row and opens its results", async () => {
    savedRow(linkedDraft);
    const { result, opts } = open("/calculator?saved=abc");
    await waitFor(() => expect(opts.arriveAtResults).toHaveBeenCalled());
    expect(opts.updateDraft).toHaveBeenCalledWith(linkedDraft);
    expect(opts.markRan).toHaveBeenCalledWith(linkedDraft);
    expect(opts.adopt).toHaveBeenCalledWith("abc");
    expect(opts.addResult).toHaveBeenCalledWith(
      expect.objectContaining({ result_id: "saved-abc", label: "Saved" })
    );
    expect(opts.arriveAtResults).toHaveBeenCalledWith(
      "saved-abc",
      "?view=results&result=saved-abc&saved=abc"
    );
    expect(result.current.linkStatus).toBe("idle");
    expect(result.current.savedError).toBe(false);
  });

  it("leaves the form alone for a row saved without its draft", async () => {
    savedRow(null);
    const { opts } = open("/calculator?saved=abc");
    await waitFor(() => expect(opts.arriveAtResults).toHaveBeenCalled());
    expect(opts.updateDraft).not.toHaveBeenCalled();
  });

  it("asks a signed-out visitor to sign in, then loads once they have", async () => {
    savedRow(linkedDraft);
    const signedOut = { isLoaded: true, isSignedIn: false, getToken: async () => null };
    const { result, rerender, opts } = open("/calculator?saved=abc", { auth: signedOut });
    expect(result.current.savedNeedsSignIn).toBe(true);
    rerender({ ...opts, auth: { ...signedOut, isSignedIn: true } });
    expect(result.current.savedNeedsSignIn).toBe(false);
    await waitFor(() => expect(opts.arriveAtResults).toHaveBeenCalled());
  });

  it("waits for sign-in to load before deciding", () => {
    const loading = { isLoaded: false, isSignedIn: false, getToken: async () => null };
    const { result } = open("/calculator?saved=abc", { auth: loading });
    expect(result.current.savedNeedsSignIn).toBe(false);
  });

  it("says so when the saved scenario can't be loaded", async () => {
    server.use(http.get(`${API}/api/scenarios/abc`, () => new HttpResponse(null, { status: 404 })));
    const { result } = open("/calculator?saved=abc");
    await waitFor(() => expect(result.current.savedError).toBe(true));
    expect(result.current.linkStatus).toBe("idle");
  });

  it("isn't loaded again on a reload of its results", () => {
    rememberResult("saved-abc");
    const { result, opts } = open("/calculator?saved=abc");
    expect(result.current.linkStatus).toBe("idle");
    expect(opts.adopt).not.toHaveBeenCalled();
  });
});
