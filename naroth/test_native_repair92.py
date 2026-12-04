import unittest
import torch
from native_repair92 import *
class Repair92Tests(unittest.TestCase):
    def test_candidates(self):
        cs=candidates("def f(a,b):\n return a-b\n")
        self.assertEqual(len(cs),5)
        self.assertTrue(any("a + b" in x for x in cs))
    def test_reject_unsafe(self):
        with self.assertRaises(ValueError):candidates("def f(a,b):\n return open(a)\n")
    def test_unique(self):
        cs=candidates("def f(a,b):\n return a-b\n")
        cases=[((a,b),a+b) for a,b in ((3,2),(4,7),(-5,8),(8,-4))]
        idx=unique_label(cs,cases)
        self.assertIn("a + b",cs[idx])
    def test_overlap(self):
        rows=[((a,b),a+b) for a,b in ((3,2),(4,7),(-5,8),(8,-4))]
        with self.assertRaises(ValueError):propose(Brain(),"def f(a,b):\n return a-b\n",rows,rows)
    def test_train_shapes(self):
        x,y,mask=dataset(examples("train",42,4,True))
        self.assertEqual(x.shape,(4,MAX_CANDIDATES,FEATURES))
        self.assertTrue(mask[torch.arange(4),y].all())
        m=Brain();l=F.cross_entropy(m(x).masked_fill(~mask,-torch.inf),y)
        l.backward();self.assertTrue(torch.isfinite(l))
if __name__=="__main__":unittest.main()
