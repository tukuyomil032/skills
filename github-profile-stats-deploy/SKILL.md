---
name: github-profile-stats-deploy
description: >
  How to set up self-hosted GitHub profile stat cards (github-readme-stats,
  github-readme-streak-stats, or similar PHP/Node forks) deployed on Vercel
  and embedded in a GitHub profile README, and how to diagnose and fix them
  when they break. Use this skill whenever the user wants to deploy their
  own instance of a GitHub stats/streak card, when a profile README's stat
  card shows an error like "Failed to retrieve contributions", ".env was not
  found", or "Missing token in config", when a Vercel deployment for one of
  these forks fails with "No more than 12 Serverless Functions", when a
  GitHub Actions deploy for one of these forks fails, when the user asks
  about setting up VERCEL_TOKEN/VERCEL_ORG_ID/VERCEL_PROJECT_ID for a stat
  card project, or when the user says a profile stats/streak card is broken
  or dead. Work through the relevant procedure below in order rather than
  guessing at a fix — most failures here have a specific, previously-known
  cause that isn't obvious from the error message alone.
---

# GitHub profile stats cards — setup & troubleshooting

This covers two related procedures: setting up a self-hosted stat card from
nothing, and fixing one that's already deployed but broken. Each step below
carries only the note relevant to that step; deeper explanations live in
`references/` and are linked from the step that needs them — read the
reference file only when that step's note tells you to, not up front.

## Procedure A: set up a stat card from scratch

1. **Fork the stat-card generator(s) you want** into your own GitHub account
   — e.g. `anuraghazra/github-readme-stats` for a contributions/languages
   card, `DenverCoder1/github-readme-streak-stats` for a streak card. You
   can deploy one or both independently; they don't depend on each other.

2. **Create a GitHub Personal Access Token.** Scopes: `repo` + `read:user`.
   Create it at `https://github.com/settings/tokens/new`.
   > Prefer no expiration or a long one — an expired token is the most
   > common cause of these cards breaking later, and it fails in a
   > non-obvious way. See `references/secrets-and-tokens.md#L6-22`.

3. **Import each fork into Vercel as its own project** (Vercel dashboard →
   Add New → Project → pick the repo). Confirm it worked: each project gets
   its own `*.vercel.app` domain and runs an initial deployment (it's
   expected to render an error at this point, since no token is registered
   yet).

4. **Register the PAT as that project's environment variable.**
   > The variable name is decided by the fork's own source code and is
   > **not** consistent across forks — confirm the actual name before
   > guessing. See `references/secrets-and-tokens.md#L24-50`.

   Redeploy after saving, then confirm the card actually works:
   ```bash
   curl -s "<your-project>.vercel.app/<card-path>?username=<your-username>" | grep -o "Total Contributions\|Failed to retrieve"
   ```

5. **If the deployment fails to build at all**, especially with an error
   like "No more than 12 Serverless Functions can be added to a Deployment
   on the Hobby plan":
   > This is a known Vercel platform bug unrelated to your token or code.
   > See `references/vercel-deploy-bug.md` for the `vercel.json` fix and,
   > if needed, a GitHub-Actions-based deploy workaround
   > (`references/vercel-deploy-bug.md#L20-41` and `#L43-86`).

6. **Decide how the README will reference the card**: a live `<img
   src="https://your-project.vercel.app/…">`, or a static SVG fetched
   server-side on a schedule and committed to the repo.
   > A live URL is simpler to set up but can show a stale error for hours
   > after you've already fixed the underlying deployment, because of
   > caching layers between the origin and the viewer. See
   > `references/cache-layers.md` for why, and for the shape of a
   > scheduled fetch-and-commit setup if you'd rather avoid that class of
   > bug entirely.

   If you go with the static-SVG approach, the minimum viable version is:
   a script that fetches each project's live SVG output (with a
   cache-busting query param) and writes it to a file, plus a scheduled
   workflow (e.g. every few hours, and `workflow_dispatch` for on-demand
   runs) that runs the script and commits the result if it changed.

7. **Embed the card in `README.md`** — either the live URL or the static
   file's relative path, per your choice in step 6. Confirm by viewing the
   rendered profile page on github.com (not just the raw file — GitHub's
   own page cache can also lag briefly after a fresh commit).

## Procedure B: fix a card that's already deployed but broken

1. **Check what's actually being served right now.** If you're running a
   static-SVG setup, check the *committed file's* content — that's what the
   README actually displays, not the live Vercel URL:
   ```bash
   gh api repos/<owner>/<repo>/contents/<path-to-svg> --jq '.content' | base64 -d | grep -oE "<text[^>]*>[^<]*</text>"
   ```
   If you're running a live-URL setup, curl the deployment URL directly
   instead.

2. **Read the error text and match it to one of three known causes**
   (missing variable, empty variable, or a failed upstream API call — each
   needs a different fix and only one of them is actually about the token
   value being wrong). See `references/diagnosing-errors.md` for the exact
   wording to match on, how to verify each cause before acting on it, and
   the fix for each.

3. **If the deployment itself won't build** (rather than building but
   rendering an error), see `references/vercel-deploy-bug.md` — this is a
   platform-level issue, not a token problem, and trying to fix it as if it
   were a token problem wastes time.

4. **After changing any environment variable or secret, redeploy and verify
   the actual served content — don't trust a green build/Action alone.**
   A successful build only proves the code compiled, not that the card
   renders correctly. See `references/diagnosing-errors.md#L108-121` for the
   verification command, and if you're running the static-SVG setup, also
   trigger that generation workflow once so the fix reaches the README
   immediately instead of waiting for its next scheduled run.
