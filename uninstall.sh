#!/usr/bin/env bash
# Music Mode for Linux: uninstaller. Keeps nothing except, if you want, your settings.
set -u
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}"

pkill -f "music-mode/app/musicmode.py" 2>/dev/null || true
rm -rf "$DATA/music-mode"
rm -f "$HOME/.local/bin/music-mode" "$DATA/applications/music-mode.desktop" \
      "$DATA/icons/hicolor/256x256/apps/music-mode.png" "$CONF/autostart/music-mode.desktop"
rm -rf "$CACHE/music-mode"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true

printf 'Also delete your Music Mode settings and Spotify link (%s)? [y/N] ' "$CONF/music-mode"
read -r answer || answer=""
case "$answer" in [yY]*) rm -rf "$CONF/music-mode"; echo "Settings deleted.";; *) echo "Settings kept.";; esac
echo "// Music Mode is uninstalled."
