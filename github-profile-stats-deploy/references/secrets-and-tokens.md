# Secrets & tokens reference

Everything this setup depends on, where to create it, and where it goes.
Referenced from SKILL.md's setup steps 2 and 4.

## GitHub Personal Access Token (the root credential)

- **Create at**: GitHub → Settings → Developer settings → Personal access
  tokens → Tokens (classic) → Generate new token
  (`https://github.com/settings/tokens/new`)
- **Scopes**: `repo` + `read:user`
- **Expiration**: prefer no expiration or a long one. An expired token is
  the single most common cause of these cards breaking, and the failure
  mode is confusing (see `diagnosing-errors.md`) because nothing about the
  deployment itself changes — only the token silently stops working.
- **Used by**: both forks' PHP code, to call the GitHub GraphQL API for
  contribution/streak data.
- The **same PAT value can be reused for every fork/project** you deploy —
  just paste it under each project's expected env var name. The PAT's
  GitHub-side "Note" field is a cosmetic label only and has no bearing on
  which Vercel variable name it needs to go into. Don't assume the Note
  matches the variable name.

## Vercel project environment variables (where the PAT is registered)

Register at: Vercel → your project → Settings → Environment Variables.

The **variable name is decided by the fork's own source code, not by
convention** — different forks of stat-card generators use different names
(`PAT_1`, `TOKEN`, `GITHUB_TOKEN`, etc.). Before registering, confirm the
actual name the code checks for:

```bash
gh api repos/<fork-owner>/<fork-repo>/contents/api/index.php --jq '.content' | base64 -d | grep -i "_ENV\["
```

or, if the fork isn't PHP:

```bash
gh search code "process.env" --repo <fork-owner>/<fork-repo>
```

Leave the "Environment" setting at its default (All Environments / covers
Production) — no need to hand-pick.

**Any time the PAT is rotated, every project's variable needs to be updated
and the project redeployed for the change to take effect.** Environment
variable changes never apply retroactively to an already-running
deployment — this is the single most common reason a "fixed" token still
shows the old error for a while after you thought you fixed it.

## GitHub Actions secrets (only needed if you deploy via Actions instead of Vercel's Git integration)

If a fork's Vercel deployment needs to go through GitHub Actions instead of
Vercel's native Git integration (see `vercel-deploy-bug.md` for when that's
necessary), register these at: that fork's repo → Settings → Secrets and
variables → Actions.

| Secret | Value | How to get it |
|---|---|---|
| `VERCEL_TOKEN` | a Vercel API token | Vercel → Account Settings → Tokens → Create Token (`https://vercel.com/account/tokens`). **Must be Full Account/Team scope, not project-scoped** — a project-scoped token can call plain REST endpoints fine but `vercel pull` (which the CLI needs for org/project context) fails with "Could not retrieve Project Settings" on a project-scoped token. |
| `VERCEL_ORG_ID` | a `team_...`-prefixed id | Vercel → Team Settings → General → Team ID. Even a personal Hobby account (not a real multi-person team) exposes this. **Not** the "User ID" under Account Settings — that has no `team_` prefix and is the wrong id for this purpose despite looking like the obvious "personal account id". |
| `VERCEL_PROJECT_ID` | a `prj_...`-prefixed id | Target project → Settings → General → Project ID. |

`VERCEL_TOKEN` is the one genuine secret of the three — paste it directly in
the GitHub UI rather than through a shell history or into a chat with an AI
assistant. `VERCEL_ORG_ID` and `VERCEL_PROJECT_ID` are plain identifiers
(not credentials), safe to retrieve and set via
`gh secret set NAME --repo owner/repo --body "value"` to avoid UI
copy-paste mistakes.

If you need to derive `VERCEL_ORG_ID`/`VERCEL_PROJECT_ID` from a token you
already have:

```bash
curl -s -H "Authorization: Bearer $VERCEL_TOKEN" \
  "https://api.vercel.com/v9/projects/<project-name>" \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print('accountId:', d['accountId']); print('id:', d['id'])"
```

`accountId` → `VERCEL_ORG_ID`, `id` → `VERCEL_PROJECT_ID` (the JSON has
other nested `id` fields, e.g. under `latestDeployments` — parse the
top-level key specifically, don't grep the first `"id"` match in the raw
response). Run this in your own terminal; the response fields themselves
are safe to share, but never paste `VERCEL_TOKEN` itself anywhere outside
your own shell.

## The repo that hosts the README

If your static-SVG generation workflow lives in the same repo as the
profile README, it needs no extra secrets — a workflow's auto-issued
`GITHUB_TOKEN` (via `permissions: contents: write`) is enough to commit the
regenerated SVGs. It only fetches from public Vercel URLs, with no auth
needed on that side.
