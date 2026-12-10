/**
 * Links that open the scenario screen on something other than this tab's own
 * conversation: a new scenario from "My scenarios" (`?new=1`), a full results link from
 * a chat app or a person who shared it (`?view=results&scenario=...`), and a saved
 * scenario (`?saved=<id>`). Each reads the page's address.
 */

/** Whether the address asks for a new scenario. */
export const asksForNewScenario = (search: string) => new URLSearchParams(search).has("new");

/** The address without its new-scenario request, to replace it once handled. */
export function withoutNewScenario(href: string): string {
  const url = new URL(href);
  url.searchParams.delete("new");
  return url.pathname + url.search;
}

export interface ScenarioLink {
  /** The scenario, as the link carries it. */
  scenario: string;
  /** The name to give its results. */
  label: string | null;
  /** The results id this tab gave it, when the link has been opened here before. */
  known: string | null;
}

/** The scenario a full results link carries. */
export function scenarioLink(search: string): ScenarioLink | null {
  const params = new URLSearchParams(search);
  const scenario = params.get("scenario");
  if (params.get("view") !== "results" || !scenario) return null;
  return { scenario, label: params.get("label"), known: params.get("result") };
}

/** The saved scenario a link opens. */
export const savedLink = (search: string) => new URLSearchParams(search).get("saved");

/** The results id a saved scenario opens under, and the address of its results. */
export function savedResults(savedId: string): { id: string; url: string } {
  const id = `saved-${savedId}`;
  return { id, url: `?view=results&result=${id}&saved=${savedId}` };
}
