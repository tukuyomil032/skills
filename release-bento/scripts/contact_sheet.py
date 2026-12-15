"""Build numbered image and SF Symbol contact sheets."""

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

try:
    from . import bentokit_env
except ImportError:
    import bentokit_env


def font(size):
    """Use a scalable bundled Pillow font where available."""
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default(size=size)


def build_sheet(paths, out, cols=3, cell=480, captions=None):
    """Write a checkerboard sheet and its stable one-based path index."""
    if not paths:
        raise ValueError("No accepted images")
    if cols < 1 or cell < 80:
        raise ValueError("cols must be positive and cell must be at least 80")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cols = min(cols, len(paths))
    rows = math.ceil(len(paths) / cols)
    sheet = Image.new("RGB", (cols * cell, rows * cell), "white")
    draw = ImageDraw.Draw(sheet)
    mapping = {}
    for index, path in enumerate(paths):
        path = Path(path)
        x, y = index % cols * cell, index // cols * cell
        available = cell - 76
        for cy in range(0, available, 16):
            for cx in range(0, cell, 16):
                color = "#eeeeee" if (cx // 16 + cy // 16) % 2 else "#dddddd"
                draw.rectangle(
                    (
                        x + cx,
                        y + cy,
                        x + min(cx + 15, cell - 1),
                        y + min(cy + 15, available - 1),
                    ),
                    fill=color,
                )
        with Image.open(path) as source:
            image = source.convert("RGBA")
            dimensions = image.size
            image.thumbnail((cell - 24, available - 24))
            sheet.paste(
                image,
                (x + (cell - image.width) // 2, y + (available - image.height) // 2),
                image,
            )
        draw.rectangle((x + 4, y + 4, x + 66, y + 53), fill="white")
        draw.text((x + 10, y + 5), str(index + 1), fill="black", font=font(38))
        caption = captions[index] if captions else path.name
        draw.text((x + 10, y + available + 6), caption, fill="black", font=font(16))
        draw.text(
            (x + 10, y + available + 32),
            f"{dimensions[0]}x{dimensions[1]}",
            fill="black",
            font=font(16),
        )
        mapping[str(index + 1)] = str(path.resolve())
    sheet.save(out)
    out.with_suffix(".json").write_text(json.dumps(mapping, indent=2) + "\n")
    return mapping


def collect_images(inputs):
    paths = []
    for value in inputs:
        path = Path(value)
        candidates = sorted(path.iterdir()) if path.is_dir() else [path]
        for candidate in candidates:
            if candidate.is_file() and candidate.suffix.lower() in {
                ".png",
                ".jpg",
                ".jpeg",
                ".webp",
                ".tif",
                ".tiff",
                ".gif",
            }:
                paths.append(candidate)
    return paths


def render_symbols(names, out, palette, weight="semibold", size=300):
    if size < 1:
        raise ValueError("size must be positive")
    if not all(re.fullmatch(r"#[0-9a-fA-F]{6}", color) for color in palette.split(",")):
        raise ValueError("palette must contain comma-separated #RRGGBB colors")
    environment = bentokit_env.locate()
    if environment is None:
        raise ValueError("BentoKit not found; run bentokit_env.py setup or set BENTOKIT_ROOT")
    directory = Path(out).with_suffix("")
    directory.mkdir(parents=True, exist_ok=True)
    paths, captions = [], []
    for name in names:
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or name in {".", ".."}:
            print(f"Rejected symbol: {name}", file=sys.stderr)
            continue
        path = directory / f"{name}.png"
        result = subprocess.run(
            [
                str(Path(environment["apple_bento"]) / "bin/symbol"),
                str(path),
                name,
                str(size),
                weight,
                palette,
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode or not path.is_file():
            print(f"Rejected symbol: {name}", file=sys.stderr)
            continue
        paths.append(path)
        captions.append(name)
    return paths, captions


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    images = commands.add_parser("images")
    images.add_argument("paths", nargs="+")
    symbols = commands.add_parser("symbols")
    symbols.add_argument("names", nargs="+")
    symbols.add_argument("--palette", required=True)
    symbols.add_argument(
        "--weight",
        default="semibold",
        choices=["regular", "medium", "semibold", "bold"],
    )
    symbols.add_argument("--size", type=int, default=300)
    for command in (images, symbols):
        command.add_argument("--out", required=True)
        command.add_argument("--cols", type=int, default=3)
        command.add_argument("--cell", type=int, default=480)
    args = parser.parse_args(argv)
    try:
        if args.command == "images":
            paths, captions = collect_images(args.paths), None
        else:
            paths, captions = render_symbols(
                args.names, args.out, args.palette, args.weight, args.size
            )
        build_sheet(paths, args.out, args.cols, args.cell, captions)
    except (ValueError, OSError) as error:
        parser.exit(1, f"contact_sheet: {error}\n")


if __name__ == "__main__":
    main()
