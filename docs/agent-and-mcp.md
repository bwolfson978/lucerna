# Conversational Agent and MCP Server

How the assistant on `/calculator` and `/demo` works, how to run it, and how to connect the remote MCP server to Claude, ChatGPT or other MCP clients.

## Architecture

```
frontend (Next.js)                         backend (FastAPI)
  ScenarioWorkspace                          POST /api/agent ── app/agent (loop, prompt, limits, demo)
    conversation ⇄ scenario panel (shared draft)                   │  MCP client (in process, or
    full results (?view=results), details (?view=details)          │  HTTP when AGENT_MCP_URL is set)
                                                                   ▼
  Claude / ChatGPT / any MCP client ───────────────────────▶ /mcp  app/mcp/server.py
                                                               prepare_scenario
                                                               analyze_roth_conversions
                                                               compare_roth_scenarios
                                                               get_tax_brackets
                                                               explain_methodology
                                                               (+ methodology:// resources)
                                                                   │
                                                             app/tools (core logic, scenario draft)
                                                                   │
                                                             app/engine (optimizer, trace)
```

- **One tool surface.** The MCP server is the only place tools are defined. The web assistant is an MCP client of it, so every web conversation exercises exactly what a Claude connector or ChatGPT app gets: the same tool list, descriptions, schemas, errors and results.
- **Stateless tools.** Each call carries the whole scenario and returns the normalized `scenario` to pass next time. Per-year differences from the projection travel as `income_changes`. The browser's draft converts to and from this format (`core.scenario_from_draft` / `core.draft_from_scenario`).
- **Web-only extras stay outside MCP, and outside the model:** the web loop decides what the browser draws from tool results (a View, the scenario summary) and writes the follow-up chips with a small model after the answer (see "A turn, step by step"). Full engine results for the UI are requested per call with `_meta: {"lucerna/ui": true}` and returned in the result's `_meta` under `lucerna/results`, never in what a model sees. The model has no tool that draws anything.
- The engine does all the math. Cards and charts render engine results directly, never numbers the model wrote.

## MCP Apps: who owns the UI

Tool results can carry UI under the MCP Apps extension (`io.modelcontextprotocol/ui`, spec 2026-01-26). The result card for `analyze_roth_conversions` is the first View built this way; the other cards are still native React components in the web app (see "Migration status").

| Responsibility | Owner | Where |
|---|---|---|
| Writing the View (HTML/JS bundle) | MCP server | `mcp-views/src/` (a thin entry around a shared `ui/` component) → built into `backend/app/mcp/views/*.html` |
| Serving it | MCP server | `ui://roth-conversions/result-card.html`, `text/html;profile=mcp-app`, with `_meta.ui.csp` (fonts only) and `prefersBorder: false` |
| Linking tool → View | MCP server | `_meta.ui.resourceUri` on the tool, `visibility: ["model", "app"]` |
| Data contract | MCP server | `structuredContent` for the View, text `content` for the model and text-only hosts |
| Choosing to call the tool | Model | Intent only. It never sees, selects or writes the View. |
| Fetching the View | Host | `resources/read` (`GET /api/mcp-apps/resource`) |
| Isolation | Host | Sandbox proxy on the API's origin (`/mcp-apps/sandbox`), separate from the page's origin, CSP sent as an HTTP header built from the View's declared domains, inner iframe for the View |
| Brokering | Host | `AppBridge` over postMessage (`McpAppFrame.tsx`): tool input/result in, size changes, link requests, and View `tools/call` proxied to `POST /api/mcp-apps/tools/call` (app-visible tools only) |
| Visibility | Host | Tools without `"model"` never reach the model's tool list; tools without `"app"` can't be called by a View |

The same View renders in Claude, ChatGPT or any MCP Apps host with no changes. "See full results" opens the result's `full_results_url` (`what_if_full_results_url` for a what-if), which the server builds (`app/tools/links.py`): `/calculator?view=results&result=<id>&scenario=<encoded scenario>`. Results aren't stored, so the link carries the scenario; the site sends it to `POST /api/scenario-links/open`, which rebuilds and runs it (same scenario, same `result_id`) and opens the results page with the conversation filled in underneath. In our own host, a link to a result the conversation already has opens in place. The model sees the URL too, so in hosts without UI it can share the link.

**Building Views:** `npm run build:views` (repo root). CI fails if `backend/app/mcp/views/` is out of date with its sources (`mcp-views/src/` and `ui/`). The result card is ~365 KB uncompressed, most of it the SDK's MCP client and zod; hosts cache it.

## One component, two renderers (`ui/`)

Cards that appear both in MCP App Views and natively in the web app are defined once, in `ui/`:

- `ui/src/`: display-only React components (`ResultCard`, `ConversionStrip`, `BracketChart` (the tax bracket chart, also used by the results page), `BracketFillChart`, `ScenarioCompareCard`, `ScenarioSummary`, `MetricCard`), plus chart colors, form options and formatters the web app re-exports. Plain data and callbacks in; no app context, data fetching, analytics or Next imports.
- `ui/tailwind/preset.js` and `ui/styles/tokens.css`: the Paper & Pine theme, CSS variables and component classes (`card-recommended`, `eyebrow`, `metric-*`, `btn-*`). The web app's `tailwind.config.ts` and `globals.css` pull them in.

`ui/` is source-only with no `node_modules`; each consumer resolves its `react` import:

| Consumer | How it renders `ui/` |
|---|---|
| Web app (`frontend/`) | Imports `@lucerna/ui` (path alias in `tsconfig.json`, `next.config.js`, `vitest.config.ts`) and renders it with React. `common/MetricCard` wraps the shared one with the app's tooltip. |
| MCP App Views (`mcp-views/`) | esbuild aliases React to `preact/compat` (~15 KB) and Tailwind compiles the same preset and tokens into the View's inline CSS. |

**Data contract.** Views render the tool's `structuredContent` and View `_meta`; native cards render the same shapes, built from full engine results by `frontend/src/lib/results/viewData.ts`. `shared/fixtures/view-data.json` holds one real call of each tool with a View (regenerate with `python -m scripts.generate_view_fixtures` from `backend/`). Backend and frontend tests check both sides against it.

**Drift check.** `e2e/tests/ui-drift.spec.ts` runs a conversation to a result and a what-if, renders both cards (the result card with its bracket chart) as Views inside the sandbox iframes and natively (the host's fallback, shown while a View loads or if it fails), then compares computed styles and sizes of each part. Any visual difference fails CI. `e2e/tests/scenario-view.spec.ts` mounts the `prepare_scenario` View, which the web app doesn't show on its own.

**Deploying.** The frontend imports files outside its directory, so the Vercel project must keep "Include files outside the root directory in the Build Step" enabled (the default).

**Views and where they render:**

| Tool | View | Shared component (ui/) | Web app |
|---|---|---|---|
| `prepare_scenario` | `scenario-summary.html` | `ScenarioSummary` | Not mounted: the host shows the values in its scenario panel (same component, `variant="panel"`, wired to the live draft), marks what changed New, and counts it on the bar above the message box |
| `analyze_roth_conversions` | `result-card.html` | `ResultCard` with `BracketFillChart`: the results page's `BracketChart` at the optimal schedule | Mounted |
| `compare_roth_scenarios` | `scenario-compare.html` | `ScenarioCompareCard` | Mounted |

Chart series the model doesn't need (yearly income, required withdrawals, conversions and added tax, plus the brackets and standard deduction) travel in the tool result's `_meta["lucerna/view"]` (`backend/app/tools/views.py`), which hosts pass to Views but not to the model. Buttons that act for the user ("Run the numbers", "Apply to my scenario") send a chat message with `ui/message` (`ui/src/messages.ts`); the prompts and MCP server instructions tell the model how to handle them, so every host behaves the same. `get_tax_brackets` and `explain_methodology` return reference text and have no View; suggestion chips are web-only.

## Configuration (backend)

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Required for the live assistant. Without it the scenario panel runs the engine directly and `/demo` uses its scripted version. |
| `LUCERNA_ANTHROPIC_API_KEY` | none | Fallback for `ANTHROPIC_API_KEY`, for environments that reserve that name (Claude Code cloud sessions). |
| `AGENT_MODEL` | none (Doppler) | Model for the agent loop and demo generation. Set only in Doppler; required once a key is set, unless `AGENT_OFFLINE`. |
| `AGENT_EFFORT` | `medium` | `output_config.effort` for each model call. |
| `AGENT_TASK_MODEL` | none (Doppler) | Small, fast model that writes the follow-up questions under a reply (one short call per answered result question, 8 second limit, no retries). |
| `AGENT_MESSAGES_PER_CONVERSATION` | `20` | User messages per conversation. |
| `AGENT_MESSAGES_PER_IP_PER_DAY` | `60` | Agent messages per client IP per day. |
| `AGENT_DAILY_SPEND_USD` | `50` | Estimated model spend per day before the assistant pauses. Each message in progress holds a worst-case turn cost (about $4.50 on Sonnet) against it until it finishes, so turns running together cannot go over. |
| `AGENT_CACHE_DIR` | `backend/.cache` | Where the generated demo conversation is cached. |
| `MCP_ANALYSES_PER_IP_PER_DAY` | `25` | Fresh analyses (optimizer runs that aren't cached) per anonymous caller per day, keyed by client IP. Other tool calls and cached results are free. |
| `MCP_ANALYSES_PER_USER_PER_DAY` | `100` | The same, for signed-in callers (once MCP sign-in lands). |
| `MCP_ANONYMOUS_ANALYSES_PER_DAY` | `3000` | Fresh analyses per day across all anonymous callers. Signed-in callers don't count toward it. |
| `MCP_MAX_CONCURRENT_ANALYSES` | `2` | Optimizer runs in progress at once from MCP tools. |
| `MCP_ANALYSIS_QUEUE_SECONDS` | `10` | How long a run waits for a free slot before the tool answers "busy". |
| `MCP_AUTH_ISSUER` | unset | Clerk Frontend API URL that issues MCP sign-in tokens (production: `https://clerk.rothconversionsoptimizer.com`). Unset turns MCP sign-in off: the account tools say saving isn't available and nothing else changes. |
| `MCP_AUTH_SCOPES` | `profile email` | Scopes clients request at sign-in. |
| `AGENT_MCP_URL` | unset | When set (e.g. `http://localhost:8000/mcp`), the web assistant reaches its tools over streamable HTTP instead of in process. The E2E suite uses it. **Production: leave it unset** (in process, no network hop). If you do set it, also set `MCP_INTERNAL_TOKEN`. |
| `SITE_URL` | `https://rothconversionsoptimizer.com` | Website that `full_results_url` links point to. |
| `MCP_INTERNAL_TOKEN` | unset | Shared secret the web assistant sends (`x-lucerna-internal` header) when it calls `/mcp` over HTTP, so its calls skip the per-caller analysis limits. Its users are already limited at `/api/agent`. Without it, `AGENT_MCP_URL` logs a warning and the backend's own calls use up its IP's daily allowance. |
| `AGENT_OFFLINE` | unset | `1` replaces the model with a rule-based stand-in (development and E2E only). |

Limits are kept in process memory, which fits the single Railway instance. Move them to Redis or Postgres before scaling out.

**Is the assistant up?** `GET /health/assistant` (`app/api/health.py`) sends one one-token request through the assistant's own client, key and model, and answers 200 `{"status": "ok"}` or 503 with the cause, for example `401 authentication_error` for a key that has expired or been deleted and `402 billing_error` for an unpaid account. The assistant hides those failures from visitors so the rest of the site keeps working; this is where they show. A good answer is kept for five minutes and a bad one for one, so the public path can't be used to run up requests. `assistant-health.yml` calls it on production every day and fails, with what to fix, when it is not 200. `/health` stays a plain liveness check that never calls the model, since Railway uses it to judge a deploy.

## Local development

```bash
# Backend with the offline stand-in (no API key needed)
cd backend && AGENT_OFFLINE=1 uvicorn app.main:app --reload --port 8000

# Or with the real model
cd backend && ANTHROPIC_API_KEY=... uvicorn app.main:app --reload --port 8000

cd frontend && npm run dev
```

E2E (uses the offline stand-in automatically): `cd e2e && npx playwright test`. Specs import `test` and `expect` from `e2e/fixtures/test.ts`, which fails any test whose pages (iframes included) throw an uncaught error; `e2e/tests/page-errors.spec.ts` enforces the import.

## Agent stream protocol

`POST /api/agent` with `{message, messages, draft}` returns server-sent events:

| Event | Payload | UI |
|---|---|---|
| `text_delta` | `text` | Streams into the current reply |
| `tool_start` | `name`, `status` | Status line while the model writes a tool call ("Running the optimizer") |
| `status` | `text` | Status line moves on: the tool is running ("Running the optimizer for 2026 to 2064"), then "Writing a reply" |
| `draft` | `draft`, `missing` | Updates the shared scenario (the scenario panel marks the changed values New) |
| `result` | `result_id`, `label`, `result`, `draft?` | Stores a full engine result for cards and the full results view |
| `part` | `part` | Renders a card: `scenario_summary`, `result_headline`, `scenario_compare`, `suggestions` |
| `error` | `code`, `message` | Notice; after `unavailable` and limit codes, Run the numbers calls the engine directly |
| `done` | `messages` | API-format turns to append to the stored history |

The browser stores `messages` exactly as returned and sends them back. Never edit earlier turns: thinking blocks and prompt caching depend on an unchanged prefix.

**A turn, step by step.** The model never does anything itself. Each model call returns a proposal: text, tool requests, or both. The loop (`app/agent/loop.py`) decides what happens to each piece:

1. The browser posts the message, the stored history and the scenario draft to `POST /api/agent`.
2. The loop calls the model. Proposed text streams to the browser as `text_delta`; a tool request shows its status line (`tool_start`).
3. The loop runs each requested tool through the MCP server, first moving the status line on to what this call is looking up (`status`), and to "Writing a reply" once the tools have answered. `app/agent/toolbox.py` turns the result into what the browser draws: a tool with a View becomes an `mcp_app` part, a complete scenario from `prepare_scenario` becomes a `scenario_summary` part, and full results become `result` events. The model's copy of the result goes back in the next call.
4. Steps 2 and 3 repeat while a proposal contains tool requests (at most 8 model calls and 12 tool calls per message). The proposal with none is the answer.
5. When the answer is about a result, the loop asks a small model (`AGENT_TASK_MODEL`, `ModelClient.task`) for two or three follow-up questions and sends them as a `suggestions` part (`app/agent/suggestions.py`). It gets the scenario, the person's recent messages and the answer. No result yet, or a turn that changed the scenario, gets none. A timeout or failure means no chips, never a failed turn. The chips are not stored in the history and the main model never sees them.
6. `done` carries the messages to store.

So one place decides each thing: the model proposes lookups and reply text, the loop runs the lookups, and the browser maps parts to components (`PartView` in `ConversationThread.tsx`, or the View inside a card). Don't add a tool whose job is to draw something, or tool-result text that tells the model what the user has seen.

**The answer comes after the last tool call.** Only `text` blocks stream to the user. On Claude Sonnet 5.5, text longer than a sentence or two that the model writes before a tool call in the same response comes back as a progress-update `thinking` block, which is empty by default and never shown, while the model still sees it as written. A short remark stays `text`. So the prompt describes the turn in the order the user reads it: one short sentence before a lookup ("Let me compare that with retiring at 58."), which streams at once and is followed by the tool's status label, then the answer after the last tool call. Don't tell the model to write an answer, or anything with numbers in it, and then call a tool.

**The status line is written by the loop, from the tool call.** One line sits beside the progress dot while a turn runs, and it follows the turn through three stages: the model starts a tool call ("Comparing scenarios"), the call's arguments are in and the tool runs ("Comparing with “Retire at 58”", "Checking the methodology: Medicare Surcharges (IRMAA)", "Running the optimizer for 2026 to 2064"), and the tools have answered ("Writing a reply"). The lines are built in `app/agent/toolbox.py` ("The status line") from the tool's name and arguments, so they cost no tokens or waiting and can't state a result. The model writes none of it. A new tool gets a line there; without one it shows "Working".

The API has nothing better to put there (issue #230, measured live in November 2026). Its progress summaries (`thinking.display: "updates"`) never appeared in 54 tool-calling responses: text before the first tool call of a response comes back as plain `text` at any length, and only long text between two tool calls is summarized. Its reasoning summaries (`display: "summarized"`) appeared in 7 of 25 tool-calling responses, arrive whole just before the tool call, and read as private deliberation (tool names, the model's rules for itself, unchecked numbers).

## The /demo tour

`/demo` replays Margaret's cached conversation (`GET /api/agent/demo`) through
`useConversation().replay`, which can wait at named stops (`ReplayStop`). The tour in
`frontend/src/lib/demo/` explains five of them: `tourSteps.ts` holds the copy and which
stop each step belongs to, and `tour.ts` shows the step with [Driver.js](https://driverjs.com)
(spotlight, popover, keyboard) styled by `tour.css`. Closing the tour lets the rest play
through; with reduced motion the conversation appears at once and there is no tour. A
generated demo with a turn that has no written reply is not cached; the scripted version
is served until the next start, and a cached file that holds one is ignored.

## Evals

```bash
cd backend
python -m evals.run_agent_evals              # live model (spends API credit)
python -m evals.run_agent_evals --offline    # harness smoke test
python -m evals.run_agent_evals --case should-i-do-this --repeat 5
```

Reports land in `backend/evals/results/` (git-ignored). Run the live set after any prompt or tool change; the demo conversation regenerates automatically when either changes.

## Connecting the MCP server

The server speaks MCP over streamable HTTP at `https://<backend-host>/mcp`. No sign-in is needed to connect or to run any analysis.

**Sign-in** (`app/mcp/auth.py`) is lazy and only for the account tools: `save_scenario`, `list_saved_scenarios` and `open_saved_scenario`, which share the website's saved scenarios ("My scenarios"). Clerk's production instance is the OAuth authorization server.

- A `tools/call` for an account tool without a valid token gets HTTP 401 with `WWW-Authenticate: Bearer resource_metadata=".../.well-known/oauth-protected-resource/mcp", scope="..."`, sent before the MCP SDK runs (a tool error inside a 200 never starts sign-in). Claude shows a Connect card and retries the call after sign-in. Every other request passes through.
- `/.well-known/oauth-protected-resource[/mcp]` names the Clerk issuer; `/.well-known/oauth-authorization-server` proxies Clerk's metadata for clients written to older drafts.
- Tokens are Clerk OAuth access tokens (JWT), checked offline for signature, issuer and expiry; `sub` is the Clerk user id, the same as on the website. A valid token on any call makes the caller `user:<id>` for the analysis limits.
- Each tool declares ChatGPT `securitySchemes` in `_meta` (`noauth`, or `oauth2` for account tools), and an account tool called without sign-in in process returns `_meta["mcp/www_authenticate"]`.
- Clerk dashboard (OAuth applications, Settings): publish CIMD and DCR support, and use JWT access tokens. The web assistant's toolbox hides the account tools (the website has its own save).

**Feedback** (`app/tools/feedback.py`): `send_feedback` and `report_problem` are open to everyone (no sign-in) and send a `survey sent` event to one of two API surveys in PostHog ("Feedback" and "Report a problem"), the same path as the website's form (`POST /api/feedback`). Each event carries `source`: `web` for the website form, otherwise the MCP client as `app.mcp.analytics` names it (`claude`, `chatgpt`, `lucerna_web`, `other`); a signed-in user's report is filed under their Clerk id, anonymous chat reports get no person profile. The tool descriptions tell the model to show the user the text and send only on their OK. Limits: `FEEDBACK_PER_CALLER_PER_DAY` (10) and `FEEDBACK_PER_DAY` (500) across everyone. The survey and question ids are constants in that module.

**Limits** (`app/mcp/limits.py`): only fresh optimizer runs count, so building a scenario, brackets, methodology and re-running a cached result are free. Limits are per caller per day (UTC), with an anonymous ceiling across everyone and a cap on runs in progress. Claude's requests arrive from a pool of Anthropic addresses, so for Claude users the per-IP allowance is shared; the ceiling and the concurrency cap do most of the protecting there. A refused analysis returns a tool error with `limit_reached` (`daily_limit`, `capacity` or `busy`), `resets_at`, and a `full_results_url` so the user can run the scenario on the website instead. View buttons in the web app (`/api/mcp-apps/tools/call`) count against the browser's IP the same way.

**Reply ratings** (`app/agent/feedback.py`, website only): thumbs under each assistant reply, with a short optional form (a dialog, or a sheet on phones; `ReplyFeedback.tsx`). The `done` event of `POST /api/agent` carries the turn's `trace_id`, which is both PostHog's `$ai_trace_id` and the Langfuse trace id. `POST /api/agent/feedback` stores the rating as Langfuse scores on that trace: `user_rating` (boolean, the note as its comment, emails and phone numbers masked) and `user_issue` (the reason for a thumbs down), with fixed ids so a change overwrites and a cleared rating deletes. PostHog gets `assistant_reply_rated` with `rating`, `reason` and `has_note`, never the note. The page sends one request at a time per reply with a rising `seq`, and the server ignores an older one (`formal/tla/ReplyRating.tla`). Limits: `REPLY_RATINGS_PER_CALLER_PER_DAY` (200) and `REPLY_RATINGS_PER_DAY` (5,000). Use `user_rating` to check the LLM judges against real people, and thumbs-down traces as leads for scrubbed eval cases.

**Analytics** (`app/mcp/analytics.py`): every tool call sends one PostHog event, `mcp_tool_called`, through the API's PostHog client (`POSTHOG_PROJECT_TOKEN`; nothing is sent without it). Properties: `tool`, `client` (`claude` or `chatgpt` from the User-Agent, ChatGPT's `openai/*` request meta as a fallback, `lucerna_web` for the web assistant, else `other`), `signed_in`, `is_error`, `error` (`incomplete`, a `limit_reached` code, `exception` or `other`), `fresh_analyses`, `duration_ms`, `user_agent`, and `locale` when ChatGPT sends one. The distinct id is the Clerk user id when signed in (so chat and website usage are one person), `chatgpt:<openai/subject>` for anonymous ChatGPT users, and a fresh `mcp-anon:` id per call otherwise, so anonymous Claude usage counts calls, not people. Anonymous events have no person profile. Links returned to a chat app (`full_results_url`, `open_url`, `my_scenarios_url`, `website`) carry `utm_source=claude|chatgpt&utm_medium=mcp`, so website visits from a chat are credited to it.

- **Claude:** add a custom connector and enter the `/mcp` URL. In a conversation, enable the connector and ask a Roth conversion question.
- **ChatGPT:** with developer mode enabled, create a connector pointing at the same URL.
- **Any MCP client:** configure a remote (streamable HTTP) server with the URL. Inspect it with `npx @modelcontextprotocol/inspector`.

Tools are read-only and stateless: each call carries the full scenario, and each result returns the normalized `scenario` for the next call. A typical flow is `prepare_scenario` until nothing is missing, confirm with the user, then `analyze_roth_conversions`, then `compare_roth_scenarios` for what-ifs. Missing required inputs come back as a tool error with a `missing_required` list so the client's model asks the user instead of guessing.

Next steps: a privacy page on the website, then submission to the Claude connector directory and the ChatGPT app directory.
