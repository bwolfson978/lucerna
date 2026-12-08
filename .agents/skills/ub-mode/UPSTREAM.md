# Upstream

Vendored unchanged from [unclebob/ub-mode](https://github.com/unclebob/ub-mode) (the repo's root, MIT, see `LICENSE`) at commit `3da62bf3fcfd2034de41f30d920d2739e566171f` (2026-11-02).

Lucerna specifics (when the skill applies, where Lucerna's rules win, how to run crapper, dryer and mutator here) live in `AGENTS.md` under "Engineering discipline (ub-mode)", not here, so this folder can be refreshed by copying upstream over it and updating the commit above. `.github/workflows/update-skills.yml` does that weekly: it opens a PR, runs Tests on it and merges it, or leaves it for review when the update changes more than markdown or the `allowed-tools` list in `SKILL.md`.

The three tools the skill names are separate repos, installed by `.agents/skills/setup-lucerna/scripts/ub-tools.sh` (which `setup.sh` and CI both run) at the commits pinned there. The weekly job does not move those pins.
