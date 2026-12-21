"""Shared state for the running app: settings, the presser and the global hotkey."""

from __future__ import annotations

import threading
from dataclasses import asdict

from . import settings as settings_mod
from . import winkeys
from .presser import Presser


class AppState:
    def __init__(self):
        self._lock = threading.Lock()
        self.settings = settings_mod.load()
        self.presser = Presser(lambda: self.settings)
        self.hotkey_error: str | None = None
        self._hotkey_stop: threading.Event | None = None
        self._start_hotkey()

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
