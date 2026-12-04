#!/usr/bin/env python3
"""Music Mode for Linux: a cyberpunk full-screen music hub.

Spotify, ad-free YouTube and YouTube Music, and your own music files, one click away.
Python 3 + Qt (PySide6). Now playing comes from playerctl (MPRIS); volume from wpctl or pactl.
"""
import base64
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from PySide6.QtWebEngineQuick import QtWebEngineQuick
from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Property, Qt, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QIcon, QImage, QPainter, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow  # noqa: F401 - lets Python see the screen as a QQuickWindow
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineQuick import QQuickWebEngineProfile
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon

try:
    import mutagen
except ImportError:  # titles then come from file names
    mutagen = None

VERSION = '1.0.0'
APP_DIR = Path(__file__).resolve().parent
HOME = Path.home()
CONF = Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config') / 'music-mode'
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or HOME / '.cache') / 'music-mode'
CONF.mkdir(parents=True, exist_ok=True)
(CACHE / 'art').mkdir(parents=True, exist_ok=True)
LOG = CONF / 'error.log'


def log(msg):
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(time.strftime('[%Y-%m-%dT%H:%M:%S] ') + str(msg) + '\n')
    except OSError:
        pass


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data, private=False):
    try:
        tmp = Path(str(path) + '.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        if private:
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError as e:
        log(f'save {path.name}: {e}')


def which(cmd):
    return shutil.which(cmd) is not None


def run(cmd, timeout=4):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def open_external(url):
    QDesktopServices.openUrl(QUrl(url))


def xdg_dir(name, fallback):
    if which('xdg-user-dir'):
        p = run(['xdg-user-dir', name]).strip()
        if p and p != str(HOME) and os.path.isdir(p):
            return p
    p = HOME / fallback
    return str(p) if p.is_dir() else None


class Bg(QObject):
    """Runs a function on a worker thread and hands its result back on the UI thread."""
    done = Signal(object, object, object)

    def __init__(self):
        super().__init__()
        self.done.connect(self._finish)

    def run(self, fn, cb=None):
        def work():
            try:
                res = (True, fn())
            except Exception as e:  # noqa: BLE001 - reported to the callback
                res = (False, e)
            self.done.emit(cb, res[0], res[1])
        threading.Thread(target=work, daemon=True).start()

    @Slot(object, object, object)
    def _finish(self, cb, ok, value):
        if cb:
            try:
                cb(ok, value)
            except Exception:  # noqa: BLE001
                log('callback: ' + traceback.format_exc())


BG = None  # created once Qt is up

# ------------------------------------------------------------------ YouTube player: ad blocking
AD_HOSTS = re.compile(r'(doubleclick\.net/|googlesyndication\.com/|googleadservices\.com/|youtube\.com/pagead/|'
                      r'youtube\.com/api/stats/ads|youtube\.com/get_midroll_info)')
AD_SCRIPT = r"""
(function () {
  if (window.__mmAds) return; window.__mmAds = true;
  var KEYS = ['adPlacements', 'adSlots', 'playerAds', 'adBreakHeartbeatParams'];
  function strip(o) {
    try {
      if (o && typeof o === 'object') {
        for (var i = 0; i < KEYS.length; i++) { if (KEYS[i] in o) delete o[KEYS[i]]; }
        if (o.playerResponse) strip(o.playerResponse);
        if (Array.isArray(o)) { for (var j = 0; j < o.length; j++) { if (o[j] && o[j].playerResponse) strip(o[j].playerResponse); } }
      }
    } catch (e) {}
    return o;
  }
  var jp = JSON.parse; JSON.parse = function () { return strip(jp.apply(this, arguments)); };
  var rj = Response.prototype.json; Response.prototype.json = function () { return rj.apply(this, arguments).then(strip); };
  var ipr;
  try { Object.defineProperty(window, 'ytInitialPlayerResponse', { configurable: true, get: function () { return ipr; }, set: function (v) { ipr = strip(v); } }); } catch (e) {}
  var css = '#player-ads,#masthead-ad,.ytp-ad-overlay-container,.ytp-ad-overlay-slot,.ytp-ad-module,.video-ads,' +
    'ytd-ad-slot-renderer,ytd-in-feed-ad-layout-renderer,ytd-promoted-sparkles-web-renderer,ytd-promoted-video-renderer,' +
    'ytd-display-ad-renderer,ytd-banner-promo-renderer,ytd-statement-banner-renderer,ytd-companion-slot-renderer,' +
    'ytd-rich-item-renderer:has(ytd-ad-slot-renderer),ytd-enforcement-message-view-model,tp-yt-paper-dialog:has(ytd-enforcement-message-view-model),' +
    'ytmusic-mealbar-promo-renderer,ytmusic-statement-banner-renderer,ytmusic-enforcement-message-view-model' +
    '{display:none!important}';
  var mutedByUs = false;
  setInterval(function () {
    if (!document.getElementById('mm-ads') && (document.head || document.documentElement)) {
      var s = document.createElement('style'); s.id = 'mm-ads'; s.textContent = css; (document.head || document.documentElement).appendChild(s);
    }
    var skip = document.querySelector('.ytp-ad-skip-button,.ytp-ad-skip-button-modern,.ytp-skip-ad-button,button[id^="skip-button"]');
    if (skip) skip.click();
    var p = document.getElementById('movie_player'); if (!p) return;
    var v = p.querySelector('video');
    var ad = p.classList.contains('ad-showing') || p.classList.contains('ad-interrupting');
    if (ad && v) {
      if (!mutedByUs) { mutedByUs = true; v.muted = true; }
      v.playbackRate = 16;
      if (isFinite(v.duration) && v.duration > 0) v.currentTime = v.duration;
    } else if (mutedByUs && v) { mutedByUs = false; v.muted = false; v.playbackRate = 1; }
    if (document.querySelector('ytd-enforcement-message-view-model') && v && v.paused && !ad) { v.play().catch(function () {}); }
  }, 500);
})();
"""
# on watch pages: stretch the video over the player and hide the rest of YouTube; keep music videos at a sane quality
PLAYER_SCRIPT = r"""
(function () {
  if (window.__mmPlayer) return; window.__mmPlayer = true;
  var css = 'html,body{overflow:hidden!important;background:#000!important}' +
    '#masthead-container,#secondary,#below,#chat,#guide,tp-yt-app-drawer,ytd-mini-guide-renderer{display:none!important}' +
    '#movie_player{position:fixed!important;left:0!important;top:0!important;width:100vw!important;height:100vh!important;z-index:2147483646!important;background:#000!important}' +
    '#movie_player video{width:100vw!important;height:100vh!important;left:0!important;top:0!important;object-fit:contain!important}';
  var ytm = location.hostname === 'music.youtube.com', lastHref = '';
  function apply() {
    var on = location.pathname.indexOf('/watch') === 0 || location.pathname.indexOf('/shorts/') === 0;
    if (location.href !== lastHref) { lastHref = location.href; window.__mmStarted = false; }
    var v = document.querySelector('#movie_player video, video');
    if (v && !v.__mmHooked) { v.__mmHooked = true; v.addEventListener('playing', function () { window.__mmStarted = true; }); }
    if (ytm) {
      var mp = document.getElementById('movie_player');
      if (mp && mp.getAvailableQualityLevels) {
        try {
          var lv = mp.getAvailableQualityLevels().filter(function (q) { return q !== 'auto' && ['highres', 'hd2880', 'hd2160', 'hd1440'].indexOf(q) < 0; });
          if (lv.length && mp.getPlaybackQuality() !== lv[0]) mp.setPlaybackQualityRange(lv[0], lv[0]);
        } catch (e) {}
      }
    } else {
      var s = document.getElementById('mm-css');
      if (on && !s) { s = document.createElement('style'); s.id = 'mm-css'; s.textContent = css; (document.head || document.documentElement).appendChild(s); window.dispatchEvent(new Event('resize')); }
      if (!on && s) { s.remove(); }
    }
    if (on && v && v.paused && !window.__mmStarted && v.readyState > 1) { v.play().catch(function () {}); }
  }
  document.addEventListener('DOMContentLoaded', apply);
  window.addEventListener('yt-navigate-finish', function () { window.__mmStarted = false; apply(); });
  setInterval(apply, 1000);
})();
"""


class AdBlock(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        if AD_HOSTS.search(info.requestUrl().toString()):
            info.block(True)


# ------------------------------------------------------------------ now playing (MPRIS through playerctl)
SEP = '<|>'
PCTL_FMT = SEP.join(['{{playerName}}', '{{status}}', '{{title}}', '{{artist}}', '{{mpris:artUrl}}',
                     '{{mpris:length}}', '{{position}}', '{{xesam:url}}'])
BROWSERS = re.compile(r'chrom|firefox|brave|edge|opera|vivaldi|librewolf|qtwebengine|plasma-browser', re.I)


class Mpris(QObject):
    """Polls playerctl without blocking the UI. Every player that speaks MPRIS shows up."""
    updated = Signal()

    def __init__(self):
        super().__init__()
        self.ok = which('playerctl')
        self.players = []
        self.at = time.monotonic()
        self.proc = None

    def poll(self):
        if not self.ok or (self.proc and self.proc.state() != QProcess.NotRunning):
            return
        self.proc = QProcess(self)
        self.proc.finished.connect(self._done)
        self.proc.start('playerctl', ['-a', 'metadata', '--format', PCTL_FMT])

    def _done(self, *_):
        out = bytes(self.proc.readAllStandardOutput()).decode('utf-8', 'replace')
        players = []
        for line in out.splitlines():
            f = line.split(SEP)
            if len(f) != 8 or not f[0]:
                continue
            def num(s):
                try:
                    return int(float(s))
                except ValueError:
                    return 0
            players.append({'name': f[0], 'status': f[1], 'title': f[2], 'artist': f[3], 'art': f[4],
                            'length': num(f[5]) / 1e6, 'pos': num(f[6]) / 1e6, 'url': f[7]})
        self.players = players
        self.at = time.monotonic()
        self.updated.emit()

    def best(self):
        ps = [p for p in self.players if p['title']]
        for p in ps:
            if p['status'] == 'Playing':
                return p
        return ps[0] if ps else None

    def command(self, player, cmd):
        if self.ok and player:
            QProcess.startDetached('playerctl', ['-p', player, cmd])
            QTimer.singleShot(300, self.poll)


# ------------------------------------------------------------------ system volume
class Volume(QObject):
    updated = Signal()

    def __init__(self):
        super().__init__()
        self.tool = 'wpctl' if which('wpctl') else ('pactl' if which('pactl') else None)
        self.level, self.muted, self.busy = 0.5, False, False

    def refresh(self):
        if not self.tool or self.busy:
            return
        self.busy = True
        BG.run(self._read, self._got)

    def _read(self):
        if self.tool == 'wpctl':
            out = run(['wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@'])
            m = re.search(r'([\d.]+)', out)
            return (float(m.group(1)) if m else None, 'MUTED' in out)
        out = run(['pactl', 'get-sink-volume', '@DEFAULT_SINK@'])
        m = re.search(r'(\d+)%', out)
        mute = 'yes' in run(['pactl', 'get-sink-mute', '@DEFAULT_SINK@'])
        return (int(m.group(1)) / 100 if m else None, mute)

    def _got(self, ok, val):
        self.busy = False
        if ok and val[0] is not None:
            self.level, self.muted = min(1.0, val[0]), val[1]
            self.updated.emit()

    def set(self, level):
        level = max(0.0, min(1.0, level))
        self.level = level
        if self.tool == 'wpctl':
            QProcess.startDetached('wpctl', ['set-volume', '@DEFAULT_AUDIO_SINK@', f'{level:.2f}'])
        elif self.tool == 'pactl':
            QProcess.startDetached('pactl', ['set-sink-volume', '@DEFAULT_SINK@', f'{int(level * 100)}%'])
        self.updated.emit()

    def toggle_mute(self):
        if self.tool == 'wpctl':
            QProcess.startDetached('wpctl', ['set-mute', '@DEFAULT_AUDIO_SINK@', 'toggle'])
        elif self.tool == 'pactl':
            QProcess.startDetached('pactl', ['set-sink-mute', '@DEFAULT_SINK@', 'toggle'])
        self.muted = not self.muted
        self.updated.emit()


# ------------------------------------------------------------------ my music (audio files on this PC)
AUDIO_EXTS = {'.mp3', '.m4a', '.flac', '.wav', '.ogg', '.opus', '.aac', '.wma'}


def music_folders():
    out = []
    for name, fb in (('MUSIC', 'Music'), ('DOWNLOAD', 'Downloads')):
        p = xdg_dir(name, fb)
        if p and p not in out:
            out.append(p)
    return out


def find_music(roots, max_depth=4):
    """Breadth-first walk; skips hidden folders, node_modules and links. Fast even in huge Downloads folders."""
    found, queue = [], [(r, 0) for r in roots]
    while queue:
        d, depth = queue.pop(0)
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_file(follow_symlinks=False):
                            if os.path.splitext(e.name)[1].lower() in AUDIO_EXTS:
                                found.append(e.path)
                        elif depth < max_depth and e.is_dir(follow_symlinks=False) \
                                and not e.name.startswith('.') and e.name != 'node_modules':
                            queue.append((e.path, depth + 1))
                    except OSError:
                        pass
        except OSError:
            pass
    return found


def read_tags(path):
    title, artist, length = '', '', 0
    if mutagen:
        try:
            f = mutagen.File(path, easy=True)
            if f is not None:
                title = (f.get('title') or [''])[0]
                artist = ', '.join(f.get('artist') or [])
                length = int(getattr(f.info, 'length', 0) or 0)
        except Exception:  # noqa: BLE001 - broken tags just mean "use the file name"
            pass
    return (title or os.path.splitext(os.path.basename(path))[0]).strip(), artist.strip(), length


def cover_art(path):
    """Saves a song's embedded cover once and returns its file URL ('' if it has none)."""
    key = hashlib.sha1(f'{path}|{os.path.getmtime(path)}'.encode()).hexdigest()
    for ext in ('.jpg', '.png', '.none'):
        p = CACHE / 'art' / (key + ext)
        if p.exists():
            return '' if ext == '.none' else QUrl.fromLocalFile(str(p)).toString()
    data, ext = None, '.jpg'
    if mutagen:
        try:
            f = mutagen.File(path)
            tags = getattr(f, 'tags', None)
            if tags is not None:
                if 'covr' in tags and tags['covr']:  # MP4 / M4A
                    data = bytes(tags['covr'][0])
                    ext = '.png' if data[:4] == b'\x89PNG' else '.jpg'
                else:
                    for k in getattr(tags, 'keys', lambda: [])():
                        if str(k).startswith('APIC'):  # MP3 (ID3)
                            pic = tags[k]
                            data, ext = pic.data, ('.png' if 'png' in pic.mime else '.jpg')
                            break
            if data is None and getattr(f, 'pictures', None):  # FLAC
                data = f.pictures[0].data
                ext = '.png' if 'png' in f.pictures[0].mime else '.jpg'
        except Exception:  # noqa: BLE001
            data = None
    p = CACHE / 'art' / (key + (ext if data else '.none'))
    try:
        p.write_bytes(data or b'')
    except OSError:
        return ''
    return QUrl.fromLocalFile(str(p)).toString() if data else ''


# ------------------------------------------------------------------ YouTube watch history (read on this PC only)
YT_WHERE = ("(url LIKE 'https://www.youtube.com/watch%' OR url LIKE 'https://m.youtube.com/watch%' OR "
            "url LIKE 'https://music.youtube.com/watch%' OR url LIKE 'https://www.youtube.com/shorts/%' OR "
            "url LIKE 'https://youtu.be/%')")


def history_sources():
    cfg = Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config')
    chromium = [('CHROME', cfg / 'google-chrome'), ('CHROMIUM', cfg / 'chromium'), ('BRAVE', cfg / 'BraveSoftware/Brave-Browser'),
                ('EDGE', cfg / 'microsoft-edge'), ('VIVALDI', cfg / 'vivaldi'), ('OPERA', cfg / 'opera'),
                ('CHROMIUM', HOME / 'snap/chromium/common/chromium'),
                ('CHROME', HOME / '.var/app/com.google.Chrome/config/google-chrome'),
                ('BRAVE', HOME / '.var/app/com.brave.Browser/config/BraveSoftware/Brave-Browser')]
    out = []
    for name, root in chromium:
        if root.is_dir():
            for prof in [root / 'Default'] + sorted(root.glob('Profile *')):
                if (prof / 'History').is_file():
                    out.append((name, prof / 'History', 'chromium'))
    for root in (HOME / '.mozilla/firefox', HOME / 'snap/firefox/common/.mozilla/firefox',
                 HOME / '.var/app/org.mozilla.firefox/.mozilla/firefox', HOME / '.librewolf'):
        if root.is_dir():
            for prof in root.iterdir():
                if (prof / 'places.sqlite').is_file():
                    out.append(('FIREFOX', prof / 'places.sqlite', 'firefox'))
    return out


def youtube_history():
    seen = {}
    with tempfile.TemporaryDirectory(prefix='music-mode-') as tmp:
        for i, (browser, db, kind) in enumerate(history_sources()):
            copy = os.path.join(tmp, f'h{i}.sqlite')
            try:
                shutil.copyfile(db, copy)
                for ext in ('-wal', '-journal'):
                    if os.path.exists(str(db) + ext):
                        shutil.copyfile(str(db) + ext, copy + ext)
                con = sqlite3.connect(f'file:{copy}?mode=ro', uri=True)
                if kind == 'chromium':
                    rows = con.execute(f'SELECT url, title, last_visit_time FROM urls WHERE {YT_WHERE} '
                                       'ORDER BY last_visit_time DESC LIMIT 200').fetchall()
                else:
                    rows = con.execute(f'SELECT url, title, last_visit_date FROM moz_places WHERE {YT_WHERE} '
                                       'AND last_visit_date IS NOT NULL ORDER BY last_visit_date DESC LIMIT 200').fetchall()
                con.close()
            except (OSError, sqlite3.Error) as e:
                log(f'history {browser}: {e}')
                continue
            for url, title, t in rows:
                m = re.search(r'(?:[?&]v=|/shorts/|youtu\.be/)([\w-]{11})', url or '')
                if not m:
                    continue
                t = int(t or 0)
                when = (t / 1e6 - 11644473600) if kind == 'chromium' else t / 1e6
                title = re.sub(r'\s*-\s*YouTube( Music)?$', '', re.sub(r'^\(\d+\)\s*', '', title or '')) or 'YouTube video'
                vid = m.group(1)
                if vid not in seen or seen[vid]['when'] < when:
                    seen[vid] = {'id': vid, 'title': title, 'url': url, 'when': when, 'browser': browser}
    return sorted(seen.values(), key=lambda v: -v['when'])[:50]


def ago(ts):
    d = time.time() - ts
    if d < 60:
        return 'JUST NOW'
    if d < 3600:
        return f'{int(d // 60)}M AGO'
    if d < 86400:
        return f'{int(d // 3600)}H AGO'
    if d < 30 * 86400:
        return f'{int(d // 86400)}D AGO'
    return time.strftime('%d.%b.%Y', time.localtime(ts)).upper()


def fmt_time(sec):
    sec = max(0, int(sec))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f'{h}:{m:02}:{s:02}' if h else f'{m}:{s:02}'


# ------------------------------------------------------------------ Spotify account (PKCE: no secret is stored)
REDIRECT = 'http://127.0.0.1:8888/callback'
SCOPES = 'playlist-read-private playlist-read-collaborative user-read-recently-played user-library-read user-modify-playback-state user-read-playback-state'
LIKED_IMG = 'https://misc.scdn.co/liked-songs/liked-songs-300.png'
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'


class SpotifyError(Exception):
    def __init__(self, msg, code=0):
        super().__init__(msg)
        self.code = code


class Spotify:
    def __init__(self, settings, save):
        self.s, self.save = settings, save
        self.token, self.exp = None, 0
        self.lock = threading.Lock()

    def linked(self):
        return bool(self.s.get('spotifyRefresh') and self.s.get('spotifyClientId'))

    def scope(self, name):
        return name in (self.s.get('spotifyScope') or '')

    def _post_token(self, body):
        req = urllib.request.Request('https://accounts.spotify.com/api/token', data=urllib.parse.urlencode(body).encode(),
                                     headers={'Content-Type': 'application/x-www-form-urlencoded'})
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise SpotifyError(self._err(e), e.code) from None
        self.token, self.exp = data['access_token'], time.time() + int(data.get('expires_in', 3600)) - 60
        if data.get('refresh_token'):
            self.s['spotifyRefresh'] = data['refresh_token']
        if data.get('scope'):
            self.s['spotifyScope'] = data['scope']
        self.save()

    def get_token(self):
        with self.lock:
            if self.token and time.time() < self.exp:
                return self.token
            if not self.linked():
                raise SpotifyError('Spotify is not linked.')
            self._post_token({'grant_type': 'refresh_token', 'refresh_token': self.s['spotifyRefresh'],
                              'client_id': self.s['spotifyClientId']})
            return self.token

    @staticmethod
    def _err(e):
        try:
            j = json.loads(e.read())
            err = j.get('error')
            if isinstance(err, dict):
                return err.get('message', '') + (f" [{err['reason']}]" if err.get('reason') else '')
            return j.get('error_description') or str(err)
        except Exception:  # noqa: BLE001
            return f'HTTP {e.code}'

    def api(self, method, path, body=None):
        url = path if path.startswith('http') else 'https://api.spotify.com/v1' + path
        data = json.dumps(body).encode() if body is not None else (b'' if method != 'GET' else None)
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={'Authorization': 'Bearer ' + self.get_token(), 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raise SpotifyError(self._err(e), e.code) from None

    def playlist_tracks(self, uri):
        if uri == 'liked':
            out, page = [], self.api('GET', '/me/tracks?limit=50')
            total = page.get('total')
            while page:
                out += [it['track'] for it in page.get('items') or [] if it and it.get('track') and it['track'].get('uri')
                        and not it['track'].get('is_local')]
                page = self.api('GET', page['next']) if page.get('next') and len(out) < 500 else None
            return out, total, False
        pid = uri.split(':')[-1]
        try:
            try:
                page = self.api('GET', f'/playlists/{pid}/items?limit=100')
            except SpotifyError:
                page = self.api('GET', f'/playlists/{pid}/tracks?limit=100')
        except SpotifyError as e:
            if e.code != 403:
                raise
            return self.embed_tracks(pid), None, True  # playlists by other people: Spotify's public embed page
        out = []
        while page:
            for it in page.get('items') or []:
                t = (it or {}).get('track') or (it or {}).get('item')
                if t and t.get('uri') and not t.get('is_local'):
                    out.append(t)
            page = self.api('GET', page['next']) if page.get('next') and len(out) < 300 else None
        return out, None, False

    @staticmethod
    def embed_tracks(pid):
        req = urllib.request.Request(f'https://open.spotify.com/embed/playlist/{pid}', headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=12) as r:
            page = r.read().decode('utf-8', 'replace')
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
        if not m:
            raise SpotifyError('Spotify embed page changed; song list unavailable.')
        rows = json.loads(m.group(1))['props']['pageProps']['state']['data']['entity'].get('trackList') or []
        return [{'name': r.get('title'), 'uri': r.get('uri'), 'duration_ms': r.get('duration') or 0,
                 'artists': [{'name': a} for a in (r.get('subtitle') or '').split(', ') if a], 'album': None}
                for r in rows if r and str(r.get('uri', '')).startswith('spotify:track:')]

    def device(self):
        devs = [d for d in (self.api('GET', '/me/player/devices') or {}).get('devices') or [] if not d.get('is_restricted')]
        for want in (lambda d: d.get('is_active'), lambda d: d.get('type') == 'Computer', lambda d: True):
            for d in devs:
                if want(d):
                    return d
        return None


def b64url(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')


class AuthHandler(BaseHTTPRequestHandler):
    server_version = 'MusicMode'

    def log_message(self, *args):
        pass

    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        ok = self.path.startswith('/callback') and q.get('state', [''])[0] == self.server.state and 'code' in q
        title, msg = (('SPOTIFY LINKED', 'You can close this tab and go back to Music Mode.') if ok else
                      ('LINK FAILED', 'Spotify did not link. Go back to Music Mode and press CONNECT to try again.'))
        page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Music Mode</title></head>"
                f"<body style='background:#050508;color:#FCEE0A;font-family:monospace;padding:48px'>"
                f"<h2>// {title}</h2><p style='color:#00F0FF'>{msg}</p></body></html>").encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(page)))
        self.end_headers()
        self.wfile.write(page)
        if self.path.startswith('/callback'):
            self.server.result = (q.get('code', [None])[0] if ok else None, q.get('error', [''])[0])


# ------------------------------------------------------------------ the app
class Backend(QObject):
    nowChanged = Signal()
    libChanged = Signal()
    volumeChanged = Signal()
    wallChanged = Signal()
    ytRequested = Signal(str)
    ytClosed = Signal()
    shownChanged = Signal()
    setupStatusChanged = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.settings = {'wallpaper': '', 'spotifyClientId': '', 'spotifyRefresh': '', 'spotifyScope': ''}
        self.settings.update(load_json(CONF / 'settings.json', {}))
        self.recent = load_json(CONF / 'recent.json', [])
        self.sp = Spotify(self.settings, self.save_settings)
        self.mpris = Mpris()
        self.mpris.updated.connect(self.update_now)
        self.vol = Volume()
        self.vol.updated.connect(self.volumeChanged)
        self.window = None
        self._shown = False
        self._now = {}
        self._lib = {'tab': 'spotify', 'items': [], 'status': '', 'setup': False}
        self._setup_status = ''
        self.lib_view = None
        self.pl_info = {}
        self.pl_cache = {}
        self.sp_cache, self.sp_cache_at = None, 0
        self.yt_cache, self.yt_cache_at = None, 0
        self.yt_url = ''
        # local music
        self.local_tags = {e['p']: e for e in load_json(CONF / 'localmusic.json', []) if isinstance(e, dict) and 'p' in e}
        self.local_songs, self.local_scan_at, self.local_scanning = None, 0, False
        self.local_shown, self.queue, self.qi = [], [], -1
        self.local_on = self.local_playing = self.showing_local = False
        self.local_fails = 0
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(1.0)
        self.player.setAudioOutput(self.audio)
        self.player.mediaStatusChanged.connect(self._media_status)
        self.player.errorOccurred.connect(self._media_error)
        self.auth = None
        self.ticks = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    # ---------------------------------------------------------------- properties for the screen
    def _get_now(self):
        return self._now
    now = Property('QVariantMap', _get_now, notify=nowChanged)

    def _get_lib(self):
        return self._lib
    lib = Property('QVariantMap', _get_lib, notify=libChanged)

    def _get_vol(self):
        return {'ok': bool(self.vol.tool), 'level': self.vol.level, 'muted': self.vol.muted}
    volume = Property('QVariantMap', _get_vol, notify=volumeChanged)

    def _get_wall(self):
        w = self.settings.get('wallpaper') or default_wallpaper()
        return QUrl.fromLocalFile(w).toString() if w and os.path.exists(w) else ''
    wallpaper = Property(str, _get_wall, notify=wallChanged)

    def _get_shown(self):
        return self._shown
    shown = Property(bool, _get_shown, notify=shownChanged)

    def _get_setup_status(self):
        return self._setup_status
    setupStatus = Property(str, _get_setup_status, notify=setupStatusChanged)

    def _get_client_id(self):
        return self.settings.get('spotifyClientId') or ''
    clientId = Property(str, _get_client_id, constant=True)

    def _get_version(self):
        return VERSION
    version = Property(str, _get_version, constant=True)

    def save_settings(self):
        save_json(CONF / 'settings.json', self.settings, private=True)

    def set_lib(self, items=None, status=None, setup=None):
        if items is not None:
            self._lib['items'] = items
        if status is not None:
            self._lib['status'] = status
        if setup is not None:
            self._lib['setup'] = setup
        self._lib = dict(self._lib)
        self.libChanged.emit()

    def set_setup_status(self, t):
        self._setup_status = t
        self.setupStatusChanged.emit()

    # ---------------------------------------------------------------- show / hide
    @Slot()
    def show(self):
        if not self.window:
            return
        self._shown = True
        self.shownChanged.emit()
        self.wallChanged.emit()
        if TEST_SIZE:
            self.window.show()
        else:
            self.window.showFullScreen()
        self.window.raise_()
        self.window.requestActivate()
        self.mpris.poll()
        self.vol.refresh()
        self.update_now()
        self.open_lib(self._lib['tab'])

    @Slot()
    def hide(self):
        self._shown = False
        self.shownChanged.emit()
        if self.window:
            self.window.hide()

    @Slot()
    def toggle(self):
        self.hide() if self._shown else self.show()

    def tick(self):
        self.ticks += 1
        if self._shown:
            if self.ticks % 2 == 0:
                self.mpris.poll()
            if self.ticks % 3 == 0:
                self.vol.refresh()
            self.update_now(light=True)
        elif self.ticks % 10 == 0 and not self.sp.linked():
            self.mpris.poll()  # keeps "recently played" for Spotify going while hidden

    # ---------------------------------------------------------------- now playing
    def update_now(self, light=False):
        best = self.mpris.best()
        other_playing = bool(best and best['status'] == 'Playing')
        if best and other_playing and 'spotify' in best['name'].lower():
            self.add_recent(best['title'], best['artist'])
        if self.local_on and (self.local_playing or not other_playing):
            self.showing_local = True
            s = self.queue[self.qi]
            dur = self.player.duration() / 1000 or s['length']
            now = {'title': s['title'], 'artist': s['artist'], 'art': s.get('art', ''), 'source': 'LOCAL',
                   'playing': self.local_playing, 'pos': self.player.position() / 1000, 'len': dur}
        elif best:
            self.showing_local = False
            pos = best['pos'] + ((time.monotonic() - self.mpris.at) if best['status'] == 'Playing' else 0)
            name = best['name'].lower()
            src = 'SPOTIFY' if 'spotify' in name else ('YOUTUBE' if 'youtu' in (best['url'] + best['art']).lower()
                                                       or BROWSERS.search(name) else 'MEDIA')
            now = {'title': best['title'], 'artist': best['artist'], 'art': best['art'], 'source': src,
                   'playing': best['status'] == 'Playing', 'pos': min(pos, best['length'] or pos), 'len': best['length'],
                   'player': best['name']}
        else:
            self.showing_local = False
            now = {'title': '', 'artist': '', 'art': '', 'source': '', 'playing': False, 'pos': 0, 'len': 0}
        now['time'] = f"{fmt_time(now['pos'])} / {fmt_time(now['len'])}" if now['len'] > 1 else ''
        now['frac'] = (now['pos'] / now['len']) if now['len'] > 1 else 0
        now['controls'] = bool(self.mpris.ok or self.local_on)
        if now != self._now:
            self._now = now
            self.nowChanged.emit()

    @Slot(str)
    def media(self, cmd):
        if self.showing_local and self.local_on:
            if cmd == 'toggle':
                if self.local_playing:
                    self.player.pause()
                else:
                    self.player.play()
                self.local_playing = not self.local_playing
            elif cmd == 'next':
                self.step_local(1)
            elif cmd == 'prev':
                if self.player.position() > 3000:
                    self.player.setPosition(0)
                else:
                    self.step_local(-1)
            self.update_now()
            return
        best = self.mpris.best()
        if best:
            self.mpris.command(best['name'], {'toggle': 'play-pause', 'next': 'next', 'prev': 'previous'}[cmd])

    @Slot(float)
    def setVolume(self, v):
        self.vol.set(v)

    @Slot()
    def toggleMute(self):
        self.vol.toggle_mute()

    def add_recent(self, title, artist):
        if not title or (self.recent and self.recent[0].get('title') == title and self.recent[0].get('artist') == artist):
            return
        self.recent.insert(0, {'title': title, 'artist': artist, 'at': time.time()})
        del self.recent[50:]
        save_json(CONF / 'recent.json', self.recent)
        if self._shown and self._lib['tab'] == 'spotify' and not self.sp.linked():
            self.open_lib('spotify')

    # ---------------------------------------------------------------- local player
    def start_local(self, songs, index):
        if not songs:
            return
        best = self.mpris.best()
        if best and best['status'] == 'Playing':
            QProcess.startDetached('playerctl', ['-p', best['name'], 'pause'])
        self.queue, self.qi = list(songs), max(0, min(index, len(songs) - 1))
        self.set_lib(status='')
        self.open_local_track()

    def open_local_track(self):
        s = self.queue[self.qi]
        self.player.setSource(QUrl.fromLocalFile(s['path']))
        self.player.play()
        self.local_on = self.local_playing = True
        if 'art' not in s:
            path = s['path']
            BG.run(lambda: cover_art(path), lambda ok, url: self._art_ready(path, url if ok else ''))
        self.update_now()

    def _art_ready(self, path, url):
        for s in self.queue:
            if s['path'] == path:
                s['art'] = url
        self.update_now()

    def step_local(self, d):
        if not self.local_on:
            return
        n = self.qi + d
        if n >= len(self.queue):
            self.stop_local()
            return
        self.qi = max(0, n)
        self.open_local_track()

    def stop_local(self):
        self.player.stop()
        self.local_on = self.local_playing = False
        self.update_now()

    def pause_local(self):
        if self.local_on and self.local_playing:
            self.player.pause()
            self.local_playing = False
            self.update_now()

    def _media_status(self, st):
        if st == QMediaPlayer.EndOfMedia:
            self.step_local(1)
        elif st == QMediaPlayer.LoadedMedia:
            self.local_fails = 0

    def _media_error(self, err, msg=''):
        if err == QMediaPlayer.NoError or not self.local_on:
            return
        log(f'local play: {msg}')
        self.local_fails += 1
        if self.local_fails < 5:
            QTimer.singleShot(0, lambda: self.step_local(1))
        else:
            self.stop_local()
            self.set_lib(status='! Could not play these files.')

    # ---------------------------------------------------------------- library panel
    @Slot(str)
    def openTab(self, tab):
        if tab == 'spotify' and self._lib['tab'] == 'spotify':
            self.lib_view = None
        self.set_lib(status='')
        self.open_lib(tab)

    @Slot()
    def refresh(self):
        self.open_lib(self._lib['tab'], fresh=True)

    def open_lib(self, tab, fresh=False):
        self._lib['tab'] = tab
        if tab == 'local':
            self.show_local(fresh)
        elif tab == 'youtube':
            self.show_youtube(fresh)
        else:
            self.show_spotify(fresh)

    # LOCAL
    def show_local(self, fresh):
        if fresh or time.time() - self.local_scan_at > 120:
            self.scan_local()
        if self.local_songs is None:
            self.set_lib([{'kind': 'header', 'text': 'MY_MUSIC'},
                          {'kind': 'note', 'text': '> Looking for songs in your Music and Downloads folders...'}], setup=False)
            return
        songs = self.local_songs
        self.local_shown = songs
        items = []
        if songs:
            items.append({'kind': 'buttons', 'buttons': [{'text': 'PLAY ALL', 'target': 'local-all', 'style': 'primary'},
                                                         {'text': 'SHUFFLE', 'target': 'local-shuffle', 'style': 'ghost'}]})
        items.append({'kind': 'header', 'text': f'MY_MUSIC [{len(songs)}]'})
        if not songs:
            items.append({'kind': 'note', 'text': 'No songs found. Put MP3, M4A, FLAC, OGG, OPUS or WAV files in your Music '
                                                  'or Downloads folder, then press refresh.'})
        for i, s in enumerate(songs):
            artist = s['artist'] or 'UNKNOWN ARTIST'
            sub = f"{artist} // {fmt_time(s['length'])}" if s['length'] else artist
            items.append({'kind': 'item', 'title': s['title'], 'sub': sub, 'img': '', 'target': f'local:{i}', 'wide': False})
        if songs:
            items.append({'kind': 'note', 'text': 'From: ' + ' + '.join(os.path.basename(f) for f in music_folders()) +
                                                  ' (and folders inside them)'})
        self.set_lib(items, setup=False)

    def scan_local(self):
        if self.local_scanning:
            return
        self.local_scanning = True
        cache = dict(self.local_tags)

        def work():
            tags, changed = {}, False
            for path in find_music(music_folders()):
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    continue
                c = cache.get(path)
                if not c or c.get('w') != mtime:
                    t, a, l = read_tags(path)
                    c, changed = {'p': path, 'w': mtime, 't': t, 'a': a, 'l': l}, True
                tags[path] = c
            return tags, changed or len(tags) != len(cache)

        def done(ok, val):
            self.local_scanning = False
            if not ok:
                log(f'local scan: {val}')
                return
            tags, changed = val
            self.local_tags = tags
            if changed:
                save_json(CONF / 'localmusic.json', list(tags.values()))
            self.local_songs = sorted(({'path': c['p'], 'title': c['t'], 'artist': c['a'], 'length': c['l']}
                                       for c in tags.values()), key=lambda s: (s['title'].lower(), s['artist'].lower()))
            self.local_scan_at = time.time()
            if self._lib['tab'] == 'local':
                self.show_local(False)
        BG.run(work, done)

    # YOUTUBE
    def show_youtube(self, fresh):
        if not fresh and self.yt_cache is not None and time.time() - self.yt_cache_at < 60:
            return self._render_youtube()
        self.set_lib([{'kind': 'header', 'text': 'WATCH_HISTORY'}, {'kind': 'note', 'text': '> Reading your browser history...'}],
                     setup=False)

        def done(ok, val):
            self.yt_cache = val if ok else []
            self.yt_cache_at = time.time()
            if not ok:
                log(f'youtube history: {val}')
            if self._lib['tab'] == 'youtube':
                self._render_youtube()
        BG.run(youtube_history, done)

    def _render_youtube(self):
        h = self.yt_cache or []
        items = [{'kind': 'header', 'text': f'WATCH_HISTORY [{len(h)}]'}]
        if not h:
            items.append({'kind': 'note', 'text': 'No YouTube videos found in your Chrome, Chromium, Brave, Edge, Vivaldi, '
                                                  'Opera or Firefox history.'})
        for v in h:
            items.append({'kind': 'item', 'title': v['title'], 'sub': f"{ago(v['when'])} // {v['browser']}",
                          'img': f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg", 'target': v['url'], 'wide': True})
        self.set_lib(items, setup=False)

    # SPOTIFY
    def recent_items(self):
        items = [{'kind': 'header', 'text': 'RECENTLY_PLAYED'}]
        if not self.recent:
            items.append({'kind': 'note', 'text': 'Songs you play on Spotify will show up here.'})
        for r in self.recent:
            sub = f"{r.get('artist')} // {ago(r.get('at', 0))}" if r.get('artist') else ago(r.get('at', 0))
            items.append({'kind': 'item', 'title': r.get('title', ''), 'sub': sub, 'img': '',
                          'target': 'spotify:search:' + urllib.parse.quote(f"{r.get('title', '')} {r.get('artist', '')}"),
                          'wide': False})
        return items

    def show_spotify(self, fresh):
        if not self.sp.linked():
            self.set_lib(self.recent_items(), setup=True)
            return
        if self.lib_view:
            return self.show_playlist(fresh)
        if not fresh and self.sp_cache and time.time() - self.sp_cache_at < 90:
            return self._render_spotify()
        if not self.sp_cache:
            self.set_lib([{'kind': 'note', 'text': '> Loading your Spotify library...'}], setup=False)

        def work():
            pl = self.sp.api('GET', '/me/playlists?limit=50')
            rec = self.sp.api('GET', '/me/player/recently-played?limit=30')
            liked = '?'
            if self.sp.scope('user-library-read'):
                try:
                    liked = self.sp.api('GET', '/me/tracks?limit=1').get('total', '?')
                except SpotifyError as e:
                    log(f'liked count: {e}')
            return {'pl': pl, 'rec': rec, 'liked': liked}

        def done(ok, val):
            if not ok:
                log(f'spotify api: {val}')
                if self._lib['tab'] == 'spotify' and not self.lib_view:
                    self.set_lib([{'kind': 'header', 'text': 'SPOTIFY_LINK_ERROR'},
                                  {'kind': 'note', 'text': f'Could not load your Spotify library: {val}. Right-click the music '
                                                           'button (or use the tray icon) > Disconnect Spotify to link again.'}]
                                 + self.recent_items(), setup=False)
                return
            self.sp_cache, self.sp_cache_at = val, time.time()
            if self._lib['tab'] == 'spotify' and not self.lib_view:
                self._render_spotify()
        BG.run(work, done)

    def _render_spotify(self):
        c = self.sp_cache
        pls = [p for p in (c['pl'] or {}).get('items') or [] if p]
        items = [{'kind': 'header', 'text': f'MY_PLAYLISTS [{len(pls) + 1}]'}]
        self.pl_info['liked'] = {'name': 'Liked Songs', 'img': LIKED_IMG, 'total': c['liked'], 'owner': 'YOU'}
        items.append({'kind': 'item', 'title': 'Liked Songs', 'sub': f"{c['liked']} TRACKS // YOU", 'img': LIKED_IMG,
                      'target': 'view:liked', 'wide': False})
        if not pls:
            items.append({'kind': 'note', 'text': 'No playlists on this account yet.'})
        for p in pls:
            imgs = p.get('images') or []
            total = (p.get('tracks') or {}).get('total', (p.get('items') or {}).get('total', '?'))
            owner = (p.get('owner') or {}).get('display_name', '')
            self.pl_info[p['uri']] = {'name': p['name'], 'img': imgs[0]['url'] if imgs else '', 'total': total, 'owner': owner}
            items.append({'kind': 'item', 'title': p['name'], 'sub': f'{total} TRACKS // {owner}'.upper(),
                          'img': imgs[-1]['url'] if imgs else '', 'target': 'view:' + p['uri'], 'wide': False})
        items.append({'kind': 'header', 'text': 'RECENTLY_PLAYED'})
        seen = set()
        for it in (c['rec'] or {}).get('items') or []:
            t = (it or {}).get('track')
            if not t or t['id'] in seen:
                continue
            seen.add(t['id'])
            imgs = (t.get('album') or {}).get('images') or []
            artists = ', '.join(a['name'] for a in t.get('artists') or [])
            when = ''
            try:
                when = ago(time.mktime(time.strptime(it['played_at'][:19], '%Y-%m-%dT%H:%M:%S')) - time.timezone)
            except (ValueError, KeyError):
                pass
            items.append({'kind': 'item', 'title': t['name'], 'sub': f'{artists} // {when}',
                          'img': imgs[-1]['url'] if imgs else '', 'target': 'play:|' + t['uri'], 'wide': False})
        if not seen:
            items.append({'kind': 'note', 'text': 'Nothing played recently.'})
        self.set_lib(items, setup=False)

    def show_playlist(self, fresh):
        uri = self.lib_view
        info = self.pl_info.get(uri, {'name': 'PLAYLIST', 'img': '', 'total': '?', 'owner': ''})
        head = [{'kind': 'buttons', 'buttons': [{'text': '< BACK', 'target': 'back', 'style': 'back'},
                                                {'text': 'PLAY ALL', 'target': f'play:{uri}|', 'style': 'primary'}]},
                {'kind': 'playlist', 'title': info['name'], 'img': info['img'],
                 'sub': f"{info['total']} TRACKS // {info['owner']}".upper()}]
        if uri == 'liked' and not self.sp.scope('user-library-read'):
            self.set_lib(head + [{'kind': 'header', 'text': 'PERMISSION_NEEDED'},
                                 {'kind': 'note', 'text': 'Showing your Liked Songs needs one more Spotify permission. Press '
                                                          'ENABLE, log in, then press Agree.'},
                                 {'kind': 'buttons', 'buttons': [{'text': 'ENABLE LIKED SONGS', 'target': 'enable-playback',
                                                                  'style': 'primary'}]}], setup=False)
            return
        c = self.pl_cache.get(uri)
        if c and not fresh and time.time() - c['at'] < 120:
            return self._render_playlist(uri, head, c)
        self.set_lib(head + [{'kind': 'note', 'text': '> Loading songs...'}], setup=False)

        def done(ok, val):
            if self.lib_view != uri:
                return
            if not ok:
                code = getattr(val, 'code', 0)
                log(f'playlist tracks ({code}): {val}')
                note = (f"Spotify only shows the song list for playlists you made. This one is by {info['owner'] or 'someone else'}, "
                        'so press PLAY ALL to play it.') if code == 403 else f"Spotify would not send this playlist's songs ({val}). Press PLAY ALL to play it."
                self.set_lib(head + [{'kind': 'header', 'text': 'TRACK_LIST_LOCKED'}, {'kind': 'note', 'text': note}], setup=False)
                return
            tracks, total, embed = val
            if total is not None:
                info['total'] = total
                head[1]['sub'] = f'{total} TRACKS // YOU'
            entry = {'tracks': tracks, 'embed': embed, 'at': time.time()}
            self.pl_cache[uri] = entry
            self._render_playlist(uri, head, entry)
        BG.run(lambda: self.sp.playlist_tracks(uri), done)

    def _render_playlist(self, uri, head, c):
        tracks, items = c['tracks'], list(head)
        try:
            total = int(self.pl_info.get(uri, {}).get('total'))
        except (TypeError, ValueError):
            total = 0
        if c['embed'] and total > len(tracks):
            items += [{'kind': 'header', 'text': f'TRACKS [SHOWING {len(tracks)} OF {total}]'},
                      {'kind': 'note', 'text': f'Spotify shows the first {len(tracks)} songs here. PLAY ALL plays all {total}.'}]
        else:
            items.append({'kind': 'header', 'text': f'TRACKS [{len(tracks)}]'})
        if not tracks:
            items.append({'kind': 'note', 'text': 'No songs in this playlist.'})
        for n, t in enumerate(tracks, 1):
            imgs = ((t.get('album') or {}).get('images')) or []
            artists = ', '.join(a['name'] for a in t.get('artists') or [])
            items.append({'kind': 'item', 'title': f"{n:02}  {t.get('name')}",
                          'sub': f"{artists} // {fmt_time((t.get('duration_ms') or 0) / 1000)}",
                          'img': imgs[-1]['url'] if imgs else '', 'target': f"play:{uri}|{t['uri']}", 'wide': False})
        self.set_lib(items, setup=False)

    def spotify_play(self, context, track):
        if not self.sp.scope('user-modify-playback-state'):
            self.set_lib(status='! Playing from Music Mode needs one more Spotify permission: press CONNECT again, then Agree.')
            self.lib_view = None
            self.set_lib(self.recent_items(), setup=True)
            return
        self.set_lib(status='> Starting playback...')

        def work():
            dev = self.sp.device()
            if not dev:
                return None
            body = {}
            if context == 'liked':
                uris = [t['uri'] for t in self.sp.playlist_tracks('liked')[0]][:300]
                if not uris:
                    raise SpotifyError('No liked songs to play.')
                body['uris'] = uris
                if track in uris:
                    body['offset'] = {'uri': track}
            elif context:
                body['context_uri'] = context
                if track:
                    body['offset'] = {'uri': track}
            else:
                body['uris'] = [track]
            self.sp.api('PUT', '/me/player/play' + ('' if dev.get('is_active') else '?device_id=' + dev['id']), body)
            return dev.get('name', '')

        def done(ok, val):
            if not ok:
                msg = str(val)
                log(f'spotify play: {msg}')
                self.set_lib(status='! Spotify only lets apps start playback for Premium accounts.' if 'PREMIUM' in msg.upper()
                             else f'! Spotify: {msg}')
            elif val is None:
                started = self.start_spotify_app()
                self.set_lib(status='> Starting Spotify... click the song again in a few seconds.' if started else
                             '! Spotify is not open on any device. Open the Spotify app, then try again.')
            else:
                self.pause_local()
                self.set_lib(status=f'> PLAYING ON {val.upper()}')
        BG.run(work, done)

    # ---------------------------------------------------------------- clicks in the library
    @Slot(str)
    def activate(self, t):
        if t == 'enable-playback':
            self.connect_spotify(self.settings.get('spotifyClientId', ''))
            self.set_lib(status='> Log in and press Agree in your browser, then come back here.')
        elif t == 'back':
            self.lib_view = None
            self.set_lib(status='')
            self.show_spotify(False)
        elif t.startswith('view:'):
            self.lib_view = t[5:]
            self.set_lib(status='')
            self.show_spotify(False)
        elif t.startswith('play:'):
            ctx, _, track = t[5:].partition('|')
            self.spotify_play(ctx, track)
        elif t.startswith('local:'):
            self.start_local(self.local_shown, int(t[6:]))
        elif t == 'local-all':
            self.start_local(self.local_shown, 0)
        elif t == 'local-shuffle':
            songs = list(self.local_shown)
            random.shuffle(songs)
            self.start_local(songs, 0)
        elif t.startswith('spotify:'):
            self.open_spotify(t)
        elif re.match(r'^https://(www\.|m\.|music\.)?youtube\.com/|^https://youtu\.be/', t):
            m = re.search(r'(?:[?&]v=|/shorts/|youtu\.be/)([\w-]{11})', t)
            self.open_yt(f'https://www.youtube.com/watch?v={m.group(1)}' if m and 'music.youtube' not in t else t)
        elif t:
            open_external(t)

    # ---------------------------------------------------------------- opening things
    @staticmethod
    def spotify_app():
        if which('spotify'):
            return ['spotify']
        if which('flatpak') and any(Path(p).is_dir() for p in ('/var/lib/flatpak/app/com.spotify.Client',
                                                                str(HOME / '.local/share/flatpak/app/com.spotify.Client'))):
            return ['flatpak', 'run', 'com.spotify.Client']
        if os.path.exists('/snap/bin/spotify'):
            return ['/snap/bin/spotify']
        return None

    def start_spotify_app(self):
        cmd = self.spotify_app()
        if cmd:
            QProcess.startDetached(cmd[0], cmd[1:])
        return bool(cmd)

    def open_spotify(self, uri):
        if uri.startswith('spotify:search:'):
            web = 'https://open.spotify.com/search/' + uri[15:]
        else:
            web = re.sub(r'^spotify:(\w+):(.+)$', r'https://open.spotify.com/\1/\2', uri)
        if self.spotify_app() and uri != 'spotify:':
            open_external(uri)
        elif uri == 'spotify:' and self.start_spotify_app():
            pass
        else:
            open_external(web if uri != 'spotify:' else 'https://open.spotify.com')

    def open_yt(self, url):
        self.pause_local()
        self.yt_url = url
        self.ytRequested.emit(url)

    @Slot()
    def closeYt(self):
        self.yt_url = ''
        self.ytClosed.emit()

    @Slot(str)
    def quick(self, what):
        if what == 'spotify':
            self.open_spotify('spotify:')
        elif what == 'youtube':
            self.open_yt('https://www.youtube.com')
        elif what == 'ytmusic':
            self.open_yt('https://music.youtube.com')

    @Slot(str, str)
    def search(self, where, text):
        q = text.strip()
        if not q:
            return
        if where == 'spotify':
            self.open_spotify('spotify:search:' + urllib.parse.quote(q))
        elif where == 'ytmusic':
            self.open_yt('https://music.youtube.com/search?q=' + urllib.parse.quote_plus(q))
        else:
            def find():
                req = urllib.request.Request('https://www.youtube.com/results?search_query=' + urllib.parse.quote_plus(q),
                                             headers={'User-Agent': UA, 'Accept-Language': 'en'})
                with urllib.request.urlopen(req, timeout=10) as r:
                    m = re.search(r'"videoId":"([\w-]{11})"', r.read().decode('utf-8', 'replace'))
                return m.group(1) if m else None
            BG.run(find, lambda ok, vid: self.open_yt(f'https://www.youtube.com/watch?v={vid}' if ok and vid else
                                                      'https://www.youtube.com/results?search_query=' + urllib.parse.quote_plus(q)))

    # ---------------------------------------------------------------- Spotify login
    @Slot(str)
    def connect_spotify(self, cid):
        cid = (cid or '').strip() or self.settings.get('spotifyClientId', '')
        if not re.fullmatch(r'[0-9a-fA-F]{32}', cid):
            self.set_setup_status("! Paste the 32-character Client ID from your Spotify app.")
            return
        self.settings['spotifyClientId'] = cid
        self.save_settings()
        self.stop_auth()
        verifier = b64url(secrets.token_bytes(48))
        challenge = b64url(hashlib.sha256(verifier.encode()).digest())
        state = b64url(secrets.token_bytes(16))
        try:
            srv = HTTPServer(('127.0.0.1', 8888), AuthHandler)
        except OSError as e:
            self.set_setup_status(f'! Port 8888 is busy ({e}). Close whatever uses it and try again.')
            return
        srv.state, srv.result, srv.timeout = state, None, 0.5
        self.auth = {'srv': srv, 'verifier': verifier, 'deadline': time.time() + 300}

        def serve():
            while self.auth and self.auth.get('srv') is srv and srv.result is None and time.time() < self.auth['deadline']:
                srv.handle_request()
            return srv.result

        def done(ok, result):
            if not self.auth or self.auth.get('srv') is not srv:
                return
            self.stop_auth()
            if not ok or result is None:
                self.set_setup_status('! Login timed out. Press CONNECT to try again.')
                return
            code, err = result
            if not code:
                self.set_setup_status(f"! Spotify said: {err or 'bad response'}. Try CONNECT again.")
                return
            body = {'grant_type': 'authorization_code', 'code': code, 'redirect_uri': REDIRECT, 'client_id': cid,
                    'code_verifier': verifier}
            BG.run(lambda: self.sp._post_token(body), self._linked)
        BG.run(serve, done)
        url = 'https://accounts.spotify.com/authorize?' + urllib.parse.urlencode(
            {'client_id': cid, 'response_type': 'code', 'redirect_uri': REDIRECT, 'code_challenge_method': 'S256',
             'code_challenge': challenge, 'state': state, 'scope': SCOPES, 'show_dialog': 'true'})
        open_external(url)
        self.set_setup_status('> Waiting for you to log in to Spotify in your browser...')

    def _linked(self, ok, val):
        if not ok:
            log(f'spotify token: {val}')
            self.set_setup_status(f'! Could not finish linking: {val}')
            return
        self.set_setup_status('')
        self.sp_cache = None
        if self._lib['tab'] == 'spotify':
            self.show_spotify(True)

    def stop_auth(self):
        a, self.auth = self.auth, None
        if a:
            try:
                a['srv'].server_close()
            except OSError:
                pass

    @Slot()
    def dashboard(self):
        open_external('https://developer.spotify.com/dashboard')

    def disconnect_spotify(self):
        self.settings['spotifyRefresh'] = self.settings['spotifyScope'] = ''
        self.save_settings()
        self.sp.token, self.sp_cache, self.lib_view = None, None, None
        if self._shown and self._lib['tab'] == 'spotify':
            self.show_spotify(False)

    # ---------------------------------------------------------------- background picture, menu, autostart
    @Slot()
    def pickWallpaper(self):
        path, _ = QFileDialog.getOpenFileName(None, 'Pick a music mode background', str(HOME / 'Pictures'),
                                              'Images (*.jpg *.jpeg *.png *.bmp *.gif *.webp)')
        if path:
            self.settings['wallpaper'] = path
            self.save_settings()
            self.wallChanged.emit()

    def reset_wallpaper(self):
        self.settings['wallpaper'] = ''
        self.save_settings()
        self.wallChanged.emit()

    @Slot()
    def showMenu(self):
        self.menu().popup(QCursor.pos())

    def menu(self):
        if getattr(self, '_menu', None):
            self._menu.deleteLater()
        m = QMenu()
        m.addAction('Open music mode' if not self._shown else 'Leave music mode', self.toggle)
        m.addSeparator()
        m.addAction('Change background...', self.pickWallpaper)
        m.addAction('Use the default background', self.reset_wallpaper)
        a = m.addAction('Start when I log in')
        a.setCheckable(True)
        a.setChecked(AUTOSTART.exists())
        a.toggled.connect(set_autostart)
        d = m.addAction('Disconnect Spotify', self.disconnect_spotify)
        d.setEnabled(self.sp.linked())
        m.addSeparator()
        m.addAction('Quit Music Mode', self.app.quit)
        self._menu = m
        return m


AUTOSTART = Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config') / 'autostart' / 'music-mode.desktop'


def set_autostart(on):
    if on:
        AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
        local_bin = HOME / '.local/bin/music-mode'
        launcher = (str(local_bin) if local_bin.exists() else shutil.which('music-mode')) \
            or f'{sys.executable} {Path(__file__).resolve()}'
        AUTOSTART.write_text('[Desktop Entry]\nType=Application\nName=Music Mode\n'
                             f'Exec={launcher} --background\nIcon=music-mode\nX-GNOME-Autostart-enabled=true\n', encoding='utf-8')
    elif AUTOSTART.exists():
        AUTOSTART.unlink()


def default_wallpaper():
    """The desktop's own wallpaper (GNOME, KDE, XFCE, Cinnamon, MATE), else the bundled neon one."""
    tries = []
    if which('gsettings'):
        for schema, key in (('org.gnome.desktop.background', 'picture-uri-dark'), ('org.gnome.desktop.background', 'picture-uri'),
                            ('org.cinnamon.desktop.background', 'picture-uri'), ('org.mate.background', 'picture-filename')):
            v = run(['gsettings', 'get', schema, key], timeout=2).strip().strip("'")
            if v:
                tries.append(urllib.parse.unquote(v[7:]) if v.startswith('file://') else v)
    kde = HOME / '.config/plasma-org.kde.plasma.desktop-appletsrc'
    if kde.exists():
        m = re.search(r'^Image=(.+)$', kde.read_text(encoding='utf-8', errors='replace'), re.M)
        if m:
            v = m.group(1).strip()
            tries.append(urllib.parse.unquote(v[7:]) if v.startswith('file://') else v)
    if which('xfconf-query'):
        for line in run(['xfconf-query', '-c', 'xfce4-desktop', '-lv'], timeout=2).splitlines():
            if 'last-image' in line:
                tries.append(line.split(None, 1)[-1].strip())
    for t in tries:
        if t and os.path.isfile(t) and os.path.splitext(t)[1].lower() in ('.jpg', '.jpeg', '.png', '.webp', '.bmp'):
            return t
    return str(APP_DIR / 'assets' / 'background.png')


def make_tiles():
    """Grid and scanline tiles drawn once (so the screen doesn't need images it can't find)."""
    grid = CACHE / 'grid.png'
    if not grid.exists():
        img = QImage(64, 64, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setPen(QPen(QColor('#00F0FF'), 1))
        p.drawLine(0, 0, 63, 0)
        p.drawLine(0, 0, 0, 63)
        p.end()
        img.save(str(grid))
    scan = CACHE / 'scan.png'
    if not scan.exists():
        img = QImage(4, 4, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        for x in range(4):
            for y in (2, 3):
                img.setPixelColor(x, y, QColor(0, 0, 0, 48))
        img.save(str(scan))
    return QUrl.fromLocalFile(str(grid)).toString(), QUrl.fromLocalFile(str(scan)).toString()


TEST_SIZE = ''
SOCKET = 'music-mode-' + (os.environ.get('USER') or os.environ.get('USERNAME') or 'user')


def main():
    args = sys.argv[1:]
    # one copy at a time: a second launch asks the running one to open, then quits
    probe = QLocalSocket()
    probe.connectToServer(SOCKET)
    if probe.waitForConnected(300):
        probe.write(b'open' if '--open' in args or not args else b'noop')
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return 0

    os.environ.setdefault('QT_LOGGING_RULES', 'qt.multimedia.ffmpeg*=false')
    QtWebEngineQuick.initialize()
    app = QApplication(sys.argv)
    app.setApplicationName('Music Mode')
    app.setDesktopFileName('music-mode')
    app.setQuitOnLastWindowClosed(False)
    icon = QIcon(str(APP_DIR / 'assets' / 'icon.png'))
    app.setWindowIcon(icon)
    global BG
    BG = Bg()

    QLocalServer.removeServer(SOCKET)
    server = QLocalServer()
    server.listen(SOCKET)

    profile = QQuickWebEngineProfile.defaultProfile()
    profile.setStorageName('music-mode')
    profile.setOffTheRecord(False)
    profile.setPersistentStoragePath(str(CONF / 'webengine'))
    profile.setCachePath(str(CACHE / 'webengine'))
    blocker = AdBlock()
    profile.setUrlRequestInterceptor(blocker)

    backend = Backend(app)
    grid, scan = make_tiles()
    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty('backend', backend)
    ctx.setContextProperty('gridTile', grid)
    ctx.setContextProperty('scanTile', scan)
    ctx.setContextProperty('ytScripts', [{'name': 'mm-ads', 'src': AD_SCRIPT}, {'name': 'mm-player', 'src': PLAYER_SCRIPT}])
    ctx.setContextProperty('cornerAllowed', app.platformName() != 'wayland')
    test = next((a.split('=', 1)[1] for a in args if a.startswith('--test-size=')), '')
    ctx.setContextProperty('testSize', test)
    global TEST_SIZE
    TEST_SIZE = test
    engine.load(QUrl.fromLocalFile(str(APP_DIR / 'qml' / 'Main.qml')))
    engine.load(QUrl.fromLocalFile(str(APP_DIR / 'qml' / 'Corner.qml')))
    if not engine.rootObjects():
        log('the screen failed to load (QML error); see the terminal output')
        return 1
    backend.window = engine.rootObjects()[0]

    def incoming():
        sock = server.nextPendingConnection()
        if not sock:
            return
        def read():
            if bytes(sock.readAll()).startswith(b'open'):
                backend.show()
        sock.readyRead.connect(read)
    server.newConnection.connect(incoming)

    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(icon)
        tray.setToolTip('Music Mode')
        tray.activated.connect(lambda reason: backend.toggle() if reason == QSystemTrayIcon.Trigger else None)
        tray.setContextMenu(backend.menu())
        tray.contextMenu().aboutToShow.connect(lambda: tray.setContextMenu(backend.menu()))
        tray.show()

    if '--open' in args or not args or test:
        QTimer.singleShot(0, backend.show)
    if '--local' in args:
        backend._lib['tab'] = 'local'
    shot = next((a.split('=', 1)[1] for a in args if a.startswith('--shot=')), '')
    if shot:  # saves a picture of the screen (for the README), then quits
        QTimer.singleShot(9000, lambda: (backend.window.grabWindow().save(shot), app.quit()))
    code = app.exec()
    backend.stop_auth()
    return code


if __name__ == '__main__':
    sys.exit(main())
