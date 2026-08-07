#!/usr/bin/env python3
"""
cctrace: transcript processor + prompt builder

Usage:
  process_transcript.py <transcript_path> <cwd> [detail_level]                  # host defaults to claude
  process_transcript.py --host claude|codex <transcript_path> <cwd> [detail]

Reads an agent transcript, extracts key information, and outputs a structured
prompt for the host's CLI (`claude -p` / `codex exec`) to turn into a cctrace
Context Snapshot.
"""

import argparse
import sys

from cctrace_core.decisions import extract_key_segments
from cctrace_core.parsers import claude as claude_parser
from cctrace_core.parsers import codex as codex_parser
from cctrace_core.prompt import build_prompt, get_git_summary

PARSERS = {
    "claude": claude_parser,
    "codex": codex_parser,
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="process_transcript.py",
        description="Build a cctrace Context Snapshot prompt from an agent transcript.",
    )
    parser.add_argument(
        "--host",
        choices=sorted(PARSERS),
        default="claude",
        help="Which agent produced the transcript (default: claude)",
    )
    parser.add_argument("transcript_path")
    parser.add_argument("cwd")
    parser.add_argument("detail_level", nargs="?", default="full")
    return parser.parse_args(argv)


def main():
    args = parse_args(sys.argv[1:])
    parser = PARSERS[args.host]

    entries = parser.read_transcript(args.transcript_path)
    if not entries:
        # Fallback: output a minimal prompt even without transcript
        print(build_prompt("", [], "", args.cwd, args.detail_level))
        return

    messages = parser.extract_messages(entries)
    file_changes = parser.extract_file_changes(messages)
    key_segments = extract_key_segments(messages)
    git_summary = get_git_summary(args.cwd)

    print(build_prompt(key_segments, file_changes, git_summary, args.cwd, args.detail_level))


if __name__ == "__main__":
    main()
