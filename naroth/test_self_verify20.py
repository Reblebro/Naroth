import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import self_verify as sv
import self_plan as sp
import self_dossier as sd
import topics

class VerifyMapTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'app';self.root.mkdir();self.db=self.root.parent/'db.sqlite'
        for name in sd.MODULES+sp.TESTS+sp.HELPERS:
            (self.root/name).write_text('# stub\n')
        (self.root/'hardware.py').write_text('def budget(x):\n    return x+1\ndef other():\n    return 2\n')
        (self.root/'test_runtime.py').write_text('''import hardware as hw
from hardware import other as second
class Tests:
    def helper(self):
        return hw.budget(2)
    def test_direct(self):
        hw.budget(3)
    def test_indirect(self):
        self.helper()
    def test_other(self):
        second()
    def test_unrelated(self):
        pass
''')
    def plan(self):
        return sp.plan(self.db,sd.full_audit(self.db,self.root)['id'],'hardware.py')['knowledge']
    def test_direct_and_indirect(self):
        r=sv.report(self.db,self.plan(),'budget');rows={x['test']:x for x in r['matched_cases']}
        self.assertEqual(set(rows),{'Tests.test_direct','Tests.test_indirect'})
        self.assertEqual(rows['Tests.test_indirect']['matches'][0]['helper_path'],['Tests.test_indirect','Tests.helper'])
        self.assertEqual(rows['Tests.test_direct']['matches'][0]['call_lines'],[7]);self.assertEqual(r['file_review_cases'],4)
    def test_all_symbols(self):
        r=sv.report(self.db,self.plan());self.assertEqual(r['symbols'],{'budget':2,'other':1});self.assertEqual(len(r['matched_cases']),3)
        rows={x['test']:x for x in r['matched_cases']}
        self.assertEqual(rows['Tests.test_other']['matches'], [{'symbol':'other','helper_path':['Tests.test_other'],'call_lines':[11],'relation':'direct'}])
    def test_unmatched_preserved(self):
        r=sv.report(self.db,self.plan(),'budget');self.assertEqual({c['test'] for c in r['unmatched_review_cases']},{'Tests.test_other','Tests.test_unrelated'});self.assertTrue(r['full_regression_required']);self.assertEqual(r['tests_executed'],0)
    def test_bad_symbol(self):
        with self.assertRaisesRegex(ValueError,'unique top-level'):sv.report(self.db,self.plan(),'unknown')
    def test_archived_source_not_live(self):
        p=self.plan();before=sv.report(self.db,p);(self.root/'test_runtime.py').write_text('');self.assertEqual(before,sv.report(self.db,p));self.assertEqual(sp.check(self.db,p)['status'],'stale')
    def test_read_only(self):
        p=self.plan();before=self.db.read_bytes();sv.report(self.db,p);self.assertEqual(before,self.db.read_bytes())
    def test_corrupt_evidence(self):
        p=self.plan()
        with topics.dbopen(self.db,True) as db:
            db.execute('UPDATE blobs SET body=? WHERE digest=?',('bad',sp.digest((self.root/'test_runtime.py').read_text())))
        with self.assertRaisesRegex(ValueError,'evidence mismatch'):sv.report(self.db,p)
    def test_local_import(self):
        rows,_=sv.test_map('def test_x():\n    from hardware import budget as b\n    b(1)\ndef test_y():\n    b(1)\n','hardware',{'budget'})
        self.assertEqual([len(r['matches']) for r in rows],[1,0])
    def test_recursive_helper_cycle(self):
        rows,_=sv.test_map('import hardware\ndef a():\n    b()\ndef b():\n    a()\n    hardware.budget(1)\ndef test_a():\n    a()\n','hardware',{'budget'})
        self.assertEqual(rows[0]['matches'][0]['helper_path'],['test_a','a','b'])
    def test_ambiguous_helper(self):
        rows,duplicates=sv.test_map('import hardware\ndef a():\n    hardware.budget(1)\ndef a():\n    pass\ndef test_a():\n    a()\n','hardware',{'budget'})
        self.assertEqual(duplicates,['a']);self.assertEqual(rows[0]['matches'],[])
    def test_nested_def_not_attributed(self):
        rows,_=sv.test_map('import hardware\ndef test_x():\n    def inner():\n        hardware.budget(1)\n','hardware',{'budget'});self.assertEqual(rows[0]['matches'],[])
    def test_no_execution(self):
        marker=self.root.parent/'marker';(self.root/'test_runtime.py').write_text(f'import hardware\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\ndef test_x():\n    hardware.budget(1)\n');sv.report(self.db,self.plan());self.assertFalse(marker.exists())
    def test_missing_file(self):
        (self.root/'test_runtime.py').unlink();r=sv.report(self.db,self.plan());self.assertIn('test_runtime.py',r['unavailable'])
    def test_parse_error(self):
        (self.root/'test_runtime.py').write_text('def x(:');r=sv.report(self.db,self.plan());self.assertIn('test_runtime.py',r['unavailable'])
    def test_direct_preferred(self):
        rows,_=sv.test_map('import hardware\ndef helper():\n    hardware.budget(1)\ndef test_x():\n    helper()\n    hardware.budget(2)\n','hardware',{'budget'});self.assertEqual(rows[0]['matches'][0]['relation'],'direct')

    def cli(self,*args):
        old=sys.argv;sys.argv=['self_verify.py','--db',str(self.db),*map(str,args)]
        buf=io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):sv.main()
        finally:sys.argv=old
        return json.loads(buf.getvalue())
    def test_main_report(self):
        p=self.plan()
        r=self.cli('self-verify',p,'--symbol','budget')
        self.assertEqual(r['symbol'],'budget')
        self.assertEqual({x['test'] for x in r['matched_cases']},{'Tests.test_direct','Tests.test_indirect'})
        self.assertEqual(r['tests_executed'],0)

if __name__=='__main__':unittest.main()
