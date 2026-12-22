"""Reads IdleOn's status bar numbers by comparing each character to known shapes.

The game's font is fixed pixel art, so this is more dependable than general text
recognition, which confuses its 4 with H and 9. All shapes come from the
game, except the large 0, which is drawn to match.
"""

from __future__ import annotations

COLS, ROWS = 6, 8  # characters are averaged down to this before comparing
MAX_DIFFERENCE = 0.12  # mean squared difference allowed for the best match
MIN_RATIO = 1.3  # the second best character must be this many times further away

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
# The same characters captured from the live game in a small window, at their real
# size, where a few pixels more or less change the shape. All are from the XP
# text. The level text is a little bigger and matches these too.
SMALL = {
    "%": [
        "##...#/.....#/....##/...##./...#../..#.../.##.../###.../##..../##...#",
        "#...##/....##/...###/...##./...#../..#.../.##.../##..../#...../#...##",
    ],
    "(": [
        ".##/###/##./##./##./##./##./##./###/.##",
        ".##/##./#../#../#../#../#../#../##./.##",
    ],
    ")": [
        "##./.##/..#/..#/..#/..#/..#/..#/.##/##.",
        "##./###/.##/.##/.##/.##/.##/.##/###/##.",
    ],
    "/": [
        "...##/...##/..###/..##./..#../..#../.##../###../##.../##...",
        "...#/...#/..##/.##./.##./.##./.##./##../#.../#...",
    ],
    "0": [
        ".#####./##...##/#.....#/#.....#/#.....#/#.....#/#.....#/#.....#/##...##/.#####.",
    ],
    "1": [
        ".##../###../###../.##../..#../..#../..#../..#../.###./#####",
        ".##./###./###./.##./.##./.##./.##./.##./####/####",
    ],
    "2": [
        ".#####./##...##/#.....#/.....##/....###/...###./..###../.###.../#####../#######",
        ".######./###..###/##....##/......##/.....##./....##../...##.../..###.../.#####../########",
    ],
    "3": [
        ".######./###..###/##....##/......##/...#####/...#####/......##/##....##/###..###/.######.",
        ".#####./##...##/#.....#/.....##/...####/...####/.....##/#.....#/##...##/.#####.",
    ],
    "4": [
        "#.....#/#.....#/#.....#/##...##/#######/#######/.....##/......#/......#/......#",
        "##....##/##....##/##....##/##....##/########/########/......##/......##/......##/......##",
    ],
    "5": [
        "#######/##...../#....../##...../######./.######/.....##/......#/#....##/.#####.",
        "########/###...../##....../##....../.#####../..#####./......##/......##/#....###/.######.",
    ],
    "6": [
        ".#####./##....#/#....../##...../######./#######/##...##/#.....#/##...##/.#####.",
        ".######./###....#/##....../##....../######../#######./##....##/##....##/###..###/.######.",
    ],
    "7": [
        "########/.....###/......##/......##/.....##./.....#../....##../...###../...##.../...##...",
        "#######/.....##/......#/.....##/....###/....##./....##./...##../...#.../...#...",
    ],
    "8": [
        ".#####./##...##/#.....#/.#...#./.#####./#######/##...##/#.....#/##...##/.#####.",
        ".######./###..###/##....##/.#....#./..####../.######./##....##/##....##/###..###/.######.",
    ],
    "9": [
        ".######./###..###/##....##/##....##/.#######/..######/......##/......##/#....###/.######.",
        ".#####./##...##/#.....#/##...##/#######/.######/.....##/......#/#....##/.#####.",
    ],
    "Q": [
        ".#######./##....###/#......##/#......##/#......##/#.....###/#...####./#...###../##.#####./.####..##",
        ".#######./###....##/##......#/##......#/##......#/##.....##/##...###./##...###./###.#####/.####..##",
    ],
}


def _shrink(rows: list[list[bool]]) -> list[float]:
    """Average a character to COLS x ROWS."""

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


def _bitmap(text: str) -> list[list[bool]]:
    return [[c == "#" for c in row] for row in text.replace("/", " ").split()]


_TEMPLATES = [(c, _shrink(_bitmap(s))) for c, s in SHAPES.items()] + [
    (c, _shrink(_bitmap(s))) for c, samples in SMALL.items() for s in samples
]


def _classify(rows: list[list[bool]], line_height: int) -> str:
    width, height = len(rows[0]), len(rows)
    if height <= line_height * 0.35:
        return "."
    shape = _shrink(rows)
    scores: dict[str, float] = {}
    for c, template in _TEMPLATES:
        score = sum((a - b) ** 2 for a, b in zip(shape, template)) / len(shape)
        scores[c] = min(score, scores.get(c, score))
    char, second = sorted(scores, key=scores.get)[:2]
    if scores[char] > MAX_DIFFERENCE or scores[second] < scores[char] * MIN_RATIO:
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
