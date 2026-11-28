"""Desktop notifications through `notify-send` (libnotify)."""
import shutil
import subprocess

from ..ui.assets import ICON


def notify(title, body):
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "Focus Pomodoro", "-i", str(ICON), title, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
