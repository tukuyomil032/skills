"""Shell-command patterns that reveal a file was written.

Shared by the Claude parser (``Bash`` tool) and the Codex parser
(``exec_command`` function call) so the two cannot drift apart.
"""

import re

BASH_FILE_PATTERNS = [
    re.compile(
        r">\s*([^\s|&;]+\.(py|ts|tsx|js|jsx|rs|swift|go|java|kt|md|json|yml|yaml|sh|css|html))"
    ),
    re.compile(r"touch\s+([^\s]+)"),
    re.compile(r"tee\s+(?:-\w+\s+)*([^\s]+)"),
]


def find_written_paths(command: str) -> list[str]:
    """Return paths that ``command`` appears to write, in first-seen order."""
    paths = []
    for pattern in BASH_FILE_PATTERNS:
        for match in pattern.finditer(command):
            paths.append(match.group(1))
    return paths
