"""Host-specific transcript parsers.

Every parser module exposes the same three functions so that
``process_transcript.py`` can swap them by ``--host``:

- ``read_transcript(path) -> list[dict]``
- ``extract_messages(entries) -> list[dict]``
- ``extract_file_changes(messages) -> list[str]``

``extract_messages`` returns the host-agnostic intermediate shape consumed by
:mod:`cctrace_core.decisions`: conversational turns as
``{"role": "user"|"assistant", "content": str}`` and tool invocations as
``{"role": "tool_use", "name": str, "input": dict}``.
"""
