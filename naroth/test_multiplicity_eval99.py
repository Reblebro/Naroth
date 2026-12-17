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
import multiplicity_eval99 as ev
import multiplicity99 as m
import multiplicity_select99 as ms
import cognition_train97 as prev
import topics

ROOT = Path(__file__).resolve().parent


class MultiplicityEvalTests(unittest.TestCase):
    def test_validate_real_reserve_and_rejects_bad_id(self):
        data = m.load(m.ROOT / "multiplicity/reserve-v3.json")
        rows, free = ev.validate(data)
        self.assertEqual((len(rows), len(free)), (240, 48))
        with self.assertRaisesRegex(ValueError, "reserve ID"):
            ev.validate(dict(data, id="wrong"))

    def test_compare_paired_groups(self):
        rows_a = [{"id": str(i), "domain": "d1" if i < 4 else "d2", "family": i % 2, "correct": i < 2} for i in range(8)]
        rows_b = [{"id": r["id"], "domain": r["domain"], "family": r["family"], "correct": i < 3} for i, r in enumerate(rows_a)]
        a = {"correct": 2, "rows": rows_a}
        b = {"correct": 3, "rows": rows_b}
        result = ev.compare(a, b)
        self.assertEqual((result["before"], result["after"], result["total"]), (2, 3, 8))
        self.assertEqual((result["wins"], result["losses"]), (1, 0))
        self.assertEqual(result["delta_pp"], 12.5)
        self.assertEqual(result["families"], 4)
        self.assertIsInstance(result["gain_established"], bool)
        with self.assertRaisesRegex(ValueError, "task identity"):
            ev.compare(a, dict(b, rows=rows_b[::-1]))

    def test_record_archives_decision_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "waypoints.sqlite"
            decision = {"run": "run-9", "commit": "a" * 40, "parent_sha256": "b" * 64,
                        "winner": "depth", "winner_sha256": "c" * 64,
                        "arms": {"control": {"status": "verified", "candidate_sha256": "d" * 64,
                                             "receipt_sha256": "e" * 64, "summary": {"composite": 0.8}},
                                 "depth": {"status": "verified", "candidate_sha256": "f" * 64,
                                           "receipt_sha256": "1" * 64, "summary": {"composite": 1.0}},
                                 "compose": {"status": "unavailable", "reason": "timeout"}}}
            report = {"comparison": {"delta_pp": 3.0}, "preferred": "depth"}
            checkpoint = ev.record(db, decision, report, "2" * 64)
            self.assertIsInstance(checkpoint, int)
            with topics.dbopen(db) as conn:
                titles = sorted(r[0] for r in conn.execute("SELECT title FROM knowledge"))
            self.assertEqual(titles, ["Multiplicity run-9", "Multiplicity run-9 compose",
                                      "Multiplicity run-9 control", "Multiplicity run-9 depth"])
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
            plan = json.loads((ROOT / 'multiplicity/plan.json').read_text())
            plan['parent_sha256'] = parent_hash
            plan_path = temp / 'plan.json'
            plan_path.write_text(json.dumps(plan))
            with patch.object(m, 'PLAN', plan_path):
                _, _, dv, df = m.datasets()
                _, rv = prev.replay_rows(m.ROOT / 'retrieval-train.jsonl')
                base = m.dev_metrics(parent, dv, df, rv)
                commit, run = 'a' * 40, '1'
                selection = temp / 'selection'
                selection.mkdir()
                shutil.copyfile(parent_path, selection / 'winner.pt')
                arms = {}
                for arm in m.ARMS:
                    folder = temp / 'arms' / ('multiplicity-' + arm)
                    folder.mkdir(parents=True)
                    shutil.copyfile(parent_path, folder / 'candidate.pt')
                    shutil.copyfile(parent_path, folder / 'resume.pt')
                    receipt = dict(format='naroth-worker-receipt-v1', id='multiplicity-99-' + arm,
                                   strategy=arm, commit=commit, run=run, manifest_sha256='0' * 64,
                                   parent_sha256=parent_hash, candidate_sha256=parent_hash,
                                   resume_sha256=parent_hash, candidate_bytes=parent_path.stat().st_size,
                                   selected_step=0, updates=plan['steps'], parameters=m.count(parent),
                                   selected_parameters=m.count(parent), growth_identity_max_error=0.0,
                                   base=base, selected=base, history=[], tokens=1000, padded_positions=2000,
                                   wall_seconds=1.0, cpu_seconds=0.5, peak_rss_mib=100.0,
                                   status='complete', backend='native-neural')
                    m.save(folder / 'receipt.json', receipt)
                    arms[arm] = dict(status='verified', selected_step=0, parameters=m.count(parent),
                                     metrics=base, summary=ms.summary(base), candidate_sha256=parent_hash,
                                     receipt_sha256=m.digest(folder / 'receipt.json'), resume_sha256=parent_hash,
                                     tokens=1000, padded_positions=2000, wall_seconds=1.0,
                                     cpu_seconds=0.5, peak_rss_mib=100.0,
                                     candidate_bytes=parent_path.stat().st_size,
                                     growth_identity_max_error=0.0)
                decision = dict(format='naroth-selection-v1', run=run, commit=commit, parent_sha256=parent_hash,
                                winner='parent', reason='local fixture', winner_sha256=parent_hash,
                                base=base, arms=arms, production_authorized=False)
                m.save(selection / 'selection.json', decision)
                out = temp / 'evaluation'
                stdout = io.StringIO()
                argv = ['multiplicity_eval99.py', '--parent', str(parent_path), '--selection', str(selection),
                        '--out', str(out), '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                    ev.main()
                self.assertEqual(sorted(x.name for x in out.iterdir()),
                                 ['evaluation.json', 'review-status.json', 'waypoints.sqlite'])
                report = m.load(out / 'evaluation.json')
                self.assertEqual(report['format'], 'naroth-final-evaluation-v1')
                self.assertEqual(report['benchmark'], 'naroth-multiplicity-reserve-v3')
                self.assertEqual((report['selection'], report['preferred']), ('parent', 'parent'))
                self.assertFalse(report['production_authorized'])
                self.assertFalse(report['installed'])
                self.assertEqual(report['before']['correct'], report['after']['correct'])
                self.assertEqual(report['before']['total'], 240)
                self.assertEqual(report['free_before']['correct'], report['free_after']['correct'])
                self.assertEqual(report['free_before']['total'], 48)
                self.assertEqual(report['comparison']['delta_pp'], 0)
                self.assertEqual(report['dataset_sha256'], m.digest(ev.RESERVE))
                self.assertEqual(report['selection_sha256'], m.digest(selection / 'selection.json'))
                self.assertEqual(report['candidate_sha256'], parent_hash)
                self.assertEqual(report['parent_parameters'], m.count(parent))
                self.assertEqual(report['candidate_parameters'], m.count(parent))
                self.assertEqual(set(report['historical']),
                                 {'seth-broad-mc-v1', 'naroth-broad-reserve-v2'})
                review = m.load(out / 'review-status.json')
                self.assertEqual(review['format'], 'naroth-research-observation-v1')
                self.assertEqual((review['phase'], review['active']), ('review_only', False))
                self.assertEqual((review['winner'], review['preferred']), ('parent', 'parent'))
                self.assertFalse(review['production_activated'])
                self.assertEqual(review['evaluation_sha256'], m.digest(out / 'evaluation.json'))
                self.assertIsInstance(review['waypoint_checkpoint'], int)
                self.assertTrue(topics.verify(out / 'waypoints.sqlite')['ok'])
                self.assertIn('FINAL99', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
