from idleon_bot.updater import is_newer, parse_version


def test_parse_version():
    assert parse_version("v1.0.12") == (1, 0, 12)
    assert parse_version("1.2") == (1, 2)
    assert parse_version("0.0.0-dev") is None


def test_is_newer():
    assert is_newer("v1.0.10", "1.0.9")
    assert not is_newer("v1.0.9", "1.0.10")
    assert not is_newer("v1.0.9", "1.0.9")
    assert is_newer("v1.1", "1.0.99")


def test_dev_build_never_offered_update():
    assert not is_newer("v9.9.9", "0.0.0-dev")


def test_relaunch_env_resets_pyinstaller_state():
    from idleon_bot.updater import relaunch_env
    assert relaunch_env()["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def _run_as(monkeypatch, exe):
    from idleon_bot import updater
    exe.write_bytes(b"x")
    launched = []
    monkeypatch.setattr(updater, "is_frozen", lambda: True)
    monkeypatch.setattr(updater.sys, "executable", str(exe))
    monkeypatch.setattr(updater, "_launch", lambda path, after_update: launched.append((path.name, after_update)))
    return updater, launched


def test_old_exe_name_is_renamed_and_restarted(monkeypatch, tmp_path):
    updater, launched = _run_as(monkeypatch, tmp_path / "IdleonBot.exe")
    assert updater.rename_from_old_name(after_update=True)
    assert launched == [("IdleonSkilling.exe", True)]
    assert [p.name for p in tmp_path.iterdir()] == ["IdleonSkilling.exe"]


def test_other_exe_names_are_left_alone(monkeypatch, tmp_path):
    updater, launched = _run_as(monkeypatch, tmp_path / "my bot.exe")
    assert not updater.rename_from_old_name(after_update=False)
    assert not launched


def test_rename_never_overwrites_an_existing_copy(monkeypatch, tmp_path):
    (tmp_path / "IdleonSkilling.exe").write_bytes(b"other")
    updater, launched = _run_as(monkeypatch, tmp_path / "IdleonBot.exe")
    assert not updater.rename_from_old_name(after_update=False)
    assert not launched and (tmp_path / "IdleonSkilling.exe").read_bytes() == b"other"


def test_rename_is_undone_if_the_new_copy_cannot_start(monkeypatch, tmp_path):
    updater, _ = _run_as(monkeypatch, tmp_path / "IdleonBot.exe")

    def fail(*_):
        raise OSError("blocked")

    monkeypatch.setattr(updater, "_launch", fail)
    assert not updater.rename_from_old_name(after_update=False)
    assert [p.name for p in tmp_path.iterdir()] == ["IdleonBot.exe"]


def test_settings_folder_moves_to_new_name(monkeypatch, tmp_path):
    from idleon_bot import settings
    monkeypatch.setenv("APPDATA", str(tmp_path))
    (tmp_path / "IdleonBot").mkdir()
    (tmp_path / "IdleonBot" / "settings.json").write_text('{"interval_ms": 4321}')
    assert settings.load().interval_ms == 4321  # still readable if the move fails
    settings.migrate_old_folder()
    assert settings.settings_path() == tmp_path / "IdleonSkilling" / "settings.json"
    assert settings.load().interval_ms == 4321
    assert not (tmp_path / "IdleonBot").exists()
