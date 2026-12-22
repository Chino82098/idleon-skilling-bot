import sys
import time

import pytest

from idleon_bot import winkeys

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows API")


@windows_only
def test_find_window_returns_none_for_missing_title():
    assert winkeys.find_window("no window is called this 8f3a1c") is None


@windows_only
def test_key_lparam_sets_scan_code_and_release_bits():
    down, up = winkeys._key_lparam(up=False), winkeys._key_lparam(up=True)
    assert (down >> 16) & 0xFF == 0x1D  # Ctrl scan code
    assert up & (1 << 31) and up & (1 << 30) and not down & (1 << 31)


@windows_only
def test_input_struct_size_matches_windows():
    import ctypes
    assert ctypes.sizeof(winkeys.INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_non_windows_raises_clear_error():
    if sys.platform == "win32":
        pytest.skip("only meaningful off Windows")
    with pytest.raises(winkeys.NotOnWindows):
        winkeys.find_window("IdleOn")


@windows_only
def test_window_info_on_desktop_window():
    import ctypes
    hwnd = ctypes.windll.user32.GetDesktopWindow()
    info = winkeys.window_info(hwnd)
    assert info["class"] and isinstance(info["children"], list)


def _w(title, exe, cls="Chrome_WidgetWin_1"):
    return {"hwnd": hash((title, exe)), "title": title, "class": cls, "exe": "C:\\x\\" + exe}


# The bot's own console sits in front and its title contains "IdleOn" too.
DESKTOP = [
    _w(r"C:\Users\me\Documents\IdleonBot\IdleonBot.exe", "WindowsTerminal.exe", "CASCADIA_HOSTING_WINDOW_CLASS"),
    _w("IdleonBot - Google Chrome", "chrome.exe"),
    _w("IdleonSkilling", "IdleonSkilling.exe"),
    _w("Idleon Skilling Bot — Claude", "claude.exe"),
    _w("Legends of IdleOn", "LegendsOfIdleon.exe"),
]


def test_pick_window_skips_console_and_browser():
    assert winkeys.pick_window(DESKTOP, "IdleOn")["exe"].endswith("LegendsOfIdleon.exe")


def test_pick_window_prefers_exact_title():
    wins = [_w("IdleOn helper", "helper.exe"), _w("IdleOn", "game.exe")]
    assert winkeys.pick_window(wins, "IdleOn")["exe"].endswith("game.exe")


def test_pick_window_uses_picked_program_first():
    wins = DESKTOP + [_w("Something else", "other.exe")]
    assert winkeys.pick_window(wins, "Something else", "LegendsOfIdleon.exe")["title"] == "Legends of IdleOn"


def test_pick_window_none_when_only_non_game_windows():
    assert winkeys.pick_window(DESKTOP[:-1], "IdleOn") is None


@windows_only
def test_list_windows_returns_titled_windows():
    for w in winkeys.list_windows():
        assert w["title"].strip() and "exe" in w and "class" in w


@windows_only
def test_grab_captures_a_covered_window():
    import tkinter

    from idleon_bot import capture

    capture.enable_dpi_awareness()
    red, cover = tkinter.Tk(), None
    try:
        red.title("capture target 8f3a1c")
        red.configure(bg="#ff0000")
        red.geometry("300x200+100+100")
        red.update()
        cover = tkinter.Toplevel(red, bg="#0000ff")
        cover.title("cover")  # it would otherwise share the target's title
        cover.geometry("500x400+50+50")
        cover.attributes("-topmost", True)
        cover.update()
        end = time.time() + 1  # let Windows draw both
        while time.time() < end:
            red.update()
        frame = capture.grab(winkeys.find_window("capture target 8f3a1c", "python.exe"))
        assert frame.rgb(frame.width // 2, frame.height // 2) == (255, 0, 0)
    finally:
        red.destroy()
