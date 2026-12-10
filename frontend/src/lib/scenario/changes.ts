/**
 * What changed between two versions of the scenario draft: for marking the values the
 * assistant just filled in, counting them on the scenario bar, and announcing the update
 * to screen readers.
 */

import { ROW_FIELDS } from "@lucerna/ui";
import { EMPTY_DRAFT, normalizeDraft, type ScenarioDraft } from "./draft";

/** Draft fields the scenario panel shows. */
export type ShownField = (typeof ROW_FIELDS)[keyof typeof ROW_FIELDS][number];

/** The panel row each field is shown in, in the order the panel shows them. Fields in
 * one row read as one detail to the person: state now and later, the ACA settings. */
const ROW_OF = new Map<ShownField, string>(
  Object.entries(ROW_FIELDS).flatMap(([row, fields]) => fields.map((field) => [field, row]))
);

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

/** Fields whose values differ between two drafts. */
export function changedFields(before: ScenarioDraft, after: ScenarioDraft): ShownField[] {
  return [...ROW_OF.keys()].filter((f) => !same(before[f], after[f]));
}

/** How many details a set of changed fields makes, with state now and later as one. */
export function detailCount(fields: readonly ShownField[]): number {
  return new Set(fields.map((f) => ROW_OF.get(f))).size;
}

/** How many details changed, and whether every one of them was empty (or a default) before. */
export function detailChanges(
  before: ScenarioDraft,
  after: ScenarioDraft
): { count: number; allNew: boolean } {
  const changed = changedFields(before, after);
  const allNew = changed.every((f) => {
    const was = before[f];
    return (
      was == null ||
      same(was, EMPTY_DRAFT[f]) ||
      (Array.isArray(was) && was.length === 0) ||
      was === false
    );
  });
  return { count: detailCount(changed), allNew };
}

/** One line on what an update did to the scenario, such as "Added 5 details to your scenario". */
export function changeSummary(before: ScenarioDraft, after: ScenarioDraft): string {
  const { count, allNew } = detailChanges(before, after);
  if (count === 0) return "Your scenario is ready to check";
  const details = `${count} ${count === 1 ? "detail" : "details"}`;
  return allNew ? `Added ${details} to your scenario` : `Updated ${details} in your scenario`;
}

/**
 * What a new draft from the assistant (or an applied what-if) does: the draft as kept,
 * the values to mark "New", and the line for screen readers when anything changed.
 */
export function draftReplaced(
  before: ScenarioDraft,
  next: ScenarioDraft
): { draft: ScenarioDraft; highlight: ShownField[]; announcement: string | null } {
  const draft = normalizeDraft(next);
  const highlight = changedFields(before, draft);
  const announcement = highlight.length > 0 ? changeSummary(before, draft) : null;
  return { draft, highlight, announcement };
}

/** The "New" marks left once the person has changed some of those values themselves. */
export function unmarkChanged(
  highlight: readonly ShownField[],
  before: ScenarioDraft,
  after: ScenarioDraft
): ShownField[] {
  const changed = changedFields(before, after);
  return highlight.filter((f) => !changed.includes(f));
}

/**
 * A stable key for a draft, to tell whether it has changed since it was last run. Keys
 * are sorted and empty values dropped, so a draft from the assistant and the same draft
 * edited here match.
 */
export function draftKey(draft: ScenarioDraft): string {
  return JSON.stringify(draft, (_, value: unknown) =>
    value && typeof value === "object" && !Array.isArray(value)
      ? Object.fromEntries(
          Object.entries(value as Record<string, unknown>)
            .filter(([, v]) => v != null)
            .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
        )
      : value
  );
}
