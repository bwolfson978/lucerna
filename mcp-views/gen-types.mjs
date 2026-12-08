// Generate ui/src/schema.gen.ts from shared/schema/lucerna.schema.json, which the
// backend exports from its Pydantic models (backend/scripts/export_schema.py).
//
//   npm run gen:types
//
// The output is committed. CI runs this and fails if the committed file differs.
import { readFile, writeFile } from "node:fs/promises";
import { compile } from "json-schema-to-typescript";

const SCHEMA = new URL("../shared/schema/lucerna.schema.json", import.meta.url);
const OUTPUT = new URL("../ui/src/schema.gen.ts", import.meta.url);
const PRETTIERRC = new URL("../frontend/.prettierrc", import.meta.url);

const BANNER = `/* eslint-disable */
// Generated from shared/schema/lucerna.schema.json. Do not edit.
// The definitions are the Pydantic models in backend/app. To change a type, change its
// model, then run \`python -m scripts.export_schema\` in backend/ and \`npm run gen:types\`
// in mcp-views/.`;

const schema = JSON.parse(await readFile(SCHEMA, "utf8"));
const prettierrc = JSON.parse(await readFile(PRETTIERRC, "utf8"));
const types = await compile(schema, "LucernaModels", {
  bannerComment: BANNER,
  // A model's fields are all there are: no index signature on every interface.
  additionalProperties: false,
  // `min_length=1` on a list would become a tuple type that no built array satisfies.
  ignoreMinAndMaxItems: true,
  format: true,
  // The same style the repo formats ui/ with, so the formatter leaves the file alone.
  style: { ...prettierrc, plugins: [] },
});
await writeFile(OUTPUT, types);
console.log(`Wrote ${OUTPUT.pathname}`);
