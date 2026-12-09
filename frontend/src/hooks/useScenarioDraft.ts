"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  EMPTY_DRAFT,
  applyDraftPatch,
  normalizeDraft,
  type DraftPatch,
  type ScenarioDraft,
} from "@/lib/scenario/draft";
import { draftKey, draftReplaced, unmarkChanged, type ShownField } from "@/lib/scenario/changes";
import { readSession, removeSession, writeSession } from "@/lib/scenario/storage";
import { CURRENT_YEAR } from "@/lib/utils/constants";

interface DraftKeys {
  draft: string;
  ran: string;
}

/**
 * The scenario draft the assistant and the person edit together, kept for this tab;
 * whether it has changed since it last ran; and the values the assistant (or an applied
 * what-if) just filled in, marked "New" until the person changes them or sends another
 * message. `onFilled` hears when a new draft from the assistant changed anything.
 */
export function useScenarioDraft({ keys, onFilled }: { keys: DraftKeys; onFilled: () => void }) {
  const [draft, setDraft] = useState<ScenarioDraft>(EMPTY_DRAFT);
  const draftRef = useRef(draft);
  useEffect(() => {
    draftRef.current = draft;
  }, [draft]);

  // The draft as it was when it last ran, to say whether the results are current.
  const [ranKey, setRanKey] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<ShownField[]>([]);
  // The latest update in words, for screen readers.
  const [announcement, setAnnouncement] = useState("");

  useEffect(() => {
    const saved = readSession<Partial<ScenarioDraft>>(keys.draft);
    if (saved) setDraft(normalizeDraft(saved));
    setRanKey(readSession<string>(keys.ran));
  }, [keys.draft, keys.ran]);

  const getDraft = useCallback(() => draftRef.current, []);

  const update = useCallback(
    (next: ScenarioDraft) => {
      draftRef.current = next;
      setDraft(next);
      writeSession(keys.draft, next);
    },
    [keys.draft]
  );

  const markRan = useCallback(
    (ran: ScenarioDraft) => {
      const key = draftKey(ran);
      setRanKey(key);
      writeSession(keys.ran, key);
    },
    [keys.ran]
  );

  const forgetRan = useCallback(() => {
    removeSession(keys.ran);
    setRanKey(null);
  }, [keys.ran]);

  const replace = useCallback(
    (next: ScenarioDraft) => {
      const change = draftReplaced(draftRef.current, next);
      setHighlight(change.highlight);
      if (change.announcement) {
        setAnnouncement(change.announcement);
        onFilled();
      }
      update(change.draft);
    },
    [update, onFilled]
  );

  const change = useCallback(
    (next: ScenarioDraft) => {
      const before = draftRef.current;
      setHighlight((h) => unmarkChanged(h, before, next));
      update(next);
    },
    [update]
  );

  const edit = useCallback(
    (patch: DraftPatch) => change(applyDraftPatch(draftRef.current, patch, CURRENT_YEAR)),
    [change]
  );

  const clearHighlight = useCallback(() => setHighlight([]), []);

  return {
    draft,
    getDraft,
    ranKey,
    highlight,
    announcement,
    update,
    replace,
    change,
    edit,
    markRan,
    forgetRan,
    clearHighlight,
  };
}
