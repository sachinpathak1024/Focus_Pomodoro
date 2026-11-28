"""Application bootstrap and command line.

    focus-pomodoro                 start (or show the running copy)
    focus-pomodoro --dashboard     start and open the main window
    focus-pomodoro toggle          start/pause the running timer (see `--help` for all commands)
"""
import argparse
import logging
import os
import sys

from . import __version__


def parse_args(argv):
    from .services.ipc import COMMANDS
    p = argparse.ArgumentParser(
        prog="focus-pomodoro", description="Glassy floating Pomodoro timer with tasks, planner, notes and more.",
        epilog="commands:\n" + "\n".join(f"  {c:<12} {h}" for c, h in COMMANDS.items()),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", nargs="?", choices=list(COMMANDS), metavar="command",
                   help="send a command to the running app (starting it if needed)")
    p.add_argument("--dashboard", action="store_true", help="open the main window")
    p.add_argument("--version", action="version", version=f"Focus Pomodoro {__version__}")
    p.add_argument("--verbose", "-v", action="store_true", help="log debug information")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # Always-on-top and window positioning need X11 (XWayland) on GNOME Wayland; fall back to Wayland.
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" and "QT_QPA_PLATFORM" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "xcb;wayland"

    from PyQt6.QtWidgets import QApplication

    from .services import ipc

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Focus Pomodoro")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("focus-pomodoro")
    app.setQuitOnLastWindowClosed(False)

    command = args.command or ("dashboard" if args.dashboard else "show")
    if ipc.send(command) == "sent":
        return 0
    if command == "quit":
        return 0

    from .services.engine import Engine
    from .ui.dashboard import Dashboard
    from .ui.widget import Widget

    engine = Engine()
    if engine.first_run:
        engine.import_from_server()          # bring over data from the old Docker version, if it's running
    holder = {}
    widget = Widget(engine, lambda tab="": holder["dash"].show_tab(tab))
    dash = Dashboard(engine, widget)
    holder["dash"] = dash
    widget.on_local_change = dash.refresh_local
    engine.start()
    widget.show()
    server = ipc.InstanceServer(widget.run_command, on_replace=app.quit)

    if command == "dashboard" or engine.first_run:
        dash.show_tab("timer")
    elif command not in ("show",):
        widget.run_command(command)

    app.aboutToQuit.connect(widget.persist)
    app.aboutToQuit.connect(server.close)
    app.aboutToQuit.connect(engine.close)
    return app.exec()
