import unittest,random
import torch
from grounded90 import *
class GroundedTests(unittest.TestCase):
    def test_separation(self):
        for a,b in (("train","dev"),("train","test"),("dev","test")):
            self.assertFalse(set(NAMES[a])&set(NAMES[b]))
            for x,y in zip(WORDS[a],WORDS[b]):self.assertFalse(set(x)&set(y))
        self.assertEqual(len(suite("test",42,4)),16)
    def test_update_and_missing(self):
        rng=random.Random(2)
        p,a,k=example(rng,"test","update")
        self.assertIn("now",p)
        self.assertIn(a.split()[-1].rstrip("."),p)
        self.assertEqual(example(rng,"test","missing")[1],UNKNOWN)
    def test_copy_distribution(self):
        tok=Tokenizer();m=CopyBrain(len(tok.bytes),32)
        x=pad([tok.encode("red"),tok.encode("blue")]);y=pad([tok.encode("red"),tok.encode("blue")])
        prob=m(x,y[:,:-1])
        self.assertTrue(torch.allclose(prob.sum(-1),torch.ones_like(prob.sum(-1)),atol=1e-5))
        l=loss(m,x,y);l.backward()
        self.assertTrue(torch.isfinite(l))
        self.assertIsNotNone(m.copy_q.weight.grad)
        self.assertIsNotNone(m.mix.weight.grad)
    def test_tokenizer_copy(self):
        tok=tokenizer(suite("train",3,8))
        self.assertEqual(tok.decode(tok.encode("The color is indigo.")),"The color is indigo.")
    def test_rank(self):
        def r(s,u):
            return {"groups":{k:dict(correct=u if k=="missing" else s,wrong=0) for k in KINDS}}
        self.assertGreater(rank(r(1,0)),rank(r(0,99)))
if __name__=="__main__":unittest.main()
