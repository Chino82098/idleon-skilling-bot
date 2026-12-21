"""Entry point: start the dashboard server and open it in the browser."""

from __future__ import annotations

import sys
import webbrowser

from . import updater
from .server import HOST, PORT, make_server
from .version import __version__


def main() -> None:
    after_update = "--after-update" in sys.argv
    updater.cleanup_old_exe()

    try:
        server = make_server()
    except OSError:
        print(f"Port {PORT} is busy. Is IdleonBot already running? Opening the dashboard instead.")
        webbrowser.open(f"http://{HOST}:{PORT}/")
        return

    url = f"http://{HOST}:{PORT}/"
    print(f"IdleonBot {__version__} running at {url}")
    print("Close this window to stop the bot.")
    if not after_update:  # after an update the open dashboard tab reloads itself
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
