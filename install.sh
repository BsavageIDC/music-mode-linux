#!/usr/bin/env bash
# Music Mode for Linux: installer. No root needed; everything goes in your home folder.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA/music-mode"
BIN="$HOME/.local/bin"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"

say()  { printf '\033[1;33m// %s\033[0m\n' "$*"; }
warn() { printf '\033[1;31m! %s\033[0m\n' "$*"; }

say "MUSIC_MODE // INSTALL"

# 1. Python 3.9 or newer, with venv
if ! command -v python3 >/dev/null 2>&1; then
    warn "Python 3 is missing. Install it first, for example:"
    echo "   Ubuntu/Debian/Mint:  sudo apt install python3 python3-venv"
    echo "   Fedora:              sudo dnf install python3"
    echo "   Arch:                sudo pacman -S python"
    exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
    warn "Music Mode needs Python 3.9 or newer (you have $(python3 --version))."
    exit 1
fi
if ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then
    warn "Python's venv module is missing. On Ubuntu/Debian/Mint run:  sudo apt install python3-venv"
    exit 1
fi

# 2. copy the app
say "Copying Music Mode to $DEST"
mkdir -p "$DEST"
rm -rf "$DEST/app"
cp -r "$HERE/app" "$DEST/app"

# 3. private Python environment with Qt (about 300 MB download the first time)
if [ ! -x "$DEST/venv/bin/python" ]; then
    say "Setting up Python packages (Qt for Python + mutagen). This takes a few minutes the first time..."
    python3 -m venv "$DEST/venv"
fi
"$DEST/venv/bin/python" -m pip install --quiet --upgrade pip
"$DEST/venv/bin/python" -m pip install --quiet --upgrade -r "$HERE/requirements.txt"

# 4. launcher, menu entry, icon
mkdir -p "$BIN" "$DATA/applications" "$DATA/icons/hicolor/256x256/apps"
cat > "$BIN/music-mode" <<LAUNCH
#!/bin/sh
exec "$DEST/venv/bin/python" "$DEST/app/musicmode.py" "\$@"
LAUNCH
chmod +x "$BIN/music-mode"
cp "$HERE/app/assets/icon.png" "$DATA/icons/hicolor/256x256/apps/music-mode.png"
sed "s|@BIN@|$BIN|g" "$HERE/music-mode.desktop" > "$DATA/applications/music-mode.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q "$DATA/icons/hicolor" >/dev/null 2>&1 || true

# 5. start when you log in (turn it off from the tray icon or corner button menu)
mkdir -p "$CONF/autostart"
cat > "$CONF/autostart/music-mode.desktop" <<AUTO
[Desktop Entry]
Type=Application
Name=Music Mode
Exec=$BIN/music-mode --background
Icon=music-mode
X-GNOME-Autostart-enabled=true
AUTO

# 6. optional helpers
missing=""
command -v playerctl >/dev/null 2>&1 || missing="$missing playerctl"
if ! command -v wpctl >/dev/null 2>&1 && ! command -v pactl >/dev/null 2>&1; then missing="$missing pulseaudio-utils"; fi
if [ -n "$missing" ]; then
    warn "Optional:$missing not found."
    echo "   playerctl shows what Spotify/your browser is playing and lets the play/pause/skip buttons control it."
    echo "   wpctl (PipeWire) or pactl (pulseaudio-utils) runs the volume slider."
    echo "   Ubuntu/Debian: sudo apt install$missing    Fedora: sudo dnf install$missing    Arch: sudo pacman -S$missing"
fi

say "Done. Starting Music Mode..."
case ":$PATH:" in *":$BIN:"*) ;; *) echo "   (Tip: $BIN is not on your PATH, but the app menu entry works anyway.)";; esac
nohup "$BIN/music-mode" --open >/dev/null 2>&1 &
