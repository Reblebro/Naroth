"""Fixed local smoke checks. No remote code downloads, chat submissions or activation."""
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
    'naroth_suite': 1514,
    'ios_companion': 111,
    'mobile_acceptance': 8,
}
MINIMUM_COVERAGE_STATEMENTS = 15134
GATE_VERSION = 'seth-suite-doctor-gate-r48'
PRODUCER_VERSION = 'seth-run-full-suite-r48'
ACCEPTED_COUNTS_FILE = 'accepted-counts.json'
OUTSIDE_SUITE_TIMEOUT = 120


def page(path, marker, return_log=False):
    start = time.monotonic()
    conn = http.client.HTTPConnection('127.0.0.1', 8766, timeout=5)
    try:
        conn.request('GET', path, headers={'Host':'127.0.0.1:8766'})
        response = conn.getresponse()
        body = response.read(LIMIT + 1)
        has_marker = marker in body
        ok = response.status == 200 and len(body) <= LIMIT and has_marker
        result = {'status':'pass' if ok else 'fail', 'http_status':response.status,
                  'elapsed_ms':round((time.monotonic()-start)*1000)}
        if return_log:
            raw = f'HTTP {response.status} bytes={len(body)} marker={has_marker}\n'
            return result, raw
        return result
    except (OSError, ValueError, http.client.HTTPException):
        return {'status':'unavailable'}
    finally:
        conn.close()


def _page_parts(value):
    if isinstance(value, tuple):
        return value[0], value[1]
    result = value
    return result, f"HTTP {result.get('http_status', '?')} status={result.get('status')}\n"


def brain():
    start = time.monotonic()
    try:
        p = subprocess.run([sys.executable, '-I', '-c',
                            'import sys,unittest; sys.path.insert(0,sys.argv[1]); '
                            's=unittest.defaultTestLoader.loadTestsFromNames(["test_synthesis65","test_chat65","test_exploration_chat"]); '
                            'r=unittest.TextTestRunner().run(s); print(r.testsRun); sys.exit(not r.wasSuccessful())', str(ROOT)],
                           cwd=ROOT, capture_output=True, timeout=20, check=False)
        def as_text(value):
            if isinstance(value, bytes):
                return value.decode('utf-8', 'replace')
            return value or ''
        stdout = as_text(p.stdout)
        count = int(stdout.strip())
        raw = as_text(p.stderr) + stdout
        raw_log = raw if re.search(r'(?m)^Ran \d+ tests? in ', raw) else None
        return {'status':'pass' if p.returncode == 0 and count == 30 else 'fail',
                'tests_run':count, 'raw_log':raw_log,
                'baseline':'v0.65-v0.62 approved local test bundle',
                'elapsed_ms':round((time.monotonic()-start)*1000)}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'status':'unavailable'}


def _mutation_record_recount(record_path):
    try:
        text = Path(record_path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return None
    lines = text.splitlines()
    rows = 0
    for line in lines:
        if not line.startswith('| R'):
            continue
        cells = [part.strip() for part in re.split(r'(?<!\\)\|', line.strip())[1:-1]]
        if len(cells) in (4, 5) and re.match(
                r'^(?:KILLED|SURVIVED|EQUIVALENT|TIMEOUT)\b', cells[-1]):
            rows += 1
    start = totals_at = None
    for index, line in enumerate(lines):
        if re.match(r'^### Running list of modules swept', line):
            start = index
        elif start is not None and re.match(r'^Running totals across rounds', line):
            totals_at = index
            break
    modules = mutants = 0
    if start is not None and totals_at is not None:
        for line in lines[start + 1:totals_at]:
            match = re.match(r'^\| `([^`]+)` \| ([^|]+?) \| (\d+) \|$', line)
            if match:
                modules += 1
                mutants += int(match.group(3))
    matches = re.findall(r'Remaining unswept.*?production Python files:\s*\*\*([^*]+)\*\*',
                         text, re.S)
    unswept = None
    if matches:
        value = matches[-1].strip()
        unswept = 'none' if value.lower().startswith('none') else value
    return {'rows':rows, 'modules':modules, 'mutants':mutants, 'unswept':unswept}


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
        recounted = _mutation_record_recount(record)
        stated_match = re.match(
            r'OK: verified (\d+) mutation rows, (\d+) modules, (\d+) mutants, '
            r'unswept production Python files: (.+)$', summary)
        problems = []
        if recounted is not None and stated_match:
            stated = {'rows':int(stated_match.group(1)),
                      'modules':int(stated_match.group(2)),
                      'mutants':int(stated_match.group(3)),
                      'unswept':stated_match.group(4).strip()}
            if recounted['rows'] != stated['rows']:
                problems.append(f'recount_mismatch: {record}: mutation rows stated '
                                f'{stated["rows"]}, recounted {recounted["rows"]}')
            if recounted['modules'] != stated['modules']:
                problems.append(f'recount_mismatch: {record}: modules stated '
                                f'{stated["modules"]}, recounted {recounted["modules"]}')
            if recounted['mutants'] != stated['mutants']:
                problems.append(f'recount_mismatch: {record}: mutants stated '
                                f'{stated["mutants"]}, recounted {recounted["mutants"]}')
            if recounted['unswept'] != stated['unswept']:
                problems.append(f'recount_mismatch: {record}: unswept stated '
                                f'{stated["unswept"]}, recounted {recounted["unswept"]}')
        else:
            problems.append(f'recount_mismatch: {record}: cannot recount mutation record summary')
        raw_log = stdout + stderr
        if problems:
            return {'status':'fail', 'summary':'Mutation record check failed: ' + '; '.join(problems),
                    'problems':problems, 'raw_log':raw_log, 'elapsed_ms':elapsed}
        return {'status':'pass', 'summary':summary, 'raw_log':raw_log,
                'recount':{'rows':int(stated_match.group(1)), 'modules':int(stated_match.group(2)),
                           'mutants':int(stated_match.group(3)), 'unswept':stated_match.group(4).strip()},
                'elapsed_ms':elapsed}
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


def _filter_reasons(text):
    reasons = []

    def add(reason):
        if reason not in reasons:
            reasons.append(reason)

    for line in text.splitlines():
        stripped = line.strip()
        match = re.match(r'^(Run-Mode|Discovery-Mode|Discovery-Pattern|Discovery-Scope|'
                         r'Discovery-Path|Run-Command|Command|Invocation|Run-Args|Filter|'
                         r'Filtered|Filter-Args):\s*(.*)$', stripped)
        if match:
            key, value = match.group(1), match.group(2).strip()
        elif re.match(r'^(?:python3?|pytest|unittest)\b', stripped):
            key, value = 'command line', stripped
        else:
            continue
        if key == 'Run-Mode' and value == 'full-discovery':
            continue
        if key == 'Discovery-Pattern' and value == 'test_*.py':
            continue
        if key in ('Run-Mode', 'Discovery-Mode') and value not in ('full', 'full-discovery'):
            add(f"run mode '{value}' is not full-discovery")
        if key == 'Discovery-Pattern':
            add(f'discovery pattern {value} filters modules')
        before = len(reasons)
        for found in re.finditer(r'(?:^|\s)-k\s+(\S+)', value):
            add(f'name filter -k {found.group(1)}')
        for found in re.finditer(r'(?:^|\s)-m\s+(\S+)', value):
            if found.group(1) not in ('unittest', 'coverage'):
                add(f'module filter -m {found.group(1)}')
        if 'discover' in value:
            for found in re.finditer(r'(?:^|\s)-s\s+(\S+)', value):
                if found.group(1) not in ('.', './'):
                    add(f'discover limited to folder {found.group(1)}')
        if key in ('Run-Command', 'Command', 'Invocation', 'Run-Args', 'Discovery-Path',
                   'Discovery-Scope', 'Filter', 'Filtered', 'Filter-Args', 'command line'):
            for test_path in re.findall(r'(?<![\w.-])([\w./-]*test_[\w.-]+\.py)(?![\w.-])', value):
                add(f'single file path {test_path}')
            if len(reasons) == before:
                if key in ('Filter', 'Filtered', 'Filter-Args', 'Discovery-Scope'):
                    add(f'filter {key.lower()} {value}')
                elif key == 'Discovery-Path':
                    add(f'single path {value}')
    return reasons


def _command_environment_issues(text, side):
    issues = []
    if re.search(r'(?mi)^\s*Run-Command\s*:\s*\S[^\r\n]*$', text) is None:
        issues.append(f'missing run command: {side} has no Run-Command line')
    if re.search(r'(?mi)^\s*Run-Environment\s*:\s*\S[^\r\n]*$', text) is None:
        issues.append(f'missing run environment: {side} has no Run-Environment line')
    return issues


def _parse_module_lines(text):
    modules = []
    for line in text.splitlines():
        match = re.match(r'^Module-Tests:\s*(\S+)\s+(\d+)(.*)$', line.strip())
        if not match:
            continue
        extras = match.group(3)

        def number(name):
            found = re.search(rf'\b{name}\s*=\s*(\d+)\b', extras)
            return int(found.group(1)) if found else None

        time_match = re.search(r'\btime\s*=\s*([0-9]+(?:\.[0-9]+)?)s?\b', extras)
        result_match = re.search(r'\bresult\s*=\s*([A-Za-z0-9_-]+)', extras)
        modules.append({'module':match.group(1), 'count':int(match.group(2)),
                        'passed':number('passed'), 'failed':number('failed'),
                        'errors':number('errors'), 'skipped':number('skipped'),
                        'time':float(time_match.group(1)) if time_match else None,
                        'result':result_match.group(1).lower() if result_match else None})
    return modules


def _module_count_issues(text, loader_counts):
    issues = []
    logged = {entry['module'] for entry in _parse_module_lines(text)}
    discovered = set(re.findall(r'(?m)^Discovery-Module:\s*(\S+)\s*$', text))
    for module in sorted(set(loader_counts) - logged):
        issues.append(f'loader module missing: {module} has no Module-Tests line')
    for module in sorted(logged - set(loader_counts)):
        issues.append(f'unknown module evidence: {module} is not collected by unittest loader')
    for module in sorted(set(loader_counts) - discovered):
        issues.append(f'loader discovery missing: {module} has no Discovery-Module line')
    for module in sorted(discovered - set(loader_counts)):
        issues.append(f'unknown discovered module: {module} is not collected by unittest loader')
    for entry in _parse_module_lines(text):
        module = entry['module']
        expected = loader_counts.get(module)
        if expected is not None and entry['count'] != expected:
            issues.append(f'module count mismatch: {module} log says {entry["count"]} tests '
                          f'but unittest loader collects {expected}')
    return issues


_SAMPLE_CODE = '''import json, sys, unittest
module = sys.argv[1]
suite = unittest.defaultTestLoader.loadTestsFromName(module)
result = unittest.TextTestRunner(verbosity=0).run(suite)
failed = len(result.failures)
errors = len(result.errors)
skipped = len(result.skipped)
total = result.testsRun
print(json.dumps({'count': total, 'passed': total-failed-errors-skipped,
                  'failed': failed, 'errors': errors, 'skipped': skipped,
                  'result': 'fail' if failed or errors else 'skipped' if skipped == total
                  else 'pass'}))
'''


def _sample_module_issues(text, root=None):
    root = Path(root or ROOT)
    entries = {entry['module']: entry for entry in _parse_module_lines(text)}
    module = 'test_bridge48.py' if 'test_bridge48.py' in entries else next(iter(sorted(entries)), None)
    if module is None:
        return ['sample module check failed: suite log has no Module-Tests lines']
    try:
        with tempfile.TemporaryDirectory(prefix='naroth-gate-sample-') as temp:
            scratch = Path(temp) / 'naroth'
            shutil.copytree(root, scratch, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            name = '.'.join(Path(module).with_suffix('').parts)
            proc = subprocess.run([sys.executable, '-B', '-c', _SAMPLE_CODE, name],
                                  cwd=scratch, capture_output=True, text=True,
                                  timeout=120, check=False)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return [f'sample module check failed: {module}: {exc}']
    if proc.returncode != 0:
        return [f'sample module check failed: {module}: scratch run exited {proc.returncode}']
    try:
        actual = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return [f'sample module check failed: {module}: scratch run produced no result']
    fields = ('count', 'passed', 'failed', 'errors', 'skipped', 'result')
    for field in fields:
        if entries[module][field] != actual.get(field):
            return [f'sample module mismatch: {module} {field} log says '
                    f'{entries[module][field]} but scratch run says {actual.get(field)}']
    return []


_LOADER_COUNT_CODE = '''import json, sys, unittest\nroot = sys.argv[1]\nsys.path.insert(0, root)\nsuite = unittest.defaultTestLoader.discover(root, pattern='test_*.py', top_level_dir=root)\ncounts = {}\ndef walk(item):\n    try:\n        children = iter(item)\n    except TypeError:\n        children = None\n    if children is None:\n        module = getattr(item.__class__, '__module__', '')\n        method = getattr(item, '_testMethodName', None)\n        if method and module != 'unittest.loader':\n            counts[module] = counts.get(module, 0) + 1\n        return\n    for child in children:\n        walk(child)\nwalk(suite)\nprint(json.dumps(counts))\n'''


def _loader_module_counts(root=None):
    root = Path(root or ROOT)
    if not root.is_dir():
        return None, f'cannot collect unittest loader counts: {root} is not a directory'
    try:
        proc = subprocess.run([sys.executable, '-B', '-c', _LOADER_COUNT_CODE, str(root)],
                              cwd=root, capture_output=True, text=True, timeout=120, check=False)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return None, f'cannot collect unittest loader counts: {exc}'
    if proc.returncode != 0:
        stderr = (proc.stderr or proc.stdout or '').strip().splitlines()
        detail = stderr[-1] if stderr else 'loader failed'
        return None, f'cannot collect unittest loader counts: {detail}'
    lines = (proc.stdout or '').strip().splitlines()
    if not lines:
        return None, 'cannot collect unittest loader counts: loader produced no output'
    try:
        raw = json.loads(lines[-1])
    except ValueError:
        return None, 'cannot collect unittest loader counts: loader output is not JSON'
    if not isinstance(raw, dict):
        return None, 'cannot collect unittest loader counts: loader output is not a count map'
    counts = {}
    for module, count in raw.items():
        try:
            counts[module.replace('.', '/') + '.py'] = int(count)
        except (TypeError, ValueError):
            return None, 'cannot collect unittest loader counts: loader count is not an integer'
    return counts, None


def _run_evidence_issues(text):
    issues = []
    start_match = re.search(r'Run-Start:\s*([0-9]+(?:\.[0-9]+)?)(?=\s|$)', text)
    if start_match is None:
        issues.append('suite log has no start marker (Run-Start: <epoch>)')
    if re.search(r'Run-Mode:\s*\S+', text) is None:
        issues.append('whole-suite evidence missing: Run-Mode full-discovery marker not found')
    filtered = _filter_reasons(text)
    if filtered:
        issues.append('filtered run rejected: ' + '; '.join(filtered))
    issues.extend(_command_environment_issues(text, 'suite log'))
    discovered = []
    for line in text.splitlines():
        match = re.match(r'^Discovery-Module:\s*(\S+)\s*$', line.strip())
        if match:
            discovered.append(match.group(1))
    modules = _parse_module_lines(text)
    module_names = {entry['module'] for entry in modules}
    for entry in modules:
        module = entry['module']
        count = entry['count']
        skipped_count = entry['skipped']
        result = entry['result']
        if count == 0:
            issues.append(f'empty module: {module} ran 0 tests')
        elif skipped_count == count or result in (
                'skipped', 'all-skipped', 'all_skipped', 'allskipped', 'skip'):
            issues.append(f'all tests skipped in module: {module} '
                          f'(skipped={skipped_count if skipped_count is not None else count}, '
                          f'tests={count})')
        if result in ('import-error', 'import_failed', 'import-failed', 'importerror'):
            issues.append(f'module import failed: {module} failed to import')
        fields = [entry.get(name) for name in ('passed', 'failed', 'errors', 'skipped')]
        missing_fields = [name for name, value in zip(
            ('passed', 'failed', 'errors', 'skipped'), fields) if value is None]
        for name in missing_fields:
            issues.append(f'module arithmetic mismatch: {module} line is missing {name}')
        if not missing_fields:
            passed, failed_count, error_count, skipped_count_value = fields
            total_parts = passed + failed_count + error_count + skipped_count_value
            if total_parts != count:
                issues.append(f'module arithmetic mismatch: {module} says tests={count} but '
                              f'passed={passed} + failed={failed_count} + errors={error_count} '
                              f'+ skipped={skipped_count_value} = {total_parts}')
        if entry['time'] is None:
            issues.append(f'module time missing: {module} has no time on Module-Tests line')
    for module in discovered:
        if module not in module_names:
            issues.append(f'missing module evidence: {module} has no Module-Tests line')
    declared = re.search(r'(?m)^Discovery-Modules:\s*(\d+)\s*$', text)
    if declared and modules and int(declared.group(1)) != len(modules):
        issues.append(f'module evidence mismatch: Discovery-Modules says {int(declared.group(1))} '
                      f'but Module-Tests lists {len(modules)}')
    summary_time = None
    for line in text.splitlines():
        if line.strip().startswith('Summary:'):
            found = re.search(r'\btime\s*=\s*([0-9]+(?:\.[0-9]+)?)s?\b', line)
            if found:
                summary_time = float(found.group(1))
    if summary_time is None:
        found = re.search(r'(?m)^Ran \d+ tests? in ([0-9]+(?:\.[0-9]+)?)s', text)
        if found:
            summary_time = float(found.group(1))
    if modules and all(entry['time'] is not None for entry in modules):
        module_sum = sum(entry['time'] for entry in modules)
        if summary_time is None:
            issues.append('suite time missing: suite log has no Summary time or Ran time')
        elif abs(summary_time - module_sum) > 0.05 * module_sum:
            issues.append(f'suite time mismatch: suite total time {summary_time:.2f}s is not '
                          f'within 5% of module time sum {module_sum:.2f}s')
    failed = []
    for pattern in (r'(?mi)^Import-Failed:\s*(\S+)\s*$',
                    r'_FailedTest\.([A-Za-z_]\w*)',
                    r"ImportError while importing test module ['\"]([^'\"]+)['\"]",
                    r'Failed to import test module:\s*(\S+)'):
        for match in re.finditer(pattern, text):
            name = match.group(1).rstrip('.,:')
            if name not in failed:
                failed.append(name)
    for module in failed:
        issues.append(f'module import failed: {module} failed to import')
    return issues, (float(start_match.group(1)) if start_match else None)


def _version_issues(text, side):
    gate_match = re.search(r'(?mi)^\s*Gate-Version\s*:\s*(\S+)\s*$', text)
    producer_match = re.search(r'(?mi)^\s*Producer-Version\s*:\s*(\S+)\s*$', text)
    gate_version = gate_match.group(1) if gate_match else None
    producer_version = producer_match.group(1) if producer_match else None
    issues = []
    if gate_version is None:
        issues.append(f'gate version unbound: {side} has no Gate-Version '
                      f'(running gate {GATE_VERSION})')
    elif gate_version != GATE_VERSION:
        issues.append(f'gate version mismatch: {side} gate version {gate_version} does not match '
                      f'running gate version {GATE_VERSION}; evidence gate is stale')
    if producer_version is None:
        issues.append(f'producer version unbound: {side} has no Producer-Version '
                      f'(running producer {PRODUCER_VERSION})')
    elif producer_version != PRODUCER_VERSION:
        issues.append(f'producer version mismatch: {side} producer version {producer_version} '
                      f'does not match running producer version {PRODUCER_VERSION}; '
                      'evidence producer is stale')
    return issues, {'gate_version':gate_version, 'producer_version':producer_version}


def _line_evidence_binding(line):
    match = re.search(r'(?:commit|sha)\s*[=:]\s*([0-9a-fA-F]{40})\b', line or '', re.I)
    if match is None:
        match = re.search(r'\b([0-9a-fA-F]{40})\b', line or '')
    commit = match.group(1).lower() if match else None
    dirty = None
    dirty_match = re.search(r'\bdirty\s*[=:]\s*(yes|true|1|no|false|0)\b', line or '', re.I)
    if dirty_match:
        dirty = dirty_match.group(1).lower() in ('yes', 'true', '1')
    elif re.search(r'\b(?:not[-_ ]dirty|clean)\b', line or '', re.I):
        dirty = False
    elif re.search(r'\bdirty\b', line or '', re.I):
        dirty = True
    return commit, dirty


def _suite_binding(text):
    lines = [line.strip() for line in text.splitlines()]
    start_line = next((line for line in lines if 'Run-Start:' in line), '')
    start_commit, dirty = _line_evidence_binding(start_line)
    summary_line = next((line for line in lines if line.startswith('Summary:')), '')
    summary_commit, summary_dirty = _line_evidence_binding(summary_line)
    commit_line = next((line for line in lines if re.match(r'^(?:Commit|Run-Commit)\s*:', line)), '')
    end_commit, end_dirty = _line_evidence_binding(commit_line)
    dirty_line = next((line for line in lines if re.match(r'^(?:Dirty|Run-Dirty)\s*:', line)), '')
    _, dirty_line_value = _line_evidence_binding(dirty_line)
    flags = [value for value in (dirty, summary_dirty, end_dirty, dirty_line_value)
             if value is not None]
    return {'start_commit':start_commit,
            'summary_commits':[commit for commit in (summary_commit, end_commit) if commit],
            'dirty':any(flags)}


def _coverage_evidence(text):
    lines = [line.strip() for line in text.splitlines()]
    start_line = next((line for line in lines if 'Coverage-Start:' in line), '')
    start_match = re.search(r'Coverage-Start:\s*([0-9]+(?:\.[0-9]+)?)(?=\s|$)', start_line)
    tests_match = re.search(r'Coverage-Tests:\s*(\d+)(?=\s|$)', text)
    start_commit, dirty = _line_evidence_binding(start_line)
    commit_line = next((line for line in lines
                        if re.match(r'^(?:Coverage-Commit|Commit)\s*:', line)), '')
    explicit_commit, explicit_dirty = _line_evidence_binding(commit_line)
    dirty_line = next((line for line in lines
                       if re.match(r'^(?:Coverage-Dirty|Dirty)\s*:', line)), '')
    _, dirty_line_value = _line_evidence_binding(dirty_line)
    commit = start_commit or explicit_commit
    secondary = ([explicit_commit]
                 if start_commit and explicit_commit and start_commit != explicit_commit else [])
    flags = [value for value in (dirty, explicit_dirty, dirty_line_value)
             if value is not None]
    return {'start':float(start_match.group(1)) if start_match else None,
            'tests':int(tests_match.group(1)) if tests_match else None,
            'commit':commit, 'secondary_commits':secondary, 'dirty':any(flags)}


def _is_ancestor(older, newer):
    for directory in (ROOT, Path.cwd()):
        try:
            proc = subprocess.run(['git', '-C', str(directory), 'merge-base',
                                   '--is-ancestor', older, newer],
                                  capture_output=True, text=True, timeout=10, check=False)
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode == 0:
            return True
        if proc.returncode == 1:
            return False
    return None


def _stale_side(evidence_commit, head):
    if _is_ancestor(evidence_commit, head) is True:
        return 'evidence is stale'
    if _is_ancestor(head, evidence_commit) is True:
        return 'commit under test is stale'
    return 'evidence is stale'


def _head_commit_issue(side, evidence_commit, head):
    if head is None:
        return (f'evidence commit mismatch: {side} commit {evidence_commit} has no '
                'commit under test; evidence is stale')
    stale = _stale_side(evidence_commit, head)
    return (f'evidence commit mismatch: {side} commit {evidence_commit} does not match '
            f'commit under test {head}; {stale}')


def _summary_commit_issue(side, primary_label, primary, secondary, head):
    if head is not None and secondary == head and primary != head:
        stale = f'{primary_label} is stale'
    elif head is not None and primary == head and secondary != head:
        stale = f'{side} summary is stale'
    else:
        stale = 'evidence is stale'
    return (f'evidence commit mismatch: {primary_label} commit {primary} does not match '
            f'{side} summary commit {secondary} (commit under test {head}); {stale}')


def _suite_binding_issues(text, head):
    binding = _suite_binding(text)
    primary = binding['start_commit']
    issues = []
    if primary is None:
        issues.append('evidence is unbound: suite log Run-Start line has no commit SHA')
    else:
        if head is None or primary != head:
            issues.append(_head_commit_issue('suite evidence', primary, head))
        for secondary in binding['summary_commits']:
            if secondary != primary:
                issues.append(_summary_commit_issue(
                    'suite', 'suite Run-Start line', primary, secondary, head))
    if not binding['summary_commits']:
        issues.append('evidence is unbound: suite summary has no commit SHA')
    if binding['dirty']:
        issues.append(f'dirty tree evidence refused: suite log Run-Start commit '
                      f'{primary or "unbound"} reports dirty tree; release gate requires clean evidence')
    return issues, binding


def _coverage_binding_issues(evidence, head):
    commit = evidence['commit']
    issues = []
    if commit is None:
        issues.append('evidence is unbound: coverage data has no commit SHA')
    else:
        if head is None or commit != head:
            issues.append(_head_commit_issue('coverage evidence', commit, head))
        for secondary in evidence['secondary_commits']:
            issues.append(_summary_commit_issue(
                'coverage', 'coverage data', commit, secondary, head))
    if evidence['dirty']:
        issues.append(f'dirty tree evidence refused: coverage data commit '
                      f'{commit or "unbound"} reports dirty tree; release gate requires clean evidence')
    return issues


def _suite_evidence_for_stitch(suite_path):
    if not suite_path.is_file():
        return None
    text = suite_path.read_text(encoding='utf-8', errors='replace')
    start_line = next((line for line in text.splitlines() if 'Run-Start:' in line), '')
    start_match = re.search(r'Run-Start:\s*([0-9]+(?:\.[0-9]+)?)(?=\s|$)', start_line)
    if start_match is None or re.search(r'Run-Mode:\s*full-discovery\b', text) is None:
        return None
    total_match = re.search(r'Summary: total=(\d+)', text)
    if total_match is None:
        total_match = re.search(r'Ran (\d+) tests? in ', text)
    start_commit, _ = _line_evidence_binding(start_line)
    return {'start':float(start_match.group(1)),
            'tests':int(total_match.group(1)) if total_match else None,
            'commit':start_commit}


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
    head = current_head()
    stored_state = load_accepted_counts()
    stored_count = stored_state['naroth_suite']
    stored_skips = stored_state['skip_names'].get('naroth_suite', [])
    base = {'path':str(path), 'excluded_ios_skips':list(EXCLUDED_IOS_SKIPS),
            'excluded_ios_note':IOS_SKIP_NOTE, 'min_tests':min_tests,
            'stored_count':stored_count, 'head':head,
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
    text = path.read_text(encoding='utf-8', errors='replace')
    for line in text.splitlines():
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
    evidence_issues, run_start = _run_evidence_issues(text)
    problems.extend(evidence_issues)
    binding_issues, suite_binding = _suite_binding_issues(text, head)
    problems.extend(binding_issues)
    version_issues, version_info = _version_issues(text, 'suite')
    problems.extend(version_issues)
    loader_counts, loader_error = _loader_module_counts()
    if loader_error:
        problems.append(f'module count check failed: {loader_error}')
    else:
        problems.extend(_module_count_issues(text, loader_counts))
        if not problems:
            problems.extend(_sample_module_issues(text))
    suite_commit = suite_binding['start_commit']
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
    if stated_skips != len(body_skips):
        problems.append(_skip_failure_message(
            'Naroth', stated_skips, body_skips, status_line,
            'skip count does not match named skip lines; no unnamed or count-only skips allowed'))
    suite_disallowed = [name for name in body_skips if name not in ALLOWED_NAROTH_SKIPS]
    if suite_disallowed:
        problems.append(_skip_failure_message(
            'Naroth', stated_skips, body_skips, status_line,
            f'named skip is not allowed (allowed_skips={ALLOWED_NAROTH_SKIPS!r} allows nothing)'))
    if total < stored_count and not _skip_exception(body_skips, ALLOWED_NAROTH_SKIPS, stored_skips):
        problems.append(f'{path}: regressed: Naroth suite total {total} is lower than '
                        f'stored accepted count {stored_count}')
    result = {**base, 'tests':total, 'passed':passed, 'failed':failed, 'errors':errors, 'skipped':skipped,
              'statement_count':statement_count, 'run_start':run_start,
              'evidence_commit':suite_commit, 'evidence_dirty':suite_binding['dirty'],
              'gate_version':GATE_VERSION, 'producer_version':PRODUCER_VERSION,
              'evidence_gate_version':version_info['gate_version'],
              'evidence_producer_version':version_info['producer_version'],
              'status_line_skips':status_counts['skipped'] if status_counts is not None else None,
              'report_body_skips':body_skips}
    if problems:
        return {**result, 'status':'fail', 'problems':problems,
                'summary':'Suite result check failed: ' + '; '.join(problems)}
    return {**result, 'status':'pass',
            'summary':f'Naroth suite: {total} tests, {passed} passed, 0 failed, 0 errors, 0 skipped; '
                      'pre-existing conditional iOS skips excluded by name (see excluded_ios_skips); '
                      f'evidence bound to commit {suite_commit} on a clean tree; '
                      f'gate version {GATE_VERSION}, producer version {PRODUCER_VERSION}'}


def coverage_gate():
    configured = os.environ.get('NAROTH_COVERAGE_REPORT')
    path = Path(configured) if configured else ROOT / 'docs' / 'coverage-summary.txt'
    head = current_head()
    stored_state = load_accepted_counts()
    stored_statements = stored_state['coverage_statements']
    base = {'path':str(path), 'min_percent':MIN_COVERAGE_PERCENT,
            'max_missed_statements':MAX_MISSED_STATEMENTS,
            'stored_statements':stored_statements,
            'threshold':'100% coverage and 0 missed statements allowed', 'head':head}
    if not path.is_file():
        if configured:
            return {**base, 'status':'fail', 'summary':f'coverage report not found: {path}',
                    'problems':[f'coverage report not found: {path}']}
        suite_configured = os.environ.get('NAROTH_SUITE_REPORT')
        suite_path = Path(suite_configured) if suite_configured else ROOT / 'docs' / 'suite-result.txt'
        if suite_path.is_file():
            problem = (f'stitched_evidence: coverage data is missing: {path}; '
                       f'suite log present {suite_path}')
            return {**base, 'status':'fail', 'summary':problem, 'problems':[problem]}
        return {**base, 'status':'absent', 'detail':f'coverage report not present ({path}); check not run'}
    total_line = None
    files_checked = 0
    file_statements = 0
    file_missed_total = 0
    problems = []
    text = path.read_text(encoding='utf-8', errors='replace')
    coverage_evidence = _coverage_evidence(text)
    for line in text.splitlines():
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
    problems.extend(_coverage_binding_issues(coverage_evidence, head))
    version_issues, version_info = _version_issues(text, 'coverage')
    problems.extend(version_issues)
    problems.extend(_command_environment_issues(text, 'coverage report'))
    suite_evidence = _suite_evidence_for_stitch(suite_path)
    if suite_evidence is not None:
        if suite_evidence['commit'] and coverage_evidence['commit'] and \
                suite_evidence['commit'] != coverage_evidence['commit']:
            if suite_evidence['commit'] == head:
                stale = 'coverage data is stale'
            elif coverage_evidence['commit'] == head:
                stale = 'suite log is stale'
            else:
                stale = 'evidence is stale'
            problems.append(f'evidence commit mismatch: suite log commit {suite_evidence["commit"]} '
                            f'does not match coverage data commit {coverage_evidence["commit"]} '
                            f'(commit under test {head}); {stale}')
        if coverage_evidence['start'] is None or coverage_evidence['tests'] is None:
            problems.append('stitched_evidence: coverage data is missing start time or test count '
                            'markers (Coverage-Start:, Coverage-Tests:)')
        else:
            if coverage_evidence['start'] != suite_evidence['start']:
                stale = ('coverage data is stale'
                         if coverage_evidence['start'] < suite_evidence['start']
                         else 'suite log is stale')
                problems.append(f"stitched_evidence: start time differs: suite log Run-Start "
                                f"{suite_evidence['start']}, coverage data Coverage-Start "
                                f"{coverage_evidence['start']}; {stale}")
            if suite_evidence['tests'] is not None and coverage_evidence['tests'] != suite_evidence['tests']:
                stale = ('coverage data is stale'
                         if coverage_evidence['tests'] < suite_evidence['tests']
                         else 'suite log is stale')
                problems.append(f"stitched_evidence: test count differs: suite log says "
                                f"{suite_evidence['tests']}, coverage data says "
                                f"{coverage_evidence['tests']}; {stale}")
            if path.stat().st_mtime < suite_path.stat().st_mtime:
                problems.append(f'stitched_evidence: coverage file {path} is older than suite log '
                                f'{suite_path}; coverage data is stale')
    suite_log = step_log_path('suite_result')
    coverage_log = step_log_path('coverage')
    if suite_log.is_file() and coverage_log.is_file() and \
            coverage_log.stat().st_mtime < suite_log.stat().st_mtime:
        problems.append(f'stitched_evidence: coverage file {coverage_log} is older than suite log '
                        f'{suite_log}; coverage data is stale')
    if statements < stored_statements:
        problems.append(f'{path}: regressed: coverage statements {statements} is lower than '
                        f'stored accepted count {stored_statements}')
    result = {**base, 'statements':statements, 'missed':missed, 'cover_percent':percent,
              'files_checked':files_checked, 'file_statements':file_statements,
              'file_missed':file_missed_total, 'suite_statements':suite_statements,
              'coverage_start':coverage_evidence['start'],
              'coverage_tests':coverage_evidence['tests'],
              'evidence_commit':coverage_evidence['commit'],
              'evidence_dirty':coverage_evidence['dirty'],
              'gate_version':GATE_VERSION, 'producer_version':PRODUCER_VERSION,
              'evidence_gate_version':version_info['gate_version'],
              'evidence_producer_version':version_info['producer_version'],
              'suite_run_start':suite_evidence['start'] if suite_evidence is not None else None,
              'suite_evidence_commit':(suite_evidence['commit']
                                       if suite_evidence is not None else None)}
    if problems:
        return {**result, 'status':'fail', 'problems':problems,
                'summary':f'Coverage check failed: {statements} statements, {missed} missed, {percent:g}% '
                          f'(threshold 100%, 0 missed allowed): ' + '; '.join(problems)}
    return {**result, 'status':'pass',
            'summary':f'Coverage: {statements} statements, {missed} missed, {percent:g}% '
                      'threshold 100%, 0 missed allowed; '
                      f'evidence bound to commit {coverage_evidence["commit"]} on a clean tree; '
                      f'gate version {GATE_VERSION}, producer version {PRODUCER_VERSION}'}


def _skip_failure_message(label, stated, names, status_line, reason):
    name_text = ', '.join(f"'{name}'" for name in names) if names else '(no named skip)'
    return (f'{label} suite skip {name_text}: {reason}; stated {stated} skipped test(s), '
            f'counted {len(names)} named skip line(s); status line {status_line or "missing"}')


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
            'skips':counts['skips'], 'skipped_names':skipped_names, 'min_tests':min_tests,
            'status_line':status_line,
            'allowed_skips':list(allowed_skips) if allowed_skips is not None else None}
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
    named_count = len(skipped_names)
    if counts['skips'] > named_count:
        problems.append(f'{reference}: unaccounted: {label} suite states {counts["skips"]} skipped '
                        f'test(s) but lists {named_count} named skipped test(s)')
    if counts['skips'] != named_count:
        problems.append(_skip_failure_message(
            label, counts['skips'], skipped_names, status_line,
            'skip count does not match named skip lines; no unnamed or count-only skips allowed'))
    allowed = set(allowed_skips or ())
    disallowed = [name for name in skipped_names if name not in allowed]
    if disallowed:
        allowed_desc = ('None' if allowed_skips is None
                        else '(' + ', '.join(repr(item) for item in allowed_skips) + ')')
        problems.append(_skip_failure_message(
            label, counts['skips'], skipped_names, status_line,
            f'named skip is not allowed (allowed_skips={allowed_desc} allows nothing)'))
    if allowed_skips is not None:
        if counts['skips'] != len(allowed_skips):
            problems.append(f'{label} skip count is {counts["skips"]}; expected {len(allowed_skips)} named skips')
            if counts['skips'] == named_count and not disallowed and not sorted(set(allowed_skips) - set(skipped_names)):
                problems.append(_skip_failure_message(
                    label, counts['skips'], skipped_names, status_line,
                    f'skip count does not match allowed_skips length {len(allowed_skips)}'))
        unexpected = sorted(set(skipped_names) - set(allowed_skips))
        if unexpected:
            problems.append(f'{label} has skip name(s) not on allowed list: ' + ', '.join(unexpected))
        missing = sorted(set(allowed_skips) - set(skipped_names))
        if missing:
            problems.append(f'{label} is missing allowed skip name(s): ' + ', '.join(missing))
            problems.append(_skip_failure_message(
                label, counts['skips'], skipped_names, status_line,
                'allowed skip name(s) are missing: ' + ', '.join(missing)))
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
    if source == 'run':
        result['raw_log'] = text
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
    match = re.search(r'(?mi)^\s*(?:#\s*)?(?:Coverage-)?commit:\s*([0-9a-f]{7,64})\s*$',
                      path.read_text(encoding='utf-8', errors='replace'))
    return match.group(1).lower() if match else None


def step_log_dir():
    configured = os.environ.get('NAROTH_STEP_LOG_DIR')
    return Path(configured) if configured else ROOT / 'docs' / 'step-logs'


def step_log_path(step):
    return step_log_dir() / f'{step}.log'


def _step_log_error(step, report_path, head):
    path = step_log_path(step)
    if not path.is_file():
        return (f'recount_mismatch: {report_path} (raw log {path}): step log missing',
                path)
    sha = report_commit(path)
    if head is None or sha != head:
        return (f'recount_mismatch: {report_path} (raw log {path}): commit stated {sha}, '
                f'recounted HEAD {head}', path)
    return None, path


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
    logs = step_log_dir().resolve()
    newest = None
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ('.git', '__pycache__')]
        if Path(dirpath).resolve().is_relative_to(logs):
            continue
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
                'summary':f'{name} report commit SHA {sha} does not match current HEAD {head}; '
                          f'recount_mismatch: {path} stated commit {sha}, recounted HEAD {head}'}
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


def _parse_status_line(status_line):
    match = re.match(r'^(OK|FAILED)(?:\s*\(([^)]*)\))?$', status_line or '')
    counts = {'failures':0, 'errors':0, 'skips':0}
    if match and match.group(2):
        for key, value in re.findall(r'(failures|errors|skipped)=(\d+)', match.group(2)):
            counts[key if key != 'skipped' else 'skips'] = int(value)
    return (match.group(1) if match else None), counts


def _raw_suite_counts(text):
    ran = None
    status_line = None
    named_skips = 0
    for line in text.splitlines():
        match = re.match(r'^Ran (\d+) tests? in ', line)
        if match:
            ran = int(match.group(1))
        if re.match(r'^(OK|FAILED)\b', line):
            status_line = line.strip()
        if re.match(r'^\s*[A-Za-z_][\w.]*(?:\s+\([^)]+\))?\s+\.\.\.\s+skipped(?:\s|$)', line):
            named_skips += 1
    status, counts = _parse_status_line(status_line)
    counts['tests'] = ran
    counts['skips'] = max(counts['skips'], named_skips)
    counts['named_skips'] = named_skips
    counts['status'] = status
    return counts


def _raw_outside_counts(text):
    ran = None
    status_line = None
    result_tests = result_failures = result_errors = result_skips = 0
    for line in text.splitlines():
        match = re.match(r'^Ran (\d+) tests? in ', line)
        if match:
            ran = int(match.group(1))
        if re.match(r'^(OK|FAILED)\b', line):
            status_line = line.strip()
        match = re.match(r'^test_\S+ \([^)]+\) \.\.\. '
                         r'(ok|skipped|FAIL|ERROR|expected failure|unexpected success)(?:\s|$)', line)
        if match:
            outcome = match.group(1)
            result_tests += 1
            if outcome == 'skipped':
                result_skips += 1
            elif outcome in ('FAIL', 'unexpected success'):
                result_failures += 1
            elif outcome == 'ERROR':
                result_errors += 1
    status, counts = _parse_status_line(status_line)
    if result_tests:
        counts['tests'] = result_tests
        counts['failures'] = result_failures
        counts['errors'] = result_errors
        counts['skips'] = result_skips
    else:
        counts['tests'] = ran
        counts['named_skips'] = 0
    counts['status'] = status
    return counts


def _raw_coverage_counts(text):
    statements = 0
    missed = 0
    files = 0
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('TOTAL'):
            continue
        match = re.match(r'^(.+?)\s+(\d+)\s+(\d+)\s+(\d+(?:\.\d+)?)%\s*$', stripped)
        if match:
            files += 1
            statements += int(match.group(2))
            missed += int(match.group(3))
    return {'statements':statements, 'missed':missed, 'files':files}


def _recount_entry(status, stated, recounted, problems):
    entry = {'status':status, 'stated':stated, 'recounted':recounted}
    if problems:
        entry['problems'] = list(problems)
        entry['summary'] = 'Recount failed: ' + '; '.join(problems)
    elif status == 'absent':
        entry['summary'] = 'Recount skipped: step absent'
    else:
        entry['summary'] = 'Recount matches stated values'
    return entry


def _recount_suite(data, head):
    result = data['suite_result']
    report_path = result.get('path')
    if result.get('status') == 'absent':
        return _recount_entry('absent', {}, {}, []), []
    error, log_path = _step_log_error('suite_result', report_path, head)
    if error:
        return _recount_entry('fail', {}, {}, [error]), [error]
    raw = _raw_suite_counts(log_path.read_text(encoding='utf-8', errors='replace'))
    stated = {'tests':result.get('tests'), 'failures':result.get('failed'),
              'errors':result.get('errors'), 'skips':result.get('skipped')}
    recounted = {'tests':raw['tests'], 'failures':raw['failures'],
                 'errors':raw['errors'], 'skips':raw['skips']}
    problems = []
    for key, label in (('tests', 'total'), ('failures', 'failed'),
                       ('errors', 'errors'), ('skips', 'skips')):
        if recounted[key] is None:
            problems.append(f'recount_mismatch: {report_path} (raw log {log_path}): '
                            f'{label} stated {stated[key]}, recounted missing Ran line')
        elif stated[key] != recounted[key]:
            problems.append(f'recount_mismatch: {report_path} (raw log {log_path}): '
                            f'{label} stated {stated[key]}, recounted {recounted[key]}')
    return _recount_entry('fail' if problems else 'pass', stated, recounted, problems), problems


def _recount_coverage(data, head):
    result = data['coverage']
    report_path = result.get('path')
    if result.get('status') == 'absent':
        return _recount_entry('absent', {}, {}, []), []
    error, log_path = _step_log_error('coverage', report_path, head)
    if error:
        return _recount_entry('fail', {}, {}, [error]), [error]
    raw = _raw_coverage_counts(log_path.read_text(encoding='utf-8', errors='replace'))
    stated = {'statements':result.get('statements'), 'missed':result.get('missed')}
    recounted = {'statements':raw['statements'], 'missed':raw['missed']}
    problems = []
    for key in ('statements', 'missed'):
        if stated[key] != recounted[key]:
            problems.append(f'recount_mismatch: {report_path} (raw log {log_path}): '
                            f'{key} stated {stated[key]}, recounted {recounted[key]}')
    return _recount_entry('fail' if problems else 'pass', stated, recounted, problems), problems


def _recount_outside_child(key, label, suite, head):
    if suite.get('status') == 'absent':
        return _recount_entry('absent', {}, {}, []), []
    step = f'outside_suites.{key}'
    report_path = suite.get('path')
    if suite.get('source') == 'run':
        raw_text = suite.get('raw_log', '')
        log_path = report_path
    else:
        error, log_path = _step_log_error(step, report_path, head)
        if error:
            return _recount_entry('fail', {}, {}, [error]), [error]
        raw_text = log_path.read_text(encoding='utf-8', errors='replace')
    raw = _raw_outside_counts(raw_text)
    stated = {'tests':suite.get('tests'), 'failures':suite.get('failures'),
              'errors':suite.get('errors'), 'skips':suite.get('skips')}
    recounted = {'tests':raw['tests'], 'failures':raw['failures'],
                 'errors':raw['errors'], 'skips':raw['skips']}
    problems = []
    for key_name in ('tests', 'failures', 'errors', 'skips'):
        if stated[key_name] != recounted[key_name]:
            problems.append(f'recount_mismatch: {report_path} (raw log {log_path}): '
                            f'{label} {key_name} stated {stated[key_name]}, '
                            f'recounted {recounted[key_name]}')
    return _recount_entry('fail' if problems else 'pass', stated, recounted, problems), problems


def _recount_brain(data):
    result = data['brain']
    if result.get('status') == 'unavailable':
        problem = 'recount_mismatch: brain: raw log missing (brain unavailable)'
        return _recount_entry('fail', {}, {}, [problem]), [problem]
    raw = result.get('raw_log')
    stated_tests = result.get('tests_run')
    if raw is None or stated_tests is None:
        return _recount_entry('pass', {}, {}, []), []
    counts = _raw_suite_counts(raw)
    stated = {'tests':stated_tests}
    recounted = {'tests':counts['tests'], 'failures':counts['failures'],
                 'errors':counts['errors'], 'skips':counts['skips']}
    problems = []
    if counts['tests'] != stated_tests:
        problems.append(f'recount_mismatch: brain (raw log): tests stated {stated_tests}, '
                        f'recounted {counts["tests"]}')
    return _recount_entry('fail' if problems else 'pass', stated, recounted, problems), problems


def _recount_website(name, result, raw):
    stated = {'status':result.get('status'), 'http_status':result.get('http_status')}
    match_http = re.search(r'HTTP (\d+)', raw)
    if not match_http:
        recounted = {'status':stated['status']}
    else:
        marker = re.search(r'marker=(True|False)', raw)
        has_marker = marker is None or marker.group(1) == 'True'
        recounted = {'status':'pass' if int(match_http.group(1)) == 200 and has_marker else 'fail'}
    problems = []
    if recounted['status'] != stated['status']:
        problems.append(f'recount_mismatch: {name} (raw HTTP log): status stated '
                        f'{stated["status"]}, recounted {recounted["status"]}')
    return _recount_entry('fail' if problems else 'pass', stated, recounted, problems), problems


def _recount_mutation(data):
    result = data['mutation_record']
    if result.get('status') == 'absent':
        return _recount_entry('absent', {}, {}, []), []
    if result.get('status') != 'pass':
        problems = list(result.get('problems') or [])
        if not any('recount_mismatch' in item for item in problems):
            problems.append('recount_mismatch: mutation_record: raw verification log failed')
        return _recount_entry('fail', {}, {}, problems), []
    recounted = _mutation_record_recount(ROOT / 'docs' / 'suite-doctor-mutation-record.md')
    stated = result.get('recount', {})
    if recounted is None:
        problem = 'recount_mismatch: mutation record: raw record log missing'
        return _recount_entry('fail', {}, {}, [problem]), [problem]
    problems = []
    for key in ('rows', 'modules', 'mutants', 'unswept'):
        if stated.get(key) != recounted.get(key):
            problems.append(f'recount_mismatch: mutation record: {key} stated '
                            f'{stated.get(key)}, recounted {recounted.get(key)}')
    return _recount_entry('fail' if problems else 'pass', stated, recounted, problems), problems


def _recount_freshness(data):
    fresh = data.get('freshness', {})
    reports = fresh.get('reports', {})
    stated = {}
    recounted = {}
    problems = []
    for name, entry in reports.items():
        if entry.get('status') == 'absent':
            continue
        path_text = entry.get('path')
        stated[name] = entry.get('commit')
        if entry.get('source') == 'run':
            recounted[name] = entry.get('commit')
        elif path_text and Path(path_text).is_file():
            recounted[name] = report_commit(Path(path_text))
        else:
            recounted[name] = None
        if stated[name] != recounted[name]:
            problems.append(f'recount_mismatch: {path_text}: commit stated {stated[name]}, '
                            f'recounted {recounted[name]}')
    if fresh.get('status') == 'absent':
        status = 'absent'
    elif fresh.get('status') == 'fail' or problems:
        status = 'fail'
        if fresh.get('status') == 'fail':
            problems.extend(item for item in fresh.get('problems', []) if item not in problems)
    else:
        status = 'pass'
    return _recount_entry(status, stated, recounted, problems), problems


def _attach_recount_problems(data, step, problems):
    if not problems:
        return
    if step.startswith('outside_suites.'):
        child_key = step.split('.')[-1]
        parent = data['outside_suites']
        child = parent[child_key]
        child_problems = child.setdefault('problems', [])
        child_problems.extend(item for item in problems if item not in child_problems)
        child['status'] = 'fail'
        label = child.get('label', child_key)
        existing = child.get('summary', '')
        missing = [item for item in problems if item not in existing]
        if missing:
            child['summary'] = (f'{label} suite check failed: ' + '; '.join(child_problems))
        parent_problems = parent.setdefault('problems', [])
        parent_problems.extend(item for item in problems if item not in parent_problems)
        parent['status'] = 'fail'
        existing_parent = parent.get('summary', '')
        missing_parent = [item for item in problems if item not in existing_parent]
        if missing_parent:
            prefix = (existing_parent + '; ') if existing_parent else 'Outside suites check failed: '
            parent['summary'] = prefix + '; '.join(missing_parent)
        return
    target = data[step]
    target_problems = target.setdefault('problems', [])
    target_problems.extend(item for item in problems if item not in target_problems)
    target['status'] = 'fail'
    existing = target.get('summary', '')
    missing = [item for item in problems if item not in existing]
    if missing:
        target['summary'] = (existing + '; ' if existing else '') + '; '.join(missing)


def recount(data):
    head = current_head()
    steps = {}
    all_problems = []
    by_step = {}

    def record(name, pair):
        entry, problems = pair
        steps[name] = entry
        if problems:
            by_step[name] = list(problems)
            all_problems.extend(problem for problem in problems if problem not in all_problems)

    record('brain', _recount_brain(data))
    home_raw = data.get('_website_home_raw', '')
    chat_raw = data.get('_website_chat_raw', '')
    record('website_home', _recount_website('website_home', data['website_home'], home_raw))
    record('website_chat', _recount_website('website_chat', data['website_chat'], chat_raw))
    record('mutation_record', _recount_mutation(data))
    record('suite_result', _recount_suite(data, head))
    record('coverage', _recount_coverage(data, head))
    outside = data.get('outside_suites', {})
    ios_pair = _recount_outside_child('ios', 'iOS', outside.get('ios', {}), head)
    mobile_pair = _recount_outside_child('mobile', 'mobile', outside.get('mobile', {}), head)
    record('outside_suites.ios', ios_pair)
    record('outside_suites.mobile', mobile_pair)
    outside_children = [steps['outside_suites.ios'], steps['outside_suites.mobile']]
    if any(entry['status'] == 'fail' for entry in outside_children):
        outside_entry = _recount_entry('fail', {}, {}, all_problems)
    elif any(entry['status'] == 'absent' for entry in outside_children):
        outside_entry = _recount_entry('absent', {}, {}, [])
    else:
        outside_entry = _recount_entry('pass', {}, {}, [])
    steps['outside_suites'] = outside_entry
    record('freshness', _recount_freshness(data))
    failed = [name for name, entry in steps.items() if entry['status'] == 'fail']
    absent = [name for name, entry in steps.items() if entry['status'] == 'absent']
    if failed:
        status = 'fail'
        summary = 'Recount check failed: ' + '; '.join(all_problems)
    elif absent:
        status = 'absent'
        summary = 'Recount incomplete (absent, not pass): ' + ', '.join(absent)
    else:
        status = 'pass'
        summary = 'Recount: all totals re-derived from raw logs and match report values'
    result = {'status':status, 'summary':summary, 'head':head,
              'steps':steps, 'steps_failed':failed}
    if all_problems:
        result['problems'] = all_problems
    for name, problems in by_step.items():
        _attach_recount_problems(data, name, problems)
    return result


def overall_summary(data):
    steps = ('brain', 'website_home', 'website_chat', 'mutation_record',
             'suite_result', 'coverage', 'outside_suites', 'freshness', 'recount')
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
        recount_problems = data.get('recount', {}).get('problems')
        if recount_problems:
            summary += '; recount: ' + '; '.join(recount_problems)
        if absent_details:
            summary += '; absent checks: ' + '; '.join(absent_details)
    elif absent:
        status = 'absent'
        summary = ('Overall gate absent (not pass): absent checks: ' + '; '.join(absent_details) +
                   '; present checks passed: ' + ', '.join(present))
    else:
        status = 'pass'
        summary = 'Overall gate pass: all steps present and passed: ' + ', '.join(present)
        evidence_commit = data.get('suite_result', {}).get('evidence_commit')
        if evidence_commit:
            summary += f'; evidence bound to commit {evidence_commit}'
    return {'status':status, 'summary':summary, 'steps_present':present,
            'steps_absent':absent, 'steps_failed':failed}


def report():
    home, home_raw = _page_parts(page('/', b'<html', return_log=True))
    chat, chat_raw = _page_parts(page('/chat', b'id="chat-form"', return_log=True))
    data = {'format':'seth-verification-v1', 'checked_utc':int(time.time()),
            'commit':current_head(), 'gate_version':GATE_VERSION,
            'brain':brain(), 'website_home':home,
            'website_chat':chat, 'mutation_record':mutation_record(),
            'suite_result':suite_result(), 'coverage':coverage_gate(),
            'outside_suites':outside_suites(),
            'scope':'Fixed local regression bundle, mutation record, suite result, coverage, outside suites, freshness and HTTP availability only. No live inference or deployment test.'}
    data['freshness'] = freshness({
        'suite_result': data['suite_result'], 'coverage': data['coverage'],
        'ios': data['outside_suites']['ios'], 'mobile': data['outside_suites']['mobile']})
    data['_website_home_raw'] = home_raw
    data['_website_chat_raw'] = chat_raw
    data['recount'] = recount(data)
    data.pop('_website_home_raw', None)
    data.pop('_website_chat_raw', None)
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
                    ('mutation_record','suite_result','coverage','outside_suites','freshness','recount'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
