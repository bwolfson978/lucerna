/**
 * Saving runs to "My scenarios", as one state and the actions that change it. This is the
 * code of formal/tla/AutoSave.tla, and its names follow the model:
 *
 * | Model      | Here                                                              |
 * | ---------- | ----------------------------------------------------------------- |
 * | `queue`    | `unsaved`: runs made while signed out (session key `unsaved`)     |
 * | `inflight` | `sending`: saves in order; the first is the one request out        |
 * | `savedId`  | `savedId`: this scenario's saved row (session key `saved`)        |
 * | `banner`   | `banner`                                                          |
 * | `signedIn` | `signedIn`                                                        |
 *
 * Actions: `ran` (Run), `signedIn` (SignInModal), `initAutoSave` (the page load after
 * SignInReload), `flushUnsaved` (SaveQueued), `saveOk`, `saveFailed`, `retry`, `startNew`
 * (StartNew). Recompute and StorageFull belong to the conversation's results, which the
 * caller reads to say which unsaved runs are ready. Two actions sit outside the model:
 * `adopt` (opening a saved scenario takes over its row) and `dismiss` (the banner's close
 * button).
 *
 * A scenario keeps one saved row: the first save creates it and later saves overwrite it.
 * Saves go one at a time and `nextRequest` reads the row when a save's turn comes, so a
 * second run can't create a copy while the first save waits for its id.
 */

/** "prompt" asks a signed-out person to sign in to save; the rest follow a signed-in save. */
export type SaveBanner = "prompt" | "saving" | "saved" | "failed";

export interface SaveJob<P> {
  /** Unique per request, so an answer is matched to the save it belongs to. */
  seq: number;
  id: string;
  payload: P;
}

export interface AutoSaveState<P> {
  signedIn: boolean;
  unsaved: string[];
  sending: SaveJob<P>[];
  /** The scenario's saved row. Start over forgets it, so the next save creates one. */
  savedId: string | null;
  banner: Record<string, Exclude<SaveBanner, "prompt">>;
  /** What each failed save needs to be tried again. */
  failed: Record<string, P>;
  dismissed: boolean;
  nextSeq: number;
}

export type AutoSaveAction<P> =
  | { type: "ran"; id: string; payload: P }
  | { type: "signedIn"; signedIn: boolean }
  | { type: "flushUnsaved"; ready: Record<string, P> }
  | { type: "saveOk"; seq: number; rowId: string }
  | { type: "saveFailed"; seq: number }
  | { type: "retry"; id: string }
  | { type: "startNew" }
  | { type: "adopt"; rowId: string }
  | { type: "dismiss" };

export function initAutoSave<P>(kept: {
  unsaved: string[];
  savedId: string | null;
  signedIn: boolean;
}): AutoSaveState<P> {
  return {
    signedIn: kept.signedIn,
    unsaved: kept.unsaved,
    sending: [],
    savedId: kept.savedId,
    banner: {},
    failed: {},
    dismissed: false,
    nextSeq: 1,
  };
}

/** The save to send now, and the row it overwrites (null: create one). */
export function nextRequest<P>(
  s: AutoSaveState<P>
): { job: SaveJob<P>; rowId: string | null } | null {
  const job = s.sending[0];
  if (!job) return null;
  return { job, rowId: s.savedId };
}

/** The banner to show on a run's results, or null for none. */
export function bannerFor<P>(s: AutoSaveState<P>, id: string): SaveBanner | null {
  if (s.dismissed) return null;
  if (!s.signedIn) return "prompt";
  return s.banner[id] ?? null;
}

function send<P>(s: AutoSaveState<P>, id: string, payload: P): AutoSaveState<P> {
  const { [id]: _done, ...failed } = s.failed;
  return {
    ...s,
    sending: [...s.sending, { seq: s.nextSeq, id, payload }],
    banner: { ...s.banner, [id]: "saving" },
    failed,
    dismissed: false,
    nextSeq: s.nextSeq + 1,
  };
}

function sendAll<P>(s: AutoSaveState<P>, ready: Record<string, P>): AutoSaveState<P> {
  const waiting = s.unsaved.filter((id) => !(id in ready));
  if (waiting.length === s.unsaved.length) return s;
  const sent = s.unsaved
    .filter((id) => id in ready)
    .reduce((next, id) => send(next, id, ready[id]), s);
  return { ...sent, unsaved: waiting };
}

/** The answer to the request out: take it off `sending`, with what it tells. */
function answer<P>(
  s: AutoSaveState<P>,
  seq: number,
  apply: (s: AutoSaveState<P>, job: SaveJob<P>) => AutoSaveState<P>
): AutoSaveState<P> {
  const [job, ...rest] = s.sending;
  if (job?.seq !== seq) return s;
  return apply({ ...s, sending: rest }, job);
}

type Handler<P, T extends AutoSaveAction<P>["type"]> = (
  s: AutoSaveState<P>,
  action: Extract<AutoSaveAction<P>, { type: T }>
) => AutoSaveState<P>;

// Signed out, only the scenario's latest run is kept for after sign-in.
function ran<P>(s: AutoSaveState<P>, a: Extract<AutoSaveAction<P>, { type: "ran" }>) {
  return s.signedIn ? send(s, a.id, a.payload) : { ...s, unsaved: [a.id] };
}

function signedIn<P>(s: AutoSaveState<P>, a: Extract<AutoSaveAction<P>, { type: "signedIn" }>) {
  return { ...s, signedIn: a.signedIn };
}

function flushUnsaved<P>(
  s: AutoSaveState<P>,
  a: Extract<AutoSaveAction<P>, { type: "flushUnsaved" }>
) {
  return s.signedIn ? sendAll(s, a.ready) : s;
}

function saveOk<P>(s: AutoSaveState<P>, a: Extract<AutoSaveAction<P>, { type: "saveOk" }>) {
  return answer(s, a.seq, (next, job) => ({
    ...next,
    savedId: a.rowId,
    banner: { ...next.banner, [job.id]: "saved" as const },
  }));
}

function saveFailed<P>(s: AutoSaveState<P>, a: Extract<AutoSaveAction<P>, { type: "saveFailed" }>) {
  return answer(s, a.seq, (next, job) => ({
    ...next,
    banner: { ...next.banner, [job.id]: "failed" as const },
    failed: { ...next.failed, [job.id]: job.payload },
  }));
}

function retry<P>(s: AutoSaveState<P>, a: Extract<AutoSaveAction<P>, { type: "retry" }>) {
  return s.signedIn && a.id in s.failed ? send(s, a.id, s.failed[a.id]) : s;
}

// The model allows a new start only with no save out; the page offers Start over only then.
function startNew<P>(s: AutoSaveState<P>) {
  return s.sending.length ? s : { ...s, unsaved: [], savedId: null };
}

function adopt<P>(s: AutoSaveState<P>, a: Extract<AutoSaveAction<P>, { type: "adopt" }>) {
  return { ...s, unsaved: [], savedId: a.rowId };
}

function dismiss<P>(s: AutoSaveState<P>) {
  return { ...s, dismissed: true };
}

const HANDLERS = {
  ran,
  signedIn,
  flushUnsaved,
  saveOk,
  saveFailed,
  retry,
  startNew,
  adopt,
  dismiss,
};

export function autoSave<P>(s: AutoSaveState<P>, action: AutoSaveAction<P>): AutoSaveState<P> {
  const handle = HANDLERS[action.type] as Handler<P, typeof action.type>;
  return handle(s, action as never);
}

/**
 * Which unsaved runs can be saved now. A run whose result isn't restored yet waits; one
 * whose result came back empty (too big for session storage) waits to be recomputed.
 */
export function readyToSave<R>(
  unsaved: string[],
  results: Record<string, { result: R | null } | undefined>
): { ready: Record<string, R>; recompute: string[] } {
  const ready: Record<string, R> = {};
  const recompute: string[] = [];
  for (const id of unsaved) {
    const stored = results[id];
    if (stored?.result) ready[id] = stored.result;
    else if (stored) recompute.push(id);
  }
  return { ready, recompute };
}
