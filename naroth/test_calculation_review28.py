import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import calculation_review as c
import behavior as b

class CalculationReviewTests(unittest.TestCase):
    def value(self, body, args):
        return c.evaluate(c.parse(body,'f'),args)
    def test_local_assignment(self):
        self.assertEqual(self.value('def f(x):\n y=x+1\n return y*2',[3]),{'value':8})
    def test_reassignment(self):
        self.assertEqual(self.value('def f(x):\n x=x+1\n x=x*2\n return x',[3]),{'value':8})
    def test_branches(self):
        s='def f(x):\n if x<0:\n  y=-x\n else:\n  y=x\n return y'
        for x in range(-5,6):self.assertEqual(self.value(s,[x]),{'value':abs(x)})
    def test_early_return(self):
        self.assertEqual(self.value('def f(x):\n if x==0:\n  return 0\n return 8//x',[0]),{'value':0})
    def test_defined_after_terminated_branch(self):
        self.assertEqual(self.value('def f(x):\n if x==0:\n  return 0\n else:\n  y=10//x\n return y',[2]),{'value':5})
    def test_nested_branch(self):
        self.assertEqual(self.value('def f(x):\n if x<0:\n  if x<-5:\n   return 1\n  return 2\n return 3',[-6]),{'value':1})
    def test_overflow(self):
        self.assertEqual(self.value('def f(x):\n y=x*x\n return y',[2**62]),{'error':'ValueError'})
    def test_missing_assignment(self):
        with self.assertRaises(b.Unsupported):c.parse('def f(x):\n if x:\n  y=1\n return y','f')
    def test_missing_return(self):
        with self.assertRaises(b.Unsupported):c.parse('def f(x):\n if x:\n  return x','f')
    def test_disallowed(self):
        for s in ['def f(x):\n import os\n return x','def f(x):\n while x:\n  x=x-1\n return x','def f(x):\n y=print(x)\n return x','def f(x):\n if x:\n  return x\n else:\n  return open(x)','def f(x):\n x.foo=1\n return x','def f(x):\n global y\n return x','def f(x):\n return x\n y=1','def f(x=1): return x','@print\ndef f(x):return x','def f(x):\n y,z=x,x\n return y']:
            with self.subTest(s=s), self.assertRaises(b.Unsupported):c.parse(s,'f')
    def test_improvement(self):
        r=c.review('def f(x):\n y=x-1\n return y','def f(x):\n y=x+1\n return y','def f(x):return x+1','f',[list(range(-5,6))]);self.assertEqual(r['status'],'domain_matched');self.assertEqual(r['counts']['improvements'],11);self.assertEqual(r['live_edits'],0)
    def test_regression(self):
        r=c.review('def f(x):return x','def f(x):\n y=x+1\n return y','def f(x):return x','f',[[0,1]]);self.assertEqual(r['counts']['regressions'],2);self.assertEqual(r['status'],'domain_mismatch')
    def test_bool_exact(self):
        r=c.review('def f(x):return x','def f(x):\n y=x==1\n return y','def f(x):return x','f',[[1]]);self.assertEqual(r['counts']['regressions'],1)
    def test_reference_error(self):
        r=c.review('def f(x):return x','def f(x):return x','def f(x):return 1//x','f',[[0]]);self.assertEqual(r['status'],'reference_invalid')
    def test_domain_budget(self):
        with self.assertRaises(ValueError):c.review(*['def f(x,y):return x+y']*3,'f',[list(range(65)),list(range(65))])
    def test_parameter_mismatch(self):
        with self.assertRaises(ValueError):c.review('def f(x):return x','def f(x,y):return x+y','def f(x):return x','f',[[1]])

    def test_main_cli_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);paths={}
            for name,text in [('baseline','def f(x):\n y=x-1\n return y'),('candidate','def f(x):\n y=x+1\n return y'),('reference','def f(x):return x+1')]:
                p=base/(name+'.py');p.write_text(text);paths[name]=p
            dom=base/'domain.json';dom.write_text(json.dumps({'function':'f','axes':[list(range(-5,6))]}))
            old=sys.argv;sys.argv=['calculation_review.py','calculation-review',str(paths['baseline']),str(paths['candidate']),str(paths['reference']),str(dom)]
            buf=io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):c.main()
            finally:sys.argv=old
            r=json.loads(buf.getvalue())
            self.assertEqual(r['status'],'domain_matched');self.assertEqual(r['counts']['improvements'],11);self.assertEqual(r['live_edits'],0)
