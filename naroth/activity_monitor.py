"""Local 30-minute activity history for selected Seth collaboration reports.

No remote requests, source edits, model calls, or command execution.
Collector and viewer are separate so closing the window does not stop history.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import time
from datetime import datetime

INTERVAL = 1800
KEEP = 14 * 48
FILES = ('mailbox-receipt.json', 'anubis.json', 'scale.json', 'scale-build.json')
MAX_BYTES = 65536


def snapshot(folder):
    result = {}
    for name in FILES:
        try:
            fd = os.open(folder / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as f:
                if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                    raise ValueError('not regular')
                raw = f.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError('too large')
            obj = json.loads(raw)
            if type(obj) is not dict:
                raise ValueError('not object')
            entry = {'state': 'present', 'sha': hashlib.sha256(raw).hexdigest()}
            if name == 'mailbox-receipt.json':
                replies = obj.get('replies')
                if obj.get('format') != 'seth-receipt-v1' or type(replies) is not list:
                    raise ValueError('invalid receipt')
                entry['replies'] = sum(type(r) is dict and r.get('status') == 'ok' for r in replies)
                entry['missing'] = sum(type(r) is dict and r.get('status') == 'missing' for r in replies)
            else:
                expected = 'seth-build-report-v1' if name == 'scale-build.json' else 'seth-report-bridge-v1'
                if obj.get('format') != expected or obj.get('project') != name[:-5]:
                    raise ValueError('invalid report')
                d = obj.get('diagnostics')
                if type(d) is dict:
                    for key in ('matched_lines', 'recognized_lines'):
                        v = d.get(key)
                        if type(v) is int and 0 <= v <= 2**31 - 1:
                            entry['diagnostics'] = v
                            break
                n = obj.get('reported_exit_code')
                if type(n) is int and 0 <= n <= 255:
                    entry['exit_code'] = n
            result[name] = entry
        except FileNotFoundError:
            result[name] = {'state': 'missing'}
        except (OSError, ValueError, RecursionError):
            result[name] = {'state': 'unavailable'}
    return result


def connect(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('unexpected symlink database')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('database must be owner-only')
    else:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        os.close(fd)
    db = sqlite3.connect(path, timeout=5)
    os.chmod(path, 0o600)
    db.execute('CREATE TABLE IF NOT EXISTS slots (bucket INTEGER PRIMARY KEY, samples INTEGER NOT NULL, changes TEXT NOT NULL, snapshot TEXT NOT NULL, last_seen INTEGER NOT NULL)')
    return db


def collect(folder, path, now=None):
    now = int(time.time() if now is None else now)
    bucket = now // INTERVAL * INTERVAL
    current = snapshot(folder)
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        prev = db.execute('SELECT snapshot FROM slots WHERE last_seen <= ? ORDER BY last_seen DESC LIMIT 1', (now,)).fetchone()
        old = json.loads(prev[0]) if prev else None
        row = db.execute('SELECT samples, changes, last_seen FROM slots WHERE bucket=?', (bucket,)).fetchone()
        if row and now < row[2]:
            return
        changes = json.loads(row[1]) if row else {}
        for name in FILES:
            if old is not None and current[name] != old.get(name):
                changes[name] = changes.get(name, 0) + 1
        samples = (row[0] if row else 0) + 1
        db.execute('INSERT OR REPLACE INTO slots VALUES (?, ?, ?, ?, ?)',
                   (bucket, samples, json.dumps(changes), json.dumps(current), now))
        db.execute('DELETE FROM slots WHERE bucket < ?', (bucket - (KEEP - 1) * INTERVAL,))


def history(path):
    with connect(path) as db:
        return db.execute('SELECT bucket, samples, changes, snapshot, last_seen FROM slots ORDER BY bucket DESC LIMIT ?', (KEEP,)).fetchall()


def stamp(t):
    return datetime.fromtimestamp(t).astimezone().strftime('%m/%d %I:%M %p %Z')


def describe(row):
    bucket, samples, changes, data, seen = row
    changes, data = json.loads(changes), json.loads(data)
    lines = [stamp(bucket) + ' to ' + stamp(bucket + INTERVAL),
             'Observed samples: ' + str(samples),
             'Last observed: ' + stamp(seen)]
    if changes:
        lines.append('Report changes: ' + ', '.join(k[:-5] + ' (' + str(v) + ')' for k, v in sorted(changes.items())))
    else:
        lines.append('No report changes observed in this interval.')
    for name in FILES:
        e = data[name]
        line = name[:-5] + ': ' + e['state']
        if 'replies' in e:
            line += ' | ' + str(e['replies']) + ' OK, ' + str(e['missing']) + ' missing'
        if 'diagnostics' in e:
            line += ' | ' + str(e['diagnostics']) + ' diagnostic lines'
        if 'exit_code' in e:
            line += ' | exit ' + str(e['exit_code'])
        lines.append(line)
    lines.append('Report evidence only. Not a measure of work time or completed upgrades.')
    return '\n\n'.join(lines)


def window(path):
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title('Seth / Jarvis activity')
    root.geometry('530x410')
    root.minsize(420, 330)
    frame = ttk.Frame(root, padding=12)
    frame.pack(fill='both', expand=True)
    ttk.Label(frame, text='Seth / Jarvis | 30-minute history').pack(anchor='w')
    picker = ttk.Combobox(frame, state='readonly')
    picker.pack(fill='x', pady=8)
    label = ttk.Label(frame, text='', justify='left', wraplength=480)
    label.pack(fill='both', expand=True, anchor='nw')
    state = {'rows': [], 'bucket': None}

    def selected(_event=None):
        i = picker.current()
        if 0 <= i < len(state['rows']):
            row = state['rows'][i]
            state['bucket'] = None if i == 0 else row[0]
            label.config(text=describe(row))

    def refresh():
        try:
            rows = history(path)
            state['rows'] = rows
            picker['values'] = [stamp(r[0]) for r in rows]
            if rows:
                i = next((i for i, r in enumerate(rows) if r[0] == state['bucket']), 0)
                picker.current(i)
                label.config(text=describe(rows[i]))
            else:
                label.config(text='No observations recorded yet. Start the local collector.')
        except (OSError, sqlite3.Error):
            label.config(text='Local history unavailable.')
        root.after(5000, refresh)

    picker.bind('<<ComboboxSelected>>', selected)
    refresh()
    root.mainloop()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=('collect', 'window'))
    p.add_argument('--folder', type=Path, default=Path.home() / 'Dropbox/Seth-Bridge')
    p.add_argument('--db', type=Path, default=Path.home() / '.local/state/seth-activity/history.sqlite')
    a = p.parse_args()
    if a.mode == 'collect':
        collect(a.folder, a.db)
    else:
        window(a.db)


if __name__ == '__main__':
    main()
