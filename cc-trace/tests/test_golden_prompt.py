"""End-to-end tests: transcript file -> finished snapshot prompt.

The point of these is cross-host parity — a Codex rollout and a Claude Code
transcript must yield a prompt with the same structure, so the downstream
summarizer produces the same snapshot format regardless of which agent ran.
"""

import re
import subprocess
import sys
from pathlib import Path

import process_transcript
import pytest

SCRIPT = Path(process_transcript.__file__)

REQUIRED_SECTIONS = [
    "## Session Context",
    "## Files Changed",
    "## Key Conversation Segments (decision-related excerpts)",
    "# cctrace: Context Snapshot",
    "## セッション概要",
    "## 意思決定の経緯（Why）",
    "### 採用した技術・設計",
    "### 重要な制約・要件",
    "## 変更されたファイル",
    "## 未解決の課題・次のステップ",
]


def run_cli(*args: str) -> str:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


@pytest.fixture
def claude_prompt(claude_transcript, tmp_path):
    return run_cli("--host", "claude", claude_transcript, str(tmp_path), "full")


@pytest.fixture
def codex_prompt(codex_rollout, tmp_path):
    return run_cli("--host", "codex", codex_rollout, str(tmp_path), "full")


@pytest.mark.parametrize("section", REQUIRED_SECTIONS)
def test_both_hosts_emit_the_same_prompt_sections(section, claude_prompt, codex_prompt):
    assert section in claude_prompt
    assert section in codex_prompt


def test_both_hosts_emit_the_generated_line_session_start_parses(claude_prompt, codex_prompt):
    pattern = re.compile(r"^generated: \d{4}-\d{2}-\d{2} \d{2}:\d{2}$", re.MULTILINE)
    assert pattern.search(claude_prompt)
    assert pattern.search(codex_prompt)


def test_codex_prompt_lists_the_changed_files(codex_prompt):
    for path in ("notes.md", "scratch.txt", "src/new.py", "src/legacy.py"):
        assert f"  - {path}" in codex_prompt


def test_codex_prompt_keeps_decisions_and_todos(codex_prompt):
    assert "[User]: Rust を採用しました。なぜなら性能が必要です。" in codex_prompt
    assert "[Assistant]: 了解。案A を採用します。" in codex_prompt
    assert "[User]: TODO: 次のフェーズで対応" in codex_prompt


def test_codex_prompt_excludes_scaffolding(codex_prompt):
    assert "environment_context" not in codex_prompt
    assert "recommended_plugins" not in codex_prompt
    assert "AGENTS.md instructions" not in codex_prompt
    assert "拾ってはいけない" not in codex_prompt


def test_legacy_positional_invocation_still_defaults_to_claude(claude_transcript, tmp_path):
    # this is exactly how precompact-auto.nu has always called the script
    legacy = run_cli(claude_transcript, str(tmp_path), "full")
    assert "  - src/main.rs" in legacy
    assert "[User]: Rust を採用しました。なぜなら性能が必要です。" in legacy


def test_missing_transcript_still_produces_a_usable_prompt(tmp_path):
    out = run_cli("--host", "codex", str(tmp_path / "nope.jsonl"), str(tmp_path), "full")
    assert "# cctrace: Context Snapshot" in out
    assert "(none detected)" in out
    assert "(transcript segments unavailable)" in out


def test_unknown_host_is_rejected(claude_transcript, tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--host", "gemini", claude_transcript, str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "invalid choice" in result.stderr
