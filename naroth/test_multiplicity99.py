import io,json,random,sys,tempfile,unittest,time
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import torch
import native,multiplicity99 as m,multiplicity_worker99 as w,multiplicity_select99 as s
class MultiplicityTests(unittest.TestCase):
    def test_growth(self):
        torch.set_num_threads(1);torch.manual_seed(8)
        n=native.Seth(**m.PARENT_CONFIG);g,error=m.grow(n)
        self.assertEqual(g.config["layers"],4);self.assertLess(error,1e-6)
        self.assertGreater(m.count(g),m.count(n))
        g(torch.tensor([[1,2,3]])).sum().backward()
        self.assertTrue(torch.isfinite(g.blocks[-1].out.weight.grad).all())
    def test_splits(self):
        tr,tf,dv,df=m.datasets();self.assertEqual((len(tr),len(tf),len(dv),len(df)),(4800,960,240,48))
        self.assertEqual(m.dataset_hashes(),m.dataset_hashes())
    def test_constraints(self):
        r=dict(kind="construct",digit=1,count=3,target=3)
        self.assertTrue(m.grade(r,"1+1+1")["correct"])
        self.assertTrue(m.grade(r,"3")["outcome"]);self.assertFalse(m.grade(r,"3")["constraint"])
        self.assertFalse(m.grade(r,"1+2")["correct"])
    def test_code(self):
        r=dict(kind="code",inputs=[-7,0,3,9],expected=[-11,3,9,21])
        self.assertTrue(m.grade(r,"2*x+3")["correct"])
        self.assertFalse(m.grade(r,"x+3")["correct"])
        self.assertFalse(m.grade(r,"__import__('os')")["syntax"])
    def test_pack(self):
        rows=m.data("dev")[1][:4];x,y=w.packed(rows,192)
        self.assertEqual(x.shape,y.shape);self.assertTrue((y==-100).any())
    def test_manifest_fail_closed(self):
        now=int(time.time());a=m.manifest("control","a"*40,"1",now)
        m.check_manifest(a,"control","a"*40,"1",now)
        for k,v in (("steps",9999),("strategy","depth"),("extra",True),("expires",now-1),("sources",{})):
            with self.subTest(k=k),self.assertRaises(ValueError):m.check_manifest(dict(a,**{k:v}),"control","a"*40,"1",now)
    def test_selector_missing_worker(self):
        self.assertEqual(s.choose({"control":{"status":"verified"}},{}),("parent","incomplete_matrix"))
    def test_selector_tie_and_retention(self):
        def metric(n,code=2):
            return dict(choice=dict(correct_both=n,total=240),free=dict(correct=8,total=48,groups={"code":code,"dialogue":1}),replay_loss=.4)
        base=metric(80);rows={a:dict(status="verified",selected_step=100,metrics=metric(100),parameters=300 if a=="depth" else 100) for a in m.ARMS}
        self.assertEqual(s.choose(rows,base)[0],"compose")
        rows["compose"]["metrics"]=metric(150,0)
        self.assertEqual(s.choose(rows,base)[0],"control")
    def test_planner_main_writes_manifests(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'plans';buf=io.StringIO()
            with patch.object(sys,'argv',['multiplicity99.py','--out',str(out),'--commit','a'*40,'--run','7']),redirect_stdout(buf):
                m.main()
            self.assertEqual(sorted(p.name for p in out.iterdir()),['compose.json','control.json','depth.json'])
            for arm in m.ARMS:
                data=m.load(out/(arm+'.json'))
                self.assertEqual(data['id'],'multiplicity-99-'+arm)
                self.assertEqual(data['strategy'],arm)
                self.assertEqual((data['commit'],data['run']),('a'*40,'7'))
                self.assertEqual(data['datasets'],m.dataset_hashes())
                self.assertEqual(data['sources'],{name:m.digest(m.ROOT/name) for name in m.SOURCES})
            self.assertIn('PLANNER',buf.getvalue())
    def test_pair_batch_returns_finite_loss_and_counts(self):
        torch.set_num_threads(1);torch.manual_seed(11)
        net=native.Seth(**m.PARENT_CONFIG)
        rows=m.data('dev')[0][:4]
        loss,tokens,padded=w.pair_batch(net,rows,random.Random(3))
        self.assertTrue(torch.isfinite(loss))
        self.assertGreater(tokens,0)
        self.assertGreater(padded,tokens)
        loss.backward()
        grads=[p.grad for p in net.parameters() if p.grad is not None]
        self.assertTrue(grads)
        self.assertTrue(all(torch.isfinite(g).all() for g in grads))
    def test_worker_main_runs_one_real_step_in_temp(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as tmp:
            temp=Path(tmp);torch.manual_seed(123)
            parent=native.Seth(**m.PARENT_CONFIG);parent.eval()
            parent_path=temp/'parent.pt';native.save(dict(config=parent.config,model=parent.state_dict(),step=13050),parent_path)
            parent_hash=m.digest(parent_path)
            plan=json.loads((m.ROOT/'multiplicity/plan.json').read_text());plan['parent_sha256']=parent_hash;plan['steps']=1
            commit,run='a'*40,'1';now=time.time()
            with patch.object(m,'plan',lambda: plan):
                manifest=m.manifest('control',commit,run,now);manifest_path=temp/'manifest.json';m.save(manifest_path,manifest)
                out=temp/'worker';stdout=io.StringIO()
                argv=['multiplicity_worker99.py','--parent',str(parent_path),'--manifest',str(manifest_path),'--out',str(out),'--arm','control','--commit',commit,'--run',run]
                with patch.object(sys,'argv',argv),redirect_stdout(stdout):
                    w.main()
                self.assertEqual(sorted(p.name for p in out.iterdir()),['candidate.pt','receipt.json','resume.pt'])
                receipt=m.load(out/'receipt.json')
                self.assertEqual(receipt['format'],'naroth-worker-receipt-v1')
                self.assertEqual(receipt['status'],'complete')
                self.assertEqual(receipt['updates'],1)
                self.assertIn(receipt['selected_step'],(0,1))
                self.assertEqual(receipt['candidate_sha256'],m.digest(out/'candidate.pt'))
                self.assertEqual(receipt['resume_sha256'],m.digest(out/'resume.pt'))
                self.assertEqual(receipt['candidate_bytes'],(out/'candidate.pt').stat().st_size)
                self.assertEqual(receipt['parameters'],m.count(parent))
                self.assertGreater(receipt['tokens'],0)
                self.assertLessEqual(receipt['tokens'],receipt['padded_positions'])
                self.assertEqual(receipt['base']['choice']['total'],240)
                self.assertEqual(receipt['selected']['free']['total'],48)
                self.assertIn('WORKER',stdout.getvalue())
if __name__=="__main__":unittest.main()
