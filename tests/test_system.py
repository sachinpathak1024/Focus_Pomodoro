import os
import shutil
import subprocess

import pytest

from focus_pomodoro.services.ipc import COMMANDS, parse
from focus_pomodoro.system import desktop


def test_ipc_parse():
    assert parse("toggle v=3.0.0") == ("toggle", "3.0.0")
    assert parse("dashboard") == ("dashboard", None)          # what 2.x sends
    assert parse("show v=2.1.2") == ("show", "2.1.2")
    assert parse("rm -rf v=1") == ("show", "1")               # unknown commands just show the timer
    assert parse("") == ("show", None)
    assert "toggle" in COMMANDS and "quit" in COMMANDS


def test_pretty_binding():
    assert desktop.pretty_binding("<Super><Alt>p") == "Super+Alt+P"
    assert desktop.pretty_binding("<Primary><Shift>F5") == "Ctrl+Shift+F5"


def test_autostart_toggle(tmp_path):
    assert not desktop.autostart_enabled()
    desktop.set_autostart(True)
    text = desktop.autostart_file().read_text()
    assert "Exec=" in text and desktop.autostart_enabled()
    desktop.set_autostart(False)
    assert not desktop.autostart_enabled()


@pytest.fixture
def keyfile_gsettings(tmp_path, monkeypatch):
    """Point gsettings at a throwaway keyfile so the real desktop settings are never touched."""
    if not shutil.which("gsettings"):
        pytest.skip("gsettings not installed")
    monkeypatch.setenv("GSETTINGS_BACKEND", "keyfile")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "gs"))
    if not desktop.gnome_available():
        pytest.skip("GNOME media-keys schema not installed")
    return tmp_path


def test_gnome_shortcuts_install_keep_existing_and_remove(keyfile_gsettings):
    schema = "org.gnome.settings-daemon.plugins.media-keys"
    mine = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/"
    subprocess.run(["gsettings", "set", schema, "custom-keybindings", f"['{mine}']"], check=True, env=os.environ)
    desktop.install_gnome_shortcuts()
    assert desktop.gnome_shortcuts_installed()
    items = desktop._current_list()
    assert items[0] == mine and len(items) == 1 + len(desktop.GLOBAL_SHORTCUTS)
    desktop.install_gnome_shortcuts()                       # idempotent
    assert len(desktop._current_list()) == len(items)
    desktop.remove_gnome_shortcuts()
    assert desktop._current_list() == [mine] and not desktop.gnome_shortcuts_installed()
