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
