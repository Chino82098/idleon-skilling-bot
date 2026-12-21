import sys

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
