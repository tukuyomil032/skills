#!/usr/bin/env bash
# Real-machine verification of the Codex CLI integration.
#
# The unit tests drive the hooks against stub binaries. This drives them against
# the real `codex`, to answer the questions a stub cannot: does transcript_path
# actually point at the live rollout, does exit 2 really block PreCompact, does
# -o survive a read-only sandbox, and does the parser hold up against a rollout
# this machine produced rather than one written by hand.
#
#   usage: bash cc-trace/tests/verify_codex.sh [--yes]
#
# Everything happens inside a throwaway CODEX_HOME. The real ~/.codex is read
# once, to copy auth.json, and never written.
#
# THIS CALLS THE MODEL. It runs `codex exec` a handful of times with tiny
# prompts, which consumes quota.
set -uo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REAL_CODEX_HOME="${REAL_CODEX_HOME:-$HOME/.codex}"
AUTO_YES=0
[ "${1:-}" = "--yes" ] && AUTO_YES=1

PASS=0
FAIL=0
SKIP=0

pass() { PASS=$((PASS + 1)); echo "  PASS - $1"; }
fail() {
  FAIL=$((FAIL + 1))
  echo "  FAIL - $1"
  [ $# -gt 1 ] && echo "         $2"
  return 0
}
skip() {
  SKIP=$((SKIP + 1))
  echo "  SKIP - $1"
  [ $# -gt 1 ] && echo "         $2"
  return 0
}
note() { echo "         $1"; }
stage() { echo; echo "── $1 ─────────────────────────────────"; }

# ---------------------------------------------------------------- stage 0 ---
stage "stage 0: prerequisites"

STAGE0_OK=1

if command -v codex >/dev/null 2>&1; then
  pass "codex on PATH ($(codex --version 2>/dev/null | tr -d '\n'))"
else
  fail "codex on PATH"
  STAGE0_OK=0
fi

for tool in nu python3 jq rg fd; do
  if command -v "$tool" >/dev/null 2>&1; then
    pass "$tool on PATH"
  else
    fail "$tool on PATH"
    STAGE0_OK=0
  fi
done

if [ "$STAGE0_OK" -eq 1 ]; then
  FEATURES="$(codex features list 2>/dev/null)"
  HOOKS_ROW="$(printf '%s\n' "$FEATURES" | rg '^\s*hooks\b' || true)"
  if [ -z "$HOOKS_ROW" ]; then
    fail "hooks feature present" "'codex features list' has no hooks row - this build predates hooks"
    STAGE0_OK=0
  elif printf '%s' "$HOOKS_ROW" | rg -q 'true'; then
    pass "hooks feature enabled ($(printf '%s' "$HOOKS_ROW" | tr -s ' '))"
  else
    fail "hooks feature enabled" "$HOOKS_ROW — enable it before the rest can mean anything"
    STAGE0_OK=0
  fi
fi

if [ ! -f "$REAL_CODEX_HOME/auth.json" ]; then
  fail "codex credentials present" "$REAL_CODEX_HOME/auth.json not found - run 'codex login' first"
  STAGE0_OK=0
else
  pass "codex credentials present"
fi

if [ "$STAGE0_OK" -ne 1 ]; then
  echo
  echo "stage 0 failed; stages 1-4 need a working codex. Stopping."
  echo "passed: $PASS   failed: $FAIL   skipped: $SKIP"
  exit 1
fi

# ------------------------------------------------------------- confirmation --
if [ "$AUTO_YES" -ne 1 ]; then
  echo
  echo "The remaining stages call the model via 'codex exec' several times."
  echo "That consumes API quota. The real $REAL_CODEX_HOME is never written to."
  printf 'Continue? [y/N] '
  read -r answer
  case "$answer" in
  y | Y | yes | YES) ;;
  *)
    echo "Aborted."
    exit 0
    ;;
  esac
fi

# ------------------------------------------------------------- isolation ----
WORK="$(mktemp -d)"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT

export CODEX_HOME="$WORK/.codex"
mkdir -p "$CODEX_HOME"
cp "$REAL_CODEX_HOME/auth.json" "$CODEX_HOME/auth.json" # copied, never read
chmod 600 "$CODEX_HOME/auth.json"

PROJECT="$WORK/project"
mkdir -p "$PROJECT"
PROBE_LOG="$WORK/probe.jsonl"
: >"$PROBE_LOG"
export PROBE_LOG

# A hook that only records what it was handed. Kept separate from cctrace's own
# hooks so this measures the Codex contract, not our reaction to it.
PROBE="$WORK/probe.sh"
cat >"$PROBE" <<'PROBE_EOF'
#!/usr/bin/env bash
payload="$(cat)"
event="${1:-unknown}"
printf '{"probe_event":"%s","payload":%s}\n' "$event" "${payload:-null}" >>"$PROBE_LOG"
if [ "$event" = "PreCompact" ]; then
  case "${PROBE_BLOCK_MODE:-none}" in
  exit2)
    echo "probe: blocking compaction on purpose" >&2
    exit 2
    ;;
  continue_false)
    printf '{"continue":false,"stopReason":"probe: blocking on purpose"}\n'
    exit 0
    ;;
  esac
fi
exit 0
PROBE_EOF
chmod +x "$PROBE"

cat >"$CODEX_HOME/hooks.json" <<HOOKS_EOF
{
  "hooks": {
    "SessionStart":     [{ "hooks": [{ "type": "command", "command": "$PROBE SessionStart",     "timeout": 15 }] }],
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "$PROBE UserPromptSubmit", "timeout": 15 }] }],
    "PreCompact":       [{ "hooks": [{ "type": "command", "command": "$PROBE PreCompact",       "timeout": 15 }] }],
    "PostCompact":      [{ "hooks": [{ "type": "command", "command": "$PROBE PostCompact",      "timeout": 15 }] }]
  }
}
HOOKS_EOF

# `--dangerously-bypass-hook-trust` is what makes this scriptable at all: hook
# trust is otherwise granted only through the TUI. Safe here and nowhere else,
# because the only hook registered is the probe written above, inside a
# throwaway CODEX_HOME. It must never appear in cctrace's normal flow.
run_codex() { # prompt extra-args...
  local prompt="$1"
  shift
  printf '%s' "$prompt" | codex exec - \
    --dangerously-bypass-hook-trust \
    --skip-git-repo-check \
    -C "$PROJECT" \
    -s read-only \
    "$@" >"$WORK/codex.stdout" 2>"$WORK/codex.stderr"
  return $?
}

probe_events() { jq -r '.probe_event' "$PROBE_LOG" 2>/dev/null | sort | uniq -c | tr -s ' '; }
probe_count() { jq -r --arg e "$1" 'select(.probe_event == $e)' "$PROBE_LOG" 2>/dev/null | jq -s 'length'; }
probe_field() { # event field
  jq -r --arg e "$1" --arg f "$2" \
    'select(.probe_event == $e) | .payload[$f] // "«null»"' "$PROBE_LOG" 2>/dev/null | head -1
}

# ---------------------------------------------------------------- stage 1 ---
stage "stage 1: hook payload contract"

# Compaction needs two things a one-shot prompt does not give you: several
# turns, and a token ceiling low enough to cross. Forcing a handful of shell
# calls creates the turn boundaries; model_auto_compact_token_limit=200 makes
# every one of them cross the line.
COMPACT_PROMPT='Run these shell commands one at a time: echo A; echo B; echo C; echo D. Then reply DONE.'

run_codex "$COMPACT_PROMPT" -c model_auto_compact_token_limit=200 -o "$WORK/out.txt"
if [ -s "$PROBE_LOG" ]; then
  pass "codex exec ran with hooks registered"
else
  fail "codex exec ran with hooks registered" "$(head -3 "$WORK/codex.stderr")"
fi

if [ -s "$PROBE_LOG" ]; then
  pass "hooks fired without TUI trust (--dangerously-bypass-hook-trust works)"
  note "events seen: $(probe_events | tr '\n' ' ')"
else
  fail "hooks fired" "probe log is empty - no hook ran at all"
fi

for event in SessionStart UserPromptSubmit; do
  if [ "$(probe_count "$event")" -gt 0 ]; then
    pass "$event fired"
  else
    fail "$event fired"
  fi
done

SS_SOURCE="$(probe_field SessionStart source)"
[ -n "$SS_SOURCE" ] && note "SessionStart source = $SS_SOURCE"

# The whole precompact-auto pipeline rests on this one field.
TRANSCRIPT="$(probe_field UserPromptSubmit transcript_path)"
if [ -z "$TRANSCRIPT" ] || [ "$TRANSCRIPT" = "«null»" ]; then
  fail "transcript_path is non-null on UserPromptSubmit" "got: ${TRANSCRIPT:-<empty>}"
elif [ ! -f "$TRANSCRIPT" ]; then
  fail "transcript_path points at a real file" "$TRANSCRIPT does not exist"
else
  pass "transcript_path is non-null and exists"
  note "$TRANSCRIPT"
  # Codex reports a fully resolved path; on macOS $TMPDIR lives under /var,
  # which is a symlink to /private/var. Compare resolved forms, not strings.
  if [ ! -d "$CODEX_HOME/sessions" ]; then
    fail "transcript_path is a rollout under \$CODEX_HOME/sessions/" "$CODEX_HOME/sessions does not exist"
  else
    REAL_SESSIONS="$(cd "$CODEX_HOME/sessions" && pwd -P)"
    case "$(cd "$(dirname "$TRANSCRIPT")" && pwd -P)" in
    "$REAL_SESSIONS"/*) pass "transcript_path is a rollout under \$CODEX_HOME/sessions/" ;;
    *) fail "transcript_path is a rollout under \$CODEX_HOME/sessions/" "$TRANSCRIPT" ;;
    esac
  fi

  FIRST_TYPE="$(head -1 "$TRANSCRIPT" | jq -r '.type // "«none»"')"
  FIRST_CWD="$(head -1 "$TRANSCRIPT" | jq -r '.payload.cwd // "«none»"')"
  [ "$FIRST_TYPE" = "session_meta" ] &&
    pass "rollout line 1 is session_meta" ||
    fail "rollout line 1 is session_meta" "got type=$FIRST_TYPE"
  [ "$FIRST_CWD" = "$PROJECT" ] &&
    pass "session_meta.payload.cwd matches the project" ||
    fail "session_meta.payload.cwd matches the project" "got $FIRST_CWD, wanted $PROJECT"
fi

# Compaction restarts the session, so a fresh snapshot lands in front of the
# model exactly when the old context was thrown away. cctrace depends on this.
if probe_field SessionStart source | rg -q compact ||
  jq -r 'select(.probe_event=="SessionStart") | .payload.source' "$PROBE_LOG" 2>/dev/null | rg -q compact; then
  pass "SessionStart re-fires with source=compact after a compaction"
else
  note "SessionStart sources seen: $(jq -r 'select(.probe_event=="SessionStart") | .payload.source' "$PROBE_LOG" 2>/dev/null | sort -u | tr '\n' ' ')"
fi

PRECOMPACT_N="$(probe_count PreCompact)"
if [ "$PRECOMPACT_N" -gt 0 ]; then
  pass "PreCompact fired ($PRECOMPACT_N time(s))"
  PC_TRIGGER="$(probe_field PreCompact trigger)"
  [ "$PC_TRIGGER" != "«null»" ] &&
    pass "PreCompact carries trigger = $PC_TRIGGER" ||
    fail "PreCompact carries a trigger field"

  PC_TRANSCRIPT="$(probe_field PreCompact transcript_path)"
  if [ "$PC_TRANSCRIPT" = "«null»" ] || [ -z "$PC_TRANSCRIPT" ]; then
    fail "transcript_path is non-null AT PreCompact TIME" \
      "precompact-auto cannot build a snapshot without it"
  elif [ -f "$PC_TRANSCRIPT" ]; then
    pass "transcript_path is non-null and exists at PreCompact time"
  else
    fail "transcript_path exists at PreCompact time" "$PC_TRANSCRIPT is missing"
  fi
else
  skip "PreCompact fired" \
    "auto-compaction never triggered. Re-run against a longer session, or compact manually in the TUI."
fi

[ "$(probe_count PostCompact)" -gt 0 ] &&
  pass "PostCompact fired" ||
  skip "PostCompact fired" "no compaction happened in this run"

# ---------------------------------------------------------------- stage 2 ---
stage "stage 2: how does a hook actually block PreCompact?"

# `block` in hook-utils.nu branches on the host because of what this measures:
# Claude Code honours exit 2, Codex does not. If Codex ever starts honouring it,
# or stops honouring {"continue": false}, these two checks are what catch it.
if [ "$PRECOMPACT_N" -eq 0 ]; then
  skip "PreCompact blocking behaviour" "stage 1 never triggered compaction, so there is nothing to block"
else
  : >"$PROBE_LOG"
  PROBE_BLOCK_MODE=exit2 run_codex "$COMPACT_PROMPT" -c model_auto_compact_token_limit=200 -o "$WORK/out2.txt"
  if [ "$(probe_count PostCompact)" -gt 0 ]; then
    pass "exit 2 does NOT block Codex (compaction proceeded), as hook-utils.nu assumes"
  else
    fail "exit 2 does NOT block Codex" \
      "compaction stopped — Codex now honours exit 2, so hook-utils.nu's block helper can be simplified"
  fi

  : >"$PROBE_LOG"
  PROBE_BLOCK_MODE=continue_false run_codex "$COMPACT_PROMPT" -c model_auto_compact_token_limit=200 -o "$WORK/out3.txt"
  BLOCKED_PRE="$(probe_count PreCompact)"
  BLOCKED_POST="$(probe_count PostCompact)"
  if [ "$BLOCKED_PRE" -gt 0 ] && [ "$BLOCKED_POST" -eq 0 ]; then
    pass '{"continue": false} DOES block Codex (PreCompact fired, PostCompact did not)'
  else
    fail '{"continue": false} blocks Codex' \
      "PreCompact=$BLOCKED_PRE PostCompact=$BLOCKED_POST — precompact-manual.nu can no longer stop a compaction"
  fi
  rg -q 'PreCompact Stopped' "$WORK/codex.stderr" && note "codex reported the hook as 'Stopped'"
fi

# ---------------------------------------------------------------- stage 3 ---
stage "stage 3: does -o survive a read-only sandbox?"

rm -f "$WORK/ro-out.txt"
printf 'Reply with exactly the word OK. Do not use any tools.' | codex exec - \
  --ephemeral --skip-git-repo-check -C "$WORK" -s read-only \
  -o "$WORK/ro-out.txt" >"$WORK/ro.stdout" 2>"$WORK/ro.stderr"

if [ -s "$WORK/ro-out.txt" ]; then
  pass "codex exec -s read-only still writes -o"
  note "$(head -c 60 "$WORK/ro-out.txt" | tr '\n' ' ')"
else
  fail "codex exec -s read-only still writes -o" \
    "the summarizer would silently produce nothing; $(head -2 "$WORK/ro.stderr")"
fi

# ---------------------------------------------------------------- stage 4 ---
stage "stage 4: parse a rollout this machine produced"

ROLLOUT="$(fd -e jsonl . "$CODEX_HOME/sessions" 2>/dev/null | head -1)"
if [ -z "$ROLLOUT" ]; then
  skip "parse a real rollout" "no rollout file was written under \$CODEX_HOME/sessions"
else
  note "$ROLLOUT"
  PROMPT_OUT="$WORK/prompt.txt"
  if python3 "$SKILL_DIR/scripts/process_transcript.py" \
    --host codex "$ROLLOUT" "$PROJECT" full >"$PROMPT_OUT" 2>"$WORK/parse.stderr"; then
    pass "process_transcript.py --host codex exits 0"
  else
    fail "process_transcript.py --host codex exits 0" "$(head -5 "$WORK/parse.stderr")"
  fi

  # The scaffolding regexes were written against a description of the format,
  # never against bytes this machine produced.
  LEAKED=0
  for marker in '<environment_context>' '<recommended_plugins>' 'AGENTS.md instructions' '<user_instructions>'; do
    if rg -qF "$marker" "$PROMPT_OUT"; then
      fail "scaffolding stripped: $marker" "still present in the built prompt"
      LEAKED=1
    fi
  done
  [ "$LEAKED" -eq 0 ] && pass "scaffolding blocks stripped from the prompt"

  # Assistant turns appear both as response_item/message and event_msg/agent_message,
  # and carry a `phase` field. Either could duplicate a turn.
  DUPES="$(rg '^\[Assistant\]: ' "$PROMPT_OUT" | sort | uniq -d | head -3)"
  if [ -n "$DUPES" ]; then
    fail "no duplicated assistant segments" "repeated: $(printf '%s' "$DUPES" | head -c 120)"
  else
    pass "no duplicated assistant segments"
  fi

  # Segment count is not a health check: a session about running `echo` contains
  # no decision language and legitimately yields zero. Conversation turns are
  # the signal that the parser understood the file at all.
  TURNS="$(python3 -c "
import sys
sys.path.insert(0, '$SKILL_DIR/scripts')
from cctrace_core.parsers import codex
msgs = codex.extract_messages(codex.read_transcript('$ROLLOUT'))
print(sum(1 for m in msgs if m.get('role') in ('user', 'assistant')))
" 2>/dev/null)"
  if [ "${TURNS:-0}" -gt 0 ]; then
    pass "parser recovered $TURNS conversation turn(s) from the rollout"
  else
    fail "parser recovered conversation turns" "extract_messages found none - schema mismatch"
  fi

  note "decision segments: $(rg -c '^\[(User|Assistant)\]: ' "$PROMPT_OUT" || echo 0)"
  note "files detected: $(rg -c '^  - ' "$PROMPT_OUT" || echo 0)"
fi

# ---------------------------------------------------------------- stage 5 ---
stage "stage 5: sweep this machine's real rollouts"

# The synthetic session above is short and polite. Real sessions are where the
# scaffolding blocks, the `phase` field and odd tool shapes actually show up.
# Read-only and free — no model is called here. Only counts are printed; the
# contents of these sessions are never echoed.
REAL_SESSIONS_DIR="$REAL_CODEX_HOME/sessions"
if [ ! -d "$REAL_SESSIONS_DIR" ]; then
  skip "sweep real rollouts" "$REAL_SESSIONS_DIR does not exist"
else
  SWEPT=0
  SWEEP_FAIL=0
  TOTAL_TURNS=0
  TOTAL_SEGMENTS=0
  for real in $(fd -e jsonl . "$REAL_SESSIONS_DIR" --size +50k 2>/dev/null | tail -12); do
    SWEPT=$((SWEPT + 1))
    if ! python3 "$SKILL_DIR/scripts/process_transcript.py" \
      --host codex "$real" "$HOME" full >"$WORK/sweep.txt" 2>"$WORK/sweep.err"; then
      fail "parse $(basename "$real")" "$(head -3 "$WORK/sweep.err")"
      SWEEP_FAIL=$((SWEEP_FAIL + 1))
      continue
    fi
    if rg -qF -e '<environment_context>' -e '<recommended_plugins>' \
      -e 'AGENTS.md instructions' -e '<INSTRUCTIONS>' -e '<user_instructions>' "$WORK/sweep.txt"; then
      fail "scaffolding stripped in $(basename "$real")"
      SWEEP_FAIL=$((SWEEP_FAIL + 1))
    fi
    if [ -n "$(rg '^\[Assistant\]: ' "$WORK/sweep.txt" | sort | uniq -d)" ]; then
      fail "no duplicated assistant segments in $(basename "$real")" \
        "the phase field or agent_message is double-counting turns"
      SWEEP_FAIL=$((SWEEP_FAIL + 1))
    fi
    TOTAL_TURNS=$((TOTAL_TURNS + $(python3 -c "
import sys
sys.path.insert(0, '$SKILL_DIR/scripts')
from cctrace_core.parsers import codex
msgs = codex.extract_messages(codex.read_transcript('$real'))
print(sum(1 for m in msgs if m.get('role') in ('user', 'assistant')))
" 2>/dev/null || echo 0)))
    TOTAL_SEGMENTS=$((TOTAL_SEGMENTS + $(rg -c '^\[(User|Assistant)\]: ' "$WORK/sweep.txt" || echo 0)))
  done

  if [ "$SWEPT" -eq 0 ]; then
    skip "sweep real rollouts" "no rollout over 50k found under $REAL_SESSIONS_DIR"
  elif [ "$SWEEP_FAIL" -eq 0 ]; then
    pass "swept $SWEPT real rollouts cleanly"
    note "$TOTAL_TURNS conversation turns, $TOTAL_SEGMENTS decision segments extracted in total"
    [ "$TOTAL_SEGMENTS" -eq 0 ] &&
      note "WARNING: not one decision segment across $SWEPT real sessions - check decisions.py"
  fi
fi

# ----------------------------------------------------------------- report ---
stage "manual checks this script cannot make"
cat <<'MANUAL'
  - approve the cctrace hooks in Codex's TUI Hooks panel (no CLI equivalent exists)
  - install to ~/.codex/skills/cctrace and run cctrace:init for real
  - cross-host: does Claude Code read a snapshot Codex wrote, and vice versa
  - whether a manual /compact exists in the TUI at all
MANUAL

echo
echo "passed: $PASS   failed: $FAIL   skipped: $SKIP"
[ "$FAIL" -eq 0 ]
