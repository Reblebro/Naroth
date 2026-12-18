import io,json,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import behavior as b,development as d,workflow as w,topics as t,wiki

class InterpreterTests(unittest.TestCase):
    def check(self,source,cases):return b.evaluate(source,b.validate_spec({'function':'f','cases':cases}))
    def test_arithmetic(self):
        r=self.check('def f(a,b): return a*b+a//b-a%b',[{'args':[5,2],'expected':11},{'args':[-5,2],'expected':-14}]);self.assertEqual(r['passed'],2)
    def test_conditional_and_chain(self):self.assertEqual(self.check('def f(x): return 0 <= x < 10 and x != 5',[{'args':[5],'expected':False},{'args':[0],'expected':True}])['status'],'pass')
    def test_short_circuit(self):self.assertEqual(self.check('def f(x): return x and 3//x',[{'args':[0],'expected':0},{'args':[3],'expected':1}])['status'],'pass')
    def test_conditional(self):self.assertEqual(self.check('def f(x): return -x if x<0 else x',[{'args':[-3],'expected':3}])['status'],'pass')
    def test_exact_types(self):self.assertEqual(self.check('def f(x): return x==1',[{'args':[1],'expected':1}])['status'],'fail')
    def test_zero_division(self):self.assertEqual(self.check('def f(x): return 1//x',[{'args':[0],'expected':0}])['cases'][0]['error'],'ZeroDivisionError')
    def test_overflow(self):self.assertEqual(self.check('def f(x): return x*x',[{'args':[2**62],'expected':0}])['cases'][0]['status'],'error')
    def test_unsupported(self):
        for s in ['import os\ndef f(x): return x','def f(x): return x.foo','def f(x): return print(x)','def f(x): return x**100','def f(x): return y','def f(x=1): return x','@print\ndef f(x): return x','def f(x): return 1 if x else print(x)','def f(x): return [x][0]','def f(x): return 1.0','def f(x): return x << 2','def f(x): return x/2']:
            with self.subTest(s=s):self.assertEqual(self.check(s,[{'args':[1],'expected':1}])['status'],'unsupported')
    def test_arity(self):self.assertEqual(self.check('def f(x,y): return x+y',[{'args':[1],'expected':1}])['status'],'unsupported')
    def test_duplicate_cases(self):
        c={'args':[1],'expected':1};self.assertEqual(len(b.validate_spec({'function':'f','cases':[c,c]})['cases']),1)
        with self.assertRaises(ValueError):b.validate_spec({'function':'f','cases':[c,{'args':[1],'expected':True}]})
    def test_invalid_spec(self):
        for s in [{},{'function':'f','cases':[]},{'function':'f','cases':[{'args':[1.5],'expected':1}]},{'function':'f','cases':[{'args':[2**64],'expected':1}]},{'function':'f','cases':[{'args':[1],'expected':1}]*129}]:
            with self.assertRaises(ValueError):b.validate_spec(s)
        bounds=b.validate_spec({'function':'f','cases':[{'args':[-9223372036854775808],'expected':-9223372036854775808},{'args':[9223372036854775807],'expected':9223372036854775807}]})
        self.assertEqual(bounds['cases'],[{'args':[-9223372036854775808],'expected':-9223372036854775808},{'args':[9223372036854775807],'expected':9223372036854775807}])
        with self.assertRaises(ValueError):b.validate_spec({'function':'f','cases':[{'args':[-9223372036854775809],'expected':1}]})
        with self.assertRaises(ValueError):b.validate_spec({'function':'f','cases':[{'args':[9223372036854775808],'expected':1}]})
    def test_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as x:
            p=Path(x)/'spec.json';p.write_text('{"function":"f","function":"g","cases":[]}');self.assertRaises(ValueError,b.load_spec,p)
    def test_ast_budget(self):self.assertEqual(self.check('def f(x): return '+'+'.join(['x']*100),[{'args':[1],'expected':100}])['status'],'unsupported')

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);base=Path(self.tmp.name);self.db=base/'db.sqlite';root=base/'src';root.mkdir();self.file=root/'add.py';self.file.write_text('def add(x,y): return x-y\n');self.wid=w.create(self.db,'Arithmetic',root,'Investigate add');w.step(self.db,self.wid);self.item=d.list_items(self.db,self.wid)[0];self.spec={'function':'add','cases':[{'args':[2,0],'expected':2},{'args':[2,3],'expected':5},{'args':[-4,2],'expected':-2}]};self.c=d.check_candidate(self.db,self.item['id'],'def add(x,y): return x+y\n')
    def test_improvement_archived(self):
        old=self.file.read_bytes();r=b.run(self.db,self.c['id'],self.spec);self.assertEqual((r['before']['passed'],r['after']['passed'],r['verdict']),(1,3,'cases_passed'));self.assertEqual(r['improvements'],[2,3]);self.assertEqual(self.file.read_bytes(),old);self.assertIn(r['knowledge'],t.read_checkpoint(self.db,r['checkpoint'])['knowledge']);self.assertEqual(b.show(self.db,r['id'])['suite'],self.spec);self.assertTrue(t.verify(self.db)['ok'])
    def test_regression(self):
        c=d.check_candidate(self.db,self.item['id'],'def add(x,y): return x+y+1\n');r=b.run(self.db,c['id'],self.spec);self.assertEqual(r['verdict'],'regression');self.assertEqual(r['regressions'],[1])
    def test_unsupported_baseline(self):
        self.file.write_text('def add(x,y): return\n');w.step(self.db,self.wid);i=next(i for i in d.list_items(self.db,self.wid,True));c=d.check_candidate(self.db,i['id'],'def add(x,y): return x+y');r=b.run(self.db,c['id'],self.spec);self.assertEqual(r['before']['status'],'unsupported');self.assertEqual(r['improvements'],[])
    def test_dedup(self):
        a=b.run(self.db,self.c['id'],self.spec);stats=t.stats(self.db);self.assertEqual(b.run(self.db,self.c['id'],self.spec)['id'],a['id']);self.assertEqual(t.stats(self.db),stats);self.assertEqual(len(b.list_runs(self.db,self.c['id'])),1)
    def test_distinct_suite(self):
        a=b.run(self.db,self.c['id'],self.spec);s={'function':'add','cases':[{'args':[1,1],'expected':2}]};r=b.run(self.db,self.c['id'],s);self.assertNotEqual(r['id'],a['id']);self.assertNotEqual(r['suite_sha256'],a['suite_sha256'])
    def test_stale(self):
        a=b.run(self.db,self.c['id'],self.spec);self.file.write_text('def add(x,y): return 0');w.step(self.db,self.wid);self.assertRaises(ValueError,b.run,self.db,self.c['id'],self.spec);self.assertEqual(b.show(self.db,a['id'])['after']['passed'],3)
    def test_atomic_rollback(self):
        stats=t.stats(self.db)
        with patch.object(t,'checkpoint_in_transaction',side_effect=KeyboardInterrupt):self.assertRaises(KeyboardInterrupt,b.run,self.db,self.c['id'],self.spec)
        self.assertEqual(t.stats(self.db),stats);self.assertEqual(b.list_runs(self.db,self.c['id']),[]);self.assertTrue(t.verify(self.db)['ok'])
    def test_wiki(self):
        r=b.run(self.db,self.c['id'],self.spec);page=wiki.render(self.db,'candidate',{'id':[str(self.c['id'])]},'/token');self.assertIn('cases_passed',page);self.assertIn('id='+str(r['knowledge']),page)
    def test_reject_live_side_effects(self):
        c=d.check_candidate(self.db,self.item['id'],'def add(x,y): return open("'+str(self.file)+'", "w")\n');old=self.file.read_bytes();r=b.run(self.db,c['id'],self.spec);self.assertEqual(r['verdict'],'unsupported');self.assertEqual(old,self.file.read_bytes())
    def test_no_torch_import(self):
        import subprocess,sys
        subprocess.run([sys.executable,'-c','import behavior,sys; assert "torch" not in sys.modules'],cwd=Path(__file__).parent,check=True)
    def test_replay_same_suite_after_source_revision(self):
        old=b.run(self.db,self.c['id'],self.spec);self.file.write_text('def add(x,y): return x*y');w.step(self.db,self.wid);i=next(i for i in d.list_items(self.db,self.wid,True));c=d.check_candidate(self.db,i['id'],'def add(x,y): return x+y');r=b.replay(self.db,old['id'],c['id']);self.assertEqual(r['suite_sha256'],old['suite_sha256']);self.assertNotEqual(r['base_revision'],old['base_revision']);self.assertEqual(r['after']['passed'],3)
    def test_replay_other_project_rejected(self):
        old=b.run(self.db,self.c['id'],self.spec);root=self.file.parent.parent/'other';root.mkdir();(root/'add.py').write_text('def add(x,y): return x-y');wid=w.create(self.db,'Other',root,'Investigate add');w.step(self.db,wid);i=d.list_items(self.db,wid)[0];c=d.check_candidate(self.db,i['id'],'def add(x,y): return x+y');self.assertRaises(ValueError,b.replay,self.db,old['id'],c['id'])
    def test_compare_and_staleness(self):
        good=b.run(self.db,self.c['id'],self.spec);badc=d.check_candidate(self.db,self.item['id'],'def add(x,y): return x+y+1');bad=b.run(self.db,badc['id'],self.spec);r=b.compare(self.db,[bad['id'],good['id']]);self.assertEqual(r['results'][0]['run'],good['id']);self.assertTrue(r['results'][0]['evidence_current']);self.file.write_text('def add(x,y): return 0');w.step(self.db,self.wid);self.assertFalse(b.compare(self.db,[bad['id'],good['id']])['results'][0]['evidence_current'])
    def test_compare_different_suite_rejected(self):
        a=b.run(self.db,self.c['id'],self.spec);r=b.run(self.db,self.c['id'],{'function':'add','cases':[{'args':[1,1],'expected':2}]});self.assertRaises(ValueError,b.compare,self.db,[a['id'],r['id']]);self.assertRaises(ValueError,b.compare,self.db,[a['id'],a['id']])
    def test_real_native_and_symbolic_case_evidence(self):
        self.file.write_text('def add(x, y):\n    return \n');ref=self.file.parent/'reference.py';ref.write_text('def add(a, b):\n    return a + b\n');w.step(self.db,self.wid);i=next(i for i in d.list_items(self.db,self.wid,True) if i['path']=='add.py');r=d.suggest(self.db,i['id'],Path(__file__).parent/'seed'/'best.pt','reference.py');neural=b.run(self.db,r['candidate']['id'],self.spec);self.assertIn(neural['after']['status'],('pass','fail','unsupported'))
        if r.get('symbolic_candidate'):
            symbolic=b.run(self.db,r['symbolic_candidate']['id'],self.spec);self.assertEqual(symbolic['after']['passed'],3);self.assertEqual(symbolic['before']['status'],'unsupported');self.assertEqual(b.compare(self.db,[neural['id'],symbolic['id']])['results'][0]['run'],symbolic['id'])
        ref.write_text('def add(a,b): return a-b');w.step(self.db,self.wid);self.assertRaises(ValueError,b.run,self.db,r['candidate']['id'],self.spec)
    def test_many_cases_deterministic(self):
        s={'function':'add','cases':[{'args':[n,2-n],'expected':2} for n in range(-64,64)]};r=b.run(self.db,self.c['id'],s);self.assertEqual(r['after']['passed'],128);self.assertEqual(b.replay(self.db,r['id'],self.c['id'])['id'],r['id'])
    def test_main_runs_behavior_cli_on_local_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp=Path(tmp);db=temp/'db.sqlite';root=temp/'src';root.mkdir();f=root/'add.py';f.write_text('def add(x,y): return x-y\n')
            wid=w.create(db,'Arithmetic',root,'Investigate add');w.step(db,wid);item=d.list_items(db,wid)[0];c=d.check_candidate(db,item['id'],'def add(x,y): return x+y\n')
            spec=temp/'spec.json';spec.write_text(json.dumps({'function':'add','cases':[{'args':[2,0],'expected':2},{'args':[2,3],'expected':5},{'args':[-4,2],'expected':-2}]}))
            stdout=io.StringIO()
            with patch.object(sys,'argv',['behavior.py','--db',str(db),'behavior-run',str(c['id']),str(spec)]),redirect_stdout(stdout):
                b.main()
            result=json.loads(stdout.getvalue())
            self.assertEqual(result['verdict'],'cases_passed')
            self.assertEqual(result['after']['passed'],3)
