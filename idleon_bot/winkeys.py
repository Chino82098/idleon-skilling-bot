"""Windows-only helpers for finding the game window and sending Ctrl to it.

Three ways to send the key, picked in the dashboard:
  background       PostMessage WM_KEYDOWN/WM_KEYUP straight to the game window.
                   You keep using the PC. Some games ignore posted keys.
  focus_swap       Bring the game to the front for a split second, press Ctrl
                   with SendInput, then give focus back to whatever you had.
  foreground_only  Press Ctrl with SendInput only while the game is already the
                   active window; skip the press otherwise.
"""

from __future__ import annotations

import ctypes
import sys
import time

IS_WINDOWS = sys.platform == "win32"

VK_CONTROL = 0x11
VK_F1 = 0x70
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_HOTKEY = 0x0312
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
SW_RESTORE = 9
MAPVK_VK_TO_VSC = 0

if IS_WINDOWS:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumChildWindows.argtypes = [wintypes.HWND, WNDENUMPROC, wintypes.LPARAM]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT
    ]
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD


class NotOnWindows(RuntimeError):
    pass


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise NotOnWindows("Sending keys only works on Windows.")


def _text(fn, hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    fn(hwnd, buf, 256)
    return buf.value


# Windows that can contain "IdleOn" in their title but are never the game:
# the bot's own console, the dashboard tab, editors and file explorers.
NOT_GAME_CLASSES = {"CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass", "CabinetWClass"}
NOT_GAME_EXES = {
    "windowsterminal.exe", "openconsole.exe", "conhost.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
    "explorer.exe", "code.exe", "notepad.exe", "discord.exe", "idleonskilling.exe", "idleonbot.exe",
    "python.exe", "pythonw.exe",
    # Chat and AI apps where this project gets discussed, e.g. "Idleon Skilling Bot — Claude".
    "claude.exe", "chatgpt.exe", "slack.exe", "ms-teams.exe", "teams.exe", "telegram.exe", "whatsapp.exe",
}


def _exe_name(path: str) -> str:
    return path.replace("/", "\\").rsplit("\\", 1)[-1].lower()


def is_not_game(win: dict) -> bool:
    return win["class"] in NOT_GAME_CLASSES or _exe_name(win["exe"]) in NOT_GAME_EXES


def pick_window(windows: list[dict], title: str, exe: str = "") -> dict | None:
    """Choose the game window from a list of {hwnd, title, class, exe} dicts.

    If the user picked a window on the dashboard, exe is that program's file
    name and wins. Otherwise skip consoles, browsers and the like, and prefer an
    exact title match over a partial one.
    """
    want = title.strip().lower()
    exe = exe.strip().lower()
    if exe:
        same_exe = [w for w in windows if _exe_name(w["exe"]) == exe]
        exact = [w for w in same_exe if w["title"].strip().lower() == want]
        if exact or same_exe:
            return (exact or same_exe)[0]
    candidates = [w for w in windows if not is_not_game(w)]
    exact = [w for w in candidates if w["title"].strip().lower() == want]
    partial = [w for w in candidates if want and want in w["title"].lower()]
    hits = exact or partial
    return hits[0] if hits else None


def _process_exe(hwnd: int) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = wintypes.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


def list_windows() -> list[dict]:
    """All visible top-level windows that have a title, front to back."""
    _require_windows()
    out: list[dict] = []

    @WNDENUMPROC
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = _text(user32.GetWindowTextW, hwnd)
            if title.strip():
                out.append({
                    "hwnd": hwnd,
                    "title": title,
                    "class": _text(user32.GetClassNameW, hwnd),
                    "exe": _process_exe(hwnd),
                })
        return True

    user32.EnumWindows(cb, 0)
    return out


def find_window(title: str, exe: str = "") -> int | None:
    """Return the game window's handle, or None. See pick_window."""
    win = pick_window(list_windows(), title, exe)
    return win["hwnd"] if win else None


def _input_targets(hwnd: int) -> list[int]:
    """The window plus any Chromium render child, which is where Electron games read keys."""
    targets = [hwnd]

    @WNDENUMPROC
    def cb(child, _):
        if _text(user32.GetClassNameW, child) == "Chrome_RenderWidgetHostHWND":
            targets.append(child)
        return True

    user32.EnumChildWindows(hwnd, cb, 0)
    return targets


def _key_lparam(up: bool) -> int:
    scan = user32.MapVirtualKeyW(VK_CONTROL, MAPVK_VK_TO_VSC)
    lp = 1 | (scan << 16)
    if up:
        lp |= (1 << 30) | (1 << 31)
    return lp


BACKGROUND_METHODS = ("fake_focus", "post", "send")

WM_ACTIVATE = 0x0006
WM_SETFOCUS = 0x0007
WM_ACTIVATEAPP = 0x001C
WM_NCACTIVATE = 0x0086
WA_ACTIVE = 1


def _fake_focus(hwnd: int, targets: list[int]) -> None:
    """Tell the window it is active without actually bringing it forward.

    Chromium-based games (Electron/NW.js) drop key events, and many HTML5
    engines clear held keys, while the page thinks it doesn't have focus. These
    messages make the page believe it is focused. Windows doesn't send it a
    "lost focus" message afterwards because it never really had focus.
    """
    user32.SendMessageW(hwnd, WM_ACTIVATEAPP, 1, 0)
    user32.SendMessageW(hwnd, WM_NCACTIVATE, 1, 0)
    user32.SendMessageW(hwnd, WM_ACTIVATE, WA_ACTIVE, 0)
    for t in targets:
        user32.SendMessageW(t, WM_SETFOCUS, 0, 0)


def post_ctrl(hwnd: int, hold_s: float, method: str = "fake_focus") -> None:
    """Background mode: deliver Ctrl to the window without bringing it forward.

    method:
      fake_focus  make the window think it's focused, then post the key
      post        just post the key messages (works for simple Win32 games)
      send        like fake_focus but delivers the key synchronously with SendMessage
    """
    _require_windows()
    targets = _input_targets(hwnd)
    if method in ("fake_focus", "send"):
        _fake_focus(hwnd, targets)
    deliver = user32.SendMessageW if method == "send" else user32.PostMessageW
    for t in targets:
        deliver(t, WM_KEYDOWN, VK_CONTROL, _key_lparam(up=False))
    time.sleep(hold_s)
    for t in targets:
        deliver(t, WM_KEYUP, VK_CONTROL, _key_lparam(up=True))


def window_info(hwnd: int) -> dict:
    """Details about the game window, shown in the dashboard to help debug input."""
    _require_windows()
    exe = _process_exe(hwnd)

    children: list[str] = []

    @WNDENUMPROC
    def cb(child, _):
        if len(children) < 30:
            children.append(_text(user32.GetClassNameW, child))
        return True

    user32.EnumChildWindows(hwnd, cb, 0)
    return {
        "title": _text(user32.GetWindowTextW, hwnd),
        "class": _text(user32.GetClassNameW, hwnd),
        "exe": exe,
        "children": children,
        "foreground": user32.GetForegroundWindow() == hwnd,
        "minimized": bool(user32.IsIconic(hwnd)),
    }


def _send_input_ctrl(up: bool) -> None:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=VK_CONTROL, wScan=0, dwFlags=KEYEVENTF_KEYUP if up else 0, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def send_ctrl(hold_s: float) -> None:
    """Press Ctrl as if on the real keyboard (goes to the active window)."""
    _require_windows()
    _send_input_ctrl(up=False)
    time.sleep(hold_s)
    _send_input_ctrl(up=True)


def is_foreground(hwnd: int) -> bool:
    _require_windows()
    return user32.GetForegroundWindow() == hwnd


def _force_foreground(hwnd: int) -> bool:
    """SetForegroundWindow is often refused for background apps; borrowing the
    foreground thread's input queue for a moment gets around that."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    fg = user32.GetForegroundWindow()
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = kernel32.GetCurrentThreadId()
    attached = bool(fg_thread and fg_thread != me and user32.AttachThreadInput(me, fg_thread, True))
    try:
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, fg_thread, False)
    return user32.GetForegroundWindow() == hwnd


def focus_swap_ctrl(hwnd: int, hold_s: float, settle_s: float = 0.15) -> bool:
    """Bring the game forward, press Ctrl, then hand focus back. Returns False if
    Windows wouldn't let the game come to the front."""
    _require_windows()
    previous = user32.GetForegroundWindow()
    if previous == hwnd:
        send_ctrl(hold_s)
        return True
    if not _force_foreground(hwnd):
        return False
    time.sleep(settle_s)  # give the game a few frames to notice it has focus
    send_ctrl(hold_s)
    time.sleep(settle_s)  # and to process the key before it loses focus again
    if previous and user32.IsWindow(previous):
        _force_foreground(previous)
    return True


def window_exists(hwnd: int) -> bool:
    _require_windows()
    return bool(user32.IsWindow(hwnd))


def hotkey_loop(key_name: str, on_press, stop_event) -> None:
    """Block on a global hotkey (F1-F12) and call on_press each time it's hit.

    Run in its own thread. Returns soon after stop_event is set."""
    _require_windows()
    vk = VK_F1 + int(key_name[1:]) - 1
    hotkey_id = 1
    if not user32.RegisterHotKey(None, hotkey_id, 0x4000, vk):  # MOD_NOREPEAT
        raise OSError(f"{key_name} is already used as a hotkey by another app.")
    PM_REMOVE = 1
    msg = wintypes.MSG()
    try:
        while not stop_event.is_set():
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_HOTKEY and msg.wParam == hotkey_id:
                    on_press()
            time.sleep(0.05)
    finally:
        user32.UnregisterHotKey(None, hotkey_id)
