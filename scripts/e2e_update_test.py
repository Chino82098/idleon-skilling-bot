"""End-to-end check of the in-app updater, run on Windows CI.

Builds nothing itself: expects dist/old/IdleonSkilling.exe (version 1.0.0),
dist/new/IdleonSkilling.exe (version 9.9.9) and dist/legacy/IdleonBot.exe (the
published v1.0.6, from before the rename). It serves a fake "latest release" for
the new exe, starts each old exe, clicks Update through the API, and checks that
the new version comes up as IdleonSkilling.exe with settings kept and no
leftover files.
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


def click_update_and_check(old_exe, old_version, old_folder):
    print(f"--- {old_exe.name} {old_version}")
    install = ROOT / "dist" / "install"
    shutil.rmtree(install, ignore_errors=True)
    install.mkdir(parents=True)
    exe = install / old_exe.name
    shutil.copy(old_exe, exe)
    (install / old_folder).mkdir()
    (install / old_folder / "settings.json").write_text(json.dumps({"interval_ms": 4321}))

    env = os.environ | {
        "IDLEONBOT_RELEASES_URL": f"http://127.0.0.1:{FAKE}/latest.json",
        "IDLEONBOT_NO_BROWSER": "1",
        "APPDATA": str(install),
    }
    subprocess.Popen([str(exe)], cwd=install, env=env)
    wait_for_version(old_version)
    print("old version running")

    upd = get("/api/update")
    assert upd["available"] and upd["can_self_update"], upd
    req = urllib.request.Request(APP + "/api/update/apply", method="POST", data=b"")
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)
    assert res["ok"], res
    print("update applied, waiting for restart")

    wait_for_version("9.9.9")
    print("new version running")

    deadline = time.time() + 30
    exes = []
    while time.time() < deadline:
        exes = sorted(p.name for p in install.glob("Idleon*.exe"))
        if exes == ["IdleonSkilling.exe"]:
            break
        time.sleep(1)
    subprocess.run(["taskkill", "/F", "/IM", "IdleonSkilling.exe"], capture_output=True)
    subprocess.run(["taskkill", "/F", "/IM", "IdleonBot.exe"], capture_output=True)
    time.sleep(2)  # let Windows release the exe and the port
    if exes != ["IdleonSkilling.exe"]:
        raise SystemExit(f"FAIL: expected only IdleonSkilling.exe, found {exes}")
    settings = json.loads((install / "IdleonSkilling" / "settings.json").read_text())
    if settings["interval_ms"] != 4321 or (install / "IdleonBot").exists():
        raise SystemExit("FAIL: settings were not carried over")
    print("PASS: updated, settings kept, no leftover files")


def main():
    dist = ROOT / "dist"
    release_dir = dist / "fake-release"
    release_dir.mkdir(parents=True, exist_ok=True)
    # Same two files as release.yml publishes.
    names = ("IdleonSkilling.exe", "IdleonBot.exe")
    for name in names:
        shutil.copy(dist / "new" / "IdleonSkilling.exe", release_dir / name)
    (release_dir / "latest.json").write_text(json.dumps({
        "tag_name": "v9.9.9",
        "body": "test",
        "assets": [{"name": n, "browser_download_url": f"http://127.0.0.1:{FAKE}/{n}"} for n in names],
    }))
    handler = partial(SimpleHTTPRequestHandler, directory=str(release_dir))
    fake = ThreadingHTTPServer(("127.0.0.1", FAKE), handler)
    threading.Thread(target=fake.serve_forever, daemon=True).start()

    click_update_and_check(dist / "old" / "IdleonSkilling.exe", "1.0.0", "IdleonSkilling")
    click_update_and_check(dist / "legacy" / "IdleonBot.exe", "1.0.6", "IdleonBot")


if __name__ == "__main__":
    sys.exit(main())
