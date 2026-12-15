#!/usr/bin/env python3
"""Locate or prepare a local BentoKit checkout for release-bento."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

BENTOKIT_URL = "https://gitlab.com/droppyformac1/bentokit.git"
CACHE_ROOT = Path.home() / ".cache" / "release-bento"
CACHE_CHECKOUT = CACHE_ROOT / "bentokit"


def _read_profile_bentokit(profile_path: str | Path | None) -> str | None:
    if profile_path is None:
        return None
    path = Path(profile_path).expanduser().resolve()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    paths = data.get("paths")
    if not isinstance(paths, dict):
        return None
    configured = paths.get("bentokit")
    if not isinstance(configured, str) or not configured.strip():
        return None
    candidate = Path(configured).expanduser()
    if not candidate.is_absolute():
        candidate = path.parent / candidate
    return str(candidate.resolve())


def candidate_roots(profile_path: str | Path | None = None) -> list[Path]:
    """Return candidate roots in override, profile, then cache priority order."""
    candidates: list[Path] = []
    env_root = os.environ.get("BENTOKIT_ROOT", "").strip()
    if env_root:
        candidates.append(Path(env_root).expanduser())
    profile_root = _read_profile_bentokit(profile_path)
    if profile_root:
        candidates.append(Path(profile_root))
    candidates.append(CACHE_CHECKOUT)

    unique: list[Path] = []
    seen: set[str] = set()
    for root in candidates:
        resolved = root.resolve()
        key = os.path.normcase(str(resolved))
        if key not in seen:
            seen.add(key)
            unique.append(resolved)
    return unique


def _apple_bento_for(root: Path) -> Path:
    """Accept either the BentoKit checkout root or its apple-bento folder."""
    if (root / "tools" / "render_bento.py").is_file():
        return root
    return root / "apple-bento"


def _python_for(root: Path) -> Path | None:
    sibling_venv = root.parent / f"{root.name}-venv"
    candidates = (
        sibling_venv / "bin" / "python",
        sibling_venv / "bin" / "python3",
        root.parent / "bentokit-venv" / "bin" / "python",
        root / ".venv" / "bin" / "python",
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            # Keep the venv executable path itself; resolving the symlink points
            # at the base interpreter and bypasses the venv site-packages.
            return candidate.absolute()
    return Path(sys.executable).absolute() if sys.executable else None


def inspect_root(root: str | Path) -> dict[str, str] | None:
    """Return BentoKit paths when the candidate contains the expected tools."""
    resolved_root = Path(root).expanduser().resolve()
    apple_bento = _apple_bento_for(resolved_root)
    if not (apple_bento / "tools" / "render_bento.py").is_file():
        return None
    python = _python_for(resolved_root)
    if python is None:
        return None
    return {
        "root": str(resolved_root),
        "apple_bento": str(apple_bento.resolve()),
        "python": str(python),
    }


def locate(profile_path: str | Path | None = ".release-bento.json") -> dict[str, str] | None:
    """Find the first valid BentoKit checkout using configured precedence."""
    for root in candidate_roots(profile_path):
        found = inspect_root(root)
        if found:
            return found
    return None


def _run(command: list[str], *, cwd: Path | None = None) -> None:
    """Run a setup step without letting tool chatter pollute stdout JSON."""
    try:
        subprocess.run(
            command,
            cwd=cwd,
            check=True,
            stdout=sys.stderr,
            stderr=sys.stderr,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"required command not found: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"command failed ({exc.returncode}): {command[0]}") from exc


def setup(directory: str | Path | None = None) -> dict[str, str]:
    """Clone BentoKit if needed, install its isolated Python dependencies, and compile tools."""
    root = Path(directory).expanduser().absolute() if directory else CACHE_CHECKOUT.absolute()
    apple_bento = _apple_bento_for(root)
    checkout_root = root.parent if root.name == "apple-bento" else root
    if not (apple_bento / "tools" / "render_bento.py").is_file():
        checkout_root.parent.mkdir(parents=True, exist_ok=True)
        if checkout_root.exists():
            raise RuntimeError(f"BentoKit path exists but is not a checkout: {checkout_root}")
        _run(["git", "clone", "--depth", "1", BENTOKIT_URL, str(checkout_root)])

    apple_bento = _apple_bento_for(checkout_root)
    if not (apple_bento / "tools" / "render_bento.py").is_file():
        raise RuntimeError(
            f"BentoKit checkout is missing apple-bento/tools/render_bento.py: {checkout_root}"
        )

    venv = checkout_root.parent / f"{checkout_root.name}-venv"
    python = venv / "bin" / "python"
    if not python.is_file():
        _run(["uv", "venv", str(venv)])
    _run(["uv", "pip", "install", "--python", str(python), "Pillow>=10.3.0", "numpy>=1.26.0"])

    bin_dir = apple_bento / "bin"
    missing = [name for name in ("symbol", "backdrop") if not (bin_dir / name).is_file()]
    if missing:
        _run(["bash", str(apple_bento / "tools" / "compile.sh"), *missing], cwd=apple_bento)

    found = inspect_root(checkout_root)
    if found is None:
        raise RuntimeError(f"BentoKit setup did not produce a usable checkout: {checkout_root}")
    return found


def _emit(result: dict[str, Any]) -> None:
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    locate_parser = subparsers.add_parser("locate", help="Find a usable BentoKit checkout")
    locate_parser.add_argument(
        "--profile",
        default=".release-bento.json",
        help="Profile path used to resolve paths.bentokit",
    )
    setup_parser = subparsers.add_parser("setup", help="Clone and prepare BentoKit")
    setup_parser.add_argument(
        "--dir", help="Checkout directory (defaults to the release-bento cache)"
    )
    args = parser.parse_args(argv)

    try:
        if args.command == "locate":
            result = locate(args.profile)
            if result is None:
                print("bentokit_env: BentoKit not found; run setup", file=sys.stderr)
                return 1
        else:
            result = setup(args.dir)
    except (OSError, RuntimeError) as exc:
        print(f"bentokit_env: {exc}", file=sys.stderr)
        return 1

    _emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
