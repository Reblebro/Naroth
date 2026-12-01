#!/usr/bin/env python3
"""Seth.iOS opt-in managed GitHub source updater (standard library only).

Downloads allowlisted app files at one immutable Git commit; validates the
release SHA-256 manifest; stages and checks them; atomically switches the app;
rolls back on a failed loopback health probe. No update from phone messages.
"""
from __future__ import annotations
import argparse
import ast
import base64
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = 'Reblebro/Seth'
PATH = 'ios-companion'
ALLOWED = ('server.py','monitor.py','updater.py','index.html','app.js','style.css','sw.js',
           'manifest.webmanifest','icon.svg','icon-192.png','icon-512.png')
MANIFEST = 'update-manifest.json'
LIMITS = {'server.py':150000,'monitor.py':100000,'updater.py':150000,'index.html':100000,'app.js':160000,
          'style.css':120000,'sw.js':25000,'manifest.webmanifest':6000,
          'icon.svg':20000,'icon-192.png':100000,'icon-512.png':150000}
SHA = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'[0-9a-f]{64}')
VERSION = re.compile(r'0\.[0-9]+\.[0-9]+')


def gh(*args):
    try:
        proc = subprocess.run(['gh','api',*args],timeout=25,capture_output=True,check=False)
    except (subprocess.TimeoutExpired,OSError) as exc:
        raise RuntimeError('GitHub CLI is unavailable or timed out') from exc
    if proc.returncode:
        raise RuntimeError('GitHub access failed; verify gh authentication and private repo access')
    if len(proc.stdout)>300000:
        raise RuntimeError('oversized GitHub response')
    return proc.stdout


def json_api(path):
    try:
        return json.loads(gh(path))
    except (ValueError,UnicodeError) as exc:
        raise RuntimeError('invalid GitHub API response') from exc


def resolve_head():
    head = json_api(f'repos/{REPO}/git/ref/heads/main')
    sha = head.get('object',{}).get('sha')
    if not isinstance(sha,str) or not SHA.fullmatch(sha):
        raise RuntimeError('invalid branch SHA')
    return sha


def content_at(commit, filename, limit):
    if not SHA.fullmatch(commit) or filename not in (*ALLOWED,MANIFEST):
        raise ValueError('non-allowlisted GitHub object')
    obj = json_api(f'repos/{REPO}/contents/{PATH}/{filename}?ref={commit}')
    if obj.get('type') != 'file' or obj.get('encoding') != 'base64':
        raise RuntimeError('unexpected GitHub object type')
    try:
        contents = base64.b64decode(''.join(obj['content'].split()),validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError('invalid GitHub file encoding') from exc
    if len(contents)>limit:
        raise RuntimeError('oversized application file')
    return contents


def verify_manifest(blob):
    if len(blob)>20000:
        raise ValueError('oversized update manifest')
    try:
        manifest = json.loads(blob)
        if type(manifest) is not dict or set(manifest) != {'format','sequence','version','files'}:
            raise ValueError('unsupported manifest')
        if manifest['format'] != 'seth-ios-release-v1' or type(manifest['sequence']) is not int or manifest['sequence'] < 1:
            raise ValueError('invalid sequence or schema')
        if not isinstance(manifest['version'],str) or not VERSION.fullmatch(manifest['version']):
            raise ValueError('invalid release version')
        files=manifest['files']
        if type(files) is not dict or set(files)!=set(ALLOWED) or not all(type(v) is str and DIGEST.fullmatch(v) for v in files.values()):
            raise ValueError('unknown files or invalid digests')
        return manifest
    except (ValueError,TypeError,KeyError) as exc:
        raise ValueError('invalid release manifest') from exc


def verify_files(root, manifest):
    for name, expected in manifest['files'].items():
        path = root/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size>LIMITS[name]:
            raise ValueError('missing or unsafe release file: '+name)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError('hash mismatch: '+name)
    for name in ('server.py','monitor.py','updater.py'):
        ast.parse((root/name).read_text(encoding='utf-8'), filename=name)
    if f'VERSION = "{manifest["version"]}"' not in (root/'server.py').read_text():
        raise ValueError('server release identity mismatch')
    node = shutil.which('node')
    if node:
        for name in ('app.js','sw.js'):
            cmd = subprocess.run([node,'--check',str(root/name)],capture_output=True,timeout=8)
            if cmd.returncode:
                raise ValueError('JavaScript syntax check failed: '+name)


def private_directory(root):
    root.mkdir(parents=True,mode=0o700,exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise ValueError('updater directory must be mode 0700 and not symlinked')


def installed_sequence(current):
    try:
        return verify_manifest((current/MANIFEST).read_bytes())['sequence']
    except (OSError,ValueError):
        return 0


def probe(version, port=8787, attempts=18):
    """Verify *this release* is running AND its collector is producing samples.

    The readiness endpoint is authenticated; a responding HTTP process alone is
    insufficient to activate an update. Three consecutive healthy probes help
    guard against momentary success during startup.
    """
    successes = 0
    for _ in range(attempts):
        try:
            token = get_local_token()
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=1.2)
            try:
                conn.request('GET', '/api/readiness', headers={'Authorization':'Bearer '+token})
                response = conn.getresponse()
                data = response.read(1024)
                if response.status == 200:
                    result = json.loads(data)
                    valid = (type(result) is dict and result.get('version') == version and
                             result.get('ready') is True and result.get('collector') == 'healthy' and
                             result.get('app_shell') == 'present')
                else:
                    valid = False
            finally:
                conn.close()
            successes = successes + 1 if valid else 0
            if successes >= 3:
                return True
        except (OSError, ValueError, http.client.HTTPException):
            successes = 0
        time.sleep(0.5)
    return False


def get_local_token():
    """Use only the locally configured secret, never a GitHub-supplied value."""
    value = os.environ.get('SETH_IOS_TOKEN')
    if value is None:
        path = Path(os.environ.get('SETH_IOS_TOKEN_FILE', '~/.config/seth-ios/token')).expanduser()
        if path.is_symlink() or path.stat().st_mode & 0o077:
            raise ValueError('unsafe local pairing token file')
        value = path.read_text(encoding='utf-8').strip()
    if not isinstance(value, str) or not 24 <= len(value) <= 249 or '\n' in value:
        raise ValueError('invalid local pairing token')
    return value


def restart_service():
    cmd=subprocess.run(['systemctl','--user','restart','seth-ios.service'],timeout=15,capture_output=True)
    return cmd.returncode==0


def write_status(root, **fields):
    updates=root/'updates'
    private_directory(updates)
    payload={'format':'seth-ios-update-status-v1','checked_at':int(time.time()),**fields}
    with tempfile.NamedTemporaryFile(dir=updates,prefix='.status-',mode='w',delete=False) as f:
        tmp=Path(f.name)
        os.chmod(tmp,0o600)
        json.dump(payload,f,sort_keys=True)
        f.write('\n')
    os.replace(tmp,updates/'status.json')


def switch(current, target):
    temp=current.parent/('.next-'+str(os.getpid()))
    temp.unlink(missing_ok=True)
    temp.symlink_to(target)
    os.replace(temp,current)


def update(root=None, port=8787, check_only=False):
    root=Path(root or '~/.local/share/seth-ios').expanduser()
    private_directory(root)
    lockfile=root/'update.lock'
    if lockfile.is_symlink():
        raise ValueError('refusing linked update lock')
    with open(lockfile,'a+b') as lock:
        os.chmod(lockfile,0o600)
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        current=root/'current'
        previous=current.resolve() if current.is_symlink() else None
        seq=installed_sequence(current)
        head=resolve_head()
        manifest_data=content_at(head,MANIFEST,20000)
        manifest=verify_manifest(manifest_data)
        if manifest['sequence'] <= seq:
            write_status(root,status='current',version=manifest['version'],sequence=seq,commit=head)
            return 'current'
        if check_only:
            write_status(root,status='available',version=manifest['version'],sequence=manifest['sequence'],commit=head)
            return 'available'
        releases=root/'releases'
        private_directory(releases)
        release=releases/(manifest['version']+'-'+head[:12])
        if not release.is_dir():
            staging=Path(tempfile.mkdtemp(prefix='.stage-',dir=releases))
            try:
                for name in ALLOWED:
                    raw=content_at(head,name,LIMITS[name])
                    if hashlib.sha256(raw).hexdigest()!=manifest['files'][name]:
                        raise RuntimeError('GitHub release hash mismatch: '+name)
                    (staging/name).write_bytes(raw)
                    os.chmod(staging/name,0o600)
                (staging/MANIFEST).write_bytes(manifest_data)
                verify_files(staging,manifest)
                os.rename(staging,release)
            finally:
                if staging.exists():shutil.rmtree(staging)
        else:
            verify_files(release,manifest)
        if not current.is_symlink():
            write_status(root,status='staged',version=manifest['version'],sequence=manifest['sequence'],commit=head)
            return 'staged (no managed service)'
        switch(current,release)
        # The service restart itself can raise (missing systemctl, timeout, I/O
        # errors). Regardless of how activation fails, restore the prior release.
        try:
            if restart_service() and probe(manifest['version'],port=port):
                write_status(root,status='activated',version=manifest['version'],sequence=manifest['sequence'],commit=head)
                return 'activated'
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
            pass
        if previous and previous.is_dir():
            switch(current,previous)
            try:
                restart_service()
            except (OSError, subprocess.TimeoutExpired):
                pass  # Leave the previous release selected for later recovery.
        else:
            current.unlink(missing_ok=True)
        write_status(root,status='rolled_back',version=manifest['version'],sequence=manifest['sequence'],commit=head)
        raise RuntimeError('new app failed activation; rolled back to previous release')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only',action='store_true')
    parser.add_argument('--root',type=Path)
    parser.add_argument('--port',type=int,default=8787)
    args=parser.parse_args()
    try:
        result=update(args.root,args.port,args.check_only)
        print('Seth.iOS updater:',result)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, SyntaxError) as e:
        print('Seth.iOS update did not activate:',str(e),file=sys.stderr)
        return 1

if __name__=='__main__':raise SystemExit(main())
