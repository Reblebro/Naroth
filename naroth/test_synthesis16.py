import tempfile, unittest, subprocess, sys, json
from pathlib import Path
from unittest.mock import patch
import synthesis as s, behavior as b, workflow as w, development as d, topics as t
ROOT=Path(__file__).parent

def spec(fn, pairs):return {'function':fn,'cases':[{'args':list(a),'expected':v} for a,v in pairs]}

def samples(fn, f, arity=2, vals=range(-3,4)):
    from itertools import product
    return spec(fn,[(a,f(*a)) for a in product(vals,repeat=arity)])

class Synthesis(unittest.TestCase):
    def test_sum(self):
        r=s.synthesize('def f(x,y):\n    return ',samples('f',lambda x,y:x+y));self.assertEqual(r['status'],'examples_fit');self.assertEqual(r['completion'],'x + y');self.assertEqual(r['training']['passed'],49)
    def test_compose(self):
        r=s.synthesize('def f(x,y):\n    return ',samples('f',lambda x,y:x*x+y*y),samples('f',lambda x,y:x*x+y*y,vals=range(10,15)));self.assertEqual(r['status'],'validation_pass')
    def test_difference_square(self):
        r=s.synthesize('def f(x,y):\n    return ',samples('f',lambda x,y:(x-y)*(x-y)));self.assertEqual(r['status'],'examples_fit')
    def test_conditional(self):
        r=s.synthesize('def f(x,y):\n    return ',samples('f',lambda x,y:x if x<y else y));self.assertEqual(r['status'],'examples_fit')
    def test_lazy_divide(self):
        r=s.synthesize('def f(x,y):\n    return ',samples('f',lambda x,y:x//y if y else 0));self.assertEqual(r['status'],'examples_fit')
    def test_bool_exact_type(self):
        r=s.synthesize('def f(x):\n    return ',samples('f',lambda x:x==0,1));self.assertEqual(r['status'],'examples_fit');self.assertTrue(all(type(c['actual']) is bool for c in r['training']['cases']))
    def test_integer_zero_not_bool(self):
        r=s.synthesize('def f(x):\n    return ',spec('f',[((0,),0)]));self.assertIs(type(r['training']['cases'][0]['actual']),int)
    def test_validation_never_selects(self):
        p='def f(x):\n    return ';fit=spec('f',[((0,),0),((1,),1)]);v1=spec('f',[((3,),3)]);v2=spec('f',[((3,),9)]);a=s.synthesize(p,fit,v1);c=s.synthesize(p,fit,v2);self.assertEqual(a['completion'],c['completion']);self.assertEqual(a['status'],'validation_pass');self.assertEqual(c['status'],'validation_failed')
    def test_overlap(self):
        p='def f(x):\n    return ';fit=spec('f',[((0,),0)]);self.assertRaises(ValueError,s.synthesize,p,fit,fit)
    def test_conflict(self):self.assertRaises(ValueError,s.synthesize,'def f(x):\n    return ',spec('f',[((0,),0),((0,),False)]))
    def test_arity(self):self.assertRaises(ValueError,s.synthesize,'def f(x):\n    return ',spec('f',[((0,1),0)]))
    def test_function_mismatch(self):self.assertRaises(ValueError,s.synthesize,'def f(x):\n    return ',spec('g',[((0,),0)]))
    def test_no_existing_body(self):self.assertRaises(ValueError,s.synthesize,'def f(x):\n    return x + ',spec('f',[((0,),0)]))
    def test_bound(self):
        r=s.synthesize('def f(x):\n    return ',spec('f',[((0,),100),((1,),200)]),attempts=1);self.assertIsNone(r['completion']);self.assertEqual(r['attempted'],1);self.assertEqual(r['stop'],'attempt_budget')
    def test_budget_validation(self):
        for kw in [{'attempts':0},{'states':999999},{'max_size':11},{'constants':[True]},{'constants':[1001]}]:
            with self.subTest(kw=kw):self.assertRaises(ValueError,s.synthesize,'def f(x):\n    return ',spec('f',[((0,),0)]),**kw)
    def test_constant_allowlist(self):
        r=s.synthesize('def f(x):\n    return ',samples('f',lambda x:x+17,1),constants=[17]);self.assertEqual(r['status'],'examples_fit')
    def test_overflow_and_errors(self):
        self.assertIsNone(s.op_value(lambda x:x*x,2**62));self.assertIsNone(s.op_value(lambda x:1//x,0));self.assertIsNone(s.op_value(lambda x:3, None))
    def test_determinism(self):
        fit=samples('f',lambda x,y:2*(x+y));p='def f(x,y):\n    return ';self.assertEqual(s.synthesize(p,fit),s.synthesize(p,fit))
    def test_no_torch(self):
        subprocess.run([sys.executable,'-c','import synthesis,sys; assert "torch" not in sys.modules'],cwd=ROOT,check=True)

class Archive(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name);self.db=root/'db.sqlite';self.src=root/'src';self.src.mkdir();self.f=self.src/'double.py';self.f.write_text('def double(x):\n    return \n');self.wid=w.create(self.db,'Arithmetic',self.src,'Investigate double');w.step(self.db,self.wid);self.item=d.list_items(self.db,self.wid,True)[0]['id'];self.fit=samples('double',lambda x:2*x,1);self.audit=samples('double',lambda x:2*x,1,range(11,20))
    def test_archive_and_reuse(self):
        before=self.f.read_bytes();r=s.archive(self.db,self.item,self.fit,self.audit);self.assertEqual(r['status'],'candidate_archived');self.assertEqual(r['candidate']['origin']['kind'],'example_synthesis');self.assertEqual(r['validation_evidence']['verdict'],'cases_passed');self.assertEqual(r['search_evidence']['after']['passed'],7);self.assertEqual(self.f.read_bytes(),before);self.assertTrue(t.verify(self.db)['ok']);again=s.archive(self.db,self.item,self.fit,self.audit);self.assertEqual(r['candidate']['id'],again['candidate']['id']);self.assertEqual(r['validation_evidence']['id'],again['validation_evidence']['id'])
    def test_stale(self):
        self.f.write_text('def double(x): return x');w.step(self.db,self.wid);self.assertRaises(ValueError,s.archive,self.db,self.item,self.fit,self.audit)
    def test_no_candidate_no_archived_code(self):
        r=s.archive(self.db,self.item,self.fit,self.audit,attempts=1);self.assertEqual(r['status'],'no_candidate');self.assertEqual(d.show(self.db,self.item)['candidates'],[])
    def test_failed_validation_archived_as_failure(self):
        r=s.archive(self.db,self.item,self.fit,samples('double',lambda x:3*x,1,range(11,20)));self.assertEqual(r['synthesis']['status'],'validation_failed');self.assertNotEqual(r['validation_evidence']['verdict'],'cases_passed')
