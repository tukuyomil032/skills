# Diagnosing the error text embedded in the SVG

Referenced from SKILL.md's fix step 2.

Most of these stat-card forks render their own error state as an SVG with
the message as visible text, rather than returning an HTTP error status
alone. Extract it with:

```bash
curl -sS "<the card's URL>" | grep -oE "<text[^>]*>[^<]*</text>"
```

(If you're running the static-SVG setup, check the *committed* file's
content instead — that's what the README actually displays. See SKILL.md's
fix step 1.)

The exact wording differs slightly by fork, but the three underlying causes
are consistent:

## ".env was not found" / similar "no config found" message

The environment variable the fork's code checks for doesn't exist at all in
the deployment's environment variables — not just empty, genuinely absent.

**Fix**: register it. See `secrets-and-tokens.md` for how to find the exact
variable name the fork's code expects (it varies by fork) and where to set
it.

## "Missing token in config" / similar "empty value" message

The environment variable exists but its value is an empty string.

**Fix**: same as above — set an actual value, then redeploy (env var
changes don't apply retroactively; see `secrets-and-tokens.md`).

## "Failed to retrieve contributions" / "GitHub API issue" / similar upstream-call-failed message

This is the trickiest one: the variable exists and has *some* value, but
the fork's server-side call to the GitHub API itself failed. This almost
always means **the token value itself is wrong** — expired, revoked, or
corrupted in transit (a common cause: selecting the token text by
click-drag instead of triple-click leaves a trailing space or newline that
looks identical to the eye but fails auth).

**Verify before touching anything**: test the same kind of call with a
token you're confident is good, independent of the deployment:

```bash
gh api graphql -f query='query($login:String!){ user(login:$login){ createdAt } }' -f login="<your-username>"
```

If that succeeds, the GitHub account and API are fine, and the problem is
100% the value sitting in the deployment's environment variable — not
something about your account being rate-limited or restricted.

**Fix**: on GitHub, open the PAT and use **Regenerate token** (keeps the
same scopes and note, issues a fresh value) rather than creating a brand
new one from scratch — this way you only need to update the value in one
place per registered variable. Copy the new value via **triple-click**
(selects the whole line cleanly, unlike drag-select) → paste into each
place it's registered, overwriting the old value completely → redeploy.

## After any fix in this file

An environment variable change never applies to an already-running
deployment. Trigger a new deploy, then re-check the *actual served
content* — not just that the deploy job reported success, which only
proves the build compiled, not that the card renders correctly:

```bash
curl -sS "<the card's URL>" | grep -o "Failed to retrieve\|Missing token\|was not found\|Total Contributions"
```

If you're running the static-SVG setup, also trigger that generation
workflow once (rather than waiting for its next scheduled run) so the fix
reaches the README immediately instead of sitting behind the schedule gap.
