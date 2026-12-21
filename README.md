# IdleonBot

A small Windows app that replaces a mouse macro for IdleOn skilling. It presses
Ctrl in the game on a timer and shows a dashboard in your browser.

**Status:** step 1 of 4 (app shell and auto-update). Key presser, dashboard
controls and XP tracking are coming next.

## Install

1. Download `IdleonBot.exe` from the [latest release](https://github.com/Chino82098/idleon-skilling-bot/releases/latest).
2. Put it in its own folder, for example `Documents\IdleonBot`.
3. Double-click it. A console window opens and the dashboard opens in your browser
   at http://127.0.0.1:8765. Close the console window to stop the bot.

Windows SmartScreen may warn the first time because the exe isn't code-signed.
Click **More info → Run anyway**.

## Updating

Every merge to `main` builds a new `IdleonBot.exe` and publishes it as a GitHub
release (see `.github/workflows/release.yml`). When you open the app it checks for
a newer release and shows an **Update now** button. Clicking it downloads the new
exe, swaps it in and restarts; the dashboard tab reloads by itself.

The repo must be public for the update check to work without a GitHub token.

## Running from source

```
python run.py
python -m pytest -q
```
