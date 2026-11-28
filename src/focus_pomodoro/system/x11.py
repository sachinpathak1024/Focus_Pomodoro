"""Window-manager hints sent directly over X11 (used on X11 sessions and through XWayland on GNOME).

GNOME drops "always on top" whenever a window is re-mapped (which Qt does when window flags change,
e.g. when the timer is locked), even though Qt still asks for it. `set_above` re-asserts it with a
standard _NET_WM_STATE client message. It is a no-op when not running on X11.
"""
import ctypes
import logging

log = logging.getLogger(__name__)
_X11 = {}

_NET_WM_STATE_REMOVE, _NET_WM_STATE_ADD = 0, 1
_CLIENT_MESSAGE = 33
_SUBSTRUCTURE_MASK = (1 << 20) | (1 << 19)      # SubstructureRedirect | SubstructureNotify


class _Msg(ctypes.Structure):                   # XClientMessageEvent
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int), ("l", ctypes.c_long * 5)]


class _Event(ctypes.Union):                     # XEvent
    _fields_ = [("m", _Msg), ("pad", ctypes.c_long * 24)]


def _display():
    if "dpy" not in _X11:
        x = ctypes.cdll.LoadLibrary("libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
        x.XFlush.argtypes = [ctypes.c_void_p]
        _X11["lib"], _X11["dpy"] = x, x.XOpenDisplay(None)
    return _X11["lib"], _X11["dpy"]


def set_above(window_id, on, platform="xcb"):
    """Ask the window manager to keep `window_id` above other windows (or stop doing so)."""
    if platform != "xcb":
        return
    try:
        x, dpy = _display()
        if not dpy:
            return
        ev = _Event()
        ev.m.type, ev.m.send_event, ev.m.display, ev.m.window, ev.m.format = _CLIENT_MESSAGE, 1, dpy, window_id, 32
        ev.m.message_type = x.XInternAtom(dpy, b"_NET_WM_STATE", 0)
        ev.m.l[0] = _NET_WM_STATE_ADD if on else _NET_WM_STATE_REMOVE
        ev.m.l[1] = x.XInternAtom(dpy, b"_NET_WM_STATE_ABOVE", 0)
        ev.m.l[3] = 1                            # source indication: normal application
        x.XSendEvent(dpy, x.XDefaultRootWindow(dpy), 0, _SUBSTRUCTURE_MASK, ctypes.byref(ev))
        x.XFlush(dpy)
    except Exception:
        log.debug("set_above failed", exc_info=True)
