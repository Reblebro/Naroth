import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import atlas
import native
import native_chat_adapter as adapter
import native_growth73
import release_updater
import self_develop96 as d
import self_dossier as sd
import self_evolve97 as e
import self_plan as sp
import self_review as sr
import self_verify as sv
import topics


def git_fixture(base, files=None):
    root = base / 'repo'
    src = root / 'naroth'
    src.mkdir(parents=True)
    (src / 'native.py').write_text('# layout marker\n')
    for name, body in (files or {}).items():
        (src / name).write_text(body)
    d.git(root, 'init')
    d.git(root, 'add', '.')
    d.git(root, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
          'commit', '-m', 'fixture')
    return root


class ControllerLocalPathTests(unittest.TestCase):
    def test_self_develop_main_records_missing_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = git_fixture(base)
            state = base / 'state'
            empty = base / 'empty-bin'
            empty.mkdir()
            argv = ['self_develop96.py', 'run', '--repo', str(root), '--state', str(state),
                    '--cycles', '1', '--rounds', '1', '--agent-seconds', '30']
            buf = io.StringIO()
            with patch.object(sys, 'argv', argv), patch.dict(os.environ, {'PATH': str(empty)}), \
                    contextlib.redirect_stdout(buf):
                rc = d.main()
            self.assertEqual(rc, 2)
            report = json.loads((state / 'last.json').read_text())
            self.assertEqual(report['status'], 'infrastructure_unavailable')
            self.assertEqual(report['baseline'], d.oid(root))
            self.assertTrue(report['error'])
            self.assertFalse(report['production_activated'])
            self.assertIsInstance(report['waypoint_checkpoint'], int)
            self.assertTrue((state / 'waypoints.sqlite').is_file())
            self.assertTrue((state / 'origin.json').is_file())
            self.assertIn('CYCLE ', buf.getvalue())
            buf = io.StringIO()
            with patch.object(sys, 'argv', argv), patch.dict(os.environ, {'PATH': str(empty)}), \
                    contextlib.redirect_stdout(buf):
                rc = d.main()
            self.assertEqual(rc, 2)
            self.assertEqual(json.loads((state / 'last.json').read_text())['status'],
                             'infrastructure_unavailable')

    def test_self_evolve_main_records_missing_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = git_fixture(base)
            state = base / 'state'
            empty = base / 'empty-bin'
            empty.mkdir()
            argv = ['self_evolve97.py', 'run', '--repo', str(root), '--state', str(state),
                    '--cycles', '1', '--session-seconds', '60', '--agent-seconds', '30']
            buf = io.StringIO()
            with patch.object(sys, 'argv', argv), patch.dict(os.environ, {'PATH': str(empty)}), \
                    contextlib.redirect_stdout(buf):
                rc = e.main()
            self.assertEqual(rc, 2)
            receipt = json.loads((state / 'last.json').read_text())
            self.assertEqual(receipt['status'], 'infrastructure_unavailable')
            self.assertEqual(receipt['baseline'], d.oid(root))
            self.assertTrue(receipt['error'])
            self.assertFalse(receipt['production_activated'])
            self.assertIsInstance(receipt['waypoint_checkpoint'], int)
            self.assertTrue((state / 'origin.json').is_file())
            self.assertTrue((state / 'waypoints.sqlite').is_file())
            self.assertIn('BLOCKED ', buf.getvalue())

    def test_resume_marks_interrupted_experiment(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = git_fixture(base)
            state = base / 'state'
            state.mkdir()
            ident = 'a' * 32
            d.atomic(state / 'active.json', {'id': ident, 'baseline': d.oid(root), 'target': 'x'})
            e.resume(root, state)
            self.assertFalse((state / 'active.json').exists())
            receipt = json.loads((state / 'last.json').read_text())
            self.assertEqual(receipt['status'], 'interrupted')
            self.assertEqual(receipt['interrupted_experiment'], ident)
            self.assertEqual(receipt['baseline'], d.oid(root))
            self.assertIsInstance(receipt['waypoint_checkpoint'], int)

    def test_checked_patch_rejects_metadata_untracked_and_invalid_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = git_fixture(base, {'hardware.py': 'value = 1\n'})

            def clone(name):
                candidate = base / name
                d.make_clone(root, candidate)
                return candidate

            def patch_for(change):
                with tempfile.TemporaryDirectory() as work_tmp:
                    work = Path(work_tmp) / 'work'
                    d.make_clone(root, work)
                    change(work / 'naroth' / 'hardware.py')
                    return d.code.git(work, 'diff', '--binary', 'HEAD', '--')

            candidate = clone('meta')
            patch = patch_for(lambda path: os.chmod(path, 0o755))
            with self.assertRaisesRegex(ValueError, 'file metadata change'):
                d.checked_patch(root, candidate, patch)
            self.assertTrue((candidate / 'naroth' / 'hardware.py').stat().st_mode & 0o111)

            candidate = clone('untracked')
            with tempfile.TemporaryDirectory() as work_tmp:
                work = Path(work_tmp) / 'work'
                d.make_clone(root, work)
                (work / 'naroth' / 'hardware.py').write_text('value = 2\n')
                (work / 'naroth' / 'extra.py').write_text('extra = 1\n')
                d.git(work, 'add', '-N', '--', 'naroth/extra.py')
                patch = d.code.git(work, 'diff', '--binary', 'HEAD', '--')
            with self.assertRaisesRegex(ValueError, 'untracked candidate content'):
                d.checked_patch(root, candidate, patch)
            self.assertEqual((candidate / 'naroth' / 'hardware.py').read_text(), 'value = 2\n')
            self.assertEqual((candidate / 'naroth' / 'extra.py').read_text(), 'extra = 1\n')

            candidate = clone('syntax')
            patch = patch_for(lambda path: path.write_text('value = (\n'))
            with self.assertRaises(SyntaxError):
                d.checked_patch(root, candidate, patch)
            self.assertEqual((candidate / 'naroth' / 'hardware.py').read_text(), 'value = (\n')

    def test_grow_rejects_context_shrink(self):
        old = native.Seth(context=513, dim=8, heads=2, layers=1)
        with self.assertRaisesRegex(ValueError, 'context cannot shrink'):
            native_growth73.grow(old, extra_layers=1, context_factor=1)

    def test_self_evolve_mutations_skip_invalid_regex_source(self):
        probe = e.policy.BY_ID['python-traceback']
        src = "import re\nEXCEPTION = re.compile(r'(?P<bad')\n"
        self.assertEqual(list(e.mutations(src, probe)), [])


class MaintenanceGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / 'app'
        self.root.mkdir()
        self.db = self.base / 'db.sqlite'
        for name in sd.MODULES + sp.TESTS + sp.HELPERS:
            (self.root / name).write_text('# stub\n')
        (self.root / 'native.py').write_text('import hardware\n')
        (self.root / 'hardware.py').write_text('def budget(x):\n    return x * 2\n')
        (self.root / 'runtime_profile.py').write_text('import native\n')
        (self.root / 'test_runtime.py').write_text('import runtime_profile\n')
        (self.root / 'test_hardware_refactor.py').write_text('import hardware\n')
        (self.root / 'test_synthesis17.py').write_text('from compare17 import sample\n')
        (self.root / 'compare17.py').write_text('import native\n')

    def write(self, name, body):
        (self.root / name).write_text(body)

    def audit(self):
        return sd.full_audit(self.db, self.root)['id']

    def plan(self, target='hardware.py'):
        return sp.plan(self.db, self.audit(), target)

    def test_impact_unknown_target(self):
        with self.assertRaisesRegex(ValueError, 'Unknown target module'):
            sp.impact({'a': []}, 'missing.py')

    def test_plan_target_parse_error(self):
        self.write('hardware.py', 'def budget(:\n')
        audit = self.audit()
        with self.assertRaisesRegex(ValueError, 'Target source cannot be parsed'):
            sp.plan(self.db, audit, 'hardware.py')

    def record(self, kid):
        return json.loads(topics.read_knowledge(self.db, kid)['body'])

    def test_check_rejects_duplicate_plan_scope(self):
        p = self.plan()
        record = self.record(p['knowledge'])
        names = record['source_scope']
        record['source_scope'] = [names[0], names[0], *names[1:]]
        with topics.dbopen(self.db, True) as db:
            sha = topics.put_blob(db, sr.encode(record))
            db.execute('UPDATE knowledge SET digest=? WHERE id=?', (sha, p['knowledge']))
        with self.assertRaisesRegex(ValueError, 'Invalid maintenance plan scope'):
            sp.check(self.db, p['knowledge'])

    def test_review_rejects_baseline_revision_mismatch(self):
        p = self.plan()
        record = self.record(p['knowledge'])
        name = record['source_scope'][0]
        old = record['evidence'][name]['revision']
        with topics.dbopen(self.db, True) as db:
            new = db.execute('INSERT INTO revisions(root,path,digest) SELECT root,path,digest FROM revisions WHERE id=?',
                             (old,)).lastrowid
            record['evidence'][name]['revision'] = new
            db.execute('UPDATE knowledge_evidence SET revision=? WHERE knowledge=? AND revision=?',
                       (new, p['knowledge'], old))
            sha = topics.put_blob(db, sr.encode(record))
            db.execute('UPDATE knowledge SET digest=? WHERE id=?', (sha, p['knowledge']))
        self.write('hardware.py', 'def budget(x):\n    return x * 3\n')
        after = self.audit()
        with self.assertRaisesRegex(ValueError, 'Maintenance plan baseline mismatch'):
            sp.review_delta(self.db, p['knowledge'], after)

    def test_verify_load_plan_rejects_unknown_and_invalid_scope(self):
        p = self.plan()
        with topics.dbopen(self.db, True) as db:
            with self.assertRaisesRegex(ValueError, 'Unknown or corrupted maintenance plan'):
                sv.load_plan(db, 999999)
        record = self.record(p['knowledge'])
        names = record['source_scope']
        record['source_scope'] = [names[0], names[0], *names[1:]]
        with topics.dbopen(self.db, True) as db:
            sha = topics.put_blob(db, sr.encode(record))
            db.execute('UPDATE knowledge SET digest=? WHERE id=?', (sha, p['knowledge']))
            with self.assertRaisesRegex(ValueError, 'Invalid plan scope'):
                sv.load_plan(db, p['knowledge'])

    def test_dossier_archived_body_mismatch_and_missing_audit(self):
        audit_id = self.audit()
        with topics.dbopen(self.db) as db:
            audit = sr.get_row(db, audit_id)
            bad = dict(audit)
            bad['root'] = str(self.root) + '-other'
            with self.assertRaisesRegex(ValueError, 'Archived revision does not match'):
                sd.archived_body(db, bad, 'hardware.py')
        fresh = self.base / 'fresh.sqlite'
        topics.create(fresh, 'Topic')
        with self.assertRaisesRegex(ValueError, 'No self-audit recorded'):
            sd.dossier(fresh, 1)

    def test_verify_load_plan_rejects_foreign_evidence_and_missing_links(self):
        p = self.plan()
        record = self.record(p['knowledge'])
        record['evidence']['foreign.py'] = dict(record['evidence'][record['source_scope'][0]])
        with topics.dbopen(self.db, True) as db:
            sha = topics.put_blob(db, sr.encode(record))
            db.execute('UPDATE knowledge SET digest=? WHERE id=?', (sha, p['knowledge']))
            with self.assertRaisesRegex(ValueError, 'Invalid evidence scope'):
                sv.load_plan(db, p['knowledge'])
        p = self.plan()
        record = self.record(p['knowledge'])
        revision = record['evidence'][record['source_scope'][0]]['revision']
        with topics.dbopen(self.db, True) as db:
            db.execute('DELETE FROM knowledge_evidence WHERE knowledge=? AND revision=?', (p['knowledge'], revision))
            with self.assertRaisesRegex(ValueError, 'Maintenance evidence links mismatch'):
                sv.load_plan(db, p['knowledge'])


class AdapterWorkshopProcessTests(unittest.TestCase):
    REQUIRED = ('launch.sh', 'run59.py', 'manifest-v59.json', 'expression59.pt',
                'body59.pt', 'v54.pt', 'v55.pt')

    def workshop(self, base, script, reply):
        root = base / 'workshop'
        root.mkdir()
        for name in self.REQUIRED:
            (root / name).write_bytes(b'fixture\n')
        (root / 'launch.sh').write_text(script)
        (root / 'reply.json').write_text(reply)
        return root

    def test_reply_parses_real_workshop_success_and_guards(self):
        message = 'write a function f(x, y) that adds numbers'
        self.assertIsNotNone(adapter.prompt_for(message))
        self.assertIsNone(adapter.symbolic_for(message))
        prompt = adapter.prompt_for(message)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = self.workshop(base, '#!/bin/bash\nprintf "%s\\n" "$1"\ncat reply.json\n',
                                 json.dumps({'completion': 'x + y\n', 'method': 'body59'}))
            with patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                answer = adapter.reply(message)
            self.assertEqual(answer['status'], 'suggestion')
            self.assertEqual(answer['answer'], prompt + 'x + y\n')
            self.assertEqual(answer['method'], 'body59')
            self.assertTrue(answer['neural'])
            self.assertTrue(answer['syntax_only'])
            self.assertIsInstance(answer['elapsed_ms'], int)
            self.assertFalse(adapter.LOCK.locked())

            (root / 'reply.json').write_text(json.dumps({'completion': ' '}))
            with patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                abstained = adapter.reply(message)
            self.assertEqual(abstained['status'], 'abstained')
            self.assertIsNone(abstained['neural'])

            (root / 'reply.json').write_text(json.dumps({'completion': 'x' * 5000}))
            with patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                oversized = adapter.reply(message)
            self.assertEqual(oversized['status'], 'error')

            (root / 'reply.json').write_text('{bad json')
            with patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                malformed = adapter.reply(message)
            self.assertEqual(malformed['status'], 'error')

            (root / 'reply.json').write_text('[]')
            with patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                non_object = adapter.reply(message)
            self.assertEqual(non_object['status'], 'error')

            (root / 'launch.sh').write_text('#!/bin/bash\necho wrong-prefix\n')
            with patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                bad_prefix = adapter.reply(message)
            self.assertEqual(bad_prefix['status'], 'error')

            (root / 'launch.sh').write_text('#!/bin/bash\nexec sleep 5\n')
            with patch.object(adapter, 'TIMEOUT', 0.2), \
                    patch.dict(os.environ, {'SETH_NATIVE_CHAT_DIR': str(root)}):
                timed_out = adapter.reply(message)
            self.assertEqual(timed_out['status'], 'timeout')
            self.assertFalse(adapter.LOCK.locked())


class ReleaseLocalGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.raw = _zip_bytes()

    def test_channel_and_asset_schema_guards(self):
        with self.assertRaisesRegex(ValueError, 'invalid update announcement'):
            release_updater.channel({'format': 'seth-update-v1', 'version': 'v0.57'})
        base = {'draft': False, 'prerelease': False, 'tag_name': 'v0.57beta', 'assets': []}
        self.assertIsNone(release_updater.asset(base, 57))
        base['tag_name'] = 'v0.57'
        self.assertIsNone(release_updater.asset(base, 57))
        asset = {'name': 'Seth-Native-v0.57.zip', 'id': 42, 'size': len(self.raw),
                 'digest': 'sha256:' + 'a' * 64}
        valid = {**base, 'assets': [asset]}
        self.assertEqual(release_updater.asset(valid, 57), dict(asset, tag='v0.57'))
        self.assertIsNone(release_updater.asset({**valid, 'draft': True}, 57))
        self.assertIsNone(release_updater.asset({**valid, 'prerelease': True}, 57))
        bad = dict(asset, digest='sha256:' + 'g' * 64)
        self.assertIsNone(release_updater.asset({**valid, 'assets': [bad]}, 57))
        bad = dict(asset, digest=None)
        self.assertIsNone(release_updater.asset({**valid, 'assets': [bad]}, 57))
        bad = dict(asset, id=0)
        self.assertIsNone(release_updater.asset({**valid, 'assets': [bad]}, 57))
        bad = dict(asset, size=0)
        self.assertIsNone(release_updater.asset({**valid, 'assets': [bad]}, 57))

    def test_gh_json_size_and_json_parse(self):
        too_large = subprocess.CompletedProcess([], 0, stdout=b'x' * (1024 * 1024 + 1))
        with patch.object(release_updater.subprocess, 'run', return_value=too_large):
            with self.assertRaisesRegex(ValueError, 'metadata too large'):
                release_updater.gh_json('endpoint')
        valid = subprocess.CompletedProcess([], 0, stdout=b'{"ok": 1}')
        with patch.object(release_updater.subprocess, 'run', return_value=valid):
            self.assertEqual(release_updater.gh_json('endpoint'), {'ok': 1})

    def test_atomic_json_removes_temp_after_replace_failure(self):
        target = self.root / 'status.json'
        target.mkdir()
        with self.assertRaises(OSError):
            release_updater.atomic_json(target, {'state': 'x'})
        self.assertTrue(target.is_dir())
        self.assertEqual(list(self.root.glob('.status-*')), [])

    def test_download_local_validation_and_file_limit_callback(self):
        target = self.root / 'package.zip'
        with patch.object(release_updater.subprocess, 'run') as run:
            run.side_effect = lambda args, **kw: (kw['stdout'].write(b'notzip'),
                                                  subprocess.CompletedProcess(args, 0))[1]
            with self.assertRaisesRegex(ValueError, 'not a bounded ZIP archive'):
                release_updater.download('fixed', target, '0' * 64, 6)
        self.assertFalse(target.exists())

        with patch.object(release_updater.subprocess, 'run') as run:
            run.side_effect = lambda args, **kw: (kw['stdout'].write(self.raw),
                                                  subprocess.CompletedProcess(args, 0))[1]
            with self.assertRaisesRegex(ValueError, 'asset size mismatch'):
                release_updater.download('fixed', target, '0' * 64, len(self.raw) + 1)
        self.assertFalse(target.exists())

        limits = []

        def fake_transfer(args, **kw):
            kw['preexec_fn']()
            kw['stdout'].write(self.raw)
            return subprocess.CompletedProcess(args, 0)

        with patch.object(release_updater.subprocess, 'run', side_effect=fake_transfer), \
                patch.object(release_updater.resource, 'setrlimit',
                             side_effect=lambda kind, value: limits.append((kind, value))):
            self.assertEqual(release_updater.download('fixed', target), 'downloaded')
        self.assertEqual(limits, [(release_updater.resource.RLIMIT_FSIZE,
                                   (release_updater.MAX, release_updater.MAX))])
        self.assertEqual(target.read_bytes(), self.raw)

    def test_stage_source_local_guards(self):
        target = self.root / 'source.zip'
        target.symlink_to(self.root / 'secret')
        with self.assertRaisesRegex(ValueError, 'unexpected symlink'):
            release_updater.stage_source('a' * 40, target)
        target.unlink()

        target.write_bytes(self.raw)
        target.with_name(target.name + '.verified.json').write_text('{bad')
        with patch.object(release_updater.subprocess, 'run') as run:
            run.side_effect = subprocess.CalledProcessError(1, 'git')
            with self.assertRaises(subprocess.CalledProcessError):
                release_updater.stage_source('a' * 40, target)
            run.assert_called_once()
        self.assertEqual(target.read_bytes(), self.raw)

        def fake_git(args, **kw):
            if 'rev-parse' in args:
                return subprocess.CompletedProcess(args, 0, stdout='a' * 40)
            if 'archive' in args:
                kw['preexec_fn']()
                kw['stdout'].write(b'notzip')
            return subprocess.CompletedProcess(args, 0)

        limits = []
        with patch.object(release_updater.subprocess, 'run', side_effect=fake_git), \
                patch.object(release_updater.resource, 'setrlimit',
                             side_effect=lambda kind, value: limits.append((kind, value))):
            with self.assertRaisesRegex(ValueError, 'invalid source archive'):
                release_updater.stage_source('a' * 40, target.with_name('fresh.zip'))
        self.assertEqual(limits, [(release_updater.resource.RLIMIT_FSIZE,
                                   (release_updater.MAX, release_updater.MAX))])
        self.assertFalse(target.with_name('fresh.zip').exists())

    def test_poll_announcement_archive_and_error_branches(self):
        announcement = {'format': 'seth-update-v1', 'version': 'v0.57', 'commit': 'a' * 40}
        bad_envelope = {'content': __import__('base64').b64encode(
            json.dumps(announcement).encode()).decode()}
        with patch.object(release_updater, 'gh_json', return_value=bad_envelope):
            self.assertEqual(release_updater.poll(self.root, 57), 1)
        status = json.loads((self.root / 'status.json').read_text())
        self.assertEqual(status['state'], 'check failed')
        self.assertEqual(status['error'], 'ValueError')

        def envelope(version='v0.57'):
            data = {'format': 'seth-update-v1', 'version': version, 'commit': 'a' * 40}
            return {'encoding': 'base64', 'type': 'file',
                    'content': __import__('base64').b64encode(json.dumps(data).encode()).decode()}

        no_assets = {'draft': False, 'prerelease': False, 'tag_name': 'v0.57', 'assets': []}
        with patch.object(release_updater, 'gh_json', side_effect=[envelope(), no_assets]):
            self.assertEqual(release_updater.poll(self.root, 57), 0)
        self.assertEqual(json.loads((self.root / 'status.json').read_text())['state'], 'no newer announcement')

        def bad_stage(commit, target):
            target.write_bytes(b'notzip')
            return 'downloaded via Git'

        with patch.object(release_updater, 'gh_json',
                          side_effect=[envelope(), subprocess.CalledProcessError(1, 'gh')]), \
                patch.object(release_updater, 'stage_source', side_effect=bad_stage):
            self.assertEqual(release_updater.poll(self.root, 56), 1)
        self.assertEqual(json.loads((self.root / 'status.json').read_text())['state'], 'check failed')

        with patch.object(release_updater, 'gh_json', side_effect=subprocess.CalledProcessError(2, 'gh')):
            self.assertEqual(release_updater.poll(self.root, 56), 1)
        status = json.loads((self.root / 'status.json').read_text())
        self.assertEqual(status['state'], 'check failed')
        self.assertEqual(status['exit_code'], 2)

    def test_module_entrypoint_reports_missing_gh(self):
        root = self.root / 'cli'
        empty = self.root / 'empty-bin'
        empty.mkdir()
        argv = ['release_updater.py', '--installed', 'v0.57', '--directory', str(root)]
        buf = io.StringIO()
        with patch.object(sys, 'argv', argv), patch.dict(os.environ, {'PATH': str(empty)}), \
                contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as raised:
                runpy.run_path(release_updater.__file__, run_name='__main__')
        self.assertEqual(raised.exception.code, 1)
        status = json.loads((root / 'status.json').read_text())
        self.assertEqual(status['state'], 'check failed')
        self.assertIn('checked_utc', status)


class SmallLocalGuardTests(unittest.TestCase):
    def test_dialogue85_local_bounds(self):
        import dialogue85
        model = native.Seth(context=64, dim=16, heads=2, layers=1)
        with self.assertRaisesRegex(ValueError, 'training row exceeds context'):
            dialogue85.row('hello', 'Hello!', 4)
        with self.assertRaisesRegex(ValueError, 'cannot shrink context'):
            dialogue85.extend(model, 32)
        with self.assertRaisesRegex(ValueError, 'prompt exceeds context'):
            dialogue85.generate_batch(model, ['x' * 200], limit=1)

    def test_function_flow_invalid_source(self):
        import function_flow
        with self.assertRaisesRegex(ValueError, 'Invalid source'):
            function_flow.analyze('def f(:', 'f')

    def test_reading_trace_cli(self):
        import reading_trace
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'sample.py'
            src.write_text('def f(a):\n    b = a + 1\n    return b\n')
            buf = io.StringIO()
            with patch.object(sys, 'argv', ['reading_trace.py', str(src)]), \
                    contextlib.redirect_stdout(buf):
                runpy.run_path(reading_trace.__file__, run_name='__main__')
            out = json.loads(buf.getvalue())
            self.assertEqual(out['function'], 'f')
            self.assertFalse(out['executed'])
            self.assertEqual(out['returned']['kind'], 'operation')
            self.assertEqual(out['returned']['name'], 'add')

    def test_project_logs_cli_entrypoint(self):
        import project_logs
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'app.log'
            log.write_text('error: boom\n')
            buf = io.StringIO()
            with patch.object(sys, 'argv', ['project_logs.py', str(log)]), \
                    contextlib.redirect_stdout(buf):
                with self.assertRaises(SystemExit) as raised:
                    runpy.run_path(project_logs.__file__, run_name='__main__')
            self.assertEqual(raised.exception.code, 0)
            out = json.loads(buf.getvalue())
            self.assertEqual(out['format'], project_logs.FORMAT)
            self.assertGreaterEqual(out['current']['matched_lines'], 1)

    def test_workflow_watch_keyboard_interrupt(self):
        import workflow
        buf = io.StringIO()
        with patch.object(workflow, 'watch', side_effect=KeyboardInterrupt), \
                patch.object(sys, 'argv', ['workflow.py', 'workflow-watch', '1']), \
                contextlib.redirect_stdout(buf):
            workflow.main()
        self.assertIn('Stopped. Committed checkpoints are preserved.', buf.getvalue())

    def test_topics_wiki_dispatch(self):
        import wiki
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'topics.sqlite'
            topics.create(db, 'Topic')
            calls = []
            with patch.object(wiki, 'serve', side_effect=lambda path, port: calls.append((path, port))), \
                    patch.object(sys, 'argv', ['topics.py', '--db', str(db), 'wiki', '--port', '9876']):
                topics.main()
            self.assertEqual(calls, [(db, 9876)])

    def test_composition_guards(self):
        import composition63
        self.assertIsNone(composition63.suggest(None))
        self.assertIsNone(composition63.suggest('x' * 1025))
        long_name = 'calc_' + 'a' * 1000
        long_prompt = '# sum of (a) and (a)\ndef ' + long_name + '(a):\n    return '
        self.assertGreater(len(long_prompt), 1024)
        self.assertIsNotNone(composition63.HEADER.fullmatch(long_prompt))
        self.assertIsNone(composition63.suggest(long_prompt))
        self.assertIsNone(composition63.suggest('# sum of (a\ndef calc(a):\n    return '))
        nested = 'a'
        for _ in range(9):
            nested = f'sum of ({nested}) and (a)'
        self.assertIsNone(composition63.suggest(f'# {nested}\ndef calc(a):\n    return '))
        self.assertIsNone(composition63.suggest('# sum of (a) and (b) extra\ndef calc(a, b):\n    return '))

    def test_atlas_snapshot_and_cli_errors(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            empty = base / 'empty.sqlite'
            sqlite3.connect(empty).close()
            with self.assertRaisesRegex(ValueError, 'not been initialized'):
                with atlas.snapshot(empty):
                    pass
            db = base / 'atlas.sqlite'
            topics.create(db, 'Topic')
            for argv in (
                ['atlas.py', '--db', str(db), 'atlas-topic', 'Missing'],
                ['atlas.py', '--db', str(db), 'atlas-where', '0' * 64],
                ['atlas.py', '--db', str(db), 'atlas-delta', '1', '2'],
            ):
                buf = io.StringIO()
                with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(buf):
                    with self.assertRaises(SystemExit) as raised:
                        atlas.main()
                    self.assertEqual(raised.exception.code, 2)

    def test_calculation_audit_and_exercise_guards(self):
        import calculation_audit
        import calculation_exercise
        src = 'def f(a,b):\n    return a-b\n'
        fit = {'function': 'f', 'cases': [{'args': [1, 2], 'expected': 3}]}
        held = {'function': 'f', 'cases': [{'args': [4, 5], 'expected': 9}]}
        with self.assertRaisesRegex(ValueError, 'Invalid alternative name or source'):
            calculation_audit.audit(src, {'': src}, fit, [[0, 1], [0, 1]])
        with self.assertRaisesRegex(ValueError, 'Suite function mismatch'):
            calculation_exercise.exercise(src, fit, {**held, 'function': 'g'}, src, [[0], [0]])
        with self.assertRaisesRegex(ValueError, 'Reference arity mismatch'):
            calculation_exercise.exercise(src, fit, held, 'def f(a):\n    return a\n', [[0], [0]])

    def test_arithmetic_lessons_main_rejects_bad_domains(self):
        import arithmetic_lessons
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src = base / 'source.py'; src.write_text('def f(a,b):\n    return a-b\n')
            ref = base / 'reference.py'; ref.write_text('def f(a,b):\n    return a+b\n')
            seed = base / 'seed.json'
            seed.write_text(json.dumps({'function': 'f', 'cases': [{'args': [1, 2], 'expected': 3}]}))
            domains = base / 'domains.json'
            domains.write_text(json.dumps({'learning_axes': [[1], [2]]}))
            argv = ['arithmetic_lessons.py', 'arithmetic-lesson', str(src), str(ref), str(seed), str(domains)]
            with patch.object(sys, 'argv', argv):
                with self.assertRaisesRegex(ValueError, 'Specify learning_axes and final_axes'):
                    arithmetic_lessons.main()

    def test_boundary_search_records_gate_exception(self):
        import boundary_search72
        class BrokenGate:
            def verify(self, *args):
                raise RuntimeError('gate failed')
        results = boundary_search72.search(BrokenGate())
        self.assertEqual(results['comprehension_length']['outcome'], 'boundary')
        self.assertEqual(results['comprehension_length']['observed'], 'exception:RuntimeError')

    def test_code_gate_rejects_unsupported_syntax(self):
        import ast
        import code_gate69
        node = ast.parse('lambda x: x', mode='eval').body
        with self.assertRaisesRegex(ValueError, 'unsupported syntax'):
            code_gate69.evaluate(node, {'a': 1}, [10])

    def test_fast_decode_sampled_generation(self):
        import fast_decode
        import torch
        torch.manual_seed(0)
        model = native.Seth(context=8, dim=8, heads=2, layers=1).eval()
        torch.manual_seed(0)
        expected = model.generate_baseline('a', n=1, temp=1.0)
        self.assertTrue(expected and expected != 'WRONG')
        self.assertEqual(expected, '7')
        torch.manual_seed(0)
        text = fast_decode.generate(model, 'a', n=1, temp=1.0)
        self.assertEqual(text, expected)

    def test_grounded_reference_catalog_invalid_source(self):
        import grounded
        self.assertEqual(grounded.reference_catalog('def f(:'), ())

    def test_crash_frames_run_limits(self):
        import crash_frames
        collector = crash_frames.Collector()
        for i in range(crash_frames.MAX_RUN_FRAMES):
            collector.observe_run({'index': i}, f'id{i}', i + 1)
        self.assertEqual(len(collector.active), crash_frames.MAX_RUN_FRAMES)
        with self.assertRaisesRegex(ValueError, 'run too long'):
            collector.observe_run({'index': crash_frames.MAX_RUN_FRAMES}, 'extra',
                                  crash_frames.MAX_RUN_FRAMES + 1)
        collector = crash_frames.Collector()
        with self.assertRaisesRegex(ValueError, 'run limit exceeded'):
            for i in range(crash_frames.MAX_RUNS + 2):
                collector.observe_run({'index': i}, f'id{i}', i * 2 + 1)

    def test_balanced_main_rejects_invalid_configuration(self):
        import balanced
        with patch.object(sys, 'argv', ['balanced.py', '--steps', '0']):
            with self.assertRaises(SystemExit) as raised:
                runpy.run_path(balanced.__file__, run_name='__main__')
        self.assertEqual(raised.exception.code, 2)


def _zip_bytes():
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('example.txt', 'review only')
    return buf.getvalue()


if __name__ == '__main__':
    unittest.main()
