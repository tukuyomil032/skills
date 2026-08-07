"""Snapshot prompt construction.

Host-agnostic: the generated prompt has the same shape regardless of which
agent CLI produced the transcript.
"""

import subprocess
from datetime import datetime
from pathlib import Path


def get_git_summary(cwd: str) -> str:
    """Get a brief git log/diff summary for context."""
    result_parts = []

    try:
        log = subprocess.run(
            ["git", "log", "--oneline", "-10", "--no-merges"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if log.returncode == 0 and log.stdout.strip():
            result_parts.append("Recent commits:\n" + log.stdout.strip())
    except Exception:
        pass

    try:
        diff = subprocess.run(
            ["git", "diff", "--name-status", "HEAD~1", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if diff.returncode == 0 and diff.stdout.strip():
            result_parts.append("Latest diff (files):\n" + diff.stdout.strip()[:800])
    except Exception:
        pass

    return "\n\n".join(result_parts)


def build_prompt(
    key_segments: str,
    file_changes: list[str],
    git_summary: str,
    cwd: str,
    detail_level: str,
) -> str:
    project_name = Path(cwd).name
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    file_list = (
        "\n".join(f"  - {f}" for f in file_changes[:30]) if file_changes else "  (none detected)"
    )

    git_section = f"\n\n## Git Changes\n{git_summary}" if git_summary else ""

    detail_instruction = (
        "Be thorough: include all rationale, rejected alternatives, constraints discovered."
        if detail_level == "full"
        else "Be concise: key decisions and next steps only."
    )

    prompt = f"""You are generating a cctrace Context Snapshot — a structured markdown document that preserves the important decision history from a coding agent session before context compaction.

{detail_instruction}

## Session Context
- Project: {project_name}
- CWD: {cwd}
- Generated: {now}

## Files Changed
{file_list}{git_section}

## Key Conversation Segments (decision-related excerpts)
{key_segments if key_segments else "(transcript segments unavailable)"}

---

Generate a cctrace Context Snapshot in this exact format. Output raw markdown — NO code fences, NO ```markdown wrapper, NO preamble:

---
generated: {now}
project: {project_name}
---

# cctrace: Context Snapshot

## セッション概要
(1-2 sentences: what was built/worked on this session)

## 意思決定の経緯（Why）
### 採用した技術・設計
- **[name]**: [reason chosen]
  - 却下した候補: [A]（reason）, [B]（reason）  ← include only if alternatives were considered

### 重要な制約・要件
- (discovered constraints, requirements, non-obvious rules)

## 変更されたファイル
- `path/to/file` — [what changed and why]

## 未解決の課題・次のステップ
- [ ] (open items, deferred work, known issues)

Output ONLY the above markdown. Do not wrap in code fences."""

    return prompt
