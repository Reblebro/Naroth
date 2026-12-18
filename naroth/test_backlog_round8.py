import contextlib
import importlib
import io
import json
import os
import random
import runpy
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import activity_monitor
import arithmetic_lessons
import behavior
import calculation_audit
import calculation_construct
import collaboration_dashboard
import collaboration_mailbox
import collaboration_room
import context80
import dialogue84
import first_session
import grounded
import multiplicity99
import native_reason81
import native_repair94
import project_patch71
import run_full_suite
import runtime_profile
import second_session
import self_develop96
import self_evolve97
import self_handoff
import selfdev_policy97
import selfdev_supervisor97
import seth_code91
import synthesis65
from test_arithmetic_lessons23 import SOURCE, REF, SEED, LEARN, FINAL
from test_backlog_round7 import DOCKER_SCRIPT, make_repo, tool_env, write_tool
from pair_demo30 import source as calc_source, suite as calc_suite

ROOT = Path(__file__).resolve().parent
VALID_IMAGE = 'sha256:' + 'c' * 64


class ActivityMonitorTests(unittest.TestCase):
    def test_invalid_mailbox_receipt_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'mailbox-receipt.json').write_text(json.dumps({'format': 'seth-receipt-v1', 'replies': {}}))
            result = activity_monitor.snapshot(folder)
        self.assertEqual(result['mailbox-receipt.json']['state'], 'unavailable')


class ArithmeticLessonTests(unittest.TestCase):
    def test_synthesis_failure_raises_fit_error(self):
        source = 'def f(a, b):\n    return a - b\n'
        cases = [{'args': [2, 3], 'expected': 100}]
        with patch.object(arithmetic_lessons.synthesis, 'synthesize',
                          return_value={'completion': 'a - b', 'attempted': 1}):
            with self.assertRaisesRegex(RuntimeError, 'failed fit check'):
                arithmetic_lessons.fit_candidate(source, 'f', cases, (0, 1))

    def test_zero_new_example_budget_reports_case_limit(self):
        with patch.object(arithmetic_lessons, 'MAX_NEW', 0):
            result = arithmetic_lessons.teach(SOURCE, REF, SEED, LEARN, FINAL)
        self.assertEqual(result['status'], 'case_limit')
        self.assertEqual(len(result['rounds']), 1)
        self.assertGreater(result['rounds'][0]['learning_failures'], 0)
        self.assertNotIn('new_examples', result['rounds'][0])


class CalculationAuditAndConstructTests(unittest.TestCase):
    def test_combined_budget_exceeded(self):
        ref = calc_source('return a+b', 2)
        bad = calc_source('return a-b', 2)
        spec = calc_suite(ref, [-1, 0, 1], 2)
        with patch.object(calculation_audit.cr, 'MAX_DOMAIN_STEPS', 0):
            with self.assertRaisesRegex(ValueError, 'Combined audit budget exceeded'):
                calculation_audit.audit(ref, {'bad': bad}, spec, [[-1, 0, 1], [-1, 0, 1]])

    def test_pair_duplicate_and_unparseable_candidates_are_skipped(self):
        src = calc_source('x=a+2\ny=b+3\nreturn x+y', 2)
        ref = calc_source('return a*2-b*3', 2)
        fit = calc_suite(ref, [-6, -3, 0, 1, 4], 2)
        held = calc_suite(ref, [-8, -2, 2, 5, 9], 2)
        bad = 'def f(a, b):\n    return abs(a)\n'
        real_parse = calculation_construct.cr.parse
        bad_calls = []
        def parse(body, *args, **kwargs):
            if body == bad:
                bad_calls.append(body)
            return real_parse(body, *args, **kwargs)
        with patch.object(calculation_construct, 'replace_pair', return_value=bad), \
                patch.object(calculation_construct.cr, 'parse', side_effect=parse):
            result = calculation_construct.propose(src, fit, held, pair_limit=2048)
        self.assertEqual(result['status'], 'no_candidate')
        self.assertGreaterEqual(result['pair_attempts'], 2)
        self.assertEqual(len(bad_calls), 1)

    def test_unsupported_fallback_expression_is_reported(self):
        src = calc_source('x=a+2\ny=b+3\nreturn x+y', 2)
        ref = calc_source('return a*2-b*3', 2)
        fit = calc_suite(ref, [-6, -3, 0, 1, 4], 2)
        held = calc_suite(ref, [-8, -2, 2, 5, 9], 2)
        with patch.object(calculation_construct.synthesis, 'synthesize',
                          return_value={'completion': 'abs(a)', 'attempted': 3, 'stop': 'candidate'}):
            result = calculation_construct.propose(src, fit, held, limit=0, expression_fallback=True)
        self.assertEqual(result['fallback_status'], 'unsupported_candidate')
        self.assertIsNone(result['candidate'])


class CollaborationTests(unittest.TestCase):
    def test_dashboard_renders_frame_changes_and_programming_facts(self):
        data = {
            'diagnostics': {
                'current': {'lines': 12, 'matched_lines': 4, 'native_frames': {'parsed_native_frames': 2}},
                'frame_changes': [{'status': 'changed'}, {'status': 'unchanged'}],
                'run_changes': [{'status': 'unchanged'}, {'status': 'changed'}, {'status': 'changed'}],
            },
            'programming': {'totals': {'parsed': 4, 'files': 5, 'definitions': 6, 'call_sites': 7}},
        }
        raw = (json.dumps(data) + '\n').encode()
        document = collaboration_dashboard.page(data, raw).decode()
        self.assertIn('Changed frame signatures', document)
        self.assertIn('Changed contiguous frame runs', document)
        self.assertIn('Parsed source files', document)
        self.assertIn('4/5', document)
        self.assertIn('Syntactic call sites', document)
        self.assertIn('<b>7</b>', document)

    def test_publish_removes_temp_file_when_replace_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(collaboration_mailbox.os, 'replace', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    collaboration_mailbox.publish(folder, {'ok': True})
            self.assertEqual(list(folder.iterdir()), [])

    def test_mailbox_cli_entrypoint_failure_keeps_directory_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            inbox = folder / 'inbox.json'
            inbox.write_text('{}')
            old = sys.argv
            sys.argv = ['collaboration_mailbox.py', '--destination', str(folder), '--inbox', str(inbox)]
            try:
                with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
                    runpy.run_path(str(ROOT / 'collaboration_mailbox.py'), run_name='__main__')
            finally:
                sys.argv = old
            self.assertEqual(raised.exception.code, 1)
            self.assertFalse((folder / 'mailbox-receipt.json').exists())

    def test_room_local_health_parses_fake_systemctl_and_dropbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tools = base / 'bin'
            systemctl = write_tool(tools, 'systemctl', '''
import sys
args = sys.argv[1:]
if 'seth-mailbox.service' in args:
    print('ActiveState=inactive')
    print('Result=success')
    print('ExecMainExitTimestamp=1700000000')
else:
    print('ActiveState=active')
    print('Result=success')
    print('ExecMainExitTimestamp=0')
''')
            write_tool(tools, 'dropbox', '''
import os
print(os.environ.get('FAKE_DROPBOX_STATUS', ''))
''')
            self.assertTrue(systemctl.is_file())
            expected = [
                ('Up to date!', 'Up to date (local client)'),
                ('Syncing...', 'Syncing (local client)'),
                ('not running', 'Not running'),
                ('something else', 'Local status unconfirmed'),
            ]
            for raw, wanted in expected:
                with self.subTest(raw=raw), patch.dict(os.environ, tool_env(tools, FAKE_DROPBOX_STATUS=raw), clear=False):
                    status = collaboration_room.local_health()
                self.assertEqual(status['Website'], 'active')
                self.assertEqual(status['Last GitHub mailbox attempt'], 'success \u00b7 1700000000')
                self.assertEqual(status['Dropbox'], wanted)


class Dialogue84Tests(unittest.TestCase):
    def test_family_count_guards(self):
        with patch.object(dialogue84, 'DEV_WORDING', dialogue84.DEV_WORDING[:-1]):
            with self.assertRaisesRegex(ValueError, 'family count changed'):
                dialogue84.groups()
        with patch.object(dialogue84, 'PARAPHRASES', dialogue84.PARAPHRASES[:-1]):
            with self.assertRaisesRegex(ValueError, 'training family count changed'):
                dialogue84.groups()

    def test_conflicting_training_intent_guard(self):
        def fake_augmented():
            return [('hello', 1)], [], [], [], []
        replaced = (('hello',),) + dialogue84.PARAPHRASES[1:]
        with patch.object(dialogue84, 'augmented', fake_augmented), \
                patch.object(dialogue84, 'PARAPHRASES', replaced):
            with self.assertRaisesRegex(ValueError, 'conflicting training intent'):
                dialogue84.groups()

    def test_overlapping_evaluation_wording_guard(self):
        def fake_augmented():
            return [], [('hello', 1), ('HELLO', 1)], [], [], []
        with patch.object(dialogue84, 'augmented', fake_augmented):
            with self.assertRaisesRegex(ValueError, 'overlapping evaluation wording'):
                dialogue84.groups()


class GroundedTests(unittest.TestCase):
    def test_unparse_value_error_omits_entry(self):
        body = 'def f(x):\n    return x + 1\n'
        grounded.reference_catalog.cache_clear()
        try:
            with patch.object(grounded.ast, 'unparse', side_effect=ValueError('cannot print')):
                self.assertEqual(grounded.reference_catalog(body), ())
        finally:
            grounded.reference_catalog.cache_clear()


class MultiplicityContractTests(unittest.TestCase):
    def test_unknown_contract_kind_is_rejected_as_syntax_error(self):
        result = multiplicity99.grade({'kind': 'unknown'}, 'anything')
        self.assertEqual(result, {'correct': False, 'syntax': False, 'constraint': True, 'outcome': False})


class NativeReserveTests(unittest.TestCase):
    def test_reserve_module_points_frozen_evaluator_at_reserve_data(self):
        import cognition_eval97
        original = cognition_eval97.DATA
        sys.modules.pop('naroth_reserve98', None)
        try:
            module = importlib.import_module('naroth_reserve98')
            self.assertEqual(module.frozen.DATA, ROOT / 'naroth-broad-reserve-v2.json')
        finally:
            cognition_eval97.DATA = original
            sys.modules.pop('naroth_reserve98', None)


class NeuralEntryTests(unittest.TestCase):
    def test_neural77_script_entrypoint_trains_small_router(self):
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            sys.argv = ['neural77.py', '--steps', '50', '--out', 'router-out']
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    runpy.run_path(str(ROOT / 'neural77.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            report = json.loads((Path(tmp) / 'router-out' / 'report.json').read_text())
            self.assertTrue((Path(tmp) / 'router-out' / 'router.pt').is_file())
        self.assertEqual(report['steps'], 50)
        self.assertIn('test', report)


class NativeFixtureTests(unittest.TestCase):
    def test_reason_reply_rejects_unsupported_arithmetic_clause(self):
        result = native_reason81.reply('Start 1. Divide by zero. Give the answer.')
        self.assertEqual(result['status'], 'unsupported')
        self.assertFalse(result['verified'])
        self.assertFalse(result['neural'])

    def test_repair_fixture_generation_exhaustion(self):
        with patch.object(native_repair94.r, 'behavior', return_value=(1, [])):
            with self.assertRaisesRegex(ValueError, 'fixture generation exhausted'):
                native_repair94.fixture(__import__('random').Random(7), 'train', 1, 0)


class ProjectPatchGuardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'mathlib.py').write_text('def total(values):\n    return sum(valus)\n')
        (self.root / 'app.py').write_text('from mathlib import total\n')
        self.files = ['src/mathlib.py', 'app.py']
        cases = {'search': [{'args': [[1, 2]], 'expected': 3}, {'args': [[]], 'expected': 0}],
                 'validation': [{'args': [[5, -2]], 'expected': 3}, {'args': [[0, -3]], 'expected': -3}]}
        self.specs = {'mathlib.py:total': cases}

    def test_source_changed_during_analysis_is_rejected(self):
        original = project_patch71.triage.report

        def tampered(paths, specs):
            report = original(paths, specs)
            report['files'][0]['sha256'] = '0' * 64
            return report

        with patch.object(project_patch71.triage, 'report', side_effect=tampered):
            with self.assertRaisesRegex(ValueError, 'source changed during analysis'):
                project_patch71.plan(self.root, self.files, self.specs)

    def test_proposal_fingerprint_mismatch_is_rejected(self):
        with patch.object(project_patch71, 'patched', return_value=b'mutated'):
            with self.assertRaisesRegex(ValueError, 'proposal fingerprint mismatch'):
                project_patch71.plan(self.root, self.files, self.specs)

    def test_combined_repair_failed_verification_is_rejected(self):
        with patch.object(project_patch71, 'verify', return_value=False):
            with self.assertRaisesRegex(ValueError, 'combined repair failed verification'):
                project_patch71.plan(self.root, self.files, self.specs)


class SelfHandoffEdgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / 'private-root'
        self.root.mkdir()
        self.db = base / 'db.sqlite'
        import self_dossier as sd
        import self_plan as sp
        for name in sd.MODULES + sp.TESTS + sp.HELPERS:
            (self.root / name).write_text('# stub\n')
        self.body = '@decorator\ndef budget(x):\n    return x+1\n\ndef other():\n    return 2\n'
        self.test = ('import hardware as hw\nclass Tests:\n    def helper(self):\n        return hw.budget(2)\n'
                     '    def test_a(self):\n        self.helper()\n    def test_b(self):\n        self.helper()\n'
                     '    def test_other(self):\n        pass\n')
        (self.root / 'hardware.py').write_text(self.body)
        (self.root / 'test_runtime.py').write_text(self.test)
        self.k = sp.plan(self.db, sd.full_audit(self.db, self.root)['id'], 'hardware.py')['knowledge']

    def test_unavailable_helper_is_omitted(self):
        original = self_handoff.excerpt

        def only_target(name, body, symbol, evidence):
            if symbol != 'budget':
                raise ValueError('Definition exceeds excerpt budget')
            return original(name, body, symbol, evidence)

        with patch.object(self_handoff, 'excerpt', side_effect=only_target):
            result = self_handoff.export(self.db, self.k, 'budget')
        self.assertEqual(result['test_excerpts'], [])
        self.assertTrue(result['omitted_tests'])
        self.assertTrue(all(row['reason'] == 'definition unavailable or too large'
                            for row in result['omitted_tests']))

    def test_source_budget_omits_helper_excerpts(self):
        with patch.object(self_handoff, 'MAX_TOTAL', 0):
            result = self_handoff.export(self.db, self.k, 'budget')
        self.assertEqual(result['test_excerpts'], [])
        self.assertTrue(result['omitted_tests'])
        self.assertTrue(all(row['reason'] == 'source budget' for row in result['omitted_tests']))


class SynthesisEdgeTests(unittest.TestCase):
    def test_overflowing_intermediate_candidate_is_skipped(self):
        result = synthesis65.synthesize([((100,) * 16, 1234567), ((1,), 1234567)], max_steps=3)
        self.assertNotEqual(result['status'], 'candidate')
        self.assertIsNone(result['program'])


class SupervisorEdgeTests(unittest.TestCase):
    def test_terminate_ignores_process_already_gone(self):
        proc = MagicMock()
        proc.poll.return_value = None
        proc.pid = 4321
        proc.wait.side_effect = [subprocess.TimeoutExpired('child', 8), 0]
        with patch.object(selfdev_supervisor97.os, 'killpg', side_effect=[None, ProcessLookupError]) as kill:
            selfdev_supervisor97.terminate(proc)
        self.assertEqual([c.args for c in kill.call_args_list],
                         [(4321, selfdev_supervisor97.signal.SIGTERM),
                          (4321, selfdev_supervisor97.signal.SIGKILL)])
        self.assertEqual(proc.wait.call_count, 2)


class SuiteRunnerTests(unittest.TestCase):
    def test_missing_packages_reports_import_failure(self):
        with patch.object(run_full_suite.importlib, 'import_module', side_effect=ImportError('missing')):
            self.assertEqual(run_full_suite.missing_packages(), ['torch', 'numpy'])

    def test_main_missing_packages_returns_two(self):
        err = io.StringIO()
        with patch.object(run_full_suite, 'missing_packages', return_value=['torch']), \
                contextlib.redirect_stderr(err):
            self.assertEqual(run_full_suite.main(), 2)
        self.assertIn('Missing required test packages: torch', err.getvalue())
        self.assertIn('docs/test-requirements.txt', err.getvalue())

    def test_main_success_inserts_root_and_prints_summary(self):
        suite = object()
        result = types.SimpleNamespace(testsRun=3, failures=[], errors=[], skipped=[],
                                       wasSuccessful=lambda: True)
        runner = MagicMock()
        runner.run.return_value = result
        old_cwd = os.getcwd()
        self.addCleanup(lambda: os.chdir(old_cwd))
        root_text = str(run_full_suite.ROOT)
        out = io.StringIO()
        with patch.object(run_full_suite.sys, 'path', []), \
                patch.object(run_full_suite.unittest.defaultTestLoader, 'discover', return_value=suite) as discover, \
                patch.object(run_full_suite.unittest, 'TextTestRunner', return_value=runner), \
                contextlib.redirect_stdout(out):
            self.assertEqual(run_full_suite.main(), 0)
            self.assertEqual(sys.path[0], root_text)
        discover.assert_called_once_with(root_text, pattern='test_*.py', top_level_dir=root_text)
        runner.run.assert_called_once_with(suite)
        self.assertIn('Summary: total=3 passed=3 failed=0 errors=0 skipped=0', out.getvalue())


class SethCodeSandboxTests(unittest.TestCase):
    def test_sandbox_limits_timeout_and_directory_bind(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'scratch'
            root.mkdir()
            (root / '.git').mkdir()
            proc = MagicMock()
            proc.pid = 777
            proc.returncode = -9
            proc.wait.side_effect = [subprocess.TimeoutExpired('probe', 1), 0]
            with patch.object(seth_code91.shutil, 'which', return_value='/usr/bin/bwrap'), \
                    patch.object(seth_code91.os.path, 'islink', return_value=False), \
                    patch.object(seth_code91.subprocess, 'Popen', return_value=proc) as popen, \
                    patch.object(seth_code91.os, 'killpg', side_effect=ProcessLookupError) as kill, \
                    patch('resource.setrlimit') as setrlimit:
                result = seth_code91.sandbox_test(root, ['python3', '--version'], 1)
                limits = popen.call_args.kwargs['preexec_fn']
                limits()
            self.assertIn('--ro-bind', popen.call_args.args[0])
            self.assertIn('/bin', popen.call_args.args[0])
            self.assertEqual(result['status'], 'timeout')
            self.assertEqual(result['exit_code'], -9)
            kill.assert_called_once_with(777, seth_code91.signal.SIGKILL)
            self.assertEqual(setrlimit.call_args_list[0].args[0], __import__('resource').RLIMIT_FSIZE)
            self.assertEqual(setrlimit.call_args_list[1].args[0], __import__('resource').RLIMIT_CORE)

    def test_main_success_records_summary_with_fake_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tools = base / 'bin'
            write_tool(tools, 'docker', DOCKER_SCRIPT)
            repo = make_repo(base / 'repo', {'hardware.py': 'value = 1\n'})
            state = base / 'state'
            argv = ['self_develop96.py', 'run', '--repo', str(repo), '--state', str(state),
                    '--cycles', '1', '--rounds', '1', '--agent-seconds', '30']
            fixture = {'id': 'a' * 32, 'status': 'no_defect_in_approved_probes',
                       'production_activated': False}
            with patch.dict(os.environ, tool_env(tools, FAKE_DOCKER_IMAGE=VALID_IMAGE), clear=False), \
                    patch.object(self_develop96, 'cycle', return_value=fixture) as cycle, \
                    patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()) as out:
                rc = self_develop96.main()
            summary = json.loads((state / 'summary.json').read_text())
        self.assertEqual(rc, 0)
        self.assertEqual(cycle.call_count, 1)
        self.assertEqual(summary['cycles'], 1)
        self.assertEqual(summary['statuses'], ['no_defect_in_approved_probes'])
        self.assertTrue(summary['production_activated'] is False)
        self.assertIn('SUMMARY', out.getvalue())

    def test_evolve_main_records_completed_and_paused_summaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tools = base / 'bin'
            write_tool(tools, 'docker', DOCKER_SCRIPT)
            repo = base / 'repo'
            (repo / 'naroth').mkdir(parents=True)
            files = {'naroth/native.py': '# layout marker\n'}
            files.update({'naroth/' + n: (ROOT / n).read_text() for n in selfdev_policy97.VIEW})
            root = make_repo(repo, files)
            state = base / 'state'
            mapping = {}
            for probe in selfdev_policy97.PROBES:
                for row in probe.public + probe.hidden:
                    mapping[json.dumps(list(row[:3]))] = row[-1]
            env = tool_env(tools, FAKE_DOCKER_IMAGE=VALID_IMAGE, FAKE_OBSERVED=json.dumps(mapping))
            argv = ['self_evolve97.py', 'run', '--repo', str(root), '--state', str(state),
                    '--cycles', '1', '--session-seconds', '60', '--agent-seconds', '30']
            fixture = {'status': 'no_reproduced_public_defect'}
            with patch.dict(os.environ, env, clear=False), \
                    patch.object(self_evolve97, 'cycle', return_value=fixture) as cycle, \
                    patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()) as out:
                rc = self_evolve97.main()
            first = json.loads((state / 'summary.json').read_text())
            self.assertEqual(rc, 0)
            self.assertEqual(cycle.call_count, 1)
            self.assertEqual(first['statuses'], ['no_reproduced_public_defect'])
            self.assertTrue(first['all_probes_passed'])
            self.assertIn('SUMMARY97', out.getvalue())
            (state / 'pause').write_text('')
            with patch.dict(os.environ, env, clear=False), \
                    patch.object(self_evolve97, 'cycle') as paused_cycle, \
                    patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()) as out2:
                rc2 = self_evolve97.main()
            paused = json.loads((state / 'summary.json').read_text())
        self.assertEqual(rc2, 0)
        self.assertEqual(paused_cycle.call_count, 0)
        self.assertEqual(paused['cycles'], 0)
        self.assertTrue(paused['all_probes_passed'])
        self.assertIn('SUMMARY97', out2.getvalue())

    def test_create_removes_new_file_when_git_add_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(Path(tmp) / 'repo', {'calc.py': 'def add(a, b):\n    return a + b\n'})
            ws = seth_code91.Workspace(root)
            real_git = seth_code91.git

            def failing_git(path, *args):
                if 'add' in args:
                    raise RuntimeError('git add failed')
                return real_git(path, *args)

            with patch.object(seth_code91, 'git', side_effect=failing_git):
                with self.assertRaisesRegex(RuntimeError, 'git add failed'):
                    ws.dispatch({'tool': 'create', 'path': 'new_file.py', 'content': 'value = 1\n'})
            self.assertFalse((root / 'new_file.py').exists())
            self.assertEqual(ws.changed, set())


class DevelopmentEdgeTests(unittest.TestCase):
    def test_sandbox_malformed_receipt_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tools = base / 'bin'
            body = '''
import sys
args = sys.argv[1:]
if args and args[0] == 'run':
    print('SETH_CHECKS {not json', flush=True)
raise SystemExit(0)
'''
            write_tool(tools, 'docker', body)
            repo = base / 'repo'
            repo.mkdir()
            checks = base / 'checks'
            checks.mkdir()
            with patch.dict(os.environ, tool_env(tools), clear=False):
                result = self_develop96.sandbox(repo, checks, 'regression', VALID_IMAGE, timeout=2)
        self.assertEqual(result['status'], 'unavailable')
        self.assertIsNone(result['receipt'])
        self.assertIn('SETH_CHECKS {not json', result['output'])

    def test_scoped_workspace_test_dispatch_records_command_and_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tools = base / 'bin'
            write_tool(tools, 'docker', DOCKER_SCRIPT)
            root = make_repo(base / 'repo', {'native.py': '# layout marker\n', 'hardware.py': 'value = 1\n'})
            checks = base / 'checks'
            checks.mkdir()
            ws = self_develop96.ScopedWorkspace(root, checks, VALID_IMAGE)
            with patch.dict(os.environ, tool_env(tools, FAKE_DOCKER_IMAGE=VALID_IMAGE), clear=False):
                result = ws.dispatch({'tool': 'test', 'index': 0})
            self.assertEqual(result['status'], 'passed')
            self.assertEqual(result['command'], ['trusted-suite', 'regression'])
            self.assertEqual(result['patch_sha256'], seth_code91.sha(ws.patch()))
            self.assertEqual(ws.events[-1], result)

    def test_checked_patch_applies_and_returns_changed_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(Path(tmp) / 'repo', {'hardware.py': 'value = 1\n'})
            patch_text = ('--- a/hardware.py\n+++ b/hardware.py\n@@ -1 +1 @@\n'
                          '-value = 1\n+value = 2\n').encode()
            changed = self_develop96.checked_patch(root, root, patch_text)
            self.assertEqual(changed, ['hardware.py'])
            self.assertEqual((root / 'hardware.py').read_text(), 'value = 2\n')

    def test_scoped_agent_probe_test_records_probe_and_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tools = base / 'bin'
            write_tool(tools, 'docker', DOCKER_SCRIPT)
            repo = base / 'repo'
            (repo / 'naroth').mkdir(parents=True)
            files = {'naroth/native.py': '# layout marker\n'}
            files.update({'naroth/' + n: (ROOT / n).read_text() for n in selfdev_policy97.VIEW})
            root = make_repo(repo, files)
            probe = selfdev_policy97.BY_ID['meminfo-unit-integrity']
            ws = self_evolve97.ScopedAgent(root, probe, VALID_IMAGE)
            with patch.dict(os.environ, tool_env(tools, FAKE_DOCKER_IMAGE=VALID_IMAGE), clear=False):
                result = ws.dispatch({'tool': 'test', 'index': 1})
            self.assertEqual(result['command'], ['trusted', probe.id])
            self.assertEqual(result['probe'], probe.id)
            self.assertEqual(result['partition'], 'public')
            self.assertEqual(result['patch_sha256'], seth_code91.sha(ws.patch()))
            self.assertEqual(ws.events[-1], result)


class SessionEdgeTests(unittest.TestCase):
    def test_first_session_collect_captures_comprehension_error(self):
        with patch.object(first_session.practice, 'TASKS', ()), \
                patch.object(first_session, 'model_check', return_value={'forward_ok': True}), \
                patch.object(first_session.flow_brief, 'brief', side_effect=RuntimeError('broken')):
            report = first_session.collect()
        self.assertEqual(report['comprehension'], {'passed': False, 'error': 'RuntimeError'})
        self.assertEqual(report['status'], 'needs_review')

    def test_first_session_script_entrypoint_exits_with_report(self):
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            sys.argv = ['first_session.py']
            out = io.StringIO()
            try:
                with patch.object(first_session.practice, 'TASKS', ()), \
                        patch('native.load', side_effect=OSError('no native checkpoint')), \
                        contextlib.redirect_stdout(out):
                    with self.assertRaises(SystemExit) as raised:
                        runpy.run_path(str(ROOT / 'first_session.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
        report = json.loads(out.getvalue())
        self.assertEqual(report['format'], 'seth-first-session-v1')
        self.assertEqual(raised.exception.code, 0 if report['status'] == 'pass' else 1)

    def test_run_full_suite_script_entrypoint_exits_two_when_packages_missing(self):
        old_argv = sys.argv
        sys.argv = ['run_full_suite.py']
        err = io.StringIO()
        try:
            with patch.object(importlib, 'import_module', side_effect=ImportError('missing')), \
                    contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as raised:
                    runpy.run_path(str(ROOT / 'run_full_suite.py'), run_name='__main__')
        finally:
            sys.argv = old_argv
        self.assertEqual(raised.exception.code, 2)
        self.assertIn('Missing required test packages: torch, numpy', err.getvalue())

    def test_second_session_flow_error_is_recorded(self):
        with patch.object(second_session.fs, 'collect', return_value={'status': 'pass'}), \
                patch.object(second_session, 'run', return_value={
                    'report': {'status': 'domain_matched', 'proposal': {}},
                    'oracle_counts': {'total': 1, 'after': 1}}), \
                patch.object(second_session.flow_brief, 'brief', side_effect=RuntimeError('broken')):
            report = second_session.collect()
        self.assertTrue(all(row['passed'] for row in report['repairs']))
        self.assertTrue(report['comprehension'])
        self.assertTrue(all(row['error'] == 'RuntimeError' for row in report['comprehension']))
        self.assertEqual(report['status'], 'needs_review')


class Context80EdgeTests(unittest.TestCase):
    def test_unknown_problem_kind_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unknown task'):
            context80.problem(random.Random(1), 'unknown', 0, 9)


class CrashFramesEntryTests(unittest.TestCase):
    def test_cli_input_error_exits_two(self):
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            sys.argv = ['crash_frames.py', str(Path(tmp) / 'missing.log')]
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    with self.assertRaises(SystemExit) as raised:
                        runpy.run_path(str(ROOT / 'crash_frames.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
        self.assertEqual(raised.exception.code, 2)
        self.assertEqual(json.loads(out.getvalue())['status'], 'input_error')


class LocalVerificationEntryTests(unittest.TestCase):
    def test_script_entrypoint_writes_verification_report(self):
        import http.client
        class Response:
            status = 200
            def read(self, limit):
                return b'<html id="chat-form">'
        class Connection:
            def __init__(self, *args, **kwargs): pass
            def request(self, *args, **kwargs): pass
            def getresponse(self): return Response()
            def close(self): pass
        fake = subprocess.CompletedProcess([], 0, b'30\n', b'')
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            os.chdir(temp)
            sys.argv = ['local_verification66.py']
            out = io.StringIO()
            try:
                with patch.object(Path, 'home', return_value=temp), \
                        patch.object(subprocess, 'run', return_value=fake), \
                        patch.object(http.client, 'HTTPConnection', Connection), \
                        contextlib.redirect_stdout(out):
                    with self.assertRaises(SystemExit) as raised:
                        runpy.run_path(str(ROOT / 'local_verification66.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            written = json.loads((temp / '.local/share/seth-updates/verification.json').read_text())
        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(written['format'], 'seth-verification-v1')
        self.assertEqual(written['brain']['status'], 'pass')
        self.assertEqual(written['website_home']['status'], 'pass')
        self.assertEqual(written['website_chat']['status'], 'pass')


class SelfdevScriptTests(unittest.TestCase):
    def test_historical_wrapper_runs_allowed_script_only(self):
        old_argv = sys.argv
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            base.mkdir()
            script = Path(tmp) / 'selfdev_import97.py'
            script.write_text('print("IMPORTED", __name__)\n')
            out = io.StringIO()
            try:
                with patch.object(sys, 'path', list(sys.path)), \
                        contextlib.redirect_stdout(out):
                    sys.argv = ['selfdev_historical97.py', str(base), str(script)]
                    runpy.run_path(str(ROOT / 'selfdev_historical97.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
            self.assertEqual(out.getvalue().strip(), 'IMPORTED __main__')
            bad = Path(tmp) / 'other.py'
            bad.write_text('print("BAD")\n')
            try:
                with patch.object(sys, 'path', list(sys.path)):
                    sys.argv = ['selfdev_historical97.py', str(base), str(bad)]
                    with self.assertRaisesRegex(ValueError, 'unsupported script'):
                        runpy.run_path(str(ROOT / 'selfdev_historical97.py'), run_name='__main__')
            finally:
                sys.argv = old_argv

    def test_behavior_worker_reports_valid_and_rejects_invalid_observation(self):
        cases = ROOT / 'cases.json'
        self.assertFalse(cases.exists())
        script = ROOT / 'selfdev_behavior97.py'
        try:
            cases.write_text(json.dumps({'requests': [['json', 'dumps', [1]]]}))
            out = io.StringIO()
            with patch.object(os, 'dup2'), patch.object(sys, 'path', list(sys.path)), \
                    contextlib.redirect_stdout(out):
                runpy.run_path(str(script), run_name='__main__')
            line = [x for x in out.getvalue().splitlines() if x.startswith('SETH_CHECKS ')][-1]
            receipt = json.loads(line[12:])
            self.assertEqual(receipt['observed'], ['1'])
            self.assertEqual(receipt['suite'], 'regression')
            self.assertTrue(receipt['passed'])
            cases.write_text(json.dumps({'requests': [['math', 'isqrt', [9]]]}))
            with patch.object(os, 'dup2'), patch.object(sys, 'path', list(sys.path)):
                with self.assertRaisesRegex(ValueError, 'invalid observation'):
                    runpy.run_path(str(script), run_name='__main__')
        finally:
            cases.unlink(missing_ok=True)

    def test_harness_runs_cases_and_prints_receipt(self):
        cases = ROOT / 'cases.json'
        self.assertFalse(cases.exists())
        script = ROOT / 'selfdev_harness97.py'
        config = {'regression': False, 'rows': [['json', 'dumps', [1], '1']]}
        out = io.StringIO()
        err = io.StringIO()
        try:
            cases.write_text(json.dumps(config))
            with patch.object(os, 'dup2'), patch.object(sys, 'path', list(sys.path)), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as raised:
                    runpy.run_path(str(script), run_name='__main__')
        finally:
            cases.unlink(missing_ok=True)
        lines = [x for x in out.getvalue().splitlines() if x.startswith('SETH_CHECKS ')]
        receipt = json.loads(lines[-1][12:])
        self.assertFalse(bool(raised.exception.code))
        self.assertEqual(receipt, {'suite': 'regression', 'tests': 2, 'passed': True})

    def test_runtime_profile_main_tunes_and_records_real_profile(self):
        result = {'fingerprint': 'fixture', 'selected': {'backend': 'cpu', 'threads': 2},
                  'results': [], 'repeats': 1, 'prompts': 1, 'scope': 'fixture'}
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            argv = ['runtime_profile.py', 'runtime-tune', '--profile', str(temp / 'profile.json'),
                    '--record-topic', 'Runtime Topic', '--db', str(temp / 'db.sqlite')]
            out = io.StringIO()
            with patch.object(runtime_profile, 'tune', return_value=result) as tune, \
                    patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out):
                runtime_profile.main()
            payload = json.loads(out.getvalue())
            self.assertEqual(payload['waypoint']['topic'], 'Runtime Topic')
            self.assertIsInstance(payload['waypoint']['checkpoint'], int)
            self.assertTrue((temp / 'db.sqlite').is_file())
            self.assertEqual(tune.call_count, 1)

    def test_candidate_demo25_entrypoint_compares_old_and_new_memory(self):
        out, files = LocalScriptEdgeTests('test_demo_entrypoints').run_script(
            'candidate_demo25.py', str(ROOT / 'lesson_memory.py'))
        report = json.loads(files['self-development-v25.json'])
        self.assertEqual(report['summary']['tasks'], 13)
        self.assertEqual(report['summary']['solved'], 10)
        self.assertTrue(report['summary']['integrity'])
        self.assertIn('tasks', json.loads(out))

    def test_topic_benchmark_entrypoint_uses_small_real_fixture(self):
        import retrieval_curriculum
        item = retrieval_curriculum.build(1, 62397, 'check_')[0]
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            sys.argv = ['topic_benchmark.py']
            out = io.StringIO()
            try:
                with patch.object(retrieval_curriculum, 'build', return_value=[item]), \
                        contextlib.redirect_stdout(out):
                    runpy.run_path(str(ROOT / 'topic_benchmark.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            result = json.loads((Path(tmp) / 'topic-benchmark.json').read_text())
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['correct'], 1)
        self.assertEqual(result['references'], 1)


class LocalScriptEdgeTests(unittest.TestCase):
    def run_script(self, name, *args):
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            os.chdir(tmp)
            out = io.StringIO()
            sys.argv = [name, *args]
            original_write = Path.write_text
            def redirected(path, data, *a, **k):
                target = Path(tmp) / path.name if path.parent.resolve() == ROOT else path
                return original_write(target, data, *a, **k)
            try:
                with patch.object(Path, 'write_text', redirected), contextlib.redirect_stdout(out):
                    runpy.run_path(str(ROOT / name), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            files = {p.name: p.read_text() for p in Path(tmp).iterdir() if p.is_file()}
            return out.getvalue(), files

    def test_lesson_demo23_and_demo24_entrypoints(self):
        out, files = self.run_script('lesson_demo23.py')
        self.assertIn('self-development-v23.json', files)
        self.assertEqual(json.loads(out)['tasks'], 13)
        out, files = self.run_script('lesson_demo24.py')
        report = json.loads(files['self-development-v25.json'])
        self.assertEqual(report['summary']['tasks'], 13)
        self.assertEqual(report['summary']['solved'], 10)
        self.assertTrue(report['summary']['integrity'])

    def test_demo_entrypoints(self):
        out, files = self.run_script('flow_demo39.py')
        flow39 = json.loads(files['flow-benchmark-v39.json'])
        self.assertEqual(flow39['total'], 120)
        out, files = self.run_script('maintenance_demo19.py')
        demo19 = json.loads(files['self-development-v19.json'])
        self.assertTrue(demo19['integrity_ok'])
        out, files = self.run_script('review_demo22.py')
        demo22 = json.loads(files['self-development-v22.json'])
        self.assertEqual(demo22['summary']['tasks'], 24)
        out, _ = self.run_script('loop_review32.py', str(ROOT))
        rows = json.loads(out)
        self.assertEqual(len(rows), 8)

    def test_flow_demo40_reports_unsupported_previous_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            wrapper = temp / 'previous_wrapper.py'
            wrapper.write_text('import function_flow as real\n'
                               'def analyze(src, entry):\n'
                               '    if " if " in src or "\\n    if " in src:\n'
                               '        raise ValueError("unsupported generated fixture")\n'
                               '    return real.analyze(src, entry)\n')
            run_dir = temp / 'run'
            run_dir.mkdir()
            old_argv = sys.argv
            old_cwd = os.getcwd()
            os.chdir(run_dir)
            sys.argv = ['flow_demo40.py', str(wrapper)]
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    runpy.run_path(str(ROOT / 'flow_demo40.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            report = json.loads((run_dir / 'flow-benchmark-v40.json').read_text())
        self.assertEqual(report['total'], 120)
        self.assertLess(report['before_supported'], 120)
        self.assertEqual(report['after_supported'], 120)

    def test_benchmark_and_speed_storage_entrypoints(self):
        out, files = self.run_script('benchmark.py', str(ROOT / 'seed' / 'best.pt'))
        self.assertIn('step', out)
        out, files = self.run_script('speed_benchmark11.py', 'storage', '--source', str(ROOT),
                                     '--output', 'speed.json')
        data = json.loads(files['speed.json'])
        self.assertEqual(data['files'], 600)
        self.assertTrue(data['integrity']['ok'])
        self.assertGreater(data['revisions'], 0)

    def test_strength_and_refinement15_benchmark_entrypoints(self):
        out, files = self.run_script('strength_benchmark.py', str(ROOT / 'seed' / 'best.pt'),
                                     '--output', 'strength.json')
        result = json.loads(files['strength.json'])
        self.assertEqual(result[0]['groups']['plain']['total'], len(__import__('benchmark').CASES))
        self.assertGreater(result[0]['groups']['reference']['correct'], 0)
        out, files = self.run_script('refinement15_benchmark.py', '--output', 'refinement15.json')
        data = json.loads(files['refinement15.json'])
        self.assertEqual(data['groups']['plain']['total'], len(__import__('benchmark').CASES))
        self.assertGreater(data['timing']['requests'], 0)

    def test_retrieval_benchmark_entrypoint_with_one_real_case(self):
        import retrieval_curriculum
        item = retrieval_curriculum.build(1, 62397, 'check_')[0]
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            sys.argv = ['retrieval_benchmark.py', str(ROOT / 'seed' / 'best.pt'),
                        '--output', str(Path(tmp) / 'result.json')]
            out = io.StringIO()
            try:
                with patch.object(retrieval_curriculum, 'build', return_value=[item]), \
                        contextlib.redirect_stdout(out):
                    runpy.run_path(str(ROOT / 'retrieval_benchmark.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            result = json.loads((Path(tmp) / 'result.json').read_text())
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['total'], 1)
        self.assertEqual(result[0]['grounded'], 1)

    def test_verification_demo20_entrypoint_redirects_report(self):
        original = Path.write_text
        old_argv = sys.argv
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            target = temp / 'self-development-v20.json'
            def redirected(path, data, *args, **kwargs):
                actual = target if path == ROOT / 'self-development-v20.json' else path
                return original(actual, data, *args, **kwargs)
            os.chdir(temp)
            sys.argv = ['verification_demo20.py']
            out = io.StringIO()
            try:
                with patch.object(Path, 'write_text', redirected), contextlib.redirect_stdout(out):
                    runpy.run_path(str(ROOT / 'verification_demo20.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            report = json.loads(target.read_text())
        self.assertTrue(report['integrity_ok'])
        self.assertGreater(report['modules'], 0)
        self.assertGreater(report['file_review_case_opportunities'], 0)

    def test_refinement_benchmark_entrypoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'source.zip'
            import zipfile
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('src/game-expedition.cpp', '// witness pose\nint main(){return 0;}\n')
                z.writestr('README.md', 'witness pose\n')
            old_argv = sys.argv
            old_cwd = os.getcwd()
            os.chdir(tmp)
            sys.argv = ['refinement_benchmark.py', str(archive)]
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    runpy.run_path(str(ROOT / 'refinement_benchmark.py'), run_name='__main__')
            finally:
                sys.argv = old_argv
                os.chdir(old_cwd)
            result = json.loads(out.getvalue())
            self.assertEqual(result['indexed'], 2)
            self.assertIn('src/game-expedition.cpp', result['search_spaced_identifier'])


if __name__ == '__main__':
    unittest.main()
