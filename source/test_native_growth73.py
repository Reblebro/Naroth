import unittest
import torch
import native
from native_growth73 import grow, count, check_identity, cases, row, pack
from fast_decode import Decoder
class Growth(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(2);torch.manual_seed(73)
    def test_identity_growth(self):
        old=native.Seth(context=64,dim=32,heads=4,layers=2)
        new=grow(old)
        self.assertEqual(new.config["layers"],4)
        self.assertEqual(new.config["context"],128)
        self.assertGreater(count(new),count(old))
        self.assertLessEqual(check_identity(old,new),1e-6)
        self.assertIs(new.head.weight,new.emb.weight)
    def test_new_layers_trainable(self):
        m=grow(native.Seth(context=64,dim=32,heads=4,layers=2))
        x,y=pack([row(*cases("train",1)[0],128)])
        native.loss(m,x,y).backward()
        self.assertGreater(float(m.blocks[-1].out.weight.grad.abs().sum()),0)
        self.assertGreater(float(m.blocks[-1].ff[-1].weight.grad.abs().sum()),0)
    def test_extended_cached_decoder(self):
        m=grow(native.Seth(context=32,dim=32,heads=4,layers=1))
        d=Decoder(m);ids=list(range(60))
        d.logits(ids[:40]);actual=d.logits([ids[40]])
        expected=m(torch.tensor([ids[:41]]))[0,-1]
        self.assertTrue(torch.allclose(actual,expected,atol=1e-5,rtol=1e-5))
    def test_split_and_supervision(self):
        a,b,c=[cases(s,64) for s in ("train","dev","test")]
        self.assertEqual(len({p for p,_ in a+b+c}),192)
        x,y=pack([row(*a[0],128),row(*a[1],128)])
        self.assertEqual(tuple(x.shape),tuple(y.shape))
        self.assertEqual(int(y[0,0]),-100)
        self.assertIn(native.EOS,y[0].tolist())
if __name__=="__main__":unittest.main()
