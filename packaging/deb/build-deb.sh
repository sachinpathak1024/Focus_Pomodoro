#!/usr/bin/env bash
# Builds dist/focus-pomodoro_<version>_amd64.deb: a self-contained desktop app with PyQt6 bundled.
#   ./packaging/deb/build-deb.sh            (or: make deb)
#   make install           (installs it without apt's "unsandboxed as root" notice)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="$ROOT/src/focus_pomodoro"
LINUX="$ROOT/packaging/linux"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/__init__.py")"
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
PKG="focus-pomodoro_${VERSION}_${ARCH}"
STAGE="$ROOT/build/deb/$PKG"
OPT="$STAGE/opt/focus-pomodoro"

rm -rf "$STAGE"
mkdir -p "$OPT" "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/usr/share/metainfo" \
         "$STAGE/usr/share/icons/hicolor/256x256/apps" "$STAGE/usr/share/doc/focus-pomodoro" "$ROOT/dist"

echo "→ Copying app $VERSION"
cp -r "$SRC" "$OPT/"
find "$OPT" -name "__pycache__" -prune -exec rm -rf {} +

echo "→ Bundling PyQt6 (abi3 wheels work with any Python ≥ 3.10)"
python3 -m pip install -q --no-compile --target "$OPT/pylib" "PyQt6>=6.5"
# Drop Qt modules the app never uses to keep the package small.
QT="$OPT/pylib/PyQt6/Qt6"
for m in Qml Quick Quick3D QuickWidgets QuickControls2 QuickTemplates2 QuickDialogs2 QuickLayouts QuickShapes QuickParticles \
         QuickTest QuickEffects QuickTimeline QuickVectorImage Multimedia MultimediaWidgets MultimediaQuick SpatialAudio Pdf PdfQuick PdfWidgets \
         3DCore 3DRender 3DInput 3DLogic 3DAnimation 3DExtras 3DQuick Bluetooth Nfc Positioning PositioningQuick Sensors SerialPort \
         RemoteObjects WebChannel WebSockets WebView Designer Help Charts DataVisualization Graphs Test Sql ShaderTools TextToSpeech \
         Svg SvgWidgets OpenGLWidgets LabsAnimation LabsFolderListModel LabsQmlModels LabsSettings LabsSharedImage LabsWavefrontMesh \
         QmlModels QmlWorkerScript QmlMeta QmlCore QmlLocalStorage QmlXmlListModel StateMachine StateMachineQml; do
  rm -f "$QT"/lib/libQt6"$m".so* "$OPT/pylib/PyQt6/Qt$m".*.so "$OPT/pylib/PyQt6/Qt$m".pyi 2>/dev/null || true
done
rm -rf "$QT/qml" "$QT/translations" "$QT/plugins/"{sqldrivers,multimedia,qmltooling,position,sensors,renderers,sceneparsers,geometryloaders,designer,texttospeech,canbus,webview} 2>/dev/null || true
rm -rf "$OPT/pylib/bin" "$OPT"/pylib/*.dist-info/RECORD

cat > "$STAGE/usr/bin/focus-pomodoro" <<'EOF'
#!/bin/sh
export PYTHONPATH="/opt/focus-pomodoro/pylib:/opt/focus-pomodoro${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
exec python3 -m focus_pomodoro "$@"
EOF
chmod 755 "$STAGE/usr/bin/focus-pomodoro"

cp "$SRC/ui/assets/icon.png" "$STAGE/usr/share/icons/hicolor/256x256/apps/focus-pomodoro.png"
cp "$LINUX/focus-pomodoro.desktop" "$STAGE/usr/share/applications/"
cp "$LINUX/focus-pomodoro.metainfo.xml" "$STAGE/usr/share/metainfo/"
cp "$ROOT/LICENSE" "$STAGE/usr/share/doc/focus-pomodoro/copyright"
cp "$ROOT/README.md" "$ROOT/CHANGELOG.md" "$STAGE/usr/share/doc/focus-pomodoro/"

SIZE_KB="$(du -sk "$STAGE" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: focus-pomodoro
Version: $VERSION
Architecture: $ARCH
Maintainer: Focus Pomodoro contributors <noreply@example.com>
Installed-Size: $SIZE_KB
Depends: python3 (>= 3.10), libxcb-cursor0, libxkbcommon-x11-0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1,
 libxcb-render-util0, libxcb-xkb1, libxcb-shape0, libxcb-randr0, libx11-6, libegl1, libfontconfig1, libdbus-1-3
Recommends: libnotify-bin, pulseaudio-utils | pipewire-bin
Section: utils
Priority: optional
Homepage: https://github.com/sachinpathak1024/Focus_Pomodoro
Description: Glassy floating Pomodoro timer with tasks, planner and notes
 A see-through, always-on-top, resizable Pomodoro timer for the desktop with
 adjustable transparency, a glass look, a circular shape and a click lock,
 plus a task tracker, weekly planner, calendar, skills tracker, notes with a
 whiteboard, a sticky board and statistics. Data stays on your computer in a
 local SQLite database.
EOF
cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
exit 0
EOF
cp "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"

echo "→ Building package"
dpkg-deb --root-owner-group -Zxz --build "$STAGE" "$ROOT/dist/$PKG.deb" >/dev/null
echo "✓ $(du -h "$ROOT/dist/$PKG.deb" | cut -f1)  dist/$PKG.deb"
echo "  Install:  make install      (or ./packaging/deb/install-deb.sh)"
