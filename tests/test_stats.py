from datetime import date

from focus_pomodoro.core.model import empty_state
from focus_pomodoro.core.stats import focus_by_day, level, nice_day, parse_day, skill_minutes, split_time, streak, summary

TODAY = date(2026, 3, 10)


def h(day, minutes=25, kind="focus", task=None):
    return {"type": kind, "day": day, "minutes": minutes, "taskId": task}


def test_split_time():
    assert split_time("09:30 Gym") == ("09:30", "Gym")
    assert split_time("9.05  Call mum ") == ("09:05", "Call mum")
    assert split_time("25:00 nope") == ("", "25:00 nope")
    assert split_time("Just text") == ("", "Just text")


def test_parse_and_nice_day():
    assert parse_day("2026-03-10") == TODAY
    assert parse_day("garbage") is None and parse_day(None) is None
    assert nice_day(TODAY, TODAY) == "Today"
    assert nice_day(date(2026, 3, 11), TODAY) == "Tomorrow"
    assert nice_day(date(2026, 3, 9), TODAY) == "Yesterday"


def test_streak_counts_back_from_today_or_yesterday():
    by = focus_by_day([h("2026-03-10"), h("2026-03-09"), h("2026-03-07")])
    assert streak(by, TODAY) == 2
    by = focus_by_day([h("2026-03-09"), h("2026-03-08")])
    assert streak(by, TODAY) == 2            # today not started yet: streak still alive
    assert streak({}, TODAY) == 0


def test_summary_ignores_breaks():
    st = empty_state()
    st["history"] = [h("2026-03-10"), h("2026-03-10", 50), h("2026-03-10", 5, "short"), h("2026-03-05")]
    s = summary(st, TODAY)
    assert (s["today"], s["todayMin"], s["week"], s["total"], s["totalMin"]) == (2, 75, 3, 3, 100)
    assert len(s["last14"]) == 14 and s["last14"][-1] == (TODAY, 2)


def test_skill_minutes_from_logs_and_linked_tasks():
    st = empty_state()
    st["tasks"] = [{"id": "t", "skillId": "s"}]
    st["skillLogs"] = [{"skillId": "s", "minutes": 30, "day": "2026-03-10"},
                       {"skillId": "s", "minutes": 60, "day": "2026-01-01"}]
    st["history"] = [h("2026-03-09", task="t"), h("2026-03-09", 5, "short", task="t")]
    tot, week = skill_minutes(st, TODAY)
    assert tot == {"s": 115} and week == {"s": 55}


def test_levels():
    assert level(0)[1] == "Beginner"
    assert level(16)[:2] == (2, "Apprentice") and level(16)[3] == "Competent"
    assert level(5000)[2] is None
