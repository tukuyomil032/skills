"""Regression tests for the Claude Code transcript parser.

These pin the behaviour that existed before the split into ``cctrace_core``,
so the package refactor is provably behaviour-preserving.
"""

from cctrace_core.parsers import claude


def test_read_transcript_skips_malformed_lines(claude_transcript):
    entries = claude.read_transcript(claude_transcript)
    # 8 lines in the fixture, one of which is not valid JSON
    assert len(entries) == 7


def test_read_transcript_missing_file_returns_empty():
    assert claude.read_transcript("/nonexistent/transcript.jsonl") == []


def test_extract_messages_order_and_roles(claude_transcript):
    messages = claude.extract_messages(claude.read_transcript(claude_transcript))
    roles = [m["role"] for m in messages]
    # tool_use blocks are side-loaded while flattening, so they land *before*
    # the text of the message that contained them.
    assert roles == [
        "user",
        "tool_use",  # Write
        "assistant",
        "tool_use",  # Bash
        "user",
        "assistant",  # flat/legacy format entry
        "tool_use",  # Edit
    ]


def test_extract_messages_skips_thinking_and_tool_result(claude_transcript):
    messages = claude.extract_messages(claude.read_transcript(claude_transcript))
    texts = [m.get("content", "") for m in messages]
    assert "了解。案A を採用します。" in texts
    assert not any("内部思考" in t for t in texts)
    assert not any("ignored" in t for t in texts)


def test_extract_messages_handles_flat_legacy_format(claude_transcript):
    messages = claude.extract_messages(claude.read_transcript(claude_transcript))
    assert {"role": "assistant", "content": "これは変哲もない相槌の一文。"} in messages


def test_extract_file_changes_from_write_edit_and_bash(claude_transcript):
    messages = claude.extract_messages(claude.read_transcript(claude_transcript))
    assert claude.extract_file_changes(messages) == [
        "src/main.rs",  # Write
        "notes.md",  # Bash redirect
        "scratch.txt",  # Bash touch
        # the later Edit on src/main.rs is deduped away
    ]


def test_extract_file_changes_ignores_non_tool_use_messages():
    messages = [{"role": "user", "content": "echo hi > notes.md"}]
    assert claude.extract_file_changes(messages) == []


def test_extract_file_changes_tolerates_non_dict_input():
    messages = [{"role": "tool_use", "name": "Write", "input": "not-a-dict"}]
    assert claude.extract_file_changes(messages) == []


def test_bash_tee_with_append_flag_captures_path_not_flag():
    """Regression: tee -a should capture the output path, not the -a flag."""
    messages = [{"role": "tool_use", "name": "Bash", "input": {"command": "echo hi | tee -a notes.md"}}]
    assert claude.extract_file_changes(messages) == ["notes.md"]
