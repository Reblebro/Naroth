import ast, contextlib, io, json, tempfile, unittest, subprocess, sys
from pathlib import Path
from unittest.mock import patch
import repair as r, behavior, synthesis, workflow, development, topics
from test_synthesis16 import samples, spec

class RepairTests(unittest.TestCase):
    def setUp(self):
        self.fit=samples('f',lambda a,b:a+b)
        self.audit=samples('f',lambda a,b:a+b,vals=range(10,15))
        self.body='def f(a,b):\n    return a-b\n'
    def test_local_repair(self):
        x=r.propose(self.body,self.fit,self.audit);self.assertEqual(x['status'],'validated_proposal');self.assertEqual(x['method'],'local_mutation');self.assertEqual(x['after_search']['passed'],49);self.assertEqual(x['validation_delta']['regressions'],0)
    def test_fallback(self):
        x=r.propose(self.body,self.fit,self.audit,local_limit=0);self.assertEqual(x['method'],'bounded_synthesis');self.assertEqual(x['status'],'validated_proposal')
    def test_already_good(self):
        x=r.propose(self.body.replace('-','+'),self.fit,self.audit);self.assertEqual(x['status'],'baseline_fits_search');self.assertIsNone(x['candidate'])
    def test_validation_not_selection(self):
        a=r.propose(self.body,self.fit,self.audit);b=r.propose(self.body,self.fit,samples('f',lambda a,b:a*b,vals=range(10,15)));self.assertEqual(a['candidate'],b['candidate']);self.assertEqual(b['status'],'validation_failed')
    def test_validation_not_trigger(self):
        x=r.propose(self.body.replace('-','+'),self.fit,samples('f',lambda a,b:a*b,vals=range(10,15)));self.assertEqual(x['status'],'baseline_fits_search');self.assertEqual(x['before_validation']['status'],'fail');self.assertIsNone(x['candidate'])
    def test_overlap(self):
        with self.assertRaises(ValueError):r.propose(self.body,self.fit,self.fit)
    def test_unsupported(self):
        for body in ['def f(a,b): return print(a)','import os\ndef f(a,b): return a+b','def f(a,b): return a.real','def f(a,b): return a+b\ndef g(): return 1']:
            with self.subTest(body=body),self.assertRaises(ValueError):r.propose(body,self.fit,self.audit)
    def test_utf8_and_comments(self):
        body='# café\ndef f(a,b):\n    return a-b  # keep this\n';x=r.propose(body,self.fit,self.audit);self.assertEqual(x['candidate'],'# café\ndef f(a,b):\n    return (a + b)  # keep this\n')
    def test_multiline(self):
        body='def f(a,b):\n    return (a\n            - b) # retained\n';x=r.propose(body,self.fit,self.audit);self.assertTrue(x['candidate'].endswith(') # retained\n'));self.assertEqual(x['status'],'validated_proposal')
    def test_single_node_shared_operator(self):
        expr=ast.parse('a+b+c',mode='eval').body
        candidates=[ast.unparse(x) for x in r.mutations(expr,['a','b','c'],[0,1])];self.assertIn('a - b + c',candidates);self.assertIn('a + b - c',candidates);self.assertNotIn('a - b - c',candidates)
    def test_budget(self):
        x=r.propose(self.body,self.fit,self.audit,local_limit=0,attempts=1);self.assertEqual(x['status'],'no_candidate');self.assertIsNone(x['candidate'])
    def test_no_neural(self):
        subprocess.run([sys.executable,'-c','import repair,sys;assert "torch" not in sys.modules'],check=True)
    def test_bound(self):
        for kw in ({'local_limit':257},{'constants':[False]},{'states':0}):
            with self.assertRaises(ValueError):r.propose(self.body,self.fit,self.audit,**kw)
    def test_bool(self):
        x=r.propose('def f(a): return a<0',samples('f',lambda a:a<=0,1),samples('f',lambda a:a<=0,1,range(10,15)));self.assertEqual(x['status'],'validated_proposal');self.assertIs(type(x['after_search']['cases'][0]['actual']),bool)
    def test_candidate_fails_independent_fit_check(self):
        with patch.object(r.synthesis,'synthesize',return_value={'attempted':1,'stop':'stub','completion':'a*b'}):
            with self.assertRaisesRegex(RuntimeError,'Selected candidate failed independent fit check'):
                r.propose(self.body,self.fit,self.audit,local_limit=0)

class ArchiveRepairTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);self.db=root/'db.sqlite';self.src=root/'src';self.src.mkdir();self.file=self.src/'sum.py';self.file.write_text('def f(a,b):\n    return a-b\n');self.wid=workflow.create(self.db,'Arithmetic',self.src,'Investigate return');workflow.step(self.db,self.wid);self.iid=development.list_items(self.db,self.wid,True)[0]['id'];self.fit=samples('f',lambda a,b:a+b);self.audit=samples('f',lambda a,b:a+b,vals=range(10,15))
    def test_archive(self):
        before=self.file.read_bytes();x=r.archive(self.db,self.iid,self.fit,self.audit);self.assertEqual(x['archived_candidate']['origin']['kind'],'arithmetic_repair');self.assertEqual(x['validation_evidence']['verdict'],'cases_passed');self.assertEqual(before,self.file.read_bytes());self.assertTrue(topics.verify(self.db)['ok']);y=r.archive(self.db,self.iid,self.fit,self.audit);self.assertEqual(x['archived_candidate']['id'],y['archived_candidate']['id'])
    def test_stale(self):
        self.file.write_text('def f(a,b): return a*b\n');workflow.step(self.db,self.wid)
        with self.assertRaises(ValueError):r.archive(self.db,self.iid,self.fit,self.audit)
    def test_failed_archive(self):
        x=r.archive(self.db,self.iid,self.fit,samples('f',lambda a,b:a*b,vals=range(10,15)));self.assertEqual(x['status'],'validation_failed');self.assertNotEqual(x['validation_evidence']['verdict'],'cases_passed')
    def test_archive_no_candidate(self):
        x=r.archive(self.db,self.iid,self.fit,self.audit,local_limit=0,attempts=1)
        self.assertEqual(x['status'],'no_candidate');self.assertIsNone(x['candidate'])
    def test_main_work_repair(self):
        fit_path=self.file.parent/'fit.json';fit_path.write_text(json.dumps(self.fit))
        audit_path=self.file.parent/'audit.json';audit_path.write_text(json.dumps(self.audit))
        argv=['repair.py','--db',str(self.db),'work-repair',str(self.iid),str(fit_path),str(audit_path)]
        buf=io.StringIO()
        with patch.object(sys,'argv',argv),contextlib.redirect_stdout(buf):r.main()
        out=json.loads(buf.getvalue())
        self.assertEqual(out['archived_candidate']['origin']['kind'],'arithmetic_repair')
if __name__=='__main__':unittest.main()
