"""Reads IdleOn's status bar numbers by comparing each character to known shapes.

The game's font is fixed pixel art, so this is more dependable than general text
recognition, which confuses its 4 with H and 9. Shapes are 8x10 and come from
screenshots, except 0, which none of them contained; it is drawn to match.
"""

from __future__ import annotations

COLS, ROWS = 8, 10
MAX_DIFFERENCE = 0.2  # share of the shape allowed to differ
MIN_MARGIN = 0.03  # how much better the best match must be than the second best

SHAPES = {
    "0": ".######. ######## ##....## ##....## ##....## ##....## ##....## ##....## ######## .######.",
    "1": "..####.. ######.. ######.. ..####.. ..####.. ..####.. ..####.. ..####.. ######## ########",
    "2": ".######. ######## ##....## ......## ....#### ...####. ...##... .####... ######## ########",
    "3": ".######. ######## ##....## ......## ...##### ...##### ......## ##....## ######## .######.",
    "4": "##....## ##....## ##....## ##....## ######## ######## ......## ......## ......## ......##",
    "5": "######## ######## ##...... ##...... #######. .####### ......## #.....## ######## .######.",
    "6": ".######. ######## ##.....# ##...... #######. ######## ##....## ##....## ######## .######.",
    "7": "######## ######## ......## ......## ....#### ....###. ....###. ...##... ...##... ...##...",
    "8": ".######. ###..### ##....## .#....#. ..####.. .######. ##....## ##....## ###..### .######.",
    "9": ".######. ######## ##....## ##....## ######## .####### ......## #.....## ######## .######.",
    "Q": ".######. ######## ##....## ##....## ##....## ##..#### ##..###. ##..###. ######## .###..##",
    "K": "##....## ###..### ###..### ######## ######## ##....## ##....## ##....## ##....## ##....##",
    "/": ".....### .....### .....### .....### ..####.. ..####.. ..####.. ###..... ###..... ###.....",
    "(": "...##### ######## #####... #####... #####... #####... #####... #####... ######## ...#####",
    ")": "#####... ######## ...##### ...##### ...##### ...##### ...##### ...##### ######## #####...",
    "%": "###..### ###..### .....### ...###.. ...###.. ..##.... ..##.... ###..... ###..### ###..###",
    "L": "##...... ##...... ##...... ##...... ##...... ##...... ##...... ##...... ##...... ########",
}
# The same characters as they come out in the level text or in a small window.
VARIANTS = {
    "1": "..###... #####... #####... ..###... ...##... ...##... ...##... ...##... ..####.. ########",
    "2": ".######. ######## ##....## .....### ....###. ...###.. ..##.... .###.... ###..... ########",
}
_TEMPLATES = [
    (c, [int(v == "#") for v in s.replace(" ", "")]) for table in (SHAPES, VARIANTS) for c, s in table.items()
]


def _shrink(rows: list[list[bool]]) -> list[float]:
    """Average a character down (or up) to COLS x ROWS."""

    def spans(size, cells):
        for i in range(cells):
            a, b = i * size / cells, (i + 1) * size / cells
            yield [(k, min(b, k + 1) - max(a, k)) for k in range(int(a), min(size, int(b) + 1)) if min(b, k + 1) > max(a, k)]

    xs = list(spans(len(rows[0]), COLS))
    out = []
    for ys in spans(len(rows), ROWS):
        for cell in xs:
            total = sum(wy * wx for _, wy in ys for _, wx in cell)
            out.append(sum(wy * wx * rows[y][x] for y, wy in ys for x, wx in cell) / total)
    return out


def _classify(rows: list[list[bool]], line_height: int) -> str:
    width, height = len(rows[0]), len(rows)
    if height <= line_height * 0.35:
        return "."
    shape = _shrink(rows)
    scores = sorted((sum(abs(a - b) for a, b in zip(shape, t)) / len(shape), c) for c, t in _TEMPLATES)
    best, char = scores[0]
    second = next(score for score, c in scores if c != char)
    if best > MAX_DIFFERENCE or second - best < MIN_MARGIN:
        return "?"
    if width > height * 1.2:  # two characters run together
        return "?"
    return char


def read_line(mask: list[list[bool]]) -> str:
    """mask is rows of True where there is text. Unknown characters become '?'."""
    if not mask or not mask[0]:
        return ""
    lit = [any(row[x] for row in mask) for x in range(len(mask[0]))] + [False]
    chars, start = [], None
    for x, on in enumerate(lit):
        if on and start is None:
            start = x
        elif not on and start is not None:
            part = [row[start:x] for row in mask]
            used = [y for y, row in enumerate(part) if any(row)]
            chars.append(part[used[0] : used[-1] + 1])
            start = None
    if not chars:
        return ""
    line_height = max(len(c) for c in chars)
    return "".join(_classify(c, line_height) for c in chars)
