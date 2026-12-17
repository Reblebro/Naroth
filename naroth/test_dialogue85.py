import unittest
import torch
import native
from dialogue82 import UNKNOWN
from dialogue85 import row,pack,extend,generate_batch,prompt_text,per_row_loss,rank
from dialogue85 import answer,canonical,compact,evaluate,passes,ABSTAIN,conditional_test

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
    def test_answer_canonical_compact_and_passes(self):
        self.assertEqual(answer(UNKNOWN),ABSTAIN)
        self.assertNotEqual(answer(0),ABSTAIN)
        self.assertEqual(canonical('  Hello   WORLD\n'),'hello world')
        result={'correct_answers':5,'wrong_answers':0,'details':[{'x':1}],'total':5}
        self.assertEqual(compact(result),{'correct_answers':5,'wrong_answers':0,'total':5})
        results={name:{'correct_answers':need,'wrong_answers':0,'unknown_rejected':2,'unknown':2} for name,need in [('old',8),('history',8),('fresh',8),('blind',20)]}
        self.assertTrue(passes(results,{'preferred':24}))
        self.assertFalse(passes(results,{'preferred':23}))
        results['blind']['wrong_answers']=1
        self.assertFalse(passes(results,{'preferred':24}))
        results['blind']['wrong_answers']=0;results['fresh']['correct_answers']=7
        self.assertFalse(passes(results,{'preferred':24}))
        results['fresh']['correct_answers']=8;results['old']['unknown_rejected']=1
        self.assertFalse(passes(results,{'preferred':24}))
    def test_evaluate_reports_details_and_counts(self):
        m=extend(self.m,128)
        result=evaluate(m,[('hello',UNKNOWN),('how are you',0)])
        self.assertEqual((result['total'],result['supported'],result['unknown']),(2,1,1))
        self.assertEqual(len(result['details']),2)
        for detail in result['details']:
            self.assertEqual(detail['expected'],ABSTAIN if detail['label']==UNKNOWN else answer(0))
            self.assertEqual(detail['abstained'],canonical(detail['answer'])==canonical(ABSTAIN))
        self.assertEqual(result['correct_answers'],sum(d['label']!=UNKNOWN and d['exact'] for d in result['details']))
        self.assertEqual(result['wrong_answers'],sum(not d['exact'] and not d['abstained'] for d in result['details']))
        self.assertEqual(result['unknown_rejected'],sum(d['label']==UNKNOWN and d['abstained'] for d in result['details']))
        self.assertEqual(result['abstained'],sum(d['abstained'] for d in result['details']))

    def test_conditional_test_filters_unknown_and_measures_margin(self):
        m=extend(self.m,128)
        result=conditional_test(m,[('hello',0),('bye',3),('unknown',UNKNOWN)])
        self.assertEqual(result['count'],2)
        self.assertIn(result['preferred'],(0,1,2))
        self.assertTrue(torch.isfinite(torch.tensor(result['mean_margin'])))

if __name__=="__main__":unittest.main()
