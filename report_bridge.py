"""Opt-in local report export for a separately configured sync folder.
No network calls, Git writes, remote operations, or execution of project code.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

import crash_frames

MAX_REPORT = 8 * 1024 * 1024
PROJECT = re.compile(r'[a-z0-9][a-z0-9-]{0,39}', re.ASCII)
OID = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', re.ASCII)


def revision(repo):
    """Read HEAD only; never contact a remote or inspect credentials."""
    root = Path(repo).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError('repository must be a directory')
    # Ignore inherited Git overrides and user/system configuration. No remote
    # URLs, hooks, diff filters, source execution, or worktree writes are needed.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0')
    try:
        result = subprocess.run(['git', '-C', str(root), 'rev-parse', '--verify', 'HEAD'],
                                env=env, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('could not read local Git HEAD') from exc
    oid = result.stdout.strip()
    if result.returncode or not OID.fullmatch(oid):
        raise ValueError('no readable committed Git HEAD in selected directory')
    return {'head': oid, 'scope': 'Local HEAD only; not a build fingerprint, worktree status, or proof of remote synchronization.'}


def summary(report):
    d = report['current']
    counts = Counter()
    for g in d['groups']:
        counts[g['kind']] += g['count']
    # No arbitrary message text, tags, paths, module names, register values,
    # source, or excerpts in the default synchronized report.
    out = {k: d[k] for k in ('sha256', 'bytes', 'lines', 'matched_lines', 'unique_groups', 'stack_frame_lines')}
    out['kinds'] = dict(sorted(counts.items()))
    out['event_locations'] = [{k: g[k] for k in ('kind', 'count', 'first_line', 'last_line')} for g in d['groups']]
    out['recognized_level_lines'] = d['coverage']['recognized_level_lines']
    out['low_address_faults'] = d['berberis_low_address_faults']['count']
    out['native_frame_count'] = d['native_frames']['parsed_native_frames']
    out['scope'] = 'Heuristic counts and first/last line positions, not unique crashes or root cause; no raw log excerpts.'
    return out


def snapshot(project, log=None, repo=None, include_evidence=False):
    if not PROJECT.fullmatch(project):
        raise ValueError('project label must be 1-40 lowercase letters, digits or hyphens')
    if log is None and repo is None:
        raise ValueError('select --log and/or --repo')
    if include_evidence and log is None:
        raise ValueError('--include-evidence requires --log')
    out = {'format': 'seth-report-bridge-v1', 'release': '0.49', 'project': project,
           'scope': 'User-selected local evidence; no source changes, remote Git access, or automatic code execution.',
           'evidence_mode': 'excerpts' if include_evidence else 'summary'}
    if repo is not None:
        out['repository'] = revision(repo)
    if log is not None:
        r = crash_frames.report(log)
        out['diagnostics'] = r if include_evidence else summary(r)
    return out


def encode(report):
    raw = (json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True) + '\n').encode()
    if len(raw) > MAX_REPORT:
        raise ValueError('report exceeds 8 MiB')
    return raw


def publish(directory, project, raw):
    if not PROJECT.fullmatch(project) or len(raw) > MAX_REPORT:
        raise ValueError('invalid report label or size')
    directory = Path(directory).expanduser().resolve(strict=True)
    if not directory.is_dir():
        raise ValueError('sync destination must be an existing directory')
    target = directory / (project + '.json')
    try:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        pass
    else:
        with os.fdopen(fd, 'rb') as old:
            if not stat.S_ISREG(os.fstat(old.fileno()).st_mode):
                raise ValueError('existing report is not a regular file')
            if old.read(MAX_REPORT + 1) == raw:
                return False
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix='.seth-', suffix='.tmp', delete=False) as f:
            tmp = Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
        return True
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project', required=True)
    p.add_argument('--log', type=Path)
    p.add_argument('--repo', type=Path)
    p.add_argument('--destination', type=Path, help='existing local sync folder; omit for preview on stdout')
    p.add_argument('--include-evidence', action='store_true', help='include raw diagnostic excerpts and local paths; review preview first')
    p.add_argument('--watch', type=int, metavar='SECONDS', help='repeat while this process runs; minimum 30 seconds')
    a = p.parse_args(argv)
    if a.watch is not None and (a.destination is None or not 30 <= a.watch <= 3600):
        p.error('--watch needs --destination and a 30-3600 second interval')
    # Watch mode is summary-only to avoid unexpectedly synchronizing new raw text.
    if a.watch is not None and a.include_evidence:
        p.error('automatic watch exports summary only; publish reviewed excerpts separately')
    if a.destination is not None and a.log is not None and PROJECT.fullmatch(a.project):
        target = a.destination.expanduser() / (a.project + '.json')
        if target.resolve() == a.log.expanduser().resolve():
            p.error('report destination must not be the selected input log')
    try:
        while True:
            try:
                raw = encode(snapshot(a.project, a.log, a.repo, a.include_evidence))
                if a.destination is None:
                    sys.stdout.buffer.write(raw)
                elif publish(a.destination, a.project, raw):
                    print(f'Updated local report: {a.project}.json', flush=True)
                elif a.watch is None:
                    print(f'Unchanged local report: {a.project}.json', flush=True)
            except (OSError, ValueError) as e:
                print(f'Report not published: {e}', file=sys.stderr, flush=True)
                if a.watch is None:
                    return 2
            if a.watch is None:
                return 0
            time.sleep(a.watch)
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
