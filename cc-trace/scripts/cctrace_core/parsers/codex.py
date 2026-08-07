"""OpenAI Codex CLI rollout parser.

Rollout files live at ``~/.codex/sessions/YYYY/MM/DD/rollout-<ts>-<uuid>.jsonl``.
Every line is ``{"timestamp": ..., "type": ..., "payload": {...}}`` where the
top-level ``type`` is one of ``session_meta``, ``response_item``, ``event_msg``
or ``turn_context``, and the interesting kind is nested at ``payload.type``.
"""

import json
import re

from ._bash_patterns import find_written_paths
from ._jsonl import read_jsonl

# Blocks Codex injects into user turns that are scaffolding, not conversation.
# Every alternative is bounded by a closing tag or anchored to a single line —
# never open-ended — so a pattern that fails to match its expected end cannot
# swallow the user's actual prompt that follows it.
_NOISE_BLOCK_RE = re.compile(
    r"<environment_context>.*?</environment_context>"
    r"|<recommended_plugins>.*?</recommended_plugins>"
    r"|<user_instructions>.*?</user_instructions>"
    r"|<INSTRUCTIONS>.*?</INSTRUCTIONS>"
    r"|^#\s*AGENTS\.md instructions\s*$",
    re.DOTALL | re.MULTILINE,
)

_V4A_FILE_RE = re.compile(r"^\*\*\*\s+(?:Add|Update|Delete) File:\s*(.+?)\s*$")

# Shell tool name across Codex builds: current builds emit `exec_command`,
# older ones emitted `shell` / `local_shell_call`.
_SHELL_TOOLS = ("exec_command", "shell", "local_shell_call")


def read_transcript(path: str) -> list[dict]:
    """Read and parse a Codex rollout .jsonl file."""
    return read_jsonl(path)


def extract_messages(entries: list[dict]) -> list[dict]:
    """Flatten rollout lines into the host-agnostic ``messages`` shape.

    Deliberately ignored:
    - ``role == "developer"`` messages — system-injected scaffolding.
    - ``event_msg/agent_message`` and ``event_msg/user_message`` — UI-facing
      duplicates of the corresponding ``response_item/message``. Counting both
      would double every turn and exhaust the key-segment budget with copies.
    - ``response_item/reasoning`` — the body is ``encrypted_content``, so there
      is no recoverable text.
    """
    messages: list[dict] = []

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            continue

        entry_type = entry.get("type", "")
        payload_type = payload.get("type", "")

        if entry_type == "response_item":
            if payload_type == "message":
                message = _build_message(payload)
                if message:
                    messages.append(message)
            elif payload_type == "custom_tool_call" and payload.get("name") == "apply_patch":
                messages.append(
                    {
                        "role": "tool_use",
                        "name": "apply_patch",
                        "input": {
                            "patch": payload.get("input", "") or "",
                            "call_id": payload.get("call_id", ""),
                        },
                    }
                )
            elif payload_type == "function_call":
                messages.append(
                    {
                        "role": "tool_use",
                        "name": payload.get("name", "") or "",
                        "input": _parse_function_args(payload),
                    }
                )

        elif entry_type == "event_msg" and payload_type == "patch_apply_end":
            changes = payload.get("changes")
            messages.append(
                {
                    "role": "tool_use",
                    "name": "patch_apply_end",
                    "input": {
                        "changes": changes if isinstance(changes, dict) else {},
                        "call_id": payload.get("call_id", ""),
                        "success": payload.get("success", True),
                    },
                }
            )

    return messages


def _build_message(payload: dict) -> dict | None:
    role = payload.get("role", "")
    if role not in ("user", "assistant"):
        return None  # developer / tool / unknown roles carry no conversation

    text = _extract_text(payload.get("content", ""))
    if role == "user":
        text = _strip_noise_blocks(text)
    text = text.strip()
    return {"role": role, "content": text} if text else None


def _extract_text(content) -> str:
    """Join the text blocks of a Codex content array.

    User and developer items use ``input_text``; assistant items use
    ``output_text``.
    """
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""

    parts = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") in ("input_text", "output_text", "text"):
            parts.append(block.get("text", ""))
    return "\n".join(p for p in parts if p)


def _strip_noise_blocks(text: str) -> str:
    return _NOISE_BLOCK_RE.sub("", text)


def _parse_function_args(payload: dict) -> dict:
    """Decode ``payload.arguments``, which is a JSON *string*, not an object."""
    raw = payload.get("arguments", "")
    if isinstance(raw, dict):
        args = raw
    else:
        try:
            args = json.loads(raw)
        except (TypeError, ValueError):
            return {}
    if not isinstance(args, dict):
        return {}
    args = dict(args)
    args["call_id"] = payload.get("call_id", "")
    return args


def extract_file_changes(messages: list[dict]) -> list[str]:
    """Extract file paths that were created or modified.

    Three sources, in decreasing order of authority:

    1. ``event_msg/patch_apply_end`` ``changes`` — what was *actually* applied.
    2. The ``apply_patch`` v4a patch text — only for calls that never produced
       a ``patch_apply_end`` (older Codex builds, aborted turns).
    3. Shell redirects in ``exec_command`` arguments.

    ``apply_patch`` precedes its ``patch_apply_end`` in the rollout, so the
    authoritative result is looked up by ``call_id`` rather than relying on
    line order.
    """
    applied: dict[str, list[str]] = {}
    for msg in messages:
        if msg.get("role") == "tool_use" and msg.get("name") == "patch_apply_end":
            inp = msg.get("input", {})
            call_id = inp.get("call_id", "")
            # Skip events with empty call_id to avoid overwriting applied[""]
            if not call_id:
                continue
            paths = list(inp.get("changes", {})) if inp.get("success", True) else []
            applied[call_id] = paths

    changed_files: list[str] = []
    seen: set[str] = set()

    def add(path: str) -> None:
        path = (path or "").strip()
        if path and path not in seen:
            changed_files.append(path)
            seen.add(path)

    for msg in messages:
        if msg.get("role") != "tool_use":
            continue
        name = msg.get("name", "")
        inp = msg.get("input", {})
        if not isinstance(inp, dict):
            continue

        if name == "apply_patch":
            call_id = inp.get("call_id", "")
            if call_id in applied:
                for path in applied[call_id]:
                    add(path)
            else:
                for path in _parse_v4a_paths(inp.get("patch", "")):
                    add(path)
        elif name == "patch_apply_end":
            for path in applied.get(inp.get("call_id", ""), []):
                add(path)
        elif name in _SHELL_TOOLS:
            for path in find_written_paths(_command_text(inp)):
                add(path)

    return changed_files


def _command_text(args: dict) -> str:
    """Normalise a shell tool's command, which may be a string or an argv list."""
    command = args.get("cmd", args.get("command", ""))
    if isinstance(command, str):
        return command
    if isinstance(command, list):
        return " ".join(str(part) for part in command)
    return ""


def _parse_v4a_paths(patch_text: str) -> list[str]:
    if not isinstance(patch_text, str):
        return []
    paths = []
    for line in patch_text.splitlines():
        match = _V4A_FILE_RE.match(line.strip())
        if match:
            paths.append(match.group(1))
    return paths
