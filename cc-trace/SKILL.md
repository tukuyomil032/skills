---
name: cc-trace
description: >
  Generates a Context Snapshot (Why/rationale + file changes) before compaction to preserve
  important decision history across sessions. Works on both Claude Code and OpenAI Codex CLI.
  Use when running /compact or when you need to save session context. Hooks auto-intercept
  both manual and auto-compact.
aliases:
  - cct
license: MIT
---

# cctrace — Context Causality Trace (Context Snapshot Skill)

Saves the "Why" behind technical decisions before compaction wipes the conversation history.

## Commands

| Command | Description |
|---------|-------------|
| `cctrace:init` | Set up cctrace for the current project (hooks + .cctrace/ dir) |
| `cctrace:run` | Manually generate a Context Snapshot now |
| `cctrace:config` | View/change cctrace configuration |
| `cctrace:status` | Show freshness and snapshot history |
| `cctrace:list` | List all saved snapshots |
| `cctrace:load` | Inject a saved snapshot into the current session |
| `cctrace:reset` | Force re-generation before next compaction |

---

## Host Detection

This skill runs on **Claude Code** and on **OpenAI Codex CLI**. Determine which one you are
before running any command below:

- Invoked as `/cctrace:<command>` → **Claude Code**.
- Invoked as `$cctrace` (or through the `/skills` picker) with the command名 in the prompt →
  **Codex**.
- Ambiguous? Check the environment: `CODEX_HOME` set, or `~/.codex/` present and
  `~/.claude/` absent → Codex. Otherwise Claude Code.

Steps below marked **Claude Code:** or **Codex:** apply to that host only. Unmarked steps
apply to both.

Two host differences affect almost every command:

- **Confirmations.** Codex has no `AskUserQuestion` tool. Wherever a step says to use
  AskUserQuestion, on Codex ask the question as plain text and **wait for the user's next
  message** before continuing. Never assume the answer.
- **Shared `.cctrace/`.** Both hosts read and write the same `.cctrace/` directory in a
  project, so a snapshot written by one is picked up by the other at session start. Only the
  archive filenames differ, by a `-claude` / `-codex` suffix.

---

## cctrace:init

**Purpose**: Set up cctrace for the current project.

### Steps

1. Check that the skill is installed.
   - **Claude Code:** `~/.claude/skills/cctrace/`
   - **Codex:** `~/.codex/skills/cctrace/` (or `<project>/.codex/skills/cctrace/`)

   If missing, tell the user to install it:
   ```bash
   cp -r <dev-path>/cc-trace ~/.claude/skills/cctrace   # or ~/.codex/skills/cctrace
   chmod +x ~/.claude/skills/cctrace/hooks/*.sh
   # For Codex, also run:
   # chmod +x ~/.codex/skills/cctrace/hooks/*.sh
   ```
   The hook entrypoints stay `.sh` for hook-config compatibility but delegate to the adjacent
   `.nu` implementations. Install Nushell and make sure `nu` is on `PATH` before enabling the
   hooks.

2. **Codex only — confirm the hooks feature is on.** Ask Codex itself rather than reading
   config files, because the feature has a built-in default that no config file records:
   ```bash
   codex features list | rg '^hooks'
   ```
   - Shows `true` (the default on codex-cli 0.145.0 and later, where `hooks` is `stable`) →
     nothing to do. **Do not edit `config.toml`.**
   - Shows `false`, or the `hooks` key is absent on an older build → the user has to opt in.
     Back `~/.codex/config.toml` up to `~/.codex/config.toml.cctrace-bak`, then compute the
     merged content:
     - `[features]` exists with a `hooks = ...` line → replace that line's value with `true`.
       Match only `^\s*hooks\s*=\s*(true|false)\s*$`; never touch a `[features.hooks]`
       sub-table.
     - `[features]` exists without a `hooks` key → insert `hooks = true` right after the
       header.
     - No `[features]` table → append `[features]\nhooks = true` at end of file.

     Show the user a unified diff of old vs new, ask in plain text whether to apply it, and
     **wait for an explicit yes**. If the file does not match any of the three cases, do not
     edit it — print the two lines to add and let the user do it by hand. A corrupted
     `config.toml` breaks Codex entirely.

3. Create the `.cctrace/` directory in the current working directory.

4. Create `.cctrace/config.json` with defaults:
   ```json
   {
     "model": "sonnet-4.6",
     "codex_preset": null,
     "detail_level": "full",
     "proactive_threshold": null
   }
   ```
   The file is shared between hosts but a model name is not: handing Claude's model to
   `codex exec -m` fails and the summary silently never gets written. So `model` is read only
   by Claude Code and `codex_preset` only by Codex.

   - `model` is a Claude alias, not a raw model ID: `"sonnet-4.6"` (default) or `"sonnet-5"`.
     `null` falls back to `"sonnet-4.6"`.
   - `codex_preset` selects a Codex model+reasoning-effort pair by name: `"pattern1"` or
     `"pattern2"`. `null` (the default) means "use Codex's own default" — no `-m` or
     `-c model_reasoning_effort` is passed at all.

   | preset | model alias | actual model ID | reasoning effort |
   |---|---|---|---|
   | `pattern1` | Luna | `gpt-5.6-luna` | high |
   | `pattern2` | Terra | `gpt-5.6-terra` | low |

   These mappings are fixed in `hooks/hook-utils.nu` (`claude-model-alias`,
   `codex-preset-table`) — edit that file to change what an alias or preset resolves to.

5. Confirm the `.gitignore` update (AskUserQuestion on Claude Code, plain text on Codex):
   - Options: [追記する, スキップする]
   - If confirmed: append `.cctrace/` to `.gitignore` (create the file if absent).

6. Choose where to register the hooks (AskUserQuestion on Claude Code, plain text on Codex):
   - **Claude Code:** `~/.claude/settings.json` (全プロジェクト共通・推奨) or
     `.claude/settings.json` (このプロジェクトのみ)
   - **Codex:** `~/.codex/hooks.json` (全プロジェクト共通・推奨) or
     `<project>/.codex/hooks.json` (このプロジェクトのみ — the project `.codex/` layer must be
     trusted for these to load)

7. Merge the hook entries into the chosen file. **Do NOT replace existing hooks** — use
   `python3` or `jq` to merge rather than overwrite. Before appending, drop any existing entry
   whose `command` contains `cctrace/hooks/`, so re-running `cctrace:init` replaces cctrace's
   own registrations instead of duplicating them. Never touch other tools' entries.

   **Claude Code** — merge under the `"hooks"` key of `settings.json`:
   ```json
   {
     "PreCompact": [
       {
         "matcher": "manual",
         "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/precompact-manual.sh --host claude", "timeout": 10 }]
       },
       {
         "matcher": "auto",
         "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/precompact-auto.sh --host claude", "timeout": 120 }]
       }
     ],
     "PostCompact": [
       { "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/postcompact.sh --host claude", "timeout": 10 }] }
     ],
     "SessionStart": [
       { "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/session-start.sh --host claude", "timeout": 15 }] }
     ],
     "UserPromptSubmit": [
       { "hooks": [{ "type": "command", "command": "~/.claude/skills/cctrace/hooks/user-prompt-submit.sh --host claude", "timeout": 5 }] }
     ]
   }
   ```

   **Codex** — the whole file is `{"hooks": { ... }}`:
   ```json
   {
     "hooks": {
       "PreCompact": [
         {
           "matcher": "manual",
           "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/precompact-manual.sh --host codex", "timeout": 10 }]
         },
         {
           "matcher": "auto",
           "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/precompact-auto.sh --host codex", "timeout": 120 }]
         }
       ],
       "PostCompact": [
         { "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/postcompact.sh --host codex", "timeout": 10 }] }
       ],
       "SessionStart": [
         { "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/session-start.sh --host codex", "timeout": 15, "additionalContextLimit": 6000 }] }
       ],
       "UserPromptSubmit": [
         { "hooks": [{ "type": "command", "command": "~/.codex/skills/cctrace/hooks/user-prompt-submit.sh --host codex", "timeout": 5 }] }
       ]
     }
   }
   ```
   `SessionStart` and `PostCompact` carry no `matcher`, so they fire on every trigger — the
   same as the Claude Code registration. `PreCompact` is the only event that branches.
   `additionalContextLimit` is raised because a snapshot exceeds Codex's ~2500-token default
   and would otherwise be spilled to a temp file the model only sees a preview of.

8. **Codex only:** tell the user to run `/hooks` in Codex and approve the cctrace entries.
   Codex requires explicit trust for non-managed command hooks and that approval cannot be
   given from here. **Until it is granted the hooks are skipped silently** — no warning, no
   error, nothing in the log; cctrace simply never runs. To confirm afterwards, run a throwaway
   `codex exec` and look for `hook: SessionStart` in its output:
   ```bash
   printf 'Reply with exactly: PING' | codex exec - --skip-git-repo-check -s read-only 2>&1 \
     | rg 'hook:'
   ```
   No `hook:` lines means the entries are still untrusted.

9. Show a completion summary: what was created, where hooks were registered, and any manual
   step still outstanding.

---

## cctrace:run

**Purpose**: Generate a Context Snapshot from the current session's conversation.

**The transcript path is injected into your context by the UserPromptSubmit hook as:**
```
[cctrace] transcript_path: /path/to/transcript.jsonl
```

### Steps

1. Check whether `.cctrace/latest-summary.md` already exists, then confirm
   (AskUserQuestion on Claude Code, plain text on Codex):
   - If it exists: [上書き生成する, キャンセル]
   - If not: [生成する, キャンセル]
   - If cancelled: stop.

2. Get the transcript path from the injected context (`[cctrace] transcript_path: ...`).
   If it is missing, fall back to searching by hand:
   - **Claude Code:** the most recent `.jsonl` under `~/.claude/projects/` matching the CWD.
   - **Codex:** the most recent `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` whose first
     line (`session_meta`) has a `payload.cwd` equal to the CWD. The working directory is
     recorded nowhere else — not in the filename, and not in `~/.codex/session_index.jsonl`,
     which only carries `id` / `thread_name` / `updated_at` — so walking the newest rollout
     files and reading line 1 of each is the only way.

3. Get `model` (or `codex_preset` on Codex) and `detail_level` from `.cctrace/config.json`. A
   null/absent value means "use the host default".

4. Run the transcript processor to build the prompt. Pass `--host`:
   ```bash
   python3 <skill-dir>/scripts/process_transcript.py \
     --host claude \
     "<transcript_path>" "<cwd>" "<detail_level>"
   ```
   Use `--host codex` on Codex. The script writes a prompt string to stdout.

5. Turn that prompt into snapshot markdown with the host's own CLI.

   **Claude Code** — the summary arrives on stdout. `<model>` is the alias resolved to its
   actual model ID (e.g. `sonnet-4.6` → `claude-sonnet-4-6`):
   ```bash
   python3 <skill-dir>/scripts/process_transcript.py --host claude "<transcript>" "<cwd>" "<detail>" \
     | claude -p --model <model>
   ```

   **Codex** — `--output-last-message` writes the summary to a **file**, so read it back
   afterwards. Omit `-m` and `-c model_reasoning_effort` entirely when `codex_preset` is unset:
   ```bash
   tmp=$(mktemp -t cctrace-summary)
   python3 <skill-dir>/scripts/process_transcript.py --host codex "<transcript>" "<cwd>" "<detail>" \
     | codex exec --skip-git-repo-check -C "<cwd>" -s read-only -m <model> \
         -c model_reasoning_effort="<effort>" -o "$tmp" -
   cat "$tmp"
   ```

6. Write the summary to both:
   - Archive: `.cctrace/YYYY-MM-DD-HHmmss-claude.md` (or `-codex.md` on Codex)
   - Latest: `.cctrace/latest-summary.md`

7. Confirm: "✓ cctrace スナップショットを保存しました: `.cctrace/latest-summary.md`"

---

## cctrace:config

**Purpose**: View and edit cctrace settings. The config file is shared by both hosts.

### Steps

1. Read `.cctrace/config.json`. If not found, suggest running `cctrace:init` first.

2. Display current settings in a formatted block.

3. Ask which settings to change — AskUserQuestion (multi-select) on Claude Code, a plain-text
   list on Codex:
   - model（Claude 用エイリアス。`sonnet-4.6` / `sonnet-5`、null で `sonnet-4.6`）
   - codex_preset（Codex 用モデル+effort プリセット。`pattern1` / `pattern2`、null で Codex の既定）
   - detail_level（minimal / full）
   - proactive_threshold（コンテキスト使用率 %, null で無効）
   - 変更しない

4. For each selected item, ask for the new value the same way.

5. Write the updated config to `.cctrace/config.json`.

---

## cctrace:status

**Purpose**: Show the current state of cctrace in this project.

### Steps

1. Check if `.cctrace/` exists. If not, suggest `cctrace:init`.

2. Collect and display:
   ```
   ── cctrace status ──────────────────────────
   📄 latest-summary.md: 2026-07-13 10:30 (3.2 KB)
   🕐 last compact:      2026-07-13 09:55
   ✅ freshness:         FRESH (summary is newer than last compact)

   📦 archives: 5 snapshots in .cctrace/ (claude 3 / codex 2)
   ⚙️  model: claude-sonnet-4-6 | detail: full
   ────────────────────────────────────────────
   ```
   Break the archive count down by the `-claude` / `-codex` filename suffix when both are
   present.

3. Freshness logic:
   - FRESH ✅ if `latest-summary.md` mtime > `.last-compact-at` mtime (or `.last-compact-at`
     doesn't exist)
   - STALE ⚠️ otherwise
   - MISSING ❌ if `latest-summary.md` doesn't exist

---

## cctrace:list

**Purpose**: List all saved Context Snapshots.

### Steps

1. List all `.md` files in `.cctrace/` excluding `latest-summary.md`.
   Sort by filename, newest first — the host suffix comes after the sortable timestamp, so
   plain filename sorting still orders correctly.

2. For each file, show:
   - Filename (timestamp) and which host wrote it
   - File size
   - First non-frontmatter line (title or first heading)

3. If no archives: "アーカイブがありません。`cctrace:run` で最初のスナップショットを作成してください。"

---

## cctrace:load

**Purpose**: Inject a saved snapshot into the current session context.

### Steps

1. Pick the file:
   - No argument → `latest-summary.md`.
   - A number or date string → match it against the archive filenames **ignoring the
     `-claude` / `-codex` suffix**.
   - The bare argument `claude` or `codex` → the newest archive from that host.

2. Read the snapshot file.

3. Output the full content as a visible block with header:
   ```
   ── cctrace: Loaded Context Snapshot ─────────
   [snapshot content]
   ─────────────────────────────────────────────
   ```

4. Confirm: "✓ スナップショットを現セッションに読み込みました。"

---

## cctrace:reset

**Purpose**: Force re-generation of a snapshot before the next compaction.

### Steps

1. Confirm (AskUserQuestion on Claude Code, plain text on Codex):
   "`.last-compact-at` を削除して次の compact で cctrace:run を強制しますか？"
   Options: [リセットする, キャンセル]

2. If confirmed: delete `.cctrace/.last-compact-at`.

3. Confirm: "✓ リセット完了。次の compact 時に cctrace:run が必要になります。"

---

## Host Differences (Quick Reference)

| Aspect | Claude Code | Codex |
|---|---|---|
| Invocation | `/cctrace:run` | `$cctrace` then "run" |
| Skill dir | `~/.claude/skills/cctrace/` | `~/.codex/skills/cctrace/` |
| Hook registry | `settings.json` → `"hooks"` | `~/.codex/hooks.json` |
| Hooks enabled by default | yes | yes since 0.145.0 (`hooks` is a stable feature), but each hook still needs `/hooks` trust |
| Summarizer | `claude -p --model M` (stdout) | `codex exec -s read-only -o <file> -` (file) |
| Transcript | `~/.claude/projects/**/*.jsonl` | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` |
| Archive suffix | `-claude.md` | `-codex.md` |
| Confirmations | AskUserQuestion | plain-text question, wait for the reply |
| Blocking a compaction | hook exits 2, message on stderr | hook prints `{"continue": false}` — Codex ignores exit 2 here |
| Compaction trigger | mostly manual `/compact` | mostly automatic on a token ceiling; `SessionStart` then re-fires with `source: compact` |

---

## Notes for All Commands

- **CWD**: Always use the project's working directory (where `.cctrace/` lives).
- **Config fallback**: If `.cctrace/config.json` is missing, use defaults silently.
- **Error handling**: If any Bash command fails, explain what happened and suggest `cctrace:init`.
- **Transcript path**: Injected by the UserPromptSubmit hook as `[cctrace] transcript_path: <path>`
- **Skill dir**: `<skill-dir>` above means whichever install path exists — `CCTRACE_SKILL_DIR`
  if set, then `.codex/skills/cctrace` (Codex only), then `~/.codex/skills/cctrace` (Codex
  only), then `.claude/skills/cctrace`, then `~/.claude/skills/cctrace`.
