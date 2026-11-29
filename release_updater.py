"""Automatically stage explicitly announced Seth updates; never execute downloads."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import tempfile
import time
import zipfile

REPO = 'repos/Reblebro/Seth'
CHANNEL = REPO + '/contents/collaboration/update-channel.json?ref=main'
MAX = 128 * 1024 * 1024
VERSION = re.compile(r'v0\.(0|[1-9][0-9]{0,5})', re.ASCII)
OID = re.compile(r'[0-9a-f]{40}', re.ASCII)
SHA = re.compile(r'sha256:[0-9a-f]{64}', re.ASCII)


def version(v):
    if type(v) is not str or not VERSION.fullmatch(v):
        raise ValueError('invalid version')
    return int(v[3:])


def channel(data):
    if type(data) is not dict or set(data) != {'format', 'version', 'commit'} or data['format'] != 'seth-update-v1':
        raise ValueError('invalid update announcement')
    version(data['version'])
    if type(data['commit']) is not str or not OID.fullmatch(data['commit']):
        raise ValueError('invalid commit')
    return data


def asset(release, minimum):
    if type(release) is not dict or release.get('draft') is not False or release.get('prerelease') is not False:
        return None
    tag = release.get('tag_name')
    try:
        if version(tag) < minimum:
            return None
    except ValueError:
        return None
    matches = []
    for a in release.get('assets', []):
        name = a.get('name', '')
        if type(name) is str and re.fullmatch(r'Seth-Native-' + re.escape(tag) + r'(?:-[A-Za-z0-9-]+)?\.zip', name):
            matches.append(a)
    if len(matches) != 1:
        return None
    a = matches[0]
    if type(a.get('id')) is not int or a['id'] <= 0 or type(a.get('size')) is not int or not 0 < a['size'] <= MAX:
        return None
    if type(a.get('digest')) is not str or not SHA.fullmatch(a['digest']):
        return None
    return dict(a, tag=tag)


def gh_json(endpoint):
    r = subprocess.run(['gh', 'api', '--hostname', 'github.com', '--method', 'GET', endpoint],
                       capture_output=True, timeout=30, check=True, cwd=Path.home())
    if len(r.stdout) > 1024 * 1024:
        raise ValueError('metadata too large')
    return json.loads(r.stdout)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def atomic_json(path, data):
    fd, tmp = tempfile.mkstemp(prefix='.status-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f, indent=2)
            f.write('\n')
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def download(endpoint, target, expected=None, size=None):
    if target.is_symlink():
        raise ValueError('unexpected symlink')
    if target.is_file() and expected and target.stat().st_size == size and digest(target) == expected:
        return 'already verified'
    fd, tmp = tempfile.mkstemp(prefix='.download-', dir=target.parent)
    tmp = Path(tmp)
    try:
        def limit():
            resource.setrlimit(resource.RLIMIT_FSIZE, (MAX, MAX))
        with os.fdopen(fd, 'wb') as f:
            subprocess.run(['gh', 'api', '--hostname', 'github.com', '--method', 'GET', '-H', 'Accept: application/octet-stream', endpoint],
                           stdout=f, stderr=subprocess.DEVNULL, timeout=180, check=True, cwd=Path.home(), preexec_fn=limit)
        if not 0 < tmp.stat().st_size <= MAX or not zipfile.is_zipfile(tmp):
            raise ValueError('not a bounded ZIP archive')
        if size is not None and tmp.stat().st_size != size:
            raise ValueError('asset size mismatch')
        if expected and digest(tmp) != expected:
            raise ValueError('asset digest mismatch')
        os.replace(tmp, target)
        return 'downloaded'
    finally:
        tmp.unlink(missing_ok=True)


def poll(root, installed):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    status = {'checked_utc': int(time.time()), 'installed_baseline': 'v0.' + str(installed),
              'state': 'checking', 'activated': False}
    try:
        envelope = gh_json(CHANNEL)
        if envelope.get('encoding') != 'base64' or envelope.get('type') != 'file':
            raise ValueError('invalid announcement envelope')
        announced = channel(json.loads(base64.b64decode(''.join(envelope['content'].split()), validate=True)))
        status['announced'] = announced
        try:
            rel = gh_json(REPO + '/releases/latest')
        except subprocess.CalledProcessError:
            rel = None
        a = asset(rel, max(installed + 1, version(announced['version'])))
        if a:
            target = root / a['name']
            status.update(state='package staged', file=target.name, version=a['tag'])
            status['transfer'] = download(REPO + '/releases/assets/' + str(a['id']), target, a['digest'][7:], a['size'])
            status['verification'] = 'GitHub asset SHA-256 matched; not a publisher signature'
        elif version(announced['version']) > installed:
            target = root / (announced['version'] + '-source-' + announced['commit'] + '.zip')
            if not target.exists():
                download(REPO + '/zipball/' + announced['commit'], target)
            if target.is_symlink() or not zipfile.is_zipfile(target):
                raise ValueError('invalid staged source archive')
            status.update(state='source staged', file=target.name, version=announced['version'],
                          verification='Authenticated GitHub commit-addressed snapshot; no independent asset digest')
        else:
            status['state'] = 'no newer announcement'
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, subprocess.SubprocessError) as e:
        status.update(state='check failed', error=type(e).__name__)
        status.pop('file', None)
    atomic_json(root / 'status.json', status)
    print(json.dumps(status, indent=2), flush=True)
    return 1 if status['state'] == 'check failed' else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--installed', default='v0.56')
    p.add_argument('--directory', type=Path, default=Path.home() / '.local/share/seth-updates')
    a = p.parse_args()
    return poll(a.directory, version(a.installed))


if __name__ == '__main__':
    raise SystemExit(main())
