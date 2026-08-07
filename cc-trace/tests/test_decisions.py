import pytest

from cctrace_core.decisions import extract_key_segments, has_todo, is_decision_related


@pytest.mark.parametrize(
    "text",
    [
        "Rust を採用しました",
        "案B で行くことにした",
        "この案は却下した",
        "なぜなら、権限がないため着手できない",
        "we went with SQLite instead of Postgres",
        "there is a trade-off here",
    ],
)
def test_is_decision_related_matches(text):
    assert is_decision_related(text)


@pytest.mark.parametrize(
    "text",
    [
        "おはようございます",
        "テストが緑になりました",
        "the build finished",
    ],
)
def test_is_decision_related_ignores_neutral_text(text):
    assert not is_decision_related(text)


@pytest.mark.parametrize(
    "text",
    [
        "TODO: あとで直す",
        "FIXME",
        "Phase 2 で対応する",
        "次のフェーズに繰り越し",
        "既知の制限として残す",
        "this is a known issue",
    ],
)
def test_has_todo_matches(text):
    assert has_todo(text)


def test_has_todo_ignores_neutral_text():
    assert not has_todo("すべて完了しました")


def test_extract_key_segments_filters_and_prefixes():
    messages = [
        {"role": "user", "content": "Rust を採用しました"},
        {"role": "assistant", "content": "ただの相槌"},
        {"role": "tool_use", "name": "Write", "input": {}},
        {"role": "assistant", "content": "TODO: 次のフェーズで対応"},
    ]
    result = extract_key_segments(messages)
    assert result == "[User]: Rust を採用しました\n\n[Assistant]: TODO: 次のフェーズで対応"


def test_extract_key_segments_truncates_long_messages_to_800_chars():
    long_text = "を採用しました" + ("あ" * 2000)
    result = extract_key_segments([{"role": "user", "content": long_text}])
    assert len(result) == len("[User]: ") + 800


def test_extract_key_segments_stops_at_max_chars():
    messages = [{"role": "user", "content": "を採用しました" + ("あ" * 700)} for _ in range(20)]
    # the loop breaks once the accumulated length passes max_chars, so the
    # result stays within one message of the budget rather than growing forever
    result = extract_key_segments(messages, max_chars=1000)
    assert result.count("[User]:") == 2


def test_extract_key_segments_role_human_is_treated_as_user():
    result = extract_key_segments([{"role": "human", "content": "を採用しました"}])
    assert result.startswith("[User]:")
