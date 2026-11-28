import os
import sys
from pathlib import Path

import pytest

# Headless Qt, and never touch the real user's data, settings or running app.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["FOCUS_POMODORO_KEY"] = f"focus-pomodoro-test-{os.getpid()}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("FOCUS_POMODORO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path / "home"


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


class FakeClock:
    def __init__(self, t=1_700_000_000_000):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += int(seconds * 1000)


@pytest.fixture
def clock():
    return FakeClock()
