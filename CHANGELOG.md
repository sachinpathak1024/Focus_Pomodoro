# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `make install` / `packaging/deb/install-deb.sh`: installs the .deb without apt's "unsandboxed as root" notice.

## [3.0.0] - 2026-11-27

First open-source release.

### Added
- **SQLite database** (`~/.local/share/focus-pomodoro/focus.db`) with versioned migrations. Data from 2.x
  (`data.json`) is imported automatically on first start; the old file is kept as `data.json.migrated`.
- **Command line**: `focus-pomodoro toggle | start | pause | reset | skip | focus | short | long | lock |
  unlock | lock-toggle | show | hide | dashboard | quit`, plus `--version`, `--help` and `--verbose`.
- **System-wide shortcuts** (GNOME): one click adds Super+Alt+P (start/pause), Super+Alt+N (skip),
  Super+Alt+R (reset), Super+Alt+L (lock), Super+Alt+T (show) and Super+Alt+D (main window).
- **Main-window shortcuts**: Ctrl+Space, Ctrl+Alt+R/N/1/2/3, Ctrl+L, Ctrl+T, Ctrl+N, Ctrl+F, Ctrl+S,
  Ctrl+1…0, Ctrl+PgUp/PgDn, Ctrl+, , Ctrl+E, Ctrl+O, F1, Ctrl+W, Ctrl+Q.
- **Floating-timer shortcuts**: P (always on top), C (circle), + / − (size), ↑ / ↓ (visibility),
  F1 or ? (help), Ctrl+, (settings), Ctrl+Q (quit).
- **Whiteboard shortcuts**: Ctrl+Z, P / H / E tools, [ / ] line width.
- **Timer page**: a large countdown with mode switch, start/reset/skip, task picker and daily-goal progress.
- **Sidebar**: app name and version, and a live mini timer with a start/pause button.
- **Start on login** option (Timer → System).
- "Hide timer" in the tray and right-click menus; "Keyboard shortcuts" in the tray menu.
- Status messages after export, import and data migration.
- Desktop file action "Start / pause timer"; AppStream metadata for software centres.
- Tests (41), CI, release workflow, contributor docs, MIT license.

### Changed
- Code reorganised into `core/` (rules), `services/` (engine, IPC), `db/` (storage), `ui/` (windows),
  `system/` (desktop integration).
- Refreshed main-window styling: focus rings, hover/pressed states, consistent spacing.
- **Esc no longer quits** the floating timer (it was easy to hit by accident); use **Ctrl+Q**, the ✕ icon or
  the menu. Esc now closes the appearance panel.
- Requires Python 3.10 or newer.

### Fixed
- Always-on-top is kept while the timer is locked (from 2.1.1).
- Installing a new version while the old one is running no longer leaves the old copy in charge (from 2.1.2).

## [2.1.0] - 2026-11-26
- Circular timer; task tracker, planner, calendar, skills tracker, notes with whiteboard, sticky board.

## [2.0.0] - 2026-11-26
- Self-contained desktop app (.deb), replacing the Docker/web version.
