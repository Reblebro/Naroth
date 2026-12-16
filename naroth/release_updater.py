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

REPO = 'repos/Reblebro/Naroth'
CHANNEL = REPO + '/contents/collaboration/update-channel.json?ref=main'
MAX = 128 * 1024 * 1024
VERSION = re.compile(r'v0\.(0|[1-9][0-9]{0,5})', re.ASCII)
OID = re.compile(r'[0-9a-f]{40}', re.ASCII)
SHA = re.compile(r'sha256:[0-9a-f]{64}', re.ASCII)
ENDPOINT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._~/?=&%+,:@-]{0,511}', re.ASCII)


def check_endpoint(endpoint):
    if type(endpoint) is not str or not ENDPOINT.fullmatch(endpoint):
        raise ValueError('invalid API endpoint')
    path = endpoint.split('?', 1)[0]
    if any(part in ('', '.', '..') for part in path.split('/')):
        raise ValueError('invalid API endpoint')
    return endpoint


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
    endpoint = check_endpoint(endpoint)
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
    endpoint = check_endpoint(endpoint)
    if target.is_symlink():
        raise ValueError('unexpected symlink')
    if type(expected) is not str or not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('expected SHA-256 digest required')
    if type(size) is not int or not 0 < size <= MAX:
        raise ValueError('expected size required')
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


def stage_source(commit, target):
    """Fetch the exact Git object into a disposable bare repo, never a checkout."""
    if not OID.fullmatch(commit):
        raise ValueError('invalid commit')
    if target.is_symlink():
        raise ValueError('unexpected symlink')
    receipt = target.with_name(target.name + '.verified.json')
    if receipt.is_symlink():
        raise ValueError('unexpected receipt symlink')
    # A ZIP signature alone cannot bind a cached archive to the requested commit.
    # This local receipt detects accidental corruption, not a malicious local user.
    try:
        if target.is_file() and receipt.is_file() and receipt.stat().st_size <= 4096:
            data = json.loads(receipt.read_text(encoding='utf-8'))
            if (type(data) is dict and data.get('commit') == commit
                    and type(data.get('size')) is int
                    and 0 < data['size'] <= MAX
                    and target.stat().st_size == data['size']
                    and data.get('sha256') == digest(target)
                    and zipfile.is_zipfile(target)):
                return 'already staged'
    except (OSError, ValueError, UnicodeError, RecursionError):
        pass  # Missing or invalid cache metadata requires a fresh Git fetch.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='https')
    def git(args, **kwargs):
        return subprocess.run(['git', '-c', 'credential.helper=',
                               '-c', 'credential.helper=!gh auth git-credential',
                               '-c', 'core.hooksPath=/dev/null',
                               '-c', 'protocol.file.allow=never',
                               '-c', 'http.followRedirects=false',
                               '-c', 'http.sslVerify=true', *args],
                              env=env, cwd=Path.home(), timeout=180,
                              check=True, **kwargs)
    with tempfile.TemporaryDirectory(prefix='.source-', dir=target.parent) as work:
        bare = str(Path(work) / 'objects.git')
        git(['init', '--bare', '--template=', bare], capture_output=True)
        git(['--git-dir', bare, 'fetch', '--depth=1', '--no-tags',
             '--no-recurse-submodules', 'https://github.com/Reblebro/Naroth.git', commit],
            capture_output=True)
        actual = git(['--git-dir', bare, 'rev-parse', 'FETCH_HEAD'],
                     capture_output=True, text=True).stdout.strip()
        if actual != commit:
            raise ValueError('fetched commit mismatch')
        tmp = Path(work) / 'snapshot.zip'
        def limit():
            resource.setrlimit(resource.RLIMIT_FSIZE, (MAX, MAX))
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as f:
            git(['--git-dir', bare, 'archive', '--format=zip',
                 '--prefix=Seth-' + commit[:12] + '/', commit],
                stdout=f, stderr=subprocess.PIPE, preexec_fn=limit)
        if not 0 < tmp.stat().st_size <= MAX or not zipfile.is_zipfile(tmp):
            raise ValueError('invalid source archive')
        verified = {'commit': commit, 'size': tmp.stat().st_size, 'sha256': digest(tmp)}
        os.replace(tmp, target)
        atomic_json(receipt, verified)
    return 'downloaded via Git'


def poll(root, installed):
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = root.stat()
    if root.is_symlink() or not root.is_dir() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('update directory must be owner-only and not a symlink')
    status = {'checked_utc': int(time.time()), 'installed_baseline': 'v0.' + str(installed),
              'state': 'checking', 'activated': False}
    try:
        status['phase'] = 'announcement'
        envelope = gh_json(CHANNEL)
        if envelope.get('encoding') != 'base64' or envelope.get('type') != 'file':
            raise ValueError('invalid announcement envelope')
        announced = channel(json.loads(base64.b64decode(''.join(envelope['content'].split()), validate=True)))
        status['announced'] = announced
        status['phase'] = 'release metadata'
        try:
            rel = gh_json(REPO + '/releases/latest')
        except subprocess.CalledProcessError:
            rel = None
        a = asset(rel, max(installed + 1, version(announced['version'])))
        # Only the explicitly announced release version may be used.
        if a and a['tag'] != announced['version']:
            a = None
        if a:
            target = root / a['name']
            status.update(state='package staged', file=target.name, version=a['tag'])
            status['phase'] = 'release asset download'
            status['transfer'] = download(REPO + '/releases/assets/' + str(a['id']), target, a['digest'][7:], a['size'])
            status['verification'] = 'GitHub asset SHA-256 matched; not a publisher signature'
        elif version(announced['version']) > installed:
            target = root / (announced['version'] + '-source-' + announced['commit'] + '.zip')
            status['phase'] = 'Git source snapshot'
            status['transfer'] = stage_source(announced['commit'], target)
            if target.is_symlink() or not zipfile.is_zipfile(target):
                raise ValueError('invalid staged source archive')
            status.update(state='source staged', file=target.name, version=announced['version'],
                          verification='Authenticated GitHub commit-addressed snapshot; no independent asset digest')
        else:
            status['state'] = 'no newer announcement'
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, subprocess.SubprocessError) as e:
        status.update(state='check failed', error=type(e).__name__)
        if isinstance(e, subprocess.CalledProcessError):
            status['exit_code'] = e.returncode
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
