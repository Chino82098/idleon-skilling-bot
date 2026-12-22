"""Reads level and XP from a picture of the game window. No Windows calls here.

IdleOn draws its 16:9 picture as large as it fits, centered below the game's own
title bar, so the status bar sits at fixed fractions of that picture. The title
bar height varies with display scaling, so it is found by trying offsets until
the HP and MP bar colours line up.

XP % is read twice: from how full the bar is, which is dependable but only good
to about 1%, and from the "197Q/255Q (77.13%)" text, which is exact but can be
misread. The text is only trusted when it agrees with the bar.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass

from .pixelfont import read_line

ASPECT = 16 / 9
MAX_TITLE_BAR = 120  # px, enough for a title bar at 300% display scaling

# Fractions of the game picture.
BAR_LEFT, BAR_WIDTH, BAR_ROW = 0.1763, 0.2268, 0.988  # BAR_ROW is below the text
LEVEL_BOX = (0.062, 0.957, 0.125, 0.995)
XP_TEXT_BOX = (0.182, 0.9662, 0.400, 0.9865)

# (x, y, colour) points inside the left end of the HP and MP bars.
ANCHORS = (
    (0.184, 0.9000, (236, 168, 147)),
    (0.184, 0.9145, (152, 40, 63)),
    (0.184, 0.9340, (171, 209, 251)),
    (0.184, 0.9490, (62, 89, 195)),
)
ANCHOR_TOLERANCE = 40  # largest allowed difference in any colour channel

BAR_TEXT_AGREEMENT = 2.5  # percentage points

SUFFIXES = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12, "Q": 1e15, "QQ": 1e18}


@dataclass
class Frame:
    """An image as top-down BGRA bytes."""

    width: int
    height: int
    data: bytes

    def rgb(self, x: int, y: int) -> tuple[int, int, int]:
        i = (y * self.width + x) * 4
        b, g, r = self.data[i : i + 3]
        return r, g, b

    def to_bmp(self) -> bytes:
        size = len(self.data)
        return (
            struct.pack("<2sIHHI", b"BM", 54 + size, 0, 0, 54)
            + struct.pack("<IiiHHIIiiII", 40, self.width, -self.height, 1, 32, 0, size, 0, 0, 0, 0)
            + self.data
        )

    def crop(self, x0: int, y0: int, x1: int, y1: int) -> "Frame":
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.width, x1), min(self.height, y1)
        rows = (self.data[(y * self.width + x0) * 4 : (y * self.width + x1) * 4] for y in range(y0, y1))
        return Frame(max(0, x1 - x0), max(0, y1 - y0), b"".join(rows))


@dataclass
class Picture:
    """Where the 16:9 game picture sits inside the window, in pixels."""

    x: float
    y: float
    w: float
    h: float

    def point(self, fx: float, fy: float) -> tuple[int, int]:
        return int(self.x + fx * self.w), int(self.y + fy * self.h)

    def crop(self, frame: Frame, box) -> Frame:
        return frame.crop(*self.point(box[0], box[1]), *self.point(box[2], box[3]))


@dataclass
class Reading:
    pct: float
    level: int | None = None
    need_xp: float | None = None  # XP needed for the whole level
    exact: bool = False  # True when pct came from the text rather than the bar


def _matches(frame: Frame, pic: Picture) -> bool:
    for fx, fy, want in ANCHORS:
        x, y = pic.point(fx, fy)
        if not (0 <= x < frame.width and 0 <= y < frame.height):
            return False
        if any(abs(got - w) > ANCHOR_TOLERANCE for got, w in zip(frame.rgb(x, y), want)):
            return False
    return True


def locate(frame: Frame) -> Picture | None:
    fits = []
    for title_bar in range(0, min(MAX_TITLE_BAR, frame.height // 3)):
        avail = frame.height - title_bar
        w = min(frame.width, avail * ASPECT)
        h = w / ASPECT
        pic = Picture((frame.width - w) / 2, title_bar + (avail - h) / 2, w, h)
        if _matches(frame, pic):
            fits.append(pic)
    # Several neighbouring offsets fit because the bars are a few pixels thick.
    return fits[len(fits) // 2] if fits else None


def bar_percent(frame: Frame, pic: Picture) -> float:
    """How full the XP bar is. The fill is violet and the empty part neutral grey."""
    x0, y = pic.point(BAR_LEFT, BAR_ROW)
    x1, _ = pic.point(BAR_LEFT + BAR_WIDTH, BAR_ROW)
    last = None
    for x in range(x0, x1):
        _, g, b = frame.rgb(x, y)
        if b - g > 35:
            last = x
    if last is None:
        return 0.0
    return min(100.0, 100 * (last + 1 - (pic.x + BAR_LEFT * pic.w)) / (BAR_WIDTH * pic.w))


def _mask(crop: Frame, min_brightness: int, max_tint: int) -> list[list[bool]]:
    def is_text(rgb):
        return min(rgb) >= min_brightness and max(rgb) - min(rgb) <= max_tint

    return [[is_text(crop.rgb(x, y)) for x in range(crop.width)] for y in range(crop.height)]


def level_text(frame: Frame, pic: Picture) -> str:
    # Shaded towards blue, on a dark background.
    return read_line(_mask(pic.crop(frame, LEVEL_BOX), 165, 60))


def xp_text(frame: Frame, pic: Picture) -> str:
    # Plain white, on a bar that is almost as bright but tinted.
    mask = _mask(pic.crop(frame, XP_TEXT_BOX), 228, 12)
    # The strip along the top of the bar passes for white. The text starts below it.
    top = max((y + 1 for y in range(len(mask) // 2) if mask[y][0]), default=0)
    return read_line(mask[top:])


def _number(text: str) -> float | None:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([KMBTQ]{0,2})", text)
    if not m or m.group(2) not in SUFFIXES:
        return None
    return float(m.group(1)) * SUFFIXES[m.group(2)]


def parse_level(text: str) -> int | None:
    # "Lv" often runs together into one unknown character. Any other unknown
    # character could be a digit, so then the level isn't trusted.
    m = re.fullmatch(r"(?:\?|L[v?])\.?(\d{1,4})", text)
    return int(m.group(1)) if m and int(m.group(1)) >= 1 else None


def parse_xp(text: str, bar_pct: float) -> tuple[float | None, float | None]:
    """Return (percent, XP needed for the level); each None unless it fits the bar."""
    pct = need = None
    m = re.search(r"\((\d{1,3}(?:\.\d{1,2})?)[%?]\)$", text)
    if m and abs(float(m.group(1)) - bar_pct) <= BAR_TEXT_AGREEMENT:
        pct = float(m.group(1))
    m = re.match(r"([\d.]+[A-Z]*)/([\d.]+[A-Z]*)\(", text)
    if m:
        have, whole = _number(m.group(1)), _number(m.group(2))
        known = bar_pct if pct is None else pct
        if have is not None and whole and abs(100 * have / whole - known) <= BAR_TEXT_AGREEMENT:
            need = whole
    return pct, need


def read(frame: Frame) -> Reading | None:
    """Read the status bar, or None if it isn't visible."""
    pic = locate(frame)
    if pic is None:
        return None
    bar = bar_percent(frame, pic)
    pct, need = parse_xp(xp_text(frame, pic), bar)
    level = parse_level(level_text(frame, pic))
    return Reading(pct=bar if pct is None else pct, level=level, need_xp=need, exact=pct is not None)
