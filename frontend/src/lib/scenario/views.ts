/**
 * What fills the scenario screen beside the panel. Results and details are history
 * entries, so the browser's Back button returns to the conversation, and a reload
 * reopens the same view from the address.
 */

import type { DetailsSection } from "@/components/conversation/ScenarioPanel";

export type View =
  | { kind: "conversation" }
  | { kind: "results"; id: string }
  | { kind: "details"; section?: DetailsSection };

export const CONVERSATION: View = { kind: "conversation" };

/** The view a history entry holds. */
export function viewFromHistory(state: unknown): View {
  const s = state as { lucernaResults?: string; lucernaDetails?: string } | null;
  if (s?.lucernaResults) return { kind: "results", id: s.lucernaResults };
  if (s?.lucernaDetails) {
    const section = s.lucernaDetails as DetailsSection | "all";
    return { kind: "details", section: section === "all" ? undefined : section };
  }
  return CONVERSATION;
}

/** The history entry and address for a view. The conversation is the page itself. */
export function historyEntry(view: View, pathname: string): { state: object; url: string } {
  if (view.kind === "results") {
    return { state: { lucernaResults: view.id }, url: `?view=results&result=${view.id}` };
  }
  if (view.kind === "details") {
    return {
      state: { lucernaDetails: view.section ?? "all" },
      url: `?view=details${view.section ? `&section=${view.section}` : ""}`,
    };
  }
  return { state: {}, url: pathname };
}

export const isViewEntry = (state: unknown) => viewFromHistory(state).kind !== "conversation";

/** The results a reload of the results view reopens, from the page's address. */
export function resultsInAddress(search: string): string | null {
  const params = new URLSearchParams(search);
  const id = params.get("result");
  return params.get("view") === "results" && id ? id : null;
}

/** The details view a reload of it reopens, from the page's address. */
export function detailsInAddress(search: string): View | null {
  const params = new URLSearchParams(search);
  if (params.get("view") !== "details") return null;
  const section = params.get("section") as DetailsSection | null;
  return { kind: "details", section: section ?? undefined };
}
