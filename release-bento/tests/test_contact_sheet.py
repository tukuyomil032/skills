import json
import subprocess

import pytest
from PIL import Image

from scripts import contact_sheet


def test_images_sheet(tmp_path):
    for name, size in [("a.png", (100, 60)), ("b.png", (50, 100)), ("c.png", (60, 60))]:
        Image.new("RGBA", size, (255, 0, 0, 80)).save(tmp_path / name)
    output = tmp_path / "sheet.png"
    contact_sheet.main(
        ["images", str(tmp_path), "--out", str(output), "--cols", "2", "--cell", "160"]
    )
    with Image.open(output) as sheet:
        assert sheet.size == (320, 320)
        assert sheet.getpixel((159, 0)) != (255, 255, 255)
    mapping = json.loads(output.with_suffix(".json").read_text())
    assert list(mapping) == ["1", "2", "3"]
    assert mapping["1"] == str(tmp_path / "a.png")


def test_symbols_mock(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(contact_sheet.bentokit_env, "locate", lambda: {"apple_bento": "/kit"})
    calls = []

    def render(command, **kwargs):
        calls.append(command)
        if command[2] == "invalid":
            return subprocess.CompletedProcess(command, 1)
        Image.new("RGBA", (90, 80), "blue").save(command[1])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(contact_sheet.subprocess, "run", render)
    output = tmp_path / "symbols.png"
    contact_sheet.main(
        [
            "symbols",
            "star.fill",
            "invalid",
            "--out",
            str(output),
            "--palette",
            "#112233,#445566",
        ]
    )
    assert calls[0][0] == "/kit/bin/symbol"
    assert calls[0][2:] == ["star.fill", "300", "semibold", "#112233,#445566"]
    assert "invalid" in capsys.readouterr().err
    assert len(json.loads(output.with_suffix(".json").read_text())) == 1


def test_transparent_photo_preserves_checkerboard(tmp_path):
    source = tmp_path / "transparent.png"
    Image.new("RGBA", (120, 80), (255, 0, 0, 0)).save(source)
    output = tmp_path / "sheet.png"
    contact_sheet.build_sheet([source], output, cell=160)
    with Image.open(output) as sheet:
        # These points lie inside the placed photo, outside the number badge.
        assert sheet.getpixel((80, 64)) == (238, 238, 238)
        assert sheet.getpixel((96, 64)) == (221, 221, 221)


def test_unreadable_image_cli(tmp_path, capsys):
    source = tmp_path / "broken.png"
    source.write_text("not an image")
    with pytest.raises(SystemExit) as error:
        contact_sheet.main(["images", str(source), "--out", str(tmp_path / "out.png")])
    assert error.value.code == 1
    message = capsys.readouterr().err
    assert "contact_sheet:" in message
    assert "broken.png" in message


def test_invalid_symbol_path_never_reaches_renderer(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(contact_sheet.bentokit_env, "locate", lambda: {"apple_bento": "/kit"})

    def unexpected(*args, **kwargs):
        pytest.fail("unsafe symbol name reached renderer")

    monkeypatch.setattr(contact_sheet.subprocess, "run", unexpected)
    paths, captions = contact_sheet.render_symbols(["../escape"], tmp_path / "sheet.png", "#112233")
    assert paths == captions == []
    assert "Rejected symbol: ../escape" in capsys.readouterr().err


def test_missing_bentokit_clear_cli_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(contact_sheet.bentokit_env, "locate", lambda: None)
    with pytest.raises(SystemExit) as error:
        contact_sheet.main(
            [
                "symbols",
                "star",
                "--out",
                str(tmp_path / "sheet.png"),
                "--palette",
                "#112233",
            ]
        )
    assert error.value.code == 1
    assert "bentokit_env.py setup" in capsys.readouterr().err
