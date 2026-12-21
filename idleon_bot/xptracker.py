"""Tracks XP gained over time and says whether the bot is really speeding it up."""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .xpread import Reading

SAMPLE_EVERY_S = 10
RATE_WINDOW_S = 10 * 60
MIN_RATE_S = 2 * 60  # don't quote a rate from less data than this
BASELINE_S = 5 * 60
STALL_S = 5 * 60
FASTER_RATIO = 1.2  # bot must beat the normal rate by this much to count as working
NOISE_PCT = 1.5  # smaller drops are reading noise, not a level-up or a change of character
MAX_STEP_PCT = 15  # a bigger rise between two readings means another character or skill
EXACT_GRACE_S = 60


@dataclass
class Sample:
    t: float
    pct: float  # percentage points gained since tracking started
    xp: float  # the same in XP
    has_xp: bool  # False if any gain so far had no known XP amount
    exact: bool


class XpTracker:
    """read() returns a Reading, or raises with a message saying why it couldn't."""

    def __init__(self, read, presser, path: Path | None = None, clock=time.time):
        self._read = read
        self._presser = presser
        self._path = path
        self._clock = clock
        self._lock = threading.RLock()
        self.baseline = self._load_baseline()
        self._baseline_ends: float | None = None
        self._resume_bot = False
        self._resume_ends_at: float | None = None
        self.error: str | None = None
        self.note: str | None = None
        self.last: Reading | None = None
        self.reset()

    # ---- control -------------------------------------------------------
    def reset(self) -> None:
        with self._lock:
            self._started = self._clock()
            self._gained_pct = self._gained_xp = 0.0
            self._has_xp = True
            self._need: float | None = None
            self._levels = 0
            self._last_exact: float | None = None
            self._prev: Reading | None = None
            self._new_run()

    def _new_run(self) -> None:
        """Start a fresh rate, so bot-on and bot-off time never mix."""
        self._samples: deque[Sample] = deque()
        self._was_running = self._presser.status.running
        self._last_gain = self._clock()

    def start_baseline(self) -> None:
        """Pause the bot and measure the XP rate without it."""
        with self._lock:
            if self._baseline_ends:
                return
            self._resume_bot = self._presser.status.running
            self._resume_ends_at = self._presser.status.ends_at
            self._presser.stop("Paused to measure your normal XP rate")
            self.note = None
            self._new_run()
            self._baseline_ends = self._clock() + BASELINE_S

    def cancel_baseline(self, note: str | None = "Normal rate measurement cancelled.") -> None:
        with self._lock:
            if not self._baseline_ends:
                return
            self._baseline_ends = None
            self.note = note
            timer_over = self._resume_ends_at is not None and self._resume_ends_at <= self._clock()
            if self._resume_bot and not self._presser.status.running and not timer_over:
                self._presser.start(ends_at=self._resume_ends_at)
            self._resume_bot = False

    # ---- sampling ------------------------------------------------------
    def run_forever(self) -> None:
        while True:
            self.tick()
            time.sleep(SAMPLE_EVERY_S)

    def tick(self) -> None:
        try:
            reading, error = self._read(), None
        except Exception as exc:
            reading, error = None, str(exc)
        with self._lock:
            if self.error and not error:
                self._last_gain = self._clock()  # time we couldn't see doesn't count as a stall
            self.error = error
            if self._presser.status.running != self._was_running:
                if self._baseline_ends:  # the user started the bot meanwhile
                    self.cancel_baseline("Measurement cancelled because the bot was started.")
                self._new_run()
            if reading:
                self._add(reading)
            if self._baseline_ends and self._clock() >= self._baseline_ends:
                self._finish_baseline()

    def _add(self, r: Reading) -> None:
        now, prev = self._clock(), self._prev
        if r.exact:
            self._last_exact = now
        elif self._last_exact is not None and now - self._last_exact < EXACT_GRACE_S:
            return  # one unreadable frame; the bar alone is about 1% off, so wait for the text
        need_before = self._need
        if r.need_xp:
            self._need = r.need_xp
        if prev:
            levels = self._levels_between(prev, r)
            if levels is None:
                self.last = r
                self.reset()
                self.note = "XP jumped, probably another character or skill. Started over."
                self._need = r.need_xp
            else:
                self._count(prev, r, levels, need_before)
        self._prev = self.last = r
        self._samples.append(Sample(now, self._gained_pct, self._gained_xp, self._has_xp, r.exact))
        while now - self._samples[0].t > RATE_WINDOW_S:
            self._samples.popleft()
        self._note_gain(now)

    @staticmethod
    def _levels_between(prev: Reading, r: Reading) -> int | None:
        """Level-ups since the last reading, or None if this can't be the same character and skill.

        The bar decides, because a misread digit in the level is more likely than
        a misread bar.
        """
        drop = prev.pct - r.pct
        change = r.level - prev.level if r.level and prev.level else None
        if drop > NOISE_PCT:
            if change is not None:
                return change if 1 <= change <= 3 else None
            return 1 if drop > 50 else None
        if -drop > MAX_STEP_PCT:
            return None
        return 0

    def _count(self, prev: Reading, r: Reading, levels: int, need_before: float | None) -> None:
        gain = levels * 100 + r.pct - prev.pct
        if not levels and r.exact != prev.exact:
            gain = 0.0  # text and bar readings differ by about 1%, so don't compare them
        self._levels += levels
        self._gained_pct += gain
        if not gain:
            return
        if not self._need:
            self._has_xp = False
        elif levels:
            before = need_before or self._need
            self._gained_xp += (levels - prev.pct / 100) * before + r.pct / 100 * self._need
        else:
            self._gained_xp += gain / 100 * self._need

    def _note_gain(self, now: float) -> None:
        # With bar-only readings a single step can be noise, so ask for a bit more.
        newest = self._samples[-1]
        step = 0.0 if newest.exact else 0.4
        recent = [s for s in self._samples if s.t >= self._last_gain]
        if recent and newest.pct - recent[0].pct > step:
            self._last_gain = now

    # ---- results -------------------------------------------------------
    def rate(self) -> dict | None:
        if len(self._samples) < 2:
            return None
        a, b = self._samples[0], self._samples[-1]
        seconds = b.t - a.t
        if seconds < MIN_RATE_S:
            return None
        per_hour = 3600 / seconds
        return {
            "pct": max(0.0, b.pct - a.pct) * per_hour,
            "xp": max(0.0, b.xp - a.xp) * per_hour if a.has_xp and b.has_xp and self._need else None,
        }

    def _finish_baseline(self) -> None:
        rate = self.rate()
        if rate is None:
            self.cancel_baseline("Couldn't read your XP long enough to measure the normal rate.")
            return
        self.baseline = rate | {"level": self.last.level if self.last else None, "at": self._clock()}
        if self._path:
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                self._path.write_text(json.dumps(self.baseline), "utf-8")
            except OSError:
                pass  # still usable until the app closes
        self.cancel_baseline("Normal rate saved.")

    def _load_baseline(self) -> dict | None:
        try:
            data = json.loads(self._path.read_text("utf-8")) if self._path else None
            return data if isinstance(data, dict) and isinstance(data.get("pct"), (int, float)) else None
        except (OSError, ValueError):
            return None

    def _ratio(self, rate: dict | None) -> float | None:
        if not rate or not self.baseline:
            return None
        unit = "xp" if rate["xp"] is not None and self.baseline.get("xp") is not None else "pct"
        base = self.baseline[unit]
        return rate[unit] / base if base > 0 else None

    def _verdict(self, rate: dict | None) -> tuple[str, str]:
        now = self._clock()
        if self.error:
            return "unknown", self.error
        if self._baseline_ends:
            return "measuring", "Bot paused while measuring your normal XP rate. Leave the game as it is."
        if not self._presser.status.running:
            return "off", "The bot is stopped."
        if now - self._last_gain >= STALL_S:
            return "stalled", (
                f"XP hasn't moved for {int((now - self._last_gain) // 60)} min while the bot is on. "
                "The game may be paused behind other windows, or it isn't getting the key presses."
            )
        if rate is None:
            return "checking", "Collecting a couple of minutes of XP readings."
        if rate["pct"] <= 0:
            return "checking", "No XP gained yet."
        if not self.baseline:
            return "rising", "XP is going up. Measure your normal rate to confirm the bot is the reason."
        ratio = self._ratio(rate)
        if ratio is None:
            return "working", "Working: you gain XP with the bot on and none with it off."
        if ratio >= FASTER_RATIO:
            return "working", f"Working: {ratio:.1f}x your normal XP rate."
        return "no_boost", f"XP is only at {ratio:.1f}x your normal rate, so the key presses may not be reaching the game."

    def snapshot(self) -> dict:
        with self._lock:
            rate = self.rate()
            state, message = self._verdict(rate)
            last = self.last
            return {
                "state": state,
                "message": message,
                "note": self.note,
                "level": last.level if last else None,
                "pct": round(last.pct, 2 if last.exact else 0) if last else None,
                "levels_gained": self._levels,
                "gained_pct": round(self._gained_pct, 2),
                "tracked_s": round(self._clock() - self._started),
                "rate": rate,
                "baseline": self.baseline,
                "ratio": self._ratio(rate) if self._presser.status.running else None,
                "measuring_left_s": max(0, round(self._baseline_ends - self._clock())) if self._baseline_ends else None,
            }
