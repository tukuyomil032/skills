"""Verify native asset command contracts without running macOS renderers."""

import subprocess
from pathlib import Path

import pytest
from PIL import Image

from scripts import profile


@pytest.mark.parametrize("suffix", [".icns", ".icon"])
def test_native_icon_command_and_relative_sources(tmp_path, monkeypatch, suffix):
    project = tmp_path / "project"
    project.mkdir()
    source = project / f"AppIcon{suffix}"
    if suffix == ".icon":
        source.mkdir()
    else:
        source.write_bytes(b"synthetic icns")
    wallpaper = project / "wall.png"
    Image.new("RGB", (30, 20), "blue").save(wallpaper)
    profile_path = project / ".release-bento.json"
    data = {
        "app_icon": {"source": source.name},
        "hero": {"wallpaper": "wall.png", "backdrop": ["aurora"]},
    }
    kit = {"python": "/kit-venv/bin/python", "apple_bento": "/kit/apple-bento"}
    locations, commands = [], []

    def locate(path):
        locations.append(path)
        return kit

    def run(command, **kwargs):
        commands.append(command)
        assert kwargs["check"] is True
        output = Path(command[-1] if suffix == ".icns" else command[4])
        Image.new("RGBA", (20, 20), "red").save(output)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(profile, "locate", locate)
    monkeypatch.setattr(profile.shutil, "which", lambda name: "/usr/bin/sips")
    monkeypatch.setattr(profile.subprocess, "run", run)
    monkeypatch.chdir(tmp_path)
    release = tmp_path / "release"
    outputs = profile.write_assets(data, profile_path, release)
    target = release / "assets/app-icon.png"
    if suffix == ".icns":
        assert commands == [
            ["/usr/bin/sips", "-s", "format", "png", str(source), "--out", str(target)]
        ]
    else:
        assert commands == [
            [
                kit["python"],
                "/kit/apple-bento/tools/make_icon.py",
                "render",
                str(source),
                str(target),
                "--width",
                "512",
            ]
        ]
        assert locations == [profile_path]
    assert outputs == [target, release / "assets/hero-wall.png"]
    assert outputs[1].read_bytes() == wallpaper.read_bytes()


def test_backdrop_dimensions_args_and_relative_png(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    icon = project / "icon.png"
    Image.new("RGBA", (20, 20), "red").save(icon)
    apple = tmp_path / "kit/apple-bento"
    (apple / "bin").mkdir(parents=True)
    (apple / "bin/backdrop").touch()
    data = {
        "app_icon": {"source": "icon.png"},
        "hero": {"wallpaper": None, "backdrop": ["brand", "style=silk", "mood=deep", "seed=3"]},
    }
    profile_path = project / ".release-bento.json"
    locations, commands = [], []

    def locate(path):
        locations.append(path)
        return {"apple_bento": str(apple)}

    def run(command, **kwargs):
        commands.append(command)
        Image.new("RGB", (1488, 672), "blue").save(command[1])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(profile, "locate", locate)
    monkeypatch.setattr(profile.subprocess, "run", run)
    monkeypatch.chdir(tmp_path)
    release = tmp_path / "release"
    outputs = profile.write_assets(data, profile_path, release)
    assert commands == [
        [
            str(apple / "bin/backdrop"),
            str(release / "assets/hero-wall.png"),
            "1488",
            "672",
            "brand",
            "style=silk",
            "mood=deep",
            "seed=3",
        ]
    ]
    assert locations == [profile_path]
    with Image.open(outputs[0]) as copied:
        # The 20 px source icon gains a 2 px transparent border; its pixels are kept as is.
        assert copied.size == (24, 24)
        assert copied.convert("RGBA").getpixel((2, 2)) == (255, 0, 0, 255)
        assert copied.convert("RGBA").getpixel((0, 0))[3] == 0
    with Image.open(outputs[1]) as wallpaper:
        assert wallpaper.size == (1488, 672)
