# 🍅 Focus Pomodoro

A glassy, see-through Pomodoro timer that floats above your work, plus everything around it: a task
tracker, weekly planner, calendar, skills tracker, notes with a whiteboard, a sticky board and
statistics. Free and open source (MIT). Everything stays on your computer.

<p align="center">
  <img src="docs/screenshots/widget-circle.png" width="220" alt="Circular floating timer">
  <img src="docs/screenshots/widget.png" width="220" alt="Rectangular floating timer with controls">
</p>

![Main window: Timer](docs/screenshots/timer.png)

## Features

**Floating timer**
- Glass look, adjustable **transparency** (whole timer and background separately), 8 themes and custom colours.
- **Always on top**, **lock** (clicks do nothing) and **click-through** (clicks reach the app underneath).
- Rounded-rectangle or **circular** shape; resize from any edge, mini mode, Ctrl + wheel to scale.
- Progress ring, session dots, current task, alarm sounds and desktop notifications.

**Main window**
- **Timer**: big countdown, focus / short / long break, task picker, daily-goal progress, presets (25/5, 50/10, 90/20…).
- **Task tracker**: priorities, due dates, tags, estimates in pomodoros, filters (Today, Upcoming, Overdue…), search, sort.
- **Weekly planner**: type `09:30 Team call` to schedule; tasks due that day appear automatically.
- **Calendar**: month view that marks plans, due tasks and focus days, with a day panel.
- **Skills tracker**: hours and levels per skill; pomodoros on linked tasks count automatically.
- **Notes & whiteboard**: text plus a freehand board (pen, highlighter, eraser, undo, PNG export).
- **Sticky board**: draggable, resizable, coloured notes.
- **Statistics**: today, streak, week, all-time, last 14 days, recent sessions.

**Keyboard first**: shortcuts for everything, system-wide shortcuts on GNOME (Super+Alt+P to start/pause
from any app), and a command line (`focus-pomodoro toggle`). See [docs/SHORTCUTS.md](docs/SHORTCUTS.md).

| Task tracker | Statistics |
|---|---|
| ![Tasks](docs/screenshots/tasks.png) | ![Statistics](docs/screenshots/stats.png) |

## Install

### Ubuntu / Debian (.deb)

Download the latest `focus-pomodoro_<version>_amd64.deb` from the
[Releases](https://github.com/sachinpathak1024/Focus_Pomodoro/releases) page, then:

```bash
cp ~/Downloads/focus-pomodoro_*_amd64.deb /tmp/ && sudo apt install /tmp/focus-pomodoro_*_amd64.deb
```

Installing from `/tmp` avoids apt's harmless *"Download is performed unsandboxed as root"* notice, which
appears whenever a package is installed from inside your (private) home folder.

Open **Focus Pomodoro** from your app launcher. Uninstall with `sudo apt remove focus-pomodoro`
(your data stays in `~/.local/share/focus-pomodoro`).

### With pipx (any Linux distribution)

```bash
pipx install git+https://github.com/sachinpathak1024/Focus_Pomodoro.git
focus-pomodoro
```

You may need your distribution's Qt XCB libraries (on Debian/Ubuntu: `libxcb-cursor0`).

### From source

```bash
git clone https://github.com/sachinpathak1024/Focus_Pomodoro.git && cd Focus_Pomodoro
make venv && make run          # or: make deb && make install   to build and install the .deb
```

**Requirements:** Linux with X11 or Wayland (GNOME, KDE…), Python 3.10+. Sounds use `paplay`,
`pw-play` or `aplay`; notifications use `notify-send`.

**Upgrading from 2.x:** your data is moved into the new database automatically on first start
(the old `data.json` is kept as `data.json.migrated`). If the old version is still running, the new
one replaces it when you open the app.

## Using it

| To… | Do this |
|---|---|
| Start / pause | Click ▶, press **Space** on the timer, **Ctrl+Space** in the main window, or **Super+Alt+P** anywhere* |
| Make it see-through | Mouse wheel over the timer, or **↑ / ↓** |
| Keep it above other apps | **P**, or the 📌 icon |
| Stop accidental clicks | **L** locks it. Unlock with the lock icon, **L**, the tray icon, or by opening the app again |
| Make it round | **C**, or right-click → *Circular shape* |
| Open the main window | **D**, the tray icon, or right-click the launcher icon → *Tasks, statistics & settings* |
| See every shortcut | **F1** |

\* After turning on *Shortcuts & data → Set up system-wide shortcuts* (GNOME).

Command line: `focus-pomodoro [toggle|start|pause|reset|skip|focus|short|long|lock|unlock|lock-toggle|show|hide|dashboard|quit]`.
Bind these to keys on any desktop.

**Where your data lives**

| What | Where |
|---|---|
| Tasks, sessions, notes, settings… | `~/.local/share/focus-pomodoro/focus.db` (SQLite) |
| Timer window position, size, lock, shape | `~/.config/focus-pomodoro/widget.json` |
| Backups | *Shortcuts & data → Export backup* (JSON) |

## Troubleshooting

- **Timer doesn't stay on top (GNOME Wayland):** the app uses XWayland for this. Make sure
  `libxcb-cursor0` is installed. Full-screen apps (videos, presentations) always cover other windows.
- **apt says "Download is performed unsandboxed as root":** harmless; the package still installs. Use
  `make install`, or copy the `.deb` to `/tmp` first, to avoid it.
- **I see an old version after updating:** quit from the tray icon (🍅 → Quit) and open it again.
- **No sound:** install `pulseaudio-utils` or `pipewire-bin`, and check *Timer → Volume*.
- **Something else:** run `focus-pomodoro --verbose` in a terminal and
  [open an issue](https://github.com/sachinpathak1024/Focus_Pomodoro/issues/new/choose) with the output.

## Contributing

Contributions are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), then
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and the ideas in [docs/ROADMAP.md](docs/ROADMAP.md).

```
src/focus_pomodoro/
  core/       backend rules: timer state machine, data model, statistics (pure Python)
  services/   engine (state + saving + signals), single instance & commands
  db/         SQLite storage with versioned migrations
  ui/         frontend: floating timer, main window, sections, styles, shortcuts
  system/     sounds, notifications, always-on-top, autostart, system shortcuts
tests/        pytest suite (runs headless)
packaging/    .deb build script, .desktop file, AppStream metadata
docs/         architecture, shortcuts, roadmap, screenshots
legacy/       earlier Electron and Docker versions (unmaintained)
```

## License

[MIT](LICENSE) © Focus Pomodoro contributors
