import unittest
import torch
import native
from dialogue85 import row,pack,extend,generate_batch,prompt_text,per_row_loss,rank

class NativeDialogueTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(85)
        self.m=native.Seth(context=64,dim=16,heads=2,layers=1)
    def test_prompt_mask(self):
        r,s=row("hello","Hello!",64)
        x,y=pack([(r,s)])
        self.assertEqual(x.shape,y.shape)
        self.assertTrue((y[0,:s]==-100).all())
        self.assertEqual(y[0,-1].item(),native.EOS)
        self.assertEqual(native.decode(y[0,s:-1].tolist())," Hello!")
    def test_context_expansion(self):
        m=extend(self.m,128)
        self.assertTrue(torch.equal(m.pos.weight[:64],self.m.pos.weight))
        x=torch.tensor([[native.BOS,65,66]])
        self.assertTrue(torch.allclose(m(x),self.m(x),atol=1e-6))
    def test_batch_generation(self):
        m=extend(self.m,128)
        prompts=["Hello","How are you today?"]
        expected=[m.generate_baseline(prompt_text(p),8).strip() for p in prompts]
        self.assertEqual(generate_batch(m,prompts,limit=8),expected)
    def test_conditional_loss(self):
        v=per_row_loss(self.m,[row("hi","hello",64),row("bye","goodbye",64)])
        self.assertEqual(v.shape,(2,))
        self.assertTrue(torch.isfinite(v).all())
        v.mean().backward()
        self.assertIsNotNone(self.m.emb.weight.grad)
    def test_rank(self):
        self.assertGreater(rank(dict(correct_answers=10,wrong_answers=0,unknown_rejected=3)),rank(dict(correct_answers=11,wrong_answers=2,unknown_rejected=3)))

if __name__=="__main__":unittest.main()
