import sqlite3

import pytest

from focus_pomodoro.core.model import COLLECTIONS, empty_state
from focus_pomodoro.db import SCHEMA_VERSION, Database


def sample():
    st = empty_state()
    st["settings"]["focusMin"] = 42
    st["activeTaskId"] = "t2"
    st["tasks"] = [{"id": "t1", "title": "One", "done": True, "priority": 2, "due": "2026-01-02", "custom": [1, 2]},
                   {"id": "t2", "title": "Two ü", "est": 3}]
    st["history"] = [{"type": "focus", "start": 1, "end": 2, "minutes": 25, "day": "2026-01-01", "taskId": "t1"}]
    for i, k in enumerate(COLLECTIONS):
        st[k] = [{"id": f"{k}{i}", "title": k, "updated": i}]
    st["notes"][0]["strokes"] = [{"c": "#000", "w": 2, "a": 1, "p": [[1, 2], [3, 4]]}]
    return st


def test_round_trip_is_lossless(tmp_path):
    db = Database(tmp_path / "f.db")
    st = sample()
    db.save(st)
    db.close()
    db2 = Database(tmp_path / "f.db")
    assert not db2.is_new
    assert db2.load() == st


def test_new_database_has_current_schema(tmp_path):
    db = Database(tmp_path / "f.db")
    assert db.is_new and db.version == SCHEMA_VERSION
    tables = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"settings", "app_state", "tasks", "sessions", "items"} <= tables


def test_refuses_a_database_from_a_newer_version(tmp_path):
    path = tmp_path / "f.db"
    con = sqlite3.connect(path); con.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}"); con.close()
    with pytest.raises(RuntimeError, match="newer"):
        Database(path)


def test_partial_save_only_touches_given_sections(tmp_path):
    db = Database(tmp_path / "f.db")
    st = sample()
    db.save(st)
    st["tasks"] = []
    st["settings"]["focusMin"] = 10
    db.save(st, {"settings"})
    loaded = db.load()
    assert loaded["settings"]["focusMin"] == 10
    assert len(loaded["tasks"]) == 2


def test_history_appends_without_rewriting_and_clears(tmp_path):
    db = Database(tmp_path / "f.db")
    st = sample()
    db.save(st)
    first_rowid = db.conn.execute("SELECT MIN(id) FROM sessions").fetchone()[0]
    st["history"].append({"type": "short", "minutes": 5, "day": "2026-01-01"})
    db.save(st, {"history"})
    assert db.conn.execute("SELECT MIN(id) FROM sessions").fetchone()[0] == first_rowid
    assert db.load()["history"] == st["history"]
    st["history"] = []
    db.save(st, {"history"})
    assert db.load()["history"] == []


def test_history_replaced_when_it_was_edited(tmp_path):
    db = Database(tmp_path / "f.db")
    st = sample()
    db.save(st)
    st["history"] = [{"type": "long", "minutes": 15}, {"type": "focus", "minutes": 25}]
    db.save(st, {"history"})
    assert db.load()["history"] == st["history"]


def test_records_without_or_with_duplicate_ids_survive(tmp_path):
    db = Database(tmp_path / "f.db")
    st = empty_state()
    st["tasks"] = [{"title": "no id"}, {"id": "a", "title": "A"}, {"id": "a", "title": "dup"}]
    st["plans"] = [{"title": "p"}, {"title": "q"}]
    db.save(st)
    loaded = db.load()
    assert loaded["tasks"] == st["tasks"] and loaded["plans"] == st["plans"]


def test_indexed_columns_are_queryable(tmp_path):
    db = Database(tmp_path / "f.db")
    db.save(sample())
    assert db.conn.execute("SELECT title FROM tasks WHERE due = '2026-01-02'").fetchone() == ("One",)
    assert db.conn.execute("SELECT SUM(minutes) FROM sessions WHERE day = '2026-01-01'").fetchone() == (25,)


def test_failed_save_rolls_back(tmp_path):
    db = Database(tmp_path / "f.db")
    st = sample()
    db.save(st)
    bad = sample()
    bad["tasks"] = [{"id": "x", "title": object()}]          # not JSON-serialisable
    with pytest.raises(TypeError):
        db.save(bad, {"settings", "tasks"})
    assert db.load()["tasks"] == st["tasks"]
