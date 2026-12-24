import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import self_develop96 as d
import self_evolve97 as e
import selfdev_import97 as i
import selfdev_policy97 as p
import selfdev_review97 as r


class ReviewChainTests(unittest.TestCase):
    def fixture(self, archived_status, report_status):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = Path(tmp.name); source = root / 'source'; source.mkdir()
        d.git(source, 'init')
        (source / 'project_logs.py').write_text('def classify():\n    return old\n')
        d.git(source, 'add', '.')
        d.git(source, '-c', 'user.name=Test', '-c', 'user.email=test@invalid', 'commit', '-m', 'base')
        base = d.oid(source)
        candidate = root / 'candidate'; d.make_clone(source, candidate)
        (candidate / 'project_logs.py').write_text('def classify():\n    return new\n')
        d.git(candidate, 'add', '.')
        d.git(candidate, '-c', 'user.name=Test', '-c', 'user.email=test@invalid', 'commit', '-m', 'candidate')
        tip = d.oid(candidate); tree = d.git(candidate, 'rev-parse', 'HEAD^{tree}')
        patch = d.code.git(candidate, 'diff', base, tip)
        bundle = root / 'candidate.bundle'
        d.git(candidate, 'bundle', 'create', str(bundle), 'HEAD', '^' + base)
        state = root / 'state'; state.mkdir(mode=0o700); (state / 'runs').mkdir()
        d.make_clone(candidate, state / 'experimental-repo')
        d.atomic(state / 'origin.json', {'commit': base})
        d.atomic(state / 'summary.json', {'initial_source': base, 'experimental_head': tip, 'all_probes_passed': True})
        target = 'python-traceback'
        def observation(before, after):
            return {'regression': {'status': before}, 'public': {target: {'status': after}},
                    'heldout': {target: {'status': after}}}
        report = dict(id='a' * 32, policy=e.VERSION, baseline=base, status=archived_status, backend='mutation',
                      image='sha256:' + '0' * 64, trusted_digests=e.trusted_digests(), target=target,
                      candidate_commit=tip, candidate_tree=tree, patch_sha256=d.digest(patch),
                      bundle_sha256=d.digest(bundle.read_bytes()),
                      observation=observation('passed', 'failed'), evaluation=observation('passed', 'passed'))
        cp = d.archive(state / 'waypoints.sqlite', dict(report))
        report['waypoint_checkpoint'] = cp; report['status'] = report_status
        folder = state / 'runs' / report['id']; folder.mkdir()
        (folder / 'changes.patch').write_bytes(patch)
        (folder / 'candidate.bundle').write_bytes(bundle.read_bytes())
        d.atomic(folder / 'report.json', report)
        audit = {'regression': {'status': 'passed'}, 'public': {target: {'status': 'passed'}},
                 'heldout': {target: {'status': 'passed'}}}
        return root, source, state, audit

    def test_tampered_report_status_rejected(self):
        root, source, state, audit = self.fixture('rejected', 'verified_candidate')
        with patch.object(e, 'observe', return_value=audit):
            with self.assertRaisesRegex(ValueError, 'Waypoint evidence mismatch'):
                r.build(source, state, root / 'review_dest', 'sha256:' + '0' * 64)

    def test_matching_receipt_builds_review(self):
        root, source, state, audit = self.fixture('verified_candidate', 'verified_candidate')
        with patch.object(e, 'observe', return_value=audit):
            with contextlib.redirect_stdout(io.StringIO()):
                packet = r.build(source, state, root / 'review_dest', 'sha256:' + '0' * 64)
        self.assertEqual([x['target'] for x in packet['chain']], ['python-traceback'])

    def packet_artifact(self, chain, experimental):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        artifact = Path(tmp.name); folder = artifact / 'review97'; folder.mkdir()
        base = '0' * 40; bundle = b'bundle'
        audit = {'regression': {'status': 'passed'}, 'public': {}, 'heldout': {}}
        packet = dict(format='seth-cumulative-review-v1', eligibility='review_only',
                      production_authorized=False, installed=False, trusted_digests=e.trusted_digests(),
                      integration_branch='review/evolution', rollback_commit=base,
                      original_commit=base, experimental_commit=experimental, tree='1' * 40,
                      chain=chain, audit=audit, integration_bundle_sha256=d.digest(bundle))
        d.atomic(folder / 'review.json', packet)
        raw = (folder / 'review.json').read_bytes()
        d.atomic(folder / 'review-digest.json', {'sha256': d.digest(raw)})
        (folder / 'integration.bundle').write_bytes(bundle)
        return artifact, d.digest(raw)

    def test_chain_record_must_advance_and_be_unique(self):
        base = '0' * 40
        def record(commit, target, experiment, backend='mutation'):
            return dict(base=base, commit=commit, tree='1' * 40, target=target,
                        experiment=experiment, backend=backend, patch_sha256='2' * 64,
                        bundle_sha256='3' * 64, evidence_sha256='4' * 64, waypoint_checkpoint=1)
        art, digest = self.packet_artifact([record(base, p.PROBES[0].id, 'a' * 32)], base)
        with self.assertRaisesRegex(ValueError, 'non-advancing'):
            i.packet(art, digest)
        first = record('2' * 40, p.PROBES[0].id, 'a' * 32)
        second = record('3' * 40, p.PROBES[1].id, 'a' * 32); second['base'] = '2' * 40
        art, digest = self.packet_artifact([first, second], '3' * 40)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            i.packet(art, digest)
        art, digest = self.packet_artifact([record('2' * 40, p.PROBES[0].id, 'a' * 32, 'ollama')], '2' * 40)
        with self.assertRaisesRegex(ValueError, 'backend'):
            i.packet(art, digest)


if __name__ == '__main__':
    unittest.main()
