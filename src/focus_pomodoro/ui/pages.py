"""Main-window sections: Task tracker, Planner, Calendar, Skills, Notes, Sticky board (frontend).

Pages never change the state directly: they call `self.post(...)` / `self.save_list(...)`, which go to the
engine (services/engine.py), and they redraw in `refresh(state)` when the engine reports a change.
"""
import json
import uuid
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QDate, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QIcon, QTextCharFormat
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core.model import now_ms
from ..core.stats import level, nice_day, parse_day, skill_minutes, split_time  # noqa: F401  (split_time re-exported)
from .boards import STICKY_COLORS, StickyBoard, WhiteboardEditor

PRIORITIES = [("None", "#6b6b7a"), ("Low", "#4c9dff"), ("Medium", "#f2a93b"), ("High", "#e5484d")]
SKILL_COLORS = ["#ff6347", "#4c9dff", "#3cc48c", "#f2a93b", "#9b7bff", "#e86bb3", "#2ec5ff", "#8bd450"]


def new_id():
    return uuid.uuid4().hex[:12]


def iso(d):
    return d.isoformat()


def today():
    return date.today()


def clear_layout(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            clear_layout(it.layout())


def chip(text, color):
    l = QLabel(text)
    l.setStyleSheet(f"background: {QColor(color).darker(160).name()}; color: {QColor(color).lighter(140).name()};"
                    f" border-radius: 8px; padding: 1px 8px; font-size: 11px;")
    return l


def h1(text):
    l = QLabel(text); l.setObjectName("h1"); return l


def hint(text):
    l = QLabel(text); l.setObjectName("hint"); l.setWordWrap(True); return l


def h2(text):
    l = QLabel(text); l.setObjectName("h2"); return l


class Page(QWidget):
    """Base: holds a reference to the dashboard for state and posting."""

    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setObjectName("page")
        self._sig = None

    @property
    def st(self):
        return self.dash.st

    def post(self, path, body=None):
        self.dash.engine.post(path, body or {})

    def save_list(self, key, items):
        self.post("collection", {"key": key, "items": items})

    def changed(self, *parts):
        """True if the given data differs from last time (avoids needless rebuilds)."""
        sig = json.dumps(parts, sort_keys=True, default=str)
        if sig == self._sig:
            return False
        self._sig = sig
        return True

    def refresh(self, st):
        pass


# ====================================================================== task tracker
class TaskDialog(QDialog):
    def __init__(self, parent, task, skills):
        super().__init__(parent)
        self.setWindowTitle("Edit task")
        self.setMinimumWidth(420)
        f = QFormLayout(self)
        self.title = QLineEdit(task.get("title", ""))
        self.est = QSpinBox(); self.est.setRange(1, 40); self.est.setValue(task.get("est", 1)); self.est.setPrefix("🍅 ")
        self.prio = QComboBox()
        for name, _ in PRIORITIES:
            self.prio.addItem(name)
        self.prio.setCurrentIndex(task.get("priority", 0))
        dl = QHBoxLayout(); self.has_due = QCheckBox("Due"); self.due = QDateEdit(); self.due.setCalendarPopup(True)
        d = parse_day(task.get("due"))
        self.has_due.setChecked(bool(d)); self.due.setDate(QDate(d) if d else QDate.currentDate())
        dl.addWidget(self.has_due); dl.addWidget(self.due, 1)
        self.tag = QLineEdit(task.get("tag", "")); self.tag.setPlaceholderText("e.g. work, study, home")
        self.skill = QComboBox(); self.skill.addItem("— none —", None)
        for s in skills:
            self.skill.addItem(s["name"], s["id"])
        self.skill.setCurrentIndex(max(0, self.skill.findData(task.get("skillId"))))
        self.notes = QPlainTextEdit(task.get("notes", "")); self.notes.setFixedHeight(90)
        f.addRow("Title", self.title); f.addRow("Estimate", self.est); f.addRow("Priority", self.prio)
        f.addRow("Due date", dl); f.addRow("Tag / project", self.tag); f.addRow("Counts toward skill", self.skill)
        f.addRow("Notes", self.notes)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return {"title": self.title.text().strip()[:200] or "Untitled", "est": self.est.value(),
                "priority": self.prio.currentIndex(),
                "due": self.due.date().toPyDate().isoformat() if self.has_due.isChecked() else "",
                "tag": self.tag.text().strip()[:40], "skillId": self.skill.currentData(),
                "notes": self.notes.toPlainText()}


class TasksPage(Page):
    FILTERS = ["All", "Today", "Upcoming", "Overdue", "No date", "Done"]

    def __init__(self, dash):
        super().__init__(dash)
        self.filter = "All"
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(8)
        v.addWidget(h1("Task tracker"))
        # add form
        form = QHBoxLayout()
        self.title = QLineEdit(); self.title.setPlaceholderText("Add a task… (press Enter)   ·   Ctrl+N")
        self.est = QSpinBox(); self.est.setRange(1, 40); self.est.setPrefix("🍅 "); self.est.setToolTip("Estimated pomodoros")
        self.prio = QComboBox(); [self.prio.addItem(n) for n, _ in PRIORITIES]; self.prio.setToolTip("Priority")
        self.has_due = QCheckBox("Due"); self.due = QDateEdit(QDate.currentDate()); self.due.setCalendarPopup(True)
        self.due.setEnabled(False); self.has_due.toggled.connect(self.due.setEnabled)
        self.tag = QLineEdit(); self.tag.setPlaceholderText("Tag"); self.tag.setFixedWidth(90)
        add = QPushButton("Add"); add.setObjectName("primary")
        for w in (self.title, self.est, self.prio, self.has_due, self.due, self.tag, add):
            form.addWidget(w, 1 if w is self.title else 0)
        add.clicked.connect(self.add); self.title.returnPressed.connect(self.add)
        v.addLayout(form)
        # filters
        fl = QHBoxLayout(); grp = QButtonGroup(self)
        self.filter_btns = {}
        for name in self.FILTERS:
            b = QToolButton(); b.setText(name); b.setCheckable(True); b.setChecked(name == "All")
            b.clicked.connect(lambda _=False, n=name: self.set_filter(n))
            grp.addButton(b); fl.addWidget(b); self.filter_btns[name] = b
        fl.addStretch(1)
        self.search = QLineEdit(); self.search.setPlaceholderText("🔍 Search  (Ctrl+F)"); self.search.setFixedWidth(180)
        self.search.textChanged.connect(lambda: self.render(force=True))
        self.sort = QComboBox(); self.sort.addItems(["Sort: priority", "Sort: due date", "Sort: newest"])
        self.sort.currentIndexChanged.connect(lambda: self.render(force=True))
        fl.addWidget(self.search); fl.addWidget(self.sort)
        v.addLayout(fl)
        v.addWidget(hint("Click a task to make it the active one (it shows on the timer and collects finished pomodoros). "
                         "Double-click to edit; right-click for more."))
        self.list = QListWidget(); self.list.setObjectName("tasks")
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        v.addWidget(self.list, 1)
        bottom = QHBoxLayout(); self.summary = hint(""); bottom.addWidget(self.summary, 1)
        clear = QPushButton("Clear finished")
        clear.clicked.connect(lambda: self.save_tasks([t for t in self.st["tasks"] if not t.get("done")]))
        bottom.addWidget(clear); v.addLayout(bottom)

    def set_filter(self, n):
        self.filter = n
        self.render(force=True)

    def save_tasks(self, tasks, active=Ellipsis):
        body = {"tasks": tasks}
        if active is not Ellipsis:
            body["activeTaskId"] = active
        self.post("tasks", body)

    def add(self):
        title = self.title.text().strip()
        if not title:
            return
        task = {"id": new_id(), "title": title[:200], "est": self.est.value(), "done_pomos": 0, "done": False,
                "created": now_ms(), "priority": self.prio.currentIndex(),
                "due": self.due.date().toPyDate().isoformat() if self.has_due.isChecked() else "",
                "tag": self.tag.text().strip()[:40]}
        active = self.st["activeTaskId"]
        if not any(t["id"] == active and not t.get("done") for t in self.st["tasks"]):
            active = task["id"]
        self.save_tasks(self.st["tasks"] + [task], active)
        self.title.clear(); self.est.setValue(1)

    def update_task(self, tid, **patch):
        self.save_tasks([{**t, **patch} if t["id"] == tid else t for t in self.st["tasks"]])

    def edit(self, tid):
        t = next((t for t in self.st["tasks"] if t["id"] == tid), None)
        if not t:
            return
        dlg = TaskDialog(self, t, self.st.get("skills", []))
        if dlg.exec():
            self.update_task(tid, **dlg.values())

    def menu(self, tid, pos):
        t = next(t for t in self.st["tasks"] if t["id"] == tid)
        m = QMenu(self)
        m.addAction("Edit…", lambda: self.edit(tid))
        m.addAction("Make active (focus on it)", lambda: self.post("tasks", {"tasks": self.st["tasks"], "activeTaskId": tid}))
        m.addAction("Add to today's plan", lambda: self.dash.plan_add(iso(today()), t["title"]))
        pm = m.addMenu("Priority")
        for i, (n, _) in enumerate(PRIORITIES):
            pm.addAction(n, lambda i=i: self.update_task(tid, priority=i))
        dm = m.addMenu("Due")
        for label, d in (("Today", today()), ("Tomorrow", today() + timedelta(days=1)),
                         ("Next week", today() + timedelta(days=7)), ("No date", None)):
            dm.addAction(label, lambda d=d: self.update_task(tid, due=iso(d) if d else ""))
        m.addSeparator()
        m.addAction("Delete", lambda: self.delete(tid))
        m.exec(pos)

    def delete(self, tid):
        active = None if self.st["activeTaskId"] == tid else self.st["activeTaskId"]
        self.save_tasks([t for t in self.st["tasks"] if t["id"] != tid], active)

    def toggle_done(self, tid, v):
        tasks = [{**t, "done": v, "doneAt": now_ms() if v else None} if t["id"] == tid else t for t in self.st["tasks"]]
        active = self.st["activeTaskId"]
        if v and active == tid:
            active = next((t["id"] for t in tasks if not t.get("done")), None)
        self.save_tasks(tasks, active)

    def visible(self, tasks):
        t0 = today(); q = self.search.text().strip().lower()
        out = []
        for t in tasks:
            d = parse_day(t.get("due"))
            f = self.filter
            if f == "Done" and not t.get("done"): continue
            if f != "Done" and f != "All" and t.get("done"): continue
            if f == "Today" and d != t0: continue
            if f == "Upcoming" and not (d and d > t0): continue
            if f == "Overdue" and not (d and d < t0): continue
            if f == "No date" and d: continue
            if q and q not in (t["title"] + " " + t.get("tag", "") + " " + t.get("notes", "")).lower(): continue
            out.append(t)
        mode = self.sort.currentIndex()
        far = date(9999, 1, 1)
        if mode == 0:
            out.sort(key=lambda t: (t.get("done", False), -t.get("priority", 0), parse_day(t.get("due")) or far))
        elif mode == 1:
            out.sort(key=lambda t: (t.get("done", False), parse_day(t.get("due")) or far, -t.get("priority", 0)))
        else:
            out.sort(key=lambda t: -t.get("created", 0))
        return out

    def refresh(self, st):
        self.render()

    def render(self, force=False):
        st = self.st
        if not st:
            return
        if not self.changed(st["tasks"], st["activeTaskId"], st["settings"]["focusColor"], st.get("skills"),
                            self.filter, self.search.text(), self.sort.currentIndex(), iso(today())) and not force:
            return
        if force:
            self._sig = None; self.changed(st["tasks"], st["activeTaskId"], st["settings"]["focusColor"], st.get("skills"),
                                           self.filter, self.search.text(), self.sort.currentIndex(), iso(today()))
        accent = st["settings"]["focusColor"]
        skills = {s["id"]: s for s in st.get("skills", [])}
        self.list.clear()
        rows = self.visible(st["tasks"])
        if not rows:
            it = QListWidgetItem("   Nothing here." if st["tasks"] else "   No tasks yet. Add one above.")
            it.setFlags(Qt.ItemFlag.NoItemFlags); self.list.addItem(it)
        t0 = today()
        for t in rows:
            active = t["id"] == st["activeTaskId"] and not t.get("done")
            f = QFrame(); f.setObjectName("row")
            f.setStyleSheet(f"QFrame#row {{ border-left: 4px solid {accent if active else '#2c2c36'};"
                            f" background: {'#26262f' if active else '#1f1f26'}; }}")
            h = QHBoxLayout(f); h.setContentsMargins(10, 7, 10, 7); h.setSpacing(8)
            cb = QCheckBox(); cb.setChecked(bool(t.get("done"))); cb.setToolTip("Done")
            dot = QLabel("●"); dot.setStyleSheet(f"color: {PRIORITIES[t.get('priority', 0)][1]}; font-size: 14px;")
            dot.setToolTip(f"Priority: {PRIORITIES[t.get('priority', 0)][0]}")
            title = QLabel(t["title"]); title.setToolTip(t.get("notes", ""))
            if t.get("done"):
                title.setStyleSheet("color: #9a9aa8; text-decoration: line-through;")
            h.addWidget(cb); h.addWidget(dot); h.addWidget(title, 1)
            if active:
                h.addWidget(chip("▶ active", accent))
            if t.get("tag"):
                h.addWidget(chip(f"#{t['tag']}", "#8a8aa0"))
            sk = skills.get(t.get("skillId"))
            if sk:
                h.addWidget(chip(f"★ {sk['name']}", sk.get("color", "#9b7bff")))
            d = parse_day(t.get("due"))
            if d:
                over = d < t0 and not t.get("done")
                dl = QLabel(("⚠ " if over else "📅 ") + nice_day(d))
                dl.setStyleSheet(f"color: {'#ff8080' if over else '#9a9aa8'};")
                h.addWidget(dl)
            pom = QLabel(f"🍅 {t.get('done_pomos', 0)}/{t.get('est', 1)}"); pom.setStyleSheet("color: #9a9aa8;")
            h.addWidget(pom)
            more = QToolButton(); more.setText("⋯"); more.setAutoRaise(True)
            more.clicked.connect(lambda _=False, tid=t["id"], b=more: self.menu(tid, b.mapToGlobal(b.rect().bottomLeft())))
            h.addWidget(more)
            cb.toggled.connect(lambda v, tid=t["id"]: self.toggle_done(tid, v))
            f.mousePressEvent = lambda e, tid=t["id"], done=t.get("done"): (
                self.menu(tid, e.globalPosition().toPoint()) if e.button() == Qt.MouseButton.RightButton
                else (None if done else self.post("tasks", {"tasks": self.st["tasks"],
                                                             "activeTaskId": None if self.st["activeTaskId"] == tid else tid})))
            f.mouseDoubleClickEvent = lambda e, tid=t["id"]: self.edit(tid)
            it = QListWidgetItem(); it.setSizeHint(f.sizeHint()); self.list.addItem(it); self.list.setItemWidget(it, f)
        open_ = [t for t in st["tasks"] if not t.get("done")]
        over = sum(1 for t in open_ if (parse_day(t.get("due")) or date.max) < t0)
        due_today = sum(1 for t in open_ if parse_day(t.get("due")) == t0)
        left = sum(max(0, t.get("est", 1) - t.get("done_pomos", 0)) for t in open_)
        self.summary.setText(f"{len(open_)} open · {due_today} due today · {over} overdue · "
                             f"{len(st['tasks']) - len(open_)} done · ~{left} pomodoros left")


# ====================================================================== planner
class PlannerPage(Page):
    def __init__(self, dash):
        super().__init__(dash)
        self.week = 0
        self._inputs = {}
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(8)
        top = QHBoxLayout(); top.addWidget(h1("Weekly planner")); top.addStretch(1)
        prev = QPushButton("◀"); nxt = QPushButton("▶"); this = QPushButton("This week")
        prev.clicked.connect(lambda: self.go(-1)); nxt.clicked.connect(lambda: self.go(1)); this.clicked.connect(lambda: self.go(None))
        self.range = QLabel(); self.range.setStyleSheet("font-weight: bold; padding: 0 10px;")
        for w in (prev, self.range, nxt, this):
            top.addWidget(w)
        v.addLayout(top)
        v.addWidget(hint("Type in a day and press Enter. Start with a time to schedule it, e.g. “09:30 Team call”. "
                         "📌 items are tasks due that day. Right-click an item for more."))
        self.cols_box = QWidget(); self.cols = QHBoxLayout(self.cols_box); self.cols.setSpacing(8); self.cols.setContentsMargins(0, 0, 0, 0)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame); sa.setWidget(self.cols_box)
        v.addWidget(sa, 1)

    def focus_today(self):
        """Ctrl+N: jump to this week and put the cursor in today's "+ Add" box."""
        if self.week:
            self.go(None)
        box = self._inputs.get(iso(today()))
        if box:
            box.setFocus()

    def go(self, delta):
        self.week = 0 if delta is None else self.week + delta
        self._sig = None
        self.refresh(self.st)

    def monday(self):
        t = today()
        return t - timedelta(days=t.weekday()) + timedelta(weeks=self.week)

    def plans(self):
        return self.st.get("plans", [])

    def update_plan(self, pid, **patch):
        self.save_list("plans", [{**p, **patch} if p["id"] == pid else p for p in self.plans()])

    def delete_plan(self, pid):
        self.save_list("plans", [p for p in self.plans() if p["id"] != pid])

    def item_menu(self, p, pos):
        m = QMenu(self)
        d = parse_day(p["date"])
        m.addAction("Move to next day", lambda: self.update_plan(p["id"], date=iso(d + timedelta(days=1))))
        m.addAction("Move to previous day", lambda: self.update_plan(p["id"], date=iso(d - timedelta(days=1))))
        m.addAction("Make it a task", lambda: self.dash.task_from_text(p["title"], p["date"]))
        m.addSeparator()
        m.addAction("Delete", lambda: self.delete_plan(p["id"]))
        m.exec(pos)

    def refresh(self, st):
        if not st:
            return
        mon = self.monday()
        days = [mon + timedelta(days=i) for i in range(7)]
        keys = {iso(d) for d in days}
        plans = [p for p in st.get("plans", []) if p.get("date") in keys]
        due = [(t["title"], t.get("due"), t.get("done")) for t in st["tasks"] if t.get("due") in keys]
        focus = [h.get("day") for h in st["history"] if h.get("type") == "focus" and h.get("day") in keys]
        if not self.changed(plans, due, focus, iso(mon), iso(today()), st["settings"]["focusColor"]):
            return
        self.range.setText(f"{days[0].strftime('%d %b')} – {days[-1].strftime('%d %b %Y')}")
        clear_layout(self.cols)
        self._inputs = {}
        accent = st["settings"]["focusColor"]
        for d in days:
            key = iso(d); is_today = d == today()
            col = QFrame(); col.setObjectName("card"); col.setMinimumWidth(150)
            if is_today:
                col.setStyleSheet(f"QFrame#card {{ border: 1px solid {accent}; }}")
            cv = QVBoxLayout(col); cv.setContentsMargins(8, 8, 8, 8); cv.setSpacing(4)
            head = QLabel(f"<b>{d.strftime('%a')}</b> <span style='color:#9a9aa8'>{d.strftime('%d %b')}</span>")
            if is_today:
                head.setText(head.text() + f" <span style='color:{accent}'>• today</span>")
            cv.addWidget(head)
            n = focus.count(key)
            if n:
                cv.addWidget(hint(f"🍅 {n} pomodoro{'s' if n > 1 else ''}"))
            items = sorted((p for p in plans if p["date"] == key), key=lambda p: (p.get("time") or "99", p.get("created", 0)))
            for p in items:
                rw = QWidget(); rl = QHBoxLayout(rw); rl.setContentsMargins(0, 2, 0, 2); rl.setSpacing(6)
                cb = QCheckBox(); cb.setChecked(bool(p.get("done")))
                tm = f"<span style='color:{accent}'>{p['time']}</span>&nbsp; " if p.get("time") else ""
                lbl = QLabel(tm + p["title"].replace("<", "&lt;")); lbl.setWordWrap(True)
                if p.get("done"):
                    lbl.setStyleSheet("color: #9a9aa8; text-decoration: line-through;")
                cb.toggled.connect(lambda v, pid=p["id"]: self.update_plan(pid, done=v))
                rw.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                rw.customContextMenuRequested.connect(lambda pos, p=p, w=rw: self.item_menu(p, w.mapToGlobal(pos)))
                rl.addWidget(cb, 0, Qt.AlignmentFlag.AlignTop); rl.addWidget(lbl, 1)
                cv.addWidget(rw)
            for title, dd, done in due:
                if dd == key:
                    l = QLabel(f"📌 {title}"); l.setWordWrap(True)
                    l.setStyleSheet(f"color: {'#6b6b7a' if done else '#c9c9d6'}; font-style: italic;")
                    cv.addWidget(l)
            cv.addStretch(1)
            inp = QLineEdit(); inp.setPlaceholderText("+ Add"); self._inputs[key] = inp
            inp.returnPressed.connect(lambda k=key, w=inp: (self.dash.plan_add(k, w.text()), w.clear()) if w.text().strip() else None)
            cv.addWidget(inp)
            self.cols.addWidget(col, 1)


# ====================================================================== calendar
class CalendarPage(Page):
    def __init__(self, dash):
        super().__init__(dash)
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(8)
        v.addWidget(h1("Calendar"))
        v.addWidget(hint("Days with plans are highlighted, days with tasks due are underlined, and days with finished "
                         "pomodoros are bold. Click a day to see and add to it."))
        h = QHBoxLayout(); h.setSpacing(16)
        self.cal = QCalendarWidget(); self.cal.setGridVisible(False); self.cal.setMinimumSize(430, 340)
        self.cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.cal.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        hdr = QTextCharFormat(); hdr.setForeground(QColor("#9a9aa8")); hdr.setFontWeight(QFont.Weight.Bold)
        self.cal.setHeaderTextFormat(hdr)
        wk = QTextCharFormat(); wk.setForeground(QColor("#c9a3a3"))
        self.cal.setWeekdayTextFormat(Qt.DayOfWeek.Saturday, wk); self.cal.setWeekdayTextFormat(Qt.DayOfWeek.Sunday, wk)
        for name, arrow in (("qt_calendar_prevmonth", "◀"), ("qt_calendar_nextmonth", "▶")):
            b = self.cal.findChild(QToolButton, name)
            if b:
                b.setIcon(QIcon()); b.setText(arrow)
        self.cal.selectionChanged.connect(lambda: self.show_day(force=True))
        self.cal.currentPageChanged.connect(lambda *a: self.mark(force=True))
        h.addWidget(self.cal, 3)
        side = QFrame(); side.setObjectName("card"); sv = QVBoxLayout(side); sv.setContentsMargins(14, 12, 14, 12)
        self.day_title = QLabel(); self.day_title.setStyleSheet("font-size: 17px; font-weight: bold;")
        sv.addWidget(self.day_title)
        self.day_box = QVBoxLayout(); sv.addLayout(self.day_box); sv.addStretch(1)
        add = QHBoxLayout()
        self.add_in = QLineEdit(); self.add_in.setPlaceholderText("Add event, e.g. 14:00 Dentist")
        b = QPushButton("Add"); b.setObjectName("primary")
        b.clicked.connect(self.add_event); self.add_in.returnPressed.connect(self.add_event)
        add.addWidget(self.add_in, 1); add.addWidget(b); sv.addLayout(add)
        h.addWidget(side, 2)
        v.addLayout(h, 1)
        self._marked = set()
        self._day_sig = None

    def selected(self):
        return self.cal.selectedDate().toPyDate()

    def add_event(self):
        if self.add_in.text().strip():
            self.dash.plan_add(iso(self.selected()), self.add_in.text())
            self.add_in.clear()

    def refresh(self, st):
        if st:
            self.mark(); self.show_day()

    def mark(self, force=False):
        st = self.st
        plans = {p["date"] for p in st.get("plans", [])}
        due = {t.get("due") for t in st["tasks"] if t.get("due") and not t.get("done")}
        focus = {h.get("day") for h in st["history"] if h.get("type") == "focus"}
        if not self.changed(sorted(plans), sorted(due), sorted(focus), st["settings"]["focusColor"]) and not force:
            return
        for d in self._marked:
            self.cal.setDateTextFormat(QDate(d), QTextCharFormat())
        self._marked = set()
        accent = QColor(st["settings"]["focusColor"])
        for key in plans | due | focus:
            d = parse_day(key)
            if not d:
                continue
            fmt = QTextCharFormat()
            if key in plans:
                bg = QColor(accent); bg.setAlpha(70); fmt.setBackground(bg)
            if key in due:
                fmt.setFontUnderline(True); fmt.setUnderlineColor(QColor("#f2a93b"))
            if key in focus:
                fmt.setFontWeight(QFont.Weight.Bold); fmt.setForeground(QColor("#ffffff"))
            self.cal.setDateTextFormat(QDate(d), fmt)
            self._marked.add(d)

    def show_day(self, force=False):
        st = self.st
        d = self.selected(); key = iso(d)
        plans = sorted((p for p in st.get("plans", []) if p["date"] == key), key=lambda p: (p.get("time") or "99"))
        tasks = [t for t in st["tasks"] if t.get("due") == key]
        sessions = [h for h in st["history"] if h.get("type") == "focus" and h.get("day") == key]
        logs = [l for l in st.get("skillLogs", []) if l.get("day") == key]
        sig = json.dumps([key, plans, tasks, len(sessions), logs], default=str)
        if sig == self._day_sig and not force:
            return
        self._day_sig = sig
        self.day_title.setText(d.strftime("%A, %d %B %Y") + ("  · today" if d == today() else ""))
        clear_layout(self.day_box)
        self.day_box.addWidget(h2("EVENTS & PLANS"))
        if not plans:
            self.day_box.addWidget(hint("Nothing planned."))
        for p in plans:
            row = QHBoxLayout()
            cb = QCheckBox((f"{p['time']}  " if p.get("time") else "") + p["title"]); cb.setChecked(bool(p.get("done")))
            cb.toggled.connect(lambda v, pid=p["id"]: self.save_list("plans", [{**x, "done": v} if x["id"] == pid else x for x in self.st.get("plans", [])]))
            x = QToolButton(); x.setText("✕"); x.setAutoRaise(True)
            x.clicked.connect(lambda _=False, pid=p["id"]: self.save_list("plans", [y for y in self.st.get("plans", []) if y["id"] != pid]))
            row.addWidget(cb, 1); row.addWidget(x); self.day_box.addLayout(row)
        self.day_box.addWidget(h2("TASKS DUE"))
        if not tasks:
            self.day_box.addWidget(hint("No tasks due."))
        for t in tasks:
            l = QLabel(("✔ " if t.get("done") else "📌 ") + t["title"]); l.setWordWrap(True)
            if t.get("done"):
                l.setStyleSheet("color: #9a9aa8;")
            self.day_box.addWidget(l)
        self.day_box.addWidget(h2("FOCUS"))
        mins = sum(h.get("minutes") or 0 for h in sessions)
        n = len(sessions)
        self.day_box.addWidget(QLabel(f"🍅 {n} pomodoro{'s' if n != 1 else ''} · {mins} min" if sessions else "No focus sessions."))
        if logs:
            skills = {s["id"]: s["name"] for s in st.get("skills", [])}
            for l in logs:
                self.day_box.addWidget(hint(f"★ {skills.get(l['skillId'], 'Skill')}: +{l['minutes']} min"))


# ====================================================================== skills
class SkillsPage(Page):
    def __init__(self, dash):
        super().__init__(dash)
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(8)
        v.addWidget(h1("Skills tracker"))
        v.addWidget(hint("Track the hours you put into each skill. Log practice by hand, or link tasks to a skill "
                         "(edit a task → “Counts toward skill”) so its finished pomodoros count automatically."))
        form = QHBoxLayout()
        self.name = QLineEdit(); self.name.setPlaceholderText("New skill, e.g. Guitar, Python, Spanish")
        self.target = QSpinBox(); self.target.setRange(1, 10000); self.target.setValue(100); self.target.setSuffix(" h goal")
        add = QPushButton("Add skill"); add.setObjectName("primary")
        add.clicked.connect(self.add); self.name.returnPressed.connect(self.add)
        form.addWidget(self.name, 1); form.addWidget(self.target); form.addWidget(add)
        v.addLayout(form)
        self.grid_box = QWidget(); self.grid = QGridLayout(self.grid_box); self.grid.setSpacing(10); self.grid.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.grid_box)
        v.addWidget(h2("RECENT PRACTICE"))
        self.recent = QListWidget(); self.recent.setMinimumHeight(140)
        self.recent.setStyleSheet("QListWidget { background: #1f1f26; border: 1px solid #2c2c36; border-radius: 10px; padding: 4px; }")
        v.addWidget(self.recent, 1)

    def skills(self):
        return self.st.get("skills", [])

    def add(self):
        name = self.name.text().strip()
        if not name:
            return
        color = SKILL_COLORS[len(self.skills()) % len(SKILL_COLORS)]
        self.save_list("skills", self.skills() + [{"id": new_id(), "name": name[:60], "target": self.target.value(),
                                                   "color": color, "created": now_ms()}])
        self.name.clear()

    def log(self, sid, minutes, note=""):
        self.save_list("skillLogs", self.st.get("skillLogs", []) + [
            {"id": new_id(), "skillId": sid, "minutes": minutes, "day": iso(today()), "at": now_ms(), "note": note}])

    def delete(self, sid):
        if self.dash.confirm("Delete this skill and its practice log?"):
            self.save_list("skillLogs", [l for l in self.st.get("skillLogs", []) if l["skillId"] != sid])
            self.save_list("skills", [s for s in self.skills() if s["id"] != sid])

    def focus_on(self, s):
        """Make (or reuse) a 'Practice <skill>' task, set it active and start a focus session."""
        tasks = self.st["tasks"]
        t = next((t for t in tasks if t.get("skillId") == s["id"] and not t.get("done")), None)
        if not t:
            t = {"id": new_id(), "title": f"Practice {s['name']}", "est": 4, "done_pomos": 0, "done": False,
                 "created": now_ms(), "priority": 0, "due": "", "tag": "skill", "skillId": s["id"]}
            tasks = tasks + [t]
        self.post("tasks", {"tasks": tasks, "activeTaskId": t["id"]})
        self.post("timer", {"action": "mode", "mode": "focus"})
        self.post("timer", {"action": "start"})
        self.dash.widget.unlock_or_show()

    def minutes(self, st):
        """Total and this-week minutes per skill (manual logs + pomodoros on linked tasks)."""
        return skill_minutes(st)

    def refresh(self, st):
        if not st:
            return
        task_skill = sorted((t["id"], t.get("skillId")) for t in st["tasks"] if t.get("skillId"))
        hist = [(h.get("taskId"), h.get("minutes")) for h in st["history"] if h.get("type") == "focus"]
        if not self.changed(st.get("skills"), st.get("skillLogs"), task_skill, hist, iso(today())):
            return
        clear_layout(self.grid)
        tot, week = self.minutes(st)
        skills = self.skills()
        if not skills:
            self.grid.addWidget(hint("No skills yet. Add one above."), 0, 0)
        for i, s in enumerate(skills):
            hours = tot.get(s["id"], 0) / 60
            lvl_i, lvl, nxt, nxt_name = level(hours)
            card = QFrame(); card.setObjectName("card")
            card.setStyleSheet(f"QFrame#card {{ border-left: 4px solid {s['color']}; }}")
            cv = QVBoxLayout(card); cv.setContentsMargins(14, 10, 14, 10); cv.setSpacing(5)
            top = QHBoxLayout()
            name = QLabel(f"<b style='font-size:15px'>{s['name']}</b>")
            top.addWidget(name); top.addWidget(chip(f"Lv {lvl_i + 1} · {lvl}", s["color"])); top.addStretch(1)
            x = QToolButton(); x.setText("✕"); x.setAutoRaise(True); x.setToolTip("Delete skill")
            x.clicked.connect(lambda _=False, sid=s["id"]: self.delete(sid)); top.addWidget(x)
            cv.addLayout(top)
            bar = QProgressBar(); bar.setRange(0, 1000); bar.setTextVisible(False); bar.setFixedHeight(8)
            bar.setValue(int(min(1, hours / max(1, s["target"])) * 1000))
            bar.setStyleSheet(f"QProgressBar {{ background: #2c2c36; border: 0; border-radius: 4px; }}"
                              f"QProgressBar::chunk {{ background: {s['color']}; border-radius: 4px; }}")
            cv.addWidget(bar)
            info = f"{hours:.1f} h of {s['target']} h goal · {week.get(s['id'], 0) / 60:.1f} h this week"
            if nxt:
                info += f" · {max(0, nxt - hours):.1f} h to {nxt_name}"
            cv.addWidget(hint(info))
            btns = QHBoxLayout()
            for m in (15, 30, 60):
                b = QPushButton(f"+{m}m" if m < 60 else "+1h"); b.setToolTip("Log practice time")
                b.clicked.connect(lambda _=False, sid=s["id"], mm=m: self.log(sid, mm)); btns.addWidget(b)
            focus = QPushButton("▶ Focus on it"); focus.setObjectName("primary")
            focus.setToolTip("Start a focus session that counts toward this skill")
            focus.clicked.connect(lambda _=False, sk=s: self.focus_on(sk))
            btns.addStretch(1); btns.addWidget(focus)
            cv.addLayout(btns)
            self.grid.addWidget(card, i // 2, i % 2)
        self.recent.clear()
        names = {s["id"]: s["name"] for s in skills}
        logs = sorted(st.get("skillLogs", []), key=lambda l: -l.get("at", 0))[:30]
        if not logs:
            self.recent.addItem("No practice logged yet.")
        for l in logs:
            when = datetime.fromtimestamp(l["at"] / 1000).strftime("%d %b %H:%M")
            self.recent.addItem(f"{when}    ★ {names.get(l['skillId'], '?')}   +{l['minutes']} min" + (f" · {l['note']}" if l.get("note") else ""))


# ====================================================================== notes + whiteboard
class NotesPage(Page):
    def __init__(self, dash):
        super().__init__(dash)
        self.cur_id = None
        self._loading = False
        self._dirty = False
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(8)
        v.addWidget(h1("Notes & whiteboard"))
        split = QSplitter()
        left = QWidget(); lv = QVBoxLayout(left); lv.setContentsMargins(0, 0, 8, 0)
        nb = QPushButton("+ New note"); nb.setObjectName("primary"); nb.clicked.connect(self.new_note); nb.setToolTip("Ctrl+N")
        self.search = QLineEdit(); self.search.setPlaceholderText("🔍 Search notes  (Ctrl+F)")
        self.search.textChanged.connect(lambda: self.fill_list(force=True))
        self.list = QListWidget()
        self.list.setStyleSheet("QListWidget { background: #1f1f26; border: 1px solid #2c2c36; border-radius: 10px; padding: 4px; }"
                                "QListWidget::item { padding: 8px; border-radius: 6px; }"
                                "QListWidget::item:selected { background: #34343f; }")
        self.list.currentItemChanged.connect(self.select)
        lv.addWidget(nb); lv.addWidget(self.search); lv.addWidget(self.list, 1)
        right = QWidget(); rv = QVBoxLayout(right); rv.setContentsMargins(8, 0, 0, 0)
        tr = QHBoxLayout()
        self.title = QLineEdit(); self.title.setPlaceholderText("Title")
        self.title.setStyleSheet("font-size: 17px; font-weight: bold; padding: 7px 10px;")
        self.title.textEdited.connect(self.save_soon)
        dele = QPushButton("Delete"); dele.setObjectName("danger"); dele.clicked.connect(self.delete)
        tr.addWidget(self.title, 1); tr.addWidget(dele); rv.addLayout(tr)
        self.tabs = QTabWidget()
        self.text = QPlainTextEdit(); self.text.setPlaceholderText("Start writing…")
        self.text.setStyleSheet("QPlainTextEdit { background: #121217; border: 1px solid #2c2c36; border-radius: 10px;"
                                " padding: 10px; font-size: 14px; }")
        self.text.textChanged.connect(self.save_soon)
        self.wb = WhiteboardEditor(); self.wb.changed.connect(self.save_soon)
        self.tabs.addTab(self.text, "✏  Text"); self.tabs.addTab(self.wb, "🖍  Whiteboard")
        rv.addWidget(self.tabs, 1)
        self.status = hint(""); rv.addWidget(self.status)
        left.setMinimumWidth(220)
        split.addWidget(left); split.addWidget(right); split.setSizes([260, 700])
        v.addWidget(split, 1)
        self.editor = right
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.timeout.connect(self.save_now)

    def notes(self):
        return self.st.get("notes", [])

    def new_note(self):
        n = {"id": new_id(), "title": "", "text": "", "strokes": [], "created": now_ms(), "updated": now_ms()}
        self.cur_id = n["id"]
        self.save_list("notes", [n] + self.notes())
        self.load(n); self.title.setFocus()

    def delete(self):
        if self.cur_id and self.dash.confirm("Delete this note?"):
            self._t.stop(); self._dirty = False
            notes = [n for n in self.notes() if n["id"] != self.cur_id]
            self.cur_id = notes[0]["id"] if notes else None
            self.save_list("notes", notes)
            self.load(notes[0] if notes else None)

    def select(self, item, _prev=None):
        if self._loading or not item:
            return
        nid = item.data(Qt.ItemDataRole.UserRole)
        if nid == self.cur_id:
            return
        self.save_now()
        self.cur_id = nid
        self.load(next((n for n in self.notes() if n["id"] == nid), None))

    def load(self, n):
        self._loading = True
        self.editor.setEnabled(bool(n))
        self.title.setText(n["title"] if n else "")
        self.text.setPlainText(n["text"] if n else "")
        self.wb.board.set_strokes(n.get("strokes", []) if n else [])
        self.status.setText(f"Edited {datetime.fromtimestamp(n['updated'] / 1000).strftime('%d %b %Y, %H:%M')}" if n else
                            "Create a note to start writing or drawing.")
        self._loading = False

    def save_soon(self):
        if not self._loading and self.cur_id:
            self._dirty = True
            self._t.start(600)

    def save_now(self):
        self._t.stop()
        if not self._dirty or not self.cur_id:
            return
        self._dirty = False
        notes = []
        for n in self.notes():
            if n["id"] == self.cur_id:
                n = {**n, "title": self.title.text().strip()[:120], "text": self.text.toPlainText(),
                     "strokes": self.wb.board.strokes, "updated": now_ms()}
            notes.append(n)
        self.save_list("notes", notes)
        self.status.setText("Saved")

    def fill_list(self, force=False):
        st = self.st
        q = self.search.text().strip().lower()
        rows = [(n["id"], n["title"], n.get("updated"), bool(n.get("strokes"))) for n in st.get("notes", [])
                if not q or q in (n["title"] + " " + n["text"]).lower()]
        if not self.changed(rows) and not force:
            return
        self._loading = True
        self.list.clear()
        for nid, title, upd, has_board in rows:
            when = datetime.fromtimestamp((upd or 0) / 1000).strftime("%d %b")
            it = QListWidgetItem(f"{title or 'Untitled'}{'  🖍' if has_board else ''}\n{when}")
            it.setData(Qt.ItemDataRole.UserRole, nid)
            self.list.addItem(it)
            if nid == self.cur_id:
                self.list.setCurrentItem(it)
        self._loading = False

    def refresh(self, st):
        if not st:
            return
        notes = st.get("notes", [])
        if self.cur_id is None and notes:
            self.cur_id = notes[0]["id"]; self.load(notes[0])
        elif self.cur_id and not any(n["id"] == self.cur_id for n in notes):
            self.cur_id = None; self.load(None)
        elif self.cur_id is None:
            self.load(None)
        self.fill_list()


# ====================================================================== sticky board
class StickyPage(Page):
    def __init__(self, dash):
        super().__init__(dash)
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(8)
        top = QHBoxLayout(); top.addWidget(h1("Sticky board")); top.addStretch(1)
        for name, c in STICKY_COLORS.items():
            b = QPushButton("+"); b.setToolTip(f"New {name.lower()} note"); b.setFixedSize(34, 30)
            b.setStyleSheet(f"QPushButton {{ background: {c}; color: #333; font-weight: bold; border-radius: 6px; border: 0; }}")
            b.clicked.connect(lambda _=False, col=c: self.board.add(col))
            top.addWidget(b)
        tidy = QPushButton("Tidy up"); tidy.clicked.connect(lambda: self.board.tidy(self.scroll.viewport().width()))
        top.addSpacing(8); top.addWidget(tidy)
        v.addLayout(top)
        v.addWidget(hint("Drag notes by their top bar, resize from the corner. Everything saves automatically. Ctrl+N adds a note."))
        self.board = StickyBoard(lambda items: self.save_list("stickies", items))
        self.scroll = QScrollArea(); self.scroll.setWidget(self.board); self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        v.addWidget(self.scroll, 1)
        self._loaded = False

    def refresh(self, st):
        if not st:
            return
        items = st.get("stickies", [])
        # Only rebuild when notes were added/removed elsewhere (e.g. import) — never while editing here.
        if not self._loaded or sorted(i["id"] for i in items) != sorted(self.board.ids()):
            self.board.load(items)
            self._loaded = True
