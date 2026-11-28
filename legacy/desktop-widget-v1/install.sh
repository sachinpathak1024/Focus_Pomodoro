#!/usr/bin/env bash
# Installs the Focus Pomodoro desktop widget for the current user (no sudo needed).
#   ./desktop/install.sh              install / update
#   ./desktop/install.sh --autostart  also start it when you log in
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
PROJECT="$(cd "$SRC/.." && pwd)"
APP="$HOME/.local/share/focus-pomodoro"
BIN="$HOME/.local/bin"
DESKTOP="$HOME/.local/share/applications/focus-pomodoro.desktop"
ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"

echo "→ Installing to $APP"
mkdir -p "$APP" "$BIN" "$ICON_DIR" "$(dirname "$DESKTOP")"
if [ ! -x "$APP/venv/bin/python" ]; then python3 -m venv "$APP/venv"; fi
"$APP/venv/bin/pip" install -q --upgrade PyQt6
cp "$SRC/pomodoro_widget.py" "$SRC/icon.png" "$APP/"

# Qt needs a few X11 helper libraries for always-on-top under GNOME/Wayland (via XWayland).
# If they're missing, fetch them into the app folder — no sudo required.
NEED="libxcb-cursor0:libxcb-cursor.so.0 libxkbcommon-x11-0:libxkbcommon-x11.so.0 libxcb-icccm4:libxcb-icccm.so.4
      libxcb-image0:libxcb-image.so.0 libxcb-keysyms1:libxcb-keysyms.so.1 libxcb-render-util0:libxcb-render-util.so.0
      libxcb-xkb1:libxcb-xkb.so.1"
MISSING=""
for pair in $NEED; do
  pkg="${pair%%:*}"; lib="${pair##*:}"
  ldconfig -p | grep -q "$lib" || [ -e "$APP/lib/$lib" ] || MISSING="$MISSING $pkg"
done
if [ -n "$MISSING" ]; then
  echo "→ Fetching X11 libraries:$MISSING"
  TMP="$(mktemp -d)"
  ( cd "$TMP" && apt download $MISSING >/dev/null 2>&1 ) || echo "  (could not download — run: sudo apt install$MISSING)"
  mkdir -p "$APP/lib"
  for deb in "$TMP"/*.deb; do [ -e "$deb" ] && dpkg-deb -x "$deb" "$TMP/x"; done
  [ -d "$TMP/x" ] && find "$TMP/x" -name "*.so*" -exec cp -P {} "$APP/lib/" \;
  rm -rf "$TMP"
fi
cp "$SRC/icon.png" "$ICON_DIR/focus-pomodoro.png"

cat > "$BIN/focus-pomodoro" <<LAUNCH
#!/usr/bin/env bash
# Start the Compose server if it isn't running, then open the widget.
URL="\${POMODORO_URL:-http://localhost:8080}"
if ! curl -fs "\$URL/api/health" >/dev/null 2>&1; then
  ( cd "$PROJECT" && { docker compose up -d >/dev/null 2>&1 || docker --context default compose up -d >/dev/null 2>&1; } ) || true
  for i in \$(seq 1 30); do curl -fs "\$URL/api/health" >/dev/null 2>&1 && break; sleep 0.5; done
fi
if [ "\${1:-}" = "--dashboard" ]; then exec xdg-open "\$URL"; fi
export LD_LIBRARY_PATH="$APP/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
exec "$APP/venv/bin/python" "$APP/pomodoro_widget.py" "\$@"
LAUNCH
chmod +x "$BIN/focus-pomodoro"

cat > "$DESKTOP" <<DESK
[Desktop Entry]
Type=Application
Name=Focus Pomodoro
GenericName=Pomodoro Timer
Comment=See-through, always-on-top Pomodoro timer
Exec=$BIN/focus-pomodoro
Icon=focus-pomodoro
Terminal=false
Categories=Utility;Office;
Keywords=pomodoro;timer;focus;productivity;
StartupWMClass=focus-pomodoro
Actions=dashboard;

[Desktop Action dashboard]
Name=Open dashboard (tasks, stats, settings)
Exec=$BIN/focus-pomodoro --dashboard
DESK
update-desktop-database "$(dirname "$DESKTOP")" >/dev/null 2>&1 || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

if [ "${1:-}" = "--autostart" ]; then
  mkdir -p "$HOME/.config/autostart" && cp "$DESKTOP" "$HOME/.config/autostart/"
  echo "→ Will start automatically when you log in"
fi

echo "✓ Installed. Open \"Focus Pomodoro\" from your app launcher, or run: focus-pomodoro"
