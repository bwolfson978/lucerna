/**
 * Where the scenario screen keeps its state between page loads. Session storage holds
 * one tab's conversation, draft and save bookkeeping; local storage holds the panel
 * choice, which carries across tabs. Every key is listed here, and none is ever
 * renamed: a visitor mid-scenario during a deploy keeps their draft and pending save.
 */

export type WorkspaceVariant = "calculator" | "demo";

export const SESSION_KEYS = {
  calculator: {
    conversation: "lucerna:conversation:v1",
    draft: "lucerna:draft:v1",
    ran: "lucerna:draft-ran:v1",
    unsaved: "lucerna:unsaved-runs:v1",
    saved: "lucerna:saved-scenario:v1",
  },
  demo: {
    conversation: "lucerna:demo-conversation:v1",
    draft: "lucerna:demo-draft:v1",
    ran: "lucerna:demo-draft-ran:v1",
    unsaved: "lucerna:demo-unsaved-runs:v1",
    saved: "lucerna:demo-saved-scenario:v1",
  },
} as const;

export function readSession<T>(key: string): T | null {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function writeSession(key: string, value: unknown): void {
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage unavailable; state lives for this page view.
  }
}

export function removeSession(key: string): void {
  try {
    sessionStorage.removeItem(key);
  } catch {
    // Storage unavailable.
  }
}

// Whether the visitor last left the desktop scenario panel open or folded away.
const PANEL_KEY = "lucerna:scenario-panel:v1";

export function readPanelChoice(): boolean | null {
  try {
    const value = localStorage.getItem(PANEL_KEY);
    return value === "open" ? true : value === "closed" ? false : null;
  } catch {
    return null;
  }
}

export function writePanelChoice(open: boolean): void {
  try {
    localStorage.setItem(PANEL_KEY, open ? "open" : "closed");
  } catch {
    // Storage unavailable; the choice lasts for this page view.
  }
}
