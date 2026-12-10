"use client";

import { useEffect, useRef, useState } from "react";
import posthog from "posthog-js";
import { apiClient } from "@/lib/api/client";
import { createScenariosApi } from "@/lib/api/scenarios";
import { loadConversation } from "@/lib/agent/conversation";
import type { OptimizationResult } from "@/lib/types";
import { EMPTY_DRAFT, normalizeDraft, type ScenarioDraft } from "@/lib/scenario/draft";
import {
  asksForNewScenario,
  savedLink,
  savedResults,
  scenarioLink,
  withoutNewScenario,
} from "@/lib/scenario/entryLinks";
import type { useConversation } from "./useConversation";

type AddResult = ReturnType<typeof useConversation>["addResult"];

export interface EntryLinkOptions {
  isDemo: boolean;
  conversationKey: string;
  auth: {
    isLoaded: boolean;
    isSignedIn: boolean;
    getToken: () => Promise<string | null>;
  };
  /** Clear the conversation. */
  reset: () => void;
  addResult: AddResult;
  /** Put a draft in the panel. */
  updateDraft: (draft: ScenarioDraft) => void;
  markRan: (draft: ScenarioDraft) => void;
  forgetRan: () => void;
  /** Begin a new saved copy, or take over a saved row. */
  startNew: () => void;
  adopt: (rowId: string) => void;
  arriveAtResults: (id: string, url: string) => void;
}

/** Whether this tab already holds a result, so a reload on a link doesn't fetch it again. */
const restored = (conversationKey: string, id: string) =>
  !!loadConversation(conversationKey)?.results[id];

/**
 * Opens the scenario screen from a link: a new scenario, a full results link, or a saved
 * scenario. While a link loads, `linkStatus` is "loading"; a link that can't be opened
 * shows an error, and a saved scenario asks a signed-out visitor to sign in first.
 */
export function useEntryLinks(options: EntryLinkOptions) {
  const [linkStatus, setLinkStatus] = useState<"idle" | "loading" | "error">("idle");
  useNewScenarioLink(options);
  useScenarioLink(options, setLinkStatus);
  const saved = useSavedLink(options, setLinkStatus);
  return { linkStatus, ...saved };
}

// "New scenario" starts from a blank form and a new saved copy, even in a tab that was
// working on another one.
function useNewScenarioLink({ isDemo, reset, startNew, forgetRan, updateDraft }: EntryLinkOptions) {
  useEffect(() => {
    if (isDemo || !asksForNewScenario(window.location.search)) return;
    reset();
    startNew();
    forgetRan();
    updateDraft(EMPTY_DRAFT);
    window.history.replaceState(null, "", withoutNewScenario(window.location.href));
  }, [isDemo, reset, startNew, forgetRan, updateDraft]);
}

// A full results link from another app (an MCP App View in ChatGPT or Claude, or a
// shared link) carries its scenario: rebuild and run it, then open its results.
function useScenarioLink(
  { isDemo, conversationKey, updateDraft, markRan, addResult, arriveAtResults }: EntryLinkOptions,
  setLinkStatus: (status: "idle" | "loading" | "error") => void
) {
  const opened = useRef(false);
  useEffect(() => {
    if (isDemo || opened.current) return;
    const link = scenarioLink(window.location.search);
    if (!link) return;
    opened.current = true;
    if (link.known && restored(conversationKey, link.known)) return; // reload
    setLinkStatus("loading");
    apiClient
      .openScenarioLink(link.scenario, link.label)
      .then((result) => {
        const linked = normalizeDraft(result.draft);
        updateDraft(linked);
        markRan(linked);
        addResult(result);
        posthog.capture("full_results_link_opened");
        // The results entry keeps the scenario in its address so the link can still be
        // shared.
        const url = new URL(window.location.href);
        url.searchParams.set("result", result.result_id);
        arriveAtResults(result.result_id, url.toString());
        setLinkStatus("idle");
      })
      .catch(() => setLinkStatus("error"));
  }, [isDemo, conversationKey, updateDraft, markRan, addResult, arriveAtResults, setLinkStatus]);
}

// A saved scenario from "My scenarios" or a chat app re-runs and opens its results.
// Signed-out visitors (often a chat app's own browser) are asked to sign in first, and
// the scenario loads once they have.
function useSavedLink(
  {
    isDemo,
    conversationKey,
    auth,
    updateDraft,
    markRan,
    adopt,
    addResult,
    arriveAtResults,
  }: EntryLinkOptions,
  setLinkStatus: (status: "idle" | "loading" | "error") => void
) {
  const { isLoaded, isSignedIn, getToken } = auth;
  const opened = useRef(false);
  const [savedNeedsSignIn, setSavedNeedsSignIn] = useState(false);
  const [savedError, setSavedError] = useState(false);
  useEffect(() => {
    if (isDemo || opened.current || !isLoaded) return;
    const savedId = savedLink(window.location.search);
    if (!savedId) return;
    setSavedNeedsSignIn(!isSignedIn);
    if (!isSignedIn) return;
    opened.current = true;
    const { id, url } = savedResults(savedId);
    if (restored(conversationKey, id)) return; // reload
    setLinkStatus("loading");
    createScenariosApi(getToken)
      .get(savedId)
      .then(async (detail) => {
        const result = (await apiClient.optimize(
          detail.inputs as unknown as Record<string, unknown>
        )) as OptimizationResult;
        // Keep working on this scenario: its values fill the form, and later runs
        // update it rather than saving a copy.
        if (detail.draft) {
          const draft = normalizeDraft(detail.draft);
          updateDraft(draft);
          markRan(draft);
        }
        adopt(savedId);
        addResult({ result_id: id, label: detail.name, result });
        posthog.capture("saved_scenario_opened");
        arriveAtResults(id, url);
        setLinkStatus("idle");
      })
      .catch(() => {
        setSavedError(true);
        setLinkStatus("idle");
      });
  }, [
    isDemo,
    isLoaded,
    isSignedIn,
    getToken,
    conversationKey,
    addResult,
    updateDraft,
    markRan,
    adopt,
    arriveAtResults,
    setLinkStatus,
  ]);
  return { savedNeedsSignIn, savedError };
}
