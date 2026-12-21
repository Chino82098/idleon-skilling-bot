import pytest

from idleon_bot import app_state, xpread
from idleon_bot.xpread import Frame, Reading


def test_frozen_picture_is_reported(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(app_state.winkeys, "IS_WINDOWS", False)  # no hotkey or sampling threads
    state = app_state.AppState()
    pictures = [b"a", b"b", b"b", b"c"]
    monkeypatch.setattr(state, "grab_game", lambda: Frame(1, 1, pictures.pop(0)))
    monkeypatch.setattr(xpread, "read", lambda frame: Reading(50))
    assert state._read_xp().pct == state._read_xp().pct == 50
    with pytest.raises(RuntimeError, match="stopped drawing"):
        state._read_xp()
    assert state._read_xp().pct == 50
