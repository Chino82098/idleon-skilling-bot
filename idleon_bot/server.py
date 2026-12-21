"""Local web server for the dashboard. Only listens on 127.0.0.1."""

from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import updater
from .app_state import AppState
from .version import __version__

HOST = "127.0.0.1"
PORT = 8765


def web_dir() -> Path:
    # PyInstaller unpacks bundled data into sys._MEIPASS.
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return base / "web" if (base / "web").is_dir() else Path(__file__).parent / "web"


class Handler(BaseHTTPRequestHandler):
    server: "DashboardServer"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data).encode(), "application/json")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, (web_dir() / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/status":
            self._json({"version": __version__, "frozen": updater.is_frozen()})
        elif self.path == "/api/update":
            self._json(updater.check_for_update().to_dict())
        elif self.path == "/api/presser":
            self._json(self.server.state.status())
        elif self.path == "/api/settings":
            self._json(self.server.state.settings_dict())
        elif self.path == "/api/window":
            self._json(self.server.state.window_info())
        elif self.path == "/api/xp":
            self._json(self.server.state.xp.snapshot())
        elif self.path.split("?")[0] == "/api/xp/picture.bmp":
            try:
                self._send(200, self.server.state.grab_game().to_bmp(), "image/bmp")
            except Exception as exc:
                self._json({"error": str(exc)}, 503)
        elif self.path == "/api/windows":
            self._json(self.server.state.list_windows())
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        # Reject cross-site requests: only the dashboard itself may trigger actions.
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://{HOST}:{PORT}", f"http://localhost:{PORT}"):
            return self._json({"error": "forbidden"}, 403)

        state = self.server.state
        if self.path == "/api/presser/start":
            state.presser.start()
            return self._json(state.status())
        if self.path == "/api/presser/stop":
            state.presser.stop()
            return self._json(state.status())
        if self.path == "/api/xp/baseline":
            state.xp.start_baseline()
            return self._json(state.xp.snapshot())
        if self.path == "/api/xp/baseline/cancel":
            state.xp.cancel_baseline()
            return self._json(state.xp.snapshot())
        if self.path == "/api/xp/reset":
            state.xp.reset()
            return self._json(state.xp.snapshot())
        if self.path == "/api/settings":
            try:
                length = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(min(length, 10_000)) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("expected an object")
                return self._json(state.update_settings(data))
            except (ValueError, TypeError) as exc:
                return self._json({"error": f"Bad settings: {exc}"}, 400)

        if self.path == "/api/update/apply":
            info = updater.check_for_update()
            if not info.available or not info.download_url:
                return self._json({"ok": False, "error": info.error or "No update available."}, 400)
            try:
                updater.apply_update(info.download_url)
            except Exception as exc:
                return self._json({"ok": False, "error": str(exc)}, 500)
            state.presser.stop("Stopped for update")
            self._json({"ok": True, "version": info.latest})
            self.server.request_exit()
        else:
            self._json({"error": "not found"}, 404)


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second copy bind the same port while the
    # first is still running, so turn it off there.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.state = AppState()

    def request_exit(self) -> None:
        # Shut down from another thread; shutdown() blocks until serve_forever returns.
        threading.Thread(target=self.shutdown, daemon=True).start()


def make_server(retry_seconds: float = 15) -> DashboardServer:
    """Bind the port, retrying while a previous copy (e.g. mid-update) releases it."""
    deadline = time.monotonic() + retry_seconds
    while True:
        try:
            return DashboardServer((HOST, PORT), Handler)
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)
