import json
import tempfile
import unittest
from pathlib import Path
import self_dossier as sd
import self_plan as sp
import self_handoff as h
import topics

class HandoffTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)/'private-root';self.root.mkdir();self.db=self.root.parent/'db.sqlite'
        for name in sd.MODULES+sp.TESTS+sp.HELPERS:
            (self.root/name).write_text('# stub\n')
        self.body='@decorator\ndef budget(x):\n    return x+1\n\ndef other():\n    return 2\n'
        self.test='import hardware as hw\nclass Tests:\n    def helper(self):\n        return hw.budget(2)\n    def test_a(self):\n        self.helper()\n    def test_b(self):\n        self.helper()\n    def test_other(self):\n        pass\n'
        (self.root/'hardware.py').write_text(self.body)
        (self.root/'test_runtime.py').write_text(self.test)
        self.k=sp.plan(self.db,sd.full_audit(self.db,self.root)['id'],'hardware.py')['knowledge']
    def test_exact_source(self):
        r=h.export(self.db,self.k,'budget');self.assertEqual(r['target']['source'],'@decorator\ndef budget(x):\n    return x+1\n');self.assertEqual(r['target']['excerpt_sha256'],sp.digest(r['target']['source']))
    def test_helpers_and_dedup(self):
        r=h.export(self.db,self.k,'budget');self.assertEqual(r['matched_test_count'],2);self.assertEqual({x['symbol'] for x in r['test_excerpts']},{'Tests.helper','Tests.test_a','Tests.test_b'});self.assertEqual(len(r['test_excerpts']),3)
    def test_no_absolute_root_metadata(self):
        self.assertNotIn(str(self.root),str(h.export(self.db,self.k,'budget')))
    def test_readonly_and_historical(self):
        before=self.db.read_bytes();a=h.export(self.db,self.k,'budget');(self.root/'hardware.py').write_text('');self.assertEqual(a,h.export(self.db,self.k,'budget'));self.assertEqual(before,self.db.read_bytes());self.assertEqual(a['tests_executed'],0)
    def test_limit(self):
        r=h.export(self.db,self.k,'budget',max_tests=1);self.assertEqual(len(r['included_tests']),1);self.assertEqual(len(r['omitted_tests']),1)
    def test_zero(self):
        r=h.export(self.db,self.k,'budget',max_tests=0);self.assertEqual(r['test_excerpts'],[]);self.assertEqual(len(r['omitted_tests']),2)
    def test_unknown(self):
        with self.assertRaises(ValueError):h.export(self.db,self.k,'unknown')
    def test_invalid_budget(self):
        for x in [-1,17,True]:
            with self.assertRaises(ValueError):h.export(self.db,self.k,'budget',max_tests=x)
    def test_corrupt_source(self):
        with topics.dbopen(self.db,True) as db:db.execute('UPDATE blobs SET body=? WHERE digest=?',('bad',sp.digest(self.body)))
        with self.assertRaises(ValueError):h.export(self.db,self.k,'budget')
    def test_huge_definition(self):
        body='def f():\n    return '+repr('x'*25000)+'\n'
        with self.assertRaises(ValueError):h.excerpt('a.py',body,'f',{'revision':1,'sha256':sp.digest(body)})
    def test_outside_plan_paths_rejected(self):
        with topics.dbopen(self.db,True) as db:
            raw=db.execute('SELECT b.body FROM knowledge k JOIN blobs b ON b.digest=k.digest WHERE k.id=?',(self.k,)).fetchone()[0]
            plan=json.loads(raw);plan['unavailable']['outside.py']='missing'
            body=json.dumps(plan,sort_keys=True,ensure_ascii=False,separators=(',',':'))
            digest=topics.put_blob(db,body);db.execute('UPDATE knowledge SET digest=? WHERE id=?',(digest,self.k))
        with self.assertRaisesRegex(ValueError,'Invalid plan scope'):
            h.export(self.db,self.k,'budget')
