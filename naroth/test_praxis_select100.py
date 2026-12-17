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
import praxis_select100 as select

ROOT = Path(__file__).resolve().parent


class PraxisSelectTests(unittest.TestCase):
    def base(self):
        return {"correct": 10, "represented": 4, "paired": 5, "choice": 20, "replay_loss": 1.0,
                "median_seconds": 1.0,
                "groups": {g: 2 for g in ("arithmetic", "construction", "code", "retrieval", "planning", "dialogue")}}

    def row(self, step, correct, parameters):
        metric = self.base()
        metric.update(correct=correct)
        return {"status": "verified", "selected_step": step, "parameters": parameters, "metric": metric}

    def test_compact_removes_details(self):
        value = {"correct": 3, "details": [{"x": 1}], "groups": {"code": 1}}
        self.assertEqual(select.compact(value), {"correct": 3, "groups": {"code": 1}})

    def test_choose_requires_complete_matrix_and_picks_best_eligible(self):
        base = self.base()
        rows = {"generative": self.row(600, 12, 100),
                "copy": self.row(900, 14, 120),
                "contrast": self.row(0, 20, 80)}
        self.assertEqual(select.choose(rows, base), ("copy", "development_only"))
        partial = dict(rows)
        partial.pop("copy")
        self.assertEqual(select.choose(partial, base), ("parent", "incomplete_matrix"))
        no_gain = {arm: dict(row, metric=dict(base)) for arm, row in rows.items()}
        self.assertEqual(select.choose(no_gain, base), ("parent", "no_eligible_candidate"))

    def test_main_verifies_local_arm_fixtures_and_retains_parent(self):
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
                manifests = temp / 'manifests'
                manifests.mkdir()
                arms = temp / 'arms'
                for arm in p.ARMS:
                    contract = p.manifest(arm, commit, run)
                    m.save(manifests / (arm + '.json'), contract)
                    folder = arms / ('praxis-' + arm)
                    folder.mkdir(parents=True)
                    shutil.copyfile(parent_path, folder / 'candidate.pt')
                    shutil.copyfile(parent_path, folder / 'resume.pt')
                    candidate = folder / 'candidate.pt'
                    resume = folder / 'resume.pt'
                    receipt = dict(format='naroth-praxis-receipt-v1', status='complete', backend='native-neural',
                                   arm=arm, commit=commit, run=run, parent_sha256=plan['parent_sha256'],
                                   manifest_sha256=m.objhash(contract), updates=plan['steps'], selected_step=0,
                                   seconds=1.0, cpu_seconds=0.5, peak_mib=100.0, tokens=1000, target_tokens=500,
                                   padded_positions=2000, candidate_sha256=m.digest(candidate),
                                   resume_sha256=m.digest(resume), candidate_bytes=candidate.stat().st_size,
                                   selected_parameters=m.count(parent), initial_logit_error=0.0,
                                   base=base, selected=base, history=[])
                    m.save(folder / 'receipt.json', receipt)
                out = temp / 'selection'
                stdout = io.StringIO()
                argv = ['praxis_select100.py', '--parent', str(parent_path), '--manifests', str(manifests),
                        '--arms', str(arms), '--out', str(out), '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                    select.main()
                self.assertEqual(sorted(x.name for x in out.iterdir()),
                                 ['failure-isolation.json', 'selection.json', 'winner.pt'])
                decision = m.load(out / 'selection.json')
                self.assertEqual(decision['format'], 'naroth-praxis-selection-v1')
                self.assertEqual((decision['winner'], decision['reason']), ('parent', 'no_eligible_candidate'))
                self.assertFalse(decision['production_authorized'])
                self.assertEqual(decision['winner_sha256'], parent_hash)
                self.assertEqual(decision['base']['correct'], base['correct'])
                self.assertEqual(decision['base']['groups'], base['groups'])
                self.assertEqual(decision['base']['choice'], base['choice'])
                self.assertLess(abs(decision['base']['replay_loss'] - base['replay_loss']), 1e-5)
                for arm in p.ARMS:
                    row = decision['arms'][arm]
                    self.assertEqual(row['status'], 'verified')
                    self.assertEqual(row['selected_step'], 0)
                    self.assertEqual(row['architecture'], 'byte')
                    self.assertEqual(row['candidate_sha256'], parent_hash)
                    self.assertEqual(row['parameters'], m.count(parent))
                isolation = m.load(out / 'failure-isolation.json')
                self.assertEqual(isolation, dict(missing='parent', corrupt='parent',
                                                 retained=sorted(p.ARMS), actual_failure=False))
                self.assertEqual((out / 'winner.pt').read_bytes(), parent_path.read_bytes())
                self.assertIn('PRAXIS_SELECT', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
