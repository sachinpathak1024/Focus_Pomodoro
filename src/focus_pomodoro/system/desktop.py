"""Start-on-login and system-wide keyboard shortcuts (freedesktop autostart, GNOME custom keybindings).

System-wide shortcuts work by running `focus-pomodoro <command>`, which forwards the command to the
running copy (see services/ipc.py). On GNOME they are registered as custom keyboard shortcuts, so they
also show up, and can be changed, in Settings → Keyboard → Custom Shortcuts.
"""
import ast
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

GLOBAL_SHORTCUTS = [   # (command, name, default binding)
    ("toggle", "Start / pause", "<Super><Alt>p"),
    ("skip", "Skip to next session", "<Super><Alt>n"),
    ("reset", "Reset session", "<Super><Alt>r"),
    ("lock-toggle", "Lock / unlock timer", "<Super><Alt>l"),
    ("show", "Show timer", "<Super><Alt>t"),
    ("dashboard", "Open main window", "<Super><Alt>d"),
]
_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
_BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
_PREFIX = "focus-pomodoro-"


def launch_command():
    """How to start this app from a shortcut or autostart entry."""
    exe = shutil.which("focus-pomodoro")
    if exe:
        return [exe]
    return [sys.executable, "-m", "focus_pomodoro"]


def pretty_binding(b):
    """'<Super><Alt>p' -> 'Super+Alt+P'."""
    mods = re.findall(r"<(\w+)>", b)
    key = re.sub(r"<\w+>", "", b)
    return "+".join([{"Primary": "Ctrl", "Control": "Ctrl"}.get(m, m) for m in mods] + [key.upper()])


# ---------------------------------------------------------------- autostart
def autostart_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "focus-pomodoro.desktop"


def autostart_enabled():
    return autostart_file().exists()


def set_autostart(on):
    f = autostart_file()
    if not on:
        f.unlink(missing_ok=True)
        return
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("[Desktop Entry]\nType=Application\nName=Focus Pomodoro\n"
                 f"Exec={shlex.join(launch_command())}\nIcon=focus-pomodoro\nX-GNOME-Autostart-enabled=true\n"
                 "Comment=Floating Pomodoro timer\n")


# ---------------------------------------------------------------- GNOME shortcuts
def gnome_available():
    if not shutil.which("gsettings"):
        return False
    r = subprocess.run(["gsettings", "list-keys", _SCHEMA], capture_output=True, text=True)
    return r.returncode == 0 and "custom-keybindings" in r.stdout


def _gs(*args):
    return subprocess.run(["gsettings", *args], capture_output=True, text=True, check=True).stdout.strip()


def _current_list():
    raw = _gs("get", _SCHEMA, "custom-keybindings")
    raw = raw.removeprefix("@as ").strip()
    try:
        val = ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        val = []
    return [str(v) for v in val]


def _set_list(items):
    _gs("set", _SCHEMA, "custom-keybindings", str(list(items)))


def gnome_shortcuts_installed():
    try:
        return any(_PREFIX in p for p in _current_list())
    except (OSError, subprocess.CalledProcessError):
        return False


def install_gnome_shortcuts():
    """Add (or refresh) our custom shortcuts, keeping every shortcut the user already has."""
    keep = [p for p in _current_list() if _PREFIX not in p]
    ours = []
    for cmd, name, binding in GLOBAL_SHORTCUTS:
        path = f"{_BASE}{_PREFIX}{cmd}/"
        rel = f"{_SCHEMA}.custom-keybinding:{path}"
        _gs("set", rel, "name", f"Focus Pomodoro: {name}")
        _gs("set", rel, "command", shlex.join(launch_command() + [cmd]))
        _gs("set", rel, "binding", binding)
        ours.append(path)
    _set_list(keep + ours)


def remove_gnome_shortcuts():
    items = _current_list()
    for p in items:
        if _PREFIX in p:
            subprocess.run(["gsettings", "reset-recursively", f"{_SCHEMA}.custom-keybinding:{p}"], capture_output=True)
    _set_list([p for p in items if _PREFIX not in p])
