"""Every keyboard shortcut in one place. The help dialog, the Shortcuts page and docs/SHORTCUTS.md use this.

Conventions followed: Ctrl+Q quit, Ctrl+W close window, Ctrl+N new, Ctrl+F find, Ctrl+, settings,
F1 help, Ctrl+1…0 / Ctrl+PgUp/PgDn switch sections, Ctrl+Z undo. Timer actions use Ctrl+Space and
Ctrl+Alt+… in the main window so they never steal keys while you type.
"""
from ..system.desktop import GLOBAL_SHORTCUTS, pretty_binding

#: Floating timer (when it is the active window). Keys are matched in ui/widget.py.
TIMER = [
    ("Space", "Start / pause"),
    ("R", "Reset the session"),
    ("S  or  N", "Skip to the next session"),
    ("1  2  3", "Focus / short break / long break"),
    ("L", "Lock / unlock (while locked only L and the lock icon work)"),
    ("P", "Always on top on / off"),
    ("C", "Circular / rectangular shape"),
    ("M  or  double-click", "Mini / normal size"),
    ("+  /  −  ·  Ctrl + wheel", "Bigger / smaller"),
    ("↑  /  ↓  ·  mouse wheel", "More / less visible (whole-timer transparency)"),
    ("T", "Appearance & transparency panel"),
    ("D  ·  Ctrl+,", "Open the main window"),
    ("F1  or  ?", "Show all shortcuts"),
    ("Ctrl+Q", "Quit"),
    ("Right-click", "Menu: themes, sizes, transparency, always on top…"),
]

#: Main window: (Qt key sequence, description, action id handled in ui/dashboard.py)
APP = [
    ("Ctrl+Space", "Start / pause the timer", "toggle"),
    ("Ctrl+Alt+R", "Reset the session", "reset"),
    ("Ctrl+Alt+N", "Skip to the next session", "skip"),
    ("Ctrl+Alt+1", "Switch to focus", "focus"),
    ("Ctrl+Alt+2", "Switch to short break", "short"),
    ("Ctrl+Alt+3", "Switch to long break", "long"),
    ("Ctrl+L", "Lock / unlock the floating timer", "lock-toggle"),
    ("Ctrl+T", "Show the floating timer", "show"),
    ("Ctrl+N", "New item on this page (task, note, sticky, skill, plan)", "new"),
    ("Ctrl+F", "Search (tasks, notes)", "find"),
    ("Ctrl+S", "Save the current note now", "save"),
    ("Ctrl+1 … Ctrl+0", "Go to section 1 … 10", None),
    ("Ctrl+PgDown", "Next section", "next-tab"),
    ("Ctrl+PgUp", "Previous section", "prev-tab"),
    ("Ctrl+,", "Timer settings", "settings"),
    ("Ctrl+E", "Export a backup", "export"),
    ("Ctrl+O", "Import a backup", "import"),
    ("F1  or  Ctrl+/", "Show all shortcuts", "help"),
    ("Ctrl+W", "Close this window (the timer keeps running)", "close"),
    ("Ctrl+Q", "Quit Focus Pomodoro", "quit"),
]

#: Inside the whiteboard (click it first).
WHITEBOARD = [
    ("Ctrl+Z", "Undo"),
    ("P  /  H  /  E", "Pen / highlighter / eraser"),
    ("[  /  ]", "Thinner / thicker"),
]


def global_shortcuts():
    """System-wide shortcuts (work from any app once set up in the Shortcuts page)."""
    return [(pretty_binding(b), name, cmd) for cmd, name, b in GLOBAL_SHORTCUTS]


def as_markdown():
    """Regenerates docs/SHORTCUTS.md:  python -m focus_pomodoro.ui.shortcuts > docs/SHORTCUTS.md"""
    def table(rows):
        out = ["| Keys | Action |", "|---|---|"]
        out += [f"| `{k.replace('  ', ' ')}` | {d} |" for k, d, *_ in rows]
        return "\n".join(out)
    return "\n\n".join([
        "# Keyboard shortcuts",
        "<!-- Generated from src/focus_pomodoro/ui/shortcuts.py; edit that file, then regenerate. -->",
        "## Floating timer\n\nClick the timer first so it is the active window.\n\n" + table(TIMER),
        "## Main window\n\n" + table(APP),
        "## Whiteboard\n\n" + table(WHITEBOARD),
        "## System-wide (any app)\n\nTurn these on in *Shortcuts & data → System-wide shortcuts* (GNOME), "
        "or bind the commands yourself in your desktop's keyboard settings.\n\n"
        "| Keys | Action | Command |\n|---|---|---|\n"
        + "\n".join(f"| `{k}` | {d} | `focus-pomodoro {c}` |" for k, d, c in global_shortcuts()),
    ]) + "\n"


if __name__ == "__main__":
    print(as_markdown(), end="")
