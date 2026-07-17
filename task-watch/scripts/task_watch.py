#!/usr/bin/env python3
"""Run and watch a local command while streaming, logging, and distilling output."""

from __future__ import annotations

import argparse
import codecs
from collections import OrderedDict
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


EVIDENCE = re.compile(r"(?:error|fail|warn)", re.IGNORECASE)
CHUNK_SIZE = 4096
QUEUE_CHUNKS = 32


def distill_lines(lines: list[str], limit: int) -> list[dict[str, int | str]]:
    """Select evidence lines and recent tail lines, deduplicated by text."""
    if limit <= 0:
        return []

    if not lines:
        return []
    if limit == 1:
        return [{"line_number": len(lines), "text": lines[-1]}]

    selected: list[tuple[int, str]] = [(len(lines), lines[-1])]
    seen_text: set[str] = {lines[-1]}
    for line_number, line in enumerate(lines, start=1):
        if EVIDENCE.search(line) and line not in seen_text:
            selected.append((line_number, line))
            seen_text.add(line)
            if len(selected) == limit:
                break

    if len(selected) < limit:
        for line_number in range(len(lines), 0, -1):
            line = lines[line_number - 1]
            if line in seen_text:
                continue
            selected.append((line_number, line))
            seen_text.add(line)
            if len(selected) == limit:
                break

    selected.sort(key=lambda entry: entry[0])
    return [{"line_number": line_number, "text": line} for line_number, line in selected]


class BoundedEvidenceCollector:
    """Keep numbered evidence and recent unique tail entries in bounded memory."""

    def __init__(self, limit: int, max_line_chars: int = 8192) -> None:
        self.limit = max(0, limit)
        self.max_line_chars = max(1, max_line_chars)
        self._evidence: list[tuple[int, str]] = []
        self._evidence_text: set[str] = set()
        self._tail: OrderedDict[str, tuple[int, str]] = OrderedDict()
        self._buffer = ""
        self._buffer_has_evidence = False
        self._buffer_truncated = False
        self._line_number = 0

    @property
    def stored_entry_count(self) -> int:
        return len(self._evidence) + len(self._tail)

    @property
    def buffered_chars(self) -> int:
        return len(self._buffer)

    def _append_fragment(self, fragment: str) -> None:
        combined = self._buffer + fragment
        self._buffer_has_evidence = self._buffer_has_evidence or bool(EVIDENCE.search(combined))
        if len(combined) > self.max_line_chars:
            self._buffer = combined[-self.max_line_chars:]
            self._buffer_truncated = True
        else:
            self._buffer = combined

    def _complete_line(self) -> None:
        self._line_number += 1
        text = self._buffer.rstrip("\r")
        if self._buffer_truncated:
            text = "…" + text
        if self.limit > 1 and self._buffer_has_evidence and text not in self._evidence_text:
            if len(self._evidence) < self.limit - 1:
                self._evidence.append((self._line_number, text))
                self._evidence_text.add(text)
        if self.limit > 0:
            self._tail.pop(text, None)
            self._tail[text] = (self._line_number, text)
            while len(self._tail) > self.limit:
                self._tail.popitem(last=False)
        self._buffer = ""
        self._buffer_has_evidence = False
        self._buffer_truncated = False

    def feed(self, text: str) -> None:
        parts = text.split("\n")
        for part in parts[:-1]:
            self._append_fragment(part)
            self._complete_line()
        self._append_fragment(parts[-1])

    def finish(self) -> list[dict[str, int | str]]:
        if self._buffer or self._buffer_truncated:
            self._complete_line()
        selected = list(self._evidence)
        seen = {text for _, text in selected}
        for entry in reversed(self._tail.values()):
            if entry[1] in seen:
                continue
            selected.append(entry)
            seen.add(entry[1])
            if len(selected) == self.limit:
                break
        selected.sort(key=lambda entry: entry[0])
        return [{"line_number": line_number, "text": text} for line_number, text in selected]


def _read_output(stream: object, output_queue: queue.Queue[bytes | None]) -> None:
    try:
        while True:
            reader = getattr(stream, "read1", stream.read)  # type: ignore[union-attr]
            chunk = reader(CHUNK_SIZE)
            if not chunk:
                break
            output_queue.put(chunk)
    finally:
        output_queue.put(None)


def run_command(
    command: list[str],
    log_path: Path,
    idle_seconds: float,
    heartbeat_seconds: float,
    summary_lines: int,
) -> tuple[int, dict[str, object]]:
    start = time.monotonic()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=False,
        bufsize=0,
        shell=False,
    )
    assert process.stdout is not None
    output_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=QUEUE_CHUNKS)
    reader = threading.Thread(target=_read_output, args=(process.stdout, output_queue), daemon=True)
    reader.start()

    collector = BoundedEvidenceCollector(summary_lines)
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    idle_observed = False
    idle_reported = False
    last_output = start
    next_heartbeat = start + heartbeat_seconds if heartbeat_seconds > 0 else float("inf")
    reader_done = False

    with log_path.open("wb") as log_file:
        while not reader_done:
            now = time.monotonic()
            deadlines = [now + 0.1, next_heartbeat]
            if idle_seconds > 0 and not idle_reported:
                deadlines.append(last_output + idle_seconds)
            timeout = max(0.0, min(deadlines) - now)
            try:
                item = output_queue.get(timeout=timeout)
            except queue.Empty:
                item = b""

            if item is None:
                reader_done = True
            elif item:
                log_file.write(item)
                log_file.flush()
                text = decoder.decode(item)
                sys.stdout.write(text)
                sys.stdout.flush()
                collector.feed(text)
                last_output = time.monotonic()
                idle_reported = False

            now = time.monotonic()
            if idle_seconds > 0 and not idle_reported and now - last_output >= idle_seconds:
                idle_observed = True
                idle_reported = True
                print(f"[task-watch] idle for {now - last_output:.2f}s; child continues", file=sys.stderr, flush=True)
            if heartbeat_seconds > 0 and now >= next_heartbeat:
                state = "idle" if idle_reported else "running"
                print(f"[task-watch] heartbeat: {state}", file=sys.stderr, flush=True)
                while next_heartbeat <= now:
                    next_heartbeat += heartbeat_seconds

    final_text = decoder.decode(b"", final=True)
    if final_text:
        sys.stdout.write(final_text)
        sys.stdout.flush()
        collector.feed(final_text)
    exit_code = process.wait()
    reader.join(timeout=1)
    duration = time.monotonic() - start
    summary: dict[str, object] = {
        "command": command,
        "duration_seconds": round(duration, 6),
        "evidence": collector.finish(),
        "exit_code": exit_code,
        "idle_observed": idle_observed,
        "log_path": str(log_path.resolve()),
    }
    return exit_code, summary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=Path("task-watch.log"))
    parser.add_argument("--idle-seconds", type=float, default=60.0)
    parser.add_argument("--heartbeat-seconds", type=float, default=30.0)
    parser.add_argument("--summary-lines", type=int, default=20)
    parser.add_argument("--json-summary", type=Path)
    arguments = list(sys.argv[1:] if argv is None else argv)
    separator = arguments.index("--") if "--" in arguments else None
    option_arguments = arguments if separator is None else arguments[:separator]
    if "-h" in option_arguments or "--help" in option_arguments:
        parser.parse_args(option_arguments)
    if separator is None:
        parser.error("a literal -- separator is required before the child command")
    args = parser.parse_args(option_arguments)
    args.command = arguments[separator + 1:]
    if not args.command:
        parser.error("a command is required after --")
    if args.idle_seconds < 0 or args.heartbeat_seconds < 0 or args.summary_lines < 0:
        parser.error("timing and summary values must be non-negative")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    exit_code, summary = run_command(
        args.command,
        args.log,
        args.idle_seconds,
        args.heartbeat_seconds,
        args.summary_lines,
    )
    if args.json_summary is not None:
        args.json_summary.parent.mkdir(parents=True, exist_ok=True)
        args.json_summary.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    if exit_code < 0 and os.name == "posix":
        signal_number = -exit_code
        try:
            signal.signal(signal_number, signal.SIG_DFL)
        except (OSError, ValueError):
            pass
        os.kill(os.getpid(), signal_number)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
