import json

from PIL import Image

from scripts import profile


def valid_profile(tmp_path):
    icon = tmp_path / "icon.png"
    Image.new("RGBA", (16, 16), "blue").save(icon)
    wall = tmp_path / "wall.png"
    Image.new("RGB", (32, 16), "black").save(wall)
    return {
        "version": 1,
        "brand": {
            "name": "Example",
            "hero_word": "Example",
            "tagline": "A small example",
            "colors": {
                "primary": "#112233",
                "secondary": "#223344",
                "accent": "#334455",
                "accent_gradient": ["#112233", "#223344"],
                "field": "#E9E9E9",
                "surface_light": "#FFFFFF",
                "surface_dark": "#1E1E21",
                "ink_light": "#1D1D1F",
                "ink_dark": "#FFFFFF",
            },
            "typography": {
                "display": "SF Pro",
                "label_weight": "medium",
                "hero_weight": "semibold",
            },
            "proper_nouns": ["Example"],
        },
        "hero": {"backdrop": [], "wallpaper": str(wall), "recipe": "glass-milky", "focus_y": 0.5},
        "app_icon": {"source": str(icon)},
        "labels": {"language": "en"},
        "paths": {"work_dir": "release-art", "parts_dir": "parts/{locale}", "bentokit": None},
        "capture": None,
        "icons": {"palette": ["#112233", "#223344"], "weight": "semibold", "size": 300},
        "releases": [],
    }


def test_check_accepts_wallpaper_without_backdrop_args(tmp_path):
    data = valid_profile(tmp_path)
    assert profile.check(data, tmp_path / ".release-bento.json") == []


def test_check_reports_malformed_nested_values_without_raising(tmp_path):
    data = valid_profile(tmp_path)
    data["hero"] = {"backdrop": None, "wallpaper": None, "recipe": [], "focus_y": True}
    data["brand"]["colors"] = None
    data["capture"] = {"command": None, "list": 42, "notes": []}
    errors = profile.check(data, tmp_path / ".release-bento.json")
    assert any("hero.backdrop" in error for error in errors)
    assert any("brand.colors" in error for error in errors)
    assert any("capture.command" in error for error in errors)


def test_brand_json_contains_only_bentokit_brand_and_release_assets(tmp_path):
    data = valid_profile(tmp_path)
    result = profile.brand_json(data, "1.2.3", "Beta", "release/assets")
    assert result["version"] == "1.2.3"
    assert result["channel"] == "Beta"
    assert result["assets"] == {
        "icon": "release/assets/app-icon.png",
        "hero_wallpaper": "release/assets/hero-wall.png",
        "hero_focus_y": 0.5,
        "hero_recipe": "glass-milky",
    }
    assert "paths" not in result


def test_init_seeds_profile_and_keeps_asset_paths_profile_relative(tmp_path):
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    Image.new("RGBA", (20, 20), "blue").save(asset_dir / "icon.png")
    Image.new("RGB", (20, 12), "black").save(asset_dir / "wall.png")
    brand = {
        "name": "Example",
        "hero_word": "Example",
        "tagline": "A small example",
        "colors": valid_profile(tmp_path)["brand"]["colors"],
        "typography": {"display": "SF Pro", "label_weight": "medium", "hero_weight": "semibold"},
        "proper_nouns": ["Example"],
        "assets": {"icon": "assets/icon.png", "hero_wallpaper": "assets/wall.png"},
    }
    brand_path = tmp_path / "brand.json"
    brand_path.write_text(json.dumps(brand), encoding="utf-8")
    profile_path = tmp_path / "project" / ".release-bento.json"

    assert profile.main(["init", str(profile_path), "--from-brand", str(brand_path)]) == 0
    created = profile.load(profile_path)
    assert created["app_icon"]["source"] == "../assets/icon.png"
    assert created["hero"]["wallpaper"] == "../assets/wall.png"
    assert profile.check(created, profile_path) == []


def test_record_cli_reads_tiles_array_and_excludes_hero(tmp_path, capsys):
    data = valid_profile(tmp_path)
    profile_path = tmp_path / ".release-bento.json"
    profile.save(profile_path, data)
    tiles_path = tmp_path / "tiles.json"
    tiles_path.write_text(
        json.dumps(
            [
                {"id": "hero", "label": "Hero", "kind": "hero"},
                {"id": "settings", "label": "Settings", "kind": "render-float", "slot": "unused"},
            ]
        ),
        encoding="utf-8",
    )

    assert (
        profile.main(
            [
                "record",
                str(profile_path),
                "--version",
                "1.2.3",
                "--template",
                "macos-a",
                "--tiles",
                str(tiles_path),
                "--template-file",
                "layout.json",
                "--image",
                "bento.png",
                "--outputs",
                "bento,web-1600,carousel-b",
            ]
        )
        == 0
    )
    recorded = profile.load(profile_path)["releases"][0]
    assert recorded["tiles"] == [{"id": "settings", "label": "Settings", "kind": "render-float"}]
    assert recorded["outputs"] == ["bento", "web-1600", "carousel-b"]
    assert recorded["template_file"] == "layout.json"
    assert recorded["image"] == "bento.png"
    assert "recorded 1.2.3" in capsys.readouterr().out


def test_assets_copies_icon_and_wallpaper(tmp_path):
    data = valid_profile(tmp_path)
    profile_path = tmp_path / ".release-bento.json"
    outputs = profile.write_assets(data, profile_path, tmp_path / "release")
    assert [path.name for path in outputs] == ["app-icon.png", "hero-wall.png"]
    with Image.open(outputs[0]) as image:
        # 16 px icon + 2 px transparent border on every side (BentoKit's clean-edge rule).
        assert image.size == (20, 20)
        rgba = image.convert("RGBA")
        assert all(rgba.getpixel((x, 0))[3] == 0 for x in range(20))
        assert all(rgba.getpixel((0, y))[3] == 0 for y in range(20))
    with Image.open(outputs[1]) as image:
        assert image.size == (32, 16)
