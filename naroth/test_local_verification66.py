import io
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
import local_verification66 as v

REAL_ROOT = Path(__file__).resolve().parent
CLEAN_SUITE_REPORT = '''----------------------------------------------------------------------
Ran 1476 tests in 10.000s

OK

Summary: total=1476 passed=1476 failed=0 errors=0 skipped=0 time=10.00s
'''
CLEAN_COVERAGE_REPORT = '''Name                                       Stmts   Miss  Cover
-------------------------------------------------------
TOTAL 13697 0 100%
'''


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
        return root, copy_record

    def run_gate_copy(self, root, dest):
        out = io.StringIO()
        env = {k: value for k, value in os.environ.items()
               if k not in ('NAROTH_SUITE_REPORT', 'NAROTH_COVERAGE_REPORT')}
        with patch.dict(os.environ, env, clear=True), patch.object(v, 'ROOT', root), \
                patch.object(v, 'DEST', dest), \
                patch.object(v, 'brain', return_value={'status':'pass'}), \
                patch.object(v, 'page', side_effect=lambda *args: {'status':'pass'}), \
                redirect_stdout(out):
            rc = v.main()
        return rc, json.loads(out.getvalue()), out.getvalue()

    def write_reports(self, root, suite=CLEAN_SUITE_REPORT, coverage=CLEAN_COVERAGE_REPORT):
        (root / 'docs' / 'suite-result.txt').write_text(suite)
        (root / 'docs' / 'coverage-summary.txt').write_text(coverage)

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
                              suite['errors'], suite['skipped']), (1476, 1476, 0, 0, 0))
            self.assertIn('Naroth suite: 1476 tests, 1476 passed, 0 failed, 0 errors, 0 skipped',
                          suite['summary'])
            self.assertIn('excluded by name', suite['excluded_ios_note'])
            self.assertIn('ios-companion/tests/test_offline_update.py::OfflineShellTests.test_previous_v05_updater_can_validate_patch',
                          suite['excluded_ios_skips'])
            self.assertIn('ios-companion/tests/test_updater.py::PreviousUpdaterCompatibilityTests.test_previous_published_updater_can_validate_new_release',
                          suite['excluded_ios_skips'])
            coverage = data['coverage']
            self.assertEqual(coverage['status'], 'pass')
            self.assertEqual((coverage['statements'], coverage['missed'], coverage['cover_percent']),
                             (13697, 0, 100.0))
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
             .replace('passed=1476', 'passed=1475').replace('skipped=0', 'skipped=1'),
             '1 skipped test(s); expected 0'),
            ('one errored test',
             CLEAN_SUITE_REPORT.replace('\nOK\n', '\nFAILED (errors=1)\n', 1)
             .replace('passed=1476', 'passed=1475').replace('errors=0', 'errors=1'),
             '1 error(s); expected 0'),
            ('one failed test',
             CLEAN_SUITE_REPORT.replace('\nOK\n', '\nFAILED (failures=1)\n', 1)
             .replace('passed=1476', 'passed=1475').replace('failed=0', 'failed=1'),
             '1 failed test(s); expected 0'),
            ('missing test from summary count',
             CLEAN_SUITE_REPORT.replace('passed=1476', 'passed=1475'),
             '1 test(s) missing from summary counts'),
            ('Ran line count mismatch',
             CLEAN_SUITE_REPORT.replace('Ran 1476 tests', 'Ran 1477 tests'),
             'Ran line reports 1477 tests but summary total is 1476'),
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
             CLEAN_COVERAGE_REPORT.replace('TOTAL 13697 0 100%', 'TOTAL 13697 1 99%'),
             'coverage has 1 missed statement(s); threshold allows 0', 1, 99.0),
            ('below threshold with zero missed',
             CLEAN_COVERAGE_REPORT.replace('TOTAL 13697 0 100%', 'TOTAL 13697 0 99%'),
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
            self.assertEqual(rc, 0)
            data = json.loads(dest.read_text())
            self.assertEqual(json.loads(out.getvalue()), data)
            self.assertEqual(data['format'], 'seth-verification-v1')
            self.assertEqual(data['brain']['status'], 'pass')
            self.assertEqual(data['website_home']['status'], 'pass')
            self.assertEqual(data['website_chat']['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
