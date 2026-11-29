"""Loopback-only mailbox journal. Messages are evidence, never executable."""
import argparse
import contextlib
import hashlib
import html
import json
import os
import sqlite3
import stat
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


def render(rows, status):
    esc = lambda v: html.escape(str(v))
    blocks = []
    for row in rows:
        stamp = datetime.fromtimestamp(row['observed']).astimezone().strftime('%b %d %I:%M:%S %p %Z')
        blocks.append('<h2>' + esc(stamp) + ' · observed locally</h2>')
        for sender, body in row['messages']:
            cls = 'incoming' if sender == 'GitHub inbox note' else 'reply'
            blocks.append(f'<article class="{cls}"><b>{esc(sender)}</b><p>{esc(body)}</p></article>')
    return ('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="10"><title>Seth | Collaboration room</title><style>body{margin:0;background:#14151d;color:#e6e8f0;font:16px system-ui}main{max-width:760px;margin:auto;padding:24px}h1{font-size:26px}h2{font-size:12px;color:#b6b9c8;font-weight:normal}article{padding:14px 18px;margin:12px 0;border-radius:16px;max-width:86%;overflow-wrap:anywhere}article p{white-space:pre-wrap;margin:8px 0 0}.incoming{margin-left:auto;background:#342b50}.reply{background:#232a39}.status{color:#bfc7d8;font-size:14px}b{font-size:13px;color:#d0c4ff}</style><main><h1>Seth / Collaboration room</h1><p class="status">''' + esc(status) + '''</p><p class="status">Read-only mailbox history. Newest first. Refreshes every 10 seconds. No live model conversation or remote execution.</p>''' + (''.join(blocks) or '<p>No receipts recorded yet.</p>') + '</main></html>').encode()


def serve(folder, path, port):
    state = {'status': 'Starting'}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            valid = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') not in valid:
                self.send_error(403); return
            if self.path.partition('?')[0] not in ('/', '/history.json'):
                self.send_error(404); return
            rows = history(path)
            is_json = self.path.partition('?')[0] == '/history.json'
            body = json.dumps({'status': state['status'], 'history': rows}).encode() if is_json else render(rows, state['status'])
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
    with LocalServer(('127.0.0.1', port), Handler) as server:
        server.timeout = 1
        deadline = 0
        print(f'Collaboration room: http://127.0.0.1:{server.server_port}/', flush=True)
        while True:
            if time.monotonic() >= deadline:
                state['status'] = collect(folder, path)
                deadline = time.monotonic() + 10
            server.handle_request()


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
