"""End-to-end check of the in-app updater, run on Windows CI.

Builds nothing itself: expects dist/old/IdleonBot.exe (version 1.0.0) and
dist/new/IdleonBot.exe (version 9.9.9). It serves a fake "latest release" for
the new exe, starts the old exe, clicks Update through the API, and checks that
the new version comes up in place and the leftover files are cleaned up.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = "http://127.0.0.1:8765"
FAKE = 8777


def get(path):
    with urllib.request.urlopen(APP + path, timeout=5) as r:
        return json.load(r)


def wait_for_version(want, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            v = get("/api/status")["version"]
            if v == want:
                return
        except Exception:
            pass
        time.sleep(1)
    raise SystemExit(f"FAIL: app never reported version {want}")


def main():
    release_dir = ROOT / "dist" / "fake-release"
    release_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "dist" / "new" / "IdleonBot.exe", release_dir / "IdleonBot.exe")
    (release_dir / "latest.json").write_text(json.dumps({
        "tag_name": "v9.9.9",
        "body": "test",
        "assets": [{"name": "IdleonBot.exe", "browser_download_url": f"http://127.0.0.1:{FAKE}/IdleonBot.exe"}],
    }))
    handler = partial(SimpleHTTPRequestHandler, directory=str(release_dir))
    fake = ThreadingHTTPServer(("127.0.0.1", FAKE), handler)
    threading.Thread(target=fake.serve_forever, daemon=True).start()

    install = ROOT / "dist" / "install"
    shutil.rmtree(install, ignore_errors=True)
    install.mkdir(parents=True)
    exe = install / "IdleonBot.exe"
    shutil.copy(ROOT / "dist" / "old" / "IdleonBot.exe", exe)

    env = os.environ | {
        "IDLEONBOT_RELEASES_URL": f"http://127.0.0.1:{FAKE}/latest.json",
        "IDLEONBOT_NO_BROWSER": "1",
        "APPDATA": str(install),
    }
    subprocess.Popen([str(exe)], cwd=install, env=env)
    wait_for_version("1.0.0")
    print("old version running")

    upd = get("/api/update")
    assert upd["available"] and upd["can_self_update"], upd
    req = urllib.request.Request(APP + "/api/update/apply", method="POST", data=b"")
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)
    assert res["ok"], res
    print("update applied, waiting for restart")

    wait_for_version("9.9.9")
    print("new version running in place")

    deadline = time.time() + 30
    leftovers = []
    while time.time() < deadline:
        leftovers = sorted(p.name for p in install.glob("IdleonBot*.exe"))
        if leftovers == ["IdleonBot.exe"]:
            break
        time.sleep(1)
    subprocess.run(["taskkill", "/F", "/IM", "IdleonBot.exe"], capture_output=True)
    if leftovers != ["IdleonBot.exe"]:
        raise SystemExit(f"FAIL: leftover files {leftovers}")
    print("PASS: updated in place, no leftover files")


if __name__ == "__main__":
    sys.exit(main())
