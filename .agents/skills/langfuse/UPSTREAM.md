# Upstream

Vendored unchanged from [langfuse/skills](https://github.com/langfuse/skills) (`skills/langfuse`, MIT, see `LICENSE`) at commit `efefd931f34be4107f69350d258af7f88e9b07cd` (2026-12-04).

Lucerna specifics (project, keys, environments, privacy rules) live in `AGENTS.md` under "Conversation tracing (Langfuse)", not here, so this folder can be refreshed by copying the upstream folder over it and updating the commit above. `.github/workflows/update-langfuse-skill.yml` does that weekly: it opens a PR, runs Tests on it and merges it, or leaves it for review when the update changes more than markdown or the `allowed-tools` list in `SKILL.md`.
