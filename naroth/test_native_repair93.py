import unittest,random
import torch
from native_repair93 import *
class Repair93Tests(unittest.TestCase):
    def test_multi_fault(self):
        b,t,s,v,h=fixture(random.Random(11),"test",3,3)
        self.assertEqual(sum(a!=b for a,b in zip(signature(b),signature(t))),3)
        self.assertEqual(len(sites(t)),4)
        self.assertFalse({x for x,_ in s}&{x for x,_ in h})
    def test_training(self):
        rows=fixtures("train",1,4,2,(0,1,2))
        x,y,mask=training_data(rows)
        self.assertEqual(x.shape,(8,32,FEATURES))
        self.assertTrue((y.sum(-1)>0).all())
        self.assertTrue((~mask & y.bool()).sum()==0)
        z=Brain()(x).masked_fill(~mask,-torch.inf)
        loss=-(torch.logsumexp(z.masked_fill(y==0,-torch.inf),-1)-torch.logsumexp(z,-1)).mean()
        loss.backward();self.assertTrue(torch.isfinite(loss))
    def test_no_fallback(self):
        b,t,s,v,h=fixture(random.Random(42),"test",2,3)
        r=solve(Brain(),render(b),s,v,depth=1,beam=1)
        self.assertLessEqual(r["evaluated"],17)
    def test_already_correct(self):
        b,t,s,v,h=fixture(random.Random(18),"test",2,3)
        self.assertEqual(solve(Brain(),render(t),s,v)["status"],"already_correct")
    def test_overlap(self):
        b,t,s,v,h=fixture(random.Random(18),"test",2,3)
        with self.assertRaises(ValueError):solve(Brain(),render(b),s,s)
if __name__=="__main__":unittest.main()
