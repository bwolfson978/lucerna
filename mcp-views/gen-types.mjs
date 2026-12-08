// Generate ui/src/schema.gen.ts (the types) and ui/src/fields.gen.ts (how each scenario
// field is shown, and a new draft) from shared/schema/lucerna.schema.json, which the
// backend exports from its Pydantic models (backend/scripts/export_schema.py).
//
//   npm run gen:types
//
// The output is committed. CI runs this and fails if a committed file differs.
import { readFile, writeFile } from "node:fs/promises";
import { compile } from "json-schema-to-typescript";
import { format } from "prettier";

const SCHEMA = new URL("../shared/schema/lucerna.schema.json", import.meta.url);
const OUTPUT = new URL("../ui/src/schema.gen.ts", import.meta.url);
const FIELDS_OUTPUT = new URL("../ui/src/fields.gen.ts", import.meta.url);
const PRETTIERRC = new URL("../frontend/.prettierrc", import.meta.url);

const BANNER = `/* eslint-disable */
// Generated from shared/schema/lucerna.schema.json. Do not edit.
// The definitions are the Pydantic models in backend/app. To change a type, change its
// model, then run \`python -m scripts.export_schema\` in backend/ and \`npm run gen:types\`
// in mcp-views/.`;

const schema = JSON.parse(await readFile(SCHEMA, "utf8"));
const prettierrc = JSON.parse(await readFile(PRETTIERRC, "utf8"));
// The same style the repo formats ui/ with, so the formatter leaves the files alone.
const style = { ...prettierrc, plugins: [] };
const types = await compile(schema, "LucernaModels", {
  bannerComment: BANNER,
  // A model's fields are all there are: no index signature on every interface.
  additionalProperties: false,
  // `min_length=1` on a list would become a tuple type that no built array satisfies.
  ignoreMinAndMaxItems: true,
  format: true,
  style,
});
await writeFile(OUTPUT, types);
console.log(`Wrote ${OUTPUT.pathname}`);

// A field's limits sit on the field, or on its not-null side when it may be null.
const limits = (field) =>
  [field, ...(field.anyOf ?? [])].find((side) => "minimum" in side || "maximum" in side) ?? {};
const draft = Object.entries(schema.$defs.ScenarioDraft.properties);
const newDraft = Object.fromEntries(draft.map(([name, field]) => [name, field.default]));
const shown = Object.fromEntries(
  draft
    .filter(([, field]) => field.label)
    .map(([name, field]) => [
      name,
      {
        label: field.label,
        phrase: field.phrase,
        needed: field.needed,
        min: limits(field).minimum,
        max: limits(field).maximum,
      },
    ])
);
const fields = `${BANNER}
import type { ScenarioDraft } from "./schema.gen";

/** How a scenario field is shown, as its model declares it (backend app/tools/draft.py). */
export interface FieldDescription {
  /** Its name on the form and on the summary card. */
  label: string;
  /** How it reads in a sentence, for a field the plan needs. */
  phrase?: string;
  /** The plan cannot run without it: always, or when filing jointly. */
  needed?: "always" | "jointly";
  /** The least and the most it can be. */
  min?: number;
  max?: number;
}

/** A new draft: every field at its default. */
export const NEW_SCENARIO_DRAFT = ${JSON.stringify(newDraft)} satisfies ScenarioDraft;

/** The scenario fields that are shown, in the model's order. */
export const SCENARIO_FIELDS = ${JSON.stringify(shown)} satisfies Partial<
  Record<keyof ScenarioDraft, FieldDescription>
>;
`;
await writeFile(FIELDS_OUTPUT, await format(fields, { ...style, parser: "typescript" }));
console.log(`Wrote ${FIELDS_OUTPUT.pathname}`);
