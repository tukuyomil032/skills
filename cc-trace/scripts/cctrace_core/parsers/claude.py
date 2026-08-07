"""Claude Code transcript parser (``~/.claude/projects/<slug>/<uuid>.jsonl``)."""

import json

from ._bash_patterns import find_written_paths


def read_transcript(path: str) -> list[dict]:
    """Read and parse transcript.jsonl (JSON Lines format)."""
    entries = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except FileNotFoundError:
        return []
    return entries


def extract_messages(entries: list[dict]) -> list[dict]:
    """Extract human/assistant messages from transcript entries.

    Handles two formats:
    - Nested: entry["type"] in ("user", "assistant"), message in entry["message"]
    - Flat: entry["role"] in ("user", "assistant"), content in entry["content"]
    """
    messages = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue

        entry_type = entry.get("type", "")

        # --- Nested format (Claude Code transcript.jsonl) ---
        # entry["type"] = "user" | "assistant", actual message is in entry["message"]
        if entry_type in ("user", "assistant") and "message" in entry:
            msg = entry["message"]
            if not isinstance(msg, dict):
                continue
            role = msg.get("role", entry_type)
            content = msg.get("content", "")
            content = _extract_content(content, messages)
            if content:
                messages.append({"role": role, "content": content})

        # --- Flat format (legacy / SDK format) ---
        elif entry.get("role") in ("user", "human", "assistant"):
            role = entry["role"]
            content = entry.get("content", "")
            content = _extract_content(content, messages)
            if content:
                messages.append({"role": role, "content": content})

    return messages


def _extract_content(content, messages: list) -> str:
    """Flatten content blocks to text, side-loading tool_use entries."""
    if isinstance(content, list):
        text_parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type", "")
            if btype == "text":
                text_parts.append(block.get("text", ""))
            elif btype == "tool_use":
                messages.append(
                    {
                        "role": "tool_use",
                        "name": block.get("name", ""),
                        "input": block.get("input", {}),
                    }
                )
            # skip: thinking, tool_result, image, etc.
        return "\n".join(t for t in text_parts if t)
    elif isinstance(content, str):
        return content
    return ""


def extract_file_changes(messages: list[dict]) -> list[str]:
    """Extract file paths that were created or modified."""
    changed_files = []
    seen = set()

    def add(path: str) -> None:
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

        if name in ("Write", "Edit", "NotebookEdit"):
            add(inp.get("file_path") or inp.get("path") or "")
        elif name == "Bash":
            # Look for file operations in bash commands
            for path in find_written_paths(inp.get("command", "")):
                add(path)

    return changed_files
