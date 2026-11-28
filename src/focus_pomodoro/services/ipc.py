"""Single-instance handling and remote commands.

Only one copy of the app runs per user. Launching it again sends a command to the running copy over a
local socket, e.g. `focus-pomodoro toggle`, which is what makes system-wide keyboard shortcuts possible.

Wire format (one message per connection, UTF-8):  "<command> v=<version>"
If the running copy is a different version (the app was updated while it was running), it answers
"replace" and quits, and the new copy takes over.
"""
import os

from PyQt6.QtCore import QThread
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from .. import __version__

#: command -> help text (shown by `focus-pomodoro --help`)
COMMANDS = {
    "show": "show the floating timer (unlocks it)",
    "dashboard": "open the main window",
    "toggle": "start or pause the timer",
    "start": "start the timer",
    "pause": "pause the timer",
    "reset": "reset the current session",
    "skip": "skip to the next session",
    "focus": "switch to a focus session",
    "short": "switch to a short break",
    "long": "switch to a long break",
    "lock": "lock the floating timer",
    "unlock": "unlock the floating timer",
    "lock-toggle": "lock or unlock the floating timer",
    "hide": "hide the floating timer",
    "quit": "quit the app",
}


def server_key():
    return os.environ.get("FOCUS_POMODORO_KEY", f"focus-pomodoro-app-{os.getuid()}")


def send(command, key=None):
    """Deliver `command` to a running copy.

    Returns "sent" when a running copy handled it, "replaced" when an older copy quit so that this one can
    take over, or "none" when no copy is running.
    """
    sock = QLocalSocket()
    sock.connectToServer(key or server_key())
    if not sock.waitForConnected(300):
        return "none"
    sock.write(f"{command} v={__version__}".encode())
    sock.flush()
    sock.waitForBytesWritten(500)
    if sock.waitForReadyRead(1500) and b"replace" in bytes(sock.readAll()):
        sock.waitForDisconnected(3000)
        QThread.msleep(800)                  # let the old copy finish quitting
        return "replaced"
    return "sent"


def parse(msg):
    """'toggle v=3.0.0' -> ('toggle', '3.0.0'). Messages from 2.x have no command word other than show/dashboard."""
    msg = msg.strip()
    version = None
    if " v=" in f" {msg}":
        msg, _, version = f" {msg}".rpartition(" v=")
        msg = msg.strip()
    cmd = msg.split()[0] if msg else "show"
    return (cmd if cmd in COMMANDS else "show"), (version.strip() if version else None)


class InstanceServer:
    """Listens for commands from later launches. `handler(command)` runs in the GUI thread."""

    def __init__(self, handler, on_replace, key=None):
        self.key = key or server_key()
        self.handler, self.on_replace = handler, on_replace
        QLocalServer.removeServer(self.key)
        self.server = QLocalServer()
        self.server.listen(self.key)
        self.server.newConnection.connect(self._on_conn)

    def _on_conn(self):
        c = self.server.nextPendingConnection()
        if c is None:
            return

        def handle():
            cmd, version = parse(bytes(c.readAll()).decode(errors="ignore"))
            if version and version != __version__:
                c.write(b"replace")                       # a different version was installed: hand over
                c.flush()
                c.waitForBytesWritten(500)
                self.close()
                self.on_replace()
                return
            c.write(b"ok")
            c.flush()
            self.handler(cmd)

        c.readyRead.connect(handle)
        if c.bytesAvailable():
            handle()

    def close(self):
        self.server.close()
