"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import posthog from "posthog-js";
import { hasDraftValues, normalizeDraft, type ScenarioDraft } from "@/lib/scenario/draft";
import { readPanelChoice, readSession, writePanelChoice } from "@/lib/scenario/storage";

const isDesktop = () => window.matchMedia?.("(min-width: 1024px)").matches ?? false;

/** Where the person opened the scenario from. */
export type ScenarioOpener = "bar" | "strip" | "intro";

/**
 * Whether the desktop panel starts open: the visitor's own choice when they made one,
 * otherwise open for the demo or when the scenario already has values.
 */
export function startsOpen(
  choice: boolean | null,
  isDemo: boolean,
  saved: Partial<ScenarioDraft> | null
): boolean {
  return choice ?? (isDemo || (saved != null && hasDraftValues(normalizeDraft(saved))));
}

/**
 * The scenario panel on desktop, open or folded to its strip, and the sheet that shows
 * the same scenario on phones. The visitor's panel choice is kept on this device; until
 * they make one, `offer` opens the panel when the assistant fills the scenario in.
 */
export function usePanel({ isDemo, draftKey }: { isDemo: boolean; draftKey: string }) {
  const [open, setOpen] = useState(false);
  const [animate, setAnimate] = useState(false);
  const chosen = useRef(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  // Bumped each time the panel is shown on purpose, so it can bring focus to itself.
  const [revealKey, setRevealKey] = useState(0);

  useEffect(() => {
    const choice = readPanelChoice();
    chosen.current = choice != null;
    setOpen(startsOpen(choice, isDemo, readSession<Partial<ScenarioDraft>>(draftKey)));
  }, [isDemo, draftKey]);

  const slide = useCallback((next: boolean) => {
    setAnimate(true);
    setOpen(next);
  }, []);

  const choose = useCallback(
    (next: boolean) => {
      chosen.current = true;
      writePanelChoice(next);
      slide(next);
    },
    [slide]
  );

  const offer = useCallback(() => {
    if (!chosen.current) slide(true);
  }, [slide]);

  // The panel on desktop (bringing focus to it), the sheet on phones.
  const show = useCallback(
    (from: ScenarioOpener) => {
      if (isDesktop()) {
        choose(true);
        setRevealKey((k) => k + 1);
        posthog.capture("scenario_panel_toggled", { open: true, from });
      } else {
        setSheetOpen(true);
        posthog.capture("scenario_sheet_opened", { from });
      }
    },
    [choose]
  );

  const hide = useCallback(() => {
    choose(false);
    posthog.capture("scenario_panel_toggled", { open: false, from: "hide" });
  }, [choose]);

  const closeSheet = useCallback(() => setSheetOpen(false), []);

  return { open, animate, revealKey, sheetOpen, show, hide, offer, closeSheet };
}
