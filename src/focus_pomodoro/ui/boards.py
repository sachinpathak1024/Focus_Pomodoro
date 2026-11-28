"""Whiteboard (freehand drawing) and sticky-note board widgets."""
import math
import time
import uuid

from PyQt6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

PEN_COLORS = ["#1f1f1f", "#e5484d", "#2f80ed", "#27ae60", "#f2994a", "#9b51e0"]
STICKY_COLORS = {"Yellow": "#fff3a3", "Pink": "#ffc9de", "Green": "#c8f7c5", "Blue": "#c7e3ff",
                 "Purple": "#e2d4ff", "Orange": "#ffd8a8"}


# ======================================================================= whiteboard
class Whiteboard(QWidget):
    """White canvas with pen, highlighter and stroke eraser. Strokes: {"c", "w", "a", "p": [[x, y], ...]}."""
    changed = pyqtSignal()
    SIZE = QSize(2200, 1500)

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.SIZE)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)      # so its keyboard shortcuts work after a click
        self.strokes, self.undo_stack = [], []
        self.cur = None
        self.color, self.width_, self.tool = PEN_COLORS[0], 3, "pen"

    def set_strokes(self, strokes):
        self.strokes = [dict(s) for s in (strokes or [])]
        self.undo_stack = []
        self.update()

    # drawing
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        pt = e.position()
        if self.tool == "eraser":
            self.erase_at(pt)
            return
        w = self.width_ * (4 if self.tool == "highlighter" else 1)
        self.cur = {"c": self.color, "w": w, "a": 0.35 if self.tool == "highlighter" else 1.0,
                    "p": [[round(pt.x()), round(pt.y())]]}
        self.update()

    def mouseMoveEvent(self, e):
        pt = e.position()
        if self.tool == "eraser" and e.buttons() & Qt.MouseButton.LeftButton:
            self.erase_at(pt)
        elif self.cur:
            last = self.cur["p"][-1]
            if math.hypot(pt.x() - last[0], pt.y() - last[1]) >= 2:
                self.cur["p"].append([round(pt.x()), round(pt.y())])
                self.update()

    def mouseReleaseEvent(self, e):
        if self.cur:
            self.strokes.append(self.cur)
            self.undo_stack.append(("add", self.cur))
            self.cur = None
            self.update(); self.changed.emit()

    def erase_at(self, pt, r=10):
        keep = []
        for s in self.strokes:
            if any(math.hypot(x - pt.x(), y - pt.y()) <= r + s["w"] / 2 for x, y in s["p"]):
                self.undo_stack.append(("remove", s))
            else:
                keep.append(s)
        if len(keep) != len(self.strokes):
            self.strokes = keep
            self.update(); self.changed.emit()

    def undo(self):
        if not self.undo_stack:
            return
        kind, s = self.undo_stack.pop()
        if kind == "add" and s in self.strokes:
            self.strokes.remove(s)
        elif kind == "remove":
            self.strokes.append(s)
        self.update(); self.changed.emit()

    def clear(self):
        for s in self.strokes:
            self.undo_stack.append(("remove", s))
        self.strokes = []
        self.update(); self.changed.emit()

    @staticmethod
    def path_for(points):
        path = QPainterPath(QPointF(*points[0]))
        if len(points) == 1:
            path.lineTo(points[0][0] + 0.1, points[0][1])
        for i in range(1, len(points) - 1):   # smooth through midpoints
            mid = QPointF((points[i][0] + points[i + 1][0]) / 2, (points[i][1] + points[i + 1][1]) / 2)
            path.quadTo(QPointF(*points[i]), mid)
        if len(points) > 1:
            path.lineTo(QPointF(*points[-1]))
        return path

    def paint_strokes(self, p, strokes):
        for s in strokes:
            c = QColor(s["c"]); c.setAlphaF(s.get("a", 1.0))
            pen = QPen(c, s["w"]); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(self.path_for(s["p"]))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(e.rect(), QColor("white"))
        p.setPen(QColor("#e3e3ea"))
        r = e.rect()
        for x in range(r.left() - r.left() % 28, r.right() + 1, 28):
            for y in range(r.top() - r.top() % 28, r.bottom() + 1, 28):
                p.drawPoint(x, y)
        self.paint_strokes(p, self.strokes + ([self.cur] if self.cur else []))

    def to_pixmap(self):
        if not self.strokes:
            return None
        xs = [x for s in self.strokes for x, _ in s["p"]]; ys = [y for s in self.strokes for _, y in s["p"]]
        pad = 30
        box = QRectF(min(xs) - pad, min(ys) - pad, max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad)
        pm = QPixmap(int(box.width()), int(box.height())); pm.fill(QColor("white"))
        p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(-box.left(), -box.top()); self.paint_strokes(p, self.strokes); p.end()
        return pm


class WhiteboardEditor(QWidget):
    """Toolbar + scrollable whiteboard."""
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        bar = QHBoxLayout(); bar.setSpacing(4)
        self.board = Whiteboard()
        self.board.changed.connect(self.changed)

        tools = QButtonGroup(self); tools.setExclusive(True)
        self.tool_btns, self.size_btns = {}, {}
        for name, label, key in (("pen", "✏ Pen", "P"), ("highlighter", "🖍 Highlighter", "H"), ("eraser", "⌫ Eraser", "E")):
            b = QToolButton(); b.setText(label); b.setCheckable(True); b.setChecked(name == "pen")
            b.setToolTip(f"{label.split()[1]}  ({key})")
            b.clicked.connect(lambda _=False, n=name: setattr(self.board, "tool", n))
            tools.addButton(b); bar.addWidget(b); self.tool_btns[name] = b
        bar.addSpacing(8)
        colors = QButtonGroup(self); colors.setExclusive(True)
        for c in PEN_COLORS:
            b = QToolButton(); b.setCheckable(True); b.setChecked(c == PEN_COLORS[0]); b.setFixedSize(24, 24)
            b.setStyleSheet(f"QToolButton {{ background: {c}; border-radius: 12px; border: 2px solid #2c2c36; }}"
                            f"QToolButton:checked {{ border: 2px solid white; }}")
            b.clicked.connect(lambda _=False, col=c: setattr(self.board, "color", col))
            colors.addButton(b); bar.addWidget(b)
        bar.addSpacing(8)
        sizes = QButtonGroup(self); sizes.setExclusive(True)
        for w, label in ((2, "Thin"), (4, "Medium"), (8, "Thick")):
            b = QToolButton(); b.setText(label); b.setCheckable(True); b.setChecked(w == 2)
            b.setToolTip("Line width  ([ thinner, ] thicker)")
            b.clicked.connect(lambda _=False, ww=w: setattr(self.board, "width_", ww))
            sizes.addButton(b); bar.addWidget(b); self.size_btns[w] = b
        self.board.width_ = 2
        bar.addStretch(1)
        for label, fn, tip in (("↶ Undo", self.board.undo, "Undo (Ctrl+Z)"), ("Clear", self.confirm_clear, "Clear (undo brings it back)"),
                               ("Save as PNG…", self.export, "Export the drawing as an image")):
            b = QPushButton(label); b.clicked.connect(fn); b.setToolTip(tip); bar.addWidget(b)
        v.addLayout(bar)
        sa = QScrollArea(); sa.setWidget(self.board); sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setStyleSheet("QScrollArea { background: white; border-radius: 10px; }")
        v.addWidget(sa, 1)

    def keyPressEvent(self, e):
        """Shortcuts listed in ui/shortcuts.py (WHITEBOARD)."""
        k = e.text().lower()
        if e.matches(QKeySequence.StandardKey.Undo):
            self.board.undo()
        elif k in ("p", "h", "e") and not e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            name = {"p": "pen", "h": "highlighter", "e": "eraser"}[k]
            self.board.tool = name; self.tool_btns[name].setChecked(True)
        elif k in ("[", "]"):
            widths = sorted(self.size_btns)
            i = widths.index(self.board.width_) if self.board.width_ in widths else 0
            w = widths[max(0, min(len(widths) - 1, i + (1 if k == "]" else -1)))]
            self.board.width_ = w; self.size_btns[w].setChecked(True)
        else:
            super().keyPressEvent(e)

    def confirm_clear(self):
        if self.board.strokes:
            self.board.clear()   # undo can bring it back

    def export(self):
        pm = self.board.to_pixmap()
        if not pm:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save whiteboard", "whiteboard.png", "PNG image (*.png)")
        if path:
            pm.save(path, "PNG")


# ======================================================================= sticky board
class StickyNote(QFrame):
    def __init__(self, board, item):
        super().__init__(board)
        self.board, self.item = board, dict(item)
        self.setObjectName("sticky")
        self._drag = None
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        head = QFrame(); head.setObjectName("stickyHead"); head.setFixedHeight(24); head.setCursor(Qt.CursorShape.SizeAllCursor)
        hh = QHBoxLayout(head); hh.setContentsMargins(8, 0, 4, 0)
        hh.addStretch(1)
        color = QToolButton(); color.setText("🎨"); color.setToolTip("Colour"); color.setAutoRaise(True)
        color.clicked.connect(self.pick_color)
        close = QToolButton(); close.setText("✕"); close.setToolTip("Delete note"); close.setAutoRaise(True)
        close.clicked.connect(lambda: self.board.remove(self))
        hh.addWidget(color); hh.addWidget(close)
        self.head = head
        head.mousePressEvent = self.start_drag
        head.mouseMoveEvent = self.drag
        head.mouseReleaseEvent = self.end_drag
        self.text = QPlainTextEdit(self.item.get("text", ""))
        self.text.setPlaceholderText("Write something…")
        self.text.textChanged.connect(self.on_text)
        v.addWidget(head); v.addWidget(self.text, 1)
        grip = QSizeGrip(self); grip.setFixedSize(14, 14)
        gl = QHBoxLayout(); gl.setContentsMargins(0, 0, 2, 2); gl.addStretch(1); gl.addWidget(grip)
        v.addLayout(gl)
        self.apply_color()
        self.setGeometry(item.get("x", 40), item.get("y", 40), item.get("w", 200), item.get("h", 180))
        self.setMinimumSize(140, 110)

    def apply_color(self):
        c = self.item.get("color", "#fff3a3")
        dark = QColor(c).darker(112).name()
        self.setStyleSheet(f"""
            QFrame#sticky {{ background: {c}; border-radius: 6px; border: 1px solid {dark}; }}
            QFrame#stickyHead {{ background: {dark}; border-top-left-radius: 6px; border-top-right-radius: 6px; }}
            QPlainTextEdit {{ background: transparent; border: 0; color: #2b2b2b; font-size: 14px; padding: 6px; }}
            QToolButton {{ color: #444; border: 0; background: transparent; padding: 0 3px; }}
            QToolButton:hover {{ color: #000; }}""")

    def pick_color(self):
        m = QMenu(self)
        for name, c in STICKY_COLORS.items():
            m.addAction(f"●  {name}", lambda col=c: (self.item.__setitem__("color", col), self.apply_color(), self.board.save_soon()))
        m.exec(self.mapToGlobal(QPoint(self.width() - 40, 24)))

    def on_text(self):
        self.item["text"] = self.text.toPlainText()
        self.board.save_soon()

    def start_drag(self, e):
        self._drag = e.position().toPoint()
        self.raise_()

    def drag(self, e):
        if self._drag is not None:
            pos = self.mapToParent(e.position().toPoint() - self._drag)
            pos.setX(max(0, min(self.board.width() - self.width(), pos.x())))
            pos.setY(max(0, min(self.board.height() - self.height(), pos.y())))
            self.move(pos)

    def end_drag(self, e):
        self._drag = None
        self.board.save_soon()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.board.save_soon()

    def data(self):
        g = self.geometry()
        return {**self.item, "x": g.x(), "y": g.y(), "w": g.width(), "h": g.height()}


class StickyBoard(QWidget):
    """Cork-style board holding draggable sticky notes. `on_save(items)` is called (debounced) after edits."""
    SIZE = QSize(2400, 1600)

    def __init__(self, on_save):
        super().__init__()
        self.on_save = on_save
        self.setFixedSize(self.SIZE)
        self.notes = []
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.timeout.connect(self.save_now)

    def load(self, items):
        for n in self.notes:
            n.deleteLater()
        self.notes = [StickyNote(self, it) for it in items]
        for n in self.notes:
            n.show()

    def ids(self):
        return [n.item["id"] for n in self.notes]

    def add(self, color, x=None, y=None):
        k = len(self.notes)
        item = {"id": uuid.uuid4().hex[:12], "text": "", "color": color, "created": int(time.time() * 1000),
                "x": x if x is not None else 40 + (k % 6) * 30, "y": y if y is not None else 40 + (k % 6) * 30, "w": 210, "h": 190}
        n = StickyNote(self, item); n.show(); n.raise_(); n.text.setFocus()
        self.notes.append(n)
        self.save_now()
        return n

    def remove(self, note):
        self.notes.remove(note); note.deleteLater()
        self.save_now()

    def tidy(self, viewport_width):
        cols = max(1, (viewport_width - 30) // 230)
        for i, n in enumerate(self.notes):
            n.setGeometry(30 + (i % cols) * 230, 30 + (i // cols) * 220, 210, 200)
        self.save_now()

    def save_soon(self):
        self._t.start(500)

    def save_now(self):
        self._t.stop()
        self.on_save([n.data() for n in self.notes])

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(e.rect(), QColor("#24242c"))
        p.setPen(QColor("#34343f"))
        r = e.rect()
        for x in range(r.left() - r.left() % 24, r.right() + 1, 24):
            for y in range(r.top() - r.top() % 24, r.bottom() + 1, 24):
                p.drawPoint(x, y)
