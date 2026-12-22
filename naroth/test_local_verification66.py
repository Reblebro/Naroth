import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch
import local_verification66 as v
import run_full_suite

REAL_ROOT = Path(__file__).resolve().parent
BASE_SUITE_TESTS = v.MINIMUM_TEST_COUNTS['naroth_suite']
BASE_COVERAGE_STATEMENTS = v.MINIMUM_COVERAGE_STATEMENTS
CLEAN_RUN_START = '1700000000.000'
CLEAN_EVIDENCE_COMMIT = v.current_head() or '0' * 40
CLEAN_SUITE_REPORT = f'''Run-Start: {CLEAN_RUN_START} commit={CLEAN_EVIDENCE_COMMIT} dirty=no
Gate-Version: {v.GATE_VERSION}
Producer-Version: {v.PRODUCER_VERSION}
Run-Command: python3 run_full_suite.py
Run-Environment: python=3.12 platform=linux
Run-Mode: full-discovery
Discovery-Root: naroth
Discovery-Pattern: test_*.py
Discovery-Modules: 1
Discovery-Module: test_clean.py
Module-Tests: test_clean.py {BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS} failed=0 errors=0 skipped=0 result=pass time=10.000s
----------------------------------------------------------------------
Ran {BASE_SUITE_TESTS} tests in 10.000s

OK

Commit: {CLEAN_EVIDENCE_COMMIT}
Dirty: no

Summary: total={BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS} failed=0 errors=0 skipped=0 time=10.00s commit={CLEAN_EVIDENCE_COMMIT} dirty=no
Statements: {BASE_COVERAGE_STATEMENTS}
'''
CLEAN_COVERAGE_REPORT = f'''Coverage-Start: {CLEAN_RUN_START} commit={CLEAN_EVIDENCE_COMMIT} dirty=no
Coverage-Tests: {BASE_SUITE_TESTS}
Coverage-Commit: {CLEAN_EVIDENCE_COMMIT}
Coverage-Dirty: no
Gate-Version: {v.GATE_VERSION}
Producer-Version: {v.PRODUCER_VERSION}
Run-Command: python3 run_full_suite.py
Run-Environment: python=3.12 platform=linux
Name                                       Stmts   Miss  Cover
-------------------------------------------------------
clean_module.py                            {BASE_COVERAGE_STATEMENTS}      0   100%
TOTAL {BASE_COVERAGE_STATEMENTS} 0 100%
'''
CLEAN_SUMMARY_PREFIX = (f'Summary: total={BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS} '
                        'failed=0 errors=0 skipped=0')
IOS_SKIP_LINES = (
    "test_previous_v05_updater_can_validate_patch (test_offline_update.OfflineShellTests.test_previous_v05_updater_can_validate_patch) ... skipped 'v0.5 source not mounted'",
    "test_v04_updater_accepts_v052_manifest (test_offline_update.OfflineShellTests.test_v04_updater_accepts_v052_manifest) ... skipped 'v0.4 source not mounted'",
    "test_comparison_reuses_verified_baseline (test_self_development.SourceInspectionTests.test_comparison_reuses_verified_baseline) ... skipped 'old source not attached'",
    "test_previous_published_updater_can_validate_new_release (test_updater.PreviousUpdaterCompatibilityTests.test_previous_published_updater_can_validate_new_release) ... skipped 'prior release source not available in isolated package'",
)
IOS_OK_LINES = tuple(
    f'test_ios_pass_{index} (test_sample.SampleTests.test_ios_pass_{index}) ... ok'
    for index in range(1, 108))
CLEAN_IOS_REPORT = ('\n'.join(IOS_OK_LINES) + '\n' + '\n'.join(IOS_SKIP_LINES) +
                    '\n\n----------------------------------------------------------------------\n'
                    'Ran 111 tests in 10.000s\n\nOK (skipped=4)\n')
MOBILE_OK_LINES = tuple(
    f'test_mobile_pass_{index} (test_mobile_pack.MobileTests.test_mobile_pass_{index}) ... ok'
    for index in range(1, 9))
CLEAN_MOBILE_REPORT = ('\n'.join(MOBILE_OK_LINES) +
                       '\n\n----------------------------------------------------------------------\n'
                       'Ran 8 tests in 0.800s\n\nOK\n')
IOS_SKIP_EXTRA_REPORT = CLEAN_IOS_REPORT.replace(
    IOS_OK_LINES[0],
    "test_unexpected_skip (test_offline_update.OfflineShellTests.test_unexpected_skip) ... skipped 'extra conditional skip'",
    1).replace('OK (skipped=4)', 'OK (skipped=5)')
MOBILE_FAILURE_REPORT = CLEAN_MOBILE_REPORT.replace(
    MOBILE_OK_LINES[0],
    MOBILE_OK_LINES[0].replace('... ok', '... FAIL'), 1).replace(
    '\nOK\n', '\nFAILED (failures=1)\n', 1)
NAMED_MOBILE_SKIP = 'mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip'
OTHER_MOBILE_SKIP = 'mobile_acceptance/test_acceptance.py::AcceptanceTests.test_other_allowed'
MOBILE_NAMED_SKIP_LINE = (
    "test_acceptance_skip (test_acceptance.AcceptanceTests.test_acceptance_skip) "
    "... skipped 'conditional mobile skip'")
MOBILE_NAMED_SKIP_REPORT = (
    '\n'.join(list(MOBILE_OK_LINES[:7]) + [MOBILE_NAMED_SKIP_LINE]) +
    '\n\n----------------------------------------------------------------------\n'
    'Ran 8 tests in 0.800s\n\nOK (skipped=1)\n')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        bodies = {'/': b'<html><body>verification home</body></html>',
                  '/chat': b'<html><body><form id="chat-form"></form></body></html>'}
        body = bodies.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LocalVerificationTests(unittest.TestCase):
    def start_server(self):
        server = ThreadingHTTPServer(('127.0.0.1', 8766), Handler)
        thread = threading.Thread(target=server.serve_forever,
                                  kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(5)

        self.addCleanup(stop)
        return server

    def test_page_uses_real_loopback_http(self):
        self.start_server()
        ok = v.page('/', b'<html')
        self.assertEqual(ok['status'], 'pass')
        self.assertEqual(ok['http_status'], 200)
        self.assertIsInstance(ok['elapsed_ms'], int)
        self.assertGreaterEqual(ok['elapsed_ms'], 0)
        chat = v.page('/chat', b'id="chat-form"')
        self.assertEqual((chat['status'], chat['http_status']), ('pass', 200))
        missing = v.page('/missing', b'x')
        self.assertEqual((missing['status'], missing['http_status']), ('fail', 404))
        wrong = v.page('/', b'not on page')
        self.assertEqual((wrong['status'], wrong['http_status']), ('fail', 200))

    def test_brain_runs_fixed_local_bundle(self):
        result = v.brain()
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['tests_run'], 30)
        self.assertIn('approved local test bundle', result['baseline'])
        self.assertGreaterEqual(result['elapsed_ms'], 0)

    def copy_gate_tree(self, base):
        workspace = base / 'workspace'
        root = workspace / 'naroth'
        (root / 'tools').mkdir(parents=True)
        (root / 'docs').mkdir()
        shutil.copy2(REAL_ROOT / 'tools' / 'verify_mutation_record.py',
                     root / 'tools' / 'verify_mutation_record.py')
        real_record = REAL_ROOT / 'docs' / 'suite-doctor-mutation-record.md'
        copy_record = root / 'docs' / real_record.name
        text = real_record.read_text()
        copy_record.write_text(text)
        for module in set(re.findall(r'`([^`]+?):\d+`', text)):
            if module.startswith('naroth/'):
                src = REAL_ROOT / module[len('naroth/'):]
                dest = root / module[len('naroth/'):]
            elif module.startswith('ios-companion/'):
                src = REAL_ROOT.parent / module
                dest = workspace / module
            elif module.endswith('.py'):
                src = REAL_ROOT / module
                dest = root / module
            else:
                src = (REAL_ROOT.parent / module
                       if (REAL_ROOT.parent / module).is_file()
                       else REAL_ROOT / module)
                dest = workspace / module if src.is_relative_to(REAL_ROOT.parent) else root / module
            if src.is_file():
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    shutil.copy2(src, dest)
        # The mutation record describes the source before the CLI changed
        # code_gate69.py. Keep that source in this historical gate fixture.
        shutil.copy2(REAL_ROOT / 'tests' / 'fixtures' / 'code_gate69_round48.txt',
                     root / 'code_gate69.py')
        return root, copy_record

    def test_historical_mutation_fixture_does_not_mask_stale_current_record(self):
        from tools.verify_mutation_record import check_record
        with tempfile.TemporaryDirectory() as tmp:
            root, record = self.copy_gate_tree(Path(tmp))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(check_record(record, root), 0)
            shutil.copy2(REAL_ROOT / 'code_gate69.py', root / 'code_gate69.py')
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(check_record(record, root), 1)
            self.assertIn('R14-CG02', out.getvalue())

    def run_gate_copy(self, root, dest, env_overrides=None, loader_counts=None,
                      loader_error=None):
        out = io.StringIO()
        counts = {'test_clean.py': BASE_SUITE_TESTS} if loader_counts is None else loader_counts
        loader_result = (None, loader_error) if loader_error is not None else (counts, None)
        env = {k: value for k, value in os.environ.items()
               if k not in ('NAROTH_SUITE_REPORT', 'NAROTH_COVERAGE_REPORT',
                            'NAROTH_IOS_REPORT', 'NAROTH_MOBILE_REPORT')}
        env['NAROTH_IOS_REPORT'] = str(root / 'docs' / 'ios-suite-result.txt')
        env['NAROTH_MOBILE_REPORT'] = str(root / 'docs' / 'mobile-suite-result.txt')
        if env_overrides:
            env.update(env_overrides)
        with patch.dict(os.environ, env, clear=True), patch.object(v, 'ROOT', root), \
                patch.object(v, 'DEST', dest), \
                patch.object(v, '_loader_module_counts', return_value=loader_result), \
                patch.object(v, '_sample_module_issues', return_value=[]), \
                patch.object(v, 'brain', return_value={'status':'pass', 'tests_run':30,
                                                       'raw_log':'Ran 30 tests in 0.1s\n\nOK\n30\n'}), \
                patch.object(v, 'page', side_effect=lambda *args, **kwargs: {'status':'pass'}), \
                redirect_stdout(out):
            rc = v.main()
        return rc, json.loads(out.getvalue()), out.getvalue()

    def write_step_log(self, root, step, text, commit=None):
        path = root / 'docs' / 'step-logs' / f'{step}.log'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        v.write_report_commit(path, commit or v.current_head())
        return path

    def write_reports(self, root, suite=CLEAN_SUITE_REPORT, coverage=CLEAN_COVERAGE_REPORT,
                      ios=CLEAN_IOS_REPORT, mobile=CLEAN_MOBILE_REPORT,
                      commit=None, stamp=True, raw_suite=None, raw_coverage=None,
                      raw_ios=None, raw_mobile=None):
        reports = {'suite-result.txt':suite, 'coverage-summary.txt':coverage,
                   'ios-suite-result.txt':ios, 'mobile-suite-result.txt':mobile}
        for name, text in reports.items():
            if text is not None:
                (root / 'docs' / name).write_text(text)
        head = commit or v.current_head()
        if stamp:
            for name, text in reports.items():
                if text is not None:
                    v.write_report_commit(root / 'docs' / name, head)
        raw_logs = {
            'suite_result':CLEAN_SUITE_REPORT if raw_suite is None else raw_suite,
            'coverage':CLEAN_COVERAGE_REPORT if raw_coverage is None else raw_coverage,
            'outside_suites.ios':CLEAN_IOS_REPORT if raw_ios is None else raw_ios,
            'outside_suites.mobile':CLEAN_MOBILE_REPORT if raw_mobile is None else raw_mobile,
        }
        for step, text in raw_logs.items():
            if text is not None:
                self.write_step_log(root, step, text, head)
        return head

    def test_gate_passes_with_clean_suite_and_coverage_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            dest = base / 'clean.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            suite = data['suite_result']
            self.assertEqual(suite['status'], 'pass')
            self.assertEqual((suite['tests'], suite['passed'], suite['failed'],
                              suite['errors'], suite['skipped']),
                             (BASE_SUITE_TESTS, BASE_SUITE_TESTS, 0, 0, 0))
            self.assertEqual(suite['min_tests'], BASE_SUITE_TESTS)
            self.assertIn(f'Naroth suite: {BASE_SUITE_TESTS} tests, {BASE_SUITE_TESTS} passed, '
                          '0 failed, 0 errors, 0 skipped', suite['summary'])
            self.assertIn('excluded by name', suite['excluded_ios_note'])
            self.assertIn('ios-companion/tests/test_offline_update.py::OfflineShellTests.test_previous_v05_updater_can_validate_patch',
                          suite['excluded_ios_skips'])
            self.assertIn('ios-companion/tests/test_updater.py::PreviousUpdaterCompatibilityTests.test_previous_published_updater_can_validate_new_release',
                          suite['excluded_ios_skips'])
            coverage = data['coverage']
            self.assertEqual(coverage['status'], 'pass')
            self.assertEqual((coverage['statements'], coverage['missed'], coverage['cover_percent']),
                             (BASE_COVERAGE_STATEMENTS, 0, 100.0))
            self.assertEqual(suite['statement_count'], BASE_COVERAGE_STATEMENTS)
            self.assertEqual(coverage['files_checked'], 1)
            self.assertEqual(coverage['threshold'], '100% coverage and 0 missed statements allowed')
            self.assertIn('threshold 100%, 0 missed allowed', coverage['summary'])
            saved = json.loads(dest.read_text())
            self.assertEqual(saved['suite_result'], suite)
            self.assertEqual(saved['coverage'], coverage)
            self.assertIn('"suite_result": {', raw)
            self.assertIn('"coverage": {', raw)
            self.assertIn('excluded_ios_skips', raw)

    def test_gate_fails_on_skipped_suite_report(self):
        variants = [
            ('one skipped test',
             CLEAN_SUITE_REPORT.replace('\nOK\n', '\nOK (skipped=1)\n', 1)
             .replace(CLEAN_SUMMARY_PREFIX,
                      f'Summary: total={BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS - 1} '
                      'failed=0 errors=0 skipped=1'),
             '1 skipped test(s); expected 0'),
            ('one errored test',
             CLEAN_SUITE_REPORT.replace('\nOK\n', '\nFAILED (errors=1)\n', 1)
             .replace(CLEAN_SUMMARY_PREFIX,
                      f'Summary: total={BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS - 1} '
                      'failed=0 errors=1 skipped=0'),
             '1 error(s); expected 0'),
            ('one failed test',
             CLEAN_SUITE_REPORT.replace('\nOK\n', '\nFAILED (failures=1)\n', 1)
             .replace(CLEAN_SUMMARY_PREFIX,
                      f'Summary: total={BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS - 1} '
                      'failed=1 errors=0 skipped=0'),
             '1 failed test(s); expected 0'),
            ('missing test from summary count',
             CLEAN_SUITE_REPORT.replace(
                 CLEAN_SUMMARY_PREFIX,
                 f'Summary: total={BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS - 1} '
                 'failed=0 errors=0 skipped=0'),
             '1 test(s) missing from summary counts'),
            ('Ran line count mismatch',
             CLEAN_SUITE_REPORT.replace(f'Ran {BASE_SUITE_TESTS} tests',
                                         f'Ran {BASE_SUITE_TESTS + 1} tests'),
             f'Ran line reports {BASE_SUITE_TESTS + 1} tests but summary total is {BASE_SUITE_TESTS}'),
            ('malformed status line',
             CLEAN_SUITE_REPORT.replace('\nOK\n', '\nOK unusual\n', 1),
             'cannot parse test run status line: OK unusual'),
            ('missing final result line', 'no final result line\n',
             'suite report is missing its final result line'),
        ]
        for label, suite_text, expected in variants:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root, suite=suite_text)
                rc, data, raw = self.run_gate_copy(root, base / 'verification.json')
                self.assertEqual(rc, 1)
                suite = data['suite_result']
                self.assertEqual(suite['status'], 'fail')
                self.assertIn(expected, suite['summary'])
                self.assertIn(expected, '\n'.join(suite['problems']))
                self.assertEqual(data['coverage']['status'], 'pass')
                self.assertEqual(data['mutation_record']['status'], 'pass')
                self.assertIn('"suite_result": {', raw)

    def test_gate_fails_on_missed_coverage_report(self):
        variants = [
            ('one missed statement',
             CLEAN_COVERAGE_REPORT.replace(f'TOTAL {BASE_COVERAGE_STATEMENTS} 0 100%',
                                           f'TOTAL {BASE_COVERAGE_STATEMENTS} 1 99%'),
             'coverage has 1 missed statement(s); threshold allows 0', 1, 99.0),
            ('below threshold with zero missed',
             CLEAN_COVERAGE_REPORT.replace(f'TOTAL {BASE_COVERAGE_STATEMENTS} 0 100%',
                                           f'TOTAL {BASE_COVERAGE_STATEMENTS} 0 99%'),
             'coverage is 99%; threshold is 100%', 0, 99.0),
            ('missing TOTAL line', 'Name Stmts Miss Cover\n',
             'coverage report has no TOTAL summary line', None, None),
            ('unparsable TOTAL line', 'TOTAL many\n',
             'cannot parse coverage TOTAL line', None, None),
        ]
        for label, coverage_text, expected, missed, percent in variants:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root, coverage=coverage_text)
                rc, data, raw = self.run_gate_copy(root, base / 'verification.json')
                self.assertEqual(rc, 1)
                coverage = data['coverage']
                self.assertEqual(coverage['status'], 'fail')
                self.assertIn(expected, '\n'.join(coverage['problems']))
                self.assertEqual(coverage['threshold'], '100% coverage and 0 missed statements allowed')
                if missed is not None:
                    self.assertEqual((coverage['missed'], coverage['cover_percent']), (missed, percent))
                    self.assertIn(f'{missed} missed', coverage['summary'])
                    self.assertIn(f'{percent:g}%', coverage['summary'])
                    self.assertIn('Coverage check failed', coverage['summary'])
                else:
                    self.assertIn(expected, coverage['summary'])
                self.assertEqual(data['suite_result']['status'], 'pass')
                self.assertEqual(data['mutation_record']['status'], 'pass')
                self.assertIn('"coverage": {', raw)

    def test_suite_gate_fails_below_stored_minimum_even_if_consistent(self):
        minimum = v.MINIMUM_TEST_COUNTS['naroth_suite']
        for label, total in (('1475/1475 consistent report', 1475),
                             ('0/0 consistent report', 0)):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                report = (f'----------------------------------------------------------------------\n'
                          f'Ran {total} tests in 10.000s\n\nOK\n\n'
                          f'Summary: total={total} passed={total} failed=0 errors=0 '
                          f'skipped=0 time=10.00s\n')
                self.write_reports(root, suite=report)
                rc, data, raw = self.run_gate_copy(root, base / 'verification.json')
                self.assertEqual(rc, 1)
                suite = data['suite_result']
                self.assertEqual(suite['status'], 'fail')
                self.assertEqual(suite['tests'], total)
                self.assertEqual(suite['min_tests'], minimum)
                expected = f'suite has {total} tests; expected at least {minimum}'
                self.assertIn(expected, suite['problems'])
                self.assertIn(expected, suite['summary'])
                self.assertEqual(suite['report_body_skips'], [])
                self.assertEqual(data['coverage']['status'], 'pass')
                self.assertEqual(data['overall']['status'], 'fail')
                self.assertIn('"suite_result": {', raw)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            with patch.dict(v.MINIMUM_TEST_COUNTS, {'naroth_suite': minimum + 1}):
                rc, data, raw = self.run_gate_copy(root, base / 'store-read.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            self.assertEqual(suite['status'], 'fail')
            self.assertEqual(suite['min_tests'], minimum + 1)
            self.assertIn(f'suite has {BASE_SUITE_TESTS} tests; expected at least {minimum + 1}',
                          suite['summary'])

    def test_suite_gate_fails_on_skip_only_in_ok_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            attack = CLEAN_SUITE_REPORT.replace('\nOK\n', '\nOK (skipped=1)\n', 1)
            self.write_reports(root, suite=attack)
            rc, data, raw = self.run_gate_copy(root, base / 'verification.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            self.assertEqual(suite['status'], 'fail')
            self.assertEqual(suite['tests'], BASE_SUITE_TESTS)
            self.assertEqual(suite['skipped'], 0)
            self.assertEqual(suite['status_line_skips'], 1)
            self.assertEqual(suite['report_body_skips'], [])
            expected_count = 'OK line skip count is 1; expected 0 (allowed Naroth skips)'
            expected_mismatch = 'OK line reports 1 skipped test(s) but Summary skipped is 0'
            for expected in (expected_count, expected_mismatch):
                self.assertIn(expected, suite['problems'])
                self.assertIn(expected, suite['summary'])
            self.assertEqual(data['coverage']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('"suite_result": {', raw)

    def test_suite_gate_fails_on_skip_only_in_report_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            attack = ("test_quiet_skip (test_hidden.QuietTests.test_quiet_skip) "
                      "... skipped 'quiet condition'\n\n" + CLEAN_SUITE_REPORT)
            self.write_reports(root, suite=attack)
            rc, data, raw = self.run_gate_copy(root, base / 'verification.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            self.assertEqual(suite['status'], 'fail')
            self.assertEqual(suite['skipped'], 0)
            self.assertEqual(suite['status_line_skips'], 0)
            self.assertEqual(suite['report_body_skips'],
                             ['test_hidden.QuietTests.test_quiet_skip'])
            expected_name = ('suite report body lists skipped test(s) not in allowed set: '
                             'test_hidden.QuietTests.test_quiet_skip')
            expected_count = 'suite report body lists 1 skipped test(s) but Summary skipped is 0'
            for expected in (expected_name, expected_count):
                self.assertIn(expected, suite['problems'])
                self.assertIn(expected, suite['summary'])
            self.assertEqual(data['coverage']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('"suite_result": {', raw)

    def test_coverage_gate_fails_on_per_file_missed_under_clean_total(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            attack = '''Name                                       Stmts   Miss  Cover
-------------------------------------------------------
quiet_file.py                              12      1    92%
TOTAL 12 0 100%
'''
            self.write_reports(root, coverage=attack)
            rc, data, raw = self.run_gate_copy(root, base / 'verification.json')
            self.assertEqual(rc, 1)
            coverage = data['coverage']
            self.assertEqual(coverage['status'], 'fail')
            self.assertEqual((coverage['statements'], coverage['missed'],
                              coverage['cover_percent'], coverage['files_checked']),
                             (12, 0, 100.0, 1))
            expected_missed = 'quiet_file.py has 1 missed statement(s); threshold allows 0'
            expected_percent = 'quiet_file.py coverage is 92%; threshold is 100%'
            for expected in (expected_missed, expected_percent):
                self.assertIn(expected, coverage['problems'])
                self.assertIn(expected, coverage['summary'])
            self.assertIn('Coverage check failed', coverage['summary'])
            self.assertEqual(data['suite_result']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('"coverage": {', raw)

    def test_outside_suites_clean_reports_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            dest = base / 'clean.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'pass')
            self.assertEqual((outside['tests'], outside['failures'], outside['errors'],
                              outside['skips']), (119, 0, 0, 4))
            ios, mobile = outside['ios'], outside['mobile']
            self.assertEqual((ios['status'], ios['tests'], ios['failures'],
                              ios['errors'], ios['skips'], ios['source']),
                             ('pass', 111, 0, 0, 4, 'report'))
            self.assertEqual(ios['skipped_names'], list(v.EXCLUDED_IOS_SKIPS))
            self.assertEqual((mobile['status'], mobile['tests'], mobile['failures'],
                              mobile['errors'], mobile['skips'], mobile['source']),
                             ('pass', 8, 0, 0, 0, 'report'))
            self.assertEqual(mobile['skipped_names'], [])
            self.assertIn('iOS 111 tests, 0 failures, 0 errors, 4 skips', outside['summary'])
            self.assertIn('mobile 8 tests, 0 failures, 0 errors, 0 skips', outside['summary'])
            self.assertIn('iOS at least 111 tests with only the 4 named skips', outside['threshold'])
            overall = data['overall']
            self.assertEqual(overall['status'], 'pass')
            self.assertIn('all steps present and passed', overall['summary'])
            self.assertIn('outside_suites', overall['steps_present'])
            self.assertIn('outside_suites.ios', overall['steps_present'])
            self.assertIn('outside_suites.mobile', overall['steps_present'])
            self.assertEqual(overall['steps_absent'], [])
            saved = json.loads(dest.read_text())
            self.assertEqual(saved['outside_suites'], outside)
            self.assertEqual(saved['overall'], overall)
            self.assertIn('"outside_suites": {', raw)
            self.assertIn('"overall": {', raw)

    def test_outside_suites_fail_on_extra_ios_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, ios=IOS_SKIP_EXTRA_REPORT)
            dest = base / 'extra-skip.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 1)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'fail')
            ios = outside['ios']
            self.assertEqual((ios['status'], ios['tests'], ios['skips']), ('fail', 111, 5))
            problems = '\n'.join(ios['problems'])
            self.assertIn('iOS skip count is 5; expected 4 named skips', problems)
            self.assertIn('iOS has skip name(s) not on allowed list: '
                          'ios-companion/tests/test_offline_update.py::OfflineShellTests.test_unexpected_skip',
                          problems)
            self.assertIn('iOS skip count is 5', ios['summary'])
            self.assertEqual(outside['mobile']['status'], 'pass')
            overall = data['overall']
            self.assertEqual(overall['status'], 'fail')
            self.assertIn('outside_suites', overall['steps_failed'])
            self.assertIn('outside_suites', overall['summary'])
            saved = json.loads(dest.read_text())
            self.assertEqual(saved['outside_suites'], outside)
            self.assertEqual(saved['overall'], overall)
            self.assertIn('"outside_suites": {', raw)

    def test_outside_suites_fail_on_mobile_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, mobile=MOBILE_FAILURE_REPORT)
            dest = base / 'mobile-fail.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 1)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'fail')
            mobile = outside['mobile']
            self.assertEqual((mobile['status'], mobile['tests'], mobile['failures'],
                              mobile['errors'], mobile['skips']), ('fail', 8, 1, 0, 0))
            problems = '\n'.join(mobile['problems'])
            self.assertIn('mobile suite status is not OK: FAILED (failures=1)', problems)
            self.assertIn('mobile suite has 1 failure(s); expected 0', problems)
            self.assertIn('1 failure(s); expected 0', mobile['summary'])
            self.assertEqual(outside['ios']['status'], 'pass')
            overall = data['overall']
            self.assertEqual(overall['status'], 'fail')
            self.assertIn('outside_suites', overall['steps_failed'])
            self.assertEqual(json.loads(dest.read_text())['outside_suites'], outside)
            self.assertIn('"outside_suites": {', raw)

    def test_outside_suites_missing_is_absent_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, mobile=None)
            dest = base / 'missing-mobile.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'absent')
            self.assertEqual(outside['ios']['status'], 'pass')
            mobile = outside['mobile']
            self.assertEqual(mobile['status'], 'absent')
            self.assertIsNone(mobile['tests'])
            self.assertIsNone(mobile['failures'])
            self.assertIsNone(mobile['errors'])
            self.assertIsNone(mobile['skips'])
            self.assertIn('mobile suite report not found:', mobile['detail'])
            self.assertIn('mobile suite absent:', mobile['summary'])
            self.assertNotIn('pass', mobile['summary'])
            self.assertIn('not pass', outside['summary'])
            self.assertIn('mobile (', outside['summary'])
            self.assertEqual(outside['absent_suites'], ['mobile'])
            overall = data['overall']
            self.assertEqual(overall['status'], 'absent')
            self.assertIn('outside_suites', overall['steps_absent'])
            self.assertIn('outside_suites.mobile', overall['steps_absent'])
            self.assertIn('outside_suites.mobile', overall['summary'])
            self.assertIn('not pass', overall['summary'])
            self.assertIn('outside_suites.ios', overall['steps_present'])
            self.assertNotIn('outside_suites', overall['steps_present'])
            self.assertEqual(data['suite_result']['status'], 'pass')
            self.assertEqual(data['coverage']['status'], 'pass')
            self.assertEqual(data['mutation_record']['status'], 'pass')
            saved = json.loads(dest.read_text())
            self.assertEqual(saved['outside_suites'], outside)
            self.assertEqual(saved['overall'], overall)
            self.assertIn('"status": "absent"', raw)

    def test_outside_suites_failure_variants(self):
        ios_error = CLEAN_IOS_REPORT.replace('OK (skipped=4)', 'FAILED (errors=1, skipped=4)')
        mobile_error = CLEAN_MOBILE_REPORT.replace('\nOK\n', '\nFAILED (errors=1)\n', 1)
        variants = [
            ('iOS skip count differs with allowed names',
             CLEAN_IOS_REPORT.replace('\n'.join(IOS_SKIP_LINES),
                                      '\n'.join(IOS_SKIP_LINES[:3]), 1)
             .replace('OK (skipped=4)', 'OK (skipped=3)'), CLEAN_MOBILE_REPORT,
             'ios', 'iOS skip count is 3; expected 4 named skips'),
            ('iOS unlisted skip name with matching count',
             CLEAN_IOS_REPORT.replace(
                 IOS_SKIP_LINES[0],
                 "test_other (test_offline_update.OfflineShellTests.test_other) ... skipped 'other'"),
             CLEAN_MOBILE_REPORT, 'ios',
             'iOS has skip name(s) not on allowed list: '
             'ios-companion/tests/test_offline_update.py::OfflineShellTests.test_other'),
            ('iOS skip names count mismatch',
             CLEAN_IOS_REPORT.replace('\n'.join(IOS_SKIP_LINES),
                                      '\n'.join(IOS_SKIP_LINES[:3]), 1),
             CLEAN_MOBILE_REPORT, 'ios',
             'iOS reports 4 skip(s) but lists 3 skipped test name(s)'),
            ('iOS error', ios_error, CLEAN_MOBILE_REPORT,
             'ios', 'iOS suite has 1 error(s); expected 0'),
            ('iOS fewer tests',
             CLEAN_IOS_REPORT.replace('Ran 111 tests', 'Ran 110 tests'), CLEAN_MOBILE_REPORT,
             'ios', 'iOS suite ran 110 tests; expected at least 111'),
            ('mobile error', CLEAN_IOS_REPORT, mobile_error,
             'mobile', 'mobile suite has 1 error(s); expected 0'),
            ('mobile fewer tests',
             CLEAN_IOS_REPORT, CLEAN_MOBILE_REPORT.replace('Ran 8 tests', 'Ran 7 tests'),
             'mobile', 'mobile suite ran 7 tests; expected at least 8'),
            ('malformed iOS report', 'not a unittest result\n', CLEAN_MOBILE_REPORT,
             'ios', 'iOS report is missing its final Ran/OK result line'),
        ]
        for label, ios_text, mobile_text, suite_name, expected in variants:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root, ios=ios_text, mobile=mobile_text)
                rc, data, raw = self.run_gate_copy(root, base / 'verification.json')
                self.assertEqual(rc, 1)
                outside = data['outside_suites']
                self.assertEqual(outside['status'], 'fail')
                suite = outside[suite_name]
                self.assertEqual(suite['status'], 'fail')
                self.assertIn(expected, '\n'.join(suite['problems']))
                self.assertIn(expected, suite['summary'])
                other = 'mobile' if suite_name == 'ios' else 'ios'
                self.assertEqual(outside[other]['status'], 'pass')
                self.assertEqual(data['overall']['status'], 'fail')
                self.assertIn('"outside_suites": {', raw)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, ios=ios_error, mobile=None)
            rc, data, raw = self.run_gate_copy(root, base / 'fail-and-absent.json')
            self.assertEqual(rc, 1)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'fail')
            self.assertEqual(outside['ios']['status'], 'fail')
            self.assertEqual(outside['mobile']['status'], 'absent')
            self.assertEqual(outside['absent_suites'], ['mobile'])
            self.assertIn('absent suite(s): mobile', outside['summary'])
            overall = data['overall']
            self.assertEqual(overall['status'], 'fail')
            self.assertIn('outside_suites', overall['steps_failed'])
            self.assertIn('absent checks:', overall['summary'])
            self.assertIn('outside_suites.mobile', overall['summary'])
            self.assertIn('"outside_suites": {', raw)

    def test_outside_suites_absent_and_report_fallback_paths(self):
        clean_env = {k: value for k, value in os.environ.items()
                     if k not in ('NAROTH_IOS_REPORT', 'NAROTH_MOBILE_REPORT')}
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'naroth'
            root.mkdir()
            with patch.dict(os.environ, clean_env, clear=True), patch.object(v, 'ROOT', root):
                missing = v.outside_suites()
            self.assertEqual(missing['status'], 'absent')
            for name in ('ios', 'mobile'):
                suite = missing[name]
                self.assertEqual(suite['status'], 'absent')
                self.assertIn('not runnable', suite['detail'])
                self.assertIn('no report present', suite['detail'])
                self.assertIsNone(suite['tests'])
                self.assertIn('absent', suite['summary'])
                self.assertNotIn('pass', suite['summary'])
            self.assertIn('not pass', missing['summary'])
            self.assertEqual(missing['absent_suites'], ['ios', 'mobile'])
            (root / 'docs').mkdir()
            (root / 'docs' / 'ios-suite-result.txt').write_text(CLEAN_IOS_REPORT)
            (root / 'docs' / 'mobile-suite-result.txt').write_text(CLEAN_MOBILE_REPORT)
            with patch.dict(os.environ, clean_env, clear=True), patch.object(v, 'ROOT', root):
                fallback = v.outside_suites()
            self.assertEqual(fallback['status'], 'pass')
            self.assertEqual(fallback['ios']['source'], 'report')
            self.assertEqual(fallback['mobile']['source'], 'report')
            ios_tests = base / 'ios-companion' / 'tests'
            ios_tests.mkdir(parents=True)
            (ios_tests / 'test_fake.py').write_text('')
            with patch.dict(os.environ, clean_env, clear=True), patch.object(v, 'ROOT', root), \
                    patch.object(v.subprocess, 'run', side_effect=OSError('boom')):
                errored = v.outside_suites()
            self.assertEqual(errored['status'], 'pass')
            self.assertEqual(errored['ios']['source'], 'report')
            (root / 'docs' / 'ios-suite-result.txt').unlink()
            with patch.dict(os.environ, clean_env, clear=True), patch.object(v, 'ROOT', root), \
                    patch.object(v.subprocess, 'run', side_effect=OSError('boom')):
                unavailable = v.outside_suites()
            self.assertEqual(unavailable['status'], 'absent')
            self.assertEqual(unavailable['mobile']['status'], 'pass')
            self.assertEqual(unavailable['ios']['status'], 'absent')
            self.assertIn('could not run', unavailable['ios']['detail'])
            self.assertIn('boom', unavailable['ios']['detail'])

    def test_freshness_accepts_fresh_reports_matching_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            head = self.write_reports(root)
            self.assertTrue(head)
            dest = base / 'fresh.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            fresh = data['freshness']
            self.assertEqual(fresh['status'], 'pass')
            self.assertEqual(fresh['head'], head)
            for name in ('suite_result', 'coverage', 'ios', 'mobile'):
                entry = fresh['reports'][name]
                self.assertEqual(entry['status'], 'pass')
                self.assertEqual(entry['commit'], head)
                self.assertIn('fresh and matches HEAD', entry['summary'])
            self.assertEqual(data['overall']['status'], 'pass')
            self.assertIn('freshness', data['overall']['steps_present'])
            saved = json.loads(dest.read_text())
            self.assertEqual(saved['freshness'], fresh)
            self.assertIn('"freshness": {', raw)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            head = v.current_head()
            self.write_reports(root, stamp=False)
            suite_path = root / 'docs' / 'suite-result.txt'
            suite_path.write_text(CLEAN_SUITE_REPORT + f'Commit: {head}\n')
            coverage_path = root / 'docs' / 'coverage-summary.txt'
            os.utime(coverage_path, (suite_path.stat().st_mtime, suite_path.stat().st_mtime))
            for name in ('coverage-summary.txt', 'ios-suite-result.txt', 'mobile-suite-result.txt'):
                v.write_report_commit(root / 'docs' / name, head)
            rc, data, raw = self.run_gate_copy(root, base / 'inline.json')
            self.assertEqual(rc, 0)
            self.assertEqual(data['freshness']['status'], 'pass')
            self.assertEqual(data['freshness']['reports']['suite_result']['status'], 'pass')
            self.assertEqual(data['freshness']['reports']['suite_result']['commit'], head)

    def test_freshness_marks_old_mtime_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            suite_path = root / 'docs' / 'suite-result.txt'
            old = v.GATE_START - 600
            os.utime(suite_path, (old, old))
            rc, data, raw = self.run_gate_copy(root, base / 'old.json')
            self.assertEqual(rc, 1)
            fresh = data['freshness']
            self.assertEqual(fresh['status'], 'fail')
            entry = fresh['reports']['suite_result']
            self.assertEqual(entry['status'], 'stale')
            self.assertIn('is older than gate start', entry['summary'])
            self.assertIn('stale', entry['summary'])
            self.assertIn('suite_result report is stale', fresh['summary'])
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('freshness', data['overall']['steps_failed'])
            self.assertEqual(data['suite_result']['status'], 'pass')
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            head = self.write_reports(root)
            newest = root / 'newer_worktree_change.py'
            future = max((root / 'docs').glob('*.txt')).stat().st_mtime + 100
            newest.write_text('changed = True\n')
            os.utime(newest, (future, future))
            rc, data, raw = self.run_gate_copy(root, base / 'worktree.json')
            self.assertEqual(rc, 1)
            entry = data['freshness']['reports']['suite_result']
            self.assertEqual(entry['status'], 'stale')
            self.assertIn('older than worktree newest change', entry['summary'])
            self.assertEqual(data['freshness']['head'], head)
            self.assertIn('freshness', data['overall']['steps_failed'])

    def test_freshness_fails_on_wrong_head_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            head = self.write_reports(root)
            wrong = '0' * 40
            self.assertNotEqual(head, wrong)
            v.write_report_commit(root / 'docs' / 'suite-result.txt', wrong)
            rc, data, raw = self.run_gate_copy(root, base / 'wrong-sha.json')
            self.assertEqual(rc, 1)
            fresh = data['freshness']
            self.assertEqual(fresh['status'], 'fail')
            entry = fresh['reports']['suite_result']
            self.assertEqual(entry['status'], 'fail')
            self.assertEqual(entry['commit'], wrong)
            self.assertEqual(entry['head'], head)
            self.assertIn('does not match current HEAD', entry['summary'])
            self.assertIn('does not match current HEAD', fresh['summary'])
            self.assertEqual(fresh['reports']['coverage']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('freshness', data['overall']['steps_failed'])
            self.assertIn('"freshness": {', raw)

    def test_freshness_fails_on_report_with_no_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, stamp=False)
            rc, data, raw = self.run_gate_copy(root, base / 'no-sha.json')
            self.assertEqual(rc, 1)
            fresh = data['freshness']
            self.assertEqual(fresh['status'], 'fail')
            for name in ('suite_result', 'coverage'):
                entry = fresh['reports'][name]
                self.assertEqual(entry['status'], 'pass')
                self.assertEqual(entry['commit'], CLEAN_EVIDENCE_COMMIT)
            for name in ('ios', 'mobile'):
                entry = fresh['reports'][name]
                self.assertEqual(entry['status'], 'fail')
                self.assertIsNone(entry['commit'])
                self.assertIn('report has no commit SHA', entry['summary'])
            self.assertIn('report has no commit SHA', fresh['summary'])
            self.assertEqual(data['suite_result']['status'], 'pass')
            self.assertEqual(data['coverage']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('freshness', data['overall']['steps_failed'])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, stamp=False)
            (root / 'docs' / 'suite-result.txt.meta.json').write_text('{not json')
            rc, data, raw = self.run_gate_copy(root, base / 'bad-meta.json')
            self.assertEqual(rc, 1)
            self.assertIn('suite_result report has no commit SHA',
                          data['freshness']['summary'])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            report = base / 'report.txt'
            report.write_text('report\n')
            with patch.object(v.subprocess, 'run', side_effect=OSError('no git')):
                self.assertIsNone(v.current_head())
            with patch.object(v, 'ROOT', base), patch.object(v, 'current_head', return_value=None):
                live = v.freshness({'ios': {'status':'pass', 'source':'run', 'path':str(base)}})
                self.assertEqual(live['reports']['ios']['status'], 'fail')
                self.assertIn('current HEAD SHA unavailable', live['summary'])
                file_result = v.freshness({'suite_result': {'status':'pass', 'path':str(report)}})
                self.assertEqual(file_result['reports']['suite_result']['status'], 'fail')
                self.assertIn('cannot be verified', file_result['summary'])

    def test_freshness_missing_report_is_absent_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            coverage_path = root / 'docs' / 'coverage-summary.txt'
            coverage_path.unlink()
            coverage_path.with_name(coverage_path.name + '.meta.json').unlink()
            dest = base / 'missing.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 1)
            coverage = data['coverage']
            self.assertEqual(coverage['status'], 'fail')
            expected = (f'stitched_evidence: coverage data is missing: {coverage_path}; '
                        f'suite log present {root / "docs" / "suite-result.txt"}')
            self.assertIn(expected, '\n'.join(coverage['problems']))
            self.assertIn(expected, coverage['summary'])
            fresh = data['freshness']
            self.assertEqual(fresh['status'], 'absent')
            self.assertIn('absent', fresh['summary'])
            self.assertIn('not pass', fresh['summary'])
            self.assertIn('coverage', fresh['summary'])
            self.assertEqual(fresh['reports']['coverage']['status'], 'absent')
            for name in ('suite_result', 'ios', 'mobile'):
                self.assertEqual(fresh['reports'][name]['status'], 'pass')
            overall = data['overall']
            self.assertEqual(overall['status'], 'fail')
            self.assertIn('coverage', overall['steps_failed'])
            self.assertIn('freshness', overall['steps_absent'])
            saved = json.loads(dest.read_text())
            self.assertEqual(saved['freshness'], fresh)
            self.assertIn('"freshness": {', raw)
            with patch.object(v, 'ROOT', root):
                direct = v.freshness({'suite_result': {'status':'pass',
                                                       'path':str(root / 'docs' / 'gone.txt')}})
            self.assertEqual(direct['reports']['suite_result']['status'], 'absent')
            self.assertIn('report file missing', direct['summary'])

    def test_consistency_fails_when_suite_totals_do_not_add_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            attack = CLEAN_SUITE_REPORT.replace(
                CLEAN_SUMMARY_PREFIX,
                f'Summary: total={BASE_SUITE_TESTS} passed={BASE_SUITE_TESTS - 1} '
                'failed=0 errors=0 skipped=0', 1)
            self.write_reports(root, suite=attack)
            rc, data, raw = self.run_gate_copy(root, base / 'totals.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            self.assertEqual(suite['status'], 'fail')
            suite_path = root / 'docs' / 'suite-result.txt'
            expected = (f'{suite_path}: totals do not add up: total {BASE_SUITE_TESTS} '
                        f'!= pass+fail+error+skip {BASE_SUITE_TESTS - 1}')
            self.assertIn(expected, '\n'.join(suite['problems']))
            self.assertIn(expected, suite['summary'])
            self.assertIn('totals do not add up', suite['summary'])
            self.assertIn(str(BASE_SUITE_TESTS), suite['summary'])
            self.assertIn(str(BASE_SUITE_TESTS - 1), suite['summary'])
            self.assertEqual(data['coverage']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('suite_result', data['overall']['steps_failed'])
            self.assertIn('"suite_result": {', raw)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            mobile_attack = CLEAN_MOBILE_REPORT.replace('\nOK\n', '\nFAILED (failures=9)\n', 1)
            self.write_reports(root, mobile=mobile_attack)
            rc, data, raw = self.run_gate_copy(root, base / 'outside-totals.json')
            self.assertEqual(rc, 1)
            mobile = data['outside_suites']['mobile']
            mobile_path = root / 'docs' / 'mobile-suite-result.txt'
            expected = (f'{mobile_path}: totals do not add up: total 8 is lower than '
                        'fail+fail+error+skip 9')
            self.assertIn(expected, mobile['summary'])
            self.assertIn('totals do not add up', mobile['summary'])
            self.assertEqual(data['overall']['status'], 'fail')

    def test_consistency_fails_when_coverage_total_disagrees_with_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            lower = BASE_COVERAGE_STATEMENTS - 1
            attack = CLEAN_COVERAGE_REPORT.replace(
                f'TOTAL {BASE_COVERAGE_STATEMENTS} 0 100%', f'TOTAL {lower} 0 100%')
            self.write_reports(root, coverage=attack)
            rc, data, raw = self.run_gate_copy(root, base / 'coverage-mismatch.json')
            self.assertEqual(rc, 1)
            coverage = data['coverage']
            self.assertEqual(coverage['status'], 'fail')
            coverage_path = root / 'docs' / 'coverage-summary.txt'
            suite_path = root / 'docs' / 'suite-result.txt'
            expected_internal = (f'{coverage_path}: totals do not add up: TOTAL statements {lower} '
                                 f'!= file statements total {BASE_COVERAGE_STATEMENTS}')
            expected_suite = (f'{coverage_path}: coverage TOTAL statements {lower} does not match '
                              f'suite report statement count {BASE_COVERAGE_STATEMENTS} ({suite_path})')
            for expected in (expected_internal, expected_suite):
                self.assertIn(expected, '\n'.join(coverage['problems']))
                self.assertIn(expected, coverage['summary'])
            self.assertEqual(coverage['statements'], lower)
            self.assertEqual(coverage['file_statements'], BASE_COVERAGE_STATEMENTS)
            self.assertEqual(coverage['suite_statements'], BASE_COVERAGE_STATEMENTS)
            self.assertEqual(data['suite_result']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('coverage', data['overall']['steps_failed'])

    def test_regression_fails_when_naroth_count_is_one_below_stored_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            dest = base / 'verification.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            state_path = base / 'accepted-counts.json'
            self.assertTrue(state_path.is_file())
            stored = json.loads(state_path.read_text())
            self.assertEqual(stored['naroth_suite'], BASE_SUITE_TESTS)
            lower = BASE_SUITE_TESTS - 1
            attack = (CLEAN_SUITE_REPORT.replace(f'Ran {BASE_SUITE_TESTS} tests', f'Ran {lower} tests', 1)
                      .replace(CLEAN_SUMMARY_PREFIX,
                               f'Summary: total={lower} passed={lower} '
                               'failed=0 errors=0 skipped=0', 1))
            lower_coverage = CLEAN_COVERAGE_REPORT.replace(
                f'Coverage-Tests: {BASE_SUITE_TESTS}', f'Coverage-Tests: {lower}', 1)
            self.write_reports(root, suite=attack, coverage=lower_coverage)
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            self.assertEqual(suite['status'], 'fail')
            suite_path = root / 'docs' / 'suite-result.txt'
            expected = (f'{suite_path}: regressed: Naroth suite total {lower} is lower than '
                        f'stored accepted count {BASE_SUITE_TESTS}')
            self.assertIn(expected, '\n'.join(suite['problems']))
            self.assertIn(expected, suite['summary'])
            self.assertIn('regressed', suite['summary'])
            self.assertEqual(suite['tests'], lower)
            self.assertEqual(suite['stored_count'], BASE_SUITE_TESTS)
            self.assertEqual(data['coverage']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('suite_result', data['overall']['steps_failed'])
            self.assertEqual(json.loads(state_path.read_text())['naroth_suite'], BASE_SUITE_TESTS)
            self.assertIn('"accepted_counts": {', raw)
            higher = BASE_SUITE_TESTS + 1
            higher_report = (CLEAN_SUITE_REPORT.replace(f'Ran {BASE_SUITE_TESTS} tests',
                                                        f'Ran {higher} tests', 1)
                             .replace(CLEAN_SUMMARY_PREFIX,
                                      f'Summary: total={higher} passed={higher} '
                                      'failed=0 errors=0 skipped=0', 1))
            higher_coverage = CLEAN_COVERAGE_REPORT.replace(
                f'Coverage-Tests: {BASE_SUITE_TESTS}', f'Coverage-Tests: {higher}', 1)
            self.write_reports(root, suite=higher_report, coverage=higher_coverage,
                               raw_suite=higher_report)
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(state_path.read_text())['naroth_suite'], higher)
            self.assertEqual(data['accepted_counts']['naroth_suite'], higher)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with patch.object(v, 'DEST', base / 'verification.json'):
                state_path = base / 'accepted-counts.json'
                state_path.write_text('{bad')
                self.assertEqual(v.load_accepted_counts()['naroth_suite'], BASE_SUITE_TESTS)
                state_path.write_text('[]')
                self.assertEqual(v.load_accepted_counts()['naroth_suite'], BASE_SUITE_TESTS)
                state_path.write_text(json.dumps({'naroth_suite':'bad', 'skip_names':[]}))
                loaded = v.load_accepted_counts()
                self.assertEqual(loaded['naroth_suite'], BASE_SUITE_TESTS)
                data = {'freshness': {'reports': {
                            'suite_result': {'status':'pass'}, 'coverage': {'status':'pass'},
                            'ios': {'status':'pass'}, 'mobile': {'status':'pass'}}},
                        'suite_result': {'status':'pass', 'tests': None},
                        'coverage': {'status':'pass',
                                     'statements': BASE_COVERAGE_STATEMENTS + 10},
                        'outside_suites': {
                            'ios': {'status':'pass', 'tests':112, 'skipped_names':[]},
                            'mobile': {'status':'pass', 'tests':9, 'skipped_names':[]}}}
                updated, accepted = v.update_accepted_counts(data, v._default_accepted_state())
                self.assertTrue(accepted)
                self.assertEqual(updated['naroth_suite'], BASE_SUITE_TESTS)
                self.assertEqual(updated['ios_companion'], 112)
                self.assertEqual(updated['mobile_acceptance'], 9)
                self.assertEqual(updated['coverage_statements'], BASE_COVERAGE_STATEMENTS + 10)
                self.assertEqual(loaded['skip_names']['naroth_suite'], [])
                v.save_accepted_counts(updated)
                self.assertEqual(v.load_accepted_counts()['coverage_statements'],
                                 BASE_COVERAGE_STATEMENTS + 10)
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'missing-suite.txt'
            with patch.object(v, 'ROOT', Path(tmp)), \
                    patch.dict(os.environ, {'NAROTH_SUITE_REPORT': str(missing)}, clear=False):
                self.assertEqual(v.suite_report_statement_count(), (missing, None))

    def test_regression_fails_when_ios_count_is_one_below_stored_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            dest = base / 'verification.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            state_path = base / 'accepted-counts.json'
            stored = json.loads(state_path.read_text())
            self.assertEqual(stored['ios_companion'], 111)
            lower = CLEAN_IOS_REPORT.replace('Ran 111 tests', 'Ran 110 tests')
            self.write_reports(root, ios=lower)
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 1)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'fail')
            ios = outside['ios']
            self.assertEqual(ios['status'], 'fail')
            ios_path = root / 'docs' / 'ios-suite-result.txt'
            expected = (f'{ios_path}: regressed: iOS suite total 110 is lower than '
                        f'stored accepted count 111')
            self.assertIn(expected, '\n'.join(ios['problems']))
            self.assertIn(expected, ios['summary'])
            self.assertIn('regressed', ios['summary'])
            self.assertIn('iOS suite ran 110 tests; expected at least 111', ios['summary'])
            self.assertEqual(ios['tests'], 110)
            self.assertEqual(ios['stored_count'], 111)
            self.assertEqual(data['suite_result']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('outside_suites', data['overall']['steps_failed'])
            self.assertEqual(json.loads(state_path.read_text())['ios_companion'], 111)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root)
            dest = base / 'verification.json'
            rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            extra_name = ('ios-companion/tests/test_offline_update.py::'
                          'OfflineShellTests.test_extra_allowed')
            extra_line = ("test_extra_allowed (test_offline_update.OfflineShellTests."
                          "test_extra_allowed) ... skipped 'extra allowed'")
            lowered = ('\n'.join(list(IOS_OK_LINES[:105]) + list(IOS_SKIP_LINES) + [extra_line]) +
                       '\n\n----------------------------------------------------------------------\n'
                       'Ran 110 tests in 10.000s\n\nOK (skipped=5)\n')
            self.write_reports(root, ios=lowered, raw_ios=lowered)
            with patch.object(v, 'MINIMUM_TEST_COUNTS',
                              {**v.MINIMUM_TEST_COUNTS, 'ios_companion': 100}), \
                    patch.object(v, 'EXCLUDED_IOS_SKIPS',
                                 tuple(v.EXCLUDED_IOS_SKIPS) + (extra_name,)):
                rc, data, raw = self.run_gate_copy(root, dest)
            self.assertEqual(rc, 0)
            ios = data['outside_suites']['ios']
            self.assertEqual(ios['status'], 'pass')
            self.assertNotIn('regressed', ios['summary'])
            self.assertEqual(ios['tests'], 110)
            self.assertEqual(ios['stored_count'], 111)
            self.assertEqual(data['accepted_counts']['ios_companion'], 111)

    def test_unaccounted_fails_when_skip_count_has_no_named_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            lower = BASE_SUITE_TESTS - 1
            attack = (CLEAN_SUITE_REPORT.replace('\nOK\n', '\nOK (skipped=1)\n', 1)
                      .replace(CLEAN_SUMMARY_PREFIX,
                               f'Summary: total={BASE_SUITE_TESTS} passed={lower} '
                               'failed=0 errors=0 skipped=1', 1))
            self.write_reports(root, suite=attack)
            rc, data, raw = self.run_gate_copy(root, base / 'unaccounted.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            self.assertEqual(suite['status'], 'fail')
            suite_path = root / 'docs' / 'suite-result.txt'
            expected = (f'{suite_path}: unaccounted: suite report states 1 skipped test(s) '
                        'but lists 0 named skipped test(s)')
            self.assertIn(expected, '\n'.join(suite['problems']))
            self.assertIn(expected, suite['summary'])
            self.assertIn('unaccounted', suite['summary'])
            self.assertEqual(suite['report_body_skips'], [])
            self.assertEqual(data['coverage']['status'], 'pass')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('suite_result', data['overall']['steps_failed'])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            ios_attack = CLEAN_IOS_REPORT.replace('OK (skipped=4)', 'OK (skipped=5)')
            self.write_reports(root, ios=ios_attack)
            rc, data, raw = self.run_gate_copy(root, base / 'ios-unaccounted.json')
            self.assertEqual(rc, 1)
            ios = data['outside_suites']['ios']
            self.assertEqual(ios['status'], 'fail')
            expected = (f'{root / "docs" / "ios-suite-result.txt"}: unaccounted: iOS suite '
                        'states 5 skipped test(s) but lists 4 named skipped test(s)')
            self.assertIn(expected, ios['summary'])
            self.assertIn('unaccounted', ios['summary'])
            self.assertEqual(data['overall']['status'], 'fail')
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            mobile_attack = CLEAN_MOBILE_REPORT.replace('\nOK\n', '\nOK (skipped=1)\n', 1)
            self.write_reports(root, mobile=mobile_attack)
            rc, data, raw = self.run_gate_copy(root, base / 'mobile-unaccounted.json')
            self.assertEqual(rc, 1)
            mobile = data['outside_suites']['mobile']
            self.assertEqual(mobile['status'], 'fail')
            expected = (f'{root / "docs" / "mobile-suite-result.txt"}: unaccounted: mobile suite '
                        'states 1 skipped test(s) but lists 0 named skipped test(s)')
            self.assertIn(expected, mobile['summary'])
            self.assertIn('unaccounted', mobile['summary'])
            self.assertEqual(data['overall']['status'], 'fail')

    def test_recount_seeded_report_higher_test_total_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            higher = BASE_SUITE_TESTS + 1
            report = (CLEAN_SUITE_REPORT.replace(f'Ran {BASE_SUITE_TESTS} tests',
                                                  f'Ran {higher} tests', 1)
                      .replace(CLEAN_SUMMARY_PREFIX,
                               f'Summary: total={higher} passed={higher} '
                               'failed=0 errors=0 skipped=0', 1))
            self.write_reports(root, suite=report)
            rc, data, raw = self.run_gate_copy(root, base / 'recount-higher.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            suite_path = root / 'docs' / 'suite-result.txt'
            log_path = root / 'docs' / 'step-logs' / 'suite_result.log'
            expected = (f'recount_mismatch: {suite_path} (raw log {log_path}): '
                        f'total stated {higher}, recounted {BASE_SUITE_TESTS}')
            self.assertIn(expected, '\n'.join(suite['problems']))
            self.assertIn(expected, suite['summary'])
            self.assertIn('recount_mismatch', suite['summary'])
            recount = data['recount']
            self.assertEqual(recount['status'], 'fail')
            self.assertEqual(recount['steps']['suite_result']['stated']['tests'], higher)
            self.assertEqual(recount['steps']['suite_result']['recounted']['tests'], BASE_SUITE_TESTS)
            self.assertIn('recount_mismatch', '\n'.join(recount['problems']))
            self.assertIn('suite_result', data['overall']['steps_failed'])
            self.assertIn('recount', data['overall']['steps_failed'])
            self.assertIn('"recount": {', raw)

    def test_recount_seeded_zero_skips_with_named_skip_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            raw_skip = ("test_hidden (test_mod.SkipTests.test_hidden) ... skipped 'condition'\n"
                        + CLEAN_SUITE_REPORT.replace('\nOK\n', '\nOK (skipped=1)\n', 1))
            self.write_reports(root, suite=CLEAN_SUITE_REPORT, raw_suite=raw_skip)
            rc, data, raw = self.run_gate_copy(root, base / 'recount-skips.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            suite_path = root / 'docs' / 'suite-result.txt'
            log_path = root / 'docs' / 'step-logs' / 'suite_result.log'
            expected = (f'recount_mismatch: {suite_path} (raw log {log_path}): '
                        'skips stated 0, recounted 1')
            self.assertIn(expected, '\n'.join(suite['problems']))
            self.assertIn(expected, suite['summary'])
            recount = data['recount']['steps']['suite_result']
            self.assertEqual(recount['stated']['skips'], 0)
            self.assertEqual(recount['recounted']['skips'], 1)
            self.assertEqual(data['recount']['status'], 'fail')
            self.assertIn('suite_result', data['overall']['steps_failed'])

    def test_recount_seeded_coverage_higher_statements_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            higher = BASE_COVERAGE_STATEMENTS + 4
            coverage_report = CLEAN_COVERAGE_REPORT.replace(
                f'clean_module.py                            {BASE_COVERAGE_STATEMENTS}      0',
                f'clean_module.py                            {higher}      0', 1).replace(
                f'TOTAL {BASE_COVERAGE_STATEMENTS} 0 100%', f'TOTAL {higher} 0 100%', 1)
            suite_report = CLEAN_SUITE_REPORT.replace(
                f'Statements: {BASE_COVERAGE_STATEMENTS}', f'Statements: {higher}', 1)
            self.write_reports(root, suite=suite_report, coverage=coverage_report)
            rc, data, raw = self.run_gate_copy(root, base / 'recount-coverage.json')
            self.assertEqual(rc, 1)
            coverage = data['coverage']
            coverage_path = root / 'docs' / 'coverage-summary.txt'
            log_path = root / 'docs' / 'step-logs' / 'coverage.log'
            expected = (f'recount_mismatch: {coverage_path} (raw log {log_path}): '
                        f'statements stated {higher}, recounted {BASE_COVERAGE_STATEMENTS}')
            self.assertIn(expected, '\n'.join(coverage['problems']))
            self.assertIn(expected, coverage['summary'])
            self.assertEqual(data['suite_result']['status'], 'pass')
            self.assertEqual(data['recount']['steps']['coverage']['stated']['statements'], higher)
            self.assertEqual(data['recount']['steps']['coverage']['recounted']['statements'],
                             BASE_COVERAGE_STATEMENTS)
            self.assertIn('coverage', data['overall']['steps_failed'])
            self.assertIn('recount', data['overall']['steps_failed'])

    def test_recount_seeded_missing_step_log_fails(self):
        for step in ('suite_result', 'coverage', 'outside_suites.ios', 'outside_suites.mobile'):
            with self.subTest(step=step), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root)
                log_path = root / 'docs' / 'step-logs' / f'{step}.log'
                log_path.unlink()
                rc, data, raw = self.run_gate_copy(root, base / 'missing-log.json')
                self.assertEqual(rc, 1)
                recount = data['recount']
                self.assertEqual(recount['status'], 'fail')
                problems = '\n'.join(recount['problems'])
                self.assertIn('recount_mismatch', problems)
                self.assertIn(str(log_path), problems)
                self.assertIn('step log missing', problems)
                self.assertEqual(recount['steps'][step]['status'], 'fail')
                self.assertIn('recount_mismatch', data['overall']['summary'])
                if step.startswith('outside_suites.'):
                    self.assertIn('outside_suites', data['overall']['steps_failed'])
                    self.assertIn('outside_suites', problems)
                else:
                    self.assertIn(step, data['overall']['steps_failed'])
                self.assertIn('step log missing', raw)

    def test_recount_seeded_older_commit_step_log_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            head = self.write_reports(root)
            old = '1' * 40
            self.assertNotEqual(old, head)
            log_path = root / 'docs' / 'step-logs' / 'suite_result.log'
            v.write_report_commit(log_path, old)
            rc, data, raw = self.run_gate_copy(root, base / 'old-log.json')
            self.assertEqual(rc, 1)
            recount = data['recount']
            self.assertEqual(recount['status'], 'fail')
            expected = (f'recount_mismatch: {root / "docs" / "suite-result.txt"} '
                        f'(raw log {log_path}): commit stated {old}, recounted HEAD {head}')
            self.assertIn(expected, '\n'.join(recount['problems']))
            self.assertIn(expected, data['suite_result']['summary'])
            self.assertEqual(recount['steps']['suite_result']['status'], 'fail')
            self.assertEqual(data['freshness']['status'], 'pass')
            self.assertIn('suite_result', data['overall']['steps_failed'])
            self.assertIn('recount', data['overall']['steps_failed'])
            self.assertNotIn('freshness', data['overall']['steps_failed'])

    def test_skip_rules_accept_reject_table(self):
        def make_report(skip_lines, status_line):
            ok_count = max(0, 8 - len(skip_lines))
            lines = list(MOBILE_OK_LINES[:ok_count]) + list(skip_lines)
            return ('\n'.join(lines) + '\n\n----------------------------------------------------------------------\n'
                    'Ran 8 tests in 0.800s\n\n' + status_line + '\n')

        def skip_line(module, cls, method):
            return (f"{method} ({module}.{cls}.{method}) ... skipped 'condition'")

        one = [skip_line('test_acceptance', 'AcceptanceTests', 'test_acceptance_skip')]
        twice = one + one
        rows = [
            ('accept: clean report, zero skips, allowed_skips=None', [], 'OK', None, True),
            ('accept: clean report, zero skips, allowed_skips=()', [], 'OK', (), True),
            ('accept: named skip count matches allowed_skips', one, 'OK (skipped=1)', (NAMED_MOBILE_SKIP,), True),
            ('reject: count-only skip, no named line, allowed_skips=None', [], 'OK (skipped=1)', None, False),
            ('reject: count-only skip with allowed list', [], 'OK (skipped=1)', (NAMED_MOBILE_SKIP,), False),
            ('reject: named skip with allowed_skips=None', one, 'OK (skipped=1)', None, False),
            ('reject: named skip with allowed_skips=()', one, 'OK (skipped=1)', (), False),
            ('reject: named skip not in allowed list', one, 'OK (skipped=1)', (OTHER_MOBILE_SKIP,), False),
            ('reject: named skip stated 2 but one named line', one, 'OK (skipped=2)', None, False),
            ('reject: named skip stated 0 but one named line', one, 'OK', None, False),
            ('reject: allowed named skip but stated 2 vs one line', one, 'OK (skipped=2)', (NAMED_MOBILE_SKIP,), False),
            ('reject: duplicate named skip lines vs one allowed name', twice, 'OK (skipped=2)', (NAMED_MOBILE_SKIP,), False),
            ('reject: allowed skip name absent from report', [], 'OK', (NAMED_MOBILE_SKIP,), False),
        ]
        for label, skip_lines, status_line, allowed, expect_pass in rows:
            with self.subTest(label=label):
                report = make_report(skip_lines, status_line)
                result = v._parse_unittest_report(
                    report, 'mobile', 'mobile_acceptance', 8, allowed_skips=allowed)
                observed_pass = result['status'] == 'pass'
                self.assertEqual(observed_pass, expect_pass, label)
                if not expect_pass:
                    problems = '\n'.join(result.get('problems', []))
                    self.assertIn('mobile suite skip', problems)
                    self.assertIn('stated ', problems)
                    self.assertIn('counted ', problems)
                if skip_lines:
                    self.assertEqual(result['skipped_names'], [NAMED_MOBILE_SKIP]
                                     if len(skip_lines) == 1 else [NAMED_MOBILE_SKIP, NAMED_MOBILE_SKIP])

    def test_named_mobile_skip_allowed_none_fails_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, mobile=MOBILE_NAMED_SKIP_REPORT,
                               raw_mobile=MOBILE_NAMED_SKIP_REPORT)
            rc, data, raw = self.run_gate_copy(root, base / 'named-mobile-skip.json')
            self.assertEqual(rc, 1)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'fail')
            mobile = outside['mobile']
            self.assertEqual(mobile['status'], 'fail')
            self.assertEqual(mobile['skips'], 1)
            self.assertEqual(mobile['skipped_names'], [NAMED_MOBILE_SKIP])
            self.assertIsNone(mobile['allowed_skips'])
            expected = (f"mobile suite skip '{NAMED_MOBILE_SKIP}': named skip is not allowed "
                        '(allowed_skips=None allows nothing); stated 1 skipped test(s), '
                        'counted 1 named skip line(s); status line OK (skipped=1)')
            problems = '\n'.join(mobile['problems'])
            self.assertIn(expected, problems)
            self.assertIn(expected, mobile['summary'])
            self.assertIn('outside_suites', data['overall']['steps_failed'])
            self.assertEqual(data['recount']['status'], 'pass')
            self.assertIn('skipped=1', raw.lower())

    def test_mobile_ok_skipped_one_fails_gate_with_skip_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            mobile_attack = CLEAN_MOBILE_REPORT.replace('\nOK\n', '\nOK (skipped=1)\n', 1)
            self.write_reports(root, mobile=mobile_attack)
            rc, data, raw = self.run_gate_copy(root, base / 'mobile-ok-skipped.json')
            self.assertNotEqual(rc, 0)
            self.assertEqual(rc, 1)
            outside = data['outside_suites']
            self.assertEqual(outside['status'], 'fail')
            mobile = outside['mobile']
            self.assertEqual(mobile['status'], 'fail')
            problems = '\n'.join(mobile['problems'])
            self.assertIn('unaccounted: mobile suite states 1 skipped test(s) but lists '
                          '0 named skipped test(s)', problems)
            self.assertIn('recount_mismatch', problems)
            self.assertIn('skips stated 1, recounted 0', problems)
            self.assertIn('outside_suites', data['overall']['steps_failed'])
            self.assertEqual(data['recount']['status'], 'fail')
            self.assertEqual(data['overall']['status'], 'fail')
            self.assertIn('"outside_suites": {', raw)

    def test_recount_suite_missing_ran_line_in_raw_log_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, _ = self.copy_gate_tree(base)
            self.write_reports(root, raw_suite='OK\n')
            rc, data, raw = self.run_gate_copy(root, base / 'raw-no-ran.json')
            self.assertEqual(rc, 1)
            suite = data['suite_result']
            suite_path = root / 'docs' / 'suite-result.txt'
            log_path = root / 'docs' / 'step-logs' / 'suite_result.log'
            expected = (f'recount_mismatch: {suite_path} (raw log {log_path}): '
                        f'total stated {BASE_SUITE_TESTS}, recounted missing Ran line')
            self.assertIn(expected, '\n'.join(suite['problems']))
            self.assertEqual(data['recount']['steps']['suite_result']['recounted']['tests'], None)
            self.assertIn('recount', data['overall']['steps_failed'])

    def test_recount_helper_edge_branches(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertIsNone(v._mutation_record_recount(base / 'missing.md'))
            with patch.object(v, 'ROOT', base):
                entry, problems = v._recount_mutation({'mutation_record': {
                    'status':'pass', 'recount':{'rows':0, 'modules':0, 'mutants':0, 'unswept':'x'}}})
            self.assertEqual(entry['status'], 'fail')
            self.assertIn('mutation record: raw record log missing', problems[0])
            self.assertEqual(v._raw_outside_counts('Ran 5 tests in 0.1s\n\nOK\n')['tests'], 5)
            outcomes = ('test_a (m.C.test_a) ... FAIL\n'
                        'test_b (m.C.test_b) ... ERROR\n'
                        'test_c (m.C.test_c) ... expected failure\n'
                        'test_d (m.C.test_d) ... unexpected success\n'
                        "test_e (m.C.test_e) ... skipped 'reason'\n"
                        'Ran 5 tests in 0.1s\nFAILED (failures=2, errors=1, skipped=1)\n')
            counts = v._raw_outside_counts(outcomes)
            self.assertEqual((counts['tests'], counts['failures'], counts['errors'], counts['skips']),
                             (5, 2, 1, 1))
            entry, problems = v._recount_brain({'brain': {'status':'unavailable'}})
            self.assertEqual(entry['status'], 'fail')
            self.assertIn('raw log missing', problems[0])
            entry, problems = v._recount_brain({'brain': {'status':'pass', 'tests_run':30,
                                                         'raw_log':'Ran 31 tests in 0.1s\n\nOK\n'}})
            self.assertEqual(entry['status'], 'fail')
            self.assertIn('tests stated 30, recounted 31', problems[0])
            entry, problems = v._recount_website(
                'website_home', {'status':'pass', 'http_status':200},
                'HTTP 500 bytes=1 marker=True\n')
            self.assertEqual(entry['status'], 'fail')
            self.assertIn('status stated pass, recounted fail', problems[0])
            with patch.object(v, 'ROOT', REAL_ROOT):
                entry, problems = v._recount_mutation({'mutation_record': {
                    'status':'pass', 'recount':{'rows':0, 'modules':0, 'mutants':0, 'unswept':'x'}}})
            self.assertEqual(entry['status'], 'fail')
            self.assertIn('rows stated 0, recounted 1255', '\n'.join(problems))
            report_path = base / 'missing-report.txt'
            entry, problems = v._recount_freshness({'freshness': {
                'status':'fail', 'problems':['fresh problem'],
                'reports':{'suite_result':{'status':'pass', 'path':str(report_path),
                                           'commit':'abc'}}}})
            self.assertEqual(entry['status'], 'fail')
            self.assertIn('commit stated abc, recounted None', problems[0])
            v._attach_recount_problems({}, 'suite_result', [])
            fake = v.subprocess.CompletedProcess([], 0, '30\n', 'Ran 30 tests in 0.1s\n\nOK\n')
            with patch.object(v, 'ROOT', REAL_ROOT), \
                    patch.object(v.subprocess, 'run', return_value=fake):
                result = v.brain()
            self.assertEqual(result['status'], 'pass')
            self.assertIn('Ran 30 tests', result['raw_log'])
            fake_bad = v.subprocess.CompletedProcess(
                [], 0, 'OK: verified 1 mutation rows, 2 modules, 3 mutants, '
                'unswept production Python files: wrong\n', '')
            with patch.object(v, 'ROOT', REAL_ROOT), \
                    patch.object(v.subprocess, 'run', return_value=fake_bad):
                bad = v.mutation_record()
            self.assertEqual(bad['status'], 'fail')
            for label in ('mutation rows stated 1, recounted 1255',
                          'modules stated 2, recounted 179',
                          'mutants stated 3, recounted 1210',
                          'unswept stated wrong, recounted none'):
                self.assertIn(label, bad['summary'])
            with patch.object(v, 'ROOT', REAL_ROOT), \
                    patch.object(v, '_mutation_record_recount', return_value=None), \
                    patch.object(v.subprocess, 'run', return_value=fake_bad):
                no_recount = v.mutation_record()
            self.assertEqual(no_recount['status'], 'fail')
            self.assertIn('cannot recount mutation record summary', no_recount['summary'])
            fake_no_summary = v.subprocess.CompletedProcess([], 0, 'OK: unusual\n', '')
            with patch.object(v, 'ROOT', REAL_ROOT), \
                    patch.object(v.subprocess, 'run', return_value=fake_no_summary):
                no_summary = v.mutation_record()
            self.assertEqual(no_summary['status'], 'fail')
            self.assertIn('cannot recount mutation record summary', no_summary['summary'])

    def test_gate_fails_on_broken_record_copy_then_passes_when_restored(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, copy_record = self.copy_gate_tree(base)
            original = copy_record.read_text()
            line = next(x for x in original.splitlines() if x.startswith('| R34-SET-01 |'))
            broken = line.replace(' | KILLED', '\n| KILLED', 1)
            self.assertNotEqual(broken, line)
            copy_record.write_text(original.replace(line, broken, 1))
            rc, data, raw = self.run_gate_copy(root, base / 'broken.json')
            self.assertEqual(rc, 1)
            self.assertEqual(data['mutation_record']['status'], 'fail')
            self.assertTrue(data['mutation_record']['summary'].startswith('FAIL:'))
            problems = '\n'.join(data['mutation_record']['problems'])
            self.assertIn('split row', problems)
            self.assertIn('one physical line', problems)
            self.assertNotIn('source file missing', problems)
            self.assertEqual(data['mutation_record']['exit_code'], 1)
            copy_record.write_text(original)
            rc, data, raw = self.run_gate_copy(root, base / 'restored.json')
            self.assertEqual(rc, 0)
            self.assertEqual(data['mutation_record']['status'], 'pass')
            self.assertEqual(
                data['mutation_record']['summary'],
                'OK: verified 1255 mutation rows, 179 modules, 1210 mutants, '
                'unswept production Python files: none')
            self.assertIn('"mutation_record": {', raw)
            self.assertIn('"summary": "OK: verified 1255 mutation rows', raw)

    def test_gate_reports_absent_record_and_fails_when_present_but_broken(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'naroth'
            root.mkdir()
            rc, data, raw = self.run_gate_copy(root, base / 'absent.json')
            self.assertEqual(rc, 0)
            self.assertEqual(data['mutation_record'], {
                'status': 'absent',
                'detail': 'mutation record and verifier not present; check not run'})
            self.assertIn('"status": "absent"', raw)
            record = root / 'docs' / 'suite-doctor-mutation-record.md'
            record.parent.mkdir()
            record.write_text('placeholder')
            with patch.object(v, 'ROOT', root):
                missing_tool = v.mutation_record()
            self.assertEqual(missing_tool['status'], 'fail')
            self.assertIn('verifier missing', missing_tool['summary'])
            tool = root / 'tools' / 'verify_mutation_record.py'
            tool.parent.mkdir()
            shutil.copy2(REAL_ROOT / 'tools' / 'verify_mutation_record.py', tool)
            record.unlink()
            with patch.object(v, 'ROOT', root):
                missing_record = v.mutation_record()
            self.assertEqual(missing_record['status'], 'fail')
            self.assertTrue(missing_record['summary'].startswith('FAIL: cannot read record'))
            record.write_text('placeholder')
            with patch.object(v, 'ROOT', root), \
                    patch.object(v.subprocess, 'run', side_effect=OSError('boom')):
                error = v.mutation_record()
            self.assertEqual(error['status'], 'fail')
            self.assertIn('could not run', error['summary'])
            self.assertIn('boom', error['summary'])
            missing_reports = {
                'NAROTH_SUITE_REPORT': str(base / 'missing-suite.txt'),
                'NAROTH_COVERAGE_REPORT': str(base / 'missing-coverage.txt')}
            with patch.object(v, 'ROOT', root), patch.dict(os.environ, missing_reports, clear=False):
                self.assertEqual(v.suite_result()['status'], 'fail')
                self.assertIn('suite report not found', v.suite_result()['summary'])
                self.assertEqual(v.coverage_gate()['status'], 'fail')
                self.assertIn('coverage report not found', v.coverage_gate()['summary'])

    def test_run_evidence_accept_reject_table(self):
        def gate_case(suite_text, coverage_text=None, missing_coverage=False,
                      coverage_older=False, raw_coverage_older=False, same_mtime=False):
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root, suite=suite_text,
                                   coverage=CLEAN_COVERAGE_REPORT if coverage_text is None
                                   else coverage_text)
                suite_path = root / 'docs' / 'suite-result.txt'
                coverage_path = root / 'docs' / 'coverage-summary.txt'
                suite_log = root / 'docs' / 'step-logs' / 'suite_result.log'
                coverage_log = root / 'docs' / 'step-logs' / 'coverage.log'
                if missing_coverage:
                    for path in (coverage_path, coverage_log):
                        path.unlink()
                        path.with_name(path.name + '.meta.json').unlink()
                if coverage_older:
                    stamp = suite_path.stat().st_mtime - 1
                    os.utime(coverage_path, (stamp, stamp))
                if raw_coverage_older:
                    stamp = suite_log.stat().st_mtime - 1
                    os.utime(coverage_log, (stamp, stamp))
                if same_mtime:
                    stamp = time.time() + 1
                    for path in (suite_path, coverage_path, suite_log, coverage_log):
                        os.utime(path, (stamp, stamp))
                rc, data, raw = self.run_gate_copy(root, base / 'evidence.json')
                return rc, data

        clean = CLEAN_SUITE_REPORT
        filtered_k = clean.replace('Run-Mode: full-discovery',
                                   'Run-Mode: filtered -k test_foo', 1)
        filtered_m = clean.replace(
            'Discovery-Pattern: test_*.py\n',
            'Discovery-Pattern: test_*.py\nRun-Command: python3 -m unittest -m test_one\n', 1)
        filtered_file = clean.replace(
            'Discovery-Pattern: test_*.py\n',
            'Discovery-Pattern: test_*.py\nRun-Command: python3 -m unittest test_one.py\n', 1)
        filtered_discover = clean.replace(
            'Discovery-Pattern: test_*.py\n',
            'Discovery-Pattern: test_*.py\nRun-Command: python3 -m unittest discover -s tests\n', 1)
        clean_module_line = (f'Module-Tests: test_clean.py {BASE_SUITE_TESTS} '
                             f'passed={BASE_SUITE_TESTS} failed=0 errors=0 skipped=0 result=pass '
                             f'time=10.000s\n')
        empty_module = clean.replace('Discovery-Modules: 1', 'Discovery-Modules: 2', 1).replace(
            'Discovery-Module: test_clean.py\n',
            'Discovery-Module: test_clean.py\nDiscovery-Module: test_empty.py\n', 1).replace(
            clean_module_line,
            clean_module_line + 'Module-Tests: test_empty.py 0 passed=0 failed=0 errors=0 '
            'skipped=0 result=empty\n', 1)
        import_failed = clean.replace(
            '----------------------------------------------------------------------\n',
            'ERROR: test_bad_import (unittest.loader._FailedTest.test_bad_import)\n'
            '----------------------------------------------------------------------\n', 1)
        earlier_coverage = CLEAN_COVERAGE_REPORT.replace(
            f'Coverage-Start: {CLEAN_RUN_START}', 'Coverage-Start: 1699999999.000', 1)
        later_coverage = CLEAN_COVERAGE_REPORT.replace(
            f'Coverage-Start: {CLEAN_RUN_START}', 'Coverage-Start: 1700000001.000', 1)
        fewer_tests = CLEAN_COVERAGE_REPORT.replace(
            f'Coverage-Tests: {BASE_SUITE_TESTS}', f'Coverage-Tests: {BASE_SUITE_TESTS - 1}', 1)
        more_tests = CLEAN_COVERAGE_REPORT.replace(
            f'Coverage-Tests: {BASE_SUITE_TESTS}', f'Coverage-Tests: {BASE_SUITE_TESTS + 1}', 1)
        no_markers = '\n'.join(line for line in CLEAN_COVERAGE_REPORT.splitlines()
                                if not line.startswith(('Coverage-Start:', 'Coverage-Tests:'))) + '\n'
        no_start = clean.replace(
            f'Run-Start: {CLEAN_RUN_START} commit={CLEAN_EVIDENCE_COMMIT} dirty=no\n', '', 1)
        rows = [
            ('accept: clean whole run', clean, None, {}, True, ()),
            ('reject: filtered run -k', filtered_k, None, {}, False,
             ('name filter -k test_foo',)),
            ('reject: filtered run -m', filtered_m, None, {}, False,
             ('module filter -m test_one',)),
            ('reject: filtered run single file', filtered_file, None, {}, False,
             ('single file path test_one.py',)),
            ('reject: filtered run discover folder', filtered_discover, None, {}, False,
             ('discover limited to folder tests',)),
            ('reject: zero-test module', empty_module, None, {}, False,
             ('empty module: test_empty.py ran 0 tests',)),
            ('reject: import-failed module', import_failed, None, {}, False,
             ('module import failed: test_bad_import failed to import',)),
            ('reject: coverage from earlier run', clean, earlier_coverage, {}, False,
             ('stitched_evidence: start time differs', 'coverage data is stale')),
            ('reject: coverage from later run', clean, later_coverage, {}, False,
             ('stitched_evidence: start time differs', 'suite log is stale')),
            ('reject: coverage has fewer tests', clean, fewer_tests, {}, False,
             ('stitched_evidence: test count differs', 'coverage data is stale')),
            ('reject: coverage has more tests', clean, more_tests, {}, False,
             ('stitched_evidence: test count differs', 'suite log is stale')),
            ('reject: coverage markers missing', clean, no_markers, {}, False,
             ('missing start time or test count markers',)),
            ('reject: coverage missing', clean, None, {'missing_coverage':True}, False,
             ('stitched_evidence: coverage data is missing',)),
            ('reject: coverage file older than suite log', clean, None,
             {'coverage_older':True}, False,
             ('stitched_evidence: coverage file', 'is older than suite log', 'coverage data is stale')),
            ('reject: coverage raw log older than suite log', clean, None,
             {'raw_coverage_older':True}, False,
             ('stitched_evidence: coverage file', 'is older than suite log', 'coverage data is stale')),
            ('reject: suite log with no start marker', no_start, None, {}, False,
             ('suite log has no start marker (Run-Start: <epoch>)',)),
            ('accept: clean run with same timestamp', clean, None,
             {'same_mtime':True}, True, ()),
        ]
        for label, suite_text, coverage_text, kwargs, expect_pass, expected in rows:
            with self.subTest(label=label):
                rc, data = gate_case(suite_text, coverage_text, **kwargs)
                if expect_pass:
                    self.assertEqual(rc, 0, label)
                    self.assertEqual(data['suite_result']['status'], 'pass', label)
                    self.assertEqual(data['coverage']['status'], 'pass', label)
                    self.assertEqual(data['overall']['status'], 'pass', label)
                else:
                    self.assertEqual(rc, 1, label)
                    self.assertEqual(data['overall']['status'], 'fail', label)
                    problems = '\n'.join(data['suite_result'].get('problems', []) +
                                          data['coverage'].get('problems', []))
                    for text in expected:
                        self.assertIn(text, problems, label)

    def test_commit_binding_accept_reject_table(self):
        def gate_case(suite_text, coverage_text=None, coverage_older=False):
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root, suite=suite_text,
                                   coverage=CLEAN_COVERAGE_REPORT if coverage_text is None
                                   else coverage_text)
                if coverage_older:
                    suite_path = root / 'docs' / 'suite-result.txt'
                    coverage_path = root / 'docs' / 'coverage-summary.txt'
                    stamp = suite_path.stat().st_mtime - 1
                    os.utime(coverage_path, (stamp, stamp))
                rc, data, raw = self.run_gate_copy(root, base / 'binding.json')
                return rc, data

        commit = CLEAN_EVIDENCE_COMMIT
        bad_suite = 'a' * 40
        bad_coverage = 'b' * 40
        suite_wrong = CLEAN_SUITE_REPORT.replace(commit, bad_suite)
        coverage_wrong = CLEAN_COVERAGE_REPORT.replace(commit, bad_coverage)
        both_wrong = (CLEAN_SUITE_REPORT.replace(commit, bad_suite),
                      CLEAN_COVERAGE_REPORT.replace(commit, bad_coverage))
        suite_unbound = CLEAN_SUITE_REPORT.replace(
            f' commit={commit}', '', 1)
        suite_start_wrong = CLEAN_SUITE_REPORT.replace(
            f'Run-Start: {CLEAN_RUN_START} commit={commit}',
            f'Run-Start: {CLEAN_RUN_START} commit={bad_suite}', 1)
        suite_summary_unbound = CLEAN_SUITE_REPORT.replace(
            f'Commit: {commit}\n', '', 1).replace(
            f' commit={commit} dirty=no\nStatements:', '\nStatements:', 1)
        suite_dirty = CLEAN_SUITE_REPORT.replace('dirty=no', 'dirty=yes').replace(
            'Dirty: no', 'Dirty: yes')
        coverage_unbound = CLEAN_COVERAGE_REPORT.replace(
            f' commit={commit}', '', 1).replace(
            f'Coverage-Commit: {commit}\n', '', 1)
        coverage_mismatch_summary = CLEAN_COVERAGE_REPORT.replace(
            f'Coverage-Commit: {commit}', f'Coverage-Commit: {bad_coverage}', 1)
        coverage_dirty = CLEAN_COVERAGE_REPORT.replace('dirty=no', 'dirty=yes').replace(
            'Coverage-Dirty: no', 'Coverage-Dirty: yes')
        earlier_coverage = CLEAN_COVERAGE_REPORT.replace(
            f'Coverage-Start: {CLEAN_RUN_START}', 'Coverage-Start: 1699999999.000', 1)
        rows = [
            ('accept: bound evidence matches commit under test', CLEAN_SUITE_REPORT,
             None, {}, True, ()),
            ('reject: suite evidence commit differs from commit under test',
             suite_wrong, None, {}, False,
             (f'evidence commit mismatch: suite evidence commit {bad_suite} does not match '
              f'commit under test {commit}; evidence is stale',)),
            ('reject: coverage evidence commit differs from commit under test',
             CLEAN_SUITE_REPORT, coverage_wrong, {}, False,
             (f'evidence commit mismatch: coverage evidence commit {bad_coverage} does not '
              f'match commit under test {commit}; evidence is stale',)),
            ('reject: suite and coverage commits disagree', *both_wrong, {}, False,
             (f'evidence commit mismatch: suite log commit {bad_suite} does not match '
              f'coverage data commit {bad_coverage}', 'evidence is stale')),
            ('reject: suite Run-Start line has no commit SHA', suite_unbound, None, {}, False,
             ('evidence is unbound: suite log Run-Start line has no commit SHA',)),
            ('reject: suite summary has no commit SHA', suite_summary_unbound, None, {}, False,
             ('evidence is unbound: suite summary has no commit SHA',)),
            ('reject: coverage data has no commit SHA', CLEAN_SUITE_REPORT, coverage_unbound,
             {}, False, ('evidence is unbound: coverage data has no commit SHA',)),
            ('reject: suite evidence reports dirty tree', suite_dirty, None, {}, False,
             ('dirty tree evidence refused: suite log Run-Start commit',
              'reports dirty tree; release gate requires clean evidence')),
            ('reject: coverage evidence reports dirty tree', CLEAN_SUITE_REPORT,
             coverage_dirty, {}, False,
             ('dirty tree evidence refused: coverage data commit',
              'reports dirty tree; release gate requires clean evidence')),
            ('reject: suite Run-Start commit differs from summary commit',
             suite_start_wrong, None, {}, False,
             ('suite Run-Start line is stale',)),
            ('reject: coverage summary commit differs from coverage data commit',
             CLEAN_SUITE_REPORT, coverage_mismatch_summary, {}, False,
             ('coverage summary is stale',)),
            ('reject: round 44 stitched coverage from earlier run still refused',
             CLEAN_SUITE_REPORT, earlier_coverage, {}, False,
             ('stitched_evidence: start time differs', 'coverage data is stale')),
            ('reject: round 44 coverage file older than suite log still refused',
             CLEAN_SUITE_REPORT, None, {'coverage_older':True}, False,
             ('stitched_evidence: coverage file', 'coverage data is stale')),
        ]
        for label, suite_text, coverage_text, kwargs, expect_pass, expected in rows:
            with self.subTest(label=label):
                rc, data = gate_case(suite_text, coverage_text, **kwargs)
                if expect_pass:
                    self.assertEqual(rc, 0, label)
                    self.assertEqual(data['suite_result']['status'], 'pass', label)
                    self.assertEqual(data['coverage']['status'], 'pass', label)
                    self.assertEqual(data['overall']['status'], 'pass', label)
                    self.assertIn(f'evidence bound to commit {commit}',
                                  data['overall']['summary'])
                else:
                    self.assertEqual(rc, 1, label)
                    self.assertEqual(data['overall']['status'], 'fail', label)
                    problems = '\n'.join(data['suite_result'].get('problems', []) +
                                          data['coverage'].get('problems', []))
                    for text in expected:
                        self.assertIn(text, problems, label)

    def test_module_version_accept_reject_table(self):
        def gate_case(suite_text, coverage_text=None):
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root, suite=suite_text,
                                   coverage=CLEAN_COVERAGE_REPORT if coverage_text is None
                                   else coverage_text)
                rc, data, raw = self.run_gate_copy(root, base / 'module-version.json')
                return rc, data

        clean = CLEAN_SUITE_REPORT
        clean_module_line = (f'Module-Tests: test_clean.py {BASE_SUITE_TESTS} '
                             f'passed={BASE_SUITE_TESTS} failed=0 errors=0 skipped=0 result=pass '
                             f'time=10.000s\n')
        missing_module = clean.replace(clean_module_line, '', 1)
        zero_module = clean.replace('Discovery-Modules: 1', 'Discovery-Modules: 2', 1).replace(
            'Discovery-Module: test_clean.py\n',
            'Discovery-Module: test_clean.py\nDiscovery-Module: test_empty.py\n', 1).replace(
            clean_module_line,
            clean_module_line + 'Module-Tests: test_empty.py 0 passed=0 failed=0 errors=0 '
            'skipped=0 result=empty\n', 1)
        skipped_module = clean.replace('Discovery-Modules: 1', 'Discovery-Modules: 2', 1).replace(
            'Discovery-Module: test_clean.py\n',
            'Discovery-Module: test_clean.py\nDiscovery-Module: test_skip.py\n', 1).replace(
            clean_module_line,
            clean_module_line + 'Module-Tests: test_skip.py 2 passed=0 failed=0 errors=0 '
            'skipped=2 result=skipped\n', 1)
        import_error_module = clean.replace(
            'Discovery-Modules: 1', 'Discovery-Modules: 2', 1).replace(
            'Discovery-Module: test_clean.py\n',
            'Discovery-Module: test_clean.py\nDiscovery-Module: test_bad.py\n', 1).replace(
            clean_module_line,
            clean_module_line + 'Module-Tests: test_bad.py 1 passed=0 failed=0 errors=1 '
            'skipped=0 result=import-error\n', 1)
        gate_wrong = clean.replace(f'Gate-Version: {v.GATE_VERSION}',
                                   'Gate-Version: old-gate-r45', 1)
        producer_wrong = clean.replace(f'Producer-Version: {v.PRODUCER_VERSION}',
                                       'Producer-Version: old-producer-r45', 1)
        coverage_gate_wrong = CLEAN_COVERAGE_REPORT.replace(
            f'Gate-Version: {v.GATE_VERSION}', 'Gate-Version: old-gate-r45', 1)
        coverage_producer_wrong = CLEAN_COVERAGE_REPORT.replace(
            f'Producer-Version: {v.PRODUCER_VERSION}',
            'Producer-Version: old-producer-r45', 1)
        rows = [
            ('accept: clean bound run with module and version evidence',
             clean, None, True, ()),
            ('reject: discovered module has no line', missing_module, None, False,
             ('missing module evidence: test_clean.py has no Module-Tests line',)),
            ('reject: module line with zero tests', zero_module, None, False,
             ('empty module: test_empty.py ran 0 tests',)),
            ('reject: all tests skipped in module', skipped_module, None, False,
             ('all tests skipped in module: test_skip.py (skipped=2, tests=2)',)),
            ('reject: gate version mismatch', gate_wrong, None, False,
             (f'gate version mismatch: suite gate version old-gate-r45 does not match '
              f'running gate version {v.GATE_VERSION}; evidence gate is stale',)),
            ('reject: producer version mismatch', producer_wrong, None, False,
             (f'producer version mismatch: suite producer version old-producer-r45 does not '
              f'match running producer version {v.PRODUCER_VERSION}; evidence producer is stale',)),
            ('reject: coverage gate version mismatch', clean, coverage_gate_wrong, False,
             (f'gate version mismatch: coverage gate version old-gate-r45 does not match '
              f'running gate version {v.GATE_VERSION}; evidence gate is stale',)),
            ('reject: coverage producer version mismatch', clean, coverage_producer_wrong, False,
             (f'producer version mismatch: coverage producer version old-producer-r45 does not '
              f'match running producer version {v.PRODUCER_VERSION}; evidence producer is stale',)),
            ('reject: import-error module fails while other modules pass',
             import_error_module, None, False,
             ('module import failed: test_bad.py failed to import',)),
        ]
        for label, suite_text, coverage_text, expect_pass, expected in rows:
            with self.subTest(label=label):
                rc, data = gate_case(suite_text, coverage_text)
                if expect_pass:
                    self.assertEqual(rc, 0, label)
                    self.assertEqual(data['suite_result']['status'], 'pass', label)
                    self.assertEqual(data['coverage']['status'], 'pass', label)
                    self.assertEqual(data['overall']['status'], 'pass', label)
                    self.assertEqual(data['gate_version'], v.GATE_VERSION)
                    self.assertEqual(data['suite_result']['producer_version'],
                                     v.PRODUCER_VERSION)
                else:
                    self.assertEqual(rc, 1, label)
                    self.assertEqual(data['overall']['status'], 'fail', label)
                    problems = '\n'.join(data['suite_result'].get('problems', []) +
                                          data['coverage'].get('problems', []))
                    for text in expected:
                        self.assertIn(text, problems, label)

    def test_module_number_arithmetic_time_command_table(self):
        def gate_case(suite_text, coverage_text=None, loader_counts=None):
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                root, _ = self.copy_gate_tree(base)
                self.write_reports(root, suite=suite_text,
                                   coverage=CLEAN_COVERAGE_REPORT if coverage_text is None
                                   else coverage_text)
                rc, data, raw = self.run_gate_copy(
                    root, base / 'round47.json', loader_counts=loader_counts)
                return rc, data

        clean = CLEAN_SUITE_REPORT
        clean_module_line = (f'Module-Tests: test_clean.py {BASE_SUITE_TESTS} '
                             f'passed={BASE_SUITE_TESTS} failed=0 errors=0 skipped=0 result=pass '
                             f'time=10.000s\n')
        count_mismatch = clean.replace(
            clean_module_line,
            f'Module-Tests: test_clean.py {BASE_SUITE_TESTS - 1} '
            f'passed={BASE_SUITE_TESTS - 1} failed=0 errors=0 skipped=0 result=pass '
            'time=10.000s\n', 1)
        arithmetic_mismatch = clean.replace(
            clean_module_line,
            'Module-Tests: test_clean.py 4 passed=5 failed=0 errors=0 skipped=1 '
            'result=pass time=10.000s\n', 1)
        time_mismatch = clean.replace(
            clean_module_line,
            f'Module-Tests: test_clean.py {BASE_SUITE_TESTS} '
            f'passed={BASE_SUITE_TESTS} failed=0 errors=0 skipped=0 result=pass '
            'time=1.000s\n', 1)
        missing_command = clean.replace('Run-Command: python3 run_full_suite.py\n', '', 1)
        missing_environment = clean.replace(
            'Run-Environment: python=3.12 platform=linux\n', '', 1)
        rows = [
            ('accept: clean run with matching module count, arithmetic and time',
             clean, None, None, True, ()),
            ('reject: module count differs from unittest loader',
             count_mismatch, None, None, False,
             (f'module count mismatch: test_clean.py log says {BASE_SUITE_TESTS - 1} tests '
              f'but unittest loader collects {BASE_SUITE_TESTS}',)),
            ('reject: module arithmetic does not add up',
             arithmetic_mismatch, None, {'test_clean.py': 4}, False,
             ('module arithmetic mismatch: test_clean.py says tests=4 but passed=5 + '
              'failed=0 + errors=0 + skipped=1 = 6',)),
            ('reject: suite total time differs from module time sum',
             time_mismatch, None, None, False,
             ('suite time mismatch: suite total time 10.00s is not within 5% of module '
              'time sum 1.00s',)),
            ('reject: run command missing',
             missing_command, None, None, False,
             ('missing run command: suite log has no Run-Command line',)),
            ('reject: run environment missing',
             missing_environment, None, None, False,
             ('missing run environment: suite log has no Run-Environment line',)),
        ]
        for label, suite_text, coverage_text, loader_counts, expect_pass, expected in rows:
            with self.subTest(label=label):
                rc, data = gate_case(suite_text, coverage_text, loader_counts)
                if expect_pass:
                    self.assertEqual(rc, 0, label)
                    self.assertEqual(data['suite_result']['status'], 'pass', label)
                    self.assertEqual(data['coverage']['status'], 'pass', label)
                    self.assertEqual(data['overall']['status'], 'pass', label)
                else:
                    self.assertEqual(rc, 1, label)
                    self.assertEqual(data['overall']['status'], 'fail', label)
                    problems = '\n'.join(data['suite_result'].get('problems', []) +
                                          data['coverage'].get('problems', []))
                    for text in expected:
                        self.assertIn(text, problems, label)

    def test_evidence_helper_variants(self):
        counts = {'test_known.py': 2}
        issues = v._module_count_issues(
            'Discovery-Module: test_fake.py\nModule-Tests: test_fake.py 2\n', counts)
        self.assertIn('loader module missing: test_known.py has no Module-Tests line', issues)
        self.assertIn('loader discovery missing: test_known.py has no Discovery-Module line', issues)
        self.assertIn('unknown module evidence: test_fake.py is not collected by unittest loader', issues)
        self.assertIn('unknown discovered module: test_fake.py is not collected by unittest loader', issues)
        sample_issues = v._sample_module_issues(
            'Module-Tests: test_bridge48.py 1 passed=1 failed=0 errors=0 skipped=0 result=pass time=1.000s\n',
            REAL_ROOT)
        self.assertTrue(any(issue.startswith('sample module mismatch: test_bridge48.py count log says 1')
                            for issue in sample_issues), sample_issues)
        self.assertEqual(v._sample_module_issues('', REAL_ROOT),
                         ['sample module check failed: suite log has no Module-Tests lines'])
        sample_line = ('Module-Tests: test_bridge48.py 14 passed=14 failed=0 errors=0 '
                       'skipped=0 result=pass time=1.000s\n')
        with patch.object(v.shutil, 'copytree', return_value=None), \
                patch.object(v.subprocess, 'run', side_effect=OSError('boom')):
            issues = v._sample_module_issues(sample_line, REAL_ROOT)
            self.assertEqual(issues, ['sample module check failed: test_bridge48.py: boom'])
        with patch.object(v.shutil, 'copytree', return_value=None), \
                patch.object(v.subprocess, 'run',
                             return_value=MagicMock(returncode=2, stdout='', stderr='')):
            issues = v._sample_module_issues(sample_line, REAL_ROOT)
            self.assertEqual(issues, ['sample module check failed: test_bridge48.py: '
                                      'scratch run exited 2'])
        with patch.object(v.shutil, 'copytree', return_value=None), \
                patch.object(v.subprocess, 'run',
                             return_value=MagicMock(returncode=0, stdout='not json\n',
                                                    stderr='')):
            issues = v._sample_module_issues(sample_line, REAL_ROOT)
            self.assertEqual(issues, ['sample module check failed: test_bridge48.py: '
                                      'scratch run produced no result'])
        self.assertEqual(v._sample_module_issues(sample_line, REAL_ROOT), [])
        reasons = v._filter_reasons(
            'Discovery-Pattern: test_only_one.py\n'
            'Discovery-Mode: subset\n'
            'Command: python3 -m unittest discover -s . -k alpha -m unittest -m beta '
            'discover -s tests test_one.py\n'
            'python -m unittest -k bare\n'
            'Filter: custom subset\n'
            'Discovery-Path: custom_folder\n'
            'Discovery-Scope: partial\n'
            'Filter-Args: only foo\n'
            'not a header line\n')
        joined = '; '.join(reasons)
        for expected in ('discovery pattern test_only_one.py filters modules',
                         "run mode 'subset' is not full-discovery",
                         'name filter -k alpha', 'module filter -m beta',
                         'discover limited to folder tests', 'single file path test_one.py',
                         'name filter -k bare', 'filter filter custom subset',
                         'single path custom_folder', 'filter discovery-scope partial',
                         'filter filter-args only foo'):
            self.assertIn(expected, joined)
        issues, start = v._run_evidence_issues(
            'Discovery-Modules: 3\nModule-Tests: test_a.py 1\n')
        self.assertIsNone(start)
        joined_issues = '\n'.join(issues)
        self.assertIn('suite log has no start marker (Run-Start: <epoch>)', joined_issues)
        self.assertIn('whole-suite evidence missing: Run-Mode full-discovery marker not found',
                      joined_issues)
        self.assertIn('module evidence mismatch: Discovery-Modules says 3 '
                      'but Module-Tests lists 1', joined_issues)
        prefixed, start = v._run_evidence_issues(
            f'......Run-Start: {CLEAN_RUN_START}\n'
            'Run-Command: python3 run_full_suite.py\n'
            'Run-Environment: python=3.12\nRun-Mode: full-discovery\n')
        self.assertEqual(start, float(CLEAN_RUN_START))
        self.assertEqual(prefixed, [])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertIsNone(v._suite_evidence_for_stitch(base / 'missing.txt'))
            fallback = base / 'fallback.txt'
            fallback.write_text(f'Run-Start: {CLEAN_RUN_START}\nRun-Mode: full-discovery\n'
                                'Ran 5 tests in 1.000s\n\nOK\n')
            self.assertEqual(v._suite_evidence_for_stitch(fallback),
                             {'start': float(CLEAN_RUN_START), 'tests': 5, 'commit': None})
            neither = base / 'neither.txt'
            neither.write_text(f'Run-Start: {CLEAN_RUN_START}\nRun-Mode: full-discovery\n')
            self.assertEqual(v._suite_evidence_for_stitch(neither),
                             {'start': float(CLEAN_RUN_START), 'tests': None,
                              'commit': None})
        commit = CLEAN_EVIDENCE_COMMIT
        bad = 'a' * 40
        self.assertEqual(v._line_evidence_binding(f'commit={commit} dirty=yes'),
                         (commit, True))
        self.assertEqual(v._line_evidence_binding(f'{commit} clean'), (commit, False))
        self.assertEqual(v._line_evidence_binding('not-dirty'), (None, False))
        self.assertEqual(v._line_evidence_binding('dirty'), (None, True))
        self.assertEqual(v._line_evidence_binding('unbound'), (None, None))
        binding = v._suite_binding(
            f'Run-Start: 1 commit={commit} dirty=no\nCommit: {commit}\nDirty: no\n')
        self.assertEqual(binding['start_commit'], commit)
        self.assertTrue(binding['dirty'] is False)
        issues, _ = v._suite_binding_issues(f'Run-Start: 1 commit={commit}\n', commit)
        self.assertIn('evidence is unbound: suite summary has no commit SHA', issues)
        issues, _ = v._suite_binding_issues('Run-Start: 1\n', commit)
        self.assertIn('evidence is unbound: suite log Run-Start line has no commit SHA', issues)
        cov = v._coverage_evidence(
            f'Coverage-Start: 1\nCoverage-Tests: 5\nCoverage-Commit: {commit}\n'
            'Coverage-Dirty: yes\n')
        self.assertEqual(cov['commit'], commit)
        self.assertTrue(cov['dirty'])
        cov_mixed = v._coverage_evidence(
            f'Coverage-Start: 1 commit={bad}\nCoverage-Commit: {commit}\n')
        self.assertEqual(cov_mixed['secondary_commits'], [commit])
        self.assertIn('evidence is unbound: coverage data has no commit SHA',
                      '\n'.join(v._coverage_binding_issues(
                          {'commit':None, 'secondary_commits':[], 'dirty':False}, commit)))
        self.assertIn('coverage summary is stale', '\n'.join(
            v._coverage_binding_issues(
                {'commit':commit, 'secondary_commits':[bad], 'dirty':False}, commit)))
        head = v.current_head()
        self.assertTrue(v._is_ancestor(head, head))
        parent_proc = v.subprocess.run(
            ['git', '-C', str(REAL_ROOT), 'rev-parse', 'HEAD~1'],
            capture_output=True, text=True, check=False)
        parent = parent_proc.stdout.strip()
        self.assertTrue(parent)
        self.assertFalse(v._is_ancestor(head, parent))
        with patch.object(v.subprocess, 'run', side_effect=OSError('no git')):
            self.assertIsNone(v._is_ancestor(bad, head))
        self.assertEqual(v._stale_side(parent, head), 'evidence is stale')
        self.assertEqual(v._stale_side(head, parent), 'commit under test is stale')
        self.assertEqual(v._stale_side(bad, head), 'evidence is stale')
        self.assertIn('has no commit under test',
                      v._head_commit_issue('suite evidence', commit, None))
        self.assertIn('suite Run-Start line is stale', v._summary_commit_issue(
            'suite', 'suite Run-Start line', bad, head, head))
        self.assertIn('suite summary is stale', v._summary_commit_issue(
            'suite', 'suite Run-Start line', head, bad, head))
        self.assertIn('evidence is stale', v._summary_commit_issue(
            'suite', 'suite Run-Start line', bad, 'b' * 40, head))
        bad_proc = MagicMock()
        bad_proc.returncode = 1
        bad_proc.stdout = ''
        dirty_proc = MagicMock()
        dirty_proc.returncode = 0
        dirty_proc.stdout = ' M x\n'
        head_proc = MagicMock()
        head_proc.returncode = 0
        head_proc.stdout = commit + '\n'
        clean_proc = MagicMock()
        clean_proc.returncode = 0
        clean_proc.stdout = ''
        with patch.object(run_full_suite.subprocess, 'run',
                          side_effect=[bad_proc, dirty_proc]):
            self.assertEqual(run_full_suite._git_state(), ('unbound', True))
        with patch.object(run_full_suite.subprocess, 'run',
                          side_effect=[head_proc, clean_proc]):
            self.assertEqual(run_full_suite._git_state(), (commit, False))
        old_cwd = os.getcwd()
        self.addCleanup(lambda: os.chdir(old_cwd))
        failed_class = type('_FailedTest', (), {'__module__': 'unittest.loader'})
        failed_test = failed_class()
        failed_test._testMethodName = 'test_bad_import'
        result = unittest.TestResult()
        result.testsRun = 1
        runner = MagicMock()
        runner.run.return_value = result
        out = io.StringIO()
        with patch.object(run_full_suite.unittest.defaultTestLoader, 'discover',
                          return_value=[failed_test]) as discover, \
                patch.object(run_full_suite.unittest, 'TextTestRunner', return_value=runner), \
                redirect_stdout(out):
            self.assertEqual(run_full_suite.main(), 0)
        self.assertTrue(discover.called)
        self.assertIn('Import-Failed: test_bad_import', out.getvalue())
        self.assertIn('Summary: total=1 passed=1 failed=0 errors=0 skipped=0', out.getvalue())
        unbound_versions, info = v._version_issues('', 'suite')
        self.assertIn(f'gate version unbound: suite has no Gate-Version '
                      f'(running gate {v.GATE_VERSION})', unbound_versions)
        self.assertIn(f'producer version unbound: suite has no Producer-Version '
                      f'(running producer {v.PRODUCER_VERSION})', unbound_versions)
        self.assertEqual(info, {'gate_version': None, 'producer_version': None})
        class PassModule:
            __module__ = 'test_pass_helper'
        class FailModule:
            __module__ = 'test_evidence_helper'
        class SkipModule:
            __module__ = 'test_skipped_helper'
        pass_module = PassModule()
        fail_module = FailModule()
        skip_module = SkipModule()
        module_result = unittest.TestResult()
        module_result.failures = [(fail_module, 'tb')]
        module_result.errors = [(fail_module, 'tb')]
        module_result.skipped = [(fail_module, 'skip'), (skip_module, 'skip'), skip_module]
        module_files = [run_full_suite.ROOT / name for name in (
            'test_evidence_helper.py', 'test_pass_helper.py', 'test_skipped_helper.py',
            'test_empty_helper.py', 'test_bad_import.py')]
        module_counts = {'test_evidence_helper':3, 'test_pass_helper':1,
                         'test_skipped_helper':2}
        module_lines = run_full_suite._module_evidence_lines(
            module_files, module_counts, module_result, ['test_bad_import'])
        joined_modules = '\n'.join(module_lines)
        self.assertIn('test_evidence_helper.py 3 passed=0 failed=1 errors=1 skipped=1 '
                      'result=fail', joined_modules)
        self.assertIn('test_pass_helper.py 1 passed=1 failed=0 errors=0 skipped=0 '
                      'result=pass', joined_modules)
        self.assertIn('test_skipped_helper.py 2 passed=0 failed=0 errors=0 skipped=2 '
                      'result=skipped', joined_modules)
        self.assertIn('test_empty_helper.py 0 passed=0 failed=0 errors=0 skipped=0 '
                      'result=empty', joined_modules)
        self.assertIn('test_bad_import.py 0 passed=0 failed=0 errors=0 skipped=0 '
                      'result=import-error', joined_modules)
        self.assertEqual(run_full_suite._first_test_module(failed_test), 'test_bad_import')
        class SuiteLeaf:
            _testMethodName = 'test_hidden'
        SuiteLeaf.__module__ = 'unittest.suite'
        self.assertIsNone(run_full_suite._first_test_module(SuiteLeaf()))
        with patch.object(run_full_suite.sys, 'orig_argv', []), \
                patch.object(run_full_suite.sys, 'argv', ['run_full_suite.py']):
            self.assertIn('run_full_suite.py', run_full_suite._command_line())
        with patch.dict(os.environ, {'NAROTH_API_TOKEN': 'secret-value'}, clear=False):
            snapshot = json.loads(run_full_suite._environment_snapshot())
        self.assertEqual(snapshot.get('NAROTH_API_TOKEN'), '<redacted>')
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            missing_root = tmp_path / 'missing'
            missing_counts, missing_error = v._loader_module_counts(missing_root)
            self.assertIsNone(missing_counts)
            self.assertIn('is not a directory', missing_error)
            fake_ok = v.subprocess.CompletedProcess(
                [], 0, '{"test_a":2,"pkg.test_b":1}\n', '')
            with patch.object(v.subprocess, 'run', return_value=fake_ok):
                self.assertEqual(v._loader_module_counts(tmp_path),
                                 ({'test_a.py':2, 'pkg/test_b.py':1}, None))
            with patch.object(v.subprocess, 'run', side_effect=OSError('boom')):
                boom_counts, boom_error = v._loader_module_counts(tmp_path)
            self.assertIsNone(boom_counts)
            self.assertIn('boom', boom_error)
            fake_fail = v.subprocess.CompletedProcess([], 2, '', 'last error line\n')
            with patch.object(v.subprocess, 'run', return_value=fake_fail):
                self.assertIn('last error line', v._loader_module_counts(tmp_path)[1])
            fake_fail_empty = v.subprocess.CompletedProcess([], 2, '', '')
            with patch.object(v.subprocess, 'run', return_value=fake_fail_empty):
                self.assertIn('loader failed', v._loader_module_counts(tmp_path)[1])
            fake_empty = v.subprocess.CompletedProcess([], 0, '', '')
            with patch.object(v.subprocess, 'run', return_value=fake_empty):
                self.assertIn('loader produced no output', v._loader_module_counts(tmp_path)[1])
            fake_badjson = v.subprocess.CompletedProcess([], 0, 'not json\n', '')
            with patch.object(v.subprocess, 'run', return_value=fake_badjson):
                self.assertIn('loader output is not JSON', v._loader_module_counts(tmp_path)[1])
            fake_list = v.subprocess.CompletedProcess([], 0, '[]\n', '')
            with patch.object(v.subprocess, 'run', return_value=fake_list):
                self.assertIn('loader output is not a count map',
                              v._loader_module_counts(tmp_path)[1])
            fake_badcount = v.subprocess.CompletedProcess([], 0, '{"test_a":"x"}\n', '')
            with patch.object(v.subprocess, 'run', return_value=fake_badcount):
                self.assertIn('loader count is not an integer',
                              v._loader_module_counts(tmp_path)[1])
            time_base = (f'Run-Start: {CLEAN_RUN_START}\n'
                         'Run-Command: python3 run_full_suite.py\n'
                         'Run-Environment: python=3.12\nRun-Mode: full-discovery\n'
                         'Module-Tests: test_a.py 1 passed=1 failed=0 errors=0 skipped=0 '
                         'result=pass time=1.000s\n')
            ran_only, _ = v._run_evidence_issues(time_base + 'Ran 1 test in 1.000s\n')
            self.assertNotIn('suite time mismatch', '\n'.join(ran_only))
            no_time, _ = v._run_evidence_issues(time_base)
            self.assertIn('suite time missing: suite log has no Summary time or Ran time',
                          no_time)
            base_dir = tmp_path / 'gate'
            base_dir.mkdir()
            root, _ = self.copy_gate_tree(base_dir)
            self.write_reports(root)
            rc, data, raw = self.run_gate_copy(root, base_dir / 'loader-error.json',
                                               loader_error='loader exploded')
            self.assertEqual(rc, 1)
            self.assertIn('module count check failed: loader exploded',
                          data['suite_result']['summary'])

    def test_report_and_main_write_real_verification(self):
        self.start_server()
        report = v.report()
        self.assertEqual(report['format'], 'seth-verification-v1')
        self.assertIsInstance(report['checked_utc'], int)
        self.assertEqual(report['brain']['status'], 'pass')
        self.assertEqual((report['website_home']['status'], report['website_home']['http_status']), ('pass', 200))
        self.assertEqual((report['website_chat']['status'], report['website_chat']['http_status']), ('pass', 200))
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'state' / 'verification.json'
            out = io.StringIO()
            with patch.object(v, 'DEST', dest), redirect_stdout(out):
                rc = v.main()
            data = json.loads(dest.read_text())
            self.assertEqual(rc, 0 if data['overall']['status'] == 'pass' else 1)
            self.assertEqual(json.loads(out.getvalue()), data)
            self.assertEqual(data['format'], 'seth-verification-v1')
            self.assertEqual(data['brain']['status'], 'pass')
            self.assertEqual(data['website_home']['status'], 'pass')
            self.assertEqual(data['website_chat']['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
