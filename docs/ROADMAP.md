# Roadmap and ideas

Ideas for where Focus Pomodoro could go next, roughly grouped by effort. Pick one, open an issue to
say you're on it, and send a pull request. Items marked ⭐ are good first contributions.

## Timer and focus

- ⭐ **Custom alarm sounds**: pick any audio file as the alarm.
- ⭐ **Ticking sound**: the `tickDuringFocus` setting exists but isn't played yet.
- **Idle detection**: pause automatically when you leave the computer, ask on return.
- **Focus mode**: turn on GNOME's Do Not Disturb during focus sessions and restore it after.
- **Distraction log**: a quick key to note an interruption, counted per session.
- **Session notes and rating**: "what did you get done?" and a 1–5 focus score after each session.
- **Flexible flows**: custom sequences (e.g. 50/10, 50/10, 90/30), "Flowtime" (count up, earn breaks).
- **Break suggestions**: stretch, water and eye-rest prompts during breaks.
- **Global hotkeys on KDE and other desktops** (GNOME is done; KDE could use KGlobalAccel).

## Tasks, planning and notes

- ⭐ **Drag to reorder tasks**, and drag tasks onto planner days.
- **Recurring tasks and plans** (daily, weekdays, weekly).
- **Subtasks / checklists** inside a task.
- **Projects**: group tasks with a colour, see time per project.
- **Calendar import/export (.ics)**, and read-only sync with Google/Outlook calendars.
- **Markdown in notes** with a preview, and image paste into the whiteboard.
- **Whiteboard shapes and text** (rectangles, arrows, sticky text), infinite canvas and zoom.
- **Kanban view** of tasks (To do / Doing / Done).

## Insights

- **Charts**: focus by hour of day, by weekday, by tag, by skill; monthly heatmap like GitHub's.
- **Weekly review**: a summary page every Monday with goals met and best focus times.
- **Goals per tag/skill** and weekly targets.
- ⭐ **CSV export** of sessions for spreadsheets.

## App and platform

- ⭐ **Light theme for the main window** (tokens already live in `ui/style.py`).
- **Translations** (Qt Linguist); the strings are currently English only.
- **Accessibility pass**: screen reader names everywhere, high-contrast theme, larger text option.
- **Flatpak and AppImage** packages; Flathub listing (AppStream metadata is already in `packaging/linux/`).
- **Windows and macOS builds** (PyQt6 runs there; the X11 always-on-top workaround is Linux only).
- **Plugin hooks**: run a script when a session starts or ends (e.g. to post status to Slack).
- **Optional sync** between computers through a folder you choose (Syncthing, Dropbox) or self-hosted.
- **Mobile companion** that mirrors the timer (would build on the sync above).
- **Auto-update check** that tells you when a new release is out.

## Engineering

- ⭐ More UI tests (the floating timer's mouse interactions, the whiteboard).
- Type hints and `mypy` in CI.
- Split `ui/pages.py` into one module per section.
- Screenshot tests to catch visual regressions.
