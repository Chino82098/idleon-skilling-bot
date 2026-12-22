"""User settings, saved as JSON in %APPDATA%\\IdleonSkilling\\settings.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

MODES = ("background", "focus_swap", "foreground_only")
BG_METHODS = ("fake_focus", "post", "send")


@dataclass
class Settings:
    interval_ms: int = 1000        # time between presses
    jitter_pct: int = 15           # +/- random spread on the interval
    hold_min_ms: int = 40          # how long Ctrl stays down, randomized between min and max
    hold_max_ms: int = 90
    timer_minutes: int = 0         # 0 = run until stopped
    mode: str = "background"
    bg_method: str = "fake_focus"  # how background mode delivers the key, see winkeys.post_ctrl
    focus_delay_ms: int = 150      # focus swap: wait after focusing the game and after pressing
    window_title: str = "IdleOn"   # matched case-insensitively against window titles
    window_exe: str = ""           # program file name of the window picked on the dashboard, if any
    hotkey: str = "F8"             # global start/stop key

    def validated(self) -> "Settings":
        s = Settings(**asdict(self))
        s.interval_ms = max(50, min(int(s.interval_ms), 600_000))
        s.jitter_pct = max(0, min(int(s.jitter_pct), 90))
        s.hold_min_ms = max(10, min(int(s.hold_min_ms), 1000))
        s.hold_max_ms = max(s.hold_min_ms, min(int(s.hold_max_ms), 1000))
        s.timer_minutes = max(0, min(int(s.timer_minutes), 24 * 60))
        if s.mode not in MODES:
            s.mode = "background"
        if s.bg_method not in BG_METHODS:
            s.bg_method = "fake_focus"
        s.focus_delay_ms = max(0, min(int(s.focus_delay_ms), 2000))
        s.window_title = (str(s.window_title).strip() or "IdleOn")[:200]
        s.window_exe = str(s.window_exe).strip()[:100]
        s.hotkey = str(s.hotkey).upper() if str(s.hotkey).upper() in HOTKEYS else "F8"
        return s

    def update(self, data: dict) -> "Settings":
        known = {f.name for f in fields(self)}
        merged = asdict(self) | {k: v for k, v in data.items() if k in known}
        return Settings(**merged).validated()


HOTKEYS = tuple(f"F{i}" for i in range(1, 13))


def _folders() -> tuple[Path, Path]:
    """The settings folder, and the one used up to v1.0.6 when the app was called IdleonBot."""
    base = Path(os.environ.get("APPDATA") or Path.home())
    return base / "IdleonSkilling", base / "IdleonBot"


def migrate_old_folder() -> None:
    """Carry settings and the measured normal XP rate over from the old folder."""
    new, old = _folders()
    if old.is_dir() and not new.exists():
        try:
            old.rename(new)
        except OSError:
            pass  # settings_path keeps using the old folder; retried on next start


def settings_path() -> Path:
    new, old = _folders()
    return (old if old.is_dir() and not new.exists() else new) / "settings.json"


def load(path: Path | None = None) -> Settings:
    path = path or settings_path()
    try:
        data = json.loads(path.read_text("utf-8"))
        return Settings().update(data)
    except (OSError, ValueError, TypeError):
        return Settings()


def save(s: Settings, path: Path | None = None) -> None:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(s), indent=2), "utf-8")
