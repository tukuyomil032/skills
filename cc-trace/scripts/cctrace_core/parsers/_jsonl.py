"""Tolerant JSON Lines reader shared by every host parser.

Transcripts are appended to live by the agent, so the tail of a file can be a
half-written line. Malformed lines are skipped rather than raised, and a
missing file yields an empty list — a snapshot built from partial history beats
a hook that crashes during compaction.
"""

import json


def read_jsonl(path: str) -> list[dict]:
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
    except (FileNotFoundError, IsADirectoryError, PermissionError, OSError, UnicodeDecodeError):
        return []
    return entries
