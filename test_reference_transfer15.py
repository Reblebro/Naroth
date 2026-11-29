import ast, tempfile, unittest, subprocess, sys
from pathlib import Path
from unittest.mock import patch
import reference_transfer as r, grounded, development, topics, workflow
ROOT=Path(__file__).parent
class Refinements(unittest.TestCase):
    def pair(self,expr,params='a,b',dst='x,y',tokens=48):return r.resolve_pair(f'def f({params}): return {expr}\ndef f({dst}):\n    return ',tokens)
    def test_nested(self):self.assertEqual(self.pair('min(max(a,b),10)')['completion'],'min(max(x, y), 10)')
    def test_simultaneous_rename(self):self.assertEqual(self.pair('a-b',dst='b,a')['completion'],'b - a')
    def test_chain(self):self.assertEqual(self.pair('a.strip().lower()', 'a','x')['completion'],'x.strip().lower()')
    def test_index(self):self.assertEqual(self.pair('a[0]+a[-1]','a','x')['completion'],'x[0] + x[-1]')
    def test_slice(self):self.assertEqual(self.pair('a[::-1]','a','x')['completion'],'x[::-1]')
    def test_conditional(self):self.assertEqual(self.pair('a if a>b else b')['completion'],'x if x > y else y')
    def test_builtin_collision(self):
        for src,dst,expr in [('a','len','len(a)'),('len','x','len(len)'),('a','x','outside(a)'),('a','x','a.__class__()')]:self.assertEqual(self.pair(expr,src,dst)['status'],'unsupported_reference')
    def test_no_free_names(self):self.assertEqual(self.pair('a+global_value')['status'],'unsupported_reference')
    def test_no_binding_constructs(self):
        for expr in ['[a for a in b]','(lambda a:a)(b)','(a:=b)','f(a,b)','a.foo','len(*a)','a.strip(chars=b)']:self.assertEqual(self.pair(expr)['status'],'unsupported_reference')
    def test_bad_placeholder(self):
        for p in ['def f(x):\n    return x + ','def f(x):\n    return None # return ','def f(x,x):\n    return ','def f(x:int):\n    return ']:
            with self.assertRaises(ValueError):grounded.signature(p)
    def test_name_arity(self):
        for ref in ['def other(a): return a','def f(a,b): return a','def f(a=1): return a','@foo\ndef f(a): return a']:
            self.assertIsNone(r.transfer('def f(x):\n    return ',ref)[0])
    def test_bound(self):
        self.assertEqual(self.pair('a+b',tokens=2)['status'],'output_limit');self.assertIsNone(self.pair('a+b',tokens=2)['completion'])
        self.assertIsNone(r.transfer('def f(x):\n    return ','def f(a): return '+('a+'*300)+'a')[0])
    def test_context_independent(self):
        names='a'*110;out=r.resolve_reference(f'def f(x):\n    return ',f'def f({names}): return {names} + 1');self.assertEqual(out['completion'],'x + 1');self.assertFalse(out['verified'])
    def test_no_neural_runtime(self):
        p=subprocess.run([sys.executable,'-c',"import sys,reference_transfer as r; assert r.resolve_pair('def f(a): return len(a)\\ndef f(x):\\n    return ')['completion']=='len(x)'; assert 'torch' not in sys.modules"],cwd=ROOT,capture_output=True);self.assertEqual(p.returncode,0,p.stderr)
    def fixture(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);root=Path(temp.name);db=root/'db';repo=root/'repo';repo.mkdir();ref=repo/'ref.py';ref.write_text('def measure(a,b): return len(a)+len(b)\n');src=repo/'target.py';src.write_text('def measure(x,y):\n    return \n');wid=workflow.create(db,'Math',repo,'Investigate measure');workflow.step(db,wid);iid=next(x['id'] for x in development.list_items(db,wid) if x['path']=='target.py');return db,repo,ref,src,wid,iid
    def test_workbench_archive(self):
        db,repo,ref,src,wid,iid=self.fixture();before=src.read_bytes();out=development.resolve(db,iid,'ref.py');c=out['candidate'];self.assertEqual(c['verdict'],'static_pass');self.assertEqual(c['origin']['kind'],'symbolic_reference');self.assertEqual(c['origin']['completion'],'len(x) + len(y)');self.assertEqual(src.read_bytes(),before);self.assertEqual(len(topics.read_knowledge(db,c['knowledge'])['evidence']),2);self.assertEqual(development.resolve(db,iid,'ref.py')['candidate']['id'],c['id']);self.assertTrue(topics.verify(db)['ok'])
    def test_ambiguous_and_stale(self):
        db,repo,ref,src,wid,iid=self.fixture();(repo/'other.py').write_text('def measure(a,b): return a-b');workflow.step(db,wid);p='def measure(x,y):\n    return ';self.assertEqual(r.resolve_topic(db,'Math',p)['status'],'no_reference');self.assertEqual(r.resolve_topic(db,'Math',p,'ref.py')['completion'],'len(x) + len(y)');ref.unlink();workflow.step(db,wid);self.assertEqual(r.resolve_topic(db,'Math',p,'ref.py')['status'],'no_reference')
    def test_old_candidate_stays_historical(self):
        db,repo,ref,src,wid,iid=self.fixture();c=development.resolve(db,iid,'ref.py')['candidate'];development.review(db,iid,'ready_for_external_test','Inspect separately',c['id']);ref.write_text('def measure(a,b): return a-b');workflow.step(db,wid);self.assertFalse(development.show(db,iid)['review_evidence_current']);self.assertEqual(development.resolve(db,iid,'ref.py')['candidate']['origin']['completion'],'x - y')
    def test_scope(self):
        db,repo,ref,src,wid,iid=self.fixture();topics.create(db,'Other');self.assertEqual(r.resolve_topic(db,'Other','def measure(x,y):\n    return ')['status'],'no_reference')
    def test_reference_check(self):
        p='def measure(x):\n    return ';ref='def measure(a): return a.strip().lower()';self.assertEqual(development.reference_check(p,ref,'x.strip()')['status'],'fail');self.assertEqual(development.reference_check(p,ref,'x.strip().lower()')['status'],'pass')
    def test_topic_no_code_execution(self):
        db,repo,ref,src,wid,iid=self.fixture();marker=repo/'marker';ref.write_text(f'open({str(marker)!r}, "w").close()\ndef measure(a,b): return a+b');workflow.step(db,wid);self.assertEqual(development.resolve(db,iid,'ref.py')['status'],'candidate_archived');self.assertFalse(marker.exists())
