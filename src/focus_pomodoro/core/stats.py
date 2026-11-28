"""Read-only calculations over the state: statistics, streaks, skill hours, text and date helpers."""
import re
from datetime import date, timedelta

from .model import day_key

#: Skill levels by hours practised.
LEVELS = [(0, "Beginner"), (5, "Novice"), (15, "Apprentice"), (40, "Competent"), (100, "Proficient"),
          (250, "Advanced"), (500, "Expert"), (1000, "Master")]


# ---------------------------------------------------------------- dates & text
def parse_day(s):
    try:
        return date.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def nice_day(d, today=None):
    t = today or date.today()
    if d == t:
        return "Today"
    if d == t + timedelta(days=1):
        return "Tomorrow"
    if d == t - timedelta(days=1):
        return "Yesterday"
    return d.strftime("%a %d %b")


def split_time(text):
    """'09:30 Gym' -> ('09:30', 'Gym');  'Gym' -> ('', 'Gym')."""
    m = re.match(r"^\s*(\d{1,2})[:.](\d{2})\s+(.+)$", text)
    if m and int(m[1]) < 24 and int(m[2]) < 60:
        return f"{int(m[1]):02d}:{m[2]}", m[3].strip()
    return "", text.strip()


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def fmt_minutes(m):
    return f"{m // 60}h {m % 60}m" if m >= 60 else f"{m}m"


# ---------------------------------------------------------------- focus statistics
def focus_by_day(history):
    """{day: (sessions, minutes)} for finished focus sessions."""
    out = {}
    for h in history:
        if h.get("type") != "focus":
            continue
        d = h.get("day") or day_key(h.get("end"))
        n, m = out.get(d, (0, 0))
        out[d] = (n + 1, m + (h.get("minutes") or 0))
    return out


def streak(by_day, today=None):
    """Consecutive days with at least one focus session, ending today (or yesterday if today has none yet)."""
    d = today or date.today()
    if d.isoformat() not in by_day:
        d -= timedelta(days=1)
    n = 0
    while d.isoformat() in by_day:
        n += 1
        d -= timedelta(days=1)
    return n


def summary(state, today=None):
    """The numbers shown on the Statistics page and the Timer page."""
    today = today or date.today()
    focus = [h for h in state["history"] if h.get("type") == "focus"]
    by_day = focus_by_day(focus)
    tn, tm = by_day.get(today.isoformat(), (0, 0))
    total_min = sum(h.get("minutes") or 0 for h in focus)
    return {
        "today": tn, "todayMin": tm, "goal": state["settings"]["dailyGoal"],
        "streak": streak(by_day, today),
        "week": sum(by_day.get((today - timedelta(days=i)).isoformat(), (0, 0))[0] for i in range(7)),
        "total": len(focus), "totalMin": total_min,
        "last14": [(d, by_day.get(d.isoformat(), (0, 0))[0]) for d in (today - timedelta(days=13 - i) for i in range(14))],
    }


# ---------------------------------------------------------------- skills
def skill_minutes(state, today=None):
    """({skillId: total minutes}, {skillId: minutes in the last 7 days}) from manual logs and linked tasks."""
    week_start = ((today or date.today()) - timedelta(days=6)).isoformat()
    task_skill = {t["id"]: t.get("skillId") for t in state["tasks"] if t.get("skillId")}
    tot, week = {}, {}

    def add(sid, minutes, day):
        tot[sid] = tot.get(sid, 0) + minutes
        if (day or "") >= week_start:
            week[sid] = week.get(sid, 0) + minutes

    for log in state.get("skillLogs", []):
        add(log["skillId"], log["minutes"], log.get("day"))
    for h in state["history"]:
        sid = task_skill.get(h.get("taskId"))
        if h.get("type") == "focus" and sid:
            add(sid, h.get("minutes") or 0, h.get("day"))
    return tot, week


def level(hours):
    """(index, name, next_threshold_hours or None, next_name or None)."""
    i = max(i for i, (th, _) in enumerate(LEVELS) if hours >= th)
    nxt = LEVELS[i + 1] if i + 1 < len(LEVELS) else (None, None)
    return i, LEVELS[i][1], nxt[0], nxt[1]
