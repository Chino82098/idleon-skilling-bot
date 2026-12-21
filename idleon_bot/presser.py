"""The Ctrl presser: a background thread that presses Ctrl on a randomized interval."""

from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field

from . import winkeys
from .settings import Settings


def next_delay_s(s: Settings, rng: random.Random) -> float:
    """Interval with +/- jitter_pct spread, never below 50 ms."""
    spread = s.interval_ms * s.jitter_pct / 100
    return max(50.0, rng.uniform(s.interval_ms - spread, s.interval_ms + spread)) / 1000


def hold_s(s: Settings, rng: random.Random) -> float:
    return rng.uniform(s.hold_min_ms, s.hold_max_ms) / 1000


@dataclass
class Status:
    running: bool = False
    presses: int = 0
    skipped: int = 0
    started_at: float | None = None
    ends_at: float | None = None
    last_press_at: float | None = None
    message: str = "Stopped"
    window_found: bool = False
    events: list[str] = field(default_factory=list)

    def log(self, text: str) -> None:
        self.events.append(time.strftime("%H:%M:%S ") + text)
        del self.events[:-20]


class Presser:
    def __init__(self, get_settings, keys=winkeys, rng: random.Random | None = None):
        self._get_settings = get_settings  # callable so live edits apply on the next press
        self._keys = keys
        self._rng = rng or random.Random()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.status = Status()

    # ---- control -------------------------------------------------------
    def start(self, ends_at: float | None = None) -> None:
        """Start pressing. ends_at keeps an earlier timer going instead of a new one."""
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            s = self._get_settings()
            now = time.time()
            self.status = Status(
                running=True,
                started_at=now,
                ends_at=ends_at or (now + s.timer_minutes * 60 if s.timer_minutes else None),
                message="Starting",
                events=self.status.events,
            )
            detail = f", {s.bg_method.replace('_', ' ')}" if s.mode == "background" else ""
            self.status.log(f"Started ({s.mode.replace('_', ' ')} mode{detail})")
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="presser", daemon=True)
            self._thread.start()

    def stop(self, reason: str = "Stopped") -> None:
        self._stop.set()
        t = self._thread
        if t and t is not threading.current_thread():
            t.join(timeout=3)
        if self.status.running:
            self.status.log(reason)
        self.status.running = False
        self.status.message = reason

    def toggle(self) -> None:
        if self.status.running:
            self.stop()
        else:
            self.start()

    def snapshot(self) -> dict:
        st = self.status
        now = time.time()
        return {
            "running": st.running,
            "presses": st.presses,
            "skipped": st.skipped,
            "message": st.message,
            "window_found": st.window_found,
            "elapsed_s": round(now - st.started_at) if st.started_at else 0,
            "remaining_s": max(0, round(st.ends_at - now)) if st.ends_at and st.running else None,
            "events": list(reversed(st.events)),
        }

    # ---- worker --------------------------------------------------------
    def _run(self) -> None:
        try:
            self._loop()
        except Exception as exc:  # never let the thread die silently
            self.status.log(f"Error: {exc}")
            self.status.running = False
            self.status.message = f"Error: {exc}"

    def _loop(self) -> None:
        hwnd = None
        target = None
        while not self._stop.is_set():
            s = self._get_settings()
            st = self.status
            if (s.window_title, s.window_exe) != target:  # user picked another window
                target, hwnd = (s.window_title, s.window_exe), None

            if st.ends_at and time.time() >= st.ends_at:
                st.running = False
                st.message = "Timer finished"
                st.log("Timer finished")
                return

            if hwnd is None or not self._keys.window_exists(hwnd):
                hwnd = self._keys.find_window(s.window_title, s.window_exe)
                st.window_found = hwnd is not None
                if hwnd is None:
                    st.message = f'Waiting for a window called "{s.window_title}"'
                    self._stop.wait(2)
                    continue

            hold = hold_s(s, self._rng)
            pressed = True
            if s.mode == "background":
                self._keys.post_ctrl(hwnd, hold, s.bg_method)
            elif s.mode == "focus_swap":
                pressed = self._keys.focus_swap_ctrl(hwnd, hold, s.focus_delay_ms / 1000)
            else:  # foreground_only
                if self._keys.is_foreground(hwnd):
                    self._keys.send_ctrl(hold)
                else:
                    pressed = False

            if pressed:
                st.presses += 1
                st.last_press_at = time.time()
                st.message = "Running"
            else:
                st.skipped += 1
                st.message = (
                    "Paused: game isn't the active window"
                    if s.mode == "foreground_only"
                    else "Windows blocked bringing the game forward"
                )

            self._stop.wait(next_delay_s(s, self._rng))
