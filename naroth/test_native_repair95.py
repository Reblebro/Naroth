import random,unittest
import torch
import native_repair95 as m
class Repair95Tests(unittest.TestCase):
    def test_groups(self):
        for i,g in enumerate(m.GROUPS):
            p,b,t,s,v,h=m.fixture(random.Random(950+i),"test",2,g)
            self.assertEqual(sum(x!=y for x,y in zip(b,t)),2)
            self.assertEqual(len({xy for xy,_ in s+v+h}),32)
            self.assertTrue(m.lower_verify(p.source(t),s+v+h))
            self.assertFalse(m.lower_verify(p.source(b),s))
    def test_security(self):
        for src in ["def f(a,b):\n return open(a)\n","def f(a,b):\n return f(a,b)\n","def f(a,b):\n import os\n return a\n"]:
            with self.assertRaises(ValueError):m.Program(src)
    def test_training(self):
        rows=m.fixtures("train",95,8,m.GROUPS[:4],(1,2))
        x,y=m.training_data(rows,random.Random(96))
        self.assertEqual(x.shape[1],m.FEATURES)
        self.assertTrue((y==1).any() and (y==0).any())
        net=m.Brain();loss=torch.nn.functional.binary_cross_entropy_with_logits(net(x),y)
        loss.backward();self.assertTrue(torch.isfinite(loss))
    def test_inlining(self):
        src="def h(a,b):\n return a+b\ndef f(a,b):\n t=h(a,b)\n return t*2\n"
        self.assertTrue(m.lower_verify(src,[((3,4),14),((-3,1),-4)]))
        self.assertFalse(m.lower_verify(src,[((3,4),13)]))
    def test_neural_beam(self):
        p,b,t,s,v,h=m.fixture(random.Random(4),"test",2,"helper")
        result,n=m.solve(m.Brain(),p,b,s,v,depth=1,beam=1)
        self.assertGreater(n,1)
        if result is not None:self.assertTrue(m.lower_verify(result,s+v))
    def test_fixture_accepts_depth_then_group(self):
        p,b,t,s,v,h=m.fixture(random.Random(950),"test",2,"arithmetic")
        self.assertEqual(sum(x!=y for x,y in zip(b,t)),2)
        rows=m.fixtures("test",951,2,("arithmetic","helper"),(2,))
        self.assertEqual(len(rows),2)
if __name__=="__main__":unittest.main()
