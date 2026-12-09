/**
 * Auto-save against its model, formal/tla/AutoSave.tla. The reducer's fields and actions
 * carry the model's names (see autoSave.ts), and the model's invariants are written here
 * as predicates over a small world that also plays the parts the reducer leaves to others:
 * results in memory and in session storage, the server's rows, and who ran what last.
 */
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import {
  autoSave,
  bannerFor,
  initAutoSave,
  nextRequest,
  readyToSave,
  type AutoSaveAction,
  type AutoSaveState,
} from "../autoSave";

type Kept = "none" | "full" | "slim";

/** The model's variables: the reducer's state plus what the rest of the page holds. */
interface World {
  auto: AutoSaveState<string>;
  mem: Record<string, Kept>; // results in the page
  stored: Record<string, Kept>; // results in session storage
  saved: Record<string, number>; // saves of each run that reached the server
  rows: number; // rows created for this tab's scenario since its start
  latest: string | null; // the scenario's latest run
  slimmed: Set<string>; // runs whose stored result was ever slimmed
  nextRow: number;
}

const IDS = ["x", "y"] as const;

function newWorld(): World {
  return {
    auto: initAutoSave<string>({ unsaved: [], savedId: null, signedIn: false }),
    mem: { x: "none", y: "none" },
    stored: { x: "none", y: "none" },
    saved: { x: 0, y: 0 },
    rows: 0,
    latest: null,
    slimmed: new Set(),
    nextRow: 1,
  };
}

const step = (w: World, action: AutoSaveAction<string>) => ({
  ...w,
  auto: autoSave(w.auto, action),
});

/** The model's actions, each a function of the world. */
const ACTIONS = {
  run: (w: World, i: string): World => ({
    ...step(w, { type: "ran", id: i, payload: `result ${i}` }),
    mem: { ...w.mem, [i]: "full" },
    stored: { ...w.stored, [i]: "full" },
    latest: i,
  }),
  storageFull: (w: World): World => {
    const full = IDS.filter((i) => w.stored[i] === "full");
    if (!full.length) return w;
    const stored = { ...w.stored };
    full.forEach((i) => (stored[i] = "slim"));
    return { ...w, stored, slimmed: new Set([...w.slimmed, ...full]) };
  },
  signInModal: (w: World): World =>
    w.auto.signedIn ? w : step(w, { type: "signedIn", signedIn: true }),
  // Google sign-in reloads the page: memory comes back from storage, and auto-save
  // starts again from its two session keys.
  signInReload: (w: World): World =>
    w.auto.signedIn || w.auto.sending.length
      ? w
      : {
          ...w,
          mem: { ...w.stored },
          auto: initAutoSave({
            unsaved: w.auto.unsaved,
            savedId: w.auto.savedId,
            signedIn: true,
          }),
        },
  saveQueued: (w: World): World =>
    step(w, {
      type: "flushUnsaved",
      ready: Object.fromEntries(
        w.auto.unsaved.filter((i) => w.mem[i] === "full").map((i) => [i, `result ${i}`])
      ),
    }),
  recompute: (w: World, i: string): World =>
    w.mem[i] === "slim" ? { ...w, mem: { ...w.mem, [i]: "full" } } : w,
  saveOk: (w: World): World => {
    const request = nextRequest(w.auto);
    if (!request) return w;
    const created = request.rowId === null;
    const rowId = request.rowId ?? `row${w.nextRow}`;
    return {
      ...step(w, { type: "saveOk", seq: request.job.seq, rowId }),
      saved: { ...w.saved, [request.job.id]: w.saved[request.job.id] + 1 },
      rows: created ? w.rows + 1 : w.rows,
      nextRow: created ? w.nextRow + 1 : w.nextRow,
    };
  },
  saveFails: (w: World): World => {
    const request = nextRequest(w.auto);
    if (!request) return w;
    return step(w, { type: "saveFailed", seq: request.job.seq });
  },
  retry: (w: World, i: string): World => step(w, { type: "retry", id: i }),
  startNew: (w: World): World => {
    const next = step(w, { type: "startNew" });
    // Ignored while a save is sending, as the model only allows it then.
    return next.auto === w.auto ? w : { ...next, rows: 0, latest: null };
  },
};

// ---------------------------------------------------------------- invariants

const sendingIds = (w: World) => w.auto.sending.map((job) => job.id);
const shown = (w: World, i: string) => {
  const banner = bannerFor(w.auto, i);
  return banner === "prompt" || banner === "saving" || banner === "saved" || banner === "failed";
};
const safe = (w: World, i: string) =>
  w.saved[i] > 0 ||
  w.auto.unsaved.includes(i) ||
  sendingIds(w).includes(i) ||
  (bannerFor(w.auto, i) === "failed" && shown(w, i));

const INVARIANTS: Record<string, (w: World) => boolean> = {
  NoSilentLoss: (w) => w.latest === null || safe(w, w.latest),
  NoSilentLossWhenStorageFits: (w) =>
    w.latest === null || w.slimmed.has(w.latest) || safe(w, w.latest),
  NoSilentLossWhenSavesSucceed: (w) =>
    w.latest === null ||
    bannerFor(w.auto, w.latest) === "failed" ||
    w.saved[w.latest] > 0 ||
    w.auto.unsaved.includes(w.latest) ||
    sendingIds(w).includes(w.latest),
  NoDuplicateSaves: (w) => w.rows <= 1,
};

function check(w: World) {
  for (const [name, holds] of Object.entries(INVARIANTS)) {
    if (!holds(w))
      throw new Error(`${name} broken: ${JSON.stringify({ ...w, slimmed: [...w.slimmed] })}`);
  }
}

// ---------------------------------------------------------------- the model's search

const id = fc.constantFrom(...IDS);
const action = fc.oneof(
  id.map((i) => ["run", i] as const),
  fc.constant(["storageFull"] as const),
  fc.constant(["signInModal"] as const),
  fc.constant(["signInReload"] as const),
  fc.constant(["saveQueued"] as const),
  id.map((i) => ["recompute", i] as const),
  fc.constant(["saveOk"] as const),
  fc.constant(["saveFails"] as const),
  id.map((i) => ["retry", i] as const),
  fc.constant(["startNew"] as const)
);

function play(steps: readonly (readonly [string, string?])[]): World {
  let w = newWorld();
  check(w);
  for (const [name, i] of steps) {
    const act = ACTIONS[name as keyof typeof ACTIONS] as (w: World, i?: string) => World;
    w = act(w, i);
    check(w);
  }
  return w;
}

describe("auto-save holds the AutoSave model's invariants", () => {
  it("after every step of random runs, sign-ins, saves and failures", () => {
    fc.assert(
      fc.property(fc.array(action, { maxLength: 40 }), (steps) => {
        play(steps);
      }),
      { numRuns: 3000 }
    );
  });

  // TLC trace (NoSilentLossWhenSavesSucceed): a signed-out run too big for storage comes
  // back from the sign-in reload empty, waits while it is recomputed, then is saved.
  it("saves a slimmed signed-out run once it is recomputed after sign-in", () => {
    let w = play([["run", "x"], ["storageFull"], ["signInReload"], ["saveQueued"]]);
    expect(w.auto.unsaved).toEqual(["x"]);
    expect(sendingIds(w)).toEqual([]);
    w = play([
      ["run", "x"],
      ["storageFull"],
      ["signInReload"],
      ["saveQueued"],
      ["recompute", "x"],
      ["saveQueued"],
      ["saveOk"],
    ]);
    expect(w.saved.x).toBe(1);
    expect(w.auto.unsaved).toEqual([]);
  });

  // TLC trace (NoSilentLossWhenStorageFits): a failed signed-in save shows "failed", and
  // Try again sends it once more.
  it("shows a failed save and sends it again on Try again", () => {
    let w = play([["signInModal"], ["run", "x"], ["saveFails"]]);
    expect(bannerFor(w.auto, "x")).toBe("failed");
    w = ACTIONS.retry(w, "x");
    expect(bannerFor(w.auto, "x")).toBe("saving");
    w = ACTIONS.saveOk(w);
    expect(bannerFor(w.auto, "x")).toBe("saved");
  });
});

describe("one saved row per scenario", () => {
  it("creates the row on the first save and updates it after", () => {
    let w = play([["signInModal"], ["run", "x"], ["run", "y"]]);
    expect(nextRequest(w.auto)).toMatchObject({ rowId: null, job: { id: "x" } });
    w = ACTIONS.saveOk(w);
    expect(nextRequest(w.auto)).toMatchObject({ rowId: "row1", job: { id: "y" } });
    w = ACTIONS.saveOk(w);
    expect(w.rows).toBe(1);
    expect(w.auto.savedId).toBe("row1");
  });

  it("starts a new row after Start over", () => {
    let w = play([["signInModal"], ["run", "x"], ["saveOk"], ["startNew"]]);
    expect(w.auto.savedId).toBeNull();
    w = ACTIONS.run(w, "y");
    expect(nextRequest(w.auto)?.rowId).toBeNull();
  });

  it("keeps the row while a save is still sending, as the model requires", () => {
    const w = play([["signInModal"], ["run", "x"]]);
    expect(autoSave(w.auto, { type: "startNew" })).toBe(w.auto);
  });

  it("takes over an opened saved scenario's row", () => {
    const opened = autoSave(
      initAutoSave<string>({ unsaved: ["x"], savedId: null, signedIn: true }),
      {
        type: "adopt",
        rowId: "row9",
      }
    );
    expect(opened.savedId).toBe("row9");
    expect(opened.unsaved).toEqual([]);
  });
});

describe("the banner", () => {
  it("asks a signed-out person to save, and hides once dismissed until the next save", () => {
    let s = initAutoSave<string>({ unsaved: [], savedId: null, signedIn: false });
    expect(bannerFor(s, "x")).toBe("prompt");
    s = autoSave(s, { type: "dismiss" });
    expect(bannerFor(s, "x")).toBeNull();
    s = autoSave(s, { type: "signedIn", signedIn: true });
    s = autoSave(s, { type: "ran", id: "x", payload: "result x" });
    expect(bannerFor(s, "x")).toBe("saving");
  });

  it("shows nothing for a signed-in run that was never saved", () => {
    const s = initAutoSave<string>({ unsaved: [], savedId: null, signedIn: true });
    expect(bannerFor(s, "x")).toBeNull();
  });

  it("ignores Try again for a save that did not fail", () => {
    const s = initAutoSave<string>({ unsaved: [], savedId: null, signedIn: true });
    expect(autoSave(s, { type: "retry", id: "x" })).toBe(s);
  });

  it("ignores an answer for a request that is not the one out", () => {
    const s = initAutoSave<string>({ unsaved: [], savedId: null, signedIn: true });
    expect(autoSave(s, { type: "saveOk", seq: 7, rowId: "row1" })).toBe(s);
    expect(autoSave(s, { type: "saveFailed", seq: 7 })).toBe(s);
  });
});

describe("which unsaved runs are ready", () => {
  it("saves a restored result, recomputes an empty one, and waits for a missing one", () => {
    expect(
      readyToSave(["full", "empty", "missing"], {
        full: { result: "result" },
        empty: { result: null },
      })
    ).toEqual({ ready: { full: "result" }, recompute: ["empty"] });
  });
});
