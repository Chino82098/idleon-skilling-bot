import random
import time

from idleon_bot.presser import Presser, next_delay_s
from idleon_bot.settings import Settings


class FakeKeys:
    def __init__(self, window=123, foreground=True):
        self.window = window
        self.foreground = foreground
        self.posted = 0
        self.sent = 0

    def find_window(self, title, exe=""):
        return self.window

    def window_exists(self, hwnd):
        return hwnd == self.window

    def post_ctrl(self, hwnd, hold, method):
        self.posted += 1
        self.method = method

    def send_ctrl(self, hold):
        self.sent += 1

    def focus_swap_ctrl(self, hwnd, hold, settle):
        self.sent += 1
        return True

    def is_foreground(self, hwnd):
        return self.foreground


def fast(**kw):
    base = dict(interval_ms=50, jitter_pct=0, hold_min_ms=10, hold_max_ms=10)
    return Settings(**(base | kw)).validated()


def run_for(presser, seconds):
    presser.start()
    time.sleep(seconds)
    presser.stop()


def test_delay_stays_within_jitter():
    s = Settings(interval_ms=1000, jitter_pct=20)
    rng = random.Random(1)
    delays = [next_delay_s(s, rng) for _ in range(1000)]
    assert min(delays) >= 0.8 and max(delays) <= 1.2
    assert max(delays) - min(delays) > 0.3  # actually random


def test_background_mode_posts_keys():
    keys = FakeKeys()
    p = Presser(lambda: fast(mode="background"), keys=keys)
    run_for(p, 0.3)
    assert keys.posted >= 3 and keys.sent == 0
    assert keys.method == "fake_focus"
    assert p.snapshot()["presses"] == keys.posted


def test_foreground_only_skips_when_game_not_active():
    keys = FakeKeys(foreground=False)
    p = Presser(lambda: fast(mode="foreground_only"), keys=keys)
    run_for(p, 0.3)
    assert keys.sent == 0 and p.snapshot()["skipped"] >= 3


def test_waits_for_missing_window():
    keys = FakeKeys(window=None)
    p = Presser(lambda: fast(), keys=keys)
    p.start()
    time.sleep(0.1)
    snap = p.snapshot()
    p.stop()
    assert not snap["window_found"] and "Waiting" in snap["message"]


def test_timer_stops_presser(monkeypatch):
    keys = FakeKeys()
    p = Presser(lambda: fast(timer_minutes=1), keys=keys)
    p.start()
    time.sleep(0.1)
    p.status.ends_at = time.time()  # pretend the minute is up
    time.sleep(0.2)
    assert not p.status.running and p.status.message == "Timer finished"
    p.stop()


def test_settings_are_clamped():
    s = Settings().update({"interval_ms": 1, "jitter_pct": 500, "mode": "nope", "hotkey": "f9", "bogus": 1})
    assert s.interval_ms == 50 and s.jitter_pct == 90 and s.mode == "background" and s.hotkey == "F9"
