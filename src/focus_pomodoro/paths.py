"""Where Focus Pomodoro keeps its files (XDG Base Directory spec).

    data    $XDG_DATA_HOME/focus-pomodoro/focus.db      your tasks, sessions, notes ... (SQLite)
    config  $XDG_CONFIG_HOME/focus-pomodoro/widget.json  window position, size, lock ... (this computer only)
    cache   $XDG_CACHE_HOME/focus-pomodoro/              generated alarm sounds

Set FOCUS_POMODORO_HOME to keep all three in one folder (handy for testing and portable installs).
"""
import os
from pathlib import Path

APP_ID = "focus-pomodoro"


def _base(xdg_var, default):
    home = os.environ.get("FOCUS_POMODORO_HOME")
    if home:
        return Path(home)
    return Path(os.environ.get(xdg_var) or Path.home() / default) / APP_ID


def data_dir():
    return _base("XDG_DATA_HOME", ".local/share")


def config_dir():
    return _base("XDG_CONFIG_HOME", ".config")


def cache_dir():
    return _base("XDG_CACHE_HOME", ".cache") / ("cache" if os.environ.get("FOCUS_POMODORO_HOME") else "")


def db_file():
    return data_dir() / "focus.db"


def legacy_json_file():
    """The JSON store used by versions 2.x; migrated into the database on first start of 3.x."""
    return data_dir() / "data.json"


def widget_conf_file():
    return config_dir() / "widget.json"
