"""Local Git and stubbed-sandbox coverage for the round-11 workflow paths."""
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import self_develop96 as d
import self_evolve97 as e
import selfdev_policy97 as policy
import selfdev_review97 as review
import selfdev_transfer97 as transfer_module
import selfdev_import97 as import_module
import cognition_proposals97 as cognition
import praxis_repair100 as repair

ROOT = Path(__file__).resolve().parent
IMAGE = 'sha256:' + '0' * 64
TARGET = policy.BY_ID['meminfo-unit-integrity']


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()


def make_repo(root, hardware_text, flat=False):
    source = root if flat else root / 'naroth'
    source.mkdir(parents=True)
    (source / 'native.py').write_text('# layout marker\n')
    (source / 'hardware.py').write_text(hardware_text)
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    git(root, 'config', 'user.name', 'Test')
    git(root, 'config', 'user.email', 'test@invalid')
    git(root, 'add', '.')
    git(root, 'commit', '-q', '-m', 'base')
    return git(root, 'rev-parse', 'HEAD')


def observation(target_status, regression='passed'):
    return multi_observation({TARGET.id: target_status}, regression=regression)


def multi_observation(public_statuses=None, heldout_statuses=None, regression='passed'):
    public_statuses = public_statuses or {}
    heldout_statuses = heldout_statuses or {}
    out = dict(regression=dict(status=regression), public={}, heldout={}, source={})
    for probe in policy.PROBES:
        out['source'][probe.path] = '0' * 64
        public = public_statuses.get(probe.id, 'passed')
        heldout = heldout_statuses.get(probe.id, 'passed')
        out['public'][probe.id] = dict(status=public, cases_sha256='1' * 64,
                                       output='fixture evidence')
        out['heldout'][probe.id] = dict(status=heldout, cases_sha256='2' * 64,
                                        output='fixture heldout')
    return out


class EvolutionCycleTests(unittest.TestCase):
    def test_cycle_verified_candidate_rejected_and_pending_error_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / 'repo'
            head = make_repo(repo, 'VALUE = 1\n')
            state = base / 'state'
            state.mkdir()
            new_text = 'VALUE = 2\n'
            patch_bytes = e.patch_for(repo, TARGET, new_text)
            before = observation('failed')
            after = observation('passed')
            with patch.object(e, 'observe', side_effect=[before, after]), \
                    patch.object(e, 'run_probe', return_value=dict(status='passed')), \
                    patch.object(e, 'candidates', return_value=iter([('fixture', patch_bytes)])):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    report = e.cycle(repo, state, IMAGE, 'mutation', None, 60, 2, 0,
                                     e.time.monotonic() + 120)
            self.assertEqual(report['status'], 'verified_candidate')
            self.assertEqual(report['target'], TARGET.id)
            self.assertEqual(report['selected_candidate'], 0)
            self.assertEqual(len(report['candidates']), 1)
            self.assertEqual(report['candidates'][0]['status'], 'verified_candidate')
            self.assertEqual(report['next_baseline'], d.oid(repo))
            self.assertNotEqual(report['next_baseline'], head)
            self.assertTrue(report['experimental_baseline_advanced'])
            self.assertEqual((repo / 'naroth/hardware.py').read_text(), new_text)
            self.assertIn('CYCLE97', output.getvalue())
            folder = state / 'runs' / report['id']
            self.assertTrue((folder / 'report.json').is_file())
            self.assertTrue((folder / 'progress.json').is_file())
            self.assertFalse((state / 'active.json').exists())
            self.assertFalse((state / 'pending-promotion.json').exists())
            observation_file = json.loads((state / 'observation.json').read_text())
            self.assertEqual(observation_file['format'], 'seth-development-observation-v2')
            self.assertEqual(observation_file['policy'], 'selfdev-v2-review-only')
            self.assertEqual(observation_file['phase'], 'awaiting_review')
            self.assertEqual(observation_file['status'], 'verified_candidate')
            self.assertEqual(observation_file['target'], 'meminfo-unit-integrity')
            self.assertEqual(observation_file['backend'], 'mutation')
            self.assertIs(observation_file['active'], False)
            self.assertIs(observation_file['production_activated'], False)
            self.assertEqual(e.history(state / 'waypoints.sqlite')[0]['id'], report['id'])

            # A rejected candidate leaves the baseline untouched and records the rejection.
            repo2 = base / 'repo2'
            make_repo(repo2, 'VALUE = 1\n')
            state2 = base / 'state2'
            state2.mkdir()
            rejected_before = observation('failed')
            patch2 = e.patch_for(repo2, TARGET, 'VALUE = 2\n')
            with patch.object(e, 'observe', return_value=rejected_before), \
                    patch.object(e, 'run_probe', return_value=dict(status='failed')), \
                    patch.object(e, 'candidates', return_value=iter([('fixture', patch2)])):
                with contextlib.redirect_stdout(io.StringIO()):
                    rejected = e.cycle(repo2, state2, IMAGE, 'mutation', None, 60, 2, 0,
                                       e.time.monotonic() + 120)
            self.assertEqual(rejected['status'], 'rejected')
            self.assertEqual(rejected['candidates'][0]['status'], 'rejected')
            self.assertIsNone(rejected.get('selected_candidate'))

            # An exception with pending promotion must propagate after recording the error.
            repo3 = base / 'repo3'
            make_repo(repo3, 'VALUE = 1\n')
            state3 = base / 'state3'
            state3.mkdir()
            (state3 / 'pending-promotion.json').write_text('{}\n')
            patch3 = e.patch_for(repo3, TARGET, 'VALUE = 2\n')
            with patch.object(e, 'observe', side_effect=ValueError('fixture apply failed')):
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, 'fixture apply failed'):
                        e.cycle(repo3, state3, IMAGE, 'mutation', None, 60, 2, 0,
                                e.time.monotonic() + 120)
            self.assertTrue((state3 / 'pending-promotion.json').is_file())
            self.assertTrue((state3 / 'active.json').is_file())

            # A candidate apply failure is recorded per candidate and yields rejection.
            repo4 = base / 'repo4'
            make_repo(repo4, 'VALUE = 1\n')
            state4 = base / 'state4'
            state4.mkdir()
            patch4 = e.patch_for(repo4, TARGET, 'VALUE = 2\n')
            with patch.object(e, 'observe', return_value=observation('failed')), \
                    patch.object(e, 'candidates', return_value=iter([('fixture', patch4)])), \
                    patch.object(e, 'apply', side_effect=ValueError('candidate apply failed')):
                with contextlib.redirect_stdout(io.StringIO()):
                    failed_candidate = e.cycle(repo4, state4, IMAGE, 'mutation', None, 60, 2, 0,
                                               e.time.monotonic() + 120)
            self.assertEqual(failed_candidate['status'], 'rejected')
            self.assertEqual(failed_candidate['candidates'][0]['status'], 'error')
            self.assertIn('candidate apply failed', failed_candidate['candidates'][0]['error'])
            self.assertEqual(d.oid(repo4), failed_candidate['baseline'])


class ReviewBuildTests(unittest.TestCase):
    def test_build_reconstitutes_real_local_chain_and_skips_unrelated_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / 'source'
            source_head = make_repo(source, 'VALUE = 1\n')
            state = base / 'state'
            state.mkdir()
            old_text = (source / 'naroth/hardware.py').read_text()
            candidate_patch = e.patch_for(source, TARGET, 'VALUE = 2\n')
            work = base / 'work'
            d.make_clone(source, work)
            e.apply(work, TARGET, candidate_patch)
            git(work, 'add', '--', 'naroth/hardware.py')
            git(work, '-c', 'user.name=Test', '-c', 'user.email=test@invalid',
                'commit', '-q', '-m', 'candidate')
            tip = d.oid(work)
            tree = git(work, 'rev-parse', 'HEAD^{tree}')
            shutil.copytree(work, state / 'experimental-repo')
            experiment = 'a' * 32
            folder = state / 'runs' / experiment
            folder.mkdir(parents=True)
            (folder / 'changes.patch').write_bytes(candidate_patch)
            bundle = folder / 'candidate.bundle'
            git(work, 'bundle', 'create', str(bundle), 'HEAD', '^' + source_head)
            before = observation('failed')
            after = observation('passed')
            row = dict(id=experiment, baseline=source_head,
                       candidate_commit=tip, candidate_tree=tree,
                       patch_sha256=d.digest(candidate_patch), bundle_sha256=d.digest(bundle.read_bytes()),
                       trusted_digests=e.trusted_digests(), image=IMAGE,
                       observation=before, evaluation=after, target=TARGET.id,
                       backend='mutation', waypoint_checkpoint=0,
                       status='verified_candidate')
            db = state / 'waypoints.sqlite'
            checkpoint = d.archive(db, row)
            row['waypoint_checkpoint'] = checkpoint
            d.atomic(folder / 'report.json', row)
            d.atomic(state / 'origin.json', dict(commit=source_head))
            d.atomic(state / 'summary.json', dict(experimental_head=tip, initial_source=source_head,
                                                  all_probes_passed=True))
            (state / 'runs' / 'not-a-directory').write_text('skip\n')
            (state / 'runs' / 'empty-folder').mkdir()
            rejected = state / 'runs' / 'rejected-folder'
            rejected.mkdir()
            d.atomic(rejected / 'report.json', dict(status='rejected'))
            dest = base / 'review-out'
            with patch.object(e, 'observe', return_value=after):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    packet = review.build(source, state, dest, IMAGE)
            self.assertIn('REVIEW97', output.getvalue())
            self.assertEqual(packet['format'], 'seth-cumulative-review-v1')
            self.assertEqual(packet['original_commit'], source_head)
            self.assertEqual(packet['experimental_commit'], tip)
            self.assertEqual(packet['tree'], tree)
            self.assertEqual(packet['integration_branch'], 'review/evolution')
            self.assertEqual(packet['eligibility'], 'review_only')
            self.assertEqual(packet['rollback_commit'], source_head)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
            self.assertEqual(packet['chain'][0]['target'], TARGET.id)
            self.assertEqual(packet['chain'][0]['commit'], tip)
            self.assertEqual(packet['chain'][0]['base'], source_head)
            self.assertEqual(packet['chain'][0]['evidence_sha256'],
                             d.digest(d.canonical(after).encode()))
            self.assertIs(packet['production_authorized'], False)
            self.assertIs(packet['installed'], False)
            self.assertIs(packet['audit'], after)
            self.assertTrue((dest / 'review.json').is_file())
            digest = json.loads((dest / 'review-digest.json').read_text())
            self.assertEqual(digest, {'sha256': d.digest((dest / 'review.json').read_bytes())})
            self.assertEqual((source / 'naroth/hardware.py').read_text(), old_text)
            self.assertTrue(d.clean(source))
            self.assertTrue(d.clean(dest / 'integration'))


class DevelopCycleTests(unittest.TestCase):
    def _run_cycle(self, base, behaviour):
        repo = base / 'repo'
        head = make_repo(repo, 'VALUE = 1\n')
        state = base / 'state'
        state.mkdir()
        candidate_patch = e.patch_for(repo, TARGET, 'VALUE = 2\n')
        real_run = subprocess.run

        def fake_run(cmd, **kwargs):
            if 'worker' not in cmd:
                return real_run(cmd, **kwargs)
            if behaviour == 'timeout':
                raise subprocess.TimeoutExpired(cmd, 1)
            folder = Path(cmd[cmd.index('--output') + 1])
            if behaviour == 'empty':
                (folder / 'changes.patch').write_bytes(b'')
            else:
                (folder / 'changes.patch').write_bytes(candidate_patch)
                d.atomic(folder / 'agent.json', dict(status='ok'))
            return subprocess.CompletedProcess(cmd, 0)

        before = dict(regression=dict(status='passed'), memory_cap=dict(status='failed'),
                      memory_unknown=dict(status='passed'))
        after = dict(regression=dict(status='passed'), memory_cap=dict(status='passed'),
                     memory_unknown=dict(status='passed'))
        evaluations = [before, after]
        if behaviour == 'patch-rejected':
            evaluations = [before, before]
        calls = []

        def fake_evaluate(root, checks, image):
            calls.append(1)
            if behaviour == 'error-eval' and len(calls) == 2:
                raise ValueError('fixture evaluation error')
            return evaluations.pop(0)

        with patch.object(d.subprocess, 'run', side_effect=fake_run), \
                patch.object(d, 'evaluate', side_effect=fake_evaluate):
            with contextlib.redirect_stdout(io.StringIO()):
                report = d.cycle(repo, state, IMAGE, 'fixture-model', 2, 30, True)
        return report, head, repo, state

    def test_cycle_success_timeout_empty_and_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            report, head, repo, state = self._run_cycle(base / 'ok', 'success')
            self.assertEqual(report['status'], 'verified_candidate')
            self.assertTrue(report['experimental_baseline_advanced'])
            self.assertEqual(report['baseline'], head)
            self.assertEqual(report['changed_files'], ['naroth/hardware.py'])
            self.assertEqual(report['candidate_commit'], d.oid(repo))
            self.assertEqual(report['agent_exit'], 0)
            self.assertIn('agent', report)
            self.assertEqual(report['waypoint_checkpoint'] > 0, True)
            self.assertTrue((state / 'runs' / report['id'] / 'candidate.bundle').is_file())
            self.assertEqual(json.loads((state / 'last.json').read_text())['status'],
                             'verified_candidate')
            self.assertFalse((state / 'pending-promotion.json').exists())

            report, _, _, _ = self._run_cycle(base / 'timeout', 'timeout')
            self.assertEqual(report['status'], 'agent_no_patch')
            self.assertEqual(report['agent_exit'], 'timeout')

            report, _, _, _ = self._run_cycle(base / 'empty', 'empty')
            self.assertEqual(report['status'], 'agent_no_patch')
            self.assertEqual(report['agent_exit'], 0)

            report, _, _, _ = self._run_cycle(base / 'rejected', 'patch-rejected')
            self.assertEqual(report['status'], 'rejected')

            report, _, _, _ = self._run_cycle(base / 'error', 'error-eval')
            self.assertEqual(report['status'], 'error')
            self.assertIn('fixture evaluation error', report['error'])


class RepairAndProposalTests(unittest.TestCase):
    def _source_repo(self, root, targets):
        (root / 'naroth').mkdir(parents=True)
        (root / 'naroth/native.py').write_text('# layout marker\n')
        for target in targets:
            shutil.copyfile(ROOT / target.path, root / 'naroth' / target.path)
        subprocess.run(['git', 'init', '-q', str(root)], check=True)
        git(root, 'config', 'user.name', 'Test')
        git(root, 'config', 'user.email', 'test@invalid')
        git(root, 'add', '.')
        git(root, 'commit', '-q', '-m', 'base')
        return git(root, 'rev-parse', 'HEAD')

    def test_praxis_repair_main_and_invalid_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / 'repo'
            self._source_repo(repo, (cognition.TARGET, repair.COMPILER))
            selection = base / 'selection'
            selection.mkdir()
            (selection / 'selection.json').write_text(json.dumps({'winner_sha256': 'a' * 64}))
            for name in ('winner.pt', 'parent.pt', 'compose.pt'):
                (selection / name if name != 'parent.pt' and name != 'compose.pt'
                 else base / name).write_bytes(b'fixture')
            parent = base / 'parent.pt'
            compose = base / 'compose.pt'
            out = base / 'repair.json'
            before = multi_observation({cognition.TARGET.id: 'failed', repair.COMPILER.id: 'failed'},
                                       {cognition.TARGET.id: 'failed', repair.COMPILER.id: 'failed'})
            after = observation('passed')

            def observe(path, image, deadline):
                return before if Path(path).resolve() == repo else after

            def generate(model, prompt, budget=80):
                if 'fields' in prompt:
                    return "len(fields) == 3 and fields[2] == 'kB'", 3
                return "'cannot open source file' in s", 2

            def mutations(source, target):
                return iter([('fixture-mutation', source + '\n# fixture mutation\n')])

            argv = ['praxis_repair100.py', '--repo', str(repo), '--parent', str(parent),
                    '--compose', str(compose), '--selection', str(selection), '--out', str(out)]
            with patch.object(sys, 'argv', argv), \
                    patch.object(repair.d, 'image_id', return_value=IMAGE), \
                    patch.object(repair.p, 'plan', return_value={'parent_sha256': 'b' * 64,
                                                              'compose_sha256': 'c' * 64}), \
                    patch.object(repair.p, 'load_model', return_value=(None, {})), \
                    patch.object(repair.prior, 'generate', side_effect=generate), \
                    patch.object(repair.e, 'observe', side_effect=observe), \
                    patch.object(repair.e, 'mutations', side_effect=mutations):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    repair.main()
            self.assertIn('PRAXIS_REPAIR', output.getvalue())
            payload = json.loads(out.read_text())
            self.assertEqual(payload['format'], 'naroth-praxis-repair-v1')
            self.assertIs(payload['production_authorized'], False)
            self.assertEqual(payload['source'], d.oid(repo))
            self.assertEqual(len(payload['results']), 20)
            for target in (cognition.TARGET, repair.COMPILER):
                self.assertEqual(payload['counts'][target.id]['native-parent'],
                                 {'attempted': 3, 'syntax_valid': 3, 'verified': 3})
                self.assertEqual(payload['counts'][target.id]['native-compose'],
                                 {'attempted': 3, 'syntax_valid': 3, 'verified': 3})
                self.assertEqual(payload['counts'][target.id]['native-selected'],
                                 {'attempted': 3, 'syntax_valid': 3, 'verified': 3})
                self.assertEqual(payload['counts'][target.id]['mutation'],
                                 {'attempted': 1, 'syntax_valid': 0, 'verified': 1})
            source_text = (repo / 'naroth' / cognition.TARGET.path).read_text()
            invalid = repair.assess(repo, cognition.TARGET, source_text, before, IMAGE,
                                    'native-parent', 0, 'broken ++', {'calls': 0})
            self.assertEqual(invalid['status'], 'invalid_candidate')
            self.assertIn('syntax', invalid['reason'].lower())
            self.assertTrue(d.clean(repo))

    def test_cognition_proposals_main_assess_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / 'repo'
            self._source_repo(repo, (cognition.TARGET,))
            parent = base / 'parent.pt'
            candidate = base / 'candidate.pt'
            parent.write_bytes(b'parent fixture')
            candidate.write_bytes(b'candidate fixture')
            out = base / 'native-proposals.json'
            before = observation('failed')
            after = observation('passed')

            def observe(path, image, deadline):
                return before if Path(path).resolve() == repo else after

            def mutations(source, target):
                return iter([('fixture-mutation', source + '\n# fixture mutation\n')])

            argv = ['cognition_proposals97.py', '--repo', str(repo), '--parent', str(parent),
                    '--candidate', str(candidate), '--out', str(out)]
            with patch.object(sys, 'argv', argv), \
                    patch.object(cognition.d, 'image_id', return_value=IMAGE), \
                    patch.object(cognition.native, 'load', return_value=(None, {})), \
                    patch.object(cognition, 'generate', return_value=(
                        "len(fields) == 3 and fields[2] == 'kB'", 4)), \
                    patch.object(cognition.e, 'observe', side_effect=observe), \
                    patch.object(cognition.e, 'mutations', side_effect=mutations):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    cognition.main()
            self.assertIn('NATIVE_PROPOSALS', output.getvalue())
            payload = json.loads(out.read_text())
            self.assertEqual(payload['format'], None) if 'format' in payload else None
            self.assertEqual(payload['source'], d.oid(repo))
            self.assertEqual(payload['target'], cognition.TARGET.id)
            self.assertIs(payload['production_activated'], False)
            self.assertEqual(payload['counts']['native-parent'],
                             {'attempted': len(cognition.PROMPTS), 'verified': len(cognition.PROMPTS)})
            self.assertEqual(payload['counts']['native-refined'],
                             {'attempted': len(cognition.PROMPTS), 'verified': len(cognition.PROMPTS)})
            self.assertEqual(payload['counts']['mutation'], {'attempted': 1, 'verified': 1})
            self.assertEqual(len(payload['results']),
                             2 * len(cognition.PROMPTS) + 1)
            source_text = (repo / 'naroth' / cognition.TARGET.path).read_text()
            invalid = cognition.assess(repo, source_text, before, IMAGE,
                                       'native-parent', 'broken ++', 0, {'calls': 0})
            self.assertEqual(invalid['status'], 'invalid_candidate')
            self.assertIn('syntax', invalid['reason'].lower())
            self.assertTrue(d.clean(repo))


class TransferAndImportTests(unittest.TestCase):
    def test_transfer_replays_verified_chain_and_exports_fresh_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            old = base / 'old'
            fresh = base / 'fresh'
            make_repo(old, 'VALUE = 1\n', flat=True)
            fresh_head = make_repo(fresh, 'VALUE = 1\n', flat=True)
            candidate_patch = e.patch_for(fresh, TARGET, 'VALUE = 2\n')
            git(old, 'apply', '--', str(self._write_patch(base, candidate_patch)))
            git(old, 'add', '--', 'hardware.py')
            git(old, '-c', 'user.name=Test', '-c', 'user.email=test@invalid',
                'commit', '-q', '-m', 'old verified')
            old_tip = d.oid(old)
            old_base = git(old, 'rev-parse', 'HEAD^')
            artifact = base / 'artifact'
            experiment = 'b' * 32
            run = artifact / 'evolve97/runs' / experiment
            run.mkdir(parents=True)
            (run / 'changes.patch').write_bytes(candidate_patch)
            packet = dict(original_commit=old_base, experimental_commit=old_tip,
                          chain=[dict(target=TARGET.id, experiment=experiment,
                                      commit=old_tip, base=old_base, patch_sha256=d.digest(candidate_patch))],
                          trusted_digests={})
            dest = base / 'dest'
            before = observation('failed')
            after = observation('passed')

            def integrate(old_path, artifact_path, target_dir, digest, image, full_image):
                original = target_dir / 'recreated/integration'
                original.parent.mkdir(parents=True)
                shutil.copytree(old_path, original)

            with patch.object(transfer_module.i, 'packet', return_value=(packet, b'bundle')), \
                    patch.object(transfer_module, 'preflight', return_value=fresh_head), \
                    patch.object(transfer_module.i, 'integrate', side_effect=integrate), \
                    patch.object(transfer_module.i, 'full_tests',
                                 return_value={'status': 'passed', 'receipt': {'counts': {'brain': 1}}}), \
                    patch.object(transfer_module.e, 'observe', side_effect=[before, after]):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    transfer_module.transfer(old, fresh, artifact, dest, 'c' * 64,
                                             IMAGE, 'sha256:' + 'd' * 64)
            self.assertIn('TRANSFER97', output.getvalue())
            receipt = json.loads((dest / 'transfer.json').read_text())
            self.assertEqual(receipt['format'], 'seth-fresh-transfer-v1')
            self.assertEqual(receipt['base'], fresh_head)
            self.assertEqual(receipt['historical_tip'], old_tip)
            self.assertEqual(receipt['historical_packet_sha256'], 'c' * 64)
            self.assertEqual(receipt['chain'][0]['target'], TARGET.id)
            self.assertEqual(receipt['chain'][0]['old_experiment'], 'b' * 32)
            self.assertEqual(receipt['chain'][0]['base'], fresh_head)
            self.assertNotEqual(receipt['chain'][0]['commit'], fresh_head)
            self.assertEqual(len(receipt['chain'][0]['commit']), 40)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
            self.assertEqual(receipt['changed_file_sha256']['hardware.py'],
                             d.digest(b'VALUE = 2\n'))
            self.assertEqual(receipt['eligibility'], 'review_only')
            self.assertIs(receipt['production_authorized'], False)
            self.assertIs(receipt['installed'], False)
            self.assertEqual(receipt['full_regression']['receipt']['counts'], {'brain': 1})
            self.assertTrue((dest / 'integration.bundle').is_file())
            self.assertEqual((dest / 'reviewed-files/hardware.py').read_text(),
                             'VALUE = 2\n')
            self.assertTrue(d.clean(fresh))
            self.assertTrue(d.clean(dest / 'integration'))
            self.assertEqual(d.oid(fresh), fresh_head)

    def _write_patch(self, base, patch_bytes):
        path = base / 'candidate.patch'
        path.write_bytes(patch_bytes)
        return path

    def test_import_integrate_recreates_branch_and_writes_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / 'source'
            source_head = make_repo(source, 'VALUE = 1\n')
            work = base / 'work'
            d.make_clone(source, work)
            candidate_patch = e.patch_for(work, TARGET, 'VALUE = 2\n')
            path = base / 'patch.diff'
            path.write_bytes(candidate_patch)
            git(work, 'apply', '--', str(path))
            git(work, 'add', '--', 'naroth/hardware.py')
            git(work, '-c', 'user.name=Test', '-c', 'user.email=test@invalid',
                'commit', '-q', '-m', 'imported candidate')
            tip = d.oid(work)
            tree = git(work, 'rev-parse', 'HEAD^{tree}')
            git(work, 'branch', 'review/evolution', tip)
            bundle = base / 'historic.bundle'
            git(work, 'bundle', 'create', str(bundle), 'refs/heads/review/evolution',
                '^' + source_head)
            artifact = base / 'artifact'
            old = artifact / 'evolve97'
            old.mkdir(parents=True)
            (old / 'marker.txt').write_text('evidence\n')
            packet = dict(original_commit=source_head, experimental_commit=tip, tree=tree,
                          chain=[], trusted_digests={}, sandbox_image=IMAGE,
                          rollback_commit=source_head)
            dest = base / 'dest'
            expected = 'e' * 64

            def build(source_path, state, target_dir, image):
                shutil.copytree(work, target_dir / 'integration')
                return {k: packet[k] for k in ('original_commit', 'experimental_commit',
                                               'tree', 'chain', 'trusted_digests', 'sandbox_image')}

            with patch.object(import_module, 'packet', return_value=(packet, bundle.read_bytes())), \
                    patch.object(import_module, 'exact'), \
                    patch.object(import_module, 'evidence'), \
                    patch.object(import_module, 'chain'), \
                    patch.object(import_module.r, 'build', side_effect=build), \
                    patch.object(import_module, 'full_tests',
                                 return_value={'status': 'passed', 'receipt': {'counts': {'brain': 2}}}):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    import_module.integrate(source, artifact, dest, expected, IMAGE,
                                            'sha256:' + 'f' * 64)
            self.assertIn('IMPORT97', output.getvalue())
            receipt = json.loads((dest / 'integration-receipt.json').read_text())
            self.assertEqual(receipt['format'], 'seth-reviewed-integration-v1')
            self.assertEqual(receipt['original_commit'], source_head)
            self.assertEqual(receipt['integration_commit'], tip)
            self.assertEqual(receipt['tree'], tree)
            self.assertEqual(receipt['branch'], import_module.REF)
            self.assertEqual(receipt['packet_sha256'], expected)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
            self.assertEqual(d.oid(dest / 'evidence/experimental-repo'), tip)
            self.assertEqual(receipt['targets'], [])
            self.assertIs(receipt['audit_passed'], True)
            self.assertEqual(receipt['regression']['receipt']['counts'], {'brain': 2})
            self.assertEqual(receipt['rollback_commit'], source_head)
            self.assertIs(receipt['production_authorized'], False)
            self.assertIs(receipt['installed'], False)
            self.assertEqual(receipt['eligibility'], 'review_only')
            self.assertTrue((dest / 'evidence/marker.txt').is_file())
            self.assertTrue((dest / 'original.bundle').is_file())
            self.assertEqual(d.oid(source), source_head)
            self.assertTrue(d.clean(source))
            self.assertTrue(d.clean(dest / 'recreated/integration'))

    def test_full_regression_probe_script_profiles(self):
        script = ROOT / 'selfdev_full_regression97.py'
        original_path = list(sys.path)
        profile_file = ROOT / 'profile.txt'
        saved_profile = profile_file.read_bytes() if profile_file.exists() else None
        try:
            for profile, operations in (('current', True), ('historical', False)):
                profile_file.write_text(profile)
                with patch.object(os, 'dup2') as dup2, \
                        patch.object(unittest.defaultTestLoader, 'loadTestsFromNames',
                                     return_value=unittest.TestSuite()), \
                        contextlib.redirect_stdout(io.StringIO()) as output:
                    with self.assertRaises(SystemExit) as raised:
                        runpy.run_path(str(script), run_name='__main__')
                self.assertIs(raised.exception.code, False)
                self.assertEqual(dup2.call_args_list, [((1, 2), {})])
                sys.path[:] = original_path
                text = output.getvalue()
                self.assertIn('SETH_CHECKS', text)
                line = [x for x in text.splitlines() if x.startswith('SETH_CHECKS ')][0]
                payload = json.loads(line.split(' ', 1)[1])
                self.assertEqual(payload['suite'], 'regression')
                self.assertEqual(payload['tests'], 2)
                self.assertIs(payload['passed'], True)
                self.assertEqual(set(payload['counts']),
                                 {'brain', 'development', 'diagnostics'} |
                                 ({'operations'} if operations else set()))
                self.assertTrue(all(v == 0 for v in payload['counts'].values()))

            profile_file.write_text('current')
            failing_case = unittest.TestCase()
            def fixture_failure():
                failing_case.fail('fixture regression failure')
            def failing_suite(modules):
                return unittest.TestSuite([unittest.FunctionTestCase(fixture_failure)])
            with patch.object(os, 'dup2'), \
                    patch.object(unittest.defaultTestLoader, 'loadTestsFromNames',
                                 side_effect=failing_suite), \
                    contextlib.redirect_stdout(io.StringIO()) as output, \
                    contextlib.redirect_stderr(io.StringIO()) as errors:
                with self.assertRaises(SystemExit) as raised:
                    runpy.run_path(str(script), run_name='__main__')
            self.assertIs(raised.exception.code, True)
            self.assertIn('fixture regression failure', errors.getvalue())
            line = [x for x in output.getvalue().splitlines()
                    if x.startswith('SETH_CHECKS ')][0]
            payload = json.loads(line.split(' ', 1)[1])
            self.assertEqual(payload['suite'], 'regression')
            self.assertEqual(payload['tests'], 2)
            self.assertIs(payload['passed'], False)
            self.assertEqual(payload['counts'],
                             {'brain': 1, 'development': 1, 'diagnostics': 1, 'operations': 1})
        finally:
            sys.path[:] = original_path
            if saved_profile is None:
                profile_file.unlink(missing_ok=True)
            else:
                profile_file.write_bytes(saved_profile)


if __name__ == '__main__':
    unittest.main()
