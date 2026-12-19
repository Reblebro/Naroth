"""Fixed local smoke checks. No remote code downloads, chat submissions or activation."""
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
DEST = Path.home() / '.local/share/seth-updates/verification.json'
LIMIT = 1024 * 1024


def page(path, marker):
    start = time.monotonic()
    conn = http.client.HTTPConnection('127.0.0.1', 8766, timeout=5)
    try:
        conn.request('GET', path, headers={'Host':'127.0.0.1:8766'})
        response = conn.getresponse()
        body = response.read(LIMIT + 1)
        ok = response.status == 200 and len(body) <= LIMIT and marker in body
        return {'status':'pass' if ok else 'fail', 'http_status':response.status,
                'elapsed_ms':round((time.monotonic()-start)*1000)}
    except (OSError, ValueError, http.client.HTTPException):
        return {'status':'unavailable'}
    finally:
        conn.close()


def brain():
    start = time.monotonic()
    try:
        p = subprocess.run([sys.executable, '-I', '-c',
                            'import sys,unittest; sys.path.insert(0,sys.argv[1]); '
                            's=unittest.defaultTestLoader.loadTestsFromNames(["test_synthesis65","test_chat65","test_exploration_chat"]); '
                            'r=unittest.TextTestRunner().run(s); print(r.testsRun); sys.exit(not r.wasSuccessful())', str(ROOT)],
                           cwd=ROOT, capture_output=True, timeout=20, check=False)
        count = int(p.stdout.strip())
        return {'status':'pass' if p.returncode == 0 and count == 30 else 'fail',
                'tests_run':count, 'baseline':'v0.65-v0.62 approved local test bundle',
                'elapsed_ms':round((time.monotonic()-start)*1000)}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'status':'unavailable'}


def mutation_record():
    record = ROOT / 'docs' / 'suite-doctor-mutation-record.md'
    tool = ROOT / 'tools' / 'verify_mutation_record.py'
    if not record.is_file() and not tool.is_file():
        return {'status':'absent', 'detail':'mutation record and verifier not present; check not run'}
    if not tool.is_file():
        return {'status':'fail', 'summary':f'mutation record verifier missing: {tool}'}
    start = time.monotonic()
    try:
        p = subprocess.run([sys.executable, '-B', str(tool), '--record', str(record), '--root', str(ROOT)],
                           cwd=ROOT, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {'status':'fail', 'summary':f'mutation record verifier could not run: {exc}',
                'elapsed_ms':round((time.monotonic()-start)*1000)}
    stdout = p.stdout.decode('utf-8', 'replace') if isinstance(p.stdout, bytes) else (p.stdout or '')
    stderr = p.stderr.decode('utf-8', 'replace') if isinstance(p.stderr, bytes) else (p.stderr or '')
    lines = stdout.strip().splitlines()
    summary = lines[0] if lines else stderr.strip()
    elapsed = round((time.monotonic()-start)*1000)
    if p.returncode == 0 and summary.startswith('OK: '):
        return {'status':'pass', 'summary':summary, 'elapsed_ms':elapsed}
    return {'status':'fail', 'summary':summary or 'mutation record verification failed',
            'problems':lines[1:], 'exit_code':p.returncode, 'elapsed_ms':elapsed}


def report():
    return {'format':'seth-verification-v1', 'checked_utc':int(time.time()),
            'brain':brain(), 'website_home':page('/', b'<html'),
            'website_chat':page('/chat', b'id="chat-form"'), 'mutation_record':mutation_record(),
            'scope':'Fixed local regression bundle, mutation record verification and HTTP availability only. No live inference or deployment test.'}


def main():
    data = report()
    DEST.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.verification-', dir=DEST.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data,f,indent=2)
            f.write('\n')
        os.replace(name, DEST)
    finally:
        Path(name).unlink(missing_ok=True)
    print(json.dumps(data, indent=2))
    ok = all(data[k]['status']=='pass' for k in ('brain','website_home','website_chat'))
    return 0 if ok and data['mutation_record']['status'] != 'fail' else 1


if __name__ == '__main__':
    raise SystemExit(main())
