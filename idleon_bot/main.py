"""Entry point: start the dashboard server and open it in the browser."""

from __future__ import annotations

import os
import sys
import threading
import webbrowser

from . import capture, updater
from .server import HOST, PORT, make_server
from .version import __version__


def self_check() -> None:
    """Used by the build to prove the packaged exe includes working text recognition."""
    from . import winocr
    from .xpread import Frame

    winocr.recognize(Frame(200, 100, b"\xff" * 200 * 100 * 4))
    print("Self check passed.")


def main() -> None:
    if "--self-check" in sys.argv:
        return self_check()
    after_update = "--after-update" in sys.argv
    capture.enable_dpi_awareness()
    threading.Thread(target=updater.cleanup_old_exe, daemon=True).start()

    try:
        server = make_server()
    except OSError:
        print(f"Port {PORT} is busy. Is IdleonBot already running? Opening the dashboard instead.")
        webbrowser.open(f"http://{HOST}:{PORT}/")
        return

    url = f"http://{HOST}:{PORT}/"
    print(f"IdleonBot {__version__} running at {url}")
    print("Close this window to stop the bot.")
    if not after_update and not os.environ.get("IDLEONBOT_NO_BROWSER"):  # after an update the open dashboard tab reloads itself
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
