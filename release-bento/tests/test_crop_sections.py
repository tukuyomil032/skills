import numpy as np
import pytest
from PIL import Image, ImageDraw

from scripts import crop_sections


def screenshot():
    image = Image.new("RGBA", (100, 110), "white")
    draw = ImageDraw.Draw(image)
    for top in (10, 45, 80):
        draw.rectangle((20, top, 79, top + 19), fill="black")
    return image


def test_gaps_keep_complete_blocks():
    image = screenshot()
    assert crop_sections.find_cuts(image) == [0, 37, 72, 110]
    part = crop_sections.cut(image, 1, 2, pad=8)
    pixels = np.asarray(part)
    assert part.size == (76, 51)
    assert np.sum(np.all(pixels[:, :, :3] == 0, axis=2) & (pixels[:, :, 3] == 255)) == 60 * 20
    assert np.all(pixels[:8, :, 3] == 0)
    assert np.all(pixels[-8:, :, 3] == 0)
    assert np.all(pixels[:, :8, 3] == 0)
    assert np.all(pixels[:, -8:, 3] == 0)


def test_hidden_rgb_is_uniform():
    data = np.random.default_rng(3).integers(0, 256, (20, 40, 4), dtype=np.uint8)
    data[:, :, 3] = 0
    assert crop_sections.find_cuts(Image.fromarray(data)) == [0, 20]


def test_bad_indices():
    with pytest.raises(ValueError, match="from"):
        crop_sections.cut(screenshot(), 2, 1)


def test_find_cli(tmp_path, capsys):
    source = tmp_path / "source.png"
    screenshot().save(source)
    crop_sections.main(["find", str(source), "--preview", str(tmp_path / "preview.png")])
    assert '"1": 37' in capsys.readouterr().out
    assert (tmp_path / "preview.png").is_file()


def test_custom_gap_find_and_cut_agree(tmp_path, capsys):
    image = Image.new("RGBA", (100, 70), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 5, 79, 29), fill="black")
    draw.rectangle((20, 34, 79, 59), fill="black")
    assert crop_sections.find_cuts(image) == [0, 70]
    assert crop_sections.find_cuts(image, min_gap=4) == [0, 32, 70]
    source = tmp_path / "source.png"
    image.save(source)
    crop_sections.main(
        [
            "find",
            str(source),
            "--min-gap",
            "4",
            "--preview",
            str(tmp_path / "preview.png"),
        ]
    )
    assert '"1": 32' in capsys.readouterr().out
    output = tmp_path / "part.png"
    crop_sections.main(
        [
            "cut",
            str(source),
            "--from",
            "0",
            "--to",
            "1",
            "--min-gap",
            "4",
            "--pad",
            "3",
            "--out",
            str(output),
        ]
    )
    with Image.open(output) as part:
        assert part.size == (66, 38)
        pixels = np.asarray(part)
        assert np.sum(np.all(pixels[:, :, :3] == 0, axis=2) & (pixels[:, :, 3] == 255)) == 60 * 25
        assert np.all(pixels[:3, :, 3] == 0)


def test_missing_screenshot_cli(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        crop_sections.main(
            [
                "find",
                str(tmp_path / "missing.png"),
                "--preview",
                str(tmp_path / "out.png"),
            ]
        )
    assert error.value.code == 1
    assert "crop_sections:" in capsys.readouterr().err
