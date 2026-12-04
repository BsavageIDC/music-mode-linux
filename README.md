# // MUSIC_MODE for Linux

**A cyberpunk music screen for Linux.** Click one button in the corner of your desktop (or the tray icon) and your whole screen becomes a neon music hub. It brings Spotify, YouTube, YouTube Music and your own music files together in one place.

`SYS.AUDIO ▮ ONLINE` · `SRC: SPOTIFY + YOUTUBE + LOCAL` · no root needed · no account needed

![Music Mode for Linux: big neon clock, now-playing card, player bar, and the LOCAL music list](docs/screenshot.png)

**[⬇ Download the latest Music Mode for Linux](../../releases/latest)**

> **Status: early release (1.0).** This is a port of [Music Mode for Windows](https://github.com/BsavageIDC/music-mode). The screen, the LOCAL music player, the ad-free YouTube player and the Spotify parts were tested. The Linux-only parts were written for Linux but **not yet tested on a real Linux desktop**: the installer, now playing through MPRIS, the volume slider, the corner button, the tray icon and reading Linux browser history. If something doesn't work, please [open an issue](../../issues).

---

## Features

- **One-click music screen.** A small neon button sits in the top-right corner of your desktop, and there's a tray icon too. Click it (or hit `Esc`) to switch in and out.
- **Now playing.** A big glitchy clock, the current song, artist and cover art, a progress bar, play/pause/skip, and a system volume slider. It works with anything that plays music on Linux (Spotify, your browser, VLC, Rhythmbox and more) through MPRIS, or Music Mode itself.
- **Your own music (LOCAL tab).** Plays the MP3, M4A, FLAC, OGG, OPUS, WAV, AAC and WMA files in your Music and Downloads folders right inside Music Mode, with cover art, **Play all** and **Shuffle**.
- **YouTube and YouTube Music, ad-free.** Videos play in a built-in player with ads blocked. Your recent YouTube history (from Chrome, Chromium, Brave, Edge, Vivaldi, Opera or Firefox) shows up as a list, so your last songs are one click away.
- **Spotify.** Search, launch the app, and see the songs you played recently. Optionally link your account to browse **your playlists and Liked Songs** and start them from Music Mode.
- **Search bar.** `Enter` searches Spotify, `Shift+Enter` YouTube, and `Ctrl+Enter` YouTube Music.
- **Make it yours.** Uses your desktop wallpaper as the background (GNOME, KDE, Cinnamon, MATE, XFCE), or pick any picture.
- **Fits any screen.** On laptops, small screens or high display scaling, the whole layout shrinks evenly to fit.

## Install

1. Download **`music-mode-linux-1.0.0.tar.gz`** from the [Releases](../../releases/latest) page.
2. Open a terminal in your Downloads folder and run:
   ```bash
   tar xzf music-mode-linux-1.0.0.tar.gz
   cd music-mode-linux-1.0.0
   bash install.sh
   ```
3. Music Mode opens. It's also in your app menu as **Music Mode**, and it starts when you log in (turn that off from the tray icon menu).

The installer doesn't need root. It puts everything in your home folder (`~/.local/share/music-mode`) and downloads Qt for Python into its own private environment (about 300 MB the first time).

For the best experience, also install **playerctl** (now playing and play/pause/skip for other players). Most desktops already have `wpctl` or `pactl` for the volume slider:

```bash
sudo apt install playerctl        # Ubuntu, Debian, Mint, Pop!_OS
sudo dnf install playerctl        # Fedora
sudo pacman -S playerctl          # Arch, Manjaro
```

**To update**, run `install.sh` from the new version. **To uninstall**, run `bash uninstall.sh`.

## Using it

| Do this | To |
|---|---|
| Click the corner button or the tray icon | Open or close Music Mode |
| `Esc` or the **✕** | Go back to your desktop (music keeps playing) |
| **SPOTIFY / YOUTUBE / LOCAL** tabs | Switch the library list on the right |
| Refresh (circle arrow) | Reload the list, for example to pick up newly downloaded songs |
| Right-click the corner button, or the tray icon | Change background, turn start-at-login on or off, disconnect Spotify, quit |
| `music-mode --open` | Open it from a terminal or a keyboard shortcut |

**Wayland note:** Wayland doesn't let apps place their own windows, so on Wayland desktops the corner button is hidden. Use the tray icon, the app menu, or bind `music-mode --open` to a keyboard shortcut instead. On GNOME the tray icon needs the *AppIndicator* extension (Ubuntu has it built in).

### Link Spotify (optional, one time)

Spotify only lets apps read your playlists through a free developer key that you create yourself:

1. In Music Mode's Spotify list, click **DASHBOARD** and log in to *Spotify for Developers*.
2. Create an app with any name, tick **Web API**, and set the Redirect URI to `http://127.0.0.1:8888/callback`.
3. Copy the app's **Client ID**, paste it into Music Mode, click **CONNECT**, and approve.

Starting playback from Music Mode needs **Spotify Premium** (a Spotify rule). Free accounts can still browse and open songs in the Spotify app.

## Requirements

- A Linux desktop (x86-64 or ARM64) with **Python 3.9 or newer** and its `venv` module (on Ubuntu/Debian: `sudo apt install python3-venv`)
- An internet connection during install, for Qt for Python (PySide6) and mutagen from PyPI
- Optional: **playerctl**, and `wpctl` (PipeWire) or `pactl` (PulseAudio)

## How it works

Music Mode is a Python app (`app/musicmode.py`) with a Qt Quick screen (`app/qml`). You can read every line, and nothing is compiled or hidden.

- **Now playing** and the play/pause/skip buttons use MPRIS, the standard Linux media-player interface, through `playerctl`.
- The **YouTube player** is Qt WebEngine (Chromium). Ads are blocked by request filtering plus a small script that removes ad data from YouTube's pages.
- **YouTube history** is read from a temporary copy of your browser's history database, using Python's built-in SQLite. It never leaves your PC.
- **LOCAL** music plays through Qt Multimedia. Song titles, artists and cover art come from the files' tags (via mutagen).
- **Spotify login** uses PKCE, so no secret is stored. Your login token is saved only on your PC, in `~/.config/music-mode/settings.json`, readable only by you.
- Music Mode sends nothing anywhere except the requests it makes to Spotify and YouTube for you.

## Notes

- The YouTube ad blocker goes against YouTube's Terms of Service. Use it at your own risk.
- Your keyboard's media keys control Spotify and other players, but not songs played from the LOCAL tab. Use Music Mode's buttons for those.
- If something goes wrong, check `~/.config/music-mode/error.log`, or run `music-mode --open` in a terminal to see errors.
- Using Windows? Get [Music Mode for Windows](https://github.com/BsavageIDC/music-mode).
