"""The shape of the app's data and how untrusted input (backups, old versions) is normalised into it.

The whole state is one plain dict, which is also the backup/export format:

    {
      "settings":     {...DEFAULT_SETTINGS},
      "timer":        {"mode", "running", "endAt", "remaining", "total", "cycle", "startedAt"},
      "activeTaskId": str | None,
      "tasks":        [{"id", "title", "est", "done_pomos", "done", "priority", "due", "tag", "skillId", "notes", ...}],
      "history":      [{"type", "start", "end", "minutes", "day", "taskId"}],
      "skills", "skillLogs", "notes", "plans", "stickies":  [{"id", ...}, ...]
    }
"""
import copy
import time
from datetime import datetime

DEFAULT_SETTINGS = {
    "focusMin": 25, "shortMin": 5, "longMin": 15, "longEvery": 4,
    "autoStartBreaks": False, "autoStartFocus": False, "dailyGoal": 8,
    "sound": "bell", "volume": 70, "tickDuringFocus": False, "notifications": True,
    "opacity": 85, "hideControlsUntilHover": True,
    "showTask": True, "showDots": True, "showRing": True, "showLabel": True,
    "theme": "tomato",
    "bg": "#1e1e24", "text": "#ffffff", "focusColor": "#ff6347", "shortColor": "#3cc48c", "longColor": "#4c9dff",
    "radius": 18, "font": "system", "glass": True,
}
LIMITS = {"focusMin": (1, 180), "shortMin": (1, 60), "longMin": (1, 90), "longEvery": (1, 12),
          "dailyGoal": (1, 40), "volume": (0, 100), "opacity": (0, 100), "radius": (0, 40)}
MODES = ("focus", "short", "long")
SOUNDS = ("bell", "chime", "digital", "soft", "gong", "none")

#: Free-form lists owned by the dashboard sections (each item is a dict with an "id").
COLLECTIONS = ("skills", "skillLogs", "notes", "plans", "stickies")
#: Every top-level key of the state; also the unit in which changes are saved.
SECTIONS = ("settings", "timer", "activeTaskId", "tasks", "history") + COLLECTIONS


def now_ms():
    return int(time.time() * 1000)


def day_key(ms=None):
    """Local calendar day (YYYY-MM-DD) of a millisecond timestamp."""
    return datetime.fromtimestamp((ms or now_ms()) / 1000).strftime("%Y-%m-%d")


def fresh_timer(settings, mode="focus", cycle=0):
    total = int(round({"short": settings["shortMin"], "long": settings["longMin"]}.get(mode, settings["focusMin"]) * 60))
    return {"mode": mode, "running": False, "endAt": 0, "remaining": total, "total": total,
            "cycle": cycle, "startedAt": 0}


def empty_state():
    s = dict(DEFAULT_SETTINGS)
    return {"settings": s, "timer": fresh_timer(s), "activeTaskId": None, "tasks": [], "history": [],
            **{k: [] for k in COLLECTIONS}}


def clean_setting(key, value):
    """Return a valid value for setting `key`, or None if `value` must be rejected."""
    if key not in DEFAULT_SETTINGS:
        return None
    dv = DEFAULT_SETTINGS[key]
    if isinstance(dv, bool) != isinstance(value, bool):
        return None
    if isinstance(dv, (int, float)) and not isinstance(dv, bool):
        if not isinstance(value, (int, float)):
            return None
        lo, hi = LIMITS.get(key, (value, value))
        return max(lo, min(hi, value))
    if not isinstance(value, type(dv)):
        return None
    return value


def adopt(state, raw):
    """Merge `raw` (a backup, the database contents or an old version's data) into `state`, in place.

    Settings are merged key by key (unknown or invalid values are dropped); tasks and history are replaced;
    the section lists and the timer are only replaced when `raw` has them, so importing data from an older
    version that lacks them keeps what is already there.
    """
    raw = raw if isinstance(raw, dict) else {}
    s = dict(DEFAULT_SETTINGS)
    for k, v in (raw.get("settings") or {}).items():
        v = clean_setting(k, v)
        if v is not None:
            s[k] = v
    state["settings"] = s
    state["tasks"] = copy.deepcopy(raw["tasks"]) if isinstance(raw.get("tasks"), list) else []
    state["history"] = copy.deepcopy(raw["history"]) if isinstance(raw.get("history"), list) else []
    state["activeTaskId"] = raw.get("activeTaskId") if isinstance(raw.get("activeTaskId"), (str, type(None))) else None
    for k in COLLECTIONS:
        if isinstance(raw.get(k), list):
            state[k] = copy.deepcopy(raw[k])
        state.setdefault(k, [])
    t = raw.get("timer")
    if isinstance(t, dict) and t.get("mode") in MODES:
        state["timer"] = {**fresh_timer(s, t["mode"], t.get("cycle", 0)), **t}
    elif "timer" not in state:
        state["timer"] = fresh_timer(s)
    return state
