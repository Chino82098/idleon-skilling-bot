import sys
from pathlib import Path

import pytest

from idleon_bot import xpread
from idleon_bot.xpread import Frame

FIXTURES = Path(__file__).parent / "fixtures"
# Real screenshots, blacked out except for the bars and the level.
SHOTS = {"full": (274, 77.13, 255e15), "split": (277, 83.18, 341e15)}


def load(name):
    Image = pytest.importorskip("PIL.Image")
    im = Image.open(FIXTURES / f"{name}.png").convert("RGBA")
    r, g, b, a = im.split()
    return Frame(*im.size, Image.merge("RGBA", (b, g, r, a)).tobytes())


@pytest.mark.parametrize("name", SHOTS)
def test_bar_alone_is_close(name):
    reading = xpread.read(load(name))
    assert abs(reading.pct - SHOTS[name][1]) < 1.5 and not reading.exact


@pytest.mark.parametrize("name", SHOTS)
def test_works_without_a_title_bar_and_when_pillarboxed(name):
    frame = load(name)
    pic = xpread.locate(frame)
    game = frame.crop(0, round(pic.y), frame.width, round(pic.y + pic.h))
    side = b"\0\0\0\xff" * 150
    rows = [side + game.data[i : i + game.width * 4] + side for i in range(0, len(game.data), game.width * 4)]
    wide = Frame(game.width + 300, game.height, b"".join(rows))
    for f in (game, wide):
        assert abs(xpread.read(f).pct - SHOTS[name][1]) < 1.5


def test_no_bar_gives_none():
    assert xpread.read(Frame(1280, 720, bytes(1280 * 720 * 4))) is None


def test_text_must_agree_with_bar():
    assert xpread.parse_xp("197Q/255Q (77.13%)", 77.2) == (77.13, 255e15)
    assert xpread.parse_xp("197Q/255Q (17.13%)", 77.2) == (None, 255e15)
    assert xpread.parse_xp("197Q/855Q (77.13%)", 77.2) == (77.13, None)
    assert xpread.parse_xp("garbage", 50) == (None, None)


def test_parse_level():
    assert xpread.parse_level("Lv. 274") == 274
    assert xpread.parse_level("Lv 27 4") == 274
    assert xpread.parse_level("MINING") is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows OCR")
@pytest.mark.parametrize("name", SHOTS)
def test_windows_ocr_reads_level_and_xp(name):
    from idleon_bot import winocr

    seen = []

    def ocr(image):
        seen.append(winocr.recognize(image))
        return seen[-1]

    reading = xpread.read(load(name), ocr)
    level, pct, need = SHOTS[name]
    assert (reading.level, reading.pct, reading.need_xp) == (level, pct, need), seen
