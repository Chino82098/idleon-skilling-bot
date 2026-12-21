from types import SimpleNamespace

from idleon_bot.xpread import Reading
from idleon_bot.xptracker import XpTracker


class FakePresser:
    def __init__(self, running=True):
        self.status = SimpleNamespace(running=running, ends_at=None)

    def start(self, ends_at=None):
        self.status = SimpleNamespace(running=True, ends_at=ends_at)

    def stop(self, reason=""):
        self.status.running = False


class World:
    """A pretend game: XP rises by `speed` % per 10 s reading."""

    def __init__(self, tmp_path=None, running=True):
        self.now, self.pct, self.level, self.need = 1000.0, 50.0, 274, 100e15
        self.error, self.exact = None, True
        self.presser = FakePresser(running)
        path = tmp_path / "b.json" if tmp_path else None
        self.tracker = XpTracker(self.read, self.presser, path, clock=lambda: self.now)

    def read(self):
        if self.error:
            raise RuntimeError(self.error)
        return Reading(self.pct, self.level, self.need, self.exact)

    def run(self, minutes, speed):
        for _ in range(int(minutes * 6)):
            self.now += 10
            self.pct += speed(self.presser.status.running) if callable(speed) else speed
            if self.pct >= 100:
                self.pct -= 100
                self.level += 1
            self.tracker.tick()
        return self.tracker.snapshot()


def test_rate_and_rising_without_baseline():
    s = World().run(5, 0.1)
    assert s["state"] == "rising" and abs(s["rate"]["pct"] - 36) < 0.5
    assert abs(s["rate"]["xp"] - 36e15) < 1e15


def test_baseline_pauses_bot_then_confirms_boost(tmp_path):
    w = World(tmp_path)
    w.run(3, 0.1)
    w.presser.status.ends_at = 9999
    w.tracker.start_baseline()
    assert not w.presser.status.running
    speed = lambda bot: 0.1 if bot else 0.02
    assert w.run(4, speed)["state"] == "measuring"
    w.run(2, speed)
    assert w.presser.status.running and w.presser.status.ends_at == 9999
    s = w.run(5, speed)
    assert s["state"] == "working" and 4.5 < s["ratio"] < 5.5
    assert World(tmp_path).tracker.baseline  # survives a restart


def test_no_boost_when_keys_do_not_land(tmp_path):
    w = World(tmp_path)
    w.tracker.start_baseline()
    w.run(6, 0.02)
    assert w.run(5, 0.02)["state"] == "no_boost"


def test_baseline_does_not_restart_a_finished_timer():
    w = World()
    w.presser.status.ends_at = w.now + 60
    w.tracker.start_baseline()
    w.run(6, 0.02)
    assert not w.presser.status.running


def test_zero_baseline_counts_as_working(tmp_path):
    w = World(tmp_path)
    w.tracker.start_baseline()
    w.run(6, 0)
    s = w.run(5, 0.1)
    assert s["state"] == "working" and s["ratio"] is None


def test_stall():
    w = World()
    assert w.run(4, 0.1)["state"] == "rising"
    assert w.run(4, 0)["state"] != "stalled"
    assert w.run(2, 0)["state"] == "stalled"


def test_level_up_and_new_xp_requirement():
    w = World()
    w.pct = 99
    w.tracker.tick()
    w.now += 10
    w.pct, w.level, w.need = 1, 275, 110e15
    w.tracker.tick()
    s = w.tracker.snapshot()
    assert s["levels_gained"] == 1 and s["gained_pct"] == 2
    assert abs(w.tracker._gained_xp - 2.1e15) < 1e12


def test_misread_level_is_harmless():
    w = World()
    w.run(1, 0.1)
    w.level = 214
    w.run(0.2, 0.1)
    w.level = 274
    s = w.run(1, 0.1)
    assert s["levels_gained"] == 0 and s["level"] == 274 and s["note"] is None


def test_character_switch_starts_over():
    w = World()
    w.run(3, 0.1)
    w.pct, w.level = 20, 90
    s = w.run(0.2, 0)
    assert s["gained_pct"] == 0 and "another character" in s["note"]


def test_single_unreadable_text_frame_is_skipped():
    w = World()
    w.run(1, 0.1)
    w.exact, true_pct = False, w.pct
    w.pct += 1.0
    w.run(0.2, 0)
    w.exact, w.pct = True, true_pct
    assert w.run(1, 0.1)["gained_pct"] < 1.2


def test_unreadable_reports_reason_and_is_not_a_stall():
    w = World()
    w.error = "The game is minimized"
    s = w.run(10, 0)
    assert s["state"] == "unknown" and "minimized" in s["message"]
    w.error = None
    assert w.run(1, 0)["state"] != "stalled"
