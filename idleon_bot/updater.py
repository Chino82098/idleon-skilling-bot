"""Checks GitHub releases for a newer IdleonSkilling.exe and swaps it in.

Flow when the user clicks Update:
  1. Download the new exe next to the running one as IdleonSkilling.new.exe.
  2. Rename the running exe to IdleonSkilling.old.exe (Windows allows renaming a
     running exe, just not deleting or overwriting it).
  3. Move the new exe into the original name, start it, and exit.
  4. The new process deletes IdleonSkilling.old.exe on startup.

The app was called IdleonBot up to v1.0.6. Those versions only look for a release
file named IdleonBot.exe and install it under that name, so each release still
carries a copy with the old name, and rename_from_old_name() finishes the job.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .version import __version__

REPO = "Chino82098/idleon-skilling-bot"
# The override lets the end-to-end update test point at a local fake release.
LATEST_URL = os.environ.get("IDLEONBOT_RELEASES_URL") or f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_NAME = "IdleonSkilling.exe"
OLD_EXE_NAME = "IdleonBot.exe"  # the app's name up to v1.0.6
USER_AGENT = "idleon-skilling-bot-updater"


def parse_version(text: str) -> tuple[int, ...] | None:
    """'v1.0.12' -> (1, 0, 12). Returns None for dev or malformed versions."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", text.strip())
    if not m:
        return None
    return tuple(int(p) for p in m.group(1).split("."))


def is_newer(remote: str, local: str) -> bool:
    r, l = parse_version(remote), parse_version(local)
    if r is None or l is None:
        return False
    width = max(len(r), len(l))
    return r + (0,) * (width - len(r)) > l + (0,) * (width - len(l))


def is_frozen() -> bool:
    """True when running as the packaged exe rather than from source."""
    return bool(getattr(sys, "frozen", False))


@dataclass
class UpdateInfo:
    current: str
    latest: str | None = None
    available: bool = False
    download_url: str | None = None
    notes: str = ""
    can_self_update: bool = False
    error: str | None = None

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _get_json(url: str, timeout: float = 10) -> dict:
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def check_for_update() -> UpdateInfo:
    info = UpdateInfo(current=__version__, can_self_update=is_frozen())
    try:
        release = _get_json(LATEST_URL)
    except Exception as exc:  # network down, repo private, rate limited...
        info.error = f"Could not reach GitHub: {exc}"
        return info

    info.latest = release.get("tag_name")
    info.notes = release.get("body") or ""
    for asset in release.get("assets", []):
        if asset.get("name") == ASSET_NAME:
            info.download_url = asset.get("browser_download_url")
    info.available = bool(info.latest and info.download_url and is_newer(info.latest, __version__))
    return info


def cleanup_old_exe() -> None:
    """Remove the exe left behind by the previous update, if any."""
    if not is_frozen():
        return
    exe = Path(sys.executable)
    names = ("IdleonSkilling.old.exe", "IdleonSkilling.new.exe", "IdleonBot.old.exe", "IdleonBot.new.exe")
    for leftover in map(exe.with_name, names):
        for _ in range(20):  # the old copy may take a moment to exit
            try:
                leftover.unlink(missing_ok=True)
                break
            except OSError:
                time.sleep(0.5)


def apply_update(download_url: str) -> None:
    """Download the new exe, swap it in and launch it. Caller should exit afterwards."""
    if not is_frozen():
        raise RuntimeError("Self-update only works from the packaged IdleonSkilling.exe.")

    exe = Path(sys.executable)
    new = exe.with_name("IdleonSkilling.new.exe")
    old = exe.with_name("IdleonSkilling.old.exe")

    req = urllib.request.Request(download_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp, open(new, "wb") as out:
        while chunk := resp.read(1 << 16):
            out.write(chunk)

    old.unlink(missing_ok=True)
    os.replace(exe, old)
    try:
        os.replace(new, exe)
    except OSError:
        os.replace(old, exe)  # put the original back so the user is not left without an app
        raise

    _launch(exe, after_update=True)


def rename_from_old_name(after_update: bool) -> bool:
    """If running as IdleonBot.exe, rename to IdleonSkilling.exe and start that.

    Returns True when the renamed copy was started and this one should exit. It
    restarts because a one-file exe keeps loading modules from its original path.
    """
    if not is_frozen():
        return False
    exe = Path(sys.executable)
    if exe.name.lower() != OLD_EXE_NAME.lower():
        return False
    renamed = exe.with_name(ASSET_NAME)
    if renamed.exists():
        return False
    try:
        os.rename(exe, renamed)
    except OSError:
        return False  # keep working under the old name
    try:
        _launch(renamed, after_update)
    except OSError:
        os.rename(renamed, exe)
        return False
    return True


def _launch(exe: Path, after_update: bool) -> None:
    if after_update:
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)  # closing the console is how the user stops the app
    subprocess.Popen(
        [str(exe)] + (["--after-update"] if after_update else []),
        cwd=str(exe.parent),
        env=relaunch_env(),
        creationflags=flags,
        close_fds=True,
    )


def relaunch_env() -> dict:
    """Environment for starting a fresh copy of the exe.

    A PyInstaller one-file exe passes its unpack folder to child processes
    through environment variables. Without this reset the new version would
    try to run from the old version's temp folder, which is deleted as soon as
    the old version exits, and crash on start.
    """
    env = os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env
