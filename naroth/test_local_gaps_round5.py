"""Real local behavior tests for remaining reachable helper and guard gaps."""
import ast
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import activity_monitor
import approve_language88
import behavior
import calculation_construct
import collaboration_mailbox
import local_verification66
import native
import native_chat_adapter
import native_growth73
import praxis100
import project_logs
import project_patch71
import self_develop96
import self_evolve97
import selfdev_policy97
import selfdev_supervisor97
import seth_code91
import synthesis65
import topics
import workflow


class ActivityMonitorEvidenceTests(unittest.TestCase):
    def test_snapshot_describe_and_collect_real_report_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / 'reports'
            folder.mkdir()
            os.mkfifo(folder / 'mailbox-receipt.json')
            valid_report = json.dumps({'format': 'seth-report-bridge-v1', 'project': 'anubis'}).encode()
            oversized = valid_report + b' ' * (activity_monitor.MAX_BYTES + 1 - len(valid_report))
            self.assertEqual(len(oversized), activity_monitor.MAX_BYTES + 1)
            (folder / 'anubis.json').write_bytes(oversized)
            (folder / 'scale.json').write_text('[]')
            raw = json.dumps({'format': 'seth-build-report-v1', 'project': 'scale-build',
                              'diagnostics': {'matched_lines': 7}, 'reported_exit_code': 3}).encode()
            (folder / 'scale-build.json').write_bytes(raw)
            snapshot = activity_monitor.snapshot(folder)
            self.assertEqual(snapshot, {
                'mailbox-receipt.json': {'state': 'unavailable'},
                'anubis.json': {'state': 'unavailable'},
                'scale.json': {'state': 'unavailable'},
                'scale-build.json': {'state': 'present', 'sha': hashlib.sha256(raw).hexdigest(),
                                     'diagnostics': 7, 'exit_code': 3}})
            db = base / 'activity.sqlite'
            activity_monitor.collect(folder, db, 1800)
            text = activity_monitor.describe(activity_monitor.history(db)[0])
            self.assertIn('scale-build: present | 7 diagnostic lines | exit 3', text)
            self.assertIn('mailbox-receipt: unavailable', text)

            other = base / 'other'
            other.mkdir()
            receipt = json.dumps({'format': 'seth-receipt-v1',
                                  'replies': [{'status': 'ok'}, {'status': 'missing'}, {}]}).encode()
            (other / 'mailbox-receipt.json').write_bytes(receipt)
            (other / 'scale.json').write_text(json.dumps(
                {'format': 'seth-report-bridge-v1', 'project': 'wrong'}))
            snapshot = activity_monitor.snapshot(other)
            self.assertEqual(snapshot['mailbox-receipt.json'],
                             {'state': 'present', 'sha': hashlib.sha256(receipt).hexdigest(),
                              'replies': 1, 'missing': 1})
            self.assertEqual(snapshot['anubis.json'], {'state': 'missing'})
            self.assertEqual(snapshot['scale.json'], {'state': 'unavailable'})
            self.assertEqual(snapshot['scale-build.json'], {'state': 'missing'})
            db2 = base / 'changes.sqlite'
            activity_monitor.collect(other, db2, 1800)
            (other / 'mailbox-receipt.json').write_text(json.dumps(
                {'format': 'seth-receipt-v1', 'replies': [{'status': 'ok'}]}))
            activity_monitor.collect(other, db2, 1860)
            row = activity_monitor.history(db2)[0]
            self.assertEqual(row[1], 2)
            self.assertEqual(json.loads(row[2]), {'mailbox-receipt.json': 1})
            text = activity_monitor.describe(row)
            self.assertIn('Report changes: mailbox-receipt (1)', text)
            self.assertIn('mailbox-receipt: present | 1 OK, 0 missing', text)


class CollaborationMailboxLocalTests(unittest.TestCase):
    def test_read_file_report_summary_inbox_schema_and_publish_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fifo = base / 'pipe'
            os.mkfifo(fifo)
            with self.assertRaisesRegex(ValueError, 'not a regular file'):
                collaboration_mailbox.read_file(fifo)
            big = base / 'big.json'
            big.write_bytes(b'x' * (collaboration_mailbox.LIMIT + 1))
            with self.assertRaisesRegex(ValueError, 'file too large'):
                collaboration_mailbox.read_file(big)
            good = base / 'good.json'
            good.write_bytes(b'{"ok": true}\n')
            self.assertEqual(collaboration_mailbox.read_file(good), b'{"ok": true}\n')
            with self.assertRaisesRegex(ValueError, 'unknown report format'):
                collaboration_mailbox.report_summary(b'{"format":"bad","project":"scale"}', 'scale')
            with self.assertRaisesRegex(ValueError, 'invalid inbox schema'):
                collaboration_mailbox.respond(b'{"format":"bad","requests":[]}', base)
            with self.assertRaisesRegex(ValueError, 'unsupported output name'):
                collaboration_mailbox.publish(base, {}, 'other.json')

    def test_main_rejects_bad_destination_and_preserves_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dest = base / 'dest'
            dest.mkdir()
            existing = dest / 'mailbox-receipt.json'
            existing.write_text('previous receipt\n')
            bad = base / 'bad-inbox.json'
            bad.write_text(json.dumps({'format': 'bad', 'requests': []}))
            err = io.StringIO()
            argv = ['collaboration_mailbox.py', '--destination', str(dest), '--inbox', str(bad)]
            with patch.object(sys, 'argv', argv), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as raised:
                    collaboration_mailbox.main()
            self.assertEqual(raised.exception.code, 1)
            self.assertEqual(err.getvalue(), 'Mailbox poll failed; previous receipt retained.\n')
            self.assertEqual(existing.read_text(), 'previous receipt\n')
            valid = base / 'valid-inbox.json'
            valid.write_text(json.dumps({'format': 'seth-inbox-v1',
                                         'requests': [{'id': 'ping-1', 'action': 'ping'}]}))
            not_dir = base / 'not-a-directory'
            not_dir.write_text('file')
            err = io.StringIO()
            argv = ['collaboration_mailbox.py', '--destination', str(not_dir), '--inbox', str(valid)]
            with patch.object(collaboration_mailbox, 'respond', wraps=collaboration_mailbox.respond) as respond:
                with patch.object(sys, 'argv', argv), contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as raised:
                        collaboration_mailbox.main()
            self.assertEqual(raised.exception.code, 1)
            self.assertEqual(err.getvalue(), 'Mailbox poll failed; previous receipt retained.\n')
            respond.assert_not_called()
            self.assertEqual(not_dir.read_text(), 'file')


class TopicRefreshTests(unittest.TestCase):
    def test_refresh_reports_removed_registered_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            db = base / 'topics.sqlite'
            root = base / 'project'
            root.mkdir()
            (root / 'a.py').write_text('x = 1\n')
            topics.create(db, 'Topic')
            indexed = topics.register(db, 'Topic', root)
            self.assertEqual(indexed['changed'], 1)
            shutil.rmtree(root)
            result = topics.refresh(db, 'Topic')
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]['root'], str(root.resolve()))
            self.assertIn('No such file or directory', result[0]['error'])


class SethCodeLocalTests(unittest.TestCase):
    def test_paths_workspace_files_search_and_ollama_initialization(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            repo.mkdir()
            (repo / 'src').mkdir()
            (repo / 'src/a.py').write_text('needle = 1\n')
            (repo / '.env').write_text('secret\n')
            (repo / 'gone.txt').write_text('needle = 2\n')
            seth_code91.git(repo, 'init')
            seth_code91.git(repo, 'add', '.')
            seth_code91.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                            'commit', '-m', 'initial')
            (repo / 'gone.txt').unlink()
            self.assertEqual(seth_code91.prefix_value('src/'), 'src')
            self.assertEqual(seth_code91.prefix_value(''), '')
            with self.assertRaisesRegex(ValueError, 'invalid relative path'):
                seth_code91.relpath(12)
            ws = seth_code91.Workspace(repo)
            self.assertNotIn('.env', ws.files())
            self.assertEqual(ws.files('src/'), ['src/a.py'])
            ws.edit_allowed('src/a.py')
            ws.changed = {f'file{i}.py' for i in range(seth_code91.MAX_FILES)}
            with self.assertRaisesRegex(ValueError, 'changed-file budget exhausted'):
                ws.edit_allowed('extra.py')
            with self.assertRaisesRegex(ValueError, 'unknown tool'):
                ws.dispatch({'tool': 'bogus'})
            searched = ws.dispatch({'tool': 'search', 'query': 'needle'})
            self.assertEqual(searched['matches'],
                             [{'path': 'src/a.py', 'line': 1, 'text': 'needle = 1'}])
            self.assertEqual(searched['scanned'], 1)
            self.assertFalse(searched['truncated'])
            with self.assertRaisesRegex(ValueError, 'invalid model name'):
                seth_code91.Ollama('bad model!')
            ollama = seth_code91.Ollama('qwen3.5:9b-codex-32k', context=8192, timeout=300)
            self.assertEqual((ollama.model, ollama.context, ollama.timeout),
                             ('qwen3.5:9b-codex-32k', 8192, 300))


class LocalHelperGuardTests(unittest.TestCase):
    def test_self_develop_source_layout_and_sandbox_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            real = base / 'real'
            real.mkdir()
            (real / 'native.py').write_text('# marker\n')
            root = base / 'repo'
            root.mkdir()
            (root / 'naroth').symlink_to(real, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'symlink source directory'):
                self_develop96.source_dir(root)
            checks = base / 'checks'
            checks.mkdir()
            plain = base / 'plain'
            plain.mkdir()
            valid_image = 'sha256:' + 'a' * 64
            with self.assertRaisesRegex(ValueError, 'unknown approved test'):
                self_develop96.sandbox(plain, checks, 'unknown', valid_image)
            with self.assertRaisesRegex(ValueError, 'image must be digest-bound'):
                self_develop96.sandbox(plain, checks, 'regression', 'bad')
            comma = base / 'a,b' / 'project'
            comma.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, 'unsupported mount path'):
                self_develop96.sandbox(comma, checks, 'regression', valid_image)

    def test_native_growth_bounds_and_supervisor_budget_and_auth(self):
        old = native.Seth(context=8, dim=8, heads=2, layers=1)
        for kwargs in ({'extra_layers': 0}, {'extra_layers': 5},
                       {'extra_layers': 1, 'context_factor': 3}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, 'bounded growth'):
                native_growth73.grow(old, **kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            state = base / 'state'
            state.mkdir()
            sparse = state / 'large'
            with sparse.open('wb') as handle:
                handle.truncate(selfdev_supervisor97.MAX_STATE + 1)
            self.assertEqual(selfdev_supervisor97.usage(state),
                             selfdev_supervisor97.MAX_STATE + 1)
            sparse.unlink()
            (state / 'small').write_bytes(b'12345')
            self.assertEqual(selfdev_supervisor97.usage(state), 5)
            config = base / 'config.json'
            original = dict(format=selfdev_supervisor97.FORMAT, enabled=True,
                            repo=str(base / 'repo'), state=str(state), profile='laptop',
                            session_seconds=180, daily_seconds=360, cycles=1)
            config.write_text(json.dumps(original))
            config.chmod(0o600)
            self.assertTrue(selfdev_supervisor97.authorized(config, original, state))
            (state / 'pause').touch()
            self.assertFalse(selfdev_supervisor97.authorized(config, original, state))
            (state / 'pause').unlink()
            self.assertFalse(selfdev_supervisor97.authorized(base / 'missing.json', {}, state))

    def test_native_adapter_busy_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('launch.sh', 'run59.py', 'manifest-v59.json',
                         'expression59.pt', 'body59.pt', 'v54.pt', 'v55.pt'):
                (root / name).write_bytes(b'fixture')
            with patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                with native_chat_adapter.LOCK:
                    result = native_chat_adapter.reply(
                        'write a function f(x, y) that computes a complicated checksum')
            self.assertEqual(result, {'model': native_chat_adapter.MODEL, 'status': 'busy',
                                      'answer': 'Native Seth is processing another request.',
                                      'verified': False, 'neural': False})
            self.assertFalse(native_chat_adapter.LOCK.locked())

    def test_praxis_guard_evaluation_code_rows_and_grading(self):
        row = praxis100.code_row('sub request', 3, 2, 'sub')
        self.assertEqual(row['answer'], 'x*3-2')
        self.assertEqual(row['inputs'], [-7, -2, 0, 3, 11])
        self.assertEqual(row['expected'], [-23, -8, -2, 7, 31])
        self.assertIs(praxis100.guard_eval('len(items) >= 3', {'items': [1, 2, 3]}), True)
        self.assertIs(praxis100.guard_eval('len(items) >= 3', {'items': [1, 2]}), False)
        with self.assertRaisesRegex(ValueError, 'guard syntax'):
            praxis100.guard_eval('1 < 2', {})
        invalid = {'kind': 'guard', 'inputs': [{'v': [1, 2, 3]}], 'expected': [True]}
        self.assertEqual(praxis100.grade(invalid, '1 < 2'),
                         {'correct': False, 'syntax': False, 'constraint': False, 'outcome': False})
        valid = praxis100.guard_row('guard request', 3, 'x')
        self.assertEqual(praxis100.grade(valid, valid['answer']),
                         {'correct': True, 'syntax': True, 'constraint': True, 'outcome': True})

    def test_synthesis_helpers_and_calculation_construct_loop_guard(self):
        self.assertEqual(synthesis65.checked_output(100), 100)
        with self.assertRaisesRegex(ValueError, 'unsupported output'):
            synthesis65.checked_output('text')
        with self.assertRaisesRegex(ValueError, 'unknown operation'):
            synthesis65.step('unknown', [])
        self.assertEqual(synthesis65.source(('map:double',)),
                         'def f(values):\n    xdata = list(values)\n'
                         '    xdata = [x * 2 for x in xdata]\n    return xdata\n')
        self.assertEqual(synthesis65.run(('map:double',), [1, 2]), (2, 4))
        fit = {'function': 'f', 'cases': [{'args': [1, 2], 'expected': -1}]}
        held = {'function': 'f', 'cases': [{'args': [2, 3], 'expected': -1}]}
        with self.assertRaisesRegex(ValueError, 'Loop mode must be boolean'):
            calculation_construct.propose('def f(a, b):\n    return a - b\n',
                                          fit, held, literal_loops=1)

    def test_project_patch_identifier_and_current_guard(self):
        with self.assertRaisesRegex(ValueError, 'invalid identifier edit'):
            project_patch71.patched(b'values', [{'start': 0, 'end': 6, 'old': 'values',
                                                 'new': 'not valid'}])
        self.assertEqual(project_patch71.patched(
            b'values', [{'start': 0, 'end': 6, 'old': 'values', 'new': 'other'}]), b'other')
        with tempfile.TemporaryDirectory() as tmp:
            bundle = {'format': 'seth-patch-bundle-v1', 'patch': '',
                      'patch_sha256': hashlib.sha256(b'').hexdigest(), 'revisions': None}
            self.assertFalse(project_patch71.current(Path(tmp), bundle))
            self.assertFalse(project_patch71.current(Path(tmp), {'format': 'other'}))

    def test_behavior_interpret_and_cli_errors(self):
        node = ast.parse('max(1)', mode='eval').body
        with self.assertRaisesRegex(behavior.Unsupported, 'Unsupported expression'):
            behavior.interpret(node, {})
        with tempfile.TemporaryDirectory() as tmp:
            err = io.StringIO()
            argv = ['behavior.py', '--db', str(Path(tmp) / 'behavior.sqlite'),
                    'behavior-show', '999']
            with patch.object(sys, 'argv', argv), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as raised:
                    behavior.main()
            self.assertEqual(raised.exception.code, 2)
            self.assertEqual(err.getvalue(), 'Unknown behavior run\n')

    def test_workflow_watch_emits_real_error_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            emitted = []
            workflow.watch(Path(tmp) / 'workflow.sqlite', 999, interval=5, cycles=1,
                           emit=emitted.append)
            self.assertEqual(emitted, [{'workflow': 999, 'status': 'error',
                                        'error': 'Unknown workflow 999'}])

    def test_self_evolve_type_suffix_mutations_recompile(self):
        source = (Path(self_evolve97.ROOT) / 'project_logs.py').read_text()
        probe = selfdev_policy97.BY_ID['python-builtins-errors']
        options = list(self_evolve97.mutations(source, probe))
        self.assertEqual([name for name, _ in options],
                         ['class-suffix:Error(?=:)', 'class-suffix:Error'])
        by_name = dict(options)
        strict = by_name['class-suffix:Error(?=:)']
        general = by_name['class-suffix:Error']
        self.assertNotEqual(strict, general)
        self.assertEqual(strict.count('(?:Exception|Error(?=:))'), 1)
        self.assertEqual(general.count('(?:Exception|Error)'), 1)
        for revised in (strict, general):
            self.assertNotEqual(revised, source)
            self.assertIn('(?:Exception|Error', revised)
            compile(revised, '<candidate>', 'exec')

    def test_local_verification_unavailable_paths(self):
        self.assertEqual(local_verification66.page('/', b'<html'), {'status': 'unavailable'})
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(local_verification66, 'ROOT', Path(tmp) / 'missing'):
                self.assertEqual(local_verification66.brain(), {'status': 'unavailable'})

    def test_seth_code_main_rejects_invalid_budget_and_test_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            out = base / 'out'
            for extra, expected in (([], 'invalid run budget'),
                                    (['--test', '   '], 'invalid test list')):
                with self.subTest(expected=expected):
                    argv = ['seth_code91.py', '--repo', str(base), '--goal', 'inspect code',
                            '--rounds', '0' if not extra else '1', '--out', str(out), *extra]
                    err = io.StringIO()
                    with patch.object(sys, 'argv', argv), contextlib.redirect_stderr(err):
                        with self.assertRaises(SystemExit) as raised:
                            seth_code91.main()
                    self.assertEqual(raised.exception.code, 2)
                    self.assertIn(expected, err.getvalue())
                    self.assertFalse(out.exists())

    def test_self_develop_safe_state_and_approve_language_output_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / 'source'
            source.mkdir()
            (source / 'native.py').write_text('# marker\n')
            link = base / 'link'
            link.symlink_to(base / 'missing', target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'symlink experiment state'):
                self_develop96.safe_state(source, link)
            with self.assertRaisesRegex(ValueError, 'experiment storage must be separate'):
                self_develop96.safe_state(source, source / 'state')
            blocked = base / 'blocked'
            blocked.write_text('file')
            with self.assertRaisesRegex(ValueError, 'invalid state directory'):
                self_develop96.safe_state(source, blocked)
            resolved_source, state = self_develop96.safe_state(source, base / 'state')
            self.assertEqual(resolved_source, source.resolve())
            self.assertEqual(state, (base / 'state').resolve())
            self.assertTrue(state.is_dir())
            candidate = base / 'candidate.pt'
            candidate.write_bytes(b'checkpoint')
            out = base / 'approved'
            out.mkdir()
            err = io.StringIO()
            argv = ['approve_language88.py', '--candidate', str(candidate), '--out', str(out)]
            with patch.object(sys, 'argv', argv), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as raised:
                    approve_language88.main()
            self.assertEqual(raised.exception.code, 2)
            self.assertIn('output directory already exists', err.getvalue())

    def test_project_logs_post_open_race_and_mid_read_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fifo = base / 'pipe.log'
            os.mkfifo(fifo)
            regular = base / 'regular.txt'
            regular.write_text('ok\n')
            regular_stat = os.stat(regular)
            with patch.object(project_logs.os, 'lstat', return_value=regular_stat):
                with self.assertRaisesRegex(ValueError, 'only regular text files are accepted'):
                    project_logs.read_log(fifo)
            changing = base / 'changing.log'
            changing.write_text('error: first\n')
            start_size = changing.stat().st_size
            appended = b'error: second\n'
            real_fstat = os.fstat
            calls = []

            def fstat(fd):
                info = real_fstat(fd)
                calls.append(info.st_size)
                if len(calls) == 1:
                    with changing.open('ab') as handle:
                        handle.write(appended)
                return info

            with patch.object(project_logs.os, 'fstat', side_effect=fstat):
                with self.assertRaisesRegex(ValueError, 'log changed during reading'):
                    project_logs.read_log(changing)
            self.assertEqual(calls, [start_size, start_size + len(appended)])


if __name__ == '__main__':
    unittest.main()
