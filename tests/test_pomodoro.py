from focus_pomodoro.core.model import DEFAULT_SETTINGS, empty_state
from focus_pomodoro.core.pomodoro import Pomodoro


def make(clock, **settings):
    st = empty_state()
    st["settings"].update(settings)
    return Pomodoro(st, clock=clock)


def test_fresh_state_is_a_stopped_focus_session(clock):
    p = Pomodoro(clock=clock)
    assert p.timer["mode"] == "focus" and not p.timer["running"]
    assert p.remaining() == 25 * 60


def test_start_pause_resume_counts_down(clock):
    p = make(clock)
    assert p.post("timer", {"action": "start"}) == {"timer"}
    clock.advance(60)
    assert p.remaining() == 24 * 60
    p.post("timer", {"action": "pause"})
    clock.advance(300)
    assert p.remaining() == 24 * 60          # paused time doesn't count
    p.post("timer", {"action": "toggle"})
    clock.advance(30)
    assert p.remaining() == 24 * 60 - 30


def test_finishing_focus_logs_history_credits_task_and_starts_a_break(clock):
    p = make(clock)
    p.post("tasks", {"tasks": [{"id": "t1", "title": "Write", "done_pomos": 0}], "activeTaskId": "t1"})
    p.post("timer", {"action": "start"})
    clock.advance(25 * 60)
    assert p.tick() == {"timer", "history", "tasks"}
    h = p.state["history"][-1]
    assert h["type"] == "focus" and h["minutes"] == 25 and h["taskId"] == "t1"
    assert p.state["tasks"][0]["done_pomos"] == 1
    assert p.timer["mode"] == "short" and not p.timer["running"]
    assert p.last_event["finished"] == "focus" and p.last_event["next"] == "short"


def test_long_break_after_every_n_sessions(clock):
    p = make(clock, longEvery=2, autoStartBreaks=True, autoStartFocus=True)
    modes = []
    p.post("timer", {"action": "start"})
    for _ in range(4):
        clock.advance(p.remaining())
        p.tick()
        modes.append(p.timer["mode"])
    assert modes == ["short", "focus", "long", "focus"]
    assert p.timer["running"]                # auto-start honoured


def test_tick_does_nothing_before_time_is_up(clock):
    p = make(clock)
    p.post("timer", {"action": "start"})
    clock.advance(10)
    assert p.tick() == set()


def test_skip_and_mode_and_reset(clock):
    p = make(clock)
    p.post("timer", {"action": "skip"})
    assert p.timer["mode"] == "short" and p.state["history"] == []
    p.post("timer", {"action": "mode", "mode": "long"})
    assert p.timer["mode"] == "long" and p.remaining() == 15 * 60
    p.post("timer", {"action": "start"}); clock.advance(100); p.post("timer", {"action": "reset"})
    assert p.remaining() == 15 * 60 and not p.timer["running"]


def test_invalid_requests_are_ignored(clock):
    p = make(clock)
    assert p.post("timer", {"action": "explode"}) == set()
    assert p.post("timer", {"action": "mode", "mode": "nap"}) == set()
    assert p.post("collection", {"key": "secrets", "items": []}) == set()
    assert p.post("nope") == set()


def test_settings_are_validated_and_clamped(clock):
    p = make(clock)
    p.post("settings", {"focusMin": 999, "volume": -5, "sound": 3, "glass": "yes", "unknown": 1, "theme": "ocean"})
    s = p.settings
    assert s["focusMin"] == 180 and s["volume"] == 0
    assert s["sound"] == DEFAULT_SETTINGS["sound"] and s["glass"] is True and "unknown" not in s
    assert s["theme"] == "ocean"


def test_new_length_applies_to_an_unstarted_timer_only(clock):
    p = make(clock)
    p.post("settings", {"focusMin": 50})
    assert p.remaining() == 50 * 60
    p.post("timer", {"action": "start"}); clock.advance(60)
    p.post("settings", {"focusMin": 10})
    assert p.remaining() == 49 * 60


def test_import_replaces_tasks_but_keeps_sections_missing_from_backup(clock):
    p = make(clock)
    p.post("collection", {"key": "notes", "items": [{"id": "n1", "title": "keep me"}]})
    p.post("import", {"settings": {"focusMin": 40}, "tasks": [{"id": "x", "title": "imported"}]})
    assert p.state["tasks"][0]["title"] == "imported"
    assert p.state["notes"][0]["title"] == "keep me"
    assert p.settings["focusMin"] == 40


def test_reset_settings(clock):
    p = make(clock, focusMin=50)
    p.post("settings/reset")
    assert p.settings == DEFAULT_SETTINGS


def test_snapshot_is_a_copy(clock):
    p = make(clock)
    snap = p.snapshot()
    snap["tasks"].append({"id": "sneaky"})
    assert p.state["tasks"] == [] and snap["serverNow"] == clock()
