import unittest
import torch
from language89 import Brain89,selection,metrics,gen_loss,inspect
from language87 import Tokenizer,pad
from dialogue82 import UNKNOWN
from dialogue85 import answer,canonical,ABSTAIN
class Language89Tests(unittest.TestCase):
    def test_coverage_selection(self):
        a=[dict(expected=0,pred=UNKNOWN,confidence=.9,margin=.8,exact=False,refusal=True)]
        b=[dict(expected=0,pred=0,confidence=.9,margin=.8,exact=True,refusal=False)]
        self.assertGreater(selection(b)[0],selection(a)[0])
        self.assertEqual(selection(b)[0][0],1)
        self.assertEqual(selection(a)[0][0],0)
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
    def test_encode_and_inspect_real_examples(self):
        torch.manual_seed(89)
        t=Tokenizer.train(['hello','goodbye','how are you'])
        m=Brain89(len(t.bytes),32);m.eval()
        x=pad([t.encode('hello'),t.encode('goodbye')])
        h,mask=m.encode(x)
        raw_h,raw_mask,z=m.raw(x)
        self.assertEqual(h.shape,(2,raw_h.shape[1]+1,32))
        self.assertEqual(mask.shape,(2,raw_mask.shape[1]+1))
        self.assertTrue(torch.allclose(h[:,:raw_h.shape[1]],raw_h))
        self.assertTrue(torch.equal(mask[:,:raw_mask.shape[1]],raw_mask))
        self.assertFalse(bool(mask[:,-1].any()))
        self.assertTrue(torch.allclose(h[:,raw_h.shape[1]:],(z.softmax(-1)@m.latent.weight)[:,None,:]))
        self.assertTrue(torch.isfinite(z).all())
        rows=inspect(m,t,[('hello',0),('goodbye',1)])
        self.assertEqual(len(rows),2)
        for r in rows:
            self.assertEqual(set(r),{'prompt','expected','generated','pred','confidence','margin','exact','refusal'})
            self.assertIsInstance(r['generated'],str)
            self.assertTrue(0<=r['pred']<=UNKNOWN)
            self.assertTrue(0.0<=r['confidence']<=1.0)
            self.assertGreaterEqual(r['margin'],0.0)
            self.assertEqual(r['exact'],canonical(r['generated'])==canonical(answer(r['expected'])))
            self.assertEqual(r['refusal'],canonical(r['generated'])==canonical(ABSTAIN))
if __name__=="__main__":unittest.main()
