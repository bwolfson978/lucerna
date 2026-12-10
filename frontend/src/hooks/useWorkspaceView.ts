"use client";

import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import {
  CONVERSATION,
  detailsInAddress,
  historyEntry,
  isViewEntry,
  resultsInAddress,
  viewFromHistory,
  type View,
} from "@/lib/scenario/views";

/**
 * Which view fills the scenario screen: the conversation, a full results view or the
 * details form. Results and details are history entries, so Back returns to the
 * conversation where the person left it, and a reload reopens the view from the address.
 * `onLeaveConversation` hears when a view covers the conversation.
 */
export function useWorkspaceView({
  isDemo,
  results,
  onLeaveConversation,
}: {
  isDemo: boolean;
  results: Record<string, unknown>;
  onLeaveConversation: () => void;
}) {
  const [view, setView] = useState<View>(CONVERSATION);
  const viewRef = useRef(view);
  useEffect(() => {
    viewRef.current = view;
    if (view.kind !== "conversation") onLeaveConversation();
  }, [view, onLeaveConversation]);
  const scrollBeforeView = useRef(0);
  // After "Ask about this" or a run, land on the newest message instead of the old position.
  const scrollToEndOnReturn = useRef(false);

  const show = useCallback((next: View) => {
    viewRef.current = next;
    setView(next);
  }, []);

  const openView = useCallback(
    (next: View) => {
      if (viewRef.current.kind === "conversation") scrollBeforeView.current = window.scrollY;
      const { state: entry, url } = historyEntry(next, window.location.pathname);
      // From one view to the next, replace, so Back still returns to the conversation.
      if (isViewEntry(window.history.state)) window.history.replaceState(entry, "", url);
      else window.history.pushState(entry, "", url);
      show(next);
      if (next.kind === "results") window.scrollTo({ top: 0 });
    },
    [show]
  );

  const openResults = useCallback((id: string) => openView({ kind: "results", id }), [openView]);

  const closeView = useCallback(() => {
    if (isViewEntry(window.history.state))
      window.history.back(); // popstate restores it
    else show(CONVERSATION);
  }, [show]);

  // Back to the conversation for a new message, landing on the newest one.
  const closeForNewMessage = useCallback(() => {
    if (viewRef.current.kind === "conversation") return;
    scrollToEndOnReturn.current = true;
    closeView();
  }, [closeView]);

  // A link from outside opens on its results, with the conversation underneath so Back
  // stays on the site even in a fresh tab.
  const arriveAtResults = useCallback(
    (id: string, url: string) => {
      window.history.replaceState(null, "", window.location.pathname);
      window.history.pushState({ lucernaResults: id }, "", url);
      show({ kind: "results", id });
    },
    [show]
  );

  useBackAndForward(show, scrollBeforeView, scrollToEndOnReturn);
  useReopenOnReload(isDemo, results, show);

  return { view, openView, openResults, closeView, closeForNewMessage, arriveAtResults };
}

// Back and Forward move between the conversation and a view. Back to the conversation
// returns to where the person was, or to the newest message when they left for a new one.
function useBackAndForward(
  show: (view: View) => void,
  scrollBeforeView: RefObject<number>,
  scrollToEndOnReturn: RefObject<boolean>
) {
  useEffect(() => {
    const onPop = (e: PopStateEvent) => {
      const next = viewFromHistory(e.state);
      show(next);
      if (next.kind !== "conversation") return;
      requestAnimationFrame(() => {
        const top = scrollToEndOnReturn.current
          ? document.documentElement.scrollHeight
          : scrollBeforeView.current;
        scrollToEndOnReturn.current = false;
        window.scrollTo({ top });
      });
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [show, scrollBeforeView, scrollToEndOnReturn]);
}

// A reload reopens the view the address names.
function useReopenOnReload(
  isDemo: boolean,
  results: Record<string, unknown>,
  show: (view: View) => void
) {
  // A reload on the results view reopens it once the conversation is restored.
  useEffect(() => {
    const id = resultsInAddress(window.location.search);
    if (!id || !results[id]) return;
    window.history.replaceState({ lucernaResults: id }, "", window.location.href);
    show({ kind: "results", id });
  }, [results, show]);

  // A reload on the details view reopens it.
  useEffect(() => {
    const details = isDemo ? null : detailsInAddress(window.location.search);
    if (!details) return;
    window.history.replaceState(historyEntry(details, "").state, "", window.location.href);
    show(details);
  }, [isDemo, show]);
}
