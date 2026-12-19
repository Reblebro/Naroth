"""Loopback-only mailbox journal. Messages are evidence, never executable."""
import argparse
import contextlib
import hashlib
import html
import json
import os
import sqlite3
import stat
import subprocess
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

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


def history(path):
    with contextlib.closing(connect(path)) as db:
        return [{'observed': t, 'messages': json.loads(m)} for t, m in db.execute(
            'SELECT observed,messages FROM room ORDER BY id DESC LIMIT 50')]


def local_health(runner=None):
    """Local service state, never credentials or proof of cloud synchronization."""
    run = subprocess.run if runner is None else runner
    def query(unit):
        try:
            r = run(['systemctl', '--user', 'show', unit,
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
        r = run(['dropbox', 'status'], capture_output=True, text=True, timeout=3, check=False)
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
            rows = db.execute('SELECT bucket,samples,changes,snapshot,last_seen FROM slots ORDER BY bucket DESC LIMIT 48').fetchall()
        import activity_monitor
        return [activity_monitor.describe(r) for r in rows]
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        return []


def render(rows, status, health=None, activities=None, live=True):
    esc = lambda v: html.escape(str(v))
    blocks = []
    for index, row in enumerate(rows):
        if index: blocks.append('<details><summary>Earlier exchange</summary>')
        stamp = datetime.fromtimestamp(row['observed']).astimezone().strftime('%b %d %I:%M:%S %p %Z')
        blocks.append('<h2>' + esc(stamp) + ' · observed locally</h2>')
        for sender, body in row['messages']:
            cls = 'incoming' if sender == 'GitHub inbox note' else 'reply'
            blocks.append(f'<article class="{cls}"><b>{esc(sender)}</b><p>{esc(body)}</p></article>')
        if index: blocks.append('</details>')
    indicators = ''.join('<li><b>' + esc(k) + '</b>: ' + esc(v) + '</li>' for k, v in (health or {}).items())
    summaries = ''.join('<details><summary>' + esc(x.splitlines()[0]) + '</summary><p style="white-space:pre-wrap">' + esc(x) + '</p></details>' for x in (activities or []) if x)
    panels = '<section><h2>LOCAL CONNECTION STATUS</h2><ul>' + indicators + '</ul><p class="status">Local checks only; remote receipt delivery must be verified separately.</p></section><section><h2>30-MINUTE ACTIVITY HISTORY</h2>' + (summaries or '<p>No activity samples yet.</p>') + '</section>'
    return ('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">''' + ('<meta http-equiv="refresh" content="10">' if live else '') + '''<title>Seth | Collaboration room</title><style>body{margin:0;background:#10111a;color:#e6e8f0;font:16px system-ui}section{border:1px solid #34354a;border-radius:12px;margin:14px 0;padding:12px 16px}summary{cursor:pointer;color:#c6b6ff;padding:8px}a{color:#c6b6ff}article b{letter-spacing:.03em}main{max-width:760px;margin:auto;padding:24px}h1{font-size:26px}h2{font-size:12px;color:#b6b9c8;font-weight:normal}article{padding:14px 18px;margin:12px 0;border-radius:16px;max-width:86%;overflow-wrap:anywhere}article p{white-space:pre-wrap;margin:8px 0 0}.incoming{margin-left:auto;background:#342b50}.reply{background:#232a39}.status{color:#bfc7d8;font-size:14px}b{font-size:13px;color:#d0c4ff}</style><main><h1>SETH / Waypoint workspace</h1><p><a href="/">Live view</a> · <a href="/?history=1">Pause refresh / browse history</a></p><p class="status">''' + esc(status) + '''</p><p class="status">Latest exchange first. Live view refreshes every 10 seconds. Diagnostic reviews are rule-based; notes are not model conversations.</p>''' + panels + '<h2>MAILBOX HISTORY</h2>' + (''.join(blocks) or '<p>No receipts recorded yet.</p>') + '</main></html>').encode()


def serve(folder, path, port, server_factory=None, health_provider=None, clock=None, max_requests=None):
    state = {'status': 'Starting', 'health': {}}
    health_check = local_health if health_provider is None else health_provider
    now = time.monotonic if clock is None else clock
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            valid = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') not in valid:
                self.send_error(403); return
            if self.path.partition('?')[0] not in ('/', '/history.json', '/status.json'):
                self.send_error(404); return
            rows = history(path)
            route = self.path.partition('?')[0]
            is_json = route != '/'
            data = {'status': state['status'], 'health': state['health']}
            if route == '/history.json':
                data['history'] = rows
            body = json.dumps(data).encode() if is_json else render(rows, state['status'], state['health'], activity_rows(), live=self.path.partition('?')[2] != 'history=1')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8' if is_json else 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers(); self.wfile.write(body)
    class LocalServer(HTTPServer):
        def get_request(self):
            conn, addr = super().get_request(); conn.settimeout(2); return conn, addr
    factory = LocalServer if server_factory is None else server_factory
    requests = 0
    with factory(('127.0.0.1', port), Handler) as server:
        server.timeout = 1
        deadline = 0
        health_deadline = 0
        print(f'Collaboration room: http://127.0.0.1:{server.server_port}/', flush=True)
        while True:
            if now() >= deadline:
                state['status'] = collect(folder, path)
                deadline = now() + 10
            if now() >= health_deadline:
                state['health'] = health_check()
                health_deadline = now() + 30
            server.handle_request()
            requests += 1
            if max_requests is not None and requests >= max_requests:
                break
    return {'port': server.server_port, 'requests': requests,
            'status': state['status'], 'health': state['health']}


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
