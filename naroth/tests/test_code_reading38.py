import ast
import unittest
from pathlib import Path
import torch
import native
import code_reading as c

class CodeReading(unittest.TestCase):
    def test_repeatable(self):
        self.assertEqual(c.examples(20,42,'train'),c.examples(20,42,'train'))
    def test_split(self):
        train={p for p,_,_ in c.examples(300,3801,'train')}
        self.assertTrue(train.isdisjoint(p for p,_,_ in c.examples(300,3803,'test')))
    def test_balanced_families(self):
        rows=c.examples(90,12,'test')
        self.assertEqual([sum(k==name for _,_,k in rows) for name in ('operation','input','helper')],[30,30,30])
    def test_labels_independent_ast(self):
        names={ast.Add:'add',ast.Sub:'subtract',ast.Mult:'multiply',ast.FloorDiv:'floor divide'}
        rows=c.examples(360,3803,'test')
        self.assertEqual(len(rows),360)
        for p,label,k in rows:
            lines=p.splitlines(); fn=ast.parse('\n'.join(lines[:4])).body[0]; expr=next(s.value for s in fn.body if isinstance(s,ast.Assign) and s.targets[0].id==fn.body[-1].value.id)
            expected=names[type(expr.op)] if k=='operation' else expr.id if k=='input' else expr.func.id
            choices=lines[-2]
            # Parse all four labels without depending on expected answer position.
            import re
            mapping=dict((l,v.strip()) for l,v in re.findall(r'([ABCD]):(.*?)(?= [ABCD]:|$)',choices))
            self.assertEqual(mapping[label],expected)
    def test_tensor_shapes(self):
        rows=c.examples(8,5,'test'); x,ends,y=c.tensorize(rows,192)
        self.assertEqual(len(x),8); self.assertEqual(y.tolist(),[c.LABELS.index(a) for _,a,_ in rows]); self.assertEqual(x[0,ends[0]].item(),ord(':'))
    def test_context_overflow(self):
        with self.assertRaises(ValueError):c.tensorize([('x'*200,'A','input')],192)
    def test_padding_invariance(self):
        torch.manual_seed(0); m=native.Seth(context=192,dim=16,heads=2,layers=1).eval(); a,b=c.examples(2,3,'test')
        x,e,_=c.tensorize([a],192); x2,e2,_=c.tensorize([a,b],192)
        with torch.inference_mode():self.assertTrue(torch.allclose(c.logits(m,x,e)[0],c.logits(m,x2,e2)[0],atol=1e-5))
    def test_evaluation_totals(self):
        m=native.Seth(context=192,dim=16,heads=2,layers=1); r=c.evaluate(m,c.examples(9,8,'test')); self.assertEqual(r['total'],9);self.assertEqual(r['correct'],sum(x['correct'] for x in r['details']))

if __name__=='__main__':unittest.main()
