"""Design tokens and the main window's stylesheet. ACCENT follows the current focus colour."""

C = {
    "bg": "#14141a",          # window background
    "surface": "#1d1d25",     # cards, rows, sidebar
    "surface2": "#26262f",    # hover, raised
    "border": "#2c2c37",
    "input": "#101015",
    "text": "#ececf1",
    "muted": "#9a9aa8",
    "faint": "#5f5f6e",
    "danger": "#ff7b7b",
    "warn": "#f2a93b",
}

QSS = """
QMainWindow, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget { background: {bg}; }
QWidget { color: {text}; font-size: 13px; }
QToolTip { background: {surface2}; color: {text}; border: 1px solid {border}; border-radius: 6px; padding: 5px 8px; }

/* sidebar */
QFrame#side { background: {surface}; border-right: 1px solid {border}; }
QLabel#brand { font-size: 15px; font-weight: bold; }
QLabel#version { color: {faint}; font-size: 11px; }
QListWidget#nav { background: transparent; border: 0; padding: 4px 8px; outline: 0; }
QListWidget#nav::item { padding: 8px 10px; margin: 1px 0; border-radius: 8px; color: {muted}; }
QListWidget#nav::item:selected { background: ACCENT; color: white; }
QListWidget#nav::item:hover:!selected { background: {surface2}; color: {text}; }
QFrame#mini { background: {bg}; border: 1px solid {border}; border-radius: 12px; }
QLabel#miniTime { font-size: 22px; font-weight: bold; }
QLabel#miniMode { font-size: 10px; font-weight: bold; letter-spacing: 1px; color: ACCENT; }

/* typography */
QLabel#h1 { font-size: 22px; font-weight: bold; }
QLabel#h2 { font-size: 11px; font-weight: bold; color: {muted}; letter-spacing: 1px; padding-top: 14px; }
QLabel#hint { color: {muted}; font-size: 12px; }
QLabel#big { font-size: 26px; font-weight: bold; }
QLabel#heroTime { font-size: 64px; font-weight: bold; }
QLabel#heroMode { font-size: 12px; font-weight: bold; letter-spacing: 2px; color: ACCENT; }
QLabel#kbd { font-family: monospace; color: white; background: {surface2}; border: 1px solid {border};
             border-bottom-width: 2px; border-radius: 6px; padding: 2px 8px; }

/* containers */
QFrame#row { background: {surface}; border: 1px solid {border}; border-radius: 10px; }
QFrame#card { background: {surface}; border: 1px solid {border}; border-radius: 12px; }
QFrame#hero { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {surface2}, stop:1 {surface});
              border: 1px solid {border}; border-radius: 16px; }

/* controls */
QPushButton { background: {surface2}; border: 1px solid {border}; border-radius: 8px; padding: 6px 12px; }
QPushButton:hover { background: #31313c; }
QPushButton:pressed { background: #3a3a46; }
QPushButton:focus { border-color: ACCENT; }
QPushButton:disabled { color: {faint}; }
QPushButton#primary { background: ACCENT; border-color: ACCENT; color: white; font-weight: bold; }
QPushButton#primary:hover { border-color: white; }
QPushButton#danger { color: {danger}; }
QPushButton#round { border-radius: 22px; min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px;
                    padding: 0; font-size: 16px; }
QPushButton#roundBig { background: ACCENT; border-color: ACCENT; color: white; border-radius: 30px; min-width: 60px;
                       max-width: 60px; min-height: 60px; max-height: 60px; padding: 0; font-size: 22px; }
QPushButton#seg { border-radius: 14px; padding: 4px 14px; color: {muted}; }
QPushButton#seg:checked { background: ACCENT; border-color: ACCENT; color: white; }
QSpinBox, QLineEdit, QComboBox, QDateEdit, QPlainTextEdit { background: {input}; border: 1px solid {border};
    border-radius: 7px; padding: 5px 8px; selection-background-color: ACCENT; }
QSpinBox:focus, QLineEdit:focus, QComboBox:focus, QDateEdit:focus { border-color: ACCENT; }
QComboBox QAbstractItemView { background: {surface}; border: 1px solid {border}; selection-background-color: ACCENT; }
QCheckBox { spacing: 9px; padding: 4px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #55556a; background: {input}; }
QCheckBox::indicator:checked { background: ACCENT; border-color: ACCENT; }
QCheckBox::indicator:focus { border-color: ACCENT; }
QSlider::groove:horizontal { height: 6px; border-radius: 3px; background: {border}; }
QSlider::sub-page:horizontal { border-radius: 3px; background: ACCENT; }
QSlider::handle:horizontal { width: 16px; margin: -5px 0; border-radius: 8px; background: white; }
QProgressBar { background: {border}; border: 0; border-radius: 4px; }
QProgressBar::chunk { background: ACCENT; border-radius: 4px; }
QToolButton { background: {surface2}; border: 1px solid {border}; border-radius: 7px; padding: 5px 10px; color: {text}; }
QToolButton:checked { background: ACCENT; border-color: ACCENT; color: white; }
QToolButton:hover:!checked { background: #31313c; }
QToolButton[autoRaise="true"] { background: transparent; border: 0; padding: 2px 5px; color: {muted}; }
QToolButton[autoRaise="true"]:hover { color: {text}; }

/* lists, tabs, menus */
QListWidget#tasks { background: transparent; border: 0; outline: 0; }
QListWidget#tasks::item { border: 0; padding: 0; margin: 0 0 6px 0; }
QListWidget#tasks::item:selected { background: transparent; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: {surface}; color: {muted}; padding: 7px 16px; border-top-left-radius: 8px;
               border-top-right-radius: 8px; margin-right: 3px; }
QTabBar::tab:selected { background: {surface2}; color: white; }
QSplitter::handle { background: transparent; }
QMenu { background: {surface}; border: 1px solid {border}; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 5px; }
QMenu::item:selected { background: ACCENT; color: white; }
QMenu::separator { height: 1px; background: {border}; margin: 4px 6px; }
QDialog, QMessageBox { background: {bg}; }
QStatusBar { background: {surface}; color: {muted}; border-top: 1px solid {border}; }

/* calendar */
QCalendarWidget QWidget#qt_calendar_navigationbar { background: {surface}; border-radius: 8px; padding: 4px; }
QCalendarWidget QToolButton { background: transparent; border: 0; font-weight: bold; font-size: 14px; color: {text}; }
QCalendarWidget QToolButton::menu-indicator { image: none; }
QCalendarWidget QAbstractItemView:enabled { background: {surface}; alternate-background-color: {surface}; color: {text};
    selection-background-color: ACCENT; selection-color: white; outline: 0; font-size: 14px; }
QCalendarWidget QAbstractItemView:disabled { color: #4a4a58; }
QCalendarWidget QSpinBox { background: {input}; }

/* scrollbars */
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #34343f; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #44444f; }
QScrollBar:horizontal { background: transparent; height: 10px; }
QScrollBar::handle:horizontal { background: #34343f; border-radius: 5px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
"""


def stylesheet(accent):
    out = QSS
    for k, v in C.items():
        out = out.replace("{" + k + "}", v)
    return out.replace("ACCENT", accent)
