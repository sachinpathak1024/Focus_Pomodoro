"""The floating glass timer window (frontend).

  drag            move            edges / corner drag   resize
  mouse wheel     transparency    Ctrl + wheel          size
  double-click    mini/normal     right-click           menu (themes, sizes, ...)
Keyboard shortcuts: see ui/shortcuts.py (TIMER).

Window-only options (position, size, lock, shape...) live in widget.json on this computer; everything
else comes from the engine's state.
"""
import json
import math
import os
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import QApplication, QCheckBox, QLabel, QMenu, QSlider, QSystemTrayIcon, QVBoxLayout, QWidget

from .. import paths
from ..core.themes import THEMES, theme_patch
from ..system import x11
from ..system.notify import notify
from ..system.sound import play_sound
from .assets import ICON

MODE_LABEL = {"focus": "FOCUS", "short": "SHORT BREAK", "long": "LONG BREAK"}
SIZES = {"Mini": (190, 72), "Small": (200, 220), "Medium": (250, 280), "Large": (330, 360)}
CIRCLE_SIZES = {"Mini": 120, "Small": 170, "Medium": 230, "Large": 300}


def load_conf():
    try:
        return json.loads(paths.widget_conf_file().read_text())
    except (OSError, ValueError):
        return {}


def save_conf(c):
    f = paths.widget_conf_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, indent=1))
    os.replace(tmp, f)


# ---------------------------------------------------------------- glass drawing
def mix(c, other, t):
    return QColor(round(c.red() + (other.red() - c.red()) * t), round(c.green() + (other.green() - c.green()) * t),
                  round(c.blue() + (other.blue() - c.blue()) * t))


def draw_card(p, rect, r, bg, glass, line=None):
    """Rounded card. Glass = tinted translucent fill + top sheen + light-catching edge."""
    path = QPainterPath(); path.addRoundedRect(rect, r, r)
    a = bg.alphaF()
    if not glass:
        p.fillPath(path, bg)
        p.setPen(QPen(line or QColor(255, 255, 255, 38), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        return
    white = QColor(255, 255, 255)
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    c1 = mix(bg, white, 0.22); c1.setAlphaF(min(1, a * 0.85 + 0.06))
    c2 = QColor(bg); c2.setAlphaF(min(1, a * 0.95 + 0.04))
    g.setColorAt(0, c1); g.setColorAt(1, c2)
    p.fillPath(path, g)
    # soft sheen on the upper part
    sheen = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + rect.height() * 0.55))
    sheen.setColorAt(0, QColor(255, 255, 255, 60)); sheen.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillPath(path, sheen)
    # diagonal light streak
    streak = QLinearGradient(rect.topLeft(), rect.bottomRight())
    streak.setColorAt(0.0, QColor(255, 255, 255, 0)); streak.setColorAt(0.30, QColor(255, 255, 255, 0))
    streak.setColorAt(0.36, QColor(255, 255, 255, 22)); streak.setColorAt(0.44, QColor(255, 255, 255, 0))
    p.fillPath(path, streak)
    # bright top edge fading to a faint bottom edge
    edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    edge.setColorAt(0, QColor(255, 255, 255, 150)); edge.setColorAt(0.5, QColor(255, 255, 255, 40))
    edge.setColorAt(1, QColor(255, 255, 255, 70))
    p.setPen(QPen(edge, 1.2)); p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


# ---------------------------------------------------------------- tuning panel
class TunePanel(QWidget):
    """Glass popup with transparency sliders and window options."""

    def __init__(self, w):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.w = w
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("""
            QLabel { color: white; font-size: 12px; }
            QLabel#title { font-size: 13px; font-weight: bold; }
            QCheckBox { color: white; font-size: 12px; spacing: 8px; }
            QCheckBox::indicator { width: 15px; height: 15px; border-radius: 4px; border: 1px solid rgba(255,255,255,140);
                                   background: rgba(255,255,255,25); }
            QCheckBox::indicator:checked { background: rgba(255,255,255,230); border-color: white;
                                           image: none; }
            QSlider::groove:horizontal { height: 6px; border-radius: 3px; background: rgba(255,255,255,50); }
            QSlider::sub-page:horizontal { border-radius: 3px; background: rgba(255,255,255,190); }
            QSlider::handle:horizontal { width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: white; }
        """)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(8)
        t = QLabel("Timer appearance"); t.setObjectName("title"); lay.addWidget(t)

        self.vis_lbl, self.vis = self.slider(lay, 10, 100)
        self.vis.valueChanged.connect(self.on_vis)
        self.bg_lbl, self.bgs = self.slider(lay, 0, 100)
        self.bgs.valueChanged.connect(self.on_bg)
        self.bgs.sliderReleased.connect(lambda: w.set_settings(opacity=self.bgs.value()))

        self.checks = {}
        for key, label in (("glass", "Glass effect"), ("onTop", "Always on top of other apps"),
                           ("locked", "Lock timer (clicks do nothing)"),
                           ("clickThrough", "Click-through when locked (clicks reach apps below)"),
                           ("solidOnHover", "Show fully while the mouse is over it"),
                           ("circle", "Circular shape")):
            cb = QCheckBox(label); lay.addWidget(cb)
            cb.toggled.connect(lambda v, k=key: w.set_option(k, v))
            self.checks[key] = cb
        hint = QLabel("Unlock: the lock icon, the tray icon,\nor open Focus Pomodoro again from the launcher.")
        hint.setStyleSheet("color: rgba(255,255,255,150); font-size: 11px;")
        lay.addWidget(hint)
        self.setFixedWidth(330)

    def slider(self, lay, lo, hi):
        lbl = QLabel(); lay.addWidget(lbl)
        sl = QSlider(Qt.Orientation.Horizontal); sl.setRange(lo, hi); lay.addWidget(sl)
        return lbl, sl

    def sync(self):
        c = self.w.conf
        for k, cb in self.checks.items():
            cb.blockSignals(True); cb.setChecked(self.w.opt(k)); cb.blockSignals(False)
        self.vis.blockSignals(True); self.vis.setValue(c.get("winOpacity", 100)); self.vis.blockSignals(False)
        bgv = self.w.S["opacity"] if self.w.S else 85
        self.bgs.blockSignals(True); self.bgs.setValue(bgv); self.bgs.blockSignals(False)
        self.vis_lbl.setText(f"Whole timer visibility: {self.vis.value()}%")
        self.bg_lbl.setText(f"Background (glass) opacity: {bgv}%")

    def on_vis(self, v):
        self.vis_lbl.setText(f"Whole timer visibility: {v}%")
        self.w.set_option("winOpacity", v)

    def on_bg(self, v):
        self.bg_lbl.setText(f"Background (glass) opacity: {v}%")
        if self.w.S:
            self.w.S["opacity"] = v; self.w.update()
        if not self.bgs.isSliderDown():
            self.w.set_settings(opacity=v)

    def open_near(self, widget):
        self.sync(); self.adjustSize()
        g = widget.frameGeometry(); scr = widget.screen().availableGeometry()
        x = min(max(scr.left(), g.left()), scr.right() - self.width())
        y = g.bottom() + 6 if g.bottom() + 6 + self.height() < scr.bottom() else g.top() - self.height() - 6
        self.move(x, max(scr.top(), y)); self.show()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(self.w.S["bg"] if self.w.S else "#1e1e24"); bg.setAlphaF(0.88)
        draw_card(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, bg, True)


# ---------------------------------------------------------------- the widget
class Widget(QWidget):
    EDGE = 7

    def __init__(self, engine, open_dashboard):
        super().__init__()
        self.conf = load_conf()
        self.api = engine
        self._open_dashboard = open_dashboard
        self.app_state = None
        self.offset = 0.0          # server clock - local clock (s)
        self.online = False
        self.seen_event = None
        self.hover = os.environ.get("FORCE_HOVER") == "1"
        self.hits = []             # (QRectF, callback)
        self.drag_op = False
        self.prev_size = None
        self.flash_until = 0

        self.setWindowTitle("Focus Pomodoro")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setMinimumSize(110, 56)
        self.apply_flags()
        w, h = self.conf.get("size", (250, 280))
        self.resize(w, h)
        if "pos" in self.conf:
            self.move(*self.conf["pos"])
        else:
            g = QApplication.primaryScreen().availableGeometry()
            self.move(g.right() - w - 24, g.top() + 24)

        self.panel = TunePanel(self)
        self.tray = None
        self.setup_tray()
        self.api.state.connect(self.on_state)
        self.api.connected.connect(self.on_conn)
        self.api.start()
        t = QTimer(self); t.timeout.connect(self.update); t.start(250)
        self.save_timer = QTimer(self); self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.persist)

    # -------------------------------------------------- config / flags
    DEFAULTS = {"circle": False, "onTop": True, "glass": True, "locked": False, "clickThrough": False, "solidOnHover": False,
                "taskbar": True, "sound": True, "winOpacity": 100}

    def opt(self, key):
        return self.conf.get(key, self.DEFAULTS[key])

    @property
    def locked(self):
        return self.opt("locked")

    def set_option(self, key, value):
        self.conf[key] = value
        save_conf(self.conf)
        if key in ("onTop", "locked", "clickThrough", "taskbar"):
            self.apply_flags()
        if key == "circle":
            d = CIRCLE_SIZES["Medium"] if value else None
            if value:
                self.set_size(d, d)
            else:
                self.clearMask(); self.set_size(*SIZES["Medium"])
            self.update_mask()
        if key == "locked" and value and self.opt("clickThrough"):
            notify("Timer locked 🔒", "Clicks now go to the apps underneath. Unlock from the tray icon, "
                                     "or open Focus Pomodoro again from the launcher.")
        if self.panel.isVisible():
            self.panel.sync()
        if getattr(self, "on_local_change", None):
            self.on_local_change()
        self.update_tray()
        self.update()

    def apply_flags(self):
        flags = Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
        if self.opt("onTop"):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if not self.opt("taskbar"):
            flags |= Qt.WindowType.Tool
        if self.opt("locked") and self.opt("clickThrough"):
            flags |= Qt.WindowType.WindowTransparentForInput
        top = Qt.WindowType.WindowStaysOnTopHint
        if flags != self.windowFlags() and (flags | top) == (self.windowFlags() | top) \
                and self.isVisible() and QApplication.platformName() == "xcb":
            self.overrideWindowFlags(flags)        # only on-top changed: keep the window, tell the WM directly
        elif flags != self.windowFlags():
            visible = self.isVisible()
            self.setWindowFlags(flags)
            if visible:
                self.show()
        self.keep_on_top()

    def showEvent(self, e):
        super().showEvent(e)
        self.keep_on_top()

    def keep_on_top(self):
        """GNOME drops "always on top" whenever the window is re-mapped (e.g. when it is locked),
        even though Qt still asks for it, so re-assert it directly a moment after any change."""
        def again():
            if self.isVisible():
                x11.set_above(int(self.winId()), self.opt("onTop"), QApplication.platformName())
        for ms in (60, 300, 800, 1500):
            QTimer.singleShot(ms, again)

    def setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(QIcon(str(ICON)), self)
        self.tray.activated.connect(lambda r: self.unlock_or_show() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.update_tray()
        self.tray.show()

    def update_tray(self):
        if not self.tray:
            return
        m = QMenu()
        m.addAction("Start / pause", lambda: self.timer("toggle"))
        m.addAction("Unlock timer 🔓" if self.locked else "Lock timer 🔒", lambda: self.set_option("locked", not self.locked))
        a = m.addAction("Always on top"); a.setCheckable(True); a.setChecked(self.opt("onTop"))
        a.toggled.connect(lambda v: self.set_option("onTop", v))
        m.addAction("Show timer", self.unlock_or_show)
        m.addAction("Hide timer", self.hide)
        m.addAction("Appearance…", lambda: self.panel.open_near(self))
        m.addAction("Open dashboard", self.open_dashboard)
        m.addAction("Keyboard shortcuts", lambda: self.open_dashboard("data"))
        m.addSeparator()
        m.addAction("Quit", QApplication.quit)
        self._tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.setToolTip("Focus Pomodoro" + (" (locked)" if self.locked else ""))

    def unlock_or_show(self):
        if self.locked:
            self.set_option("locked", False)
        self.show(); self.raise_(); self.activateWindow()

    def run_command(self, cmd):
        """Commands from `focus-pomodoro <command>` and the main window (see services/ipc.py COMMANDS)."""
        if cmd in ("toggle", "start", "pause", "reset", "skip"):
            self.timer(cmd)
        elif cmd in ("focus", "short", "long"):
            self.timer("mode", cmd)
        elif cmd == "lock":
            self.set_option("locked", True)
        elif cmd == "unlock":
            self.set_option("locked", False)
        elif cmd == "lock-toggle":
            self.set_option("locked", not self.locked)
        elif cmd == "hide":
            self.hide()
        elif cmd == "dashboard":
            self.open_dashboard()
        elif cmd == "quit":
            QApplication.quit()
        else:
            self.unlock_or_show()

    def persist(self):
        self.conf["size"] = [self.width(), self.height()]
        self.conf["pos"] = [self.x(), self.y()]
        save_conf(self.conf)

    def moveEvent(self, e):
        self.save_timer.start(400)

    def update_mask(self):
        """In circle mode, clicks outside the circle go to the apps underneath."""
        if self.opt("circle"):
            D = min(self.width(), self.height())
            x, y = (self.width() - D) // 2, (self.height() - D) // 2
            self.setMask(QRegion(x - 1, y - 1, D + 2, D + 2, QRegion.RegionType.Ellipse))
        else:
            self.clearMask()

    def resizeEvent(self, e):
        self.update_mask()
        self.save_timer.start(400)

    # -------------------------------------------------- state
    @property
    def S(self):
        return self.app_state["settings"] if self.app_state else None

    def on_conn(self, ok):
        self.online = ok
        self.update()

    def on_state(self, st):
        self.offset = st["serverNow"] / 1000 - time.time()
        ev = st.get("lastEvent")
        ev_id = ev["id"] if ev else 0
        if self.seen_event is not None and ev_id > self.seen_event:
            self.on_complete(ev, st["settings"])
        self.seen_event = ev_id
        self.app_state = st
        self.update()

    def on_complete(self, ev, s):
        self.flash_until = time.time() + 6
        if self.conf.get("sound", True):
            play_sound(s["sound"], s["volume"])
        if s.get("notifications", True):
            if ev["finished"] == "focus":
                nxt = f"Enjoy a {s['longMin']}-minute long break." if ev["next"] == "long" else f"Take a {s['shortMin']}-minute break."
                notify("Focus session done! 🍅", nxt)
            else:
                notify("Break is over", f"Time to focus for {s['focusMin']} minutes.")

    def remaining(self):
        t = self.app_state["timer"]
        if t["running"]:
            return max(0.0, t["endAt"] / 1000 - (time.time() + self.offset))
        return t["remaining"]

    def timer(self, action, mode=None):
        self.api.post("timer", {"action": action, "mode": mode})

    def set_settings(self, **patch):
        if self.app_state:   # optimistic update so dragging feels instant
            self.app_state["settings"].update(patch)
            self.update()
        self.api.post("settings", patch)

    # -------------------------------------------------- painting
    def colors(self):
        s = self.S
        mode = self.app_state["timer"]["mode"]
        accent = QColor(s["shortColor"] if mode == "short" else s["longColor"] if mode == "long" else s["focusColor"])
        bg = QColor(s["bg"]); bg.setAlphaF(s["opacity"] / 100)
        text = QColor(s["text"])
        muted = QColor(text); muted.setAlphaF(0.6)
        faint = QColor(text); faint.setAlphaF(0.15)
        return bg, text, accent, muted, faint

    def mkfont(self, px, bold=False):
        f = QFont()
        f.setFamilies([self.conf.get("font") or "Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans", "Sans Serif"])
        f.setPixelSize(max(6, int(px)))
        f.setBold(bold)
        return f

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.hits = []
        W, H = self.width(), self.height()
        card = QRectF(1, 1, W - 2, H - 2)
        solid = self.opt("solidOnHover") and self.hover and not self.drag_op
        p.setOpacity(1.0 if solid else max(0.1, self.opt("winOpacity") / 100))

        if not self.app_state:
            p.setBrush(QColor(30, 30, 36, 220)); p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(card, 14, 14)
            p.setPen(QColor("#ffb3b3")); p.setFont(self.mkfont(min(W, H) * 0.09))
            msg = "Loading…"
            p.drawText(card, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, msg)
            self.add_close(p, W, QColor("#ffffff"))
            return

        s, t = self.S, self.app_state["timer"]
        bg, text, accent, muted, faint = self.colors()
        circle = self.opt("circle")
        if circle:
            D = min(W, H) - 2
            card = QRectF((W - D) / 2, (H - D) / 2, D, D)
            draw_card(p, card, D / 2, bg, self.opt("glass"), faint)
        else:
            r = min(s["radius"], H / 2 - 1, W / 2 - 1)
            draw_card(p, card, r, bg, self.opt("glass"), faint)

        rem = self.remaining()
        total = max(1, t["total"])
        frac = min(1.0, max(0.0, 1 - rem / total))
        mm, ss = divmod(int(math.ceil(rem)), 60)
        time_str = f"{mm:02d}:{ss:02d}"
        self.setWindowTitle(f"{time_str} · {MODE_LABEL[t['mode']].title()}")
        if time.time() < self.flash_until and int(time.time() * 2) % 2:
            text = QColor(text); text.setAlphaF(0.35)

        compact = H < 150 or W < 170
        if circle:
            self.paint_circle(p, card, time_str, frac, s, t, text, accent, muted, faint)
        elif compact:
            self.paint_compact(p, W, H, time_str, frac, s, t, text, accent, muted, faint)
        else:
            self.paint_full(p, W, H, time_str, frac, s, t, text, accent, muted, faint)

    def paint_circle(self, p, c, time_str, frac, s, t, text, accent, muted, faint):
        """Round timer: progress ring hugs the edge, everything else is centred."""
        D = c.width(); cx, cy = c.center().x(), c.center().y()
        small = D < 160
        pw = max(3.0, D * 0.035)
        ring = c.adjusted(pw * 1.6, pw * 1.6, -pw * 1.6, -pw * 1.6)
        if s.get("showRing", True):
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faint, pw)); p.drawEllipse(ring)
            pen = QPen(accent, pw * 1.1); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen)
            p.drawArc(ring, 90 * 16, -int(360 * 16 * frac))
        if s.get("showLabel", True) and not small:
            p.setPen(accent); p.setFont(self.mkfont(D * 0.055, True))
            p.drawText(QRectF(c.left(), cy - D * 0.24, D, D * 0.08), Qt.AlignmentFlag.AlignCenter, MODE_LABEL[t["mode"]])
        p.setPen(text); p.setFont(self.mkfont(D * (0.21 if small else 0.17), True))
        p.drawText(QRectF(c.left(), cy - D * 0.13, D, D * 0.24), Qt.AlignmentFlag.AlignCenter, time_str)
        if s.get("showDots", True) and not small:
            n = max(1, min(12, s["longEvery"]))
            filled = n if t["mode"] == "long" and t["cycle"] > 0 and t["cycle"] % n == 0 else t["cycle"] % n
            d = max(4, D * 0.025); gap = d * 0.7
            x0 = cx - (n * d + (n - 1) * gap) / 2
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(n):
                p.setBrush(accent if i < filled else faint)
                p.drawEllipse(QRectF(x0 + i * (d + gap), cy + D * 0.115, d, d))
        task = self.active_task()
        if task and s.get("showTask", True) and not small and not self.hover:
            p.setPen(muted); p.setFont(self.mkfont(max(9, D * 0.045)))
            lbl = p.fontMetrics().elidedText(f"▸ {task['title']}", Qt.TextElideMode.ElideRight, int(D * 0.55))
            p.drawText(QRectF(c.left(), cy + D * 0.17, D, D * 0.08), Qt.AlignmentFlag.AlignCenter, lbl)
        show_controls = self.hover or not s.get("hideControlsUntilHover", True)
        if self.locked:
            self.lock_badge(p, int(cx + 10), int(c.top() + D * 0.12), muted, small=True)
        elif show_controls:
            # controls in the lower part of the circle
            big = max(26, D * 0.13); sm = max(20, D * 0.09); gap = D * 0.04
            by = cy + D * (0.30 if not small else 0.27)
            self.button(p, QRectF(cx - big / 2 - gap - sm, by - sm / 2, sm, sm), "reset", muted, None, lambda: self.timer("reset"))
            self.button(p, QRectF(cx - big / 2, by - big / 2, big, big), "pause" if t["running"] else "play", QColor("white"), accent, lambda: self.timer("toggle"))
            self.button(p, QRectF(cx + big / 2 + gap, by - sm / 2, sm, sm), "skip", muted, None, lambda: self.timer("skip"))
            # icons across the top of the circle
            sz = 16 if small else 18
            names = [("pin", self.toggle_top), ("lock", lambda: self.set_option("locked", True)),
                     ("tune", lambda: self.panel.open_near(self)), ("menu", lambda: self.show_menu(self.mapToGlobal(self.rect().center()))),
                     ("close", QApplication.quit)]
            x = cx - (len(names) * (sz + 2)) / 2; y = c.top() + D * 0.11
            for name, fn in names:
                rc = QRectF(x, y, sz, sz)
                self.icon(p, rc.adjusted(3, 3, -3, -3), name, accent if name == "pin" and self.opt("onTop") else muted)
                self.hit(rc, fn); x += sz + 2
            if not small:   # visibility slider inside the circle
                rc = QRectF(cx - D * 0.24, c.top() + D * 0.215, D * 0.48, 5)
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(faint); p.drawRoundedRect(rc, 2.5, 2.5)
                val = (self.opt("winOpacity") - 10) / 90
                p.setBrush(accent); p.drawRoundedRect(QRectF(rc.x(), rc.y(), rc.width() * val, rc.height()), 2.5, 2.5)
                p.setBrush(QColor("white")); p.drawEllipse(QPointF(rc.x() + rc.width() * val, rc.center().y()), 5, 5)
                self.opacity_rect = rc
                self.hit(rc.adjusted(-8, -7, 8, 7), self.start_opacity_drag)
        elif not small:
            # play button stays visible (subtle) so the circle is usable at a glance
            big = max(24, D * 0.11)
            self.button(p, QRectF(cx - big / 2, cy + D * 0.30 - big / 2, big, big), "pause" if t["running"] else "play",
                        QColor("white"), accent, lambda: self.timer("toggle"))

    def paint_full(self, p, W, H, time_str, frac, s, t, text, accent, muted, faint):
        unit = min(W, H - 40)
        # toolbar (on hover)
        top = 8
        if self.locked:
            self.lock_badge(p, W, top, muted)
        elif self.hover or not s.get("hideControlsUntilHover", True):
            x = 10
            p.setFont(self.mkfont(10))
            for m, lbl in (("focus", "Focus"), ("short", "Short"), ("long", "Long")):
                wdt = p.fontMetrics().horizontalAdvance(lbl) + 12
                rc = QRectF(x, top, wdt, 18)
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(accent if t["mode"] == m else faint)
                p.drawRoundedRect(rc, 9, 9)
                p.setPen(QColor("white") if t["mode"] == m else muted)
                p.drawText(rc, Qt.AlignmentFlag.AlignCenter, lbl)
                self.hit(rc, lambda m=m: self.timer("mode", m))
                x += wdt + 3
            self.add_icons(p, W, top, muted, accent)
            self.paint_opacity_bar(p, W, H, accent, muted, faint)

        # ring
        size = unit * 0.62
        cx, cy = W / 2, 28 + size / 2 + (H - 40 - unit) * 0.25
        ring = QRectF(cx - size / 2, cy - size / 2, size, size)
        pw = max(2.5, size * 0.045)
        if s.get("showRing", True):
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faint, pw)); p.drawEllipse(ring)
            pen = QPen(accent, pw * 1.1); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen)
            p.drawArc(ring, 90 * 16, -int(360 * 16 * frac))
        # label, time, dots
        if s.get("showLabel", True):
            p.setPen(accent); p.setFont(self.mkfont(unit * 0.055, True))
            p.drawText(QRectF(0, cy - size * 0.30, W, unit * 0.08), Qt.AlignmentFlag.AlignCenter, MODE_LABEL[t["mode"]])
        p.setPen(text); p.setFont(self.mkfont(unit * 0.15, True))
        p.drawText(QRectF(0, cy - unit * 0.1, W, unit * 0.2), Qt.AlignmentFlag.AlignCenter, time_str)
        if s.get("showDots", True):
            n = max(1, min(12, s["longEvery"]))
            filled = n if t["mode"] == "long" and t["cycle"] > 0 and t["cycle"] % n == 0 else t["cycle"] % n
            d = max(4, unit * 0.025); gap = d * 0.7
            x0 = cx - (n * d + (n - 1) * gap) / 2
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(n):
                p.setBrush(accent if i < filled else faint)
                p.drawEllipse(QRectF(x0 + i * (d + gap), cy + unit * 0.12, d, d))
        y = cy + size / 2 + 4
        # task
        task = self.active_task()
        if task and s.get("showTask", True):
            p.setPen(muted); p.setFont(self.mkfont(max(10, unit * 0.046)))
            label = f"▸ {task['title']}  {task.get('done_pomos', 0)}/{task.get('est', 1)}"
            label = p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, int(W * 0.9))
            p.drawText(QRectF(0, y, W, unit * 0.08), Qt.AlignmentFlag.AlignCenter, label)
            y += unit * 0.08
        # controls
        big = max(30, unit * 0.15); small = max(22, unit * 0.1)
        cy2 = min(H - big / 2 - 8, y + big / 2 + 4)
        gap = unit * 0.06
        self.button(p, QRectF(cx - big / 2 - gap - small, cy2 - small / 2, small, small), "reset", muted, None, lambda: self.timer("reset"))
        self.button(p, QRectF(cx - big / 2, cy2 - big / 2, big, big), "pause" if t["running"] else "play", QColor("white"), accent, lambda: self.timer("toggle"))
        self.button(p, QRectF(cx + big / 2 + gap, cy2 - small / 2, small, small), "skip", muted, None, lambda: self.timer("skip"))

    def paint_compact(self, p, W, H, time_str, frac, s, t, text, accent, muted, faint):
        pad = 10
        big = min(H * 0.5, 34)
        show_btn = W >= 135
        tw = W - pad * 2 - (big + 6 if show_btn else 0)
        label_h = H * 0.16 if H >= 70 and s.get("showLabel", True) else 0
        fsize = min(H * (0.44 if label_h else 0.56), tw / 3.1)
        block = label_h + fsize * 1.05
        y0 = (H - block) / 2
        if label_h:
            p.setPen(accent); p.setFont(self.mkfont(label_h * 0.75, True))
            p.drawText(QRectF(pad, y0, tw, label_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, MODE_LABEL[t["mode"]])
        p.setPen(text); p.setFont(self.mkfont(fsize, True))
        p.drawText(QRectF(pad, y0 + label_h, tw, fsize * 1.05), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, time_str)
        if show_btn:
            self.button(p, QRectF(W - pad - big, H / 2 - big / 2, big, big), "pause" if t["running"] else "play",
                        QColor("white"), accent, lambda: self.timer("toggle"))
        # progress bar along the bottom
        r = min(s["radius"], H / 2 - 1)
        clip = QPainterPath(); clip.addRoundedRect(QRectF(1, 1, W - 2, H - 2), r, r)
        p.save(); p.setClipPath(clip); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(faint); p.drawRect(QRectF(0, H - 4, W, 4))
        p.setBrush(accent); p.drawRect(QRectF(0, H - 4, W * frac, 4))
        p.restore()
        if self.locked:
            self.lock_badge(p, W, 3, muted, small=True)
        elif self.hover:
            self.add_icons(p, W, 3, muted, accent, small=True)

    def hit(self, rc, fn):
        """Register a clickable area. While locked, nothing is clickable except the lock badge."""
        if not self.locked:
            self.hits.append((rc, fn))

    def paint_opacity_bar(self, p, W, H, accent, muted, faint):
        """Hover-only slider along the bottom edge: transparency of the whole timer."""
        rc = QRectF(24, H - 14, W - 48, 6)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(faint); p.drawRoundedRect(rc, 3, 3)
        val = (self.opt("winOpacity") - 10) / 90
        p.setBrush(accent); p.drawRoundedRect(QRectF(rc.x(), rc.y(), rc.width() * val, rc.height()), 3, 3)
        p.setBrush(QColor("white")); p.drawEllipse(QPointF(rc.x() + rc.width() * val, rc.center().y()), 5.5, 5.5)
        p.setPen(muted); p.setFont(self.mkfont(11))
        p.drawText(QRectF(4, H - 20, 18, 16), Qt.AlignmentFlag.AlignCenter, "◐")
        p.drawText(QRectF(W - 23, H - 20, 20, 16), Qt.AlignmentFlag.AlignCenter, "●")
        self.opacity_rect = rc
        self.hit(rc.adjusted(-8, -8, 8, 8), self.start_opacity_drag)

    def add_icons(self, p, W, top, muted, accent, small=False):
        sz = 16 if small else 18
        x = W - 8 - sz
        items = [("close", QApplication.quit), ("menu", lambda: self.show_menu(self.mapToGlobal(self.rect().center()))),
                 ("tune", lambda: self.panel.open_near(self)), ("lock", lambda: self.set_option("locked", True)),
                 ("pin", self.toggle_top)]
        for name, fn in items:
            rc = QRectF(x, top, sz, sz)
            color = accent if name == "pin" and self.opt("onTop") else muted
            self.icon(p, rc.adjusted(3, 3, -3, -3), name, color)
            self.hit(rc, fn)
            x -= sz + 2

    def lock_badge(self, p, W, top, muted, small=False):
        """Shown while locked; the only thing that reacts to a click (unless click-through is on)."""
        sz = 16 if small else 20
        rc = QRectF(W - 8 - sz, top, sz, sz)
        c = QColor(muted); c.setAlphaF(0.9 if self.hover else 0.45)
        self.icon(p, rc.adjusted(3, 2, -3, -2), "locked", c)
        self.hits.append((rc.adjusted(-4, -4, 4, 4), lambda: self.set_option("locked", False)))

    def add_close(self, p, W, color):
        rc = QRectF(W - 24, 6, 18, 18)
        self.icon(p, rc.adjusted(3, 3, -3, -3), "close", color)
        self.hits.append((rc, QApplication.quit))

    def button(self, p, rc, kind, fg, bgc, fn):
        if bgc is not None:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(bgc); p.drawEllipse(rc)
        inset = rc.width() * 0.28
        self.icon(p, rc.adjusted(inset, inset, -inset, -inset), kind, fg)
        self.hit(rc, fn)

    def icon(self, p, r, name, color):
        p.save()
        pen = QPen(color, max(1.4, r.width() * 0.14)); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        if name == "play":
            path = QPainterPath(); path.moveTo(x + w * .15, y); path.lineTo(x + w, y + h / 2); path.lineTo(x + w * .15, y + h); path.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(color); p.drawPath(path)
        elif name == "pause":
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
            p.drawRect(QRectF(x + w * .1, y, w * .28, h)); p.drawRect(QRectF(x + w * .62, y, w * .28, h))
        elif name == "skip":
            path = QPainterPath(); path.moveTo(x, y); path.lineTo(x + w * .7, y + h / 2); path.lineTo(x, y + h); path.closeSubpath()
            p.setBrush(color); p.drawPath(path); p.drawLine(QPointF(x + w, y), QPointF(x + w, y + h))
        elif name == "reset":
            p.drawArc(r, 100 * 16, 290 * 16)
            p.drawLine(QPointF(x + w * .05, y), QPointF(x + w * .1, y + h * .35))
            p.drawLine(QPointF(x + w * .1, y + h * .35), QPointF(x + w * .45, y + h * .25))
        elif name == "close":
            p.drawLine(QPointF(x, y), QPointF(x + w, y + h)); p.drawLine(QPointF(x + w, y), QPointF(x, y + h))
        elif name == "menu":
            for i in (0.15, 0.5, 0.85):
                p.drawLine(QPointF(x, y + h * i), QPointF(x + w, y + h * i))
        elif name == "pin":
            p.drawEllipse(QRectF(x + w * .25, y, w * .5, h * .5)); p.drawLine(QPointF(x + w / 2, y + h * .5), QPointF(x + w / 2, y + h))
        elif name in ("lock", "locked"):
            p.drawRoundedRect(QRectF(x, y + h * .45, w, h * .55), 1.5, 1.5)
            arc = QRectF(x + w * .2, y, w * .6, h * .9)
            if name == "locked":
                p.drawArc(arc, 0, 180 * 16)
                p.drawLine(QPointF(arc.left(), arc.center().y()), QPointF(arc.left(), y + h * .45))
                p.drawLine(QPointF(arc.right(), arc.center().y()), QPointF(arc.right(), y + h * .45))
            else:
                p.drawArc(arc.translated(w * .25, -h * .05), 0, 180 * 16)
                p.drawLine(QPointF(arc.right() + w * .25, arc.center().y() - h * .05), QPointF(arc.right() + w * .25, y + h * .3))
        elif name == "tune":
            for i, k in ((0.2, 0.3), (0.5, 0.7), (0.8, 0.45)):
                p.drawLine(QPointF(x, y + h * i), QPointF(x + w, y + h * i))
                p.setBrush(color); p.drawEllipse(QPointF(x + w * k, y + h * i), w * .13, w * .13); p.setBrush(Qt.BrushStyle.NoBrush)
        elif name == "dash":
            p.drawRect(QRectF(x, y, w, h)); p.drawLine(QPointF(x, y + h * .35), QPointF(x + w, y + h * .35))
        p.restore()

    def active_task(self):
        st = self.app_state
        for t in st.get("tasks", []):
            if t.get("id") == st.get("activeTaskId") and not t.get("done"):
                return t
        return None

    # -------------------------------------------------- mouse & keys
    def edges_at(self, pos):
        if self.opt("circle"):
            D = min(self.width(), self.height()); cx, cy = self.width() / 2, self.height() / 2
            dx, dy = pos.x() - cx, pos.y() - cy
            if abs(math.hypot(dx, dy) - D / 2) > self.EDGE + 2:
                return Qt.Edge(0)
            e = Qt.Edge.RightEdge if dx > 0 else Qt.Edge.LeftEdge
            return e | (Qt.Edge.BottomEdge if dy > 0 else Qt.Edge.TopEdge)
        e = Qt.Edge(0)
        if pos.x() <= self.EDGE: e |= Qt.Edge.LeftEdge
        if pos.x() >= self.width() - self.EDGE: e |= Qt.Edge.RightEdge
        if pos.y() <= self.EDGE: e |= Qt.Edge.TopEdge
        if pos.y() >= self.height() - self.EDGE: e |= Qt.Edge.BottomEdge
        return e

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.setCursor(Qt.CursorShape.ArrowCursor); self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.drag_op:
            self.set_opacity_from(pos.x()); return
        if self.locked:
            over = any(rc.contains(pos) for rc, _ in self.hits)
            self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
            return
        edges = self.edges_at(pos)
        E = Qt.Edge
        if edges in (E.LeftEdge | E.TopEdge, E.RightEdge | E.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in (E.RightEdge | E.TopEdge, E.LeftEdge | E.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edges & (E.LeftEdge | E.RightEdge):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges & (E.TopEdge | E.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        elif any(rc.contains(pos) for rc, _ in self.hits):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        pos = e.position()
        if self.locked:   # only the lock badge responds
            for rc, fn in self.hits:
                if rc.contains(pos):
                    fn()
            return
        edges = self.edges_at(pos)
        if edges:
            self.windowHandle().startSystemResize(edges); return
        for rc, fn in reversed(self.hits):
            if rc.contains(pos):
                fn(); return
        self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, e):
        if self.drag_op:
            self.drag_op = False
            save_conf(self.conf)
            self.update()
            if getattr(self, "on_local_change", None):
                self.on_local_change()

    def mouseDoubleClickEvent(self, e):
        if not self.locked and not any(rc.contains(e.position()) for rc, _ in self.hits):
            self.toggle_mini()

    def start_opacity_drag(self):
        self.drag_op = True
        self.set_opacity_from(self.mapFromGlobal(self.cursor().pos()).x())

    def set_opacity_from(self, x):
        rc = self.opacity_rect
        self.conf["winOpacity"] = 10 + round(max(0, min(1, (x - rc.x()) / rc.width())) * 90)
        self.update()

    def wheelEvent(self, e):
        if not self.app_state or self.locked:
            return
        up = e.angleDelta().y() > 0
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.scale(1.1 if up else 1 / 1.1)
        else:
            self.set_option("winOpacity", max(10, min(100, self.opt("winOpacity") + (5 if up else -5))))

    def keyPressEvent(self, e):
        """Shortcuts are listed in ui/shortcuts.py (TIMER); keep the two in sync."""
        k, key, mods = e.text().lower(), e.key(), e.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        if ctrl and key == Qt.Key.Key_Q:
            QApplication.quit(); return
        if k == "l" and not ctrl:
            self.set_option("locked", not self.locked); return
        if self.locked:
            return
        if ctrl and key == Qt.Key.Key_Comma:
            self.open_dashboard("timer"); return
        if ctrl:
            return
        if key == Qt.Key.Key_Space: self.timer("toggle")
        elif k == "r": self.timer("reset")
        elif k in ("s", "n"): self.timer("skip")
        elif k in ("1", "2", "3"): self.timer("mode", ("focus", "short", "long")[int(k) - 1])
        elif k == "m": self.toggle_mini()
        elif k == "p": self.toggle_top()
        elif k == "c": self.set_option("circle", not self.opt("circle"))
        elif k in ("+", "="): self.scale(1.1)
        elif k in ("-", "_"): self.scale(1 / 1.1)
        elif key == Qt.Key.Key_Up: self.set_option("winOpacity", min(100, self.opt("winOpacity") + 10))
        elif key == Qt.Key.Key_Down: self.set_option("winOpacity", max(10, self.opt("winOpacity") - 10))
        elif k == "t": self.panel.open_near(self)
        elif k == "d": self.open_dashboard()
        elif key == Qt.Key.Key_F1 or k == "?": self.open_dashboard("data")
        elif key == Qt.Key.Key_Escape and self.panel.isVisible(): self.panel.hide()

    def contextMenuEvent(self, e):
        if not self.locked:
            self.show_menu(e.globalPos())

    # -------------------------------------------------- actions
    def scale(self, f):
        g = self.geometry()
        w, h = max(110, int(g.width() * f)), max(56, int(g.height() * f))
        self.setGeometry(g.center().x() - w // 2, g.center().y() - h // 2, w, h)

    def set_size(self, w, h):
        if self.opt("circle"):
            d = {v: CIRCLE_SIZES[k] for k, v in SIZES.items()}.get((w, h), max(w, h))
            w = h = d
        g = self.geometry()
        self.setGeometry(g.right() - w, g.top(), w, h)   # keep the top-right corner in place

    def toggle_mini(self):
        if self.opt("circle"):
            small = min(self.width(), self.height()) < 160
            d = CIRCLE_SIZES["Medium"] if small else CIRCLE_SIZES["Mini"]
            self.set_size(d, d); return
        if self.height() >= 150:
            self.prev_size = (self.width(), self.height())
            self.set_size(*SIZES["Mini"])
        else:
            self.set_size(*(self.prev_size or SIZES["Medium"]))

    def toggle_top(self):
        self.set_option("onTop", not self.opt("onTop"))

    def open_dashboard(self, tab=""):
        self._open_dashboard(tab)

    def show_menu(self, pos):
        m = QMenu(self)
        running = self.app_state and self.app_state["timer"]["running"]
        m.addAction("Pause" if running else "Start", lambda: self.timer("toggle"))
        m.addAction("Reset", lambda: self.timer("reset"))
        m.addAction("Skip to next", lambda: self.timer("skip"))
        modes = m.addMenu("Switch to")
        for mode, lbl in (("focus", "Focus"), ("short", "Short break"), ("long", "Long break")):
            modes.addAction(lbl, lambda mode=mode: self.timer("mode", mode))
        m.addSeparator()

        m.addAction("Appearance && transparency…", lambda: self.panel.open_near(self))
        op = m.addMenu("Whole timer visibility")
        grp = QActionGroup(op)
        for v in (100, 85, 70, 55, 40, 25):
            a = QAction(f"{v}%", op, checkable=True)
            a.setChecked(self.opt("winOpacity") == v); grp.addAction(a)
            a.triggered.connect(lambda _=False, v=v: self.set_option("winOpacity", v))
            op.addAction(a)
        bgm = m.addMenu("Background (glass) opacity")
        cur = self.S["opacity"] if self.S else 85
        grp2 = QActionGroup(bgm)
        for v in (100, 85, 70, 50, 35, 20, 0):
            a = QAction(f"{v}%" + ("  (fully see-through)" if v == 0 else ""), bgm, checkable=True)
            a.setChecked(cur == v); grp2.addAction(a)
            a.triggered.connect(lambda _=False, v=v: self.set_settings(opacity=v))
            bgm.addAction(a)
        size = m.addMenu("Size")
        for name, (w, h) in SIZES.items():
            size.addAction(f"{name}  ({w}×{h})", lambda w=w, h=h: self.set_size(w, h))
        size.addSeparator()
        size.addAction("Bigger  (Ctrl + wheel up)", lambda: self.scale(1.15))
        size.addAction("Smaller  (Ctrl + wheel down)", lambda: self.scale(1 / 1.15))
        th = m.addMenu("Theme")
        for key, (name, *_colors) in THEMES.items():
            a = th.addAction(name)
            a.setCheckable(True); a.setChecked(bool(self.S) and self.S["theme"] == key)
            a.triggered.connect(lambda _=False, p=theme_patch(key): self.set_settings(**p))

        def toggle(label, key):
            a = m.addAction(label); a.setCheckable(True); a.setChecked(self.opt(key))
            a.toggled.connect(lambda v: self.set_option(key, v))
        m.addSeparator()
        toggle("Glass effect", "glass")
        toggle("Circular shape", "circle")
        toggle("Always on top of other apps", "onTop")
        m.addAction("Lock timer 🔒  (L)", lambda: self.set_option("locked", True))
        toggle("Click-through while locked", "clickThrough")
        toggle("Show in taskbar", "taskbar")
        toggle("Play sound on this computer", "sound")
        m.addSeparator()
        m.addAction("Tasks…", lambda: self.open_dashboard("tasks"))
        m.addAction("Statistics…", lambda: self.open_dashboard("stats"))
        m.addAction("Settings && colours…", lambda: self.open_dashboard("look"))
        m.addAction("Keyboard shortcuts…  (F1)", lambda: self.open_dashboard("data"))
        m.addSeparator()
        m.addAction("Hide timer", self.hide)
        m.addAction("Quit  (Ctrl+Q)", QApplication.quit)
        m.exec(pos)
