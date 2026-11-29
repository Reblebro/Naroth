import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import first_session as fs

class FirstSessionTests(unittest.TestCase):
    def test_missing_model(self):
        with tempfile.TemporaryDirectory() as d:
            r=fs.model_check(Path(d)/'missing.pt')
            self.assertFalse(r['present']); self.assertFalse(r['forward_ok'])
    def test_invalid_model(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.pt';p.write_bytes(b'not a checkpoint')
            r=fs.model_check(p);self.assertTrue(r['present']);self.assertFalse(r['loaded']);self.assertIn('error',r)
            self.assertNotIn(d,json.dumps(r))
    def test_oversize(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'big.pt'
            with p.open('wb') as f:f.truncate(64*1024*1024+1)
            self.assertEqual(fs.model_check(p)['error'],'checkpoint_too_large')
    def test_real_model(self):
        fs.torch.set_num_threads(2)
        r=fs.model_check(fs.ROOT/'seed'/'reading.pt')
        self.assertTrue(r['forward_ok']);self.assertEqual(r['parameters'],266400)
    def test_paths(self):
        p=fs.locations(Path('/app'),Path('/state'))
        self.assertEqual(p['general'],Path('/state/development-v49/best.pt'))
        self.assertEqual(p['reading'],Path('/app/seed/reading.pt'))
    def test_real_practice_and_flow(self):
        with tempfile.TemporaryDirectory() as d, patch.object(fs,'model_check',return_value={'forward_ok':True}):
            r=fs.collect(state=Path(d))
        self.assertEqual(r['status'],'pass');self.assertEqual(r['checks']['repairs_passed'],4)
        self.assertEqual(sum(x['counts']['after'] for x in r['repairs']),105)
        self.assertTrue(r['checks']['comprehension_passed'])
        self.assertNotIn(d,json.dumps(r))
    def test_failed_models_reported(self):
        with tempfile.TemporaryDirectory() as d, patch.object(fs.practice,'run',side_effect=ValueError('private path')):
            r=fs.collect(root=Path(d),state=Path(d))
        self.assertEqual(r['status'],'needs_review');self.assertEqual(r['checks']['models_passed'],0)
        self.assertEqual(r['checks']['repairs_passed'],0);self.assertNotIn('private path',json.dumps(r))
        self.assertTrue(r['checks']['comprehension_passed'])
