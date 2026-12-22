# IdleonSkilling

A small Windows app that replaces a mouse macro for IdleOn skilling. It presses
Ctrl in the game on a timer and shows a dashboard in your browser.

## XP tracker

Every 10 seconds the app takes a picture of the game window, even when other
windows cover it, and reads the level and XP % from the bar at the bottom.

- **Measure normal rate** pauses the bot for 5 minutes to see how fast you gain
  XP without it, then starts it again. The result is remembered.
- After that the card says whether the bot is working, for example "3.1x your
  normal XP rate", or that you're no faster than normal.
- If XP doesn't move for 5 minutes while the bot is on, the card and the browser
  tab show a warning.
- The game can't be read while it's minimized, and it may stop running when
  other windows cover it completely, so leave a strip of it visible. The card
  tells you when that happens. The Steam launch options below may avoid it. **Show what the bot sees** shows
  the picture it's working from.

## Using the presser

- **Start/stop:** the button on the dashboard, or **F8** from anywhere (changeable).
- **Press every / Randomness:** the base interval, and a random +/- spread on it
  so presses aren't perfectly regular. Key hold time is randomized too.
- **Stop after:** optional timer in minutes; 0 runs until you stop it.
- **Send mode:**
  - *Background* sends Ctrl to the game window without bringing it forward, so
    you can keep using your PC. It has three methods:
    - **A: Fake focus + post key** (default) tells the game window it's focused,
      then posts the key. Chromium-based games ignore keys when unfocused.
    - **B: Fake focus + direct send** is the same, but delivers the key synchronously.
    - **C: Post key only** works for simple Win32 games.
  - *Quick focus swap* brings the game to the front briefly on each press, then
    gives focus back. Raise **Focus delay** if presses don't register. Can
    interrupt typing.
  - *Only when game is in front* presses only while IdleOn is the active window.
- **Game window title:** the window to send to, `IdleOn` by default.

### If background mode doesn't work

Chromium-based games can pause when their window is completely covered. Try
leaving a strip of the game window visible, or put it on a second monitor. If
that helps, you can also try adding this to IdleOn's Steam launch options
(Properties → General → Launch options):

```
--disable-features=CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows --disable-renderer-backgrounding
```

The **Game window check** card on the dashboard shows the window's class and
program, which helps debug input problems.

Settings are saved in `%APPDATA%\IdleonSkilling\settings.json`.

## Install

1. Download `IdleonSkilling.exe` from the [latest release](https://github.com/Chino82098/idleon-skilling-bot/releases/latest).
2. Put it in its own folder, for example `Documents\IdleonSkilling`.
3. Double-click it. A console window opens and the dashboard opens in your browser
   at http://127.0.0.1:8765. Close the console window to stop the bot.

Windows SmartScreen may warn the first time because the exe isn't code-signed.
Click **More info → Run anyway**.

## Updating

Every merge to `main` builds a new `IdleonSkilling.exe` and publishes it as a GitHub
release (see `.github/workflows/release.yml`). When you open the app it checks for
a newer release and shows an **Update now** button. Clicking it downloads the new
exe, swaps it in and restarts; the dashboard tab reloads by itself.

Copies from before the rename (IdleonBot, v1.0.6 and earlier) update the same way:
the exe renames itself to `IdleonSkilling.exe` and your settings carry over. Those
versions only look for a file called `IdleonBot.exe`, so each release also includes
the same exe under that name. For a new install, download `IdleonSkilling.exe`.

The repo must be public for the update check to work without a GitHub token.

## Running from source

```
python run.py
python -m pytest -q
```
