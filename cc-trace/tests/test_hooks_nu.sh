#!/usr/bin/env bash
# Behavioural tests for the Nushell hook scripts.
#
# These run the hooks the way a host does: JSON on stdin, assertions on the
# exit code and on stdout/stderr. Kept as a shell script rather than pytest
# because what is under test is the subprocess contract of another runtime.
#
#   usage: bash cc-trace/tests/test_hooks_nu.sh
set -uo pipefail

HOOKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../hooks" && pwd)"
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if ! command -v nu >/dev/null 2>&1; then
  echo "SKIP: nu (Nushell) is not on PATH" >&2
  exit 0
fi

PASS=0
FAIL=0
RC=0
OUT=""
ERR=""

ok() {
  PASS=$((PASS + 1))
  echo "  ok   - $1"
}

fail() {
  FAIL=$((FAIL + 1))
  echo "  FAIL - $1" >&2
  [ $# -gt 1 ] && echo "         $2" >&2
  return 0
}

assert_eq() { # label expected actual
  if [ "$2" = "$3" ]; then ok "$1"; else fail "$1" "expected [$2], got [$3]"; fi
}

assert_contains() { # label haystack needle
  case "$2" in
  *"$3"*) ok "$1" ;;
  *) fail "$1" "[$3] not found in: $2" ;;
  esac
}

assert_not_contains() { # label haystack needle
  case "$2" in
  *"$3"*) fail "$1" "[$3] unexpectedly present" ;;
  *) ok "$1" ;;
  esac
}

assert_file_exists() { # label path
  if [ -e "$2" ]; then ok "$1"; else fail "$1" "$2 does not exist"; fi
}

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Sets RC / OUT / ERR in the caller's shell — deliberately not a command
# substitution, which would trap the exit code in a subshell.
run_hook() { # hook host json
  printf '%s' "$3" | nu "$HOOKS_DIR/$1" --host "$2" >"$TMP/stdout" 2>"$TMP/stderr"
  RC=$?
  OUT="$(cat "$TMP/stdout")"
  ERR="$(cat "$TMP/stderr")"
}

json_get() { # json path
  printf '%s' "$1" | python3 -c "
import json,sys
d = json.load(sys.stdin)
for key in sys.argv[1].split('.'):
    d = d[key]
print(d)
" "$2"
}

PROJ="$TMP/proj"        # opted in, has a snapshot
BARE="$TMP/bare"        # opted in, no snapshot yet
NOOPT="$TMP/no-opt-in"  # never ran cctrace:init
mkdir -p "$PROJ/.cctrace" "$BARE/.cctrace" "$NOOPT"
printf -- '---\ngenerated: 2026-08-07 12:00\nproject: proj\n---\n\n# cctrace: Context Snapshot\nline A\n' \
  >"$PROJ/.cctrace/latest-summary.md"

# --- stub host CLIs, so precompact-auto runs without invoking a real model ---
STUB="$TMP/bin"
mkdir -p "$STUB"

cat >"$STUB/codex" <<'STUBCODEX'
#!/usr/bin/env bash
printf '%s\n' "$*" >"$CCTRACE_STUB_ARGV"
cat >"$CCTRACE_STUB_STDIN"
out=""
while [ $# -gt 0 ]; do
  if [ "$1" = "-o" ]; then out="${2:-}"; fi
  shift
done
[ -n "$out" ] && printf 'CODEX SNAPSHOT BODY\n' >"$out"
exit 0
STUBCODEX

cat >"$STUB/claude" <<'STUBCLAUDE'
#!/usr/bin/env bash
printf '%s\n' "$*" >"$CCTRACE_STUB_ARGV"
cat >"$CCTRACE_STUB_STDIN"
printf 'CLAUDE SNAPSHOT BODY\n'
exit 0
STUBCLAUDE

chmod +x "$STUB/codex" "$STUB/claude"
export PATH="$STUB:$PATH"
export CCTRACE_STUB_ARGV="$TMP/argv.txt"
export CCTRACE_STUB_STDIN="$TMP/stdin.txt"

echo "session-start"
run_hook session-start.nu codex "{\"cwd\":\"$PROJ\",\"source\":\"startup\"}"
assert_eq "exits 0" 0 "$RC"
assert_eq "declares the event" "SessionStart" "$(json_get "$OUT" hookSpecificOutput.hookEventName)"
CTX="$(json_get "$OUT" hookSpecificOutput.additionalContext)"
assert_contains "carries the snapshot body" "$CTX" "# cctrace: Context Snapshot"
assert_contains "reports the snapshot date" "$CTX" "(2026-08-07 12:00)"
assert_not_contains "uses real newlines, not literal backslash-n" "$CTX" '\n'

run_hook session-start.nu codex "{\"cwd\":\"$NOOPT\"}"
assert_eq "stays silent without .cctrace/" "" "$OUT"
assert_eq "exits 0 without .cctrace/" 0 "$RC"

echo "user-prompt-submit"
run_hook user-prompt-submit.nu codex '{"transcript_path":"/x/rollout.jsonl"}'
assert_eq "declares the event" "UserPromptSubmit" "$(json_get "$OUT" hookSpecificOutput.hookEventName)"
assert_eq "passes the transcript path through" \
  "[cctrace] transcript_path: /x/rollout.jsonl" \
  "$(json_get "$OUT" hookSpecificOutput.additionalContext)"

run_hook user-prompt-submit.nu codex '{}'
assert_eq "stays silent without a transcript path" "" "$OUT"

echo "precompact-manual"
run_hook precompact-manual.nu codex "{\"cwd\":\"$NOOPT\",\"trigger\":\"manual\"}"
assert_eq "allows compaction in a project that never opted in" 0 "$RC"

# Claude Code blocks on exit 2 with a message on stderr. Codex ignores exit 2
# on PreCompact entirely (verified against codex-cli 0.145.0) and needs
# {"continue": false} on stdout instead — so the two hosts differ here.
run_hook precompact-manual.nu claude "{\"cwd\":\"$BARE\",\"trigger\":\"manual\"}"
assert_eq "claude blocks a missing snapshot with exit 2" 2 "$RC"
assert_eq "claude puts nothing on stdout" "" "$OUT"
assert_contains "tells a Claude Code user how to run it" "$ERR" '/cctrace:run'

run_hook precompact-manual.nu codex "{\"cwd\":\"$BARE\",\"trigger\":\"manual\"}"
assert_eq "codex blocks with exit 0" 0 "$RC"
assert_eq "codex sets continue=false" "False" "$(json_get "$OUT" continue)"
assert_contains "codex explains why in stopReason" "$(json_get "$OUT" stopReason)" "未生成"
assert_contains "tells a Codex user how to run it" "$(json_get "$OUT" stopReason)" '$cctrace'

run_hook precompact-manual.nu claude "{\"cwd\":\"$PROJ\"}"
assert_eq "allows the first compaction of a project" 0 "$RC"

sleep 1
touch "$PROJ/.cctrace/.last-compact-at" # now newer than the snapshot
run_hook precompact-manual.nu claude "{\"cwd\":\"$PROJ\"}"
assert_eq "claude blocks a stale snapshot with exit 2" 2 "$RC"
assert_contains "explains staleness" "$ERR" "stale"

run_hook precompact-manual.nu codex "{\"cwd\":\"$PROJ\"}"
assert_eq "codex blocks a stale snapshot with exit 0" 0 "$RC"
assert_eq "codex sets continue=false" "False" "$(json_get "$OUT" continue)"
assert_contains "explains staleness in stopReason" "$(json_get "$OUT" stopReason)" "古い"

sleep 1
touch "$PROJ/.cctrace/latest-summary.md" # snapshot regenerated
run_hook precompact-manual.nu claude "{\"cwd\":\"$PROJ\"}"
assert_eq "allows once the snapshot is fresh again" 0 "$RC"

echo "postcompact"
rm -f "$PROJ/.cctrace/.last-compact-at"
run_hook postcompact.nu codex "{\"cwd\":\"$PROJ\",\"trigger\":\"auto\"}"
assert_eq "exits 0" 0 "$RC"
assert_file_exists "records the compaction time" "$PROJ/.cctrace/.last-compact-at"

run_hook postcompact.nu codex "{\"cwd\":\"$NOOPT\"}"
if [ -e "$NOOPT/.cctrace" ]; then fail "does not create .cctrace/"; else ok "does not create .cctrace/"; fi

echo "precompact-auto"
export CCTRACE_SKILL_DIR="$SKILL_DIR"
TRANSCRIPT="$SKILL_DIR/tests/fixtures/codex_rollout.jsonl"

run_hook precompact-auto.nu codex "{\"cwd\":\"$NOOPT\",\"transcript_path\":\"$TRANSCRIPT\"}"
assert_eq "skips a project that never opted in" 0 "$RC"

printf '{"codex_preset":"pattern1","detail_level":"full"}' >"$PROJ/.cctrace/config.json"
rm -f "$PROJ"/.cctrace/*-codex.md
run_hook precompact-auto.nu codex "{\"cwd\":\"$PROJ\",\"transcript_path\":\"$TRANSCRIPT\"}"
assert_eq "exits 0" 0 "$RC"

ARGV="$(cat "$CCTRACE_STUB_ARGV")"
assert_contains "runs codex exec" "$ARGV" "exec"
assert_contains "skips the git repo check" "$ARGV" "--skip-git-repo-check"
assert_contains "pins the working directory" "$ARGV" "-C $PROJ"
assert_contains "sandboxes the summarizer" "$ARGV" "-s read-only"
assert_contains "pattern1 resolves to the luna model" "$ARGV" "-m gpt-5.6-luna"
assert_contains "pattern1 resolves to high effort" "$ARGV" "model_reasoning_effort=high"
STDIN_SEEN="$(cat "$CCTRACE_STUB_STDIN")"
assert_contains "feeds the built prompt in on stdin" "$STDIN_SEEN" "# cctrace: Context Snapshot"
assert_contains "prompt lists files parsed from the rollout" "$STDIN_SEEN" "src/new.py"

ARCHIVE="$(find "$PROJ/.cctrace" -name '*-codex.md' | head -1)"
assert_file_exists "writes a host-suffixed archive" "$ARCHIVE"
assert_eq "archive holds the generated body" "CODEX SNAPSHOT BODY" "$(cat "$ARCHIVE" 2>/dev/null)"
assert_eq "latest-summary.md mirrors the archive" "CODEX SNAPSHOT BODY" "$(cat "$PROJ/.cctrace/latest-summary.md")"

# config.json is shared, so each host reads its own key. A pre-Codex config
# carries only `model`, holding a Claude alias that codex exec would reject -
# Codex must not pick it up.
printf '{"model":"sonnet-4.6","detail_level":"full"}' >"$PROJ/.cctrace/config.json"
run_hook precompact-auto.nu codex "{\"cwd\":\"$PROJ\",\"transcript_path\":\"$TRANSCRIPT\"}"
assert_not_contains "codex ignores the legacy claude-only model key" "$(cat "$CCTRACE_STUB_ARGV")" "sonnet"
assert_not_contains "and passes no -m at all" "$(cat "$CCTRACE_STUB_ARGV")" "-m "

printf '{"model":"sonnet-4.6","codex_preset":"pattern2"}' >"$PROJ/.cctrace/config.json"
run_hook precompact-auto.nu codex "{\"cwd\":\"$PROJ\",\"transcript_path\":\"$TRANSCRIPT\"}"
ARGV="$(cat "$CCTRACE_STUB_ARGV")"
assert_contains "codex uses codex_preset when set" "$ARGV" "-m gpt-5.6-terra"
assert_contains "pattern2 resolves to low effort" "$ARGV" "model_reasoning_effort=low"

printf '{"codex_preset":null,"detail_level":"full"}' >"$PROJ/.cctrace/config.json"
run_hook precompact-auto.nu codex "{\"cwd\":\"$PROJ\",\"transcript_path\":\"$TRANSCRIPT\"}"
assert_not_contains "a null codex_preset omits -m so Codex picks its own" "$(cat "$CCTRACE_STUB_ARGV")" "-m "
assert_not_contains "and omits the effort override too" "$(cat "$CCTRACE_STUB_ARGV")" "model_reasoning_effort"

rm -f "$PROJ"/.cctrace/*-claude.md
printf '{"model":"sonnet-5","codex_preset":"pattern1"}' >"$PROJ/.cctrace/config.json"
run_hook precompact-auto.nu claude "{\"cwd\":\"$PROJ\",\"transcript_path\":\"$TRANSCRIPT\"}"
ARGV="$(cat "$CCTRACE_STUB_ARGV")"
assert_contains "claude path still uses print mode" "$ARGV" "-p --model"
assert_contains "resolves the sonnet-5 alias" "$ARGV" "claude-sonnet-5"
assert_not_contains "claude ignores codex_preset" "$ARGV" "gpt-5.6"
ARCHIVE="$(find "$PROJ/.cctrace" -name '*-claude.md' | head -1)"
assert_file_exists "writes a claude-suffixed archive" "$ARCHIVE"

rm -f "$PROJ"/.cctrace/*-claude.md
printf '{"model":null,"codex_preset":"pattern1"}' >"$PROJ/.cctrace/config.json"
run_hook precompact-auto.nu claude "{\"cwd\":\"$PROJ\",\"transcript_path\":\"$TRANSCRIPT\"}"
assert_contains "a null model alias falls back to the Claude default" "$(cat "$CCTRACE_STUB_ARGV")" "claude-sonnet-4-6"

echo
echo "passed: $PASS   failed: $FAIL"
[ "$FAIL" -eq 0 ]
