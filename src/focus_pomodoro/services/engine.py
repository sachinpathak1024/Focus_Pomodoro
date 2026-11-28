"""The app's backend service: owns the state, persists it, and tells the UI when it changes.

UI code talks to it only through:
    engine.post(path, body)       # every change (see core/pomodoro.py for the paths)
    engine.state                  # Qt signal(dict) with a fresh snapshot after every change
    engine.export() / engine.path
"""
import json
import logging
import os
import urllib.request
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .. import paths
from ..core.model import SECTIONS
from ..core.pomodoro import Pomodoro
from ..db import Database

log = logging.getLogger(__name__)


class Engine(QObject):
    state = pyqtSignal(dict)
    connected = pyqtSignal(bool)      # kept for the widget's interface; always True for the local store

    def __init__(self, db_path=None, legacy_json=None):
        super().__init__()
        self.db = Database(db_path or paths.db_file())
        self.migrated_from = None
        raw = None
        if self.db.is_new:
            raw = self._read_legacy(Path(legacy_json) if legacy_json else paths.legacy_json_file())
        self.first_run = self.db.is_new and raw is None
        self.core = Pomodoro(raw if raw is not None else self.db.load())
        if self.db.is_new:
            self.db.save(self.core.state)          # create every row once
            if raw is not None:
                self._retire_legacy()
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._check)
        self._tick.start(250)

    # ------------------------------------------------------------------ legacy JSON (2.x) migration
    def _read_legacy(self, path):
        try:
            raw = json.loads(path.read_text())
        except (OSError, ValueError):
            return None
        self.migrated_from = path
        log.info("Migrating data from %s", path)
        return raw if isinstance(raw, dict) else None

    def _retire_legacy(self):
        """Keep the old file as a backup, renamed so 2.x data is never imported twice."""
        try:
            os.replace(self.migrated_from, self.migrated_from.with_name(self.migrated_from.name + ".migrated"))
        except OSError:
            log.warning("Could not rename %s after migrating it", self.migrated_from)

    # ------------------------------------------------------------------ public API
    @property
    def path(self):
        return self.db.path

    @property
    def last_event(self):
        return self.core.last_event

    @property
    def data(self):
        return self.core.state

    def start(self):
        self.connected.emit(True)
        self._emit()

    def snapshot(self):
        return self.core.snapshot()

    def export(self):
        return self.core.export()

    def post(self, path, body=None):
        changed = self.core.post(path, body)
        if changed:
            self._changed(changed)
        return bool(changed)

    def import_from_server(self, url="http://localhost:8080", timeout=2):
        """Copy data from the old Docker/web version if it is running. Returns True on success."""
        try:
            with urllib.request.urlopen(f"{url.rstrip('/')}/api/state", timeout=timeout) as r:
                raw = json.load(r)
        except Exception:
            return False
        return self.post("import", raw)

    def close(self):
        self._tick.stop()
        self.db.close()

    # ------------------------------------------------------------------ internals
    def _check(self):
        changed = self.core.tick()
        if changed:
            self._changed(changed)

    def _changed(self, sections=SECTIONS):
        try:
            self.db.save(self.core.state, sections)
        except Exception:
            log.exception("Saving to %s failed", self.db.path)
        self._emit()

    def _emit(self):
        self.state.emit(self.snapshot())
