import random,unittest,torch,native,praxis100 as p,multiplicity99 as m,logos101 as l
class LogosTests(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(12)
    def test_architectures(self):
        parent=p.CopySeth(**m.PARENT_CONFIG);counts=[]
        for arm in l.ARMS:
            net,error=l.expand(parent,arm);self.assertLess(error,1e-6);counts.append(m.count(net))
            x=torch.tensor([[native.BOS,97,61,49,59,98,61,50]])
            net(x).sum().backward();self.assertGreater(float(net.rel_out.weight.grad.abs().sum()),0.)
            with torch.no_grad():net.rel_out.weight.normal_(std=.02)
            net.eval()
            self.assertTrue(torch.allclose(net(x)[:,:5],net(x[:,:5]),atol=1e-5,rtol=1e-5))
        self.assertEqual(len(set(counts)),1)
    def test_data(self):
        tr,dv=l.datasets();self.assertEqual((len(tr),len(dv)),(1536,24))
        self.assertEqual(m.objhash(tr),m.objhash(l.pairs("train")))
        self.assertTrue(all(a["answer"]!=b["answer"] for a,b in tr+dv))
    def test_constraints(self):
        r=dict(kind="construct",digit=1,count=3,target=3)
        self.assertTrue(l.grade(r,"1+1+1")["correct"]);self.assertFalse(l.grade(r,"1+2")["correct"]);self.assertFalse(l.grade(r,"1+1+1","budget")["correct"])
    def test_plan(self):
        r=dict(kind="plan",nodes=["A","B","C"],edges=[["A","C"],["B","C"]])
        self.assertTrue(l.grade(r,"B,A,C")["correct"]);self.assertTrue(l.grade(r,"A,B,C")["correct"])
        self.assertFalse(l.grade(r,"A,C,B")["correct"]);self.assertFalse(l.grade(r,"A,A,C")["correct"])
        r["edges"].append(["C","A"]);self.assertTrue(l.grade(r,"impossible")["correct"])
    def test_mask_and_gradient(self):
        tr,_=l.datasets();b=p.packed(tr[:4],192);net,_=l.expand(p.CopySeth(**m.PARENT_CONFIG),"binding")
        loss,_=p.target_loss(net,b,True);loss.backward();self.assertTrue(torch.isfinite(loss));self.assertGreater(float(net.rel_out.weight.grad.abs().sum()),0.)
    def test_tokenization(self):
        self.assertEqual(native.decode(native.encode("x=2; λ + 1")),"x=2; λ + 1")
if __name__=="__main__":unittest.main()
