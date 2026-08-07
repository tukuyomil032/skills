from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def claude_transcript(fixtures_dir: Path) -> str:
    return str(fixtures_dir / "claude_transcript.jsonl")


@pytest.fixture
def codex_rollout(fixtures_dir: Path) -> str:
    return str(fixtures_dir / "codex_rollout.jsonl")
