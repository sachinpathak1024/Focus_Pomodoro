"""Smoke tests for the frontend: every window and section builds, renders and responds (headless)."""
import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent


@pytest.fixture
def app_parts(qapp, isolated_home):
    from focus_pomodoro.services.engine import Engine
    from focus_pomodoro.ui.dashboard import Dashboard
    from focus_pomodoro.ui.widget import Widget
    engine = Engine()
    holder = {}
    widget = Widget(engine, lambda tab="": holder["dash"].show_tab(tab))
    dash = Dashboard(engine, widget)
    holder["dash"] = dash
    widget.on_local_change = dash.refresh_local
    engine.start()
    widget.show()
    yield engine, widget, dash
    dash.close(); widget.panel.close(); widget.close()
    if widget.tray:
        widget.tray.hide()
    engine.close()


def key(widget, k, text="", mods=Qt.KeyboardModifier.NoModifier):
    widget.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, mods, text))


def test_every_section_renders(app_parts, qapp):
    _, widget, dash = app_parts
    dash.show_tab("timer")
    for i in range(dash.nav.count()):
        dash.nav.setCurrentRow(i)
        qapp.processEvents()
        assert not dash.grab().isNull()
    assert not widget.grab().isNull()


def test_timer_controls_and_hero(app_parts, qapp):
    engine, _, dash = app_parts
    dash.show_tab("timer")
    dash.hero_play.click()
    assert engine.data["timer"]["running"]
    dash.tick()
    assert dash.mini_btn.text() == "⏸"
    dash.seg_btns["long"].click()
    assert engine.data["timer"]["mode"] == "long"


def test_floating_timer_keys(app_parts):
    engine, widget, _ = app_parts
    key(widget, Qt.Key.Key_Space, " ")
    assert engine.data["timer"]["running"]
    key(widget, Qt.Key.Key_2, "2")
    assert engine.data["timer"]["mode"] == "short"
    key(widget, Qt.Key.Key_L, "l")
    assert widget.locked
    key(widget, Qt.Key.Key_1, "1")                  # ignored while locked
    assert engine.data["timer"]["mode"] == "short"
    key(widget, Qt.Key.Key_L, "l")
    assert not widget.locked
    before = widget.opt("onTop")
    key(widget, Qt.Key.Key_P, "p")
    assert widget.opt("onTop") is not before
    key(widget, Qt.Key.Key_C, "c")
    assert widget.opt("circle") and widget.width() == widget.height()
    key(widget, Qt.Key.Key_Down, "")
    assert widget.opt("winOpacity") == 90
    key(widget, Qt.Key.Key_Escape, "")              # Esc no longer quits
    assert widget.isVisible()


def test_remote_commands(app_parts):
    engine, widget, _ = app_parts
    widget.run_command("toggle")
    assert engine.data["timer"]["running"]
    widget.run_command("lock")
    assert widget.locked
    widget.run_command("lock-toggle")
    assert not widget.locked
    widget.run_command("long")
    assert engine.data["timer"]["mode"] == "long"


def test_main_window_shortcut_actions(app_parts, qapp):
    engine, _, dash = app_parts
    dash.show_tab("notes")
    dash.new_item()
    assert len(engine.data["notes"]) == 1
    dash.show_tab("sticky")
    dash.new_item()
    assert len(engine.data["stickies"]) == 1
    dash.show_tab("stats")
    dash.find()
    assert dash.current_key() == "tasks"
    tasks = dash.page_by_key["tasks"]
    tasks.title.setText("Write report")
    tasks.add()
    assert engine.data["tasks"][0]["title"] == "Write report"
    assert engine.data["activeTaskId"] == engine.data["tasks"][0]["id"]
    dash.plan_add("2026-01-05", "09:30 Standup")
    assert engine.data["plans"][0]["time"] == "09:30"
