"""Tests for the Codex CLI rollout parser."""

import json

import pytest

from cctrace_core.parsers import codex


@pytest.fixture
def messages(codex_rollout):
    return codex.extract_messages(codex.read_transcript(codex_rollout))


def tool_use(name, **input_fields):
    return {"role": "tool_use", "name": name, "input": input_fields}


# --- reading -----------------------------------------------------------------


def test_read_transcript_skips_malformed_lines(codex_rollout):
    entries = codex.read_transcript(codex_rollout)
    assert len(entries) == 15  # 16 lines, one of which is not valid JSON


def test_read_transcript_missing_file_returns_empty():
    assert codex.read_transcript("/nonexistent/rollout.jsonl") == []


# --- message extraction ------------------------------------------------------


def test_developer_role_messages_are_skipped(messages):
    assert all("拾ってはいけない" not in m.get("content", "") for m in messages)


def test_reasoning_items_are_skipped(messages):
    assert all("gAAAAAB" not in m.get("content", "") for m in messages)


def test_first_user_turn_noise_is_stripped(messages):
    first_user = next(m for m in messages if m["role"] == "user")
    assert first_user["content"] == "Rust を採用しました。なぜなら性能が必要です。"


@pytest.mark.parametrize(
    "noise",
    [
        "<environment_context>\n  <cwd>/x</cwd>\n</environment_context>",
        "<recommended_plugins>\ngithub\n</recommended_plugins>",
        "<user_instructions>\nbe brief\n</user_instructions>",
        "# AGENTS.md instructions\n<INSTRUCTIONS>\nuse rg\n</INSTRUCTIONS>",
    ],
)
def test_noise_blocks_never_swallow_the_prompt_that_follows(noise):
    entry = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "role": "user",
            "content": [{"type": "input_text", "text": f"{noise}\n本当の依頼はこれ"}],
        },
    }
    assert codex.extract_messages([entry]) == [{"role": "user", "content": "本当の依頼はこれ"}]


def test_user_turn_that_is_only_noise_is_dropped():
    entry = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "role": "user",
            "content": [
                {"type": "input_text", "text": "<environment_context>x</environment_context>"}
            ],
        },
    }
    assert codex.extract_messages([entry]) == []


def test_assistant_output_text_is_extracted(messages):
    assert {"role": "assistant", "content": "了解。案A を採用します。"} in messages


def test_agent_message_is_not_double_counted(messages):
    # the rollout carries both response_item/message and event_msg/agent_message
    # for the same assistant turn; only one may survive
    assert sum(1 for m in messages if m.get("content") == "了解。案A を採用します。") == 1


def test_context_compacted_does_not_break_parsing(messages):
    # the marker carries no text of its own, and the turns after it still parse
    assert {"role": "user", "content": "TODO: 次のフェーズで対応"} in messages


def test_malformed_function_arguments_are_skipped_not_raised(messages):
    bad = [m for m in messages if m.get("name") == "exec_command" and m["input"] == {}]
    assert len(bad) == 1


# --- file change extraction --------------------------------------------------


def test_extract_file_changes_end_to_end(messages):
    assert codex.extract_file_changes(messages) == [
        "notes.md",  # exec_command redirect
        "scratch.txt",  # exec_command touch
        "src/new.py",  # apply_patch resolved via patch_apply_end
        "src/legacy.py",  # apply_patch with no patch_apply_end -> v4a fallback
    ]


def test_patch_apply_end_wins_over_v4a_text_for_the_same_call():
    # the v4a text claims one path, the applied result another; the applied
    # result is authoritative and the patch text must not leak in
    messages = [
        tool_use("apply_patch", patch="*** Add File: claimed.py\n", call_id="c1"),
        tool_use(
            "patch_apply_end", changes={"actual.py": {"type": "add"}}, call_id="c1", success=True
        ),
    ]
    assert codex.extract_file_changes(messages) == ["actual.py"]


def test_no_duplicate_when_both_sources_name_the_same_file():
    messages = [
        tool_use("apply_patch", patch="*** Add File: same.py\n", call_id="c1"),
        tool_use(
            "patch_apply_end", changes={"same.py": {"type": "add"}}, call_id="c1", success=True
        ),
    ]
    assert codex.extract_file_changes(messages) == ["same.py"]


def test_failed_patch_contributes_no_files():
    messages = [
        tool_use("apply_patch", patch="*** Add File: nope.py\n", call_id="c1"),
        tool_use("patch_apply_end", changes={}, call_id="c1", success=False),
    ]
    assert codex.extract_file_changes(messages) == []


def test_v4a_fallback_handles_add_update_and_delete():
    patch = (
        "*** Begin Patch\n"
        "*** Add File: a.py\n+x\n"
        "*** Update File: b.py\n-y\n+z\n"
        "*** Delete File: c.py\n"
        "*** End Patch"
    )
    messages = [tool_use("apply_patch", patch=patch, call_id="c9")]
    assert codex.extract_file_changes(messages) == ["a.py", "b.py", "c.py"]


def test_exec_command_cmd_as_string():
    messages = [tool_use("exec_command", cmd="echo x > out.md")]
    assert codex.extract_file_changes(messages) == ["out.md"]


def test_exec_command_cmd_as_argv_list():
    messages = [tool_use("exec_command", cmd=["bash", "-c", "echo x > out.md"])]
    assert codex.extract_file_changes(messages) == ["out.md"]


@pytest.mark.parametrize("tool_name", ["exec_command", "shell", "local_shell_call"])
def test_shell_tool_aliases_across_codex_builds(tool_name):
    messages = [tool_use(tool_name, cmd="touch legacy.txt")]
    assert codex.extract_file_changes(messages) == ["legacy.txt"]


def test_function_call_arguments_are_json_decoded_from_a_string():
    entry = {
        "type": "response_item",
        "payload": {
            "type": "function_call",
            "name": "exec_command",
            "call_id": "c1",
            "arguments": json.dumps({"cmd": "touch decoded.txt"}),
        },
    }
    messages = codex.extract_messages([entry])
    assert messages[0]["input"]["cmd"] == "touch decoded.txt"
    assert codex.extract_file_changes(messages) == ["decoded.txt"]


def test_exec_command_tee_with_append_flag_captures_path_not_flag():
    """Regression: tee -a should capture the output path, not the -a flag."""
    messages = [tool_use("exec_command", cmd="echo hi | tee -a notes.md")]
    assert codex.extract_file_changes(messages) == ["notes.md"]


def test_patch_apply_end_with_empty_call_id_uses_fallback_path():
    """Regression: multiple patches with empty call_id should not overwrite applied['']."""
    messages = [
        tool_use("apply_patch", patch="*** Add File: first.py\n", call_id=""),
        tool_use("patch_apply_end", changes={"first_actual.py": {"type": "add"}}, call_id="", success=True),
        tool_use("apply_patch", patch="*** Add File: second.py\n", call_id=""),
        tool_use("patch_apply_end", changes={"second_actual.py": {"type": "add"}}, call_id="", success=True),
    ]
    # Both files should be reported via fallback path (from patch text), not via applied[""]
    assert codex.extract_file_changes(messages) == ["first.py", "second.py"]
