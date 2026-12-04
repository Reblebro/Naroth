import unittest
import torch
from language89 import Brain89,selection,metrics,gen_loss
from language87 import Tokenizer,pad
from dialogue82 import UNKNOWN
class Language89Tests(unittest.TestCase):
    def test_coverage_selection(self):
        a=[dict(expected=0,pred=UNKNOWN,confidence=.9,margin=.8,exact=False,refusal=True)]
        b=[dict(expected=0,pred=0,confidence=.9,margin=.8,exact=True,refusal=False)]
        self.assertGreater(selection(b)[0],selection(a)[0])
    def test_unknown_threshold(self):
        r=[dict(expected=UNKNOWN,pred=UNKNOWN,confidence=.99,margin=.98,exact=False,refusal=False)]
        self.assertEqual(metrics(r,(.5,.1))["unknown_rejected"],1)
        self.assertEqual(metrics(r)["wrong"],1)
    def test_gradient(self):
        t=Tokenizer();m=Brain89(len(t.bytes),32)
        x=pad([t.encode("hello"),t.encode("bye")]);y=pad([t.encode("hi"),t.encode("bye")])
        h,mask,z=m.raw(x);h,mask=m.condition(h,mask,z)
        l=gen_loss(m,y,h,mask).mean()+torch.nn.functional.cross_entropy(z,torch.tensor([0,5]))
        l.backward()
        self.assertTrue(torch.isfinite(l))
        self.assertIsNotNone(m.latent.weight.grad)
        self.assertIsNotNone(m.intent[1].weight.grad)
if __name__=="__main__":unittest.main()
