import json
from pathlib import Path

import pytest

from idleon_bot import pixelfont, xpread
from idleon_bot.xpread import Frame

FIXTURES = Path(__file__).parent / "fixtures"
# Real screenshots, blacked out except for the bars and the level.
SHOTS = {"full": (274, 77.13, 255e15), "split": (277, 83.18, 341e15), "split2": (307, 85.31, 6e18)}


def load(name):
    Image = pytest.importorskip("PIL.Image")
    im = Image.open(FIXTURES / f"{name}.png").convert("RGBA")
    r, g, b, a = im.split()
    return Frame(*im.size, Image.merge("RGBA", (b, g, r, a)).tobytes())


@pytest.mark.parametrize("name", SHOTS)
def test_bar_alone_is_close(name):
    frame = load(name)
    assert abs(xpread.bar_percent(frame, xpread.locate(frame)) - SHOTS[name][1]) < 1.5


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
    assert xpread.parse_xp("197Q/255Q(77.13%)", 77.2) == (77.13, 255e15)
    assert xpread.parse_xp("197Q/255Q(17.13%)", 77.2) == (None, 255e15)
    assert xpread.parse_xp("197Q/855Q(77.13%)", 77.2) == (77.13, None)
    assert xpread.parse_xp("garbage", 50) == (None, None)


def test_parse_level():
    assert xpread.parse_level("L?274") == 274
    assert xpread.parse_level("L?.274") == 274
    assert xpread.parse_level("L?2?4") is None
    assert xpread.parse_level("L??74") is None
    assert xpread.parse_level("?274") == 274
    assert xpread.parse_level("??74") is None


@pytest.mark.parametrize("name", SHOTS)
def test_reads_level_and_exact_xp(name):
    frame = load(name)
    pic = xpread.locate(frame)
    r = xpread.read(frame)
    assert (r.level, r.pct, r.need_xp) == SHOTS[name], (xpread.level_text(frame, pic), xpread.xp_text(frame, pic))


def test_every_shape_reads_as_itself():
    for char, shape in pixelfont.SHAPES.items():
        rows = [[v == "#" for v in row for _ in range(2)] for row in shape.split() for _ in range(2)]
        assert pixelfont.read_line(rows) == char


def test_live_lines():
    """Text captured from the running game: every digit, at both pixel alignments."""
    last = 0
    for line in json.loads((FIXTURES / "live_lines.json").read_text()):
        text = pixelfont.read_line([[c == "#" for c in row] for row in line["rows"]])
        assert text == line["text"]
        pct, need = xpread.parse_xp(text, float(line["text"].split("(")[1][:5]))
        assert need == 6e18 and pct > last
        last = pct


def test_live_level_308():
    rows = """
    ###..........................#######......#######.......#######.
    ###........................##########....##########...##########
    ###........................###....###....###....###...###....###
    ###........................###.....##....##.....###...###.....##
    ###......###.....##................##....##.....###...###.....##
    ###......###.....##...............##.....##.....###....##....##.
    ###......###.....##.............####.....##.....###.....#######.
    ###......###...####.............####.....##.....###.....#######.
    ###......###...###................##.....##.....###....##....##.
    ###......###...###.................##....##.....###...###.....##
    ###......#########.........###.....##....##.....###...###.....##
    ###.......#######..........###....###....###....###...###....###
    #########..####...###......##########....##########...##########
    .#######...###.....#.........######........######.......######..
    """.split()
    text = pixelfont.read_line([[c == "#" for c in row] for row in rows])
    assert xpread.parse_level(text) == 308, text
