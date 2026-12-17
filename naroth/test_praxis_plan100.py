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
import praxis_plan100 as plan

ROOT = Path(__file__).resolve().parent


class PraxisPlanTests(unittest.TestCase):
    def test_main_writes_manifests_and_diagnosis_from_local_archive(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            torch.manual_seed(123)
            parent = native.Seth(**m.PARENT_CONFIG)
            parent.eval()
            parent_path = temp / 'parent.pt'
            native.save(dict(config=parent.config, model=parent.state_dict(), step=13050), parent_path)
            parent_hash = m.digest(parent_path)
            pplan = json.loads((ROOT / 'praxis/plan.json').read_text())
            pplan['parent_sha256'] = parent_hash
            pplan['compose_sha256'] = parent_hash
            pplan_path = temp / 'praxis-plan.json'
            pplan_path.write_text(json.dumps(pplan))
            mplan = json.loads((ROOT / 'multiplicity/plan.json').read_text())
            mplan['parent_sha256'] = parent_hash
            archive = temp / 'archive'
            (archive / 'parent').mkdir(parents=True)
            (archive / 'compose').mkdir()
            (archive / 'final').mkdir()
            shutil.copyfile(parent_path, archive / 'parent' / 'candidate.pt')
            shutil.copyfile(parent_path, archive / 'compose' / 'candidate.pt')
            with patch.object(p, 'PLAN', pplan_path), patch.object(m, 'plan', lambda: mplan):
                tr, dv = p.datasets()
                _, _, cd, _ = m.datasets()
                _, rv = prev.replay_rows(p.ROOT / 'retrieval-train.jsonl')
                base = p.development(parent, dv, cd, rv)
                m.save(archive / 'final' / 'evaluation.json', {'free_after': {'details': base['details']}})
                m.save(archive / 'compose' / 'receipt.json', {'selected': {'free': {'details': base['details']}}})
                out = temp / 'diagnosis'
                stdout = io.StringIO()
                commit, run = 'a' * 40, '1'
                argv = ['praxis_plan100.py', '--archive', str(archive), '--out', str(out),
                        '--commit', commit, '--run', run]
                with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                    plan.main()
                self.assertEqual(sorted(x.name for x in out.iterdir()),
                                 ['contrast.json', 'copy.json', 'diagnosis.json', 'generative.json'])
                diagnosis = m.load(out / 'diagnosis.json')
                self.assertEqual(diagnosis['format'], 'naroth-praxis-diagnosis-v1')
                self.assertEqual(diagnosis['parent_sha256'], parent_hash)
                self.assertEqual(diagnosis['compose_sha256'], parent_hash)
                self.assertEqual(diagnosis['parent']['correct'], base['correct'])
                self.assertEqual(diagnosis['parent']['groups'], base['groups'])
                self.assertEqual(diagnosis['compose']['correct'], base['correct'])
                self.assertEqual(diagnosis['train']['rows'], len(tr) * 2)
                self.assertEqual(diagnosis['dev']['rows'], len(dv) * 2)
                self.assertEqual(set(diagnosis['historical_compose_dev']), set(p.FAMILIES))
                self.assertEqual(set(diagnosis['historical_compose_final']), set(p.FAMILIES))
                self.assertTrue(diagnosis['tokenizer']['roundtrip'])
                self.assertGreater(diagnosis['max_prompt_bytes'], 0)
                self.assertIn('actual generated behavior', diagnosis['scope'])
                for arm in p.ARMS:
                    self.assertEqual(m.load(out / (arm + '.json')), p.manifest(arm, commit, run))
                self.assertIn('PRAXIS_PLAN', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
