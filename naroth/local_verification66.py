"""Fixed local smoke checks. No remote code downloads, chat submissions or activation."""
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
DEST = Path.home() / '.local/share/seth-updates/verification.json'
LIMIT = 1024 * 1024
MIN_COVERAGE_PERCENT = 100.0
MAX_MISSED_STATEMENTS = 0
EXCLUDED_IOS_SKIPS = (
    'ios-companion/tests/test_offline_update.py::OfflineShellTests.test_previous_v05_updater_can_validate_patch',
    'ios-companion/tests/test_offline_update.py::OfflineShellTests.test_v04_updater_accepts_v052_manifest',
    'ios-companion/tests/test_self_development.py::SourceInspectionTests.test_comparison_reuses_verified_baseline',
    'ios-companion/tests/test_updater.py::PreviousUpdaterCompatibilityTests.test_previous_published_updater_can_validate_new_release',
)
IOS_SKIP_NOTE = ('Pre-existing conditional iOS skips are outside the Naroth suite and are excluded by name; '
                 'they do not count toward the Naroth zero-skip requirement.')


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


def suite_result():
    configured = os.environ.get('NAROTH_SUITE_REPORT')
    path = Path(configured) if configured else ROOT / 'docs' / 'suite-result.txt'
    base = {'path':str(path), 'excluded_ios_skips':list(EXCLUDED_IOS_SKIPS),
            'excluded_ios_note':IOS_SKIP_NOTE,
            'threshold':'skipped=0, failed=0, errors=0, passed=total'}
    if not path.is_file():
        if configured:
            return {**base, 'status':'fail', 'summary':f'suite report not found: {path}',
                    'problems':[f'suite report not found: {path}']}
        return {**base, 'status':'absent', 'detail':f'suite report not present ({path}); check not run'}
    ran = None
    summary_values = None
    status_line = None
    for line in path.read_text().splitlines():
        match = re.match(r'^Ran (\d+) tests? in ', line)
        if match:
            ran = int(match.group(1))
        match = re.match(r'^Summary: total=(\d+) passed=(\d+) failed=(\d+) errors=(\d+) skipped=(\d+)', line)
        if match:
            summary_values = tuple(int(value) for value in match.groups())
        if re.match(r'^(OK|FAILED)\b', line):
            status_line = line.strip()
    if summary_values is None or ran is None:
        return {**base, 'status':'fail', 'summary':'suite report is missing its final result line',
                'problems':['suite report is missing its final result line']}
    total, passed, failed, errors, skipped = summary_values
    problems = []
    if status_line is None or not status_line.startswith('OK'):
        problems.append(f'test run status is not OK: {status_line or "missing"}')
    if skipped:
        problems.append(f'{skipped} skipped test(s); expected 0')
    if failed:
        problems.append(f'{failed} failed test(s); expected 0')
    if errors:
        problems.append(f'{errors} error(s); expected 0')
    missing = total - (passed + failed + errors + skipped)
    if missing:
        problems.append(f'{missing} test(s) missing from summary counts: total={total}, passed={passed}, '
                        f'failed={failed}, errors={errors}, skipped={skipped}')
    if passed != total:
        problems.append(f'passed count {passed} does not equal expected total {total}')
    if ran != total:
        problems.append(f'Ran line reports {ran} tests but summary total is {total}')
    result = {**base, 'tests':total, 'passed':passed, 'failed':failed, 'errors':errors, 'skipped':skipped}
    if problems:
        return {**result, 'status':'fail', 'problems':problems,
                'summary':'Suite result check failed: ' + '; '.join(problems)}
    return {**result, 'status':'pass',
            'summary':f'Naroth suite: {total} tests, {passed} passed, 0 failed, 0 errors, 0 skipped; '
                      'pre-existing conditional iOS skips excluded by name (see excluded_ios_skips)'}


def coverage_gate():
    configured = os.environ.get('NAROTH_COVERAGE_REPORT')
    path = Path(configured) if configured else ROOT / 'docs' / 'coverage-summary.txt'
    base = {'path':str(path), 'min_percent':MIN_COVERAGE_PERCENT,
            'max_missed_statements':MAX_MISSED_STATEMENTS,
            'threshold':'100% coverage and 0 missed statements allowed'}
    if not path.is_file():
        if configured:
            return {**base, 'status':'fail', 'summary':f'coverage report not found: {path}',
                    'problems':[f'coverage report not found: {path}']}
        return {**base, 'status':'absent', 'detail':f'coverage report not present ({path}); check not run'}
    total_line = None
    for line in path.read_text().splitlines():
        if line.strip().startswith('TOTAL'):
            total_line = line.strip()
    if total_line is None:
        return {**base, 'status':'fail', 'summary':'coverage report has no TOTAL summary line',
                'problems':['coverage report has no TOTAL summary line']}
    match = re.match(r'^TOTAL\s+(\d+)\s+(\d+)\s+(\d+(?:\.\d+)?)%\s*$', total_line)
    if not match:
        return {**base, 'status':'fail', 'summary':f'cannot parse coverage TOTAL line: {total_line}',
                'problems':[f'cannot parse coverage TOTAL line: {total_line}']}
    statements = int(match.group(1))
    missed = int(match.group(2))
    percent = float(match.group(3))
    problems = []
    if missed > MAX_MISSED_STATEMENTS:
        problems.append(f'coverage has {missed} missed statement(s); threshold allows {MAX_MISSED_STATEMENTS}')
    if percent < MIN_COVERAGE_PERCENT:
        problems.append(f'coverage is {percent:g}%; threshold is {MIN_COVERAGE_PERCENT:g}%')
    result = {**base, 'statements':statements, 'missed':missed, 'cover_percent':percent}
    if problems:
        return {**result, 'status':'fail', 'problems':problems,
                'summary':f'Coverage check failed: {statements} statements, {missed} missed, {percent:g}% '
                          f'(threshold 100%, 0 missed allowed)'}
    return {**result, 'status':'pass',
            'summary':f'Coverage: {statements} statements, {missed} missed, {percent:g}% '
                      '(threshold 100%, 0 missed allowed)'}


def report():
    return {'format':'seth-verification-v1', 'checked_utc':int(time.time()),
            'brain':brain(), 'website_home':page('/', b'<html'),
            'website_chat':page('/chat', b'id="chat-form"'), 'mutation_record':mutation_record(),
            'suite_result':suite_result(), 'coverage':coverage_gate(),
            'scope':'Fixed local regression bundle, mutation record, suite result, coverage and HTTP availability only. No live inference or deployment test.'}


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
    ok = ok and all(data[k]['status'] != 'fail' for k in ('mutation_record','suite_result','coverage'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
