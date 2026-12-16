"""Fit photo-led layouts to BentoKit's 20 by 12 module grid."""

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw


def dimensions(node, base):
    if node.get("image"):
        with Image.open(base / node["image"]) as image:
            return image.size
    if "aspect" in node:
        aspect = float(node["aspect"])
        if not math.isfinite(aspect) or aspect <= 0:
            raise ValueError("aspect must be positive and finite")
        return (None, aspect)
    return None


def geometry(node, cols, rows, margin, base):
    width, height = 190 * cols - 32, 176 * rows - 32
    band = 150 if node.get("label", "none") == "bottom" else 0
    cw, ch = width * (1 - 2 * margin), height * (1 - 2 * margin) - band
    if ch <= 0:
        raise ValueError("label band leaves no content height")
    size = dimensions(node, base)
    if size is None:
        return {"slot": [width, height], "photo": None, "scale": None, "fill": None}
    native, second = size
    scale_limit = float(node.get("scale", 1))
    if not math.isfinite(scale_limit) or scale_limit <= 0:
        raise ValueError("scale must be positive and finite")
    if native is None:
        pw, ph = cw, cw / second
        ratio = min(1, ch / ph)
        pw, ph = pw * ratio, ph * ratio
        scale = None
    else:
        scale = min(cw / native, ch / second, 1 / scale_limit, 1)
        pw, ph = native * scale, second * scale
    return {
        "slot": [width, height],
        "photo": [pw, ph],
        "scale": scale,
        "fill": pw * ph / (cw * ch) * 100,
    }


def wanted(node, cols, margin, base):
    size = dimensions(node, base)
    if size is None:
        if "rows" not in node:
            raise ValueError(f"tile {node.get('id')} needs image, aspect, or rows")
        return 176 * node["rows"] - 32
    width = (190 * cols - 32) * (1 - 2 * margin)
    native, second = size
    if native is None:
        photo_height = width / second
    else:
        limit = float(node.get("scale", 1))
        if limit <= 0 or not math.isfinite(limit):
            raise ValueError("scale must be positive and finite")
        photo_height = second * min(width / native, 1 / limit, 1)
    return (photo_height + (150 if node.get("label") == "bottom" else 0)) / (1 - 2 * margin)


def slot(node, c0, c1, r0, r1):
    hero = node.get("hero", False)
    cols, rows = c1 - c0, r1 - r0
    size = (
        "hero"
        if hero
        else "small"
        if rows <= 2 and cols <= 4
        else "wide-short"
        if rows <= 2
        else "tall"
        if rows > cols
        else "full-wide"
        if cols >= 6
        else "medium"
    )
    return {
        "id": "hero" if hero else node["id"],
        "col": [c0, c1],
        "row": [r0, r1],
        "size_class": size,
        "span": f"{cols}x{rows}",
        "kinds": ["hero" if hero else node["kind"]],
        "apple": {
            "bg": "colour" if hero else "white",
            "label": node.get("label", "none"),
            "shows": "",
        },
    }


def fit_stack(nodes, c0, c1, r0, r1, margin, base):
    """Minimize summed normalized height error, including nested split costs."""
    cache = {}

    def fit_node(node, start, count):
        if "split" in node:
            children = node["split"]
            if sum(child["cols"] for child in children) != c1 - c0:
                raise ValueError("split widths must equal their parent width")
            total, slots = 0, []
            col = c0
            for child in children:
                cost, fitted = fit_stack(
                    child["stack"],
                    col,
                    col + child["cols"],
                    start,
                    start + count,
                    margin,
                    base,
                )
                total += cost
                slots.extend(fitted)
                col += child["cols"]
            return total, slots
        fixed = node.get("rows")
        if fixed is not None and (type(fixed) is not int or fixed <= 0):
            raise ValueError("fixed rows must be a positive integer")
        if (fixed is not None and count != fixed) or (
            fixed is None and count < node.get("min_rows", 2)
        ):
            raise ValueError("row constraints do not fit")
        target = wanted(node, c1 - c0, margin, base)
        actual = 176 * count - 32
        cost = ((actual - target) / target) ** 2 * (1.5 if actual < target else 1)
        return cost, [slot(node, c0, c1, start, start + count)]

    def solve(index, start):
        key = index, start
        if key in cache:
            return cache[key]
        if index == len(nodes):
            return (0, []) if start == r1 else (math.inf, [])
        best = (math.inf, [])
        for count in range(1, r1 - start + 1):
            try:
                cost, slots = fit_node(nodes[index], start, count)
            except ValueError:
                continue
            tail, rest = solve(index + 1, start + count)
            if cost + tail < best[0]:
                best = cost + tail, slots + rest
        cache[key] = best
        return best

    result = solve(0, r0)
    if not math.isfinite(result[0]):
        raise ValueError(f"cannot fit stack in columns {c0}:{c1}, rows {r0}:{r1}")
    return result


def validate(slots):
    cells = set()
    ids = set()
    for item in slots:
        if item["id"] in ids:
            raise ValueError(f"duplicate tile id: {item['id']}")
        ids.add(item["id"])
        c0, c1 = item["col"]
        r0, r1 = item["row"]
        if not all(type(v) is int for v in (c0, c1, r0, r1)) or not (
            0 <= c0 < c1 <= 20 and 0 <= r0 < r1 <= 12
        ):
            raise ValueError(f"invalid grid bounds: {item['id']}")
        for col in range(c0, c1):
            for row in range(r0, r1):
                if (col, row) in cells:
                    raise ValueError(f"overlap at column {col}, row {row}")
                cells.add((col, row))
    if len(cells) != 240:
        raise ValueError(f"grid has holes: {240 - len(cells)} uncovered cells")


def build(spec, base=Path(".")):
    for node in tile_nodes(spec).values():
        if not isinstance(node.get("id"), str) or not node["id"]:
            raise ValueError("tile id must be a nonempty string")
        if not isinstance(node.get("kind"), str) or not node["kind"]:
            raise ValueError("tile kind must be a nonempty string")
        minimum = node.get("min_rows", 2)
        if type(minimum) is not int or minimum <= 0:
            raise ValueError("min_rows must be a positive integer")
    margin = float(spec.get("margin", 0.07))
    if not math.isfinite(margin) or not 0 <= margin < 0.5:
        raise ValueError("margin must be between 0 and 0.5")
    slots = []
    for column in spec["columns"]:
        c0, c1 = column["col"]
        stack = column["stack"]
        heroes = [i for i, node in enumerate(stack) if node.get("hero")]
        if heroes:
            if len(heroes) != 1 or column["col"] != spec["hero"]["col"]:
                raise ValueError("hero must occur once in its matching column")
            index = heroes[0]
            r0, r1 = spec["hero"]["row"]
            slots.extend(fit_stack(stack[:index], c0, c1, 0, r0, margin, base)[1])
            slots.append(slot({"hero": True}, c0, c1, r0, r1))
            slots.extend(fit_stack(stack[index + 1 :], c0, c1, r1, 12, margin, base)[1])
        else:
            slots.extend(fit_stack(stack, c0, c1, 0, 12, margin, base)[1])
    validate(slots)
    return {
        "name": spec["name"],
        "type": "bento",
        "_about": "Photo-fitted 20x12 module layout.",
        "slots": slots,
    }


def tile_nodes(spec):
    result = {}

    def visit(nodes):
        for node in nodes:
            if "split" in node:
                for child in node["split"]:
                    visit(child["stack"])
            elif not node.get("hero"):
                result[node["id"]] = node

    for column in spec["columns"]:
        visit(column["stack"])
    return result


def measurements(spec, template, base):
    nodes = tile_nodes(spec)
    return {
        s["id"]: geometry(
            nodes[s["id"]],
            s["col"][1] - s["col"][0],
            s["row"][1] - s["row"][0],
            spec.get("margin", 0.07),
            base,
        )
        for s in template["slots"]
        if s["id"] != "hero"
    }


# Icon and lockup tiles have no UI text and are meant to sit small in their tile.
TEXTLESS_KINDS = {"icon", "icon-beside", "icon-row", "icon-grid", "version-lockup"}


def report(spec, template, base):
    nodes = tile_nodes(spec)
    print("tile                 slot px        photo px       scale   fill   warnings")
    for name, item in measurements(spec, template, base).items():
        photo, scale, fill = item["photo"], item["scale"], item["fill"]
        warnings = []
        if nodes[name].get("kind") in TEXTLESS_KINDS:
            pass
        elif fill is not None and fill < 70:
            warnings.append("fill < 70%: too much empty space")
        if nodes[name].get("kind") not in TEXTLESS_KINDS and scale is not None and scale < 0.75:
            warnings.append("scale < 0.75: text may get too small")
        photo_text = "-" if photo is None else f"{photo[0]:.1f}x{photo[1]:.1f}"
        scale_text = "-" if scale is None else f"{scale:.3f}"
        fill_text = "-" if fill is None else f"{fill:.1f}%"
        print(
            f"{name:20} {item['slot'][0]}x{item['slot'][1]:<8} {photo_text:15} {scale_text:7} {fill_text:6} {'; '.join(warnings)}"
        )


def preview(spec, template, base, out, *, labels=True):
    canvas = Image.new("RGB", (1920, 1080), "#E9E9E9")
    draw = ImageDraw.Draw(canvas)
    nodes = tile_nodes(spec)
    for s in template["slots"]:
        c0, c1 = s["col"]
        r0, r1 = s["row"]
        x, y = (36 + c0 * 190) / 2, (40 + r0 * 176) / 2
        w, h = (190 * (c1 - c0) - 32) / 2, (176 * (r1 - r0) - 32) / 2
        draw.rounded_rectangle((x, y, x + w, y + h), radius=36, fill="white")
        if s["id"] == "hero":
            gradient = Image.new("RGB", (int(w), int(h)))
            gd = ImageDraw.Draw(gradient)
            for line in range(int(h)):
                gd.line((0, line, w, line), fill=(30, 80 + int(100 * line / h), 230))
            mask = Image.new("L", gradient.size)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=36, fill=255)
            canvas.paste(gradient, (int(x), int(y)), mask)
            if labels:
                draw.text(
                    (x + 30, y + h / 2),
                    spec.get("hero", {}).get("word", "Hero"),
                    fill="white",
                )
        else:
            node = nodes[s["id"]]
            item = geometry(node, c1 - c0, r1 - r0, spec.get("margin", 0.07), base)
            if node.get("image"):
                with Image.open(base / node["image"]) as source:
                    pw, ph = item["photo"]
                    photo = source.convert("RGBA").resize(
                        (max(1, round(pw / 2)), max(1, round(ph / 2))),
                        Image.Resampling.LANCZOS,
                    )
                band = 75 if node.get("label") == "bottom" else 0
                canvas.paste(
                    photo,
                    (
                        round(x + (w - photo.width) / 2),
                        round(y + (h - band - photo.height) / 2),
                    ),
                    photo,
                )
        if labels:
            draw.text((x + 12, y + 10), s["id"], fill="#333333")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--preview", type=Path)
    parser.add_argument(
        "--no-labels",
        action="store_true",
        help="Draw the preview without slot ids or the hero word",
    )
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec.read_text())
        base = args.spec.resolve().parent
        template = build(spec, base)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(template, indent=2) + "\n")
        if args.report:
            report(spec, template, base)
        if args.preview:
            preview(spec, template, base, args.preview, labels=not args.no_labels)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"fit_template: {error}\n")


if __name__ == "__main__":
    main()
