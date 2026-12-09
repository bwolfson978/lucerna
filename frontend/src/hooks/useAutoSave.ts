"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import { ScenariosApiError, createScenariosApi } from "@/lib/api/scenarios";
import type { OptimizationResult, ScenarioInput } from "@/lib/types";
import type { ScenarioDraft } from "@/lib/scenario/draft";
import {
  autoSave,
  bannerFor,
  initAutoSave,
  nextRequest,
  readyToSave,
  type SaveJob,
} from "@/lib/scenario/autoSave";
import { readSession, removeSession, writeSession } from "@/lib/scenario/storage";

export interface SavePayload {
  input: ScenarioInput;
  result: OptimizationResult;
  draft: ScenarioDraft;
}

type ScenariosApi = Pick<ReturnType<typeof createScenariosApi>, "save" | "update">;

/**
 * Send one save: overwrite the scenario's row, or create it. A row deleted since (here or
 * in a chat) is created again. Answers the row the scenario now has.
 */
export async function sendSave(
  api: ScenariosApi,
  { job, rowId }: { job: SaveJob<SavePayload>; rowId: string | null }
): Promise<string> {
  const { input, result, draft } = job.payload;
  if (rowId) {
    try {
      await api.update(rowId, input, result, draft);
      return rowId;
    } catch (err) {
      if (!(err instanceof ScenariosApiError && err.status === 404)) throw err;
    }
  }
  return (await api.save(input, result, draft)).id;
}

/**
 * Saves signed-in runs of the person's own scenario to "My scenarios", one at a time,
 * and keeps a signed-out run for after sign-in. The rules are the reducer in
 * lib/scenario/autoSave.ts; this hook sends its requests and keeps its two session keys.
 */
export function useAutoSave({
  enabled,
  signedIn,
  keys,
  getToken,
}: {
  enabled: boolean;
  signedIn: boolean;
  keys: { unsaved: string; saved: string };
  getToken: () => Promise<string | null>;
}) {
  const [state, dispatch] = useReducer(autoSave<SavePayload>, keys, (k) =>
    initAutoSave<SavePayload>({
      unsaved: readSession<string[]>(k.unsaved) ?? [],
      savedId: readSession<string>(k.saved),
      signedIn,
    })
  );

  useEffect(() => dispatch({ type: "signedIn", signedIn }), [signedIn]);

  useEffect(() => {
    if (!enabled) return;
    writeSession(keys.unsaved, state.unsaved);
    if (state.savedId) writeSession(keys.saved, state.savedId);
    else removeSession(keys.saved);
  }, [enabled, keys, state.unsaved, state.savedId]);

  // The save at the head of the line goes out once; its answer moves the line on.
  const out = useRef(0);
  useEffect(() => {
    const request = nextRequest(state);
    if (!request || out.current === request.job.seq) return;
    const seq = (out.current = request.job.seq);
    sendSave(createScenariosApi(getToken), request).then(
      (rowId) => dispatch({ type: "saveOk", seq, rowId }),
      () => dispatch({ type: "saveFailed", seq })
    );
  }, [state, getToken]);

  const ran = useCallback(
    (id: string, payload: SavePayload) => {
      if (enabled) dispatch({ type: "ran", id, payload });
    },
    [enabled]
  );

  /** Save the runs made before sign-in whose results are back; recompute empty ones. */
  const flushUnsaved = useCallback(
    (
      results: Record<string, { result: OptimizationResult | null } | undefined>,
      ensureResult: (id: string) => void,
      draft: ScenarioDraft
    ) => {
      if (!enabled || !state.signedIn) return;
      const { ready, recompute } = readyToSave(state.unsaved, results);
      recompute.forEach(ensureResult);
      const payloads = Object.fromEntries(
        Object.entries(ready).map(([id, result]) => [id, { input: result.input, result, draft }])
      );
      dispatch({ type: "flushUnsaved", ready: payloads });
    },
    [enabled, state.signedIn, state.unsaved]
  );

  return {
    ran,
    flushUnsaved,
    banner: (id: string) => bannerFor(state, id),
    saving: state.sending.length > 0,
    retry: useCallback((id: string) => dispatch({ type: "retry", id }), []),
    dismiss: useCallback(() => dispatch({ type: "dismiss" }), []),
    startNew: useCallback(() => dispatch({ type: "startNew" }), []),
    adopt: useCallback((rowId: string) => dispatch({ type: "adopt", rowId }), []),
  };
}
