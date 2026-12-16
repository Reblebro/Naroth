import io,json,sys,unittest
from contextlib import redirect_stdout
from unittest.mock import patch
import calculation_review as c
import behavior as b


def source(body, params='x'):
    return f'def f({params}):\n'+'\n'.join('    '+line for line in body.splitlines())+'\n'


class LiteralLoopReviewTests(unittest.TestCase):
    def value(self, body, args):
        return c.evaluate(c.parse(source(body),'f',literal_loops=True),args)
    def reject(self, body, params='x'):
        with self.assertRaises(b.Unsupported):
            c.parse(source(body,params),'f',literal_loops=True)
    def test_default_unchanged(self):
        with self.assertRaises(b.Unsupported):
            c.parse(source('for i in range(3):\n    x=x+i\nreturn x'),'f')
    def test_sum(self):
        for x in range(-10,11):
            self.assertEqual(self.value('s=0\nfor i in range(4):\n    s=s+x+i\nreturn s',[x]),{'value':4*x+6})
    def test_reverse(self):
        self.assertEqual(self.value('for i in range(4,-3,-2):\n    x=x+i\nreturn x',[3]),{'value':7})
    def test_empty(self):
        self.assertEqual(self.value('for i in range(0):\n    x=1//0\nreturn x',[3]),{'value':3})
    def test_branch_and_return(self):
        self.assertEqual(self.value('for i in range(4):\n    if i==x:\n        return i+1\nreturn 0',[2]),{'value':3})
        self.assertEqual(self.value('for i in range(4):\n    if i==x:\n        return i+1\nreturn 0',[4]),{'value':0})
    def test_sequential_loops(self):
        self.assertEqual(self.value('for i in range(2):\n    x=x+1\nfor j in range(3):\n    x=x*2\nreturn x',[1]),{'value':24})
    def test_budget_and_shape(self):
        for expr in ('range(x)','range(33)','range(0,3,0)','range(True)','range(1025,1026)','range(1+2)','range(stop=3)','range(*x)','other(3)'):
            with self.subTest(expr=expr):self.reject(f'for i in {expr}:\n    x=x+1\nreturn x')
    def test_unsafe_statements(self):
        for body in ('for i in range(3):\n    print(i)\nreturn x','for i in range(3):\n    break\nreturn x','for i in range(3):\n    continue\nreturn x','for i in range(3):\n    for j in range(3):\n        x=x+1\nreturn x','for i in range(3):\n    x=x+1\nelse:\n    x=x-1\nreturn x','for i,j in range(3):\n    x=x+1\nreturn x'):
            with self.subTest(body=body):self.reject(body)
    def test_definite_assignment(self):
        self.reject('for i in range(0):\n    y=x\nreturn y')
        self.reject('for i in range(3):\n    x=x+1\nreturn i')
    def test_range_shadow(self):
        self.reject('for i in range(3):\n    x=x+i\nreturn x','x,range')
        self.reject('range=3\nfor i in range(3):\n    x=x+i\nreturn x')
        self.reject('for range in range(3):\n    x=x+1\nreturn x')
        with self.assertRaises(b.Unsupported):c.parse('def range(x):\n return x','range',literal_loops=True)
    def test_static_steps(self):
        self.reject('for i in range(32):\n'+'\n'.join('    x=x+1' for _ in range(16))+'\nreturn x')
    def test_domain_steps(self):
        s=source('for i in range(32):\n'+'\n'.join('    x=x+1' for _ in range(8))+'\nreturn x','x,y')
        with self.assertRaisesRegex(ValueError,'Combined domain'):c.review(s,s,s,'f',[list(range(64)),list(range(64))],literal_loops=True)
    def test_review_and_counterexample(self):
        bad=source('for i in range(3):\n    x=x+2\nreturn x')
        good=source('for i in range(3):\n    x=x+1\nreturn x')
        ref=source('return x+3')
        r=c.review(bad,good,ref,'f',[list(range(-5,6))],literal_loops=True)
        self.assertEqual(r['counts']['improvements'],11)
        self.assertEqual(r['status'],'domain_matched')
        self.assertEqual(r['engine'],c.LOOP_VERSION)
        self.assertEqual(c.review(good,bad,ref,'f',[[0]],literal_loops=True)['counts']['regressions'],1)
    def test_overflow(self):
        self.assertEqual(self.value('for i in range(3):\n    x=x*2\nreturn x',[2**62]),{'error':'ValueError'})
    def test_cli_prints_review_rows(self):
        out=io.StringIO()
        with patch.object(sys,'argv',['loop_review32.py']),redirect_stdout(out):
            import loop_review32
            loop_review32.main()
        rows=json.loads(out.getvalue())
        self.assertEqual(len(rows),8)
        for row in rows:
            self.assertIn('task',row)
            self.assertIn('baseline',row)
            self.assertIn('candidate',row)
            self.assertIn('reference',row)
            self.assertTrue('report' in row or 'unsupported' in row)
        self.assertTrue(any(row.get('report',{}).get('status')=='domain_matched' for row in rows))
