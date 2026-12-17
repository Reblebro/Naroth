import io
import json
import shutil
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import torch
import native
import multiplicity99 as m
import cognition_train97 as prev
import multiplicity_select99 as select

ROOT = Path(__file__).resolve().parent


class MultiplicitySelectTests(unittest.TestCase):
    def metrics(self, choice, free, replay=1.0, code=10, dialogue=10):
        return {"choice": {"correct_both": choice, "total": 240},
                "free": {"correct": free, "total": 48, "groups": {"code": code, "dialogue": dialogue}},
                "replay_loss": replay}

    def test_summary_uses_composite_score(self):
        summary = select.summary(self.metrics(120, 24))
        self.assertEqual(summary["paired"], 120)
        self.assertEqual(summary["free"], 24)
        self.assertEqual(summary["free_groups"], {"code": 10, "dialogue": 10})
        self.assertEqual(summary["replay_loss"], 1.0)
        self.assertEqual(summary["composite"], 1.0)

    def test_choose_requires_complete_matrix_and_development_gain(self):
        base = self.metrics(100, 20)
        rows = {
            "control": dict(status="verified", selected_step=400, parameters=100, metrics=self.metrics(120, 24, replay=1.1)),
            "depth": dict(status="verified", selected_step=400, parameters=120, metrics=self.metrics(140, 26, replay=1.1, code=11, dialogue=11)),
            "compose": dict(status="verified", selected_step=400, parameters=110, metrics=self.metrics(120, 24, replay=1.1)),
        }
        self.assertEqual(select.choose(rows, base), ("depth", "development_only"))
        partial = dict(rows)
        partial.pop("compose")
        self.assertEqual(select.choose(partial, base), ("parent", "incomplete_matrix"))
        no_gain = {arm: dict(row, metrics=dict(base)) for arm, row in rows.items()}
        self.assertEqual(select.choose(no_gain, base), ("parent", "no_development_gain"))

    def test_main_verifies_local_worker_fixtures_and_retains_parent(self):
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
                now = time.time()
                manifests = temp / 'manifests'
                manifests.mkdir()
                arms = temp / 'arms'
                for arm in m.ARMS:
                    contract = m.manifest(arm, commit, run, now)
                    m.save(manifests / (arm + '.json'), contract)
                    folder = arms / ('multiplicity-' + arm)
                    folder.mkdir(parents=True)
                    shutil.copyfile(parent_path, folder / 'candidate.pt')
                    shutil.copyfile(parent_path, folder / 'resume.pt')
                    candidate = folder / 'candidate.pt'
                    resume = folder / 'resume.pt'
                    receipt = dict(format='naroth-worker-receipt-v1', id=contract['id'], strategy=arm,
                                   commit=commit, run=run, manifest_sha256=m.objhash(contract),
                                   parent_sha256=contract['parent_sha256'], candidate_sha256=m.digest(candidate),
                                   resume_sha256=m.digest(resume), candidate_bytes=candidate.stat().st_size,
                                   selected_step=0, updates=contract['steps'], parameters=m.count(parent),
                                   selected_parameters=m.count(parent), growth_identity_max_error=0.0,
                                   base=base, selected=base, history=[], tokens=1000, padded_positions=2000,
                                   wall_seconds=1.0, cpu_seconds=0.5, peak_rss_mib=100.0,
                                   status='complete', backend='native-neural')
                    m.save(folder / 'receipt.json', receipt)
                out = temp / 'selection'
                stdout = io.StringIO()
                argv = ['multiplicity_select99.py', '--parent', str(parent_path), '--manifests', str(manifests),
                        '--arms', str(arms), '--out', str(out), '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                    select.main()
                self.assertEqual(sorted(x.name for x in out.iterdir()),
                                 ['failure-isolation.json', 'selection.json', 'winner.pt'])
                decision = m.load(out / 'selection.json')
                self.assertEqual(decision['format'], 'naroth-selection-v1')
                self.assertEqual((decision['winner'], decision['reason']), ('parent', 'no_development_gain'))
                self.assertFalse(decision['production_authorized'])
                self.assertEqual(decision['winner_sha256'], parent_hash)
                self.assertEqual(decision['base']['choice'], base['choice'])
                self.assertEqual(decision['base']['free'], base['free'])
                self.assertLess(abs(decision['base']['replay_loss'] - base['replay_loss']), 1e-5)
                for arm in m.ARMS:
                    row = decision['arms'][arm]
                    self.assertEqual(row['status'], 'verified')
                    self.assertEqual(row['selected_step'], 0)
                    self.assertEqual(row['candidate_sha256'], parent_hash)
                    self.assertEqual(row['parameters'], m.count(parent))
                    self.assertEqual(row['summary'], select.summary(base))
                isolation = m.load(out / 'failure-isolation.json')
                self.assertEqual(isolation, dict(simulated_missing_worker='depth',
                                                 remaining=sorted(set(m.ARMS) - {'depth'}),
                                                 fallback='parent', original_winner='parent', verified=True))
                self.assertEqual((out / 'winner.pt').read_bytes(), parent_path.read_bytes())
                self.assertIn('SELECT', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
