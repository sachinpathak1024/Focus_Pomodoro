"""Main window (frontend): sidebar + sections. Timer, Tasks, Planner, Calendar, Skills, Notes, Sticky board,
Statistics, Appearance, Shortcuts & data.

Every change goes through `self.engine.post(...)`; every redraw happens in `on_state(state)`.
"""
import json
import math
import time
from datetime import datetime

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.model import SOUNDS, day_key
from ..core.stats import fmt_minutes, plural, summary
from ..core.themes import PRESETS, THEMES, theme_patch
from ..system import desktop
from ..system.sound import play_sound
from . import shortcuts
from .assets import ICON
from .boards import STICKY_COLORS
from .pages import CalendarPage, NotesPage, PlannerPage, SkillsPage, StickyPage, TasksPage, new_id, now_ms, split_time
from .style import C, stylesheet
from .widget import MODE_LABEL, SIZES

MODE_NAMES = {"focus": "Focus", "short": "Short break", "long": "Long break"}


def label(text, name=None):
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(name == "hint")
    return lb


def row(title, *widgets, tip=None):
    f = QFrame(); f.setObjectName("row")
    h = QHBoxLayout(f); h.setContentsMargins(12, 8, 12, 8)
    t = QLabel(title)
    if tip:
        t.setToolTip(tip)
    h.addWidget(t); h.addStretch(1)
    for w in widgets:
        h.addWidget(w) if isinstance(w, QWidget) else h.addWidget(QLabel(w))
    return f


def kbd(text):
    lb = QLabel(text); lb.setObjectName("kbd")
    return lb


class BarChart(QWidget):
    def __init__(self):
        super().__init__()
        self.values = []
        self.accent = QColor("#ff6347")
        self.setMinimumHeight(170)

    def set(self, values, accent):
        self.values, self.accent = values, QColor(accent)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QColor(C["border"])); p.setBrush(QColor(C["surface"])); p.drawRoundedRect(r, 12, 12)
        if not self.values:
            return
        n = len(self.values); top = max(1, max(v for _, v in self.values))
        area = r.adjusted(12, 22, -12, -26)
        colw = area.width() / n
        f = QFont(); f.setPixelSize(10); p.setFont(f)
        for i, (lbl, v) in enumerate(self.values):
            x = area.left() + i * colw
            bw = min(26, colw * 0.65)
            h = area.height() * v / top
            bar = QRectF(x + (colw - bw) / 2, area.bottom() - max(2, h), bw, max(2, h))
            c = QColor(self.accent) if v else QColor(C["border"])
            c.setAlphaF(1 if i == n - 1 else 0.8)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(c); p.drawRoundedRect(bar, 3, 3)
            p.setPen(QColor(C["muted"]))
            if v:
                p.drawText(QRectF(x, bar.top() - 15, colw, 13), Qt.AlignmentFlag.AlignCenter, str(v))
            p.drawText(QRectF(x, area.bottom() + 6, colw, 14), Qt.AlignmentFlag.AlignCenter, lbl)


def remaining(st):
    """Seconds left on the timer in snapshot `st`, using the clock offset at the time of the snapshot."""
    t = st["timer"]
    if not t["running"]:
        return t["remaining"]
    offset = st.get("_offset", 0)
    return max(0.0, t["endAt"] / 1000 - (time.time() + offset))


def clock(sec):
    m, s = divmod(int(math.ceil(sec)), 60)
    return f"{m:02d}:{s:02d}"


class Dashboard(QMainWindow):
    TABS = [("timer", "⏱  Timer"), ("tasks", "✅  Task tracker"), ("planner", "🗓  Planner"),
            ("calendar", "📆  Calendar"), ("skills", "★  Skills"), ("notes", "📝  Notes & whiteboard"),
            ("sticky", "📌  Sticky board"), ("stats", "📊  Statistics"), ("look", "🎨  Appearance"),
            ("data", "⌨  Shortcuts & data")]
    PAGE_CLASSES = {"tasks": TasksPage, "planner": PlannerPage, "calendar": CalendarPage, "skills": SkillsPage,
                    "notes": NotesPage, "sticky": StickyPage}

    def __init__(self, engine, widget):
        super().__init__()
        self.engine, self.widget = engine, widget
        self.st = None
        self.binders = []          # functions (state) -> None that refresh controls
        self.setWindowTitle("Focus Pomodoro")
        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1160, 760)
        self.setMinimumSize(900, 600)
        self.pages, self.page_by_key = [], {}

        root = QWidget(); h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        h.addWidget(self.build_sidebar())
        self.stack = QStackedWidget()
        for key, _title in self.TABS:
            if key in self.PAGE_CLASSES:
                page = self.PAGE_CLASSES[key](self)
                self.pages.append(page)
                self.page_by_key[key] = page
                self.stack.addWidget(page)
            else:
                self.stack.addWidget(self.scroll(getattr(self, f"page_{key}")()))
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        sb = self.statusBar(); sb.hide()
        sb.messageChanged.connect(lambda m: sb.setVisible(bool(m)))
        self.setup_shortcuts()
        engine.state.connect(self.on_state)
        self._clock = QTimer(self); self._clock.timeout.connect(self.tick); self._clock.start(250)
        if getattr(engine, "migrated_from", None):
            QTimer.singleShot(400, lambda: self.toast(
                f"Your data was moved into the new database. The old file is kept as "
                f"{engine.migrated_from.name}.migrated", 12000))

    # ------------------------------------------------------------ chrome
    def build_sidebar(self):
        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(224)
        v = QVBoxLayout(side); v.setContentsMargins(10, 16, 10, 12); v.setSpacing(6)
        brand = QHBoxLayout(); brand.setContentsMargins(8, 0, 0, 8)
        logo = QLabel(); logo.setPixmap(QPixmap(str(ICON)).scaled(28, 28, Qt.AspectRatioMode.KeepAspectRatio,
                                                                  Qt.TransformationMode.SmoothTransformation))
        names = QVBoxLayout(); names.setSpacing(0)
        names.addWidget(label("Focus Pomodoro", "brand")); names.addWidget(label(f"v{__version__}", "version"))
        brand.addWidget(logo); brand.addSpacing(6); brand.addLayout(names); brand.addStretch(1)
        v.addLayout(brand)
        self.nav = QListWidget(); self.nav.setObjectName("nav")
        for i, (_key, title) in enumerate(self.TABS):
            self.nav.addItem(title)
            self.nav.item(i).setToolTip(f"Ctrl+{(i + 1) % 10}")
        v.addWidget(self.nav, 1)
        # live mini timer
        mini = QFrame(); mini.setObjectName("mini")
        mv = QVBoxLayout(mini); mv.setContentsMargins(12, 10, 12, 10); mv.setSpacing(2)
        self.mini_mode = label("FOCUS", "miniMode")
        top = QHBoxLayout(); self.mini_time = label("25:00", "miniTime"); top.addWidget(self.mini_time); top.addStretch(1)
        self.mini_btn = QPushButton("▶"); self.mini_btn.setFixedSize(34, 34); self.mini_btn.setObjectName("primary")
        self.mini_btn.setToolTip("Start / pause (Ctrl+Space)")
        self.mini_btn.clicked.connect(lambda: self.post("timer", {"action": "toggle"}))
        top.addWidget(self.mini_btn)
        self.mini_task = label("", "hint"); self.mini_task.setWordWrap(False)
        mv.addWidget(self.mini_mode); mv.addLayout(top); mv.addWidget(self.mini_task)
        v.addWidget(mini)
        return side

    def toast(self, text, ms=4000):
        """A short message along the bottom of the window."""
        self.statusBar().show()
        self.statusBar().showMessage(text, ms)

    def show_tab(self, key=""):
        keys = [k for k, _ in self.TABS]
        if key in keys:
            self.nav.setCurrentRow(keys.index(key))
        self.show(); self.raise_(); self.activateWindow()

    def current_key(self):
        return self.TABS[self.nav.currentRow()][0]

    # ------------------------------------------------------------ keyboard
    def setup_shortcuts(self):
        handlers = {
            "toggle": lambda: self.post("timer", {"action": "toggle"}),
            "reset": lambda: self.post("timer", {"action": "reset"}),
            "skip": lambda: self.post("timer", {"action": "skip"}),
            "focus": lambda: self.post("timer", {"action": "mode", "mode": "focus"}),
            "short": lambda: self.post("timer", {"action": "mode", "mode": "short"}),
            "long": lambda: self.post("timer", {"action": "mode", "mode": "long"}),
            "lock-toggle": lambda: self.widget.run_command("lock-toggle"),
            "show": lambda: self.widget.run_command("show"),
            "new": self.new_item, "find": self.find, "save": self.save_note,
            "next-tab": lambda: self.nav.setCurrentRow((self.nav.currentRow() + 1) % len(self.TABS)),
            "prev-tab": lambda: self.nav.setCurrentRow((self.nav.currentRow() - 1) % len(self.TABS)),
            "settings": lambda: self.show_tab("timer"), "export": self.export, "import": self.import_,
            "help": lambda: self.show_tab("data"), "close": self.close, "quit": QApplication.quit,
        }
        for keys, _desc, action in shortcuts.APP:
            if action:
                for seq in keys.split("  or  "):
                    QShortcut(QKeySequence(seq.strip()), self, handlers[action])
        for i in range(len(self.TABS)):
            QShortcut(QKeySequence(f"Ctrl+{(i + 1) % 10}"), self, lambda i=i: self.nav.setCurrentRow(i))

    def new_item(self):
        key = self.current_key()
        page = self.page_by_key.get(key)
        if key == "notes":
            page.new_note()
        elif key == "sticky":
            page.board.add(next(iter(STICKY_COLORS.values())))
        elif key == "skills":
            page.name.setFocus()
        elif key == "planner":
            page.focus_today()
        elif key == "calendar":
            page.add_in.setFocus()
        else:
            self.show_tab("tasks"); self.page_by_key["tasks"].title.setFocus()

    def find(self):
        if self.current_key() == "notes":
            self.page_by_key["notes"].search.setFocus()
        else:
            self.show_tab("tasks"); self.page_by_key["tasks"].search.setFocus()
            self.page_by_key["tasks"].search.selectAll()

    def save_note(self):
        notes = self.page_by_key["notes"]
        notes.save_now()

    # ------------------------------------------------------------ helpers
    def scroll(self, inner):
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame)
        inner.setObjectName("page"); sa.setWidget(inner)
        return sa

    def page(self, title, subtitle=None):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(32, 24, 32, 28); v.setSpacing(8)
        v.addWidget(label(title, "h1"))
        if subtitle:
            v.addWidget(label(subtitle, "hint"))
        return w, v

    def setting(self, key):
        return self.st["settings"][key] if self.st else None

    def post(self, path, body=None):
        self.engine.post(path, body or {})

    def spin(self, key, lo, hi, suffix):
        sb = QSpinBox(); sb.setRange(lo, hi); sb.setSuffix(suffix); sb.setKeyboardTracking(False); sb.setFixedWidth(130)
        sb.valueChanged.connect(lambda v: self.post("settings", {key: v}))
        self.binders.append(lambda st: self._quiet(sb, sb.setValue, st["settings"][key]))
        return sb

    def check(self, key, text, local=False):
        cb = QCheckBox(text)
        if local:   # widget-only option stored on this computer
            cb.toggled.connect(lambda v: self.widget.set_option(key, v))
            self.binders.append(lambda st: self._quiet(cb, cb.setChecked, self.widget.opt(key)))
        else:
            cb.toggled.connect(lambda v: self.post("settings", {key: v}))
            self.binders.append(lambda st: self._quiet(cb, cb.setChecked, bool(st["settings"][key])))
        return cb

    def slider(self, key, lo, hi, unit, local=False):
        box = QWidget(); hl = QHBoxLayout(box); hl.setContentsMargins(0, 0, 0, 0)
        sl = QSlider(Qt.Orientation.Horizontal); sl.setRange(lo, hi); sl.setFixedWidth(200)
        out = QLabel(); out.setFixedWidth(46); out.setAlignment(Qt.AlignmentFlag.AlignRight)
        hl.addWidget(sl); hl.addWidget(out)

        def changed(v):
            out.setText(f"{v}{unit}")
            if local:
                self.widget.set_option(key, v)
            else:
                self.post("settings", {key: v})
        sl.valueChanged.connect(changed)
        getter = (lambda st: self.widget.opt(key)) if local else (lambda st: st["settings"][key])

        def bind(st):
            if not sl.isSliderDown():
                self._quiet(sl, sl.setValue, getter(st)); out.setText(f"{sl.value()}{unit}")
        self.binders.append(bind)
        return box

    @staticmethod
    def _quiet(w, fn, v):
        w.blockSignals(True); fn(v); w.blockSignals(False)

    def confirm(self, text):
        return QMessageBox.question(self, "Focus Pomodoro", text) == QMessageBox.StandardButton.Yes

    # shared helpers used by the section pages
    def plan_add(self, day, text):
        tm, title = split_time(text)
        if not title:
            return
        self.engine.post("collection", {"key": "plans", "items": self.st.get("plans", []) + [
            {"id": new_id(), "date": day, "time": tm, "title": title[:200], "done": False, "created": now_ms()}]})

    def task_from_text(self, title, due=""):
        self.engine.post("tasks", {"tasks": self.st["tasks"] + [
            {"id": new_id(), "title": title, "est": 1, "done_pomos": 0, "done": False, "created": now_ms(),
             "priority": 0, "due": due, "tag": ""}]})

    # ------------------------------------------------------------ Timer page
    def build_hero(self):
        hero = QFrame(); hero.setObjectName("hero")
        hv = QVBoxLayout(hero); hv.setContentsMargins(24, 18, 24, 20); hv.setSpacing(8)
        segs = QHBoxLayout(); segs.addStretch(1)
        self.seg_btns = {}
        grp = QButtonGroup(self)
        for i, (mode, name) in enumerate(MODE_NAMES.items()):
            b = QPushButton(name); b.setObjectName("seg"); b.setCheckable(True)
            b.setToolTip(f"Ctrl+Alt+{i + 1}")
            b.clicked.connect(lambda _=False, m=mode: self.post("timer", {"action": "mode", "mode": m}))
            grp.addButton(b); segs.addWidget(b); self.seg_btns[mode] = b
        segs.addStretch(1); hv.addLayout(segs)
        self.hero_mode = label("FOCUS", "heroMode"); self.hero_mode.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hero_time = label("25:00", "heroTime"); self.hero_time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hv.addWidget(self.hero_mode); hv.addWidget(self.hero_time)
        ctr = QHBoxLayout(); ctr.addStretch(1)
        reset = QPushButton("↺"); reset.setObjectName("round"); reset.setToolTip("Reset (Ctrl+Alt+R)")
        reset.clicked.connect(lambda: self.post("timer", {"action": "reset"}))
        self.hero_play = QPushButton("▶"); self.hero_play.setObjectName("roundBig"); self.hero_play.setToolTip("Start / pause (Ctrl+Space)")
        self.hero_play.clicked.connect(lambda: self.post("timer", {"action": "toggle"}))
        skip = QPushButton("⏭"); skip.setObjectName("round"); skip.setToolTip("Skip to next (Ctrl+Alt+N)")
        skip.clicked.connect(lambda: self.post("timer", {"action": "skip"}))
        for b in (reset, self.hero_play, skip):
            b.setAccessibleName(b.toolTip())
            ctr.addWidget(b); ctr.addSpacing(10)
        ctr.addStretch(1); hv.addLayout(ctr)
        # active task + daily goal
        bottom = QHBoxLayout(); bottom.setSpacing(12)
        self.task_pick = QComboBox(); self.task_pick.setMinimumWidth(260)
        self.task_pick.setToolTip("The task you're working on collects finished pomodoros")
        self.task_pick.activated.connect(self.pick_task)
        bottom.addWidget(QLabel("Working on")); bottom.addWidget(self.task_pick, 1)
        bottom.addSpacing(16)
        self.goal_lbl = label("", "hint"); self.goal_bar = QProgressBar(); self.goal_bar.setTextVisible(False)
        self.goal_bar.setFixedHeight(8); self.goal_bar.setFixedWidth(160)
        bottom.addWidget(self.goal_lbl); bottom.addWidget(self.goal_bar)
        hv.addSpacing(6); hv.addLayout(bottom)
        return hero

    def pick_task(self, i):
        tid = self.task_pick.itemData(i)
        self.post("tasks", {"tasks": self.st["tasks"], "activeTaskId": tid})

    def render_hero(self, st):
        t = st["timer"]
        for mode, b in self.seg_btns.items():
            b.setChecked(t["mode"] == mode)
        sig = json.dumps([(x["id"], x["title"], x.get("done")) for x in st["tasks"]] + [st["activeTaskId"]])
        if sig != getattr(self, "_task_pick_sig", None):
            self._task_pick_sig = sig
            self.task_pick.blockSignals(True); self.task_pick.clear()
            self.task_pick.addItem("— no task —", None)
            for x in st["tasks"]:
                if not x.get("done"):
                    self.task_pick.addItem(f"{x['title']}   🍅 {x.get('done_pomos', 0)}/{x.get('est', 1)}", x["id"])
            self.task_pick.setCurrentIndex(max(0, self.task_pick.findData(st["activeTaskId"])))
            self.task_pick.blockSignals(False)
        s = summary(st)
        self.goal_lbl.setText(f"Today {s['today']} / {s['goal']} 🍅")
        self.goal_bar.setRange(0, max(1, s["goal"])); self.goal_bar.setValue(min(s["goal"], s["today"]))

    def tick(self):
        """Redraw the countdowns (4× a second) without waiting for an engine change."""
        st = self.st
        if not st:
            return
        t = st["timer"]
        txt = clock(remaining(st))
        icon = "⏸" if t["running"] else "▶"
        self.mini_time.setText(txt); self.mini_btn.setText(icon)
        self.mini_mode.setText(MODE_LABEL[t["mode"]] + ("" if t["running"] else "  ·  PAUSED" if t["remaining"] < t["total"] else ""))
        if self.isVisible() and self.current_key() == "timer":
            self.hero_time.setText(txt); self.hero_play.setText(icon)
            self.hero_mode.setText(self.mini_mode.text())

    def page_timer(self):
        w, v = self.page("Timer", "Your current session, and how sessions behave.")
        v.addWidget(self.build_hero())
        v.addWidget(label("SESSION LENGTHS", "h2"))
        v.addWidget(row("Focus length", self.spin("focusMin", 1, 180, " min")))
        v.addWidget(row("Short break", self.spin("shortMin", 1, 60, " min")))
        v.addWidget(row("Long break", self.spin("longMin", 1, 90, " min")))
        v.addWidget(row("Long break after", self.spin("longEvery", 1, 12, " sessions")))
        v.addWidget(row("Daily goal", self.spin("dailyGoal", 1, 40, " pomodoros")))
        pr = QHBoxLayout(); pr.addWidget(label("Quick presets:", "hint"))
        for name, vals in PRESETS:
            b = QPushButton(name)
            b.clicked.connect(lambda _=False, x=vals: self.post("settings", dict(zip(("focusMin", "shortMin", "longMin", "longEvery"), x, strict=True))))
            pr.addWidget(b)
        pr.addStretch(1); v.addLayout(pr)

        v.addWidget(label("FLOW", "h2"))
        v.addWidget(self.check("autoStartBreaks", "Auto-start breaks"))
        v.addWidget(self.check("autoStartFocus", "Auto-start focus after a break"))

        v.addWidget(label("SOUND & NOTIFICATIONS", "h2"))
        combo = QComboBox()
        for k in SOUNDS:
            combo.addItem(k.title(), k)
        combo.currentIndexChanged.connect(lambda i: self.post("settings", {"sound": combo.itemData(i)}))
        self.binders.append(lambda st: self._quiet(combo, combo.setCurrentIndex, max(0, combo.findData(st["settings"]["sound"]))))
        test = QPushButton("▶ Test")
        test.clicked.connect(lambda: play_sound(self.setting("sound"), self.setting("volume")))
        v.addWidget(row("Alarm sound", combo, test))
        v.addWidget(row("Volume", self.slider("volume", 0, 100, "%")))
        tick = self.check("tickDuringFocus", "Ticking sound during focus (coming soon)")
        tick.setEnabled(False); tick.setToolTip("Not implemented yet; see docs/ROADMAP.md")
        v.addWidget(tick)
        v.addWidget(self.check("notifications", "Desktop notifications"))
        v.addWidget(self.check("sound", "Play sounds on this computer", local=True))

        v.addWidget(label("SYSTEM", "h2"))
        auto = QCheckBox("Start Focus Pomodoro when I log in")
        auto.setChecked(desktop.autostart_enabled())
        auto.toggled.connect(desktop.set_autostart)
        v.addWidget(auto)
        v.addStretch(1)
        return w

    # ------------------------------------------------------------ Appearance page
    def page_look(self):
        w, v = self.page("Appearance", "Changes apply live to the floating timer.")
        v.addWidget(label("THEME", "h2"))
        grid = QGridLayout(); grid.setSpacing(8)
        self.theme_btns = {}
        for i, (key, (name, bg, text, f, s_, lo)) in enumerate(THEMES.items()):
            b = QPushButton(); b.setMinimumHeight(56); b.setToolTip(f"{name} theme")
            inner = QLabel(f"{name}<br><span style='font-size:16px; color:{f}'>●</span> "
                           f"<span style='font-size:16px; color:{s_}'>●</span> "
                           f"<span style='font-size:16px; color:{lo}'>●</span>")
            inner.setStyleSheet(f"color: {text}; background: transparent;")
            inner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            bl = QVBoxLayout(b); bl.setContentsMargins(10, 6, 10, 6); bl.addWidget(inner)
            b.clicked.connect(lambda _=False, p=theme_patch(key): self.post("settings", p))
            self.theme_btns[key] = (b, bg, text, f)
            grid.addWidget(b, i // 4, i % 4)
        v.addLayout(grid)

        v.addWidget(label("COLOURS", "h2"))
        cr = QHBoxLayout()
        for key, name in (("bg", "Background"), ("text", "Text"), ("focusColor", "Focus"),
                          ("shortColor", "Short break"), ("longColor", "Long break")):
            b = QPushButton(name)
            b.clicked.connect(lambda _=False, k=key, n=name: self.pick_color(k, n))
            self.binders.append(lambda st, b=b, k=key: b.setIcon(QIcon(self.swatch(st["settings"][k]))))
            cr.addWidget(b)
        cr.addStretch(1); v.addLayout(cr)

        v.addWidget(label("TRANSPARENCY", "h2"))
        v.addWidget(row("Whole timer visibility", self.slider("winOpacity", 10, 100, "%", local=True),
                        tip="Mouse wheel over the timer, or ↑ / ↓"))
        v.addWidget(row("Background (glass) opacity", self.slider("opacity", 0, 100, "%")))
        v.addWidget(self.check("glass", "Glass effect (frosted sheen and bright edges)", local=True))
        v.addWidget(self.check("circle", "Circular timer (round shape; clicks outside the circle pass through)  ·  C", local=True))
        v.addWidget(self.check("solidOnHover", "Show fully while the mouse is over it", local=True))

        v.addWidget(label("WINDOW", "h2"))
        v.addWidget(row("Corner roundness", self.slider("radius", 0, 40, "px")))
        sizes = QWidget(); sh = QHBoxLayout(sizes); sh.setContentsMargins(0, 0, 0, 0)
        for name, (sw, shh) in SIZES.items():
            b = QPushButton(name); b.clicked.connect(lambda _=False, a=sw, c=shh: (self.widget.set_size(a, c), self.widget.show()))
            sh.addWidget(b)
        v.addWidget(row("Size", sizes, tip="Ctrl + wheel over the timer, or + / −"))
        v.addWidget(self.check("onTop", "Always on top of other apps  ·  P", local=True))
        v.addWidget(self.check("locked", "Lock timer (clicks on the timer do nothing)  ·  L / Ctrl+L", local=True))
        v.addWidget(self.check("clickThrough", "Click-through when locked (clicks reach the app underneath)", local=True))
        v.addWidget(self.check("taskbar", "Show the timer in the taskbar", local=True))
        v.addWidget(self.check("hideControlsUntilHover", "Hide the timer's buttons until the mouse is over it"))

        v.addWidget(label("SHOW ON TIMER", "h2"))
        for key, text in (("showRing", "Progress ring"), ("showLabel", "Mode label"),
                          ("showDots", "Session dots"), ("showTask", "Current task")):
            v.addWidget(self.check(key, text))
        reset = QPushButton("Restore default settings"); reset.setObjectName("danger")
        reset.clicked.connect(lambda: self.confirm("Restore all default settings?") and self.post("settings/reset"))
        v.addSpacing(10); v.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft)
        v.addStretch(1)
        return w

    @staticmethod
    def swatch(color):
        pm = QPixmap(16, 16); pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(255, 255, 255, 90)); p.setBrush(QColor(color)); p.drawEllipse(1, 1, 14, 14); p.end()
        return pm

    def pick_color(self, key, name):
        c = QColorDialog.getColor(QColor(self.setting(key)), self, f"{name} colour")
        if c.isValid():
            self.post("settings", {key: c.name(), "theme": "custom"})

    # ------------------------------------------------------------ Statistics page
    def page_stats(self):
        w, v = self.page("Statistics")
        grid = QGridLayout(); grid.setSpacing(10)
        self.cards = {}
        for i, (key, sub) in enumerate((("today", "pomodoros today"), ("todayMin", "focused today"), ("streak", "day streak"),
                                        ("week", "this week"), ("total", "all time"), ("hours", "total focus"))):
            c = QFrame(); c.setObjectName("card"); cv = QVBoxLayout(c); cv.setContentsMargins(16, 12, 16, 12)
            big = label("0", "big"); cv.addWidget(big); cv.addWidget(label(sub, "hint"))
            self.cards[key] = big
            grid.addWidget(c, i // 3, i % 3)
        v.addLayout(grid)
        v.addWidget(label("LAST 14 DAYS", "h2"))
        self.chart = BarChart(); v.addWidget(self.chart)
        v.addWidget(label("RECENT SESSIONS", "h2"))
        self.recent = QListWidget(); self.recent.setMinimumHeight(200)
        self.recent.setStyleSheet(f"QListWidget {{ background: {C['surface']}; border: 1px solid {C['border']};"
                                  " border-radius: 10px; padding: 4px; } QListWidget::item { padding: 4px; }")
        v.addWidget(self.recent)
        clear = QPushButton("Clear history"); clear.setObjectName("danger")
        clear.clicked.connect(lambda: self.confirm("Delete all session history? This can't be undone.") and self.post("history/clear"))
        v.addWidget(clear, 0, Qt.AlignmentFlag.AlignLeft)
        return w

    def render_stats(self, st):
        sig = json.dumps([len(st["history"]), st["history"][-1:] if st["history"] else None,
                          st["settings"]["dailyGoal"], st["settings"]["focusColor"], day_key(),
                          [(t["id"], t["title"]) for t in st["tasks"]]])
        if sig == getattr(self, "_stats_sig", None):
            return
        self._stats_sig = sig
        s = summary(st)
        self.cards["today"].setText(f"{s['today']} / {s['goal']}")
        self.cards["todayMin"].setText(fmt_minutes(s["todayMin"]))
        self.cards["streak"].setText(str(s["streak"]))
        self.cards["week"].setText(str(s["week"]))
        self.cards["total"].setText(str(s["total"]))
        self.cards["hours"].setText(f"{s['totalMin'] / 60:.1f}h")
        self.chart.set([(f"{d.strftime('%a')[0]}{d.day}", n) for d, n in s["last14"]], st["settings"]["focusColor"])
        self.recent.clear()
        names = {"focus": "🍅 Focus", "short": "☕ Short break", "long": "☕ Long break"}
        titles = {t["id"]: t["title"] for t in st["tasks"]}
        hist = st["history"][-40:][::-1]
        if not hist:
            self.recent.addItem("No sessions yet. Finish a focus session to see it here.")
        for h in hist:
            when = datetime.fromtimestamp((h.get("end") or 0) / 1000).strftime("%d %b  %H:%M")
            task = titles.get(h.get("taskId"))
            self.recent.addItem(f"{when}    {names.get(h.get('type'), h.get('type'))} · {h.get('minutes')}m"
                                + (f" · {task}" if task else ""))

    # ------------------------------------------------------------ Shortcuts & data page
    def shortcut_table(self, v, title, rows, note=None):
        v.addWidget(label(title, "h2"))
        if note:
            v.addWidget(label(note, "hint"))
        card = QFrame(); card.setObjectName("card")
        g = QGridLayout(card); g.setContentsMargins(14, 10, 14, 10); g.setHorizontalSpacing(16); g.setVerticalSpacing(6)
        for i, (k, d, *_rest) in enumerate(rows):
            keys = QHBoxLayout(); keys.setSpacing(4); keys.setContentsMargins(0, 0, 0, 0)
            for part in k.split("  "):
                part = part.strip()
                if part in ("or", "/", "·", "…"):
                    keys.addWidget(label(part, "hint"))
                elif part:
                    keys.addWidget(kbd(part))
            keys.addStretch(1)
            box = QWidget(); box.setLayout(keys)
            g.addWidget(box, i, 0); g.addWidget(QLabel(d), i, 1)
        g.setColumnStretch(1, 1); g.setColumnMinimumWidth(0, 260)
        v.addWidget(card)

    def page_data(self):
        w, v = self.page("Keyboard shortcuts", "Press F1 anywhere in the app to come back here.")
        self.shortcut_table(v, "FLOATING TIMER", shortcuts.TIMER, "Click the timer first so it is the active window.")
        self.shortcut_table(v, "MAIN WINDOW", shortcuts.APP)
        self.shortcut_table(v, "WHITEBOARD", shortcuts.WHITEBOARD, "Click the whiteboard first.")
        self.shortcut_table(v, "SYSTEM-WIDE (FROM ANY APP)", [(k, f"{d}   —   focus-pomodoro {c}") for k, d, c in
                                                             shortcuts.global_shortcuts()],
                            "These run `focus-pomodoro <command>`. On GNOME they can be added for you; elsewhere, "
                            "add the commands in your desktop's keyboard settings.")
        gl = QHBoxLayout()
        self.gs_btn = QPushButton(); self.gs_btn.clicked.connect(self.toggle_global_shortcuts)
        self.gs_note = label("", "hint")
        gl.addWidget(self.gs_btn); gl.addWidget(self.gs_note, 1); v.addLayout(gl)
        self.refresh_global_shortcuts()

        v.addSpacing(14); v.addWidget(label("Data", "h1"))
        v.addWidget(label(f"Everything is saved on this computer in a SQLite database: {self.engine.path}", "hint"))
        b1 = QPushButton("Export backup…  (Ctrl+E)"); b1.clicked.connect(self.export)
        b2 = QPushButton("Import backup…  (Ctrl+O)"); b2.clicked.connect(self.import_)
        b3 = QPushButton("Copy data from the old Docker version"); b3.clicked.connect(self.import_docker)
        hl = QHBoxLayout(); hl.addWidget(b1); hl.addWidget(b2); hl.addWidget(b3); hl.addStretch(1); v.addLayout(hl)
        v.addWidget(label("Backups are plain JSON files, compatible with every 2.x and 3.x version.", "hint"))
        v.addStretch(1)
        return w

    def refresh_global_shortcuts(self):
        if not desktop.gnome_available():
            self.gs_btn.setEnabled(False); self.gs_btn.setText("Set up system-wide shortcuts")
            self.gs_note.setText("Automatic setup needs GNOME. Bind the commands above in your desktop's keyboard settings.")
            return
        on = desktop.gnome_shortcuts_installed()
        self.gs_btn.setText("Remove system-wide shortcuts" if on else "Set up system-wide shortcuts")
        self.gs_note.setText("Installed. Change them in Settings → Keyboard → Custom Shortcuts." if on else
                             "Adds them to GNOME's custom shortcuts. Your existing shortcuts are kept.")

    def toggle_global_shortcuts(self):
        try:
            if desktop.gnome_shortcuts_installed():
                desktop.remove_gnome_shortcuts()
                self.toast("System-wide shortcuts removed.")
            else:
                desktop.install_gnome_shortcuts()
                self.toast("System-wide shortcuts added. Try Super+Alt+P.")
        except Exception as e:     # gsettings missing or refused
            QMessageBox.warning(self, "Shortcuts", f"Couldn't change GNOME's shortcuts:\n{e}")
        self.refresh_global_shortcuts()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export backup", f"pomodoro-backup-{day_key()}.json", "JSON (*.json)")
        if path:
            with open(path, "w") as f:
                json.dump(self.engine.export(), f, indent=1)
            self.toast(f"Backup saved to {path}")

    def import_(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import backup", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path) as f:
                obj = json.load(f)
        except (OSError, ValueError):
            QMessageBox.warning(self, "Import", "That file is not a valid backup."); return
        if not isinstance(obj, dict):
            QMessageBox.warning(self, "Import", "That file is not a valid backup."); return
        if self.confirm("Replace current settings, tasks and history with this backup?"):
            self.post("import", obj)
            self.toast("Backup imported.")

    def import_docker(self):
        if not self.confirm("Replace this app's data with the data from the Docker version (http://localhost:8080)?"):
            return
        ok = self.engine.import_from_server()
        QMessageBox.information(self, "Import", "Data copied." if ok else "The Docker version isn't running, so there's nothing to copy.")

    # ------------------------------------------------------------ sync
    def on_state(self, st):
        st["_offset"] = st["serverNow"] / 1000 - time.time()
        self.st = st
        accent = st["settings"]["focusColor"]
        if getattr(self, "_accent", None) != accent:
            self._accent = accent
            self.setStyleSheet(stylesheet(accent))
        for b in self.binders:
            b(st)
        for key, (b, bg, text, _f) in self.theme_btns.items():
            sel = st["settings"]["theme"] == key
            b.setStyleSheet(f"QPushButton {{ background: {bg}; color: {text}; border: 2px solid {accent if sel else C['border']};"
                            f" border-radius: 10px; }}")
        task = next((t for t in st["tasks"] if t["id"] == st["activeTaskId"] and not t.get("done")), None)
        self.mini_task.setText(self.mini_task.fontMetrics().elidedText(
            f"▸ {task['title']}" if task else plural(summary(st)["today"], "pomodoro") + " today",
            Qt.TextElideMode.ElideRight, 180))
        self.render_hero(st)
        self.render_stats(st)
        for page in self.pages:
            page.refresh(st)
        self.tick()

    def refresh_local(self):
        """Re-sync widget-only options (called when they change from the widget itself)."""
        if self.st:
            for b in self.binders:
                b(self.st)
