#!/usr/bin/env bash
# Installs a Focus Pomodoro .deb (default: the newest one in dist/) with apt.
#   ./packaging/deb/install-deb.sh [path/to/focus-pomodoro_X.Y.Z_amd64.deb]      (or: make install)
#
# apt downloads as the unprivileged "_apt" user, which can't read files inside your private home folder
# and then prints "Download is performed unsandboxed as root ...". Installing from a world-readable copy
# in a temporary folder avoids that notice. The copy is removed afterwards.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEB="${1:-$(ls -t "$ROOT"/dist/focus-pomodoro_*.deb 2>/dev/null | head -n1 || true)}"
if [ -z "$DEB" ] || [ ! -f "$DEB" ]; then
  echo "No .deb found. Build one first with:  make deb" >&2
  exit 1
fi

TMP="$(mktemp -d /tmp/focus-pomodoro-install.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT
chmod 755 "$TMP"
install -m 644 "$DEB" "$TMP/"

if pgrep -f "python3 -m focus_pomodoro" >/dev/null 2>&1; then
  echo "Note: Focus Pomodoro is running. Versions 3.0+ hand over to the new version when you open it again;"
  echo "      older versions must be quit first (tray icon → Quit)."
fi
echo "→ Installing $(basename "$DEB")"
sudo apt install -y "$TMP/$(basename "$DEB")"
