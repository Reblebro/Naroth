import unittest
import torch
from dialogue82 import UNKNOWN
from dialogue85 import answer,canonical,ABSTAIN
from language87 import Tokenizer,Brain,pad,losses,generate,evaluate,conditional,PAD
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
    def test_evaluate_and_conditional_real_batch(self):
        t=Tokenizer.train(["hello","bye","goodbye"],8)
        m=Brain(len(t.bytes),32)
        rows=[("hello",0),("bye",UNKNOWN)]
        result=evaluate(m,t,rows)
        self.assertEqual((result['total'],result['supported'],result['unknown']),(2,1,1))
        self.assertEqual(len(result['details']),2)
        details=result['details']
        self.assertEqual([d['expected'] for d in details],[answer(0),ABSTAIN])
        self.assertEqual(result['correct_answers'],int(details[0]['exact']))
        self.assertEqual(result['unknown_rejected'],int(details[1]['exact']))
        self.assertEqual(result['abstained'],sum(canonical(d['answer'])==canonical(ABSTAIN) for d in details))
        self.assertEqual(result['wrong_answers'],sum(not d['exact'] and canonical(d['answer'])!=canonical(ABSTAIN) for d in details))
        evaluated=conditional(m,t,rows)
        self.assertEqual(evaluated['count'],1)
        self.assertIn(evaluated['preferred'],(0,1))
        self.assertIsInstance(evaluated['mean_margin'],float)
if __name__=="__main__":unittest.main()
