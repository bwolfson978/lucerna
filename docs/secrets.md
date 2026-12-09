# Secrets and settings

Doppler is the single source of truth for every secret and setting the deployed services read. Change a value in Doppler and its sync writes it to the host; never edit a synced value in Railway, Vercel or GitHub, since the next sync overwrites it.

## Where each value lives

| Doppler project / config | Syncs to | Notes |
| --- | --- | --- |
| `roth-conversions-optimizer` / `prd` | Railway, project `lucerna`, environment `production`, service `lucerna` | Every backend setting. Railway redeploys the service after each change. |
| `lucerna-frontend` / `prd` | Vercel project `lucerna`, Production | Dynamic type: `NEXT_PUBLIC_*` values are unmasked in Doppler so Vercel stores them as readable config; the rest go in as secrets. `NEXT_PUBLIC_POSTHOG_PROJECT_TOKEN` is a reference to the backend's value. There is no `CLERK_SECRET_KEY`: the site uses Clerk only in the browser, and the backend checks sign-ins against both Clerk instances. Takes effect on the next deploy. |
| `lucerna-frontend` / `stg` | Vercel project `lucerna`, Preview (all branches) | Same as above, with Clerk's development publishable key. |
| `lucerna-ci` / `prd` | GitHub Actions repository secrets of `bwolfson978/lucerna` | Langfuse keys, as references to `roth-conversions-optimizer.prd` (`${roth-conversions-optimizer.prd.LANGFUSE_PUBLIC_KEY}`), so CI and production share one copy. |

Each sync also writes `DOPPLER_PROJECT`, `DOPPLER_CONFIG` and `DOPPLER_ENVIRONMENT`. They are harmless.

One value, one place: when two services need the same value, it lives in one config and the other holds a reference (`${roth-conversions-optimizer.prd.NAME}`). Vercel's Development environment and Doppler's `dev`, `dev_personal` and `stg` configs of the backend project are not synced and stay empty.

### Gotchas

- **A reference takes the referenced secret's visibility.** A `NEXT_PUBLIC_` reference to a masked secret is masked, and Vercel then refuses it and Doppler disables the sync ("Vercel does not allow one of your secrets to be a Secret variable"). Unmask the source secret (only for values that are public anyway), then re-enable the sync from its menu.
- **Deleting a secret in Doppler deletes it from the synced host too.**
- **Vercel's Sensitive variables can't be read back.** `vercel env pull` writes `[SENSITIVE]` in their place, so never copy values out of Vercel; take them from the provider.

### Outside Doppler

- **The model key for CI:** none. The evals job gets a ten-minute Anthropic token through workload identity federation (see `agent-evals.yml`).
- **Deploy tokens in GitHub:** `CLAUDE_CODE_OAUTH_TOKEN`, `RAILWAY_TOKEN` and `VERCEL_TOKEN` are still set by hand in GitHub. Move each into `lucerna-ci` / `prd` the next time it is rotated; the GitHub sync then owns it.
- **GitHub Actions variables:** `RAILWAY_SERVICE_ID`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` are IDs, not secrets, and stay as repository variables.
- **Values the hosts make:** Railway's `RAILWAY_*` and Vercel's `VERCEL_*` variables.

## Workflows

| Task | Steps |
| --- | --- |
| Add a backend setting | Add it to `Settings` in `backend/app/config.py` and `backend/.env.example`, then add the value in Doppler `roth-conversions-optimizer` / `prd`. Railway redeploys with it. |
| Add a frontend setting | Add it in Doppler `lucerna-frontend`, in `prd` and in `stg`. A `NEXT_PUBLIC_` value must be unmasked. Redeploy Vercel (or merge a frontend change) for it to take effect. |
| Add a secret for CI | Add it in Doppler `lucerna-ci` / `prd` (a reference if production has the same value). It appears in GitHub Actions secrets within a minute. |
| Rotate the Anthropic key | Each December: create a new key in the Claude Console (service account `lucerna-production`, never expires), paste it into Doppler `roth-conversions-optimizer` / `prd` as `ANTHROPIC_API_KEY`, wait for Railway to redeploy, check `GET /health/assistant` returns 200, then delete the old key in the Console. |
| Rotate any other backend secret | Create the new value at its provider, paste it into Doppler, wait for the redeploy, check the site, then revoke the old one. |
| Rotate a Railway, Vercel or Claude Code token used by CI | Create the new token, add it to Doppler `lucerna-ci` / `prd` under the same name, confirm the next deploy or evals run passes, then revoke the old token. |
| Database password changes | `DATABASE_URL` is a copied value: Doppler can't hold Railway's `${{Postgres.DATABASE_URL}}` link. If Postgres's credentials change, copy its new `DATABASE_URL` into Doppler. |
| Find out why something broke after a change | Each Doppler config's activity log shows who changed what and when. |

## Checks

- `assistant-health.yml` calls `GET /health/assistant` on production every day and fails when the model key, billing or model is not working. Run it by hand after a key change.
- Each sync's status (In Sync or failed) shows on its connection in Doppler's Integrations page.
