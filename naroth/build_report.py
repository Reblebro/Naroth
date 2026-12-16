"""Summarize a user-selected compiler log; never execute a build or remote command."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

from report_bridge import PROJECT, encode, publish, revision

MAX_BYTES = 16 * 1024 * 1024
MAX_LOCATIONS = 128
MAX_LINE = 16384
ANSI = re.compile(r'\x1b\[[0-9;]*m')
GCC = re.compile(r'^(.+?):([0-9]{1,9})(?::([0-9]{1,9}))?:\s*(fatal error|error|warning|note):\s*(.*)$')
MSVC = re.compile(r'^\s*(?:\d+>)?(.+?)\(([0-9]{1,9})(?:,([0-9]{1,9}))?\)\s*:\s*(fatal error|error|warning|note)\s*([A-Z]+\d+)?\s*:\s*(.*)$', re.I)
LINK = re.compile(r'undefined reference to|unresolved external symbol|duplicate symbol|multiple definition of|cannot find -l|cannot open input file|linker command failed|ld returned [1-9]|(?:^|\s)(?:fatal error|error) LNK\d+:', re.I)
RELATIVE = re.compile(r'(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.(?:c|cc|cpp|cxx|h|hh|hpp|hxx|inl)$', re.I)


def read_log(path):
    p = Path(path).expanduser()
    if stat.S_ISLNK(os.lstat(p).st_mode):
        raise ValueError('build log must not be a symbolic link')
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NONBLOCK | getattr(os, 'O_NOFOLLOW', 0)), 'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError('build log must be a regular file')
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('build log exceeds 16 MiB')
    return raw


def source_location(value, repo):
    """Only existing selected-repo source paths; never export host paths."""
    try:
        root = Path(repo).resolve(strict=True)
        p = Path(value)
        if not p.is_absolute():
            # Reject traversal and foreign absolute paths even on Linux.
            if '\\' in value or any(x == '..' for x in p.parts):
                return None
            p = root / p
        p = p.resolve(strict=True)
        rel = p.relative_to(root).as_posix()
        if not p.is_file() or not RELATIVE.fullmatch(rel):
            return None
        if any(x.startswith('.') for x in Path(rel).parts):
            return None
        return rel
    except (OSError, ValueError, RuntimeError):
        return None


def classify(message, kind):
    if LINK.search(message): return 'linker'
    s = message.lower()
    if 'no such file or directory' in s or 'file not found' in s or 'cannot open include file' in s:
        return 'missing_file'
    if 'not declared' in s or 'undeclared identifier' in s or 'use of undeclared' in s:
        return 'undeclared_name'
    if 'no matching function' in s or 'no instance of overloaded' in s or 'no overloaded function' in s:
        return 'overload'
    if 'cannot convert' in s or 'invalid conversion' in s or 'incompatible' in s:
        return 'type_mismatch'
    if 'expected' in s or 'syntax error' in s: return 'syntax'
    return 'other_' + kind.replace(' ', '_')


def analyze(raw, repo=None, locations=False):
    kinds, categories = Counter(), Counter()
    events = []
    skipped = 0
    lines = raw.decode('utf-8', errors='replace').splitlines()
    for number, line in enumerate(lines, 1):
        if len(line) > MAX_LINE:
            skipped += 1
            continue
        line = ANSI.sub('', line)
        gcc = GCC.match(line)
        msvc = None if gcc else MSVC.match(line)
        if gcc or msvc:
            match = gcc or msvc
            file, row, col, kind = match.group(1, 2, 3, 4)
            kind = kind.lower()
            message = match.group(5 if gcc else 6)
            category = classify(message, kind)
        elif LINK.search(line):
            file = row = col = None
            kind, category = 'linker', 'linker'
        else:
            continue
        kinds[kind] += 1
        categories[category] += 1
        if len(events) < MAX_LOCATIONS:
            event = {'log_line': number, 'kind': kind, 'category': category}
            if locations and file is not None:
                rel = source_location(file, repo)
                if rel:
                    event.update(source=rel, line=int(row))
                    if col: event['column'] = int(col)
            events.append(event)
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw), 'lines': len(lines),
            'recognized_lines': sum(kinds.values()), 'kinds': dict(kinds), 'categories': dict(categories),
            'events': events, 'omitted_events': sum(kinds.values()) - len(events),
            'overlong_lines_skipped': skipped}


def snapshot(project, repo, log, exit_code=None, locations=False):
    if not PROJECT.fullmatch(project): raise ValueError('invalid project label')
    if exit_code is not None and not 0 <= exit_code <= 255: raise ValueError('exit code must be 0-255')
    return {'format': 'seth-build-report-v1', 'release': '0.49', 'project': project,
            'repository': revision(repo), 'reported_exit_code': exit_code,
            'diagnostics': analyze(read_log(log), repo, locations),
            'source_locations_enabled': locations,
            'scope': 'Selected existing log and current local HEAD; exit code supplied by caller, not independently observed. No build execution, raw messages, absolute paths, or proof of build revision. Zero recognized lines is not proof of success.'}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project', required=True)
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--log', type=Path, required=True)
    p.add_argument('--exit-code', type=int)
    p.add_argument('--source-locations', action='store_true', help='include existing repository-relative C/C++ source locations')
    p.add_argument('--destination', type=Path, help='existing local sync folder; omit for stdout preview')
    a = p.parse_args(argv)
    try:
        if a.destination and (a.destination / (a.project + '.json')).resolve() == a.log.resolve():
            raise ValueError('report must not replace input log')
        raw = encode(snapshot(a.project, a.repo, a.log, a.exit_code, a.source_locations))
        if a.destination:
            print(('Updated' if publish(a.destination, a.project, raw) else 'Unchanged') + ' local report: ' + a.project + '.json')
        else:
            sys.stdout.buffer.write(raw)
        return 0
    except (OSError, ValueError) as exc:
        print('Report not published: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
