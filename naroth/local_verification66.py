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


def brain(runner=None, clock=None):
    run = subprocess.run if runner is None else runner
    now = time.monotonic if clock is None else clock
    start = now()
    try:
        p = run([sys.executable, '-I', '-c',
                 'import sys,unittest; sys.path.insert(0,sys.argv[1]); '
                 's=unittest.defaultTestLoader.loadTestsFromNames(["test_synthesis65","test_chat65","test_exploration_chat"]); '
                 'r=unittest.TextTestRunner().run(s); print(r.testsRun); sys.exit(not r.wasSuccessful())', str(ROOT)],
                cwd=ROOT, capture_output=True, timeout=20, check=False)
        count = int(p.stdout.strip())
        return {'status':'pass' if p.returncode == 0 and count == 30 else 'fail',
                'tests_run':count, 'baseline':'v0.65-v0.62 approved local test bundle',
                'elapsed_ms':round((now()-start)*1000)}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'status':'unavailable'}


def report():
    return {'format':'seth-verification-v1', 'checked_utc':int(time.time()),
            'brain':brain(), 'website_home':page('/', b'<html'),
            'website_chat':page('/chat', b'id="chat-form"'),
            'scope':'Fixed local regression bundle and HTTP availability only. No live inference or deployment test.'}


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
    return 0 if all(data[k]['status']=='pass' for k in ('brain','website_home','website_chat')) else 1


if __name__ == '__main__':
    raise SystemExit(main())
