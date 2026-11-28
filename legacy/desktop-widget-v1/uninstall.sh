#!/usr/bin/env bash
set -eu
rm -rf "$HOME/.local/share/focus-pomodoro" "$HOME/.local/bin/focus-pomodoro" \
  "$HOME/.local/share/applications/focus-pomodoro.desktop" "$HOME/.config/autostart/focus-pomodoro.desktop" \
  "$HOME/.local/share/icons/hicolor/256x256/apps/focus-pomodoro.png"
echo "✓ Desktop widget removed (the Docker server and your data are untouched)."
