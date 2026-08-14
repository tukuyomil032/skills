# Vercel function-count deploy bug

Referenced from SKILL.md's setup step 5 and fix step 3.

Some PHP-based stat-card forks (notably ones using the community
`vercel-php` runtime) can hit a **known unresolved Vercel platform bug**:
excluded files (via `.vercelignore` or `excludeFiles`) are not respected
during a GitHub-triggered auto-deploy's serverless-function auto-detection,
even though a manual `vercel --prod` CLI deploy from your own machine works
fine. Reported by the `vercel-php` maintainer themselves:
https://github.com/vercel-community/php/issues/331 — unresolved as of this
writing.

**Symptom**: `Error: No more than 12 Serverless Functions can be added to a
Deployment on the Hobby plan`, and the function count doesn't match what
`.vercelignore` should have excluded (e.g. test files or scripts under
`tests/` or `scripts/` get counted as functions even though they're
excluded).

## Fix: bypass zero-config detection with the legacy `builds` array

`vercel.json`'s newer `functions` property *coexists* with Vercel's
zero-config auto-detection, which scans every matching file in the whole
repo as a potential function/route regardless of what `functions` itself
specifies. The older `builds` array fully replaces zero-config detection
instead, so it's the one that actually respects an explicit scope:

```json
{
    "builds": [
        { "src": "api/**/*.php", "use": "vercel-php@0.9.0" }
    ],
    "routes": [
        { "handle": "filesystem" },
        { "src": "/", "dest": "/api/index.php" }
    ]
}
```

Adjust the `src` globs and routes to match your fork's actual API entry
points.

## Fix: deploy via GitHub Actions instead of Vercel's Git integration

Since the bug is specific to Vercel's *Git-integration-triggered* build,
switching to a GitHub Actions workflow that runs the Vercel CLI directly
sidesteps it entirely — this is the same workaround the `vercel-php`
maintainer uses in their own projects.

**Important gotcha**: don't use the `vercel pull` → `vercel build --prod` →
`vercel deploy --prebuilt` three-step flow. `--prebuilt` is for the newer
Build Output API and is incompatible with the legacy `builds` config above
— it ignores the local build output and causes something like
`ENOENT: vendor/autoload.php` on the remote side. Use a single-step remote
deploy instead:

```yaml
name: Deploy to Vercel

on:
  push:
    branches:
      - main

jobs:
  deploy:
    runs-on: ubuntu-latest
    env:
      VERCEL_ORG_ID: ${{ secrets.VERCEL_ORG_ID }}
      VERCEL_PROJECT_ID: ${{ secrets.VERCEL_PROJECT_ID }}
    steps:
      - uses: actions/checkout@v4
      - name: Install Vercel CLI
        run: npm install --global vercel@latest
      - name: Deploy to Vercel
        run: vercel deploy --prod --yes --token=${{ secrets.VERCEL_TOKEN }}
```

See `secrets-and-tokens.md` for how to create the three secrets this
workflow needs.

Once you switch to Actions-based deploys, **disconnect Vercel's Git
integration** for that project (Vercel → Project → Settings → Git →
Disconnect). Otherwise every push triggers two competing deployments: the
broken auto-deploy that still hits this bug, and the working one from your
workflow — and it becomes unclear which one is actually live.
