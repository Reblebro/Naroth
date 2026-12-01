import random,tempfile,unittest
from pathlib import Path
import torch,native,multiplicity99 as m,praxis100 as p
class PraxisTests(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(7)
    def test_finite_splits(self):
        tr,dv=p.datasets();self.assertEqual((len(tr),len(dv)),(768,24))
        for split in (tr,dv):
            stat=p.dataset_stats(split)
            self.assertTrue(all(x["distinct"]>=2 for x in stat["families"].values()))
            self.assertTrue(all(a["answer"]!=b["answer"] for a,b in split))
        self.assertEqual(m.objhash(tr),m.objhash(p.pairs("train")))
    def test_byte_roundtrip_and_mask(self):
        for x in ("x*3+2","café","λ","A,B,C","1+1+1"):self.assertEqual(native.decode(native.encode(x)),x)
        tr,_=p.datasets();b=p.packed(tr[:4],192);x,y,c=b
        for i,r in enumerate([r for pair in tr[:4] for r in pair]):
            self.assertEqual([int(t) for t in y[i] if t!=-100],native.encode(r["answer"])+[native.EOS])
        n=native.Seth(**m.PARENT_CONFIG);loss,_=p.target_loss(n,b,True);loss.backward()
        self.assertTrue(torch.isfinite(loss));self.assertGreater(float(n.emb.weight.grad.abs().sum()),0.)
        self.assertEqual(len(c),8)
    def test_copy_identity_and_gradient(self):
        n=native.Seth(**m.PARENT_CONFIG);g,error=p.expand(n)
        self.assertLess(error,1e-6);self.assertGreater(m.count(g),m.count(n))
        x=torch.tensor([[native.BOS,97,98,99]])
        g(x).sum().backward();self.assertGreater(float(g.copy_gate.weight.grad.abs().sum()),0.)
        n.eval();g.eval()
        self.assertTrue(torch.allclose(g(x)[:,:3],g(x[:,:3]),atol=1e-6))
    def test_generation_batch_equivalence(self):
        n=native.Seth(**m.PARENT_CONFIG);_,dv=p.datasets();rows=[r for pair in dv[:2] for r in pair]
        self.assertEqual(p.generate(n,rows,8,1),p.generate(n,rows,8,4))
    def test_exact_constraints(self):
        r=dict(kind="construct",digit=1,count=3,target=3)
        self.assertTrue(m.grade(r,"1+1+1")["correct"]);self.assertFalse(m.grade(r,"3")["correct"]);self.assertTrue(m.grade(r,"3")["outcome"])
    def test_manifest_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"manifest.json";v=p.manifest("copy","a"*40,"1")
            m.save(f,v);p.check_manifest(f,"copy","a"*40,"1")
            v["steps"]=99999;m.save(f,v)
            with self.assertRaises(ValueError):p.check_manifest(f,"copy","a"*40,"1")
    def test_resume_optimizer_rng(self):
        tr,_=p.datasets();b=p.packed(tr[:2],192)
        model=native.Seth(**m.PARENT_CONFIG);opt=torch.optim.AdamW(model.parameters(),lr=.0003);rng=random.Random(5)
        def step(n,o):
            o.zero_grad();l,_=p.target_loss(n,b,True);l.backward();o.step();return float(l.detach())
        step(model,opt)
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"state.pt";native.save(dict(config=model.config,model=model.state_dict(),optimizer=opt.state_dict(),rng=rng.getstate(),torch_rng=torch.get_rng_state()),f)
            a=step(model,opt);v=rng.random()
            other,c=p.load_model(f);o=torch.optim.AdamW(other.parameters());o.load_state_dict(c["optimizer"]);rng.setstate(c["rng"]);torch.set_rng_state(c["torch_rng"])
            self.assertEqual(a,step(other,o));self.assertEqual(v,rng.random())
            self.assertTrue(all(torch.equal(x,y) for x,y in zip(model.parameters(),other.parameters())))
if __name__=="__main__":unittest.main()
