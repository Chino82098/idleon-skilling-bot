"""Shared state for the running app: settings, the presser and the global hotkey."""

from __future__ import annotations

import threading
from dataclasses import asdict

from . import capture, winkeys, xpread
from . import settings as settings_mod
from .presser import Presser
from .xptracker import XpTracker


class AppState:
    def __init__(self):
        self._lock = threading.Lock()
        self.settings = settings_mod.load()
        self.presser = Presser(lambda: self.settings)
        self.hotkey_error: str | None = None
        self._hotkey_stop: threading.Event | None = None
        self._last_picture: int | None = None
        self.xp = XpTracker(self._read_xp, self.presser, settings_mod.settings_path().with_name("xp_baseline.json"))
        self._start_hotkey()
        if winkeys.IS_WINDOWS:
            threading.Thread(target=self.xp.run_forever, name="xp", daemon=True).start()

    # ---- reading the game ---------------------------------------------
    def grab_game(self) -> xpread.Frame:
        if not winkeys.IS_WINDOWS:
            raise RuntimeError("Reading the game only works on Windows.")
        hwnd = winkeys.find_window(self.settings.window_title, self.settings.window_exe)
        if hwnd is None:
            raise RuntimeError("Can't find the game window. Pick it below.")
        if capture.is_minimized(hwnd):
            raise RuntimeError("The game is minimized, so XP can't be read. Restore it; it can sit behind other windows.")
        frame = capture.grab(hwnd)
        if frame is None:
            raise RuntimeError("Windows couldn't take a picture of the game window.")
        return frame

    def _read_xp(self) -> xpread.Reading:
        frame = self.grab_game()
        # The game is always animating, so two identical pictures 10 s apart mean it isn't running.
        picture, previous = hash(frame.data), self._last_picture
        self._last_picture = picture
        if picture == previous:
            raise RuntimeError(
                "The game has stopped drawing, probably because other windows cover it completely. "
                "Leave a strip of it visible so it keeps running."
            )
        reading = xpread.read(frame)
        if reading is None:
            raise RuntimeError("Can't see the XP bar. Make sure the bar at the bottom of the game is showing.")
        return reading

    def settings_dict(self) -> dict:
        return asdict(self.settings) | {"modes": list(settings_mod.MODES), "hotkeys": list(settings_mod.HOTKEYS)}

    def window_info(self) -> dict:
        if not winkeys.IS_WINDOWS:
            return {"found": False, "error": "Not running on Windows."}
        hwnd = winkeys.find_window(self.settings.window_title, self.settings.window_exe)
        if hwnd is None:
            return {"found": False, "error": f'No game window called "{self.settings.window_title}". Pick it from the list below.'}
        return {"found": True} | winkeys.window_info(hwnd)

    def list_windows(self) -> list[dict]:
        if not winkeys.IS_WINDOWS:
            return []
        return [
            {"title": w["title"], "exe": winkeys._exe_name(w["exe"]), "likely_not_game": winkeys.is_not_game(w)}
            for w in winkeys.list_windows()
        ]

    def update_settings(self, data: dict) -> dict:
        with self._lock:
            old_hotkey = self.settings.hotkey
            self.settings = self.settings.update(data)
            settings_mod.save(self.settings)
        if self.settings.hotkey != old_hotkey:
            self._start_hotkey()
        return self.settings_dict()

    def status(self) -> dict:
        return self.presser.snapshot() | {"hotkey": self.settings.hotkey, "hotkey_error": self.hotkey_error}

    # ---- global hotkey ------------------------------------------------
    def _start_hotkey(self) -> None:
        if self._hotkey_stop:
            self._hotkey_stop.set()
        if not winkeys.IS_WINDOWS:
            return
        stop = threading.Event()
        self._hotkey_stop = stop
        self.hotkey_error = None
        key = self.settings.hotkey

        def run():
            try:
                winkeys.hotkey_loop(key, self.presser.toggle, stop)
            except OSError as exc:
                self.hotkey_error = str(exc)

        threading.Thread(target=run, name="hotkey", daemon=True).start()
