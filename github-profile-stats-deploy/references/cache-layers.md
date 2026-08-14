# Why static SVGs beat a live `<img src="https://….vercel.app/…">`

Referenced from SKILL.md's setup step 6.

Embedding the Vercel deployment URL directly as a README `<img>` works, but
it fails in a way that's unusually hard to diagnose: the fix can be
completely correct and the card can *still* show the old error for hours
afterward, because the error got cached somewhere between the origin and
the viewer's eyes.

## The three independent cache layers

Many stat-card APIs (including the common `github-readme-stats` /
`github-readme-streak-stats` forks) set a long `Cache-Control` header on
their responses — e.g. `public, max-age=86400` (24h) — so repeat visitors
don't hammer the GitHub API on every page load. That's reasonable for a
*correct* response, but it applies just as much to an *error* response.
Once a broken response (say, from an expired token) gets cached, three
layers can each independently hold on to it:

1. **Vercel's own edge cache**, which honors the response's Cache-Control
   and can keep serving the cached error for up to the stated max-age even
   after you've fixed the underlying deployment.
2. **GitHub's `camo` image proxy** — every external image embedded in a
   README is served through `camo.githubusercontent.com`, not the origin
   directly. `camo` also respects the origin's Cache-Control, and in
   practice can hold entries even longer than the stated max-age.
3. **The visiting browser's own HTTP cache.** If a viewer already loaded
   the broken image once, revisiting the same URL can be served straight
   from local disk cache without even a revalidation request to the
   network, showing the old error indefinitely from that browser's point
   of view.

Fixing the token only fixes what layer 1 serves to *new* cache entries.
Layers 2 and 3 keep whatever they already cached until their own TTL
expires — independently of each other and of the origin. Actively purging
`camo`'s cache (`curl -X PURGE https://camo.githubusercontent.com/…`) only
clears layer 2; layers 1 and 3 are untouched, so the same error can
resurface.

## The fix: don't let the README point at a cacheable live endpoint at all

Fetch the SVG **server-side**, on a schedule (e.g. a GitHub Actions workflow
running every few hours), and commit the result as a plain file in the repo
that hosts the README. Point the README's `<img>` at that committed file's
relative path instead of the live Vercel URL.

This sidesteps all three layers at once: a file committed to a repo isn't
served through `camo` (it's already same-origin as far as GitHub is
concerned) and carries none of the origin API's long-lived Cache-Control.
The only "staleness" left is bounded and expected — the gap between
schedule runs — not an indefinite, cache-layer-dependent one.

One more detail worth building into the fetch step: add a cache-busting
query parameter (e.g. a timestamp) to the URL your scheduled job fetches
from, so layer 1 (Vercel's own edge cache) can't hand your fetcher a stale
cached response either — you want the freshest possible data at generation
time, since whatever you commit now will sit there until the next
scheduled run regardless.
