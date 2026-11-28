"""Colour themes for the floating timer: key -> (name, background, text, focus, short break, long break)."""

THEMES = {
    "tomato":   ("Tomato",   "#1e1e24", "#ffffff", "#ff6347", "#3cc48c", "#4c9dff"),
    "midnight": ("Midnight", "#0b1020", "#e6e9ff", "#8b7bff", "#3fd0c9", "#ffb86b"),
    "ocean":    ("Ocean",    "#0e2a3b", "#e8f6ff", "#2ec5ff", "#6ee7b7", "#a78bfa"),
    "forest":   ("Forest",   "#13251a", "#eefbe9", "#8bd450", "#f6d55c", "#57c3b6"),
    "sunset":   ("Sunset",   "#2b1630", "#fff1e6", "#ff7a59", "#ffc65c", "#e86bb3"),
    "paper":    ("Paper",    "#fbf7ef", "#2b2b2b", "#e5533d", "#2f9e6b", "#3a6fd8"),
    "mono":     ("Mono",     "#000000", "#ffffff", "#ffffff", "#bdbdbd", "#8a8a8a"),
    "glass":    ("Glass",    "#ffffff", "#111111", "#ff4d6d", "#00a676", "#2b7fff"),
}


def theme_patch(key):
    """The settings change that applies theme `key`."""
    _, bg, text, f, s, lo = THEMES[key]
    patch = dict(theme=key, bg=bg, text=text, focusColor=f, shortColor=s, longColor=lo)
    if key == "glass":
        patch["opacity"] = 45
    return patch


PRESETS = [("Classic 25/5", (25, 5, 15, 4)), ("Deep 50/10", (50, 10, 20, 3)),
           ("Sprint 15/3", (15, 3, 10, 4)), ("Ultradian 90/20", (90, 20, 30, 2))]
