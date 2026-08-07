import re
import subprocess

from cctrace_core.prompt import build_prompt, get_git_summary


def test_build_prompt_contains_snapshot_template():
    prompt = build_prompt("[User]: を採用しました", ["src/main.rs"], "", "/tmp/myproj", "full")

    assert "# cctrace: Context Snapshot" in prompt
    assert "## セッション概要" in prompt
    assert "## 意思決定の経緯（Why）" in prompt
    assert "## 変更されたファイル" in prompt
    assert "## 未解決の課題・次のステップ" in prompt
    # the `generated:` line is what session-start.nu parses out of the snapshot
    assert re.search(r"^generated: \d{4}-\d{2}-\d{2} \d{2}:\d{2}$", prompt, re.MULTILINE)
    assert re.search(r"^project: myproj$", prompt, re.MULTILINE)


def test_build_prompt_lists_files_and_caps_at_30():
    files = [f"file{i}.py" for i in range(40)]
    prompt = build_prompt("", files, "", "/tmp/p", "full")
    assert "  - file0.py" in prompt
    assert "  - file29.py" in prompt
    assert "  - file30.py" not in prompt


def test_build_prompt_marks_missing_data():
    prompt = build_prompt("", [], "", "/tmp/p", "full")
    assert "(none detected)" in prompt
    assert "(transcript segments unavailable)" in prompt
    assert "## Git Changes" not in prompt


def test_build_prompt_detail_level_switches_instruction():
    full = build_prompt("", [], "", "/tmp/p", "full")
    minimal = build_prompt("", [], "", "/tmp/p", "minimal")
    assert "Be thorough" in full
    assert "Be concise" in minimal


def test_build_prompt_includes_git_section_when_present():
    prompt = build_prompt("", [], "Recent commits:\nabc123 feat: x", "/tmp/p", "full")
    assert "## Git Changes" in prompt
    assert "abc123 feat: x" in prompt


def test_get_git_summary_reads_repo_log(tmp_path):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "test")
    (tmp_path / "a.txt").write_text("one\n")
    git("add", "a.txt")
    git("commit", "-q", "-m", "feat: add a")

    summary = get_git_summary(str(tmp_path))
    assert "Recent commits:" in summary
    assert "feat: add a" in summary


def test_get_git_summary_is_empty_outside_a_repo(tmp_path):
    assert get_git_summary(str(tmp_path)) == ""
