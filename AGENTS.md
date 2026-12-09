# Lucerna

Roth conversion optimizer — "See your financial future clearly."

## Agent setup

This file is the single set of instructions for any coding agent (Codex, Cursor, Copilot, Gemini CLI, Claude Code and others). `CLAUDE.md` only imports it. Repo skills live in `.agents/skills/<name>/SKILL.md` in the open Agent Skills format; `.claude/skills` is a symlink to the same folder so Claude Code finds them too. Add or change skills there, keep them tool-neutral (plain shell and scripts, no agent-specific tool names), and edit this file rather than `CLAUDE.md`.

## Before you start

On a fresh clone or machine, or when `node`, `npm`, `python` or a `node_modules` folder is missing, run the `setup-lucerna` skill (`.agents/skills/setup-lucerna/scripts/setup.sh`) before anything else, then `source .agents/skills/setup-lucerna/scripts/env.sh` in each new shell.

Read `README.md` for how the product and services fit together, and ask the user which task they're picking up.

## Architecture

- **Frontend:** Next.js 14+ (App Router), TypeScript, Tailwind → deployed to Vercel
- **Backend:** Python, FastAPI, Pydantic → deployed to Railway
- **Tracing and evals:** Langfuse for website assistant traces and LLM-judge scores (see "Conversation tracing")
- **AI:** Anthropic Claude Sonnet, called from backend — never from frontend
- **Charts:** ApexCharts (standard charts) + custom SVG/HTML (bracket visualization, landing explainers)
- **Monorepo:** `frontend/` and `backend/` are independently deployable services

## Core principles

- **Deterministic engine + AI explanation layer.** The optimization engine does the math and produces a structured reasoning trace. The AI translates that trace into natural language. The AI never computes financial results.
- **Progressive disclosure.** Simplicity first, complexity on demand. Headline results up front; detailed analysis available on scroll/click.
- **One definition per card.** Cards shown both natively and in MCP App Views live in `ui/` (display-only React, shared Tailwind preset and tokens). The web app imports them; Views render them through preact/compat. Change the shared component, not a copy. See `docs/agent-and-mcp.md`.
- **Storybook is the component catalog.** Adding or changing a component in `ui/src/`, `components/ui/` or `components/common/` means adding or updating its stories in the same PR. See `docs/storybook.md`.
- **UI PRs show before and after.** A PR that changes `frontend/`, `ui/` or `mcp-views/` (or backend output the UI renders) carries side-by-side screenshots at desktop and phone width in its Before / After section, and the same images go in the chat message that says the PR is up. Use the `pr-evidence` skill; `run-lucerna` covers starting the app. Both live in `.agents/skills/`.
- **Model the tricky parts.** Ordering-sensitive state and tax rules have formal models in `formal/`, kept in step with the code. See "Formal models".
- **Mobile-first.** All UI must be responsive from the start — many users arrive from Reddit on phones.

## Design aesthetic

The current aesthetic is **"Paper & Pine"** — a light, editorial design with warm paper backgrounds, deep pine green (#1b4332) as the brand color, ember (#f26522) reserved for costs and danger, three-font typography (Playfair Display, Inter, IBM Plex Mono), and animated, interactive explainer diagrams. When working on any frontend code, follow the design spec in `docs/design-aesthetic.md`. It defines Lucerna's visual language — colors, typography, spacing, component patterns, chart styling, and anti-patterns. Read it before building or modifying UI.

## Design system
Paper & Pine: https://claude.ai/artifact/DmM5iwLcxeTE8rA6siDr1M
Before UI work, read its project/README.md and the README of each component you touch.
Source of truth for values stays in code: ui/tailwind/preset.js, ui/styles/tokens.css,
ui/src/colors.ts, docs/design-aesthetic.md. The page is a read-only copy built from the
code. A PR that changes `ui/`, `frontend/src/components/ui/`, `shared/fixtures/view-data.json`
or the skill's own folder updates the previews and notes in `.agents/skills/design-system-sync/`
where needed, and ends, once it has merged, with the `design-system-sync` skill run from
master. Never edit the page by hand.

## Frontend guidelines

The UI is for financially literate people who are not financial professionals. All backend and financial concepts must be translated into plain English before reaching the user:

- "Estimated lifetime tax savings" not "NPV" or "net present value"
- "Impact on after-tax wealth (today's dollars)" not "discounted cash flow"
- "Projected balance" not "terminal value"
- Show multiple scenarios and tradeoffs, not a single "optimal" directive
- **No emdashes (—) in user-facing copy.** They look AI-generated. Use commas, periods, colons, or rewrite the sentence instead. This applies to all visible text: headings, descriptions, tooltips, labels, placeholders. Code comments are fine.

The AI conversation layer must use educational framing (legal requirement):
- Never "you should" — use "the analysis shows" / "based on your inputs"
- Frame outputs as scenario analysis, not financial advice

## Backend guidelines

- All API inputs and outputs use Pydantic models
- **Settings:** the backend reads environment variables only through `app/config.py` (one typed `Settings` class, listed in `backend/.env.example`); the frontend gets the backend and site URLs from `src/lib/utils/constants.ts` (`API_URL`, `SITE_URL`). Add new backend settings to `Settings`, not as `os.environ` reads elsewhere. Values come from Doppler, which syncs them to Railway, Vercel and GitHub Actions; add or change a value in Doppler, never on a host (`docs/secrets.md`).
- Engine code lives in `app/engine/`, API routes in `app/api/`, tools in `app/tools/`, the agent harness in `app/agent/`, the MCP server in `app/mcp/`
- **The MCP server is the single tool surface** (`app/mcp/server.py`, logic in `app/tools/`). The web agent (`POST /api/agent`) is an MCP client of it (`app/agent/toolbox.py`), so Claude, ChatGPT and the web app all use the same tools. Add a capability as an MCP tool; the web app gets it automatically. Only display concerns (the `show` tool, UI payloads via `_meta`) live in the web toolbox.
- **What models read is pinned.** `tests/mcp/test_model_visible.py` holds the tool list, and `tests/agent/test_turn_pinned.py` holds two scripted website turns (what the model is sent, tool result text included, and every event the browser gets), as snapshots in `__snapshots__/` beside them. A change that only restructures code leaves them untouched. A change that means to alter what a model reads reruns that file with `--snapshot-update`, and the snapshot diff in the PR is the review of the new text. Each tool's result text is written from the models in `app/tools/outputs.py`: field order is key order, and a field that is `only_when_set` is left out when empty, so changing a model changes the text every model reads.
- **MCP Apps:** UI for tool results is owned by the MCP server as `ui://` Views (source in `mcp-views/`, built with `npm run build:views` into `backend/app/mcp/views/`, linked via `_meta.ui.resourceUri`). The web app is a host: it mounts Views through the sandbox proxy (`/mcp-apps/sandbox`) with the official `AppBridge` (`McpAppFrame.tsx`). The model never sees or writes UI. See `docs/agent-and-mcp.md`.
- **Assistant failures are fixed at the layer that caused them, with a general fix.** When the website assistant gets something wrong, first name the kind of failure, since that points to where the fix belongs:

  | Kind of failure | Where to fix it |
  | --- | --- |
  | It knew what to do and did otherwise | A general rule in `app/agent/prompts.py` |
  | It lacked a fact | Richer tool results, a new tool, or retrieval over the methodology and tax data |
  | Its tools could not do what was asked | A new MCP tool, so the engine computes it |
  | It reasoned badly over correct inputs | A stronger model, more thinking, or splitting the turn |
  | The loop misbehaved (empty turn, repeated call, lost state) | The harness: turn structure, tool-result text, history |
  | Severe and not reliably preventable | A check outside the model |

  Try the cheapest fix that plausibly matches, and measure it on the failing case and on the full judged set, since text the model reads on one turn shapes later turns. A failure that keeps coming back across cases is the signal for a change in architecture. Whatever the layer, keep the fix general: don't patch one case in backend code, no rewriting or filtering the model's replies, and no wording that depends on which surface the user is on, since the same conversation is laid out differently on a computer, on a phone and in Claude or ChatGPT. Add an eval case in `backend/evals/` only when the failure is severe enough to be worth what the runs cost.
- **Shapes are defined once, in Python.** The scenario, the draft and the result are the Pydantic models in `app/engine/types.py` and `app/tools/draft.py`; what each tool returns, the card data and the chart data are the models in `app/tools/outputs.py`, and the events the website assistant streams to the browser are the tagged models in `app/agent/events.py`. `python -m scripts.export_schema` writes them to `shared/schema/lucerna.schema.json`, and `npm run gen:types` in `mcp-views/` turns that into `ui/src/schema.gen.ts`, which the web app and the Views import (`npm run gen:types` at the repo root does both). Both files are committed and CI fails when either is stale, so change the model and regenerate; never write a TypeScript copy of a model, and never edit the generated file. A model the server writes whole inherits `WrittenWhole`, so its fields with defaults come out required in TypeScript. A card's data type in `ui/src/` picks the fields it reads from the generated model, and widens only what payloads from earlier releases (saved scenarios, past conversations) can lack.
- **A scenario field is described once, on its model.** Each field of `ScenarioDraft` (`app/tools/draft.py`) declares its label, how it reads in a sentence, whether the plan needs it, its default and its limits (`_shown`). `npm run gen:types` writes them to `ui/src/fields.gen.ts` (`SCENARIO_FIELDS`, `NEW_SCENARIO_DRAFT`), which the form, the summary card, the "Still needed" line, the list of required fields and the draft's defaults read. A field has one label, the same on the form and on the card. Don't write a label, a default, a limit or a list of required fields for the scenario in TypeScript, or a second time in Python. Help text and placeholders are the form's own and stay in `InputForm.tsx`; the descriptions a model reads are `ScenarioUpdate`'s (`app/tools/models.py`) and are pinned.
- **A draft becomes engine input on the server only.** The scenario draft (`app/tools/draft.py`) mirrors the calculator form, and `build_scenario_input` there is the one place its values turn into a `ScenarioInput`: the tools, shared links and the web app's run (`POST /api/optimize/draft`, which takes the draft the form holds) all go through it. Don't build engine input in TypeScript. The browser keeps only what the page shows before any request: the projected income by year and what is still missing (`frontend/src/lib/scenario/draft.ts`), held equal to the server's by the shared cases in `shared/fixtures/` (regenerate with `python -m scripts.generate_draft_fixtures`)
- Methodology copy lives in `backend/app/content/methodology.json` with an identical copy at `frontend/src/content/methodology.json`
- The reasoning trace (`app/engine/report/trace.py`) is the contract between engine and AI — keep it structured and complete
- **Multi-year optimizer** is the only engine mode. `optimize()` in `optimizer.py` calls `search()` (`app/engine/search/`), then `build_result()` (`app/engine/report/`). The search runs the dynamic programming grid (`dp.py`), switches to `scipy.optimize.minimize` (SLSQP) when the user sets conversion limits, and otherwise runs the steps listed in `STEPS` (the bracket-fill curve check, the conversion ladder, settling between grid points). No separate single-year path; a 1-year timeline is just `len(timeline) == 1`.
- **Engine layers import one way:** report → search → `cashflow.py` → the rule modules (tax, state tax, IRMAA, ACA, RMD, early withdrawal and the rest). import-linter checks it in CI (`[tool.importlinter]` in `backend/pyproject.toml`).
- Engine files: `types.py` → `tax.py` / `state_tax.py` / `irmaa.py` / `aca.py` / `rmd.py` / `early_withdrawal.py` → `cashflow.py` → `search/` (`dp.py`, `heuristic.py`, `steps.py`) → `report/` (the result: one module per topic, plus `trace.py` and the slider's `curve.py`) → `optimizer.py` → `demo.py`
- **One year step.** `app/engine/cashflow.py` works out a year of the plan (RMD, conversion, the withdrawals that leave the household its after-tax spending, what pays the tax) and the plan's value. The optimizer, the projections and the year-by-year detail all go through it. The search (`dp.py`) works out many conversions at once with its own copy of the step (`_year_cash`), which `TestSearchUsesTheSameYear` holds equal to it, so a rule about money moving in a year is changed in those two places and nowhere else. `formal/lean/Lucerna/TaxPayment.lean` states what the step must keep true.

## Conversation tracing (Langfuse)

Website assistant turns can be traced to Langfuse (US cloud, project `lucerna-agent-evals`) with their full content: messages, replies, tool calls, tokens and cost. Code: `app/agent/tracing.py` (client, masking) and `TurnTrace` in `app/agent/observability.py`. It is off unless `LANGFUSE_TRACING` is true and both keys are set.

- **Environments:** `LANGFUSE_TRACING_ENVIRONMENT` is `production` on Railway, `ci` in GitHub Actions and `dev` everywhere else. Filter on it in every Langfuse query.
- **Tooling:** the `langfuse` skill (`.agents/skills/langfuse`, vendored from upstream, see its `UPSTREAM.md`; a weekly Action, `update-skills.yml`, opens a PR when upstream changes and merges it once Tests pass, unless it changes more than markdown or the skill's `allowed-tools`, so don't edit it by hand) covers the CLI, docs and eval workflows. The cloud environment installs the CLI (`langfuse`); elsewhere use `npx @langfuse/cli`. Keys come from Doppler: `doppler run -- langfuse api <resource> <action>`.
- **Environments note:** experiment runs (below) show up under Langfuse's own `sdk-experiment` environment, labelled by run name.
- **LLM judges:** cases in `backend/evals/agent_cases.json` with a `judge` list are scored by the judges in `backend/evals/judges/*.yaml`. The repo is the source of truth for both: change cases and judges here, never in the Langfuse UI. `python -m evals.run_agent_evals --judged --max-cost 5` runs them (a Langfuse experiment on the `agent-evals` dataset when tracing is on); `python -m evals.sync_langfuse` copies the judged cases to that dataset, which `sync-agent-evals.yml` does on merge. `agent-evals.yml` runs the judged set on PRs that change the assistant. Judge verdicts don't fail CI until the judges are calibrated.
- **Where each check runs:** every PR runs the free checks: engine tests, the pinned text models read and scripted turns with a stand-in model. The judged set runs live (about $1 a run) only on PRs that change what the assistant reads or does, the paths in `agent-evals.yml`; widen them only for text a model reads, since a wrong engine number passes the evals too (the grounding check compares the reply with the same engine) and is the engine tests' job. Before a prompt rule meant to fix a failure, or a model change, run the workflow by hand (Run workflow: `cases` with `repeat` 5, or the judged set with `model`) and compare the experiment in Langfuse with the last one. `assistant-health.yml` checks daily only that production can reach Claude; reply quality in production shows in traces and rated replies.
- **Models:** `AGENT_MODEL` and `AGENT_TASK_MODEL` are named only in Doppler (`prd`), one value per environment, and reach Railway and the evals job through its syncs. Change the model there, after a `model` run of the judged set; the code holds no default, and the backend won't start with a key but no models. `app/agent/limits.py` prices known models and charges any other at a higher fallback rate.
- **Rated replies:** people rate website replies with a thumbs up or down (`app/agent/feedback.py`), stored on the trace as the scores `user_rating` (the note is its comment) and `user_issue`. `python -m evals.rated_replies` lists recent thumbs downs and `--trace <id>` prints the rated turn. Read each one and sort it into one bin: the engine or its data is wrong (an engine bug, fix and test it there); the assistant failed (find the kind of failure in the table under "Backend guidelines"); the product lacks something (an issue); the reply was fine and the person wanted something else (count it, no change); or can't tell (leave it, and look again if the same reply pattern is rated down twice). An assistant failure that is severe becomes a scrubbed case in `backend/evals/agent_cases.json`: made-up numbers that keep what triggered it, shown failing before the fix and passing after.
- **Privacy:** production traces are real people's finances. Read them to debug or to write eval cases, but never paste their content into the repo, PRs or chats; turn a revealing conversation into a scrubbed case in `backend/evals/agent_cases.json` instead. PostHog stays content-free (see `observability.py`). Changing what is traced means updating the privacy policy (`frontend/src/app/privacy/page.tsx`) in the same PR.

## Formal models

`formal/` holds TLA+ and Lean models of the code where bugs hide in orderings or edge-case math: analysis limits, the assistant spend cap, auto-save, undo delete, federal tax, Social Security taxation and RMD start age. `formal/paths.yml` lists the files each model covers. Use the `formal-models` skill (`.agents/skills/formal-models/`) for any of the below.

- **Same PR.** A PR that changes a file in `formal/paths.yml` updates the model to match, or says in its "Formal models" section why the change doesn't affect it (for example, a log message or a rename). Run `.agents/skills/formal-models/scripts/check.sh` before pushing; CI runs the same checks.
- **Model first.** A new feature with state, retries, sign-in, concurrency or tax rules gets its model and invariants in the proposal, before any code. Plain UI, copy and layout changes skip this.
- **Red, then green.** A property the model shows broken gets a test against the real code that fails, committed before the fix in the same PR.
- **No exceptions.** Every invariant holds and every test passes. Nothing merges with an expected-to-fail invariant, an `xfail` or `it.fails` marker, a skipped test or a bypassed check. Either fix the bug now, or, if the behavior is actually fine, rewrite the invariant or test to say exactly what we accept.

## Engineering discipline (ub-mode)

Every change to code follows the `ub-mode` skill (`.agents/skills/ub-mode`, vendored unchanged from [unclebob/ub-mode](https://github.com/unclebob/ub-mode), see its `UPSTREAM.md`; `update-skills.yml` refreshes it weekly, so don't edit it by hand): first make it work, then make it right, then follow practice. Its own description says to use it when asked. Here it applies to every code change without being asked. Changes with no code in them (docs, copy, methodology text) skip it.

Where the skill and this file differ, this file wins:

- **Main line.** "Push to the main line" means push your branch and open a PR. Master changes only by a merge the user asked for.
- **The log.** The log of actions and reasons goes in the PR description (what and why under "What changed", how it was proved under "Test plan"), not in the chat.
- **Failing test first.** A change to how the website assistant behaves is measured the way "Backend guidelines" says, and gets an eval case only when the failure is severe. Every other change in behavior gets its failing test first.
- **The gates cover what you touch.** You run crapper, dryer and mutator on the functions your change adds or edits, and put their results in the PR's "Test plan". A new function, and one that was under CRAP 10 before your edit, ends under 10. An old function that was already over it ends no worse than it started unless bringing it under 10 is the task, and the PR gives its score before and after. Don't refactor code your change doesn't touch to improve a score.
- **CI holds the scores.** The `backend` and `frontend` jobs run `backend/scripts/ub_gate.py`: crapper and dryer over the whole repo, compared with `ub-baseline.json`, the list of every function at CRAP 10 or more and every pair of files with duplicates at 0.8 or more from the day the gate arrived. The gate fails on any difference in either direction and says what to change. New code never gets a line. A line's number only goes down: lower it when the function improves, and remove the line when the function drops under 10 or goes away. Adding a line or raising a number to get green is a bypassed check under "No exceptions". mutator is not in CI and stays yours to run.
- **Glossary.** Domain terms are the field names in `app/engine/types.py` and the plain-English names under "Frontend guidelines". Don't start a separate glossary as part of another change.

`setup-lucerna` installs the three tools. Run them like this, after `source .agents/skills/setup-lucerna/scripts/env.sh`:

```bash
# Backend, from backend/. The full suite takes about five minutes, so give the tools
# coverage from the tests that cover your change.
python -m pytest tests/engine/test_rmd.py --cov=app --cov-report=lcov:coverage/lcov.info --cov-fail-under=0
crapper --use-existing-coverage app/engine/rmd.py
mutator --use-existing-coverage --test-command "python -m pytest -q -x tests/engine/test_rmd.py" app/engine/rmd.py

# Frontend, from frontend/. crapper runs the Vitest suite with coverage itself (about 30 seconds).
crapper src/lib/utils/timeline.ts

# Duplicates, from the repo root. 0.8 is ub-mode's bar; dryer's own default is 0.82.
dryer --threshold 0.8 backend/app
dryer --threshold 0.8 frontend/src ui/src mcp-views/src

# The gate CI runs, from the repo root (about 40 seconds). The backend area scores with
# coverage from the whole suite, so it is usually left to CI.
python backend/scripts/ub_gate.py frontend ui mcp-views typescript
```

- **mutator is backend only for now.** On the frontend it stops with "Worker build failed" before any mutation: its workers reach files through symlinks, which Vite won't serve. A survivor on the backend means a missing assertion (add the test) or a mutant that changes nothing a user could see (say which in the PR).
- **`ui/` and `mcp-views/` are scored on complexity alone** (`crapper --no-coverage ui/src/Stat.tsx`, from the repo root): the frontend's tests cover them, and crapper can't credit a package with another package's tests.
- **`--changed` sees uncommitted files only.** After a commit, name the files.
- The tools write `.metrics/`, `coverage/` and `target/` where they run. All three are ignored by git.

## Linting and formatting

- **Frontend:** ESLint 9 flat config (`frontend/eslint.config.mjs`) with `typescript-eslint`, `@next/eslint-plugin-next`, and `react-hooks` rules. Prettier (`frontend/.prettierrc`) handles formatting, including Tailwind class sorting. Configs are tuned to catch real bugs without nitpicking style.
- **Backend:** Ruff handles linting and formatting (config in `backend/pyproject.toml`). Replaces flake8/black/isort in a single tool. Rules: `E`, `F`, `W`, `I`, `UP`, `B`, `SIM`.
- **Pre-commit hooks:** husky + lint-staged auto-fix staged files and block commits with remaining errors. Setup runs automatically via `npm install` at the repo root (via the `prepare` script).
- **CI:** Both `test.yml` and the deploy workflows run lint and format checks before tests.

Commands (from repo root):
- `npm run lint:all` — lint both frontend and backend
- `npm run format:all` — autoformat both frontend and backend
- `npm run format:check` — check formatting without modifying files
- `npm run lint:frontend` / `npm run lint:backend` — scope to one service
- `npm run format:frontend` / `npm run format:backend` — scope to one service

If a pre-commit hook blocks you on something you believe is correct, fix the root cause rather than using `--no-verify`. The hook catches real issues; bypassing it pushes the problem to CI.

## Project structure

```
lucerna/
├── frontend/              # Next.js + TypeScript + Tailwind
│   ├── vitest.config.ts   # Vitest config (jsdom, @/ alias, 80% coverage)
│   └── src/
│       ├── components/    # Organized by feature (demo/, calculator/, chat/, etc.)
│       ├── lib/api/       # Backend API client
│       ├── lib/types/     # Shared TypeScript types
│       ├── lib/utils/     # Formatting, constants
│       └── test/          # Test setup, MSW mocks, fixtures
├── backend/               # Python + FastAPI
│   ├── pyproject.toml     # pytest config (asyncio_mode=auto, 80% coverage)
│   ├── app/
│   │   ├── main.py        # FastAPI app, CORS, health check
│   │   ├── engine/        # Optimization engine (deterministic)
│   │   │   ├── types.py   # Pydantic models (ScenarioInput, OptimizationResult)
│   │   │   ├── tax.py     # Federal tax bracket calculator
│   │   │   ├── search/    # Finds the schedule: DP grid, bracket fill, constrained solver, improvement steps
│   │   │   ├── optimizer.py # optimize(): search, then report
│   │   │   ├── report/    # The result for a chosen schedule: yearly detail, RMD, IRMAA, early withdrawal, comparisons, reasoning trace
│   │   │   └── demo.py    # Alex 3-year demo scenario
│   │   ├── api/           # FastAPI route handlers
│   │   ├── tools/         # Transport-neutral tools + scenario draft
│   │   ├── agent/         # Agent loop, system prompt, limits, demo conversation
│   │   └── mcp/           # Remote MCP server (/mcp)
│   └── tests/
│       ├── engine/        # Pure math tests (no mocks)
│       ├── api/           # Endpoint tests (httpx AsyncClient)
│       ├── tools/         # Tool + draft tests
│       ├── agent/         # Loop, limits, demo tests (scripted model clients)
│       └── mcp/           # MCP server tests
├── ui/                    # Shared display components + Paper & Pine tokens/preset
│   ├── src/               # ResultCard, charts, ScenarioCompareCard, ScenarioSummary, MetricCard (no app context)
│   ├── tailwind/preset.js # Theme (used by frontend and mcp-views)
│   └── styles/tokens.css  # CSS variables + component classes
├── mcp-views/             # MCP App Views: entries around ui/ components, built into backend/app/mcp/views/
├── shared/fixtures/       # Cross-language fixtures (scenario draft, View data)
├── shared/schema/         # JSON Schema exported from the Pydantic models; ui/src/schema.gen.ts and fields.gen.ts are generated from it
├── formal/                # TLA+ and Lean models; paths.yml maps each to the code it covers
├── ub-baseline.json       # Functions and duplicates over ub-mode's bar when its CI gate arrived; numbers only go down
├── listing/               # Claude and ChatGPT directory listing kit: copy, test cases, screenshots, plugin ZIP build
├── e2e/                   # Playwright E2E tests (spans both services)
│   ├── playwright.config.ts
│   ├── capture/           # Before/after capture flows (pr-evidence skill)
│   ├── fixtures/          # test.ts: the `test` every spec imports (fails on uncaught page errors)
│   └── tests/
├── .agents/skills/         # Repo skills (Agent Skills format): setup-lucerna, run-lucerna, pr-evidence, design-system-sync, formal-models, langfuse, ub-mode
├── .claude/skills          # Symlink to .agents/skills, for Claude Code
├── docs/
│   ├── agent-and-mcp.md       # Website assistant, MCP server, MCP Apps, limits, analytics
│   ├── design-aesthetic.md    # Visual language, colors, typography, components
│   ├── storybook.md           # Component catalog
│   ├── secrets.md             # Doppler as the source of truth: syncs, adding and rotating values
│   ├── tax-data-update.md     # Yearly tax data update
│   └── research/              # Market research, competitive analysis
├── .github/workflows/test.yml # CI: backend → frontend → e2e, formal models
├── package.json               # Root scripts (test:backend, test:frontend, test:e2e, test:all)
├── AGENTS.md                  # This file: instructions for every coding agent
└── CLAUDE.md                  # Imports AGENTS.md for Claude Code
```

## GitHub CLI

When using `gh` commands, always pass the explicit `--repo bwolfson978/lucerna` flag
(or use `gh api repos/bwolfson978/lucerna/...`) rather than relying on the git remote
to infer the repository. This ensures commands work in all environments, including
Claude Code web sessions where the git remote points to a local proxy.

If `gh auth status` fails, check whether `GH_TOKEN` or `GITHUB_TOKEN` is set in
the environment before asking the user to authenticate.

## Git Operations

Any time you are starting an implementation by checking out a new feature branch, make sure you've pulled the most recent changes from master branch so you're building on top of them

## GitHub Issue Workflow

### For scout agents (filing issues)
- Always apply `status:open` and the appropriate `type:` label
- Write clear reproduction steps or rationale

### For builder agents (picking up issues)
- Only pick issues labeled `status:open`
- Immediately relabel to `status:claimed` before starting work
- When opening a PR, relabel to `status:in-review` and link the issue
- If blocked, relabel `status:blocked` and leave a comment explaining why

### Ingesting screenshots from GitHub issues
GitHub issue screenshots are hosted at `github.com/user-attachments/...` URLs that require authentication. To view them:

```bash
# 1. Extract image URL(s) from the issue body
IMG_URL=$(gh issue view <NUMBER> --json body -q .body | grep -oP 'https://[^ )"]+')

# 2. Download with authenticated gh api
gh api -H "Accept: application/octet-stream" "$IMG_URL" > issue_screenshot.png
```

Then use the Read tool on the downloaded `.png` — it renders images visually (multimodal). Always do this when an issue contains screenshots so you understand the full context before planning or implementing.

### Label reference
- status:open | status:claimed | status:in-review | status:done | status:blocked
- type:bug | type:improvement | type:refactor
- priority:high | priority:low