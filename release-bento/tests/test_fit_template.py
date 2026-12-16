import json
from pathlib import Path

import pytest
from PIL import Image

from scripts.fit_template import build, fit_stack, geometry, main, report, validate


def tile(name, aspect=1, **kwargs):
    return {"id": name, "kind": "render-float", "aspect": aspect, **kwargs}


def test_dp_known_aspects():
    _, slots = fit_stack([tile("a", 1), tile("b", 2)], 0, 6, 0, 12, 0.07, Path("."))
    assert [s["row"] for s in slots] == [[0, 8], [8, 12]]


def test_split_and_hero():
    spec = {
        "name": "demo",
        "hero": {"col": [6, 14], "row": [4, 8]},
        "columns": [
            {
                "col": [0, 6],
                "stack": [
                    tile("a"),
                    {
                        "split": [
                            {"cols": 3, "stack": [tile("b", rows=2)]},
                            {"cols": 3, "stack": [tile("c", rows=2)]},
                        ]
                    },
                ],
            },
            {"col": [6, 14], "stack": [tile("top"), {"hero": True}, tile("bottom")]},
            {"col": [14, 20], "stack": [tile("right")]},
        ],
    }
    result = build(spec)
    validate(result["slots"])
    assert next(s for s in result["slots"] if s["id"] == "hero")["row"] == [4, 8]
    assert next(s for s in result["slots"] if s["id"] == "b")["row"] == [10, 12]


def test_overlap_and_holes():
    with pytest.raises(ValueError, match="holes"):
        validate([])
    s = {"id": "a", "col": [0, 20], "row": [0, 12]}
    with pytest.raises(ValueError, match="overlap"):
        validate([s, {**s, "id": "b"}])


def test_native_cap_and_report(tmp_path, capsys):
    Image.new("RGBA", (100, 50), "red").save(tmp_path / "tiny.png")
    node = {"id": "tiny", "image": "tiny.png", "kind": "render-float"}
    info = geometry(node, 20, 12, 0.07, tmp_path)
    assert info["photo"] == [100, 50]
    assert info["scale"] == 1
    assert info["fill"] < 1
    spec = {"name": "tiny", "columns": [{"col": [0, 20], "stack": [node]}]}
    report(spec, build(spec, tmp_path), tmp_path)
    assert "100.0x50.0" in capsys.readouterr().out
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec))
    main(
        [
            str(path),
            "--out",
            str(tmp_path / "template.json"),
            "--preview",
            str(tmp_path / "preview.png"),
        ]
    )
    assert Image.open(tmp_path / "preview.png").size == (1920, 1080)


def test_preview_no_labels(tmp_path):
    Image.new("RGBA", (100, 50), "red").save(tmp_path / "tiny.png")
    node = {"id": "tiny", "image": "tiny.png", "kind": "render-float"}
    spec = {"name": "tiny", "columns": [{"col": [0, 20], "stack": [node]}]}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec))
    out = str(tmp_path / "template.json")
    main([str(path), "--out", out, "--preview", str(tmp_path / "labelled.png")])
    main(
        [
            str(path),
            "--out",
            out,
            "--preview",
            str(tmp_path / "plain.png"),
            "--no-labels",
        ]
    )
    plain = Image.open(tmp_path / "plain.png")
    assert plain.size == (1920, 1080)
    assert plain.tobytes() != Image.open(tmp_path / "labelled.png").tobytes()


def test_beta2_fixture(tmp_path):
    path = Path(__file__).parent / "fixtures" / "beta2-layout.json"
    spec = json.loads(path.read_text())
    from scripts.fit_template import tile_nodes

    for name, node in tile_nodes(spec).items():
        image = tmp_path / f"{name}.png"
        Image.new("RGBA", tuple(spec["_synthetic_image_sizes"][name]), "red").save(image)
        node.pop("aspect")
        node["image"] = image.name
    template = build(spec, tmp_path)
    validate(template["slots"])
    expected = json.loads(path.with_name("beta2-expected.json").read_text())
    assert {s["id"]: [s["col"], s["row"]] for s in template["slots"]} == expected


def test_report_skips_text_warnings_for_icon_tiles(tmp_path, capsys):
    Image.new("RGBA", (100, 50), "red").save(tmp_path / "small.png")
    photo = {"id": "photo", "image": "small.png", "kind": "render-float"}
    icon = {"id": "icon", "image": "small.png", "kind": "icon-beside"}
    spec = {"name": "mixed", "columns": [{"col": [0, 20], "stack": [photo, icon]}]}
    report(spec, build(spec, tmp_path), tmp_path)
    lines = {line.split()[0]: line for line in capsys.readouterr().out.splitlines()[1:]}
    assert "fill < 70%" in lines["photo"]
    assert "fill" not in lines["icon"].split("%", 1)[1]
    assert "scale" not in lines["icon"].split("%", 1)[1]
