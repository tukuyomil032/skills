import json
import os
import subprocess
import sys

from scripts import bentokit_env


def make_checkout(root):
    apple_bento = root / "apple-bento"
    (apple_bento / "tools").mkdir(parents=True)
    (apple_bento / "tools" / "render_bento.py").touch()
    (apple_bento / "tools" / "compile.sh").touch()
    (apple_bento / "bin").mkdir()
    return apple_bento


def test_candidate_roots_prefer_environment_then_profile_then_cache(tmp_path, monkeypatch):
    env_root = tmp_path / "from-env"
    profile_root = tmp_path / "from-profile"
    profile = tmp_path / ".release-bento.json"
    profile.write_text(json.dumps({"paths": {"bentokit": "from-profile"}}), encoding="utf-8")
    monkeypatch.setenv("BENTOKIT_ROOT", str(env_root))
    monkeypatch.setattr(bentokit_env, "CACHE_CHECKOUT", tmp_path / "cache" / "bentokit")

    assert bentokit_env.candidate_roots(profile) == [
        env_root,
        profile_root,
        tmp_path / "cache" / "bentokit",
    ]


def test_locate_uses_first_valid_override_and_falls_back_in_order(tmp_path, monkeypatch):
    env_root = tmp_path / "from-env"
    profile_root = tmp_path / "from-profile"
    cache_root = tmp_path / "cache" / "bentokit"
    profile = tmp_path / ".release-bento.json"
    profile.write_text(json.dumps({"paths": {"bentokit": "from-profile"}}), encoding="utf-8")
    for root in (env_root, profile_root, cache_root):
        make_checkout(root)
    monkeypatch.setattr(bentokit_env, "CACHE_CHECKOUT", cache_root)
    monkeypatch.setenv("BENTOKIT_ROOT", str(env_root))

    assert bentokit_env.locate(profile)["root"] == str(env_root)

    monkeypatch.delenv("BENTOKIT_ROOT")
    assert bentokit_env.locate(profile)["root"] == str(profile_root)

    profile.write_text(json.dumps({"paths": {"bentokit": "missing-checkout"}}), encoding="utf-8")
    assert bentokit_env.locate(profile)["root"] == str(cache_root)


def test_locate_preserves_venv_python_symlink(tmp_path):
    root = tmp_path / "bentokit"
    make_checkout(root)
    python = tmp_path / "bentokit-venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)

    result = bentokit_env.inspect_root(root)

    assert result is not None
    assert result["root"] == str(root)
    assert result["apple_bento"] == str(root / "apple-bento")
    assert result["python"] == str(python.absolute())


def test_setup_uses_explicit_dir_and_mocks_clone_venv_install_and_compile(tmp_path, monkeypatch):
    checkout = tmp_path / "custom-kit"
    expected_venv = tmp_path / "custom-kit-venv"
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        if command[:3] == ["git", "clone", "--depth"]:
            make_checkout(checkout)
        elif command[:2] == ["uv", "venv"]:
            python = expected_venv / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            python.chmod(0o755)
        elif command[0] == "bash":
            for name in command[3:]:
                (checkout / "apple-bento" / "bin" / name).touch()
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(bentokit_env.subprocess, "run", run)
    result = bentokit_env.setup(checkout)

    assert result["root"] == str(checkout)
    assert result["apple_bento"] == str(checkout / "apple-bento")
    assert result["python"] == str((expected_venv / "bin" / "python").absolute())
    assert calls[0][0] == ["git", "clone", "--depth", "1", bentokit_env.BENTOKIT_URL, str(checkout)]
    assert [call[0][:2] for call in calls if call[0][0] == "uv"] == [["uv", "venv"], ["uv", "pip"]]
    compile_call = next(call for call in calls if call[0][0] == "bash")
    assert compile_call[0][-2:] == ["symbol", "backdrop"]
    assert all(
        kwargs["stdout"] is sys.stderr and kwargs["stderr"] is sys.stderr for _, kwargs in calls
    )


def test_locate_cli_default_profile_and_json_stdout(tmp_path, monkeypatch, capsys):
    root = tmp_path / "kit"
    make_checkout(root)
    monkeypatch.setenv("BENTOKIT_ROOT", str(root))
    result = bentokit_env.main(["locate"])

    output = capsys.readouterr()
    assert result == 0
    assert json.loads(output.out)["apple_bento"] == str(root / "apple-bento")
    assert output.err == ""


def test_setup_defaults_to_cache_even_when_env_override_exists(tmp_path, monkeypatch):
    cache_root = tmp_path / "cache" / "bentokit"
    env_root = tmp_path / "override"
    monkeypatch.setattr(bentokit_env, "CACHE_CHECKOUT", cache_root)
    monkeypatch.setenv("BENTOKIT_ROOT", str(env_root))
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if command[0] == "git":
            make_checkout(cache_root)
        elif command[:2] == ["uv", "venv"]:
            python = cache_root.parent / "bentokit-venv" / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            python.chmod(0o755)
        elif command[0] == "bash":
            for name in command[3:]:
                (cache_root / "apple-bento" / "bin" / name).touch()
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(bentokit_env.subprocess, "run", run)
    result = bentokit_env.setup()

    assert result["root"] == str(cache_root)
    assert calls[0][-1] == str(cache_root)
    assert os.path.commonpath([str(cache_root), result["root"]]) == str(cache_root)
