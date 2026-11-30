import unittest
import torch
from language87 import Tokenizer,Brain,pad,losses,generate,PAD
class LanguageTests(unittest.TestCase):
    def test_round_trip(self):
        t=Tokenizer.train(["Hello hello hello","Hello Seth"],20)
        for p in ["Hello Seth","unseen café","123"]:
            self.assertEqual(t.decode(t.encode(p)),p)
    def test_conditioning_and_gradients(self):
        t=Tokenizer.train(["hello","bye","goodbye"],8)
        m=Brain(len(t.bytes),32)
        x=pad([t.encode("hello"),t.encode("bye")]);y=pad([t.encode("goodbye"),t.encode("hello")])
        l=losses(m,x,y);self.assertEqual(l.shape,(2,));self.assertTrue(torch.isfinite(l).all())
        l.mean().backward();self.assertIsNotNone(m.enc.layers[0].self_attn.in_proj_weight.grad)
    def test_generate(self):
        t=Tokenizer();m=Brain(len(t.bytes),32)
        self.assertEqual(len(generate(m,t,["a","b"],3)),2)
if __name__=="__main__":unittest.main()
