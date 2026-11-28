# Architecture

Focus Pomodoro is a single desktop process written in Python with PyQt6. It is split into the
classic three layers (frontend, backend and database), even though they all run in one app.

```
 ┌──────────────────────── frontend: ui/ ────────────────────────┐
 │  widget.py      floating glass timer (+ tray icon)            │
 │  dashboard.py   main window: sidebar, Timer, Stats, ...        │
 │  pages.py       Tasks, Planner, Calendar, Skills, Notes,       │
 │                 Sticky board          boards.py  whiteboard,   │
 │  style.py       design tokens + QSS   sticky notes             │
 │  shortcuts.py   every keyboard shortcut (one source of truth)  │
 └───────────────┬───────────────────────────────▲───────────────┘
      engine.post(path, body)               state signal (snapshot dict)
 ┌───────────────▼──────── backend: services/ + core/ ───────────┴───┐
 │  services/engine.py  Engine(QObject): owns the state, ticks the  │
 │                      timer every 250 ms, saves, emits snapshots   │
 │  services/ipc.py     single instance + `focus-pomodoro <command>` │
 │  core/pomodoro.py    the rules: timer state machine + write API   │
 │  core/model.py       state shape, defaults, input validation      │
 │  core/stats.py       statistics, streaks, skill levels, dates     │
 │  core/themes.py      colour themes and presets                    │
 └───────────────┬──────────────────────────────────────────────────┘
        db.save(state, changed_sections) / db.load()
 ┌───────────────▼──────── database: db/ ─────────────────────────────┐
 │  db/database.py   SQLite (WAL), versioned migrations               │
 │                   ~/.local/share/focus-pomodoro/focus.db            │
 └────────────────────────────────────────────────────────────────────┘
 system/   sound.py (alarms) · notify.py (notify-send) · x11.py (always on top)
           desktop.py (autostart, GNOME system-wide shortcuts)
```

## Rules of the road

* **One write API.** The UI never edits state. It calls `engine.post(path, body)`; `core/pomodoro.py`
  validates the request and returns the set of changed *sections*. The engine saves just those
  sections and emits one fresh snapshot. Paths: `timer`, `settings`, `settings/reset`, `tasks`,
  `collection`, `history/clear`, `import`.
* **`core/` has no Qt and no I/O.** It takes an injectable clock, so the timer logic is tested
  without waiting (`tests/test_pomodoro.py`).
* **The UI redraws from snapshots.** Pages implement `refresh(state)` and use `Page.changed(...)` so
  they rebuild only when their data changed.
* **Window-only preferences** (position, size, lock, shape, visibility) are per computer and live in
  `~/.config/focus-pomodoro/widget.json`, not in the database.

## Data model

The full state is one dict (also the backup/export format, compatible with 2.x):

| Section | Contents |
|---|---|
| `settings` | durations, sounds, colours, display options (`core/model.py: DEFAULT_SETTINGS`) |
| `timer` | `mode`, `running`, `endAt`, `remaining`, `total`, `cycle`, `startedAt` |
| `activeTaskId` | the task that collects finished pomodoros |
| `tasks` | `id, title, est, done_pomos, done, priority, due, tag, skillId, notes, created` |
| `history` | finished sessions: `type, start, end, minutes, day, taskId` |
| `skills`, `skillLogs`, `notes`, `plans`, `stickies` | free-form records with an `id` |

### Database schema (`db/database.py`)

| Table | Holds | Indexed columns |
|---|---|---|
| `settings` | one row per setting (JSON value) | `key` |
| `app_state` | `timer`, `activeTaskId` | `key` |
| `tasks` | one row per task, in order | `id`, `due`; also `done`, `priority`, `tag`, `skill_id` |
| `sessions` | finished sessions (append-mostly) | `day`, `task_id` |
| `items` | skills, skill logs, notes, plans, stickies | `(collection, id)` |

Every row also stores the record's full JSON in `data`, so fields added later survive a round trip.
The schema version is `PRAGMA user_version`. **To change the schema, append a migration to
`MIGRATIONS`; never edit an existing one.** A database from a newer app version is refused rather
than damaged.

On the first start of 3.x, the 2.x file `data.json` is imported and renamed to `data.json.migrated`.

## Single instance and commands

`focus-pomodoro <command>` connects to the running copy over a `QLocalSocket` and sends
`"<command> v=<version>"`. If the running copy is a different version (the app was upgraded while it
ran), it replies `replace` and quits, and the new copy takes over. This is also how system-wide
shortcuts work: they just run `focus-pomodoro toggle`, etc.

## Always on top on GNOME

GNOME on Wayland doesn't let apps keep themselves above other windows, so the app runs through
XWayland (`QT_QPA_PLATFORM=xcb;wayland`). GNOME also drops "above" when a window is re-mapped, which
Qt does when window flags change, so `system/x11.py` re-asserts `_NET_WM_STATE_ABOVE` after any change.
