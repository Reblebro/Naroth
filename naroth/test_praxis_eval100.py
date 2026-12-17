import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import torch
import native
import multiplicity99 as m
import praxis100 as p
import cognition_train97 as prev
import praxis_eval100 as pe
import topics

ROOT = Path(__file__).resolve().parent


class PraxisEvalTests(unittest.TestCase):
    def test_paired_free_counts_wins_losses_and_checks_identity(self):
        a = {"correct": 2, "total": 3,
             "details": [{"id": "a", "correct": True}, {"id": "b", "correct": False}, {"id": "c", "correct": True}]}
        b = {"correct": 2, "total": 3,
             "details": [{"id": "a", "correct": False}, {"id": "b", "correct": True}, {"id": "c", "correct": True}]}
        result = pe.paired_free(a, b)
        self.assertEqual(result, dict(before=2, after=2, total=3, wins=1, losses=1))
        with self.assertRaisesRegex(ValueError, "free identity"):
            pe.paired_free(a, dict(b, details=[dict(x, id="other") for x in b["details"]]))

    def test_record_archives_arms_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "waypoints.sqlite"
            decision = {"run": "run-7", "commit": "a" * 40, "parent_sha256": "b" * 64, "winner": "copy",
                        "arms": {"generative": {"status": "verified", "candidate_sha256": "c" * 64,
                                                "receipt_sha256": "d" * 64, "summary": {"correct": 5}},
                                 "copy": {"status": "verified", "candidate_sha256": "e" * 64,
                                          "receipt_sha256": "f" * 64, "summary": {"correct": 8}},
                                 "contrast": {"status": "unavailable", "reason": "worker missing"}}}
            report = {"preferred": "copy", "parent_sha256": "b" * 64, "candidate_sha256": "e" * 64,
                      "comparison": {"delta_pp": 2.0}, "constructive_comparison": {"wins": 3, "losses": 1}}
            checkpoint = pe.record(db, decision, report, "1" * 64)
            self.assertIsInstance(checkpoint, int)
            with topics.dbopen(db) as conn:
                titles = sorted(r[0] for r in conn.execute("SELECT title FROM knowledge"))
            self.assertEqual(titles, ["Praxis run-7", "Praxis run-7 contrast",
                                      "Praxis run-7 copy", "Praxis run-7 generative"])
            self.assertTrue(topics.verify(db)["ok"])

    def test_main_evaluates_local_selection_and_records_review(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            torch.manual_seed(123)
            parent = native.Seth(**m.PARENT_CONFIG)
            parent.eval()
            parent_path = temp / 'parent.pt'
            native.save(dict(config=parent.config, model=parent.state_dict(), step=13050), parent_path)
            parent_hash = m.digest(parent_path)
            plan = json.loads((ROOT / 'praxis/plan.json').read_text())
            plan['parent_sha256'] = parent_hash
            plan['compose_sha256'] = parent_hash
            plan_path = temp / 'plan.json'
            plan_path.write_text(json.dumps(plan))
            mplan = json.loads((ROOT / 'multiplicity/plan.json').read_text())
            mplan['parent_sha256'] = parent_hash
            mplan_path = temp / 'multiplicity-plan.json'
            mplan_path.write_text(json.dumps(mplan))
            with patch.object(p, 'PLAN', plan_path), patch.object(m, 'PLAN', mplan_path):
                _, dv = p.datasets()
                _, _, cd, _ = m.datasets()
                _, rv = prev.replay_rows(p.ROOT / 'retrieval-train.jsonl')
                base = p.development(parent, dv, cd, rv)
                commit, run = 'a' * 40, '1'
                selection = temp / 'selection'
                selection.mkdir()
                shutil.copyfile(parent_path, selection / 'winner.pt')
                arms = {}
                for arm in p.ARMS:
                    folder = temp / 'arms' / ('praxis-' + arm)
                    folder.mkdir(parents=True)
                    shutil.copyfile(parent_path, folder / 'candidate.pt')
                    shutil.copyfile(parent_path, folder / 'resume.pt')
                    receipt = dict(format='naroth-praxis-receipt-v1', status='complete', backend='native-neural',
                                   arm=arm, commit=commit, run=run, parent_sha256=parent_hash,
                                   manifest_sha256='0' * 64, updates=plan['steps'], selected_step=0,
                                   seconds=1.0, cpu_seconds=0.5, peak_mib=100.0, tokens=1000, target_tokens=500,
                                   padded_positions=2000, candidate_sha256=parent_hash,
                                   resume_sha256=parent_hash, candidate_bytes=parent_path.stat().st_size,
                                   selected_parameters=m.count(parent), initial_logit_error=0.0,
                                   base=base, selected=base, history=[])
                    m.save(folder / 'receipt.json', receipt)
                    arms[arm] = dict(status='verified', metric=base,
                                     summary={k: v for k, v in base.items() if k != 'details'}, selected_step=0,
                                     parameters=m.count(parent), architecture='byte', candidate_sha256=parent_hash,
                                     receipt_sha256=m.digest(folder / 'receipt.json'), resume_sha256=parent_hash,
                                     seconds=1.0, cpu_seconds=0.5, peak_mib=100.0, tokens=1000,
                                     target_tokens=500, candidate_bytes=parent_path.stat().st_size,
                                     initial_logit_error=0.0)
                decision = dict(format='naroth-praxis-selection-v1', commit=commit, run=run, winner='parent',
                                reason='local fixture', parent_sha256=parent_hash, winner_sha256=parent_hash,
                                base=base, arms=arms, production_authorized=False)
                m.save(selection / 'selection.json', decision)
                out = temp / 'evaluation'
                stdout = io.StringIO()
                argv = ['praxis_eval100.py', '--parent', str(parent_path), '--compose', str(parent_path),
                        '--selection', str(selection), '--out', str(out), '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                    pe.main()
                self.assertEqual(sorted(x.name for x in out.iterdir()),
                                 ['evaluation.json', 'review-status.json', 'waypoints.sqlite'])
                report = m.load(out / 'evaluation.json')
                self.assertEqual(report['format'], 'naroth-praxis-final-v1')
                self.assertEqual(report['benchmark'], 'naroth-praxis-reserve-v4')
                self.assertEqual((report['selected'], report['preferred']), ('parent', 'parent'))
                self.assertFalse(report['production_authorized'])
                self.assertFalse(report['installed'])
                self.assertEqual(report['before']['correct'], report['after']['correct'])
                self.assertEqual(report['before']['correct'], report['compose']['correct'])
                self.assertEqual(report['before']['total'], 240)
                self.assertEqual(report['free_before']['correct'], report['free_after']['correct'])
                self.assertEqual(report['free_before']['correct'], report['free_compose']['correct'])
                self.assertEqual(report['free_before']['total'], 48)
                self.assertEqual(report['comparison']['delta_pp'], 0)
                self.assertEqual(report['dataset_sha256'], m.digest(p.ROOT / 'praxis/reserve-v4.json'))
                self.assertEqual(report['selection_sha256'], m.digest(selection / 'selection.json'))
                self.assertEqual(report['candidate_sha256'], parent_hash)
                self.assertEqual(report['compose_sha256'], parent_hash)
                self.assertEqual(report['parameters'], m.count(parent))
                self.assertEqual(report['parent_parameters'], m.count(parent))
                self.assertEqual(set(report['historical']),
                                 {'seth-broad-mc-v1', 'naroth-broad-reserve-v2', 'naroth-multiplicity-reserve-v3'})
                review = m.load(out / 'review-status.json')
                self.assertEqual(review['format'], 'naroth-research-observation-v2')
                self.assertEqual((review['phase'], review['active']), ('review_only', False))
                self.assertEqual((review['selected'], review['preferred']), ('parent', 'parent'))
                self.assertFalse(review['production_activated'])
                self.assertEqual(review['evaluation_sha256'], m.digest(out / 'evaluation.json'))
                self.assertIsInstance(review['waypoint_checkpoint'], int)
                self.assertTrue(topics.verify(out / 'waypoints.sqlite')['ok'])
                self.assertIn('PRAXIS_FINAL', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
