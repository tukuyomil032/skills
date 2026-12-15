"""Find natural screenshot gaps and crop complete sections with clean alpha edges."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def uniform_lines(image, axis=1, tolerance=3):
    """Ignore hidden RGB and identify nearly uniform visible scanlines."""
    rgba = np.asarray(image.convert("RGBA"), dtype=float)
    # Composite onto white so invisible RGB cannot create false structure.
    alpha = rgba[:, :, 3:4] / 255
    rgb = rgba[:, :, :3] * alpha + 255 * (1 - alpha)
    return np.max(np.std(rgb, axis=axis), axis=1) <= tolerance


def find_cuts(image, min_gap=6):
    """Return numbered boundaries, including both image edges."""
    if min_gap < 1:
        raise ValueError("min-gap must be positive")
    uniform = uniform_lines(image)
    cuts = [0]
    start = None
    for y, is_gap in enumerate([*uniform, False]):
        if is_gap and start is None:
            start = y
        elif not is_gap and start is not None:
            if y - start >= min_gap and start > 0 and y < image.height:
                cuts.append((start + y) // 2)
            start = None
    cuts.append(image.height)
    return cuts


def preview(image, cuts, out):
    canvas = image.convert("RGBA")
    draw = ImageDraw.Draw(canvas)
    for number, y in enumerate(cuts):
        y = min(y, image.height - 1)
        draw.line((0, y, image.width - 1, y), fill="red", width=2)
        draw.text(
            (4, max(0, min(y + 2, image.height - 12))),
            str(number),
            fill="red",
            stroke_width=1,
            stroke_fill="white",
        )
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)


def cut(image, first, last, pad=8, min_gap=6):
    if pad < 0:
        raise ValueError("pad must be nonnegative")
    cuts = find_cuts(image, min_gap)
    if not 0 <= first < last < len(cuts):
        raise ValueError(f"Expected 0 <= from < to <= {len(cuts) - 1}")
    part = image.convert("RGBA").crop((0, cuts[first], image.width, cuts[last]))
    uniform = uniform_lines(part, axis=0)
    content = np.flatnonzero(~uniform)
    if content.size:
        part = part.crop((int(content[0]), 0, int(content[-1]) + 1, part.height))
    result = Image.new("RGBA", (part.width + pad * 2, part.height + pad * 2))
    result.paste(part, (pad, pad))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("find")
    scan.add_argument("image")
    scan.add_argument("--min-gap", type=int, default=6)
    scan.add_argument("--preview", required=True)
    crop = commands.add_parser("cut")
    crop.add_argument("image")
    crop.add_argument("--from", dest="first", type=int, required=True)
    crop.add_argument("--to", dest="last", type=int, required=True)
    crop.add_argument("--out", required=True)
    crop.add_argument("--pad", type=int, default=8)
    crop.add_argument("--min-gap", type=int, default=6)
    args = parser.parse_args(argv)
    try:
        with Image.open(args.image) as image:
            if args.command == "find":
                cuts = find_cuts(image, args.min_gap)
                print(json.dumps({str(number): y for number, y in enumerate(cuts)}))
                preview(image, cuts, args.preview)
            else:
                result = cut(image, args.first, args.last, args.pad, args.min_gap)
                Path(args.out).parent.mkdir(parents=True, exist_ok=True)
                result.save(args.out)
    except (ValueError, OSError) as error:
        parser.exit(1, f"crop_sections: {error}\n")


if __name__ == "__main__":
    main()
