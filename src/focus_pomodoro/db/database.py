"""SQLite persistence for the app state (see core/model.py for its shape).

Design
------
* One file, opened in WAL mode; every save is one transaction, so a crash never leaves half-written data.
* The schema is versioned with ``PRAGMA user_version`` and upgraded by the ordered MIGRATIONS list.
  To change the schema, append a migration; never edit an old one.
* Each record keeps its full JSON in a ``data`` column (lossless: fields added by newer versions or
  plugins survive a round trip). The frequently queried fields are also real, indexed columns.
* ``save(state, sections)`` writes only the sections that changed. Session history is append-mostly, so
  new sessions are inserted without rewriting the old ones.
"""
import json
import sqlite3
from pathlib import Path

from ..core.model import COLLECTIONS, SECTIONS

MIGRATIONS = [
    # 1: initial schema (3.0.0)
    """
    CREATE TABLE settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL                    -- JSON
    );
    CREATE TABLE app_state (                   -- the timer and the active task
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL                    -- JSON
    );
    CREATE TABLE tasks (
        id        TEXT PRIMARY KEY,
        position  INTEGER NOT NULL,
        title     TEXT NOT NULL DEFAULT '',
        done      INTEGER NOT NULL DEFAULT 0,
        priority  INTEGER NOT NULL DEFAULT 0,
        due       TEXT,                        -- YYYY-MM-DD
        tag       TEXT,
        skill_id  TEXT,
        created   INTEGER,                     -- ms since epoch
        data      TEXT NOT NULL                -- full JSON record
    );
    CREATE INDEX tasks_due ON tasks(due);
    CREATE TABLE sessions (                    -- finished focus sessions and breaks
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        type      TEXT NOT NULL,               -- focus | short | long
        start_ms  INTEGER,
        end_ms    INTEGER,
        minutes   INTEGER,
        day       TEXT,                        -- YYYY-MM-DD (local)
        task_id   TEXT,
        data      TEXT NOT NULL
    );
    CREATE INDEX sessions_day ON sessions(day);
    CREATE INDEX sessions_task ON sessions(task_id);
    CREATE TABLE items (                       -- skills, skillLogs, notes, plans, stickies
        collection TEXT NOT NULL,
        id         TEXT NOT NULL,
        position   INTEGER NOT NULL,
        updated    INTEGER,
        data       TEXT NOT NULL,
        PRIMARY KEY (collection, id)
    );
    """,
]
SCHEMA_VERSION = len(MIGRATIONS)


def _dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def _unique_ids(items):
    """Database ids for a list of records: their own "id" when present and unique, else a positional one."""
    seen, out = set(), []
    for i, it in enumerate(items):
        rid = it.get("id") if isinstance(it, dict) else None
        rid = str(rid) if rid not in (None, "") else None
        if rid is None or rid in seen:
            rid = f"_pos{i}"
            while rid in seen:
                rid += "_"
        seen.add(rid)
        out.append(rid)
    return out


class Database:
    def __init__(self, path):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.is_new = str(path) == ":memory:" or not self.path.exists()
        self.conn = sqlite3.connect(str(path), isolation_level=None)   # explicit transactions below
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    # ------------------------------------------------------------------ schema
    @property
    def version(self):
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def _migrate(self):
        v = self.version
        if v > SCHEMA_VERSION:
            raise RuntimeError(f"{self.path} was created by a newer Focus Pomodoro (schema {v}); please update the app.")
        for n in range(v, SCHEMA_VERSION):
            self.conn.execute("BEGIN")
            try:
                for stmt in filter(str.strip, MIGRATIONS[n].split(";")):
                    self.conn.execute(stmt)
                self.conn.execute(f"PRAGMA user_version = {n + 1}")
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------ read
    def load(self):
        """The stored state as a plain dict (missing parts are simply absent)."""
        c = self.conn
        out = {}
        settings = {k: json.loads(v) for k, v in c.execute("SELECT key, value FROM settings")}
        if settings:
            out["settings"] = settings
        for k, v in c.execute("SELECT key, value FROM app_state"):
            out[k] = json.loads(v)
        out["tasks"] = [json.loads(d) for (d,) in c.execute("SELECT data FROM tasks ORDER BY position")]
        out["history"] = [json.loads(d) for (d,) in c.execute("SELECT data FROM sessions ORDER BY id")]
        for col in COLLECTIONS:
            out[col] = [json.loads(d) for (d,) in
                        c.execute("SELECT data FROM items WHERE collection = ? ORDER BY position", (col,))]
        return out

    # ------------------------------------------------------------------ write
    def save(self, state, sections=SECTIONS):
        sections = set(sections)
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            if "settings" in sections:
                c.execute("DELETE FROM settings")
                c.executemany("INSERT INTO settings(key, value) VALUES (?, ?)",
                              [(k, _dump(v)) for k, v in state["settings"].items()])
            for key in ("timer", "activeTaskId"):
                if key in sections:
                    c.execute("INSERT OR REPLACE INTO app_state(key, value) VALUES (?, ?)", (key, _dump(state.get(key))))
            if "tasks" in sections:
                self._save_tasks(state["tasks"])
            if "history" in sections:
                self._save_history(state["history"])
            for col in COLLECTIONS:
                if col in sections:
                    self._save_items(col, state.get(col, []))
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise

    def _save_tasks(self, tasks):
        c = self.conn
        c.execute("DELETE FROM tasks")
        rows = []
        for i, (rid, t) in enumerate(zip(_unique_ids(tasks), tasks, strict=True)):
            t = t if isinstance(t, dict) else {}
            rows.append((rid, i, str(t.get("title", "")), int(bool(t.get("done"))), int(t.get("priority") or 0),
                         t.get("due") or None, t.get("tag") or None, t.get("skillId"), t.get("created"), _dump(t)))
        c.executemany("INSERT INTO tasks(id, position, title, done, priority, due, tag, skill_id, created, data)"
                      " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)

    @staticmethod
    def _session_row(h):
        h = h if isinstance(h, dict) else {}
        return (str(h.get("type", "")), h.get("start"), h.get("end"), h.get("minutes"), h.get("day"),
                h.get("taskId"), _dump(h))

    def _save_history(self, history):
        c = self.conn
        n = c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        if len(history) >= n and n > 0:
            last = c.execute("SELECT data FROM sessions ORDER BY id DESC LIMIT 1").fetchone()
            appended = last is not None and json.loads(last[0]) == history[n - 1]
        else:
            appended = n == 0
        if not appended:
            c.execute("DELETE FROM sessions")
            n = 0
        c.executemany("INSERT INTO sessions(type, start_ms, end_ms, minutes, day, task_id, data)"
                      " VALUES (?, ?, ?, ?, ?, ?, ?)", [self._session_row(h) for h in history[n:]])

    def _save_items(self, col, items):
        c = self.conn
        c.execute("DELETE FROM items WHERE collection = ?", (col,))
        c.executemany("INSERT INTO items(collection, id, position, updated, data) VALUES (?, ?, ?, ?, ?)",
                      [(col, rid, i, (it.get("updated") if isinstance(it, dict) else None), _dump(it))
                       for i, (rid, it) in enumerate(zip(_unique_ids(items), items, strict=True))])

    def close(self):
        self.conn.close()
