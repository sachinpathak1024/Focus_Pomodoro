import json

from focus_pomodoro import paths


def test_first_run_creates_database(qapp, isolated_home):
    from focus_pomodoro.services.engine import Engine
    e = Engine()
    assert e.first_run and paths.db_file().exists()
    e.close()


def test_changes_persist_across_restarts(qapp, isolated_home):
    from focus_pomodoro.services.engine import Engine
    e = Engine()
    seen = []
    e.state.connect(seen.append)
    e.post("settings", {"focusMin": 33})
    e.post("tasks", {"tasks": [{"id": "a", "title": "A"}], "activeTaskId": "a"})
    e.post("collection", {"key": "stickies", "items": [{"id": "s", "text": "hi"}]})
    assert seen and seen[-1]["stickies"][0]["text"] == "hi"
    e.close()
    e2 = Engine()
    assert not e2.first_run
    st = e2.export()
    assert st["settings"]["focusMin"] == 33 and st["activeTaskId"] == "a" and st["stickies"][0]["text"] == "hi"
    e2.close()


def test_ignored_request_does_not_emit(qapp, isolated_home):
    from focus_pomodoro.services.engine import Engine
    e = Engine()
    seen = []
    e.state.connect(seen.append)
    assert e.post("timer", {"action": "bogus"}) is False and seen == []
    e.close()


def test_migrates_2x_json_store_once(qapp, isolated_home):
    from focus_pomodoro.services.engine import Engine
    legacy = paths.legacy_json_file()
    legacy.parent.mkdir(parents=True)
    old = {"settings": {"focusMin": 50, "theme": "ocean"}, "tasks": [{"id": "t", "title": "Old task", "done_pomos": 3}],
           "history": [{"type": "focus", "minutes": 50, "day": "2025-12-01", "end": 1}], "activeTaskId": "t",
           "notes": [{"id": "n", "title": "Note", "text": "body", "strokes": []}],
           "timer": {"mode": "short", "running": False, "remaining": 100, "total": 300, "cycle": 2, "endAt": 0, "startedAt": 0}}
    legacy.write_text(json.dumps(old))
    e = Engine()
    assert not e.first_run and e.migrated_from == legacy
    st = e.export()
    assert st["settings"]["focusMin"] == 50 and st["tasks"] == old["tasks"] and st["notes"] == old["notes"]
    assert st["timer"]["mode"] == "short" and st["timer"]["cycle"] == 2
    assert not legacy.exists() and legacy.with_name("data.json.migrated").exists()
    e.close()
    e2 = Engine()                       # second start reads the database, not the old file
    assert e2.migrated_from is None and e2.export()["tasks"] == old["tasks"]
    e2.close()


def test_corrupt_legacy_file_is_left_alone(qapp, isolated_home):
    from focus_pomodoro.services.engine import Engine
    legacy = paths.legacy_json_file()
    legacy.parent.mkdir(parents=True)
    legacy.write_text("{not json")
    e = Engine()
    assert e.first_run and legacy.exists()
    e.close()
