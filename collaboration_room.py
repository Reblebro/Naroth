"""Loopback-only mailbox journal. Messages are evidence, never executable."""
import argparse
import base64
import contextlib
import hashlib
import html
import json
import os
import sqlite3
import stat
import secrets
import threading
import tempfile
import re
import urllib.request
import subprocess
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

LIMIT = 65536
KEEP = 1000


def load_receipt(folder):
    fd = os.open(folder / 'mailbox-receipt.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError('not a regular file')
        raw = f.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('receipt too large')
    data = json.loads(raw)
    if type(data) is not dict or data.get('format') != 'seth-receipt-v1':
        raise ValueError('invalid receipt')
    replies = data.get('replies')
    if type(replies) is not list or len(replies) > 16:
        raise ValueError('invalid replies')
    messages = []
    for r in replies:
        if type(r) is not dict:
            raise ValueError('invalid reply')
        action = r.get('action')
        if action == 'note' and type(r.get('note')) is str:
            messages.append(['GitHub inbox note', r['note'][:1000]])
            messages.append(['Seth mailbox', 'Note received; not interpreted by a language model.'])
        elif action in ('ping', 'report_summary', 'report_status'):
            project = r.get('report')
            name = project if project in ('anubis', 'scale', 'scale-build') else 'Handshake'
            status = r.get('status')
            status = status if status in ('ok', 'missing', 'unavailable') else 'unknown'
            parts = [name + ': ' + status]
            s = r.get('summary')
            if type(s) is dict:
                for k in ('lines', 'matched_lines', 'recognized_lines', 'low_address_faults', 'reported_exit_code'):
                    v = s.get(k)
                    if type(v) is int and 0 <= v <= 2**31-1:
                        parts.append(k.replace('_', ' ') + ': ' + str(v))
            messages.append(['Seth mailbox', '; '.join(parts)])
            a = r.get('assessment')
            if type(a) is dict and a.get('engine') == 'project-review-v1':
                fields = [a.get(k) for k in ('finding', 'evidence', 'evidence_needed')]
                if all(type(v) is str and len(v) <= 1000 for v in fields):
                    messages.append(['Seth / diagnostic review', fields[0] + '\n\nEvidence: ' + fields[1] + '\n\nEvidence needed: ' + fields[2]])
    return hashlib.sha256(raw).hexdigest(), messages


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(path, timeout=5)
    db.execute('CREATE TABLE IF NOT EXISTS room (id INTEGER PRIMARY KEY, observed INTEGER NOT NULL, digest TEXT NOT NULL, messages TEXT NOT NULL)')
    return db


def collect(folder, path, now=None):
    try:
        digest, messages = load_receipt(folder)
    except FileNotFoundError:
        return 'Waiting for a receipt'
    except (OSError, ValueError, RecursionError):
        return 'Receipt unavailable or invalid'
    with contextlib.closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        last = db.execute('SELECT digest FROM room ORDER BY id DESC LIMIT 1').fetchone()
        if not last or last[0] != digest:
            db.execute('INSERT INTO room(observed,digest,messages) VALUES(?,?,?)',
                       (int(time.time() if now is None else now), digest, json.dumps(messages)))
            db.execute('DELETE FROM room WHERE id NOT IN (SELECT id FROM room ORDER BY id DESC LIMIT ?)', (KEEP,))
    return 'Receipt readable; unchanged receipts do not establish live connectivity'


def history(path, limit=50, offset=0):
    with contextlib.closing(connect(path)) as db:
        return [{'observed': t, 'messages': json.loads(m)} for t, m in db.execute(
            'SELECT observed,messages FROM room ORDER BY id DESC LIMIT ? OFFSET ?', (limit, offset))]


def local_health():
    """Local service state, never credentials or proof of cloud synchronization."""
    def query(unit):
        try:
            r = subprocess.run(['systemctl', '--user', 'show', unit,
                                '-p', 'ActiveState', '-p', 'Result', '-p', 'ExecMainExitTimestamp'],
                               capture_output=True, text=True, timeout=2, check=True)
            return dict(line.split('=', 1) for line in r.stdout.splitlines() if '=' in line)
        except (OSError, ValueError, subprocess.SubprocessError):
            return {}
    status = {}
    for name, unit in [('Website', 'seth-room.service'), ('Mailbox timer', 'seth-mailbox.timer'),
                       ('Activity timer', 'seth-activity.timer'), ('Anubis bridge', 'seth-bridge.service')]:
        status[name] = query(unit).get('ActiveState', 'unknown')
    poll = query('seth-mailbox.service')
    ended = poll.get('ExecMainExitTimestamp', '')
    result = poll.get('Result', '')
    status['Last GitHub mailbox attempt'] = (result + ' · ' + ended) if ended and result else 'not confirmed'
    try:
        r = subprocess.run(['dropbox', 'status'], capture_output=True, text=True, timeout=3, check=False)
        value = r.stdout.lower()
        if 'up to date' in value:
            state = 'Up to date (local client)'
        elif 'syncing' in value:
            state = 'Syncing (local client)'
        elif 'not running' in value or "isn't running" in value:
            state = 'Not running'
        else:
            state = 'Local status unconfirmed'
    except (OSError, subprocess.SubprocessError):
        state = 'Local status unavailable'
    status['Dropbox'] = state
    return status


def activity_rows():
    """Read the existing local activity history, without creating or modifying it."""
    p = Path.home() / '.local/state/seth-activity/history.sqlite'
    if not p.is_file():
        return []
    try:
        with contextlib.closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro', uri=True, timeout=1)) as db:
            rows = db.execute('SELECT bucket,samples,changes,snapshot,last_seen FROM slots ORDER BY bucket DESC LIMIT 672').fetchall()
        return rows
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        return []


def hourly_activity(rows):
    """Combine existing half-hour observations without inventing missing samples."""
    from activity_monitor import FILES, describe
    hours = {}
    for row in rows:
        try:
            bucket, samples, changes, snapshot, seen = row
            if type(bucket) is not int or type(samples) is not int or samples < 1:
                continue
            counts = json.loads(changes)
            if not isinstance(counts, dict):
                continue
            # describe validates the expected report entries and formats the evidence.
            detail = describe(row)
            local = datetime.fromtimestamp(bucket).astimezone()
            key = bucket - local.minute * 60 - local.second
            counts = {name: counts[name] for name in FILES
                      if type(counts.get(name)) is int and counts[name] >= 0}
        except (ValueError, TypeError, KeyError, OSError, OverflowError, AttributeError, RecursionError):
            continue
        hour = hours.setdefault(key, {'start': key, 'samples': 0, 'changes': {}, 'slots': []})
        hour['samples'] += samples
        for name, count in counts.items():
            hour['changes'][name] = hour['changes'].get(name, 0) + count
        hour['slots'].append((bucket, detail))
    for hour in hours.values():
        hour['slots'].sort()
    return sorted(hours.values(), key=lambda h: h['start'], reverse=True)


CSS = '''
:root{color-scheme:dark;--bg:#10111a;--panel:#191d2a;--line:#34354a;--muted:#bfc7d8;--accent:#c6b6ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#e6e8f0;font:16px system-ui}
a{color:var(--accent)}a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.shell{max-width:1420px;margin:auto;padding:24px 32px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:24px;margin-bottom:24px}
h1{font-size:26px;margin:0 0 14px}h2{font-size:12px;color:#b6b9c8;font-weight:normal}
nav{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:14px}
nav a[aria-current=page]{color:#fff;text-decoration:none;font-weight:650;border-bottom:2px solid var(--accent)}
.lcs{font-size:11px;line-height:1.55;color:var(--muted);max-width:370px;text-align:right}
.lcs h2{font-size:11px;margin:0 0 4px;letter-spacing:.06em}
.lcs dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:0 10px;margin:0}
.lcs dt{color:#d0c4ff}.lcs dd{margin:0;overflow-wrap:anywhere}.lcs small{display:block;margin-top:5px;font-size:10px}
.mailbox{max-width:760px;margin:auto}summary{cursor:pointer;color:var(--accent);padding:8px}
article{padding:14px 18px;margin:12px 0;border-radius:16px;max-width:86%;overflow-wrap:anywhere}
article b{font-size:13px;color:#d0c4ff;letter-spacing:.03em}article p{white-space:pre-wrap;margin:8px 0 0}
.incoming{margin-left:auto;background:#342b50}.reply{background:#232a39}
.status{color:var(--muted);font-size:14px}
.activity{display:grid;grid-template-columns:minmax(200px,290px) minmax(0,1fr);border:1px solid var(--line);border-radius:16px;overflow:hidden;min-height:55vh}
.threads{border-right:1px solid var(--line);padding:12px;background:#151722;max-height:72vh;overflow:auto}
.threads h2{margin:4px 6px 12px}.thread{display:block;padding:12px 14px;margin-bottom:6px;border-radius:12px;text-decoration:none;background:var(--panel);color:#e6e8f0;border:1px solid transparent}
.thread:hover{border-color:var(--line)}.thread[aria-current=true]{background:#342b50;border-color:#7263ad}
.thread-head{display:flex;justify-content:space-between;align-items:center;gap:8px;font-variant-numeric:tabular-nums}
.thread-head b{font-size:14px}.thread-head time{font-size:14px;color:#d0c4ff}
.thread small{display:block;font-size:12px;margin-top:5px;color:var(--muted)}
.thread-detail{padding:24px;min-width:0}.thread-detail h2{font-size:22px;color:#e6e8f0;margin:0 0 6px;font-weight:650}
.hour-stats{display:flex;flex-wrap:wrap;gap:12px 24px;font-size:14px;margin:18px 0}
.slot{padding:14px 18px;border-radius:14px;background:#232a39;margin:12px 0;overflow-wrap:anywhere}
.slot h3{font-size:13px;color:#d0c4ff;margin:0 0 8px}.slot p{white-space:pre-wrap;margin:0;font-size:14px;line-height:1.5}
@media(max-width:760px){.shell{padding:16px}header{flex-wrap:wrap;gap:16px}.lcs{text-align:left;max-width:100%}.activity{grid-template-columns:1fr}.threads{max-height:36vh;border-right:0;border-bottom:1px solid var(--line)}.thread-detail{padding:16px}}
'''


THEME_ENDPOINT = 'repos/Reblebro/Seth/contents/website/theme.json?ref=seth-extra%2Fworkspace-ui'
THEME_LIMIT = 32768
DEFAULT_THEME = {
    'format': 'seth-website-v1',
    'revision': 'extra-01-bundled',
    'title': 'SETH / Waypoint workspace',
    'mailbox_label': 'Mailbox',
    'paused_label': 'Paused mailbox',
    'activity_label': 'Activity history',
    'css': CSS,
}


def validate_theme(raw):
    """A website theme is data, not Python, JavaScript or a shell command."""
    if len(raw) > THEME_LIMIT:
        raise ValueError('theme too large')
    obj = json.loads(raw)
    if type(obj) is not dict or set(obj) != set(DEFAULT_THEME) or obj['format'] != 'seth-website-v1':
        raise ValueError('invalid theme schema')
    for key in ('revision', 'title', 'mailbox_label', 'paused_label', 'activity_label'):
        v = obj[key]
        if type(v) is not str or not v.strip() or len(v) > 100 or any(ord(c) < 32 for c in v):
            raise ValueError('invalid theme label')
    css = obj['css']
    if type(css) is not str or not css.strip() or len(css) > 24000 or any(c in css for c in '<>\\'):
        raise ValueError('invalid stylesheet')
    if '@import' in css.lower() or 'url(' in css.lower():
        raise ValueError('external assets not allowed')
    return obj


class WebsiteTheme:
    """Fetch only one fixed private GitHub data file using existing gh authentication."""
    def __init__(self):
        self.theme = DEFAULT_THEME.copy()
        self.status = 'Bundled website'
        self.next_attempt = 0

    def refresh(self):
        if time.monotonic() < self.next_attempt:
            return self.theme, self.status
        try:
            result = subprocess.run(
                ['gh', 'api', '--method', 'GET', '-H', 'Accept: application/vnd.github.raw+json',
                 THEME_ENDPOINT], capture_output=True, timeout=4, check=True)
            self.theme = validate_theme(result.stdout)
            self.status = 'GitHub theme current'
            self.next_attempt = time.monotonic() + 60
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
            self.status = 'GitHub theme unavailable; using last valid design'
            self.next_attempt = time.monotonic() + 60
        return self.theme, self.status


def page_header(health, active, theme, theme_status):
    esc = lambda v: html.escape(str(v))
    links = []
    for label, href, key in [(theme['mailbox_label'], '/', 'mailbox'), (theme['paused_label'], '/?history=1', 'paused'),
                             (theme['activity_label'], '/activity', 'activity')]:
        current = ' aria-current="page"' if active == key else ''
        links.append(f'<a href="{href}"{current}>{esc(label)}</a>')
    indicators = ''.join('<dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd>'
                         for k, v in (health or {}).items())
    return ('<header><div><h1>' + esc(theme['title']) + '</h1><nav aria-label="Workspace">'
            + ''.join(links) + '</nav></div><aside class="lcs" aria-label="Local connection status">'
            + '<h2>LOCAL CONNECTION STATUS</h2><dl>' + indicators
            + '</dl>' + ('' if indicators else '<span>Local status not available yet.</span>')
            + '<small>Local checks only; remote delivery is not verified here.</small>'
            + '<small>UI: ' + esc(theme['revision']) + ' · ' + esc(theme_status) + '</small></aside></header>')


# Fixed local viewer behavior; never fetched from the theme or mailbox.
MAILBOX_SCRIPT = """(() => {
const archive = document.getElementById('mailbox-archive');
const preview = document.getElementById('live-preview');
if (preview) {
  const remaining = Math.max(0, Number(preview.dataset.expires) - Date.now());
  setTimeout(() => {
    preview.classList.add('expired');
    setTimeout(() => preview.remove(), 400);
  }, remaining);
}
setInterval(() => {
  if (!archive.open && !document.hidden) location.reload();
}, 10000);
})();"""
MAILBOX_SCRIPT_HASH = base64.b64encode(hashlib.sha256(MAILBOX_SCRIPT.encode()).digest()).decode()
MAILBOX_CSS = """
.mailbox .receipt-status{font-size:11px;text-align:center;margin:3px 0 12px}
.mailbox .live-preview{overflow:hidden;opacity:1;transition:opacity .35s ease;min-width:0}
.mailbox .live-preview.expired{opacity:0;pointer-events:none}
.mailbox .exchange-stamp{font-size:11px;font-weight:500;color:var(--muted);text-align:center;margin:12px 0}
.mailbox .exchange{min-width:0}
.mailbox .archive{border:1px solid var(--line);border-radius:12px;margin:8px 0 0;background:var(--panel);overflow:hidden}
.mailbox .archive summary{padding:12px 15px;color:var(--accent);font-weight:600;cursor:pointer}
.mailbox .archive summary small{font-weight:400;color:var(--muted);margin-left:8px}
.mailbox .archive[open] summary{border-bottom:1px solid var(--line)}
.mailbox .archive-body{padding:8px 14px 14px}
.mailbox .archived-exchange{border:0;border-bottom:1px solid var(--line);margin:0;padding:5px 0}
.mailbox .archived-exchange summary{font-size:12px;font-weight:500;padding:9px 3px}
.mailbox .archived-exchange[open] summary{border:0}
.mailbox .archive-pages{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;margin:12px 0 0}
.mailbox .mailbox-footnote{font-size:11px;text-align:center;color:var(--muted);margin:16px 0 0}
@media(prefers-reduced-motion:reduce){.mailbox .live-preview{transition:none}}
"""

def page(content, health, active, live, theme=None, theme_status='Bundled website'):
    theme = theme or DEFAULT_THEME
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            + ('<meta http-equiv="refresh" content="10">' if live and active != 'mailbox' else '')
            + '<title>Seth | Waypoint workspace</title><style>' + theme['css'] + MAILBOX_CSS
            + '</style></head><body><div class="shell">' + page_header(health, active, theme, theme_status)
            + content + '</div>' + ('<script>' + MAILBOX_SCRIPT + '</script>' if live and active == 'mailbox' else '')
            + '</body></html>').encode()


def exchange_markup(row):
    esc = lambda v: html.escape(str(v))
    blocks = []
    for sender, body in row['messages']:
        cls = 'incoming' if sender == 'GitHub inbox note' else 'reply'
        blocks.append(f'<article class="{cls}"><b>{esc(sender)}</b><p>{esc(body)}</p></article>')
    return '<div class="exchange">' + ''.join(blocks) + '</div>'


def exchange_stamp(row):
    return datetime.fromtimestamp(row['observed']).astimezone().strftime('%m/%d/%y · %H.%M.%S %Z')


def render(rows, status, health=None, activities=None, live=True, theme=None,
           theme_status='Bundled website', offset=0, more=False, now=None):
    esc = lambda v: html.escape(str(v))
    now = time.time() if now is None else now
    preview = ''
    if live and rows:
        remaining = min(30, max(0, rows[0]['observed'] + 30 - now))
        if remaining > 0:
            expires = int((now + remaining) * 1000)
            preview = (f'<section id="live-preview" class="live-preview" data-expires="{expires}">'
                       + '<h3 class="exchange-stamp">New exchange · ' + esc(exchange_stamp(rows[0]))
                       + '</h3>' + exchange_markup(rows[0]) + '</section>')
    archive = []
    for row in rows:
        n = len(row['messages'])
        archive.append('<details class="archived-exchange"><summary>' + esc(exchange_stamp(row))
                       + ' · ' + str(n) + ' messages</summary>' + exchange_markup(row) + '</details>')
    links = []
    if live:
        links.append('<a href="/?history=1">Browse all retained exchanges</a>')
    else:
        links.append('<a href="/">Return to live mailbox</a>')
        if offset > 0:
            links.append(f'<a href="/?history=1&amp;offset={max(0, offset-50)}">Newer exchanges</a>')
        if more:
            links.append(f'<a href="/?history=1&amp;offset={offset+50}">Older exchanges</a>')
    archive_open = '' if live else ' open'
    content = ('<main class="mailbox"><h2>MAILBOX HISTORY</h2><p class="receipt-status">' + esc(status)
               + '</p>' + preview + f'<details id="mailbox-archive" class="archive"{archive_open}>'
               + '<summary>Message archive <small>' + str(len(rows)) + ' exchanges on this page</small></summary>'
               + '<div class="archive-body">' + (''.join(archive) or '<p>No receipts recorded yet.</p>')
               + '<nav class="archive-pages" aria-label="Archive pages">' + ''.join(links) + '</nav></div></details>'
               + '<p class="mailbox-footnote">New exchanges display for 30 seconds after local observation. '
                 'Opening the archive pauses page refresh, not collection. Diagnostic reviews are rule-based; '
                 'notes are not model conversations. Existing local retention applies.</p></main>')
    return page(content, health, 'mailbox' if live else 'paused', live, theme, theme_status)


def render_activity(rows, health=None, selected=None, theme=None, theme_status='Bundled website'):
    esc = lambda v: html.escape(str(v))
    hours = hourly_activity(rows)
    chosen = next((h for h in hours if h['start'] == selected), None) if selected is not None else (hours[0] if hours else None)
    threads = ['<h2>HOURLY HISTORY</h2>']
    for hour in hours:
        key = hour['start']
        stamp = datetime.fromtimestamp(key).astimezone()
        current = ' aria-current="true"' if hour is chosen else ''
        count = sum(hour['changes'].values())
        threads.append(f'<a class="thread" href="/activity?hour={key}"{current}>'
                       f'<span class="thread-head"><b>{stamp:%m/%d/%y}</b><time>{stamp:%H.%M}</time></span>'
                       f'<small>{hour["samples"]} samples · {count} changes · {len(hour["slots"])}/2 intervals</small></a>')
    if not hours:
        threads.append('<p class="status">No activity samples yet.</p>')
    detail = ['<a href="/activity">Latest hour / live view</a>']
    if chosen:
        begin = datetime.fromtimestamp(chosen['start']).astimezone()
        end = datetime.fromtimestamp(chosen['start'] + 3600).astimezone()
        detail.append(f'<h2>{begin:%m/%d/%y} · {begin:%H.%M} to {end:%H.%M}</h2>')
        detail.append(f'<p class="status">{esc(begin.tzname())} to {esc(end.tzname())} · observed locally</p>')
        detail.append(f'<div class="hour-stats"><span>{chosen["samples"]} observed samples</span>'
                      f'<span>{sum(chosen["changes"].values())} report changes</span>'
                      f'<span>{len(chosen["slots"])}/2 half-hour intervals recorded</span></div>')
        if len(chosen['slots']) < 2:
            detail.append('<p class="status">Partial hour: an interval is not yet recorded. No missing activity is inferred.</p>')
        changes = ', '.join(f'{name[:-5]} ({count})' for name, count in sorted(chosen['changes'].items()))
        detail.append('<p class="status">Report changes: ' + esc(changes or 'none observed') + '</p>')
        for bucket, body in chosen['slots']:
            stamp = datetime.fromtimestamp(bucket).astimezone()
            _, _, evidence = body.partition('\n\n')
            detail.append(f'<section class="slot"><h3>{stamp:%H.%M} · checkpoint</h3><p>{esc(evidence)}</p></section>')
    else:
        detail.append('<p class="status">' + ('Selected hour is not available.' if selected is not None else 'No observations recorded yet.') + '</p>')
    detail.append('<p class="status">Report evidence only. Samples and changes do not measure work time or completed upgrades.</p>')
    return page('<main class="activity"><nav class="threads" aria-label="Hourly history" style="display:block">'
                + ''.join(threads) + '</nav><section class="thread-detail">'
                + ''.join(detail) + '</section></main>', health, 'activity', selected is None, theme, theme_status)


# The local host is stable. Only browser presentation code is fetched automatically.
FRONTEND_ENDPOINT = 'repos/Reblebro/Seth/contents/website/frontend.json?ref=seth-extra%2Fworkspace-ui'
FRONTEND_LIMIT = 131072


def validate_frontend(raw):
    if len(raw) > FRONTEND_LIMIT:
        raise ValueError('frontend too large')
    obj = json.loads(raw)
    if type(obj) is not dict or set(obj) != {'format', 'revision', 'css', 'script'}:
        raise ValueError('invalid frontend schema')
    if obj['format'] != 'seth-frontend-v1':
        raise ValueError('unsupported frontend')
    revision, css, script = (obj[k] for k in ('revision', 'css', 'script'))
    if type(revision) is not str or not 1 <= len(revision) <= 80 or any(ord(c) < 32 for c in revision):
        raise ValueError('invalid revision')
    if type(css) is not str or not 1 <= len(css) <= 40000 or any(c in css for c in '<>\\'):
        raise ValueError('invalid CSS')
    if '@import' in css.lower() or 'url(' in css.lower():
        raise ValueError('external CSS assets not allowed')
    if type(script) is not str or not 1 <= len(script) <= 70000 or '</script' in script.lower():
        raise ValueError('invalid frontend script')
    # HTML parser normalizes CR to LF; hash the exact normalized script.
    obj['script'] = script.replace('\r\n', '\n').replace('\r', '\n')
    return obj


def script_hash(script):
    return base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode('ascii')


class WebsiteFrontend:
    """Read-only release cache; never wait for GitHub in the request handler."""
    def __init__(self):
        self.lock = threading.Lock()
        self.current = None
        self.digest = ''
        self.bundles = {}
        self.status = 'Checking GitHub frontend'
        self.next_attempt = 0
        self.fetching = False

    def refresh(self):
        with self.lock:
            if self.fetching or time.monotonic() < self.next_attempt:
                return
            self.fetching = True
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            response = subprocess.run(
                ['gh', 'api', '--method', 'GET', '-H', 'Accept: application/vnd.github.raw+json',
                 FRONTEND_ENDPOINT], capture_output=True, timeout=4, check=True)
            bundle = validate_frontend(response.stdout)
            digest = hashlib.sha256(response.stdout).hexdigest()
            with self.lock:
                self.bundles.pop(digest, None)
                self.bundles[digest] = bundle
                self.current, self.digest = bundle, digest
                while len(self.bundles) > 3:
                    del self.bundles[next(iter(self.bundles))]
                self.status = 'GitHub frontend current'
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
            with self.lock:
                self.status = 'GitHub unavailable or invalid; retaining cached frontend'
        finally:
            with self.lock:
                self.next_attempt = time.monotonic() + 60
                self.fetching = False

    def snapshot(self):
        self.refresh()
        with self.lock:
            return self.current, self.digest, self.status, self.fetching

    def bundle_for(self, digest):
        with self.lock:
            return self.bundles.get(digest)


def pending_frontend():
    # Only used on a cold start with no validated frontend. No remote script.
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="refresh" content="2"><title>Seth | Waypoint</title>'
            '<style>body{margin:0;min-height:100vh;display:grid;place-items:center;'
            'background:#03050d;color:#e4d8ff;font:14px system-ui}main{text-align:center}'
            'a{color:#e4d8ff}p{color:#b5bfd7}</style></head><body><main>'
            '<h1>SETH / Waypoint</h1><p>Connecting to the website release cache…</p>'
            '<a href="/chat">Talk to Seth</a> · <a href="/?classic=1">Recovery view</a>'
            '</main></body></html>').encode()


# Trusted host script is fixed in the local installation. A sandboxed frontend may
# ask only for a bounded archive page or tell the host whether the archive is open.
HOST_SCRIPT = """(() => {
'use strict';
const frame=document.getElementById('website-frame');
const notice=document.getElementById('host-notice');
let ready=false, rendered=false, reading=false, offset=Number(document.body.dataset.offset), serial=0;
const fallback=document.getElementById('fallback');
const fail=()=>{notice.textContent='Website frontend could not start. ';fallback.hidden=false;frame.hidden=true;};
const watchdog=setTimeout(()=>{if(!rendered)fail();},15000);
async function read(periodic=false){
  if(!ready)return;
  const token=++serial;
  try {
    const response=await fetch('/website-state.json?offset='+offset+'&view='+encodeURIComponent(document.body.dataset.view),{cache:'no-store',signal:AbortSignal.timeout(12000)});
    if(!response.ok)throw Error('state unavailable');
    const state=await response.json();
    if(token!==serial)return;
    if(state.digest!==document.body.dataset.digest&&!reading){location.reload();return;}
    state.view=document.body.dataset.view;
    frame.contentWindow.postMessage({type:'state',state,periodic},'*');
    if(rendered)notice.textContent='';
  } catch(error) {notice.textContent='Local data refresh unavailable. ';}
}
addEventListener('message',e=>{
  if(e.source!==frame.contentWindow||e.origin!=='null'||!e.data||typeof e.data!=='object')return;
  if(e.data.type==='ready'&&!ready){ready=true;read();}
  else if(e.data.type==='rendered'&&ready){rendered=true;clearTimeout(watchdog);notice.textContent='';}
  else if(e.data.type==='reading'&&typeof e.data.value==='boolean'){reading=e.data.value;if(!reading)read();}
  else if(e.data.type==='page'&&Number.isInteger(e.data.offset)&&e.data.offset>=0&&e.data.offset<1000&&e.data.offset%50===0){
    if(e.data.offset===offset)return;
    offset=e.data.offset;read();
  }
});
setInterval(()=>{if(!document.hidden)read(true);},10000);
})();"""


def frontend_host(digest, view, offset):
    # digest, view and offset are generated locally; no remote HTML in the host.
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Seth | Waypoint</title><style>'
            'html,body{margin:0;background:#0b1021;color:#d8cef2;font:12px system-ui}'
            'body{height:100vh;display:flex;flex-direction:column;position:relative}'
            '.hostbar{display:flex;align-items:center;justify-content:flex-end;gap:8px;padding:7px 16px;flex:none;background:linear-gradient(100deg,#151629,#221a37,#101a2e);border-bottom:1px solid #7762a744}.hostbar a{color:#c8baff;text-decoration:none;border:1px solid #39445f;background:#1b2235;padding:6px 11px;border-radius:8px}.hostbar a:first-of-type{background:#3b315c;border-color:#7663a8;color:#f3efff}.hostbar a:hover{background:#4e4470}.hostbar a:focus-visible{outline:2px solid #c8baff;outline-offset:2px}'
            'iframe{border:0;width:100%;flex:1;min-height:0}iframe[hidden]{display:none}'
            '@media(min-width:1000px) and (min-height:480px){.hostbar{position:absolute;top:12px;right:12px;z-index:2;padding:0;gap:6px;border:0;background:none}.hostbar a{font-size:10px;white-space:nowrap;padding:5px 9px;border-color:#8e79bf88;background:#12182de6;border-radius:14px}.hostbar a:first-of-type{background:#3b315ce6;border-color:#b397f188}.hostbar #host-notice{position:absolute;right:0;top:100%;width:185px;color:#e6ddff;text-align:right;font-size:10px;background:#12182de6}.hostbar #host-notice:empty{display:none}}'
            '</style></head>'
            f'<body data-digest="{digest}" data-view="{view}" data-offset="{offset}">'
            '<div class="hostbar"><span id="host-notice">Loading website… </span>'
            '<a href="/chat">Talk to Seth ↗</a><a id="fallback" href="/?classic=1">Recovery view</a></div>'
            f'<iframe id="website-frame" title="Seth workspace" sandbox="allow-scripts" '
            f'referrerpolicy="no-referrer" src="/website-ui.html?rev={digest}"></iframe>'
            '<script>' + HOST_SCRIPT + '</script></body></html>').encode()


def frontend_document(bundle):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Waypoint workspace</title><style>' + bundle['css']
            + '</style></head><body><div id="app"></div><script>' + bundle['script']
            + '</script></body></html>').encode()


def archive_offset(values):
    raw = values.get('offset', ['0'])
    if len(raw) != 1 or not raw[0].isascii() or not raw[0].isdigit() or len(raw[0]) > 4:
        raise ValueError('invalid offset')
    offset = int(raw[0])
    if offset >= KEEP or offset % 50:
        raise ValueError('invalid offset')
    return offset



# Direct owner chat lives in this trusted local document, outside the downloaded
# frontend sandbox. The diagnostic mailbox never forwards prompts or runs tools.
CHAT_LIMIT = 16384
NATIVE_MODEL = 'Seth Native · experimental completion'
CHAT_DEFAULT = NATIVE_MODEL
NATIVE_CATALOG = {NATIVE_MODEL: ('Seth.main · current published model', 'completion', '')}
MODEL_REPO = 'repos/Reblebro/Seth'
MODEL_FILE = 'seed/best.pt'
MODEL_LIMIT = 100 * 1024 * 1024
BOOTSTRAP_BLOB = '01333ed1a0ad961ef585a10c35fd882b6b28f697'
MODEL_LOCK = threading.Lock()


def native_paths():
    launcher = Path.home() / '.local/bin/seth-native49'
    app = Path.home() / '.local/share/seth-native-v49/app'
    state = Path(os.environ.get('SETH_NATIVE_HOME', str(Path.home() / '.local/share/seth-native')))
    return launcher, app, state


def native_runtime_ready():
    launcher, app, _ = native_paths()
    if not launcher.is_file() or not os.access(launcher, os.X_OK) or not (app / 'native.py').is_file():
        return False
    if (app / '.system-python').is_file():
        try:
            python = Path((app / '.system-python').read_text().strip())
            return python.is_file() and os.access(python, os.X_OK)
        except (OSError, ValueError):
            return False
    return os.access(app / '.venv/bin/python', os.X_OK)


def managed_models():
    return Path.home() / '.local/state/seth-room/model-cache'


def git_blob_hash(path):
    size = path.stat().st_size
    if not 0 < size <= MODEL_LIMIT or path.is_symlink():
        raise ValueError('invalid checkpoint size or path')
    digest = hashlib.sha1()
    digest.update(('blob ' + str(size) + '\0').encode('ascii'))
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def gh_data(endpoint, jq=None):
    args = ['gh', 'api', '--method', 'GET']
    if '/contents/' in endpoint:
        args += ['-H', 'Accept: application/vnd.github.object+json']
    args.append(endpoint)
    if jq is not None:
        args += ['--jq', jq]
    result = subprocess.run(args, capture_output=True, timeout=15, check=True)
    if len(result.stdout) > 65536:
        raise ValueError('metadata too large')
    return result.stdout


def validate_model(path):
    launcher, _, _ = native_paths()
    # The installed native loader uses torch.load(weights_only=True).
    # Check compatibility without training or updating the user's runtime.
    info = subprocess.run([str(launcher), 'info', '--model', str(path)],
                          capture_output=True, text=True, timeout=90, check=True)
    data = json.loads(info.stdout)
    if type(data) is not dict or type(data.get('parameters')) is not int or data['parameters'] < 1:
        raise ValueError('unexpected model information')
    # Also exercise the exact completion path with a fixed harmless prompt.
    subprocess.run([str(launcher), 'complete', '--model', str(path), '--tokens', '2', '--', 'Hello'],
                   capture_output=True, timeout=90, check=True)


def published_checkpoint():
    commit = gh_data(MODEL_REPO + '/commits/main', '.sha').decode('ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('invalid main commit')
    endpoint = MODEL_REPO + '/contents/' + MODEL_FILE + '?ref=' + commit
    meta = json.loads(gh_data(endpoint, '{sha,size,type}'))
    if type(meta) is not dict:
        raise ValueError('invalid checkpoint metadata')
    sha, size = meta.get('sha'), meta.get('size')
    if (meta.get('type') != 'file' or type(sha) is not str or not re.fullmatch(r'[0-9a-f]{40}', sha)
            or type(size) is not int or not 0 < size <= MODEL_LIMIT):
        raise ValueError('invalid checkpoint metadata or size')
    return commit, sha, size, endpoint


def checkpoint_matches(path, sha, size=None):
    try:
        return (not path.is_symlink() and path.is_file()
                and (size is None or path.stat().st_size == size)
                and git_blob_hash(path) == sha)
    except (OSError, ValueError):
        return False


def copy_checkpoint_candidate(stage, sha, size):
    # These are existing Seth package/runtime files, not a search of personal files.
    # Never alter them; accept only a byte-for-byte match to a published Git blob.
    _, app, state = native_paths()
    package = Path(__file__).resolve().parent / 'seed'
    for candidate in (state / 'development-v49/best.pt', package / 'best.pt',
                      package / 'latest.pt', app / 'seed/best.pt', app / 'seed/latest.pt'):
        if not checkpoint_matches(candidate, sha, size):
            continue
        with candidate.open('rb') as source, stage.open('wb') as dest:
            remaining = MODEL_LIMIT + 1
            while remaining:
                block = source.read(min(1024 * 1024, remaining))
                if not block:
                    break
                dest.write(block)
                remaining -= len(block)
            dest.flush()
            os.fsync(dest.fileno())
        if checkpoint_matches(stage, sha, size):
            return True
    return False


def download_checkpoint(stage, sha, size, endpoint=None):
    # Both routes are fixed to this private repository and validated Git objects.
    blob = MODEL_REPO + '/git/blobs/' + sha
    for route in ([endpoint, blob] if endpoint else [blob]):
        try:
            with stage.open('wb') as output:
                subprocess.run(['gh', 'api', '--method', 'GET', '-H',
                                'Accept: application/vnd.github.raw+json', route],
                               stdout=output, stderr=subprocess.DEVNULL, timeout=180, check=True)
                output.flush()
                os.fsync(output.fileno())
            if checkpoint_matches(stage, sha, size):
                return
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    raise ValueError('neither GitHub download returned the verified checkpoint')


class ModelUpdate:
    """Only fixed checkpoint bytes from main; never installs code or alters training data."""
    def __init__(self):
        self.lock = threading.Lock()
        self.status = 'Checking native runtime'
        self.sha = ''
        self.commit = ''
        self.next_attempt = 0
        self.working = False

    def snapshot(self):
        with self.lock:
            return {'status': self.status, 'sha': self.sha[:12], 'commit': self.commit[:12],
                    'working': self.working}

    def refresh(self):
        with self.lock:
            if self.working or time.monotonic() < self.next_attempt:
                return
            self.working = True
        threading.Thread(target=self._fetch, daemon=True).start()

    def mark(self, status, sha=None, commit=None):
        with self.lock:
            self.status = status
            if sha is not None:
                self.sha = sha
            if commit is not None:
                self.commit = commit

    def _fetch(self):
        stage = None
        recovery_stage = None
        existing = ''
        phase = 'runtime'
        try:
            if not native_runtime_ready():
                self.mark('Native runtime not installed · initial setup required')
                return
            phase = 'local cache'
            folder = managed_models()
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if folder.is_symlink():
                raise ValueError('invalid model cache')
            current, previous = folder / 'current.pt', folder / 'previous.pt'
            if current.is_symlink() or previous.is_symlink():
                raise ValueError('unexpected model cache symlink')
            try:
                existing = git_blob_hash(current) if current.is_file() else ''
            except ValueError:
                existing = ''
            self.mark('Checking Seth.main', existing)
            phase = 'GitHub metadata'
            try:
                commit, sha, size, endpoint = published_checkpoint()
                bootstrap = False
            except (OSError, ValueError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError):
                if existing:
                    self.mark('GitHub metadata unavailable · keeping installed model', existing)
                    return
                # First installation can use the exact, previously verified main blob.
                # Do not describe it as current until main metadata is successfully checked.
                commit, sha, size, endpoint = '', BOOTSTRAP_BLOB, None, None
                bootstrap = True
            if existing == sha:
                self.mark('Current · auto-update enabled', sha, commit)
                return
            phase = 'checkpoint staging'
            fd, name = tempfile.mkstemp(prefix='.incoming-', suffix='.pt', dir=folder)
            os.close(fd)
            stage = Path(name)
            phase = 'checkpoint download'
            self.mark('Looking for a verified local checkpoint', existing)
            if not copy_checkpoint_candidate(stage, sha, size):
                self.mark('Downloading published checkpoint', existing)
                download_checkpoint(stage, sha, size, endpoint)
            phase = 'checkpoint integrity'
            if not checkpoint_matches(stage, sha, size):
                raise ValueError('checkpoint checksum mismatch')
            phase = 'native runtime validation'
            self.mark('Validating native inference', existing)
            with MODEL_LOCK:
                validate_model(stage)
                phase = 'cache activation'
                if existing and current.is_file():
                    fd, name = tempfile.mkstemp(prefix='.recovery-', dir=folder)
                    os.close(fd)
                    recovery_stage = Path(name)
                    recovery_stage.unlink()
                    os.link(current, recovery_stage)
                    os.replace(recovery_stage, previous)
                    recovery_stage = None
                os.replace(stage, current)
                stage = None
            self.mark('Installed · awaiting latest GitHub check' if bootstrap
                      else 'Current · auto-update enabled', sha, commit)
        except (OSError, ValueError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError):
            # Fixed phase names only; no paths, tokens, subprocess output or raw logs.
            self.mark(phase.capitalize() + ' failed · ' +
                      ('keeping installed model' if existing else 'no verified model installed'), existing)
        finally:
            for p in (stage, recovery_stage):
                if p is not None:
                    try:
                        p.unlink(missing_ok=True)
                    except OSError:
                        pass
            with self.lock:
                self.next_attempt = time.monotonic() + 120
                self.working = False


def native_inventory():
    path = managed_models() / 'current.pt'
    ready = native_runtime_ready() and path.is_file() and not path.is_symlink()
    return {NATIVE_MODEL: {'label': 'Seth.main · current published model',
                           'kind': 'completion', 'ready': bool(ready)}}


def native_completion(model, prompt):
    if model != NATIVE_MODEL or not native_inventory()[model]['ready']:
        raise ValueError('Current native checkpoint or runtime missing')
    launcher, _, _ = native_paths()
    with MODEL_LOCK:
        result = subprocess.run([str(launcher), 'complete', '--model',
                                 str(managed_models() / 'current.pt'), '--tokens', '160', '--', prompt],
                                capture_output=True, text=True, errors='replace', timeout=120, check=True)
    return result.stdout.strip()[:16000]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def ollama_json(route, data=None, timeout=3):
    if route not in ('/api/tags', '/api/ps', '/api/chat'):
        raise ValueError('unsupported local route')
    request = urllib.request.Request('http://127.0.0.1:11434' + route,
                                     data=json.dumps(data).encode() if data is not None else None,
                                     headers={'Content-Type': 'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('local response too large')
    obj = json.loads(raw)
    if type(obj) is not dict:
        raise ValueError('invalid local response')
    return obj


def cpu_snapshot():
    """Linux Ollama process CPU ticks relative to all logical CPU ticks."""
    try:
        with open('/proc/stat', encoding='ascii') as f:
            fields = f.readline().split()
        total = sum(int(x) for x in fields[1:9])
        values = {}
        for path in Path('/proc').iterdir():
            if not path.name.isdigit():
                continue
            try:
                comm = (path / 'comm').read_text().strip()
                if comm != 'ollama' and not comm.startswith('ollama_'):
                    continue
                tail = (path / 'stat').read_text().rsplit(')', 1)[1].split()
                values[(path.name, tail[19])] = int(tail[11]) + int(tail[12])
            except (OSError, ValueError, IndexError):
                continue
        return total, values
    except (OSError, ValueError):
        return None


class LocalChat:
    def __init__(self):
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(32)
        self.models = []
        self.native_ready = False
        self.native_models = {}
        self.loaded = {}
        self.reachable = None
        self.busy = False
        self.probing = False
        self.next_probe = 0
        self.model = ''
        self.messages = []
        self.error = ''
        self.last_tokens = None
        self.last_cpu = None
        self.cpu = None

    def probe(self):
        with self.lock:
            if self.probing or time.monotonic() < self.next_probe:
                return
            self.probing = True
        threading.Thread(target=self._probe, daemon=True).start()

    def _probe(self):
        try:
            tags = ollama_json('/api/tags').get('models', [])
            running = ollama_json('/api/ps').get('models', [])
            if type(tags) is not list or type(running) is not list:
                raise ValueError('bad model list')
            models = sorted({m['name'] for m in tags if type(m) is dict and
                             type(m.get('name')) is str and 0 < len(m['name']) <= 200})[:100]
            loaded = {m['name']: m.get('context_length') for m in running if type(m) is dict and
                      type(m.get('name')) is str}
            reachable = True
        except (OSError, ValueError, RecursionError):
            models, loaded, reachable = [], {}, False
        sample = cpu_snapshot()
        inventory = native_inventory()
        with self.lock:
            self.native_models = inventory
            self.native_ready = any(m['ready'] for m in inventory.values())
            self.models, self.loaded, self.reachable = models, loaded, reachable
            if sample and self.last_cpu and sample[0] > self.last_cpu[0]:
                delta = sum(max(0, n - self.last_cpu[1].get(k, n)) for k, n in sample[1].items())
                self.cpu = round(min(100, max(0, 100 * delta / (sample[0] - self.last_cpu[0]))), 1)
            else:
                self.cpu = None
            self.last_cpu = sample
            self.probing = False
            self.next_probe = time.monotonic() + 3

    def state(self):
        self.probe()
        with self.lock:
            capacity = self.loaded.get(self.model)
            context = None
            if type(capacity) is int and capacity > 0 and type(self.last_tokens) is int:
                context = round(min(100, 100 * self.last_tokens / capacity), 1)
            return {'reachable': self.reachable, 'native_ready': self.native_ready,
                    'models': [key for key, m in self.native_models.items() if m['ready']] + list(self.models),
                    'native_catalog': dict(self.native_models),
                    'loaded': sorted(self.loaded), 'busy': self.busy, 'model': self.model,
                    'messages': list(self.messages), 'error': self.error,
                    'context_pct': context, 'cpu_pct': self.cpu, 'default': CHAT_DEFAULT}

    def telemetry(self):
        self.probe()
        with self.lock:
            if self.busy:
                runtime = 'Generating'
            elif self.native_ready:
                runtime = 'Native available'
            elif self.reachable is None:
                runtime = 'Checking'
            elif not self.reachable:
                runtime = 'Unavailable'
            elif self.loaded:
                runtime = 'Model loaded'
            else:
                runtime = 'Service ready'
            return {'runtime': runtime, 'cpu_pct': self.cpu}

    def submit(self, model, prompt):
        if type(model) is not str or type(prompt) is not str or not 1 <= len(prompt.strip()) <= 4000:
            raise ValueError('invalid model or message')
        with self.lock:
            if self.busy:
                raise ValueError('A local response is already running.')
            if model in NATIVE_CATALOG:
                if not self.native_models.get(model, {}).get('ready'):
                    raise ValueError('Native checkpoint unavailable.')
            elif model not in self.models or not self.reachable:
                raise ValueError('Select an installed local model.')
            if self.model != model:
                self.model, self.messages, self.last_tokens = model, [], None
            self.error = ''
            self.messages = (self.messages + [{'role': 'user', 'content': prompt.strip()}])[-15:]
            context = list(self.messages)
            self.busy = True
        threading.Thread(target=self._generate, args=(model, context), daemon=True).start()

    def _generate(self, model, context):
        try:
            if model in NATIVE_CATALOG:
                reply = native_completion(model, context[-1]['content'])
                if not reply:
                    raise ValueError('empty native completion')
                with self.lock:
                    self.messages.append({'role': 'assistant', 'content': reply})
                    self.last_tokens = None
                return
            obj = ollama_json('/api/chat', {'model': model, 'messages': context,
                              'stream': False, 'options': {'num_predict': 768}}, timeout=180)
            reply = obj.get('message', {})
            body = reply.get('content') if type(reply) is dict else None
            if type(body) is not str or not body.strip():
                raise ValueError('empty local response')
            p, g = obj.get('prompt_eval_count'), obj.get('eval_count')
            tokens = p + g if type(p) is int and type(g) is int and p >= 0 and g >= 0 else None
            with self.lock:
                self.messages.append({'role': 'assistant', 'content': body[:16000]})
                self.last_tokens = tokens
        except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
            with self.lock:
                self.error = 'Local model did not return a response. Check its service, checkpoint and available memory.'
        finally:
            with self.lock:
                self.busy = False
                self.next_probe = 0



CHAT_THEME_ENDPOINT = 'repos/Reblebro/Seth/contents/website/chat-theme.json?ref=seth-extra%2Fworkspace-ui'


def validate_chat_theme(raw):
    if len(raw) > 65536:
        raise ValueError('chat theme too large')
    obj = json.loads(raw)
    if type(obj) is not dict or set(obj) != {'format', 'revision', 'css'} or obj['format'] != 'seth-chat-theme-v1':
        raise ValueError('invalid chat theme schema')
    revision, css = obj['revision'], obj['css']
    if type(revision) is not str or not 1 <= len(revision) <= 80 or any(ord(c) < 32 for c in revision):
        raise ValueError('invalid chat theme revision')
    if type(css) is not str or not 1 <= len(css) <= 40000 or any(c in css for c in '<>\\'):
        raise ValueError('invalid chat stylesheet')
    if '@import' in css.lower() or 'url(' in css.lower():
        raise ValueError('external assets not allowed')
    return obj


class ChatTheme:
    """Presentation only; no remote script or markup in the trusted chat page."""
    def __init__(self):
        self.lock = threading.Lock()
        self.current = None
        self.digest = ''
        self.status = 'Bundled design'
        self.fetching = False
        self.next_attempt = 0

    def refresh(self):
        with self.lock:
            if self.fetching or time.monotonic() < self.next_attempt:
                return
            self.fetching = True
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            response = subprocess.run(
                ['gh', 'api', '--method', 'GET', '-H', 'Accept: application/vnd.github.raw+json',
                 CHAT_THEME_ENDPOINT], capture_output=True, timeout=4, check=True)
            theme = validate_chat_theme(response.stdout)
            digest = hashlib.sha256(response.stdout).hexdigest()
            with self.lock:
                self.current, self.digest = theme, digest
                self.status = 'GitHub current'
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
            with self.lock:
                self.status = 'GitHub unavailable or invalid; using last valid design'
        finally:
            with self.lock:
                self.fetching = False
                self.next_attempt = time.monotonic() + 60

    def snapshot(self):
        self.refresh()
        with self.lock:
            return {'revision': self.current['revision'] if self.current else 'bundled',
                    'css': self.current['css'] if self.current else '',
                    'digest': self.digest, 'status': self.status}


CHAT_SCRIPT = """(() => {
'use strict';
const by=id=>document.getElementById(id), select=by('model'), input=by('prompt'), send=by('send'), log=by('messages');
let last='', loading=false, selected='', messageKey='', available=false, busy=false, submitting=false, manualChoice=false, connected=false;
const token=document.body.dataset.token, classic=document.body.dataset.classic==='1';
let themeDigest=document.body.dataset.themeDigest||'';
function set(id,v){by(id).textContent=v;}
async function refresh(){
 if(loading)return;loading=true;
 try{
  const r=await fetch('/local-chat-state.json',{cache:'no-store',headers:{'X-Seth-Chat':token},signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error('state');
  const s=await r.json(), key=JSON.stringify([s.models,s.native_catalog]);
  const update=s.model_update||{};
  set('model-update',update.status||'Checking model update service');
  set('model-revision',update.sha?'Checkpoint '+update.sha:'No verified checkpoint installed');
  const theme=s.chat_theme;
  if(!classic&&theme&&typeof theme.css==='string'&&typeof theme.digest==='string'){
   if(theme.digest!==themeDigest){by('live-chat-theme').textContent=theme.css;themeDigest=theme.digest;}
   set('theme-version','Chat UI: '+theme.revision+' · '+theme.status);
  }else if(classic)set('theme-version','Chat UI: bundled recovery design');
  if(last!==key){
   const previous=(manualChoice&&(select.value||selected))||s.default;
   select.replaceChildren();const catalog=s.native_catalog||{};
   if(!s.models.includes(s.default)){const o=document.createElement('option');o.value='';o.textContent='Seth.main · waiting for installation';select.append(o);}
   const own=document.createElement('optgroup');own.label='Seth.main · automatic current model';
   for(const [name,meta] of Object.entries(catalog)){const o=document.createElement('option');o.value=name;o.textContent=meta.label+(meta.ready?'':' · not installed');o.disabled=!meta.ready;own.append(o);}
   select.append(own);
   const external=document.createElement('optgroup');external.label='External models · not Seth.main';
   for(const name of s.models){if(name in catalog)continue;const o=document.createElement('option');o.value=name;o.textContent=name;external.append(o);}
   if(external.children.length)select.append(external);
   if(s.models.includes(previous))select.value=previous;else if(s.models.includes(s.default))select.value=s.default;else select.value='';last=key;
  }
  connected=true;selected=select.value;const meta=(s.native_catalog||{})[selected],native=!!meta;available=native?!!meta.ready:!!selected&&!!s.reachable;busy=!!s.busy;
  const loaded=s.loaded.includes(selected);
  document.body.dataset.runtime=s.busy?'busy':available?'ready':'offline';
  set('engine',native||!selected?'SETH / MAIN':'EXTERNAL MODEL');
  set('running',s.busy?'Generating response':!selected?(update.working?'Installing / checking Seth':'Native unavailable · see model status'):native?(meta.ready?'Native checkpoint available':'Native unavailable'):s.reachable===null?'Checking local service':!s.reachable?'Ollama unavailable':loaded?'Model loaded · idle':'Model not loaded');
  set('mode-detail',!selected?'Seth.main will be selected automatically after validation.':native?(meta.kind==='reading'?'Experimental multiple-choice code prediction (A/B/C/D).':meta.kind==='adaptive'?'Experimental routed code completion, not conversational.':'Automatically tracks the published Seth.main checkpoint. Experimental text completion.'):'External conversational model; not Seth.main.');
  set('cpu',!selected?'Not measured':native?'Not measured for native':s.cpu_pct===null?'Unavailable':s.cpu_pct+'%');
  set('context',s.model!==selected||s.context_pct===null?'Not measured':s.context_pct+'%');
  set('error',s.error||'');
  const mkey=JSON.stringify(s.messages);
  if(mkey!==messageKey){
   const follow=log.children.length===0||log.scrollHeight-log.scrollTop-log.clientHeight<48;
   const oldScroll=log.scrollTop;
   log.replaceChildren();for(const m of s.messages){const a=document.createElement('article');a.className=m.role==='user'?'user':'assistant';const b=document.createElement('b');b.textContent=m.role==='user'?'You':(s.native_catalog||{})[s.model]?'Seth Native · '+s.native_catalog[s.model].label:'External · Ollama';const p=document.createElement('p');p.textContent=m.content;a.append(b,p);log.append(a);}
   messageKey=mkey;log.scrollTop=follow?log.scrollHeight:oldScroll;
  }
  select.disabled=s.busy;send.disabled=submitting||busy||!available||!selected||!input.value.trim();
  send.textContent=s.busy?'Thinking…':'Transmit ↑';
 }catch(e){connected=false;available=false;document.body.dataset.runtime='offline';set('running','Local chat connection unavailable');send.disabled=true;}
 finally{loading=false;}
}
input.addEventListener('input',()=>{send.disabled=submitting||busy||!connected||!available||!input.value.trim()||!select.value;});
select.addEventListener('change',()=>{manualChoice=true;selected=select.value;available=false;send.disabled=true;refresh();});
input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!send.disabled)by('chat-form').requestSubmit();}});
by('chat-form').addEventListener('submit',async e=>{
 e.preventDefault();if(send.disabled)return;const prompt=input.value.trim();if(!prompt)return;submitting=true;send.disabled=true;
 try{const r=await fetch('/local-chat.json',{method:'POST',headers:{'Content-Type':'application/json','X-Seth-Chat':token},body:JSON.stringify({model:select.value,prompt})});const x=await r.json();if(!r.ok){set('error',x.error||'Request unavailable');return;}if(input.value.trim()===prompt)input.value='';}
 catch(e){set('error','Local request unavailable.');}finally{submitting=false;refresh();}
});
refresh();setInterval(refresh,1500);
})();"""


def chat_document(token, classic=False, theme=None):
    theme = theme or {}
    initial_css = '' if classic else theme.get('css', '')
    initial_digest = '' if classic else theme.get('digest', '')
    return ('''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Seth | Deep space</title>
<style>
:root{color-scheme:dark;--bg:#070b15;--line:#303c58;--accent:#c7c3ff;--muted:#a5b3ce;--ink:#edf2ff}
*{box-sizing:border-box}
html{min-height:100%;background:var(--bg)}
body{margin:0;min-height:100vh;color:var(--ink);font:14px/1.6 system-ui,sans-serif;
background:radial-gradient(ellipse at 18% 3%,#33214e 0%,transparent 43%),radial-gradient(ellipse at 87% 18%,#142b48 0%,transparent 47%),#070b15;background-attachment:fixed}
body::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:0;opacity:.55;
background-image:radial-gradient(1px 1px at 14px 21px,#d9e1ff 90%,transparent),radial-gradient(1px 1px at 91px 67px,#9cb7ed 90%,transparent),radial-gradient(1px 1px at 159px 28px,#f0e3ff 90%,transparent);
background-size:187px 139px,233px 193px,293px 257px}
main{position:relative;z-index:1;max-width:1020px;margin:auto;padding:28px 28px 34px}
.top{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:30px}
a{color:var(--accent);text-decoration:none}
.back{display:inline-flex;align-items:center;gap:8px;border:1px solid #485674;background:#121c2ed9;padding:8px 14px;border-radius:10px;font-size:12px;font-weight:600}
.back:hover{background:#26344d;border-color:#a89fef}
.signal{font-size:10px;font-weight:650;letter-spacing:.14em;color:#b1c0d9}
.hero{display:flex;align-items:center;gap:20px;margin-bottom:26px}
.orbit{width:75px;height:75px;flex:none;border-radius:50%;position:relative;display:grid;place-items:center;border:1px solid #8274bd;background:radial-gradient(circle,#e0d6ff 0%,#9686e6 8%,#3c3478 24%,#111a35 51%,#0b1225 66%);box-shadow:0 0 36px #9788ff40,inset 0 0 15px #c6bbff35}
.orbit::after{content:"";position:absolute;inset:12px -8px;border:1px solid #b6a5f5aa;border-radius:50%;transform:rotate(-34deg)}
.eyebrow{font-size:10px;letter-spacing:.19em;font-weight:700;color:#b7afea;margin:0}
h1{font-size:clamp(30px,5vw,43px);letter-spacing:-.05em;line-height:1.1;margin:4px 0 8px}
.status{color:var(--muted);font-size:12px;margin:0;max-width:660px}
.deck{border:1px solid #34405c;border-radius:20px;background:#0e1525e8;box-shadow:0 24px 80px #0006;overflow:hidden}
.controls{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:16px 20px;background:linear-gradient(110deg,#1b2138,#101a2b);border-bottom:1px solid var(--line)}
.controls label{display:block;font-size:10px;text-transform:uppercase;letter-spacing:.12em;color:var(--muted);margin-bottom:5px}
.model-control{min-width:0;flex:1}
select,textarea,button{font:inherit;color:inherit}
select{width:min(100%,420px);max-width:100%;background:#121b2e;border:1px solid #46516e;border-radius:9px;padding:10px 12px}
.runtime{display:flex;align-items:center;gap:8px;font-size:11px;max-width:220px;color:#c1cbe3}
.dot{width:8px;height:8px;flex:none;border-radius:50%;background:#8a92ac;box-shadow:0 0 8px #a2a8c288}
body[data-runtime=ready] .dot{background:#88e0c1;box-shadow:0 0 12px #82f2c5}
body[data-runtime=busy] .dot{background:#c6a6ff;box-shadow:0 0 14px #c6a6ff;animation:pulse 1.6s ease-in-out infinite}
body[data-runtime=offline] .dot{background:#c59a9d}
@keyframes pulse{50%{opacity:.45}}
.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:var(--line);border-bottom:1px solid var(--line)}
.metrics div{padding:12px 16px;background:#111a2b;min-width:0}
.metrics small{display:block;color:var(--muted);font-size:10px;letter-spacing:.04em;margin-bottom:3px}
.metrics b{font-size:13px;font-weight:600;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
#messages{min-height:250px;height:clamp(250px,42vh,620px);overflow:auto;overscroll-behavior:contain;padding:20px 24px;scrollbar-width:thin}
#messages:empty::before{content:"No transmissions yet. A quiet corner of the universe.";display:grid;place-items:center;height:100%;color:#91a0bd;font-size:13px;text-align:center}
article{padding:13px 17px;border-radius:16px 16px 16px 4px;max-width:85%;width:fit-content;margin:10px 0;background:#1b2940;border:1px solid #354663;overflow-wrap:anywhere}
article.user{margin-left:auto;border-radius:16px 16px 4px 16px;background:linear-gradient(140deg,#41335f,#282b50);border-color:#67568e}
article b{font-size:11px;color:#d4ceff;letter-spacing:.03em}
article p{white-space:pre-wrap;margin:5px 0 0;line-height:1.65}
.composer{padding:16px 20px 10px;border-top:1px solid var(--line);background:#101827}
form{display:flex;align-items:flex-end;gap:10px}
textarea{flex:1;min-width:0;resize:vertical;min-height:72px;max-height:220px;background:#0b1221;border:1px solid #3b4a66;border-radius:13px;padding:13px 15px}
textarea::placeholder{color:#929fba}
button{min-height:46px;border:1px solid #9587cc;background:linear-gradient(135deg,#6b58a6,#404773);border-radius:12px;padding:10px 18px;cursor:pointer;font-weight:650;white-space:nowrap;box-shadow:0 3px 16px #8273c83d;transition:transform .18s,background .18s,box-shadow .18s}
button:hover:not(:disabled){transform:translateY(-1px);background:#7765b4;box-shadow:0 4px 20px #a292ef55}
button:active:not(:disabled){transform:translateY(1px)}
button:disabled{opacity:.45;cursor:default;box-shadow:none}
a:focus-visible,button:focus-visible,select:focus-visible,textarea:focus-visible{outline:2px solid #c8c1ff;outline-offset:3px}
#error{color:#f5b7b7;min-height:18px;font-size:12px;margin:6px 0 0}
.hint{font-size:10px;color:#a1aec8;margin:4px 0}
.foot{margin-top:14px;text-align:center;font-size:11px;color:#a0acc4}
@media(max-width:650px){main{padding:18px 13px}.hero{gap:14px}.orbit{width:55px;height:55px}.top{margin-bottom:20px}.controls{flex-wrap:wrap;padding:12px}.metrics div{padding:9px}.metrics b{font-size:11px}#messages{padding:12px;max-height:50vh}article{max-width:95%}.composer{padding:12px}button{padding:10px 12px}.signal{font-size:9px}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style><style id="live-chat-theme">''' + initial_css + '''</style></head><body data-runtime="offline" data-theme-digest="''' + html.escape(initial_digest, quote=True) + '''" data-classic="''' + ('1' if classic else '0') + '''" data-token="''' + html.escape(token, quote=True) + '''"><main>
<div class="top"><a class="back" href="/">← Waypoint</a><span class="signal">PRIVATE LOCAL CHANNEL</span></div>
<div class="hero"><div class="orbit" aria-hidden="true"></div><div><p class="eyebrow" id="engine">SETH / MAIN</p><h1>Talk to Seth.</h1><p class="status">Your local intelligence, in its own corner of the universe.</p></div></div>
<section class="deck" aria-label="Local chat">
<div class="controls"><div class="model-control"><label for="model">Intelligence core</label><select id="model"></select><p id="mode-detail" class="hint" aria-live="polite"></p><p id="model-update" class="hint" role="status">Checking model updates…</p><p id="model-revision" class="hint"></p></div><div class="runtime"><span class="dot" aria-hidden="true"></span><b id="running">Checking…</b></div></div>
<div class="metrics"><div><small>Ollama CPU · whole laptop</small><b id="cpu">Unavailable</b></div><div><small>Context · last response estimate</small><b id="context">Not measured</b></div><div><small>Transport</small><b>Local only</b></div></div>
<div id="messages" role="log" aria-label="Local conversation"></div>
<div class="composer"><form id="chat-form"><textarea id="prompt" rows="3" maxlength="4000" placeholder="Send a transmission to your local AI…" aria-label="Message Seth"></textarea><button id="send" type="submit" disabled>Transmit ↑</button></form><p class="hint">Enter to send · Shift + Enter for a new line</p><p id="error" role="status"></p></div>
</section><p class="foot">Seth.main automatically tracks its published general checkpoint; one previous website-managed model is retained for recovery. External models support conversation. Local process memory only; no GitHub or Dropbox chat export. Native workload is not yet measured.</p><p class="foot"><span id="theme-version">Chat UI: bundled</span> · <a href="/chat?classic=1">Recovery design</a> · <a href="/chat">Live design</a></p>
</main><script>''' + CHAT_SCRIPT + '</script></body></html>').encode()



def allowed_local_hosts(port):
    # Explicit opt-in for a locally mapped domain. The listener remains loopback-only.
    hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
    if os.environ.get('SETH_LOCAL_DOMAIN') == 'reblebro4200.net':
        hosts.add('reblebro4200.net')
    return hosts


def local_request_allowed(headers, port):
    """Reject ambiguous hosts, browser cross-site requests and foreign origins."""
    hosts = headers.get_all('Host', [])
    if len(hosts) != 1 or hosts[0] not in allowed_local_hosts(port):
        return False
    sites = headers.get_all('Sec-Fetch-Site', [])
    if len(sites) > 1 or (sites and sites[0] not in ('same-origin', 'none')):
        return False
    origins = headers.get_all('Origin', [])
    return len(origins) <= 1 and (not origins or origins[0] == 'http://' + hosts[0])


def valid_chat_token(headers, token):
    values = headers.get_all('X-Seth-Chat', [])
    return len(values) == 1 and secrets.compare_digest(values[0].encode('utf-8'), token.encode('ascii'))


def serve(folder, path, port):
    state = {'status': 'Starting', 'health': {}}
    website = WebsiteTheme()
    frontend = WebsiteFrontend()
    chat = LocalChat()
    chat_theme = ChatTheme()
    model_update = ModelUpdate()
    # Local checks run separately from HTTP requests; one health worker at a time.
    health_stop = threading.Event()
    def health_worker():
        while not health_stop.is_set():
            try:
                state['health'] = local_health()
            except (OSError, ValueError, subprocess.SubprocessError):
                state['health'] = {'Website': 'Local health unavailable'}
            health_stop.wait(30)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def send_response(self, code, message=None):
            # Do not advertise the Python or HTTP server implementation.
            self.send_response_only(code, message)
            self.send_header('Date', self.date_time_string())

        def end_headers(self):
            # Apply to success, errors, HTML and API responses alike.
            self.send_header('Cache-Control', 'no-store, max-age=0')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('X-DNS-Prefetch-Control', 'off')
            self.send_header('X-Robots-Tag', 'noindex, nofollow, noarchive')
            self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), hid=(), browsing-topics=()')
            # Preserve the deliberately sandboxed first-party frontend iframe.
            frame = getattr(self, 'path', '').partition('?')[0] == '/website-ui.html'
            self.send_header('X-Frame-Options', 'SAMEORIGIN' if frame else 'DENY')
            if not frame:
                self.send_header('Cross-Origin-Opener-Policy', 'same-origin')
            super().end_headers()

        def respond(self, body, content_type, policy, code=200):
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Content-Security-Policy', policy)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def send_error(self, code, message=None, explain=None):
            # Do not reflect URLs, malformed headers, methods or exception text.
            self.close_connection = True
            self.respond(b'Request unavailable.', 'text/plain; charset=utf-8',
                         "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'", code)

        def do_POST(self):
            host = self.headers.get('Host')
            if (not local_request_allowed(self.headers, self.server.server_port)
                    or self.headers.get('Origin') != 'http://' + host
                    or not valid_chat_token(self.headers, chat.token)):
                self.send_error(403); return
            if self.path != '/local-chat.json' or self.headers.get_content_type() != 'application/json':
                self.send_error(404); return
            try:
                lengths = self.headers.get_all('Content-Length', [])
                if (self.headers.get_all('Transfer-Encoding', []) or len(lengths) != 1
                        or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 8):
                    raise ValueError('invalid request framing')
                n = int(lengths[0])
                if not 1 <= n <= CHAT_LIMIT:
                    raise ValueError('invalid request size')
                raw = self.rfile.read(n)
                if len(raw) != n:
                    raise ValueError('incomplete request')
                obj = json.loads(raw)
                if type(obj) is not dict or set(obj) != {'model', 'prompt'}:
                    raise ValueError('invalid chat request')
                chat.submit(obj['model'], obj['prompt'])
                result, code = {'accepted': True}, 202
            except (ValueError, RecursionError, OSError):
                result, code = {'error': 'Request unavailable: check model, service status, or active response.'}, 400
            body = json.dumps(result).encode()
            self.respond(body, 'application/json; charset=utf-8',
                         "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'", code)

        def do_GET(self):
            if not local_request_allowed(self.headers, self.server.server_port):
                self.send_error(403); return
            if len(self.path) > 2048 or not self.path.startswith('/') or self.path.startswith('//'):
                self.send_error(400); return
            route, _, query = self.path.partition('?')
            if route == '/chat':
                chat.probe()
                theme = chat_theme.snapshot()
                policy = ("default-src 'none'; style-src 'unsafe-inline'; connect-src 'self'; "
                          "script-src 'sha256-" + script_hash(CHAT_SCRIPT) + "'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                self.respond(chat_document(chat.token, classic=query == 'classic=1', theme=theme), 'text/html; charset=utf-8', policy)
                return
            if route == '/local-chat-state.json':
                if not valid_chat_token(self.headers, chat.token):
                    self.send_error(403); return
                data = chat.state()
                data['chat_theme'] = chat_theme.snapshot()
                data['model_update'] = model_update.snapshot()
                self.respond(json.dumps(data).encode(), 'application/json; charset=utf-8', "default-src 'none'; frame-ancestors 'none'")
                return
            if route not in ('/', '/activity', '/history.json', '/status.json', '/website-ui.html', '/website-state.json'):
                self.send_error(404); return
            try:
                params = parse_qs(query, keep_blank_values=True, max_num_fields=8)
            except ValueError:
                self.send_error(400); return
            if route == '/website-ui.html':
                rev = params.get('rev', [''])
                bundle = frontend.bundle_for(rev[0]) if len(rev) == 1 else None
                if bundle is None:
                    self.send_error(404); return
                policy = ("sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; "
                          "script-src 'sha256-" + script_hash(bundle['script']) + "'; "
                          "frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
                self.respond(frontend_document(bundle), 'text/html; charset=utf-8', policy)
                return
            if route == '/website-state.json':
                try:
                    offset = archive_offset(params)
                    views = params.get('view', ['live'])
                    if len(views) != 1 or views[0] not in ('live', 'archive', 'activity'):
                        raise ValueError('invalid view')
                    view = views[0]
                except ValueError:
                    self.send_error(400); return
                current, digest, update_status, _ = frontend.snapshot()
                rows = [] if view == 'activity' else history(path, limit=51, offset=offset)
                data = {'status': state['status'], 'health': state['health'], 'history': rows[:50],
                        'more': len(rows)>50, 'offset': offset,
                        'hours': hourly_activity(activity_rows()) if view == 'activity' else [],
                        'digest': digest, 'revision': current['revision'] if current else 'none',
                        'update_status': update_status, 'local_chat': chat.telemetry(),
                        'model_update': model_update.snapshot()}
                self.respond(json.dumps(data).encode(), 'application/json; charset=utf-8',
                             "default-src 'none'; frame-ancestors 'none'")
                return
            if route in ('/', '/activity') and params.get('classic') != ['1']:
                try:
                    offset = archive_offset(params) if params.get('history') == ['1'] else 0
                except ValueError:
                    self.send_error(400); return
                current, digest, update_status, fetching = frontend.snapshot()
                if current is not None:
                    view = 'activity' if route == '/activity' else ('archive' if params.get('history') == ['1'] else 'live')
                    policy = ("default-src 'none'; style-src 'unsafe-inline'; connect-src 'self'; frame-src 'self'; "
                              "script-src 'sha256-" + script_hash(HOST_SCRIPT) + "'; "
                              "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                    self.respond(frontend_host(digest, view, offset), 'text/html; charset=utf-8', policy)
                    return
                if fetching:
                    self.respond(pending_frontend(), 'text/html; charset=utf-8',
                                 "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                    return
            is_json = route in ('/history.json', '/status.json')
            data = {'status': state['status'], 'health': state['health']}
            if route == '/history.json':
                data['history'] = history(path)
            if is_json:
                body = json.dumps(data).encode()
            elif route == '/activity':
                try:
                    values = parse_qs(query, keep_blank_values=True, max_num_fields=8)
                    raw = values.get('hour', [None])
                    if len(raw) != 1 or (raw[0] is not None and (not raw[0].isascii() or not raw[0].isdigit() or len(raw[0]) > 12)):
                        raise ValueError('invalid hour')
                    selected = int(raw[0]) if raw[0] is not None else None
                except ValueError:
                    self.send_error(400); return
                theme, theme_status = (DEFAULT_THEME, update_status) if params.get('classic') != ['1'] else website.refresh()
                body = render_activity(activity_rows(), state['health'], selected, theme, theme_status)
            else:
                try:
                    values = parse_qs(query, keep_blank_values=True, max_num_fields=8)
                    live = values.get('history') != ['1']
                    raw = values.get('offset', ['0'])
                    if len(raw) != 1 or not raw[0].isascii() or not raw[0].isdigit() or len(raw[0]) > 4:
                        raise ValueError('invalid offset')
                    offset = int(raw[0]) if not live else 0
                    if offset >= KEEP or offset % 50:
                        raise ValueError('invalid offset')
                except ValueError:
                    self.send_error(400); return
                rows = history(path, limit=51, offset=offset)
                theme, theme_status = (DEFAULT_THEME, update_status) if params.get('classic') != ['1'] else website.refresh()
                body = render(rows[:50], state['status'], state['health'], live=live,
                              theme=theme, theme_status=theme_status, offset=offset, more=len(rows)>50)
            self.respond(body, 'application/json; charset=utf-8' if is_json else 'text/html; charset=utf-8',
                         "default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-" + MAILBOX_SCRIPT_HASH + "'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    class LocalServer(HTTPServer):
        def get_request(self):
            conn, addr = super().get_request(); conn.settimeout(2); return conn, addr
    with LocalServer(('127.0.0.1', port), Handler) as server:
        server.timeout = 1
        deadline = 0
        frontend.refresh()
        chat_theme.refresh()
        threading.Thread(target=health_worker, daemon=True).start()
        print(f'Collaboration room: http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            while True:
                frontend.refresh()
                model_update.refresh()
                if time.monotonic() >= deadline:
                    state['status'] = collect(folder, path)
                    deadline = time.monotonic() + 10
                server.handle_request()
        finally:
            health_stop.set()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--folder', type=Path, default=Path.home() / 'Dropbox/Seth-Bridge')
    p.add_argument('--db', type=Path, default=Path.home() / '.local/state/seth-room/history.sqlite')
    p.add_argument('--port', type=int, default=8766)
    a = p.parse_args()
    if not 1024 <= a.port <= 65535:
        p.error('port must be between 1024 and 65535')
    serve(a.folder, a.db, a.port)


if __name__ == '__main__':
    main()
