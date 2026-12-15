#!/usr/bin/env python3
"""Read, validate, and update a project's .release-bento.json profile.

Commands:
  check   <profile>
  init    <profile> --from-brand brand.json
  brand   <profile> --version V --channel C --out brand.json [--assets assets]
  assets  <profile> --release-dir DIR
  avoid   <profile>
  record  <profile> --version V --template T --tiles tiles.json [--outputs a,b]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from .bentokit_env import locate
except ImportError:  # Running this file directly from the command line.
    from bentokit_env import locate

PROFILE_NAME = ".release-bento.json"
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
LANGUAGE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
REQUIRED_COLORS = (
    "primary",
    "secondary",
    "accent",
    "accent_gradient",
    "field",
    "surface_light",
    "surface_dark",
    "ink_light",
    "ink_dark",
)
BRAND_FIELDS = (
    "name",
    "hero_word",
    "tagline",
    "colors",
    "typography",
    "proper_nouns",
)


class ProfileError(ValueError):
    """A profile or input asset could not be read or used."""


def load(path: str | Path) -> dict[str, Any]:
    """Read one JSON object, with actionable errors for common file problems."""
    file_path = Path(path).expanduser()
    try:
        value = json.loads(file_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ProfileError(f"cannot read {file_path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ProfileError(f"invalid JSON in {file_path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ProfileError(f"{file_path} must contain a JSON object")
    return value


def save(path: str | Path, data: dict[str, Any]) -> None:
    file_path = Path(path).expanduser()
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_color(value: Any, field: str, problems: list[str]) -> None:
    values = value if isinstance(value, list) else [value]
    if not values:
        problems.append(f"{field} must contain at least one #RRGGBB color")
        return
    for index, color in enumerate(values):
        suffix = f"[{index}]" if isinstance(value, list) else ""
        if not isinstance(color, str) or not HEX.fullmatch(color):
            problems.append(f"{field}{suffix} must be #RRGGBB: {color!r}")


def _profile_path(base_dir: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else base_dir / path


def _check_release(value: Any, index: int, problems: list[str]) -> None:
    prefix = f"releases[{index}]"
    if not isinstance(value, dict):
        problems.append(f"{prefix} must be an object")
        return
    for key in ("version", "template"):
        if not _nonempty_string(value.get(key)):
            problems.append(f"{prefix}.{key} is missing")
    date = value.get("date")
    if date is not None:
        if not isinstance(date, str):
            problems.append(f"{prefix}.date must be an ISO date string")
        else:
            try:
                dt.date.fromisoformat(date)
            except ValueError:
                problems.append(f"{prefix}.date must be an ISO date string")
    for key in ("template_file", "image"):
        if key in value and value[key] is not None and not isinstance(value[key], str):
            problems.append(f"{prefix}.{key} must be a string or null")
    for key in ("outputs", "tiles"):
        if key not in value:
            continue
        entries = value[key]
        if not isinstance(entries, list) or any(
            not isinstance(entry, str if key == "outputs" else dict) for entry in entries
        ):
            kind = "strings" if key == "outputs" else "objects"
            problems.append(f"{prefix}.{key} must be a list of {kind}")
            continue
        if key == "tiles":
            for tile_index, tile in enumerate(entries):
                for tile_key in ("id", "label", "kind"):
                    if tile_key in tile and not isinstance(tile[tile_key], str):
                        problems.append(f"{prefix}.tiles[{tile_index}].{tile_key} must be a string")


def check(profile: dict[str, Any], profile_path: str | Path | None = None) -> list[str]:
    """Return all profile problems; malformed nested values never raise."""
    problems: list[str] = []
    if type(profile.get("version")) is not int or profile.get("version") != 1:
        problems.append("version must be 1")

    base_dir = Path(profile_path).expanduser().resolve().parent if profile_path else Path.cwd()

    brand = profile.get("brand")
    if not isinstance(brand, dict):
        problems.append("brand must be an object")
    else:
        for key in ("name", "hero_word", "tagline"):
            if not _nonempty_string(brand.get(key)):
                problems.append(f"brand.{key} is missing")
        colors = brand.get("colors")
        if not isinstance(colors, dict):
            problems.append("brand.colors must be an object")
        else:
            for key in REQUIRED_COLORS:
                if key not in colors:
                    problems.append(f"brand.colors.{key} is missing")
                elif (key == "accent_gradient") != isinstance(colors[key], list):
                    expected = "a list" if key == "accent_gradient" else "a single color"
                    problems.append(f"brand.colors.{key} must be {expected}")
            for key, value in colors.items():
                _check_color(value, f"brand.colors.{key}", problems)
        typography = brand.get("typography")
        if not isinstance(typography, dict):
            problems.append("brand.typography must be an object")
        else:
            for key in ("display", "label_weight", "hero_weight"):
                if not _nonempty_string(typography.get(key)):
                    problems.append(f"brand.typography.{key} is missing")
        proper_nouns = brand.get("proper_nouns")
        if not isinstance(proper_nouns, list) or any(
            not _nonempty_string(item) for item in proper_nouns
        ):
            problems.append("brand.proper_nouns must be a list of non-empty strings")

    hero = profile.get("hero")
    if not isinstance(hero, dict):
        problems.append("hero must be an object")
    else:
        backdrop = hero.get("backdrop")
        if not isinstance(backdrop, list) or any(not _nonempty_string(arg) for arg in backdrop):
            problems.append("hero.backdrop must be a list of command arguments")
        wallpaper = hero.get("wallpaper")
        if wallpaper is not None and not _nonempty_string(wallpaper):
            problems.append("hero.wallpaper must be a path string or null")
        elif isinstance(wallpaper, str) and not _profile_path(base_dir, wallpaper).is_file():
            problems.append(f"hero.wallpaper does not exist: {wallpaper}")
        if wallpaper is None and isinstance(backdrop, list) and not backdrop:
            problems.append("hero needs a wallpaper or at least one backdrop argument")
        if not _nonempty_string(hero.get("recipe")):
            problems.append("hero.recipe is missing")
        focus_y = hero.get("focus_y")
        if (
            isinstance(focus_y, bool)
            or not isinstance(focus_y, (int, float))
            or not math.isfinite(focus_y)
            or not 0 <= focus_y <= 1
        ):
            problems.append("hero.focus_y must be a number from 0 to 1")

    app_icon = profile.get("app_icon")
    if not isinstance(app_icon, dict):
        problems.append("app_icon must be an object")
    else:
        source = app_icon.get("source")
        if not _nonempty_string(source):
            problems.append("app_icon.source is missing")
        elif not _profile_path(base_dir, source).exists():
            problems.append(f"app_icon.source does not exist: {source}")

    labels = profile.get("labels")
    if not isinstance(labels, dict):
        problems.append("labels must be an object")
    elif not isinstance(labels.get("language"), str) or not LANGUAGE.fullmatch(labels["language"]):
        problems.append("labels.language must be a language tag such as 'en' or 'ja'")

    paths = profile.get("paths")
    if not isinstance(paths, dict):
        problems.append("paths must be an object")
    else:
        for key in ("work_dir", "parts_dir"):
            if not _nonempty_string(paths.get(key)):
                problems.append(f"paths.{key} is missing")
        bentokit = paths.get("bentokit")
        if bentokit is not None and not _nonempty_string(bentokit):
            problems.append("paths.bentokit must be a path string or null")

    icons = profile.get("icons")
    if not isinstance(icons, dict):
        problems.append("icons must be an object")
    else:
        palette = icons.get("palette")
        if not isinstance(palette, list) or not palette:
            problems.append("icons.palette must be a non-empty list of #RRGGBB colors")
        else:
            for index, color in enumerate(palette):
                if not isinstance(color, str) or not HEX.fullmatch(color):
                    problems.append(f"icons.palette[{index}] must be #RRGGBB: {color!r}")
        if not _nonempty_string(icons.get("weight")):
            problems.append("icons.weight is missing")
        size = icons.get("size")
        if type(size) is not int or size <= 0:
            problems.append("icons.size must be a positive integer")

    capture = profile.get("capture")
    if capture is not None:
        if not isinstance(capture, dict):
            problems.append("capture must be an object or null")
        else:
            for key in ("command", "list", "notes"):
                if not isinstance(capture.get(key), str):
                    problems.append(f"capture.{key} must be a string")
            for key in ("command", "list"):
                if isinstance(capture.get(key), str) and not capture[key].strip():
                    problems.append(f"capture.{key} is missing")

    releases = profile.get("releases")
    if not isinstance(releases, list):
        problems.append("releases must be a list")
    else:
        for index, release in enumerate(releases):
            _check_release(release, index, problems)
    return problems


def brand_json(
    profile: dict[str, Any], version: str, channel: str, assets: str = "assets"
) -> dict[str, Any]:
    """Build the brand.json accepted by BentoKit's render_bento.py."""
    brand = {key: profile["brand"][key] for key in BRAND_FIELDS}
    hero = profile["hero"]
    asset_paths: dict[str, Any] = {
        "icon": f"{assets.rstrip('/')}/app-icon.png",
        "hero_wallpaper": f"{assets.rstrip('/')}/hero-wall.png",
        "hero_focus_y": hero["focus_y"],
        "hero_recipe": hero["recipe"],
    }
    brand["version"] = version
    brand["channel"] = channel
    brand["assets"] = asset_paths
    return brand


def used_templates(profile: dict[str, Any]) -> list[str]:
    """Return prior template names in release order without duplicates."""
    seen: list[str] = []
    releases = profile.get("releases", [])
    if not isinstance(releases, list):
        return seen
    for release in releases:
        if not isinstance(release, dict):
            continue
        name = release.get("template")
        if _nonempty_string(name) and name not in seen:
            seen.append(name)
    return seen


def record(
    profile: dict[str, Any],
    version: str,
    template: str,
    tiles: list[dict[str, Any]],
    template_file: str | None = None,
    image: str | None = None,
    outputs: list[str] | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Append or replace a release entry, omitting its hero tile."""
    entry: dict[str, Any] = {
        "version": version,
        "date": (today or dt.date.today()).isoformat(),
        "template": template,
        "tiles": [
            {key: tile[key] for key in ("id", "label", "kind") if key in tile}
            for tile in tiles
            if tile.get("kind") != "hero"
        ],
    }
    if template_file:
        entry["template_file"] = template_file
    if image:
        entry["image"] = image
    if outputs:
        entry["outputs"] = outputs
    releases = profile.get("releases", [])
    if not isinstance(releases, list):
        releases = []
    profile["releases"] = [
        release
        for release in releases
        if not isinstance(release, dict) or release.get("version") != version
    ] + [entry]
    return profile


def skeleton_from_brand(
    brand_data: dict[str, Any], brand_path: str | Path, profile_path: str | Path
) -> dict[str, Any]:
    """Create a schema-v1 profile seeded from BentoKit's brand.json."""
    brand_dir = Path(brand_path).expanduser().resolve().parent
    profile_dir = Path(profile_path).expanduser().resolve().parent

    def profile_relative(value: Any) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None
        source = Path(value).expanduser()
        if not source.is_absolute():
            source = brand_dir / source
        return Path(os.path.relpath(source.resolve(), profile_dir)).as_posix()

    assets = brand_data.get("assets") if isinstance(brand_data.get("assets"), dict) else {}
    colors = brand_data.get("colors") if isinstance(brand_data.get("colors"), dict) else {}
    typography = (
        brand_data.get("typography") if isinstance(brand_data.get("typography"), dict) else {}
    )
    icon_source = profile_relative(assets.get("icon")) or ""
    wallpaper = profile_relative(assets.get("hero_wallpaper"))
    backdrop_defaults = brand_data.get("backdrop_defaults")
    hero_backdrop = ["aurora"]
    if not wallpaper and isinstance(backdrop_defaults, dict):
        style = backdrop_defaults.get("style")
        mood = backdrop_defaults.get("mood")
        if _nonempty_string(style):
            hero_backdrop = ["brand", f"style={style}"]
            if _nonempty_string(mood):
                hero_backdrop.append(f"mood={mood}")
    primary = colors.get("primary") if isinstance(colors.get("primary"), str) else "#2563EB"
    secondary = colors.get("secondary") if isinstance(colors.get("secondary"), str) else "#06B6D4"
    brand: dict[str, Any] = {
        "name": brand_data.get("name") or "",
        "hero_word": brand_data.get("hero_word") or brand_data.get("name") or "",
        "tagline": brand_data.get("tagline") or "",
        "colors": colors,
        "typography": {
            "display": typography.get("display", "SF Pro"),
            "label_weight": typography.get("label_weight", "medium"),
            "hero_weight": typography.get("hero_weight", "semibold"),
        },
        "proper_nouns": brand_data.get("proper_nouns", []),
    }
    return {
        "version": 1,
        "brand": brand,
        "hero": {
            "backdrop": hero_backdrop,
            "wallpaper": wallpaper,
            "recipe": assets.get("hero_recipe") or "glass-milky",
            "focus_y": assets.get("hero_focus_y", 0.55),
        },
        "app_icon": {"source": icon_source},
        "labels": {"language": "en"},
        "paths": {"work_dir": "release-art", "parts_dir": "parts/{locale}", "bentokit": None},
        "capture": None,
        "icons": {"palette": [primary, secondary], "weight": "semibold", "size": 300},
        "releases": [],
    }


def _run_quiet(command: list[str]) -> None:
    try:
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise ProfileError(f"required command not found: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise ProfileError(f"command failed ({exc.returncode}): {command[0]}") from exc


ICON_PAD_FRACTION = 0.04


def pad_transparent(path: Path, fraction: float) -> None:
    """Add a fully transparent border of `fraction` x width on every side, in place.

    macOS icon renditions (sips from .icns, ictool) put the squircle's antialiased edge and
    shadow on the outermost pixels; BentoKit's compose refuses layers whose outer 2 px are not
    transparent. MC-Vector's accepted cards used 40 px on a 1024 px icon (about 4 %).
    """
    from PIL import Image

    if fraction <= 0:
        return
    with Image.open(path) as image:
        image = image.convert("RGBA")
        pad = max(2, round(image.width * fraction))
        padded = Image.new("RGBA", (image.width + 2 * pad, image.height + 2 * pad), (0, 0, 0, 0))
        padded.paste(image, (pad, pad))
    padded.save(path)


def _copy_or_render_icon(
    source: Path, destination: Path, profile: dict[str, Any], profile_path: Path
) -> None:
    if source.is_dir() and source.suffix.lower() == ".icon":
        found = locate(profile_path)
        if not found:
            raise ProfileError("BentoKit not found; run bentokit_env.py setup first")
        width = 512
        command = [
            found["python"],
            str(Path(found["apple_bento"]) / "tools" / "make_icon.py"),
            "render",
            str(source),
            str(destination),
            "--width",
            str(width),
        ]
        _run_quiet(command)
        return
    if source.is_file() and source.suffix.lower() == ".icns":
        sips = shutil.which("sips")
        if not sips:
            raise ProfileError("sips is required to convert .icns app icons to PNG")
        _run_quiet([sips, "-s", "format", "png", str(source), "--out", str(destination)])
        return
    if source.is_file() and source.suffix.lower() == ".png":
        try:
            from PIL import Image

            with Image.open(source) as image:
                image.verify()
        except Exception as exc:
            raise ProfileError(f"app icon is not a readable PNG: {source}") from exc
        shutil.copy2(source, destination)
        return
    raise ProfileError(
        f"app_icon.source must point to a .icon bundle, .icns, or PNG file: {source}"
    )


def write_assets(
    profile: dict[str, Any], profile_path: str | Path, release_dir: str | Path
) -> list[Path]:
    """Create assets/app-icon.png and assets/hero-wall.png for one release."""
    base_dir = Path(profile_path).expanduser().resolve().parent
    target_dir = Path(release_dir).expanduser().resolve() / "assets"
    target_dir.mkdir(parents=True, exist_ok=True)
    icon_source = _profile_path(base_dir, profile["app_icon"]["source"]).resolve()
    icon_target = target_dir / "app-icon.png"
    _copy_or_render_icon(
        icon_source, icon_target, profile, Path(profile_path).expanduser().resolve()
    )
    pad_transparent(icon_target, profile["app_icon"].get("pad_fraction", ICON_PAD_FRACTION))

    hero = profile["hero"]
    wall_target = target_dir / "hero-wall.png"
    if hero["wallpaper"]:
        wallpaper = _profile_path(base_dir, hero["wallpaper"]).resolve()
        if not wallpaper.is_file():
            raise ProfileError(f"hero wallpaper does not exist: {wallpaper}")
        try:
            from PIL import Image

            with Image.open(wallpaper) as image:
                image.verify()
        except Exception as exc:
            raise ProfileError(f"hero wallpaper is not a readable image: {wallpaper}") from exc
        shutil.copy2(wallpaper, wall_target)
    else:
        found = locate(profile_path)
        if not found:
            raise ProfileError("BentoKit not found; run bentokit_env.py setup first")
        backdrop = Path(found["apple_bento"]) / "bin" / "backdrop"
        if not backdrop.is_file():
            compile_sh = Path(found["apple_bento"]) / "tools" / "compile.sh"
            if not compile_sh.is_file():
                raise ProfileError(f"BentoKit backdrop binary is missing: {backdrop}")
            _run_quiet(["bash", str(compile_sh), "backdrop"])
        _run_quiet([str(backdrop), str(wall_target), "1488", "672", *hero["backdrop"]])
    return [icon_target, wall_target]


def _add_profile_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("profile", help="Path to .release-bento.json")


def _profile_problems(profile: dict[str, Any], profile_path: Path) -> list[str]:
    return check(profile, profile_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check_parser = sub.add_parser("check", help="Validate a profile")
    _add_profile_argument(check_parser)

    init_parser = sub.add_parser("init", help="Create a profile skeleton from brand.json")
    _add_profile_argument(init_parser)
    init_parser.add_argument("--from-brand", required=True, help="BentoKit brand.json to seed from")
    init_parser.add_argument("--force", action="store_true", help="Replace an existing profile")

    brand_parser = sub.add_parser("brand", help="Write BentoKit brand.json for a release")
    _add_profile_argument(brand_parser)
    brand_parser.add_argument("--version", required=True)
    brand_parser.add_argument("--channel", default="")
    brand_parser.add_argument("--out", required=True)
    brand_parser.add_argument("--assets", default="assets")

    assets_parser = sub.add_parser("assets", help="Prepare app icon and hero wall assets")
    _add_profile_argument(assets_parser)
    assets_parser.add_argument("--release-dir", required=True)

    avoid_parser = sub.add_parser("avoid", help="Print previously used templates")
    _add_profile_argument(avoid_parser)

    record_parser = sub.add_parser("record", help="Record one completed Bento release")
    _add_profile_argument(record_parser)
    record_parser.add_argument("--version", required=True)
    record_parser.add_argument("--template", required=True)
    record_parser.add_argument("--template-file")
    record_parser.add_argument("--tiles", required=True)
    record_parser.add_argument("--image")
    record_parser.add_argument(
        "--outputs", default="", help="Comma-separated output names or paths"
    )

    args = parser.parse_args(argv)
    profile_path = Path(args.profile).expanduser().resolve()
    try:
        if args.command == "init":
            if profile_path.exists() and not args.force:
                raise ProfileError(
                    f"profile already exists: {profile_path} (pass --force to replace)"
                )
            source_path = Path(args.from_brand).expanduser().resolve()
            data = skeleton_from_brand(load(source_path), source_path, profile_path)
            save(profile_path, data)
            print(f"created {profile_path}")
            return 0

        profile = load(profile_path)
        if args.command == "check":
            problems = _profile_problems(profile, profile_path)
            for problem in problems:
                print(f"problem: {problem}")
            if not problems:
                print("profile ok")
            return 1 if problems else 0

        if args.command == "avoid":
            print(",".join(used_templates(profile)))
            return 0

        if args.command in ("brand", "assets"):
            problems = _profile_problems(profile, profile_path)
            if problems:
                for problem in problems:
                    print(f"problem: {problem}", file=sys.stderr)
                return 1
            if args.command == "brand":
                destination = Path(args.out).expanduser()
                if not destination.is_absolute():
                    destination = Path.cwd() / destination
                save(destination, brand_json(profile, args.version, args.channel, args.assets))
                print(f"wrote {destination}")
            else:
                outputs = write_assets(profile, profile_path, args.release_dir)
                for output in outputs:
                    print(output)
            return 0

        if args.command == "record":
            tiles_path = Path(args.tiles).expanduser()
            if not tiles_path.is_absolute():
                tiles_path = Path.cwd() / tiles_path
            try:
                tiles = json.loads(tiles_path.read_text(encoding="utf-8"))
            except OSError as exc:
                raise ProfileError(f"cannot read {tiles_path}: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise ProfileError(f"invalid JSON in {tiles_path}: {exc}") from exc
            if not isinstance(tiles, list) or any(not isinstance(tile, dict) for tile in tiles):
                raise ProfileError("tiles file must contain a JSON list of objects")
            outputs = [item.strip() for item in args.outputs.split(",") if item.strip()]
            record(
                profile, args.version, args.template, tiles, args.template_file, args.image, outputs
            )
            save(profile_path, profile)
            print(f"recorded {args.version} ({args.template}) in {profile_path}")
            return 0
    except (OSError, ProfileError) as exc:
        print(f"profile: {exc}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
