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
GATE_START = time.time()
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
ALLOWED_NAROTH_SKIPS = ()
MINIMUM_TEST_COUNTS = {
    'naroth_suite': 1499,
    'ios_companion': 111,
    'mobile_acceptance': 8,
}
MINIMUM_COVERAGE_STATEMENTS = 14196
ACCEPTED_COUNTS_FILE = 'accepted-counts.json'
OUTSIDE_SUITE_TIMEOUT = 120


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


def accepted_counts_path():
    return DEST.parent / ACCEPTED_COUNTS_FILE


def _default_accepted_state():
    return {
        'naroth_suite': MINIMUM_TEST_COUNTS['naroth_suite'],
        'ios_companion': MINIMUM_TEST_COUNTS['ios_companion'],
        'mobile_acceptance': MINIMUM_TEST_COUNTS['mobile_acceptance'],
        'coverage_statements': MINIMUM_COVERAGE_STATEMENTS,
        'skip_names': {'naroth_suite': [], 'ios_companion': list(EXCLUDED_IOS_SKIPS),
                       'mobile_acceptance': []},
    }


def load_accepted_counts():
    state = _default_accepted_state()
    path = accepted_counts_path()
    if not path.is_file():
        return state
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError):
        return state
    if not isinstance(raw, dict):
        return state
    for key in ('naroth_suite', 'ios_companion', 'mobile_acceptance', 'coverage_statements'):
        value = raw.get(key)
        if isinstance(value, int) and value >= 0:
            state[key] = value
    names = raw.get('skip_names')
    if isinstance(names, dict):
        for key in state['skip_names']:
            value = names.get(key)
            if isinstance(value, list):
                state['skip_names'][key] = [name for name in value if isinstance(name, str)]
    return state


def save_accepted_counts(state):
    path = accepted_counts_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.accepted-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(state, f, indent=2, sort_keys=True)
            f.write('\n')
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _skip_exception(report_names, allowed_skips, stored_skips):
    if not allowed_skips:
        return False
    allowed = set(allowed_skips)
    previous = set(stored_skips or [])
    return any(name in allowed and name not in previous for name in report_names)


def suite_report_statement_count():
    configured = os.environ.get('NAROTH_SUITE_REPORT')
    path = Path(configured) if configured else ROOT / 'docs' / 'suite-result.txt'
    if not path.is_file():
        return path, None
    count = None
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        match = re.match(r'^\s*Statements:\s*(\d+)\s*$', line, re.I)
        if match:
            count = int(match.group(1))
    return path, count


def update_accepted_counts(data, stored):
    updated = {
        'naroth_suite': stored['naroth_suite'],
        'ios_companion': stored['ios_companion'],
        'mobile_acceptance': stored['mobile_acceptance'],
        'coverage_statements': stored['coverage_statements'],
        'skip_names': {key: list(value) for key, value in stored['skip_names'].items()},
    }
    fresh = data.get('freshness', {}).get('reports', {})
    accepted = False

    def accept_suite(fresh_key, state_key, result, names):
        nonlocal accepted
        if result.get('status') != 'pass' or fresh.get(fresh_key, {}).get('status') != 'pass':
            return
        count = result.get('tests')
        if not isinstance(count, int):
            return
        accepted = True
        if count > updated[state_key]:
            updated[state_key] = count
        clean_names = sorted(set(names or []))
        if clean_names != updated['skip_names'][state_key]:
            updated['skip_names'][state_key] = clean_names

    accept_suite('suite_result', 'naroth_suite', data['suite_result'],
                 data['suite_result'].get('report_body_skips', []))
    outside = data.get('outside_suites', {})
    accept_suite('ios', 'ios_companion', outside.get('ios', {}),
                 outside.get('ios', {}).get('skipped_names', []))
    accept_suite('mobile', 'mobile_acceptance', outside.get('mobile', {}),
                 outside.get('mobile', {}).get('skipped_names', []))
    coverage = data.get('coverage', {})
    if coverage.get('status') == 'pass' and fresh.get('coverage', {}).get('status') == 'pass':
        statements = coverage.get('statements')
        if isinstance(statements, int):
            accepted = True
            if statements > updated['coverage_statements']:
                updated['coverage_statements'] = statements
    return updated, accepted


def suite_result():
    configured = os.environ.get('NAROTH_SUITE_REPORT')
    path = Path(configured) if configured else ROOT / 'docs' / 'suite-result.txt'
    min_tests = MINIMUM_TEST_COUNTS['naroth_suite']
    stored_state = load_accepted_counts()
    stored_count = stored_state['naroth_suite']
    stored_skips = stored_state['skip_names'].get('naroth_suite', [])
    base = {'path':str(path), 'excluded_ios_skips':list(EXCLUDED_IOS_SKIPS),
            'excluded_ios_note':IOS_SKIP_NOTE, 'min_tests':min_tests,
            'stored_count':stored_count,
            'threshold':f'skipped=0 (allowed set: {len(ALLOWED_NAROTH_SKIPS)}), failed=0, '
                        f'errors=0, passed=total, tests>={min_tests}'}
    if not path.is_file():
        if configured:
            return {**base, 'status':'fail', 'summary':f'suite report not found: {path}',
                    'problems':[f'suite report not found: {path}']}
        return {**base, 'status':'absent', 'detail':f'suite report not present ({path}); check not run'}
    ran = None
    summary_values = None
    status_line = None
    statement_count = None
    body_skips = []
    for line in path.read_text().splitlines():
        match = re.match(r'^Ran (\d+) tests? in ', line)
        if match:
            ran = int(match.group(1))
        match = re.match(r'^Summary: total=(\d+) passed=(\d+) failed=(\d+) errors=(\d+) skipped=(\d+)', line)
        if match:
            summary_values = tuple(int(value) for value in match.groups())
        match = re.match(r'^\s*Statements:\s*(\d+)\s*$', line, re.I)
        if match:
            statement_count = int(match.group(1))
        if re.match(r'^(OK|FAILED)\b', line):
            status_line = line.strip()
        match = re.match(r'^\s*([A-Za-z_][\w.]*)(?:\s+\(([^)]+)\))?\s+\.\.\.\s+skipped(?:\s|$)', line)
        if match:
            body_skips.append(match.group(2) or match.group(1))
    if summary_values is None or ran is None:
        return {**base, 'status':'fail', 'summary':'suite report is missing its final result line',
                'problems':['suite report is missing its final result line']}
    total, passed, failed, errors, skipped = summary_values
    status_match = re.match(r'^(OK|FAILED)(?:\s*\(([^)]*)\))?$', status_line or '')
    status_counts = None
    if status_match:
        status_counts = {'failures':0, 'errors':0, 'skipped':0}
        for key, value in re.findall(r'(failures|errors|skipped)=(\d+)', status_match.group(2) or ''):
            status_counts[key] = int(value)
    problems = []
    if status_line is None or not status_line.startswith('OK'):
        problems.append(f'test run status is not OK: {status_line or "missing"}')
    if status_counts is None:
        problems.append(f'cannot parse test run status line: {status_line or "missing"}')
    else:
        if status_counts['skipped'] != len(ALLOWED_NAROTH_SKIPS):
            problems.append(f'OK line skip count is {status_counts["skipped"]}; '
                            f'expected {len(ALLOWED_NAROTH_SKIPS)} (allowed Naroth skips)')
        if status_counts['skipped'] != skipped:
            problems.append(f'OK line reports {status_counts["skipped"]} skipped test(s) '
                            f'but Summary skipped is {skipped}')
    allowed_skip_count = len(ALLOWED_NAROTH_SKIPS)
    if skipped:
        problems.append(f'{skipped} skipped test(s); expected {allowed_skip_count}')
    if failed:
        problems.append(f'{failed} failed test(s); expected 0')
    if errors:
        problems.append(f'{errors} error(s); expected 0')
    if total < min_tests:
        problems.append(f'suite has {total} tests; expected at least {min_tests}')
    unexpected_body = [name for name in body_skips if name not in ALLOWED_NAROTH_SKIPS]
    if unexpected_body:
        problems.append('suite report body lists skipped test(s) not in allowed set: '
                        + ', '.join(unexpected_body))
    if len(body_skips) != skipped:
        problems.append(f'suite report body lists {len(body_skips)} skipped test(s) '
                        f'but Summary skipped is {skipped}')
    missing = total - (passed + failed + errors + skipped)
    if missing:
        problems.append(f'{missing} test(s) missing from summary counts: total={total}, passed={passed}, '
                        f'failed={failed}, errors={errors}, skipped={skipped}')
    count_sum = passed + failed + errors + skipped
    if total != count_sum:
        problems.append(f'{path}: totals do not add up: total {total} != pass+fail+error+skip {count_sum}')
    if passed != total:
        problems.append(f'passed count {passed} does not equal expected total {total}')
    if ran != total:
        problems.append(f'Ran line reports {ran} tests but summary total is {total}')
    stated_skips = max(skipped, status_counts['skipped'] if status_counts is not None else 0)
    if stated_skips > len(body_skips):
        problems.append(f'{path}: unaccounted: suite report states {stated_skips} skipped test(s) '
                        f'but lists {len(body_skips)} named skipped test(s)')
    if total < stored_count and not _skip_exception(body_skips, ALLOWED_NAROTH_SKIPS, stored_skips):
        problems.append(f'{path}: regressed: Naroth suite total {total} is lower than '
                        f'stored accepted count {stored_count}')
    result = {**base, 'tests':total, 'passed':passed, 'failed':failed, 'errors':errors, 'skipped':skipped,
              'statement_count':statement_count,
              'status_line_skips':status_counts['skipped'] if status_counts is not None else None,
              'report_body_skips':body_skips}
    if problems:
        return {**result, 'status':'fail', 'problems':problems,
                'summary':'Suite result check failed: ' + '; '.join(problems)}
    return {**result, 'status':'pass',
            'summary':f'Naroth suite: {total} tests, {passed} passed, 0 failed, 0 errors, 0 skipped; '
                      'pre-existing conditional iOS skips excluded by name (see excluded_ios_skips)'}


def coverage_gate():
    configured = os.environ.get('NAROTH_COVERAGE_REPORT')
    path = Path(configured) if configured else ROOT / 'docs' / 'coverage-summary.txt'
    stored_state = load_accepted_counts()
    stored_statements = stored_state['coverage_statements']
    base = {'path':str(path), 'min_percent':MIN_COVERAGE_PERCENT,
            'max_missed_statements':MAX_MISSED_STATEMENTS,
            'stored_statements':stored_statements,
            'threshold':'100% coverage and 0 missed statements allowed'}
    if not path.is_file():
        if configured:
            return {**base, 'status':'fail', 'summary':f'coverage report not found: {path}',
                    'problems':[f'coverage report not found: {path}']}
        return {**base, 'status':'absent', 'detail':f'coverage report not present ({path}); check not run'}
    total_line = None
    files_checked = 0
    file_statements = 0
    file_missed_total = 0
    problems = []
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith('TOTAL'):
            total_line = stripped
            continue
        match = re.match(r'^(.+?)\s+(\d+)\s+(\d+)\s+(\d+(?:\.\d+)?)%\s*$', stripped)
        if match:
            filename = match.group(1).strip()
            files_checked += 1
            file_statements += int(match.group(2))
            file_missed_total += int(match.group(3))
            file_missed = int(match.group(3))
            file_percent = float(match.group(4))
            if file_missed > MAX_MISSED_STATEMENTS:
                problems.append(f'{filename} has {file_missed} missed statement(s); '
                                f'threshold allows {MAX_MISSED_STATEMENTS}')
            if file_percent < MIN_COVERAGE_PERCENT:
                problems.append(f'{filename} coverage is {file_percent:g}%; '
                                f'threshold is {MIN_COVERAGE_PERCENT:g}%')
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
    if missed > MAX_MISSED_STATEMENTS:
        problems.append(f'coverage has {missed} missed statement(s); threshold allows {MAX_MISSED_STATEMENTS}')
    if percent < MIN_COVERAGE_PERCENT:
        problems.append(f'coverage is {percent:g}%; threshold is {MIN_COVERAGE_PERCENT:g}%')
    if statements != file_statements:
        problems.append(f'{path}: totals do not add up: TOTAL statements {statements} != '
                        f'file statements total {file_statements}')
    if missed != file_missed_total:
        problems.append(f'{path}: totals do not add up: TOTAL missed {missed} != '
                        f'file missed total {file_missed_total}')
    suite_path, suite_statements = suite_report_statement_count()
    if suite_statements is not None and statements != suite_statements:
        problems.append(f'{path}: coverage TOTAL statements {statements} does not match '
                        f'suite report statement count {suite_statements} ({suite_path})')
    if statements < stored_statements:
        problems.append(f'{path}: regressed: coverage statements {statements} is lower than '
                        f'stored accepted count {stored_statements}')
    result = {**base, 'statements':statements, 'missed':missed, 'cover_percent':percent,
              'files_checked':files_checked, 'file_statements':file_statements,
              'file_missed':file_missed_total, 'suite_statements':suite_statements}
    if problems:
        return {**result, 'status':'fail', 'problems':problems,
                'summary':f'Coverage check failed: {statements} statements, {missed} missed, {percent:g}% '
                          f'(threshold 100%, 0 missed allowed): ' + '; '.join(problems)}
    return {**result, 'status':'pass',
            'summary':f'Coverage: {statements} statements, {missed} missed, {percent:g}% '
                      '(threshold 100%, 0 missed allowed)'}


def _parse_unittest_report(text, label, path_prefix, min_tests, allowed_skips=None,
                           report_name=None, stored_count=None, stored_skips=None):
    ran = None
    status_line = None
    skipped_names = []
    for line in text.splitlines():
        match = re.match(r'^Ran (\d+) tests? in ', line)
        if match:
            ran = int(match.group(1))
        match = re.match(r'^test_\S+ \(([^)]+)\) \.\.\. skipped(?:\s|$)', line)
        if match:
            parts = match.group(1).split('.')
            name = f'{path_prefix}/{parts[0]}.py::{".".join(parts[1:])}'
            skipped_names.append(name if len(parts) > 1 else match.group(1))
        if re.match(r'^(OK|FAILED)\b', line):
            status_line = line.strip()
    match = re.match(r'^(OK|FAILED)(?:\s*\(([^)]*)\))?$', status_line or '')
    status = match.group(1) if match else None
    counts = {'failures':0, 'errors':0, 'skips':0}
    if match and match.group(2):
        for key, value in re.findall(r'(failures|errors|skipped)=(\d+)', match.group(2)):
            counts[key if key != 'skipped' else 'skips'] = int(value)
    base = {'tests':ran or 0, 'failures':counts['failures'], 'errors':counts['errors'],
            'skips':counts['skips'], 'skipped_names':skipped_names, 'min_tests':min_tests}
    if ran is None or status is None:
        message = f'{label} report is missing its final Ran/OK result line'
        return {**base, 'status':'fail', 'problems':[message], 'summary':message}
    problems = []
    reference = report_name or label
    declared_parts = counts['failures'] + counts['errors'] + counts['skips']
    if declared_parts > ran:
        problems.append(f'{reference}: totals do not add up: total {ran} is lower than '
                        f'fail+fail+error+skip {declared_parts}')
    if status != 'OK':
        problems.append(f'{label} suite status is not OK: {status_line}')
    if counts['failures']:
        problems.append(f'{label} suite has {counts["failures"]} failure(s); expected 0')
    if counts['errors']:
        problems.append(f'{label} suite has {counts["errors"]} error(s); expected 0')
    if ran < min_tests:
        problems.append(f'{label} suite ran {ran} tests; expected at least {min_tests}')
    if counts['skips'] > len(skipped_names):
        problems.append(f'{reference}: unaccounted: {label} suite states {counts["skips"]} skipped '
                        f'test(s) but lists {len(skipped_names)} named skipped test(s)')
    if allowed_skips is not None:
        if counts['skips'] != len(allowed_skips):
            problems.append(f'{label} skip count is {counts["skips"]}; expected {len(allowed_skips)} named skips')
        unexpected = sorted(set(skipped_names) - set(allowed_skips))
        if unexpected:
            problems.append(f'{label} has skip name(s) not on allowed list: ' + ', '.join(unexpected))
        missing = sorted(set(allowed_skips) - set(skipped_names))
        if missing:
            problems.append(f'{label} is missing allowed skip name(s): ' + ', '.join(missing))
        if len(skipped_names) != counts['skips']:
            problems.append(f'{label} reports {counts["skips"]} skip(s) but lists '
                            f'{len(skipped_names)} skipped test name(s)')
    if stored_count is not None and ran < stored_count and not _skip_exception(
            skipped_names, allowed_skips or (), stored_skips or []):
        problems.append(f'{reference}: regressed: {label} suite total {ran} is lower than '
                        f'stored accepted count {stored_count}')
    result = {**base, **counts, 'stored_count':stored_count}
    if problems:
        return {**result, 'status':'fail', 'problems':problems,
                'summary':f'{label} suite check failed: ' + '; '.join(problems)}
    return {**result, 'status':'pass',
            'summary':f'{label} suite: {ran} tests, 0 failures, 0 errors, {counts["skips"]} skips'}


def _run_or_read_suite(label, suite_dir, runnable, command, env_var, default_report,
                       path_prefix, min_tests, allowed_skips=None):
    configured = os.environ.get(env_var)
    report_path = Path(configured) if configured else ROOT / 'docs' / default_report
    state_key = {'iOS':'ios_companion', 'mobile':'mobile_acceptance'}.get(label)
    stored_state = load_accepted_counts()
    stored_count = stored_state.get(state_key) if state_key else None
    stored_skips = stored_state['skip_names'].get(state_key, []) if state_key else []
    base = {'label':label, 'path':str(report_path), 'min_tests':min_tests,
            'stored_count':stored_count}

    def absent(reason):
        return {**base, 'tests':None, 'failures':None, 'errors':None, 'skips':None,
                'status':'absent', 'detail':reason, 'summary':f'{label} suite absent: {reason}'}

    if configured:
        if not report_path.is_file():
            return absent(f'{label} suite report not found: {report_path}; suite not run')
        source = 'report'
        text = report_path.read_text(encoding='utf-8', errors='replace')
    elif runnable:
        try:
            proc = subprocess.run(command, cwd=suite_dir, capture_output=True, text=True,
                                  timeout=OUTSIDE_SUITE_TIMEOUT, check=False,
                                  env={**os.environ, 'PYTHONDONTWRITEBYTECODE':'1'})
        except (OSError, subprocess.SubprocessError) as exc:
            if not report_path.is_file():
                return absent(f'{label} suite could not run: {exc}; no report present at {report_path}')
            source = 'report'
            text = report_path.read_text(encoding='utf-8', errors='replace')
        else:
            source = 'run'
            text = (proc.stdout or '') + (proc.stderr or '')
    elif report_path.is_file():
        source = 'report'
        text = report_path.read_text(encoding='utf-8', errors='replace')
    else:
        return absent(f'{label} suite not runnable: {suite_dir}; no report present at {report_path}')
    result = _parse_unittest_report(text, label, path_prefix, min_tests, allowed_skips,
                                    report_name=str(report_path), stored_count=stored_count,
                                    stored_skips=stored_skips)
    result['source'] = source
    result['path'] = str(suite_dir) if source == 'run' else str(report_path)
    return result


def outside_suites():
    ios_dir = ROOT.parent / 'ios-companion'
    mobile_dir = ROOT.parent / 'mobile_acceptance'
    ios_runnable = ((ios_dir / 'tests').is_dir()
                    and any((ios_dir / 'tests').glob('test_*.py')))
    mobile_runnable = mobile_dir.is_dir() and any(mobile_dir.glob('test_*.py'))
    ios = _run_or_read_suite(
        'iOS', ios_dir, ios_runnable,
        [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py', '-v'],
        'NAROTH_IOS_REPORT', 'ios-suite-result.txt', 'ios-companion/tests',
        MINIMUM_TEST_COUNTS['ios_companion'], EXCLUDED_IOS_SKIPS)
    mobile = _run_or_read_suite(
        'mobile', mobile_dir, mobile_runnable,
        [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', '.', '-p', 'test_*.py', '-v'],
        'NAROTH_MOBILE_REPORT', 'mobile-suite-result.txt', 'mobile_acceptance',
        MINIMUM_TEST_COUNTS['mobile_acceptance'])
    suites = {'ios':ios, 'mobile':mobile}
    problems = list(ios.get('problems', [])) + list(mobile.get('problems', []))
    absent = [name for name in ('ios', 'mobile') if suites[name]['status'] == 'absent']
    failed = [name for name in ('ios', 'mobile') if suites[name]['status'] == 'fail']
    present_values = [suite for suite in (ios, mobile) if suite['status'] != 'absent']
    totals = {field:sum(suite[field] for suite in present_values)
              for field in ('tests', 'failures', 'errors', 'skips')}
    threshold = (f'iOS at least {MINIMUM_TEST_COUNTS["ios_companion"]} tests with only the 4 named skips; '
                 f'mobile at least {MINIMUM_TEST_COUNTS["mobile_acceptance"]} tests; 0 failures and 0 errors')
    if failed:
        status = 'fail'
        summary = 'Outside suites check failed: ' + '; '.join(problems)
        if absent:
            summary += '; absent suite(s): ' + ', '.join(absent)
    elif absent:
        status = 'absent'
        summary = 'Outside suites incomplete (absent, not pass): absent suite(s): '
        summary += '; '.join(f'{name} ({suites[name]["detail"]})' for name in absent)
    else:
        status = 'pass'
        summary = (f'Outside suites: iOS {ios["tests"]} tests, {ios["failures"]} failures, '
                   f'{ios["errors"]} errors, {ios["skips"]} skips; mobile {mobile["tests"]} tests, '
                   f'{mobile["failures"]} failures, {mobile["errors"]} errors, {mobile["skips"]} skips')
    result = {'status':status, 'summary':summary, 'threshold':threshold,
              'ios':ios, 'mobile':mobile, **totals}
    if absent:
        result['absent_suites'] = absent
    if problems:
        result['problems'] = problems
    return result


def current_head():
    for directory in (ROOT, Path.cwd()):
        try:
            proc = subprocess.run(['git', '-C', str(directory), 'rev-parse', '--verify', 'HEAD'],
                                  capture_output=True, text=True, timeout=10, check=False)
        except (OSError, subprocess.SubprocessError):
            continue
        head = proc.stdout.strip().lower()
        if proc.returncode == 0 and re.fullmatch(r'[0-9a-f]{40}', head):
            return head
    return None


def write_report_commit(report_path, commit=None):
    path = Path(report_path)
    sidecar = path.with_name(path.name + '.meta.json')
    sidecar.write_text(json.dumps({'commit': commit or current_head()}, sort_keys=True) + '\n')
    return sidecar


def report_commit(report_path):
    path = Path(report_path)
    sidecar = path.with_name(path.name + '.meta.json')
    if sidecar.is_file():
        try:
            meta = json.loads(sidecar.read_text())
        except (OSError, ValueError):
            meta = {}
        value = meta.get('commit') if isinstance(meta, dict) else None
        return value.strip().lower() if isinstance(value, str) and value.strip() else None
    match = re.search(r'(?mi)^\s*(?:#\s*)?commit:\s*([0-9a-f]{7,64})\s*$',
                      path.read_text(encoding='utf-8', errors='replace'))
    return match.group(1).lower() if match else None


def worktree_newest_change(report_paths):
    root = ROOT
    for candidate in (ROOT, *ROOT.parents):
        if (candidate / '.git').exists():
            root = candidate
            break
    else:
        root = ROOT.parent
    skip = set()
    for report in report_paths:
        path = Path(report)
        skip.add(path.resolve())
        skip.add(path.with_name(path.name + '.meta.json').resolve())
    newest = None
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ('.git', '__pycache__')]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.resolve() in skip:
                continue
            mtime = path.stat().st_mtime
            if newest is None or mtime > newest:
                newest = mtime
    return newest


def _freshness_entry(name, result, gate_start, head, newest_change):
    path_text = result.get('path')
    if result.get('source') == 'run' and result.get('status') != 'absent':
        if head is None:
            return {'status':'fail', 'source':'run',
                    'summary':f'{name} live result cannot be verified: current HEAD SHA unavailable'}
        return {'status':'pass', 'source':'run', 'path':path_text, 'commit':head,
                'summary':f'{name} live result is fresh on HEAD {head}'}
    if result.get('status') == 'absent' or not path_text:
        return {'status':'absent', 'path':path_text,
                'summary':f'{name} report absent: {result.get("detail", "no report present")}'}
    path = Path(path_text)
    if not path.is_file():
        return {'status':'absent', 'path':str(path),
                'summary':f'{name} report absent: report file missing'}
    mtime = path.stat().st_mtime
    sha = report_commit(path)
    if head is None:
        return {'status':'fail', 'path':str(path), 'mtime':mtime, 'commit':sha,
                'summary':f'{name} report cannot be verified: current HEAD SHA unavailable'}
    if sha is None:
        return {'status':'fail', 'path':str(path), 'mtime':mtime, 'commit':None,
                'summary':f'{name} report has no commit SHA'}
    if sha != head:
        return {'status':'fail', 'path':str(path), 'mtime':mtime, 'commit':sha, 'head':head,
                'summary':f'{name} report commit SHA {sha} does not match current HEAD {head}'}
    if mtime < gate_start:
        return {'status':'stale', 'path':str(path), 'mtime':mtime, 'commit':sha,
                'gate_start_utc':gate_start,
                'summary':f'{name} report is stale: mtime {mtime} is older than gate start {gate_start}'}
    if newest_change is not None and mtime < newest_change:
        return {'status':'stale', 'path':str(path), 'mtime':mtime, 'commit':sha,
                'worktree_newest_change_utc':newest_change,
                'summary':f'{name} report is stale: mtime {mtime} is older than '
                          f'worktree newest change {newest_change}'}
    return {'status':'pass', 'path':str(path), 'mtime':mtime, 'commit':sha,
            'gate_start_utc':gate_start,
            'summary':f'{name} report is fresh and matches HEAD {sha}'}


def freshness(report_results):
    head = current_head()
    report_paths = [result.get('path') for result in report_results.values()
                    if result.get('source') != 'run' and result.get('path')]
    newest_change = worktree_newest_change(report_paths)
    reports = {}
    problems = []
    for name, result in report_results.items():
        entry = _freshness_entry(name, result, GATE_START, head, newest_change)
        reports[name] = entry
        if entry['status'] in ('fail', 'stale'):
            problems.append(entry['summary'])
    absent = [name for name, entry in reports.items() if entry['status'] == 'absent']
    if problems:
        status = 'fail'
        summary = 'Freshness check failed: ' + '; '.join(problems)
    elif absent:
        status = 'absent'
        summary = ('Freshness incomplete (absent, not pass): absent report(s): '
                   + '; '.join(f'{name} ({reports[name]["summary"]})' for name in absent))
    else:
        status = 'pass'
        summary = f'Freshness: all reports are fresh and match HEAD {head}'
    result = {'status':status, 'summary':summary, 'gate_start_utc':GATE_START, 'head':head,
              'worktree_newest_change_utc':newest_change, 'reports':reports}
    if absent:
        result['detail'] = summary
    if problems:
        result['problems'] = problems
    return result


def overall_summary(data):
    steps = ('brain', 'website_home', 'website_chat', 'mutation_record',
             'suite_result', 'coverage', 'outside_suites', 'freshness')
    failed = [name for name in steps if data[name]['status'] == 'fail']
    present = []
    absent = []
    absent_details = []
    for name in steps:
        step = data[name]
        if name == 'outside_suites':
            if step['status'] == 'absent':
                absent.append('outside_suites')
            else:
                present.append('outside_suites')
            for key in ('ios', 'mobile'):
                suite = step[key]
                if suite['status'] == 'absent':
                    absent.append(f'outside_suites.{key}')
                    absent_details.append(f'outside_suites.{key} ({suite.get("detail", "absent")})')
                else:
                    present.append(f'outside_suites.{key}')
        elif step['status'] == 'absent':
            absent.append(name)
            absent_details.append(f'{name} ({step.get("detail", "absent")})')
        else:
            present.append(name)
    if failed:
        status = 'fail'
        summary = 'Overall gate fail: failed steps: ' + ', '.join(failed)
        if absent_details:
            summary += '; absent checks: ' + '; '.join(absent_details)
    elif absent:
        status = 'absent'
        summary = ('Overall gate absent (not pass): absent checks: ' + '; '.join(absent_details) +
                   '; present checks passed: ' + ', '.join(present))
    else:
        status = 'pass'
        summary = 'Overall gate pass: all steps present and passed: ' + ', '.join(present)
    return {'status':status, 'summary':summary, 'steps_present':present,
            'steps_absent':absent, 'steps_failed':failed}


def report():
    data = {'format':'seth-verification-v1', 'checked_utc':int(time.time()),
            'brain':brain(), 'website_home':page('/', b'<html'),
            'website_chat':page('/chat', b'id="chat-form"'), 'mutation_record':mutation_record(),
            'suite_result':suite_result(), 'coverage':coverage_gate(),
            'outside_suites':outside_suites(),
            'scope':'Fixed local regression bundle, mutation record, suite result, coverage, outside suites, freshness and HTTP availability only. No live inference or deployment test.'}
    data['freshness'] = freshness({
        'suite_result': data['suite_result'], 'coverage': data['coverage'],
        'ios': data['outside_suites']['ios'], 'mobile': data['outside_suites']['mobile']})
    data['overall'] = overall_summary(data)
    return data


def main():
    data = report()
    stored = load_accepted_counts()
    updated, accepted = update_accepted_counts(data, stored)
    data['accepted_counts'] = updated
    if accepted:
        save_accepted_counts(updated)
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
    ok = ok and all(data[k]['status'] != 'fail' for k in
                    ('mutation_record','suite_result','coverage','outside_suites','freshness'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
