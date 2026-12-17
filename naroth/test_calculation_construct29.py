import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import calculation_construct as cc
import calculation_review as cr
import behavior


def spec(rows, function='f'):
    return dict(function=function,cases=[dict(args=list(a),expected=v) for a,v in rows])


class CalculationConstructionTests(unittest.TestCase):
    src='def f(a,b):\n    x=a-b  # preserve this\n    return x\n'
    fit=spec([((2,3),5),((-2,1),-1),((1,-4),-3)])
    held=spec([((0,0),0),((5,7),12),((-4,-5),-9)])

    def test_correct_assignment_and_preserve_comment(self):
        r=cc.propose(self.src,self.fit,self.held)
        self.assertEqual(r['status'],'validated_proposal')
        self.assertIn('# preserve this',r['candidate'])
        self.assertEqual(r['edit_line'],2)
        self.assertEqual(r['live_edits'],0)
        self.assertIn('return x',r['candidate'])

    def test_holdout_does_not_change_candidate_or_attempts(self):
        a=cc.propose(self.src,self.fit,self.held)
        z=cc.propose(self.src,self.fit,spec([((5,7),-99)]))
        self.assertEqual(z['status'],'validation_failed')
        self.assertEqual((a['candidate'],a['attempts']),(z['candidate'],z['attempts']))

    def test_budget_zero(self):
        self.assertEqual(cc.propose(self.src,self.fit,self.held,limit=0)['attempts'],0)

    def test_budget_limit(self):
        with self.assertRaises(ValueError):cc.propose(self.src,self.fit,self.held,limit=513)
        self.assertLessEqual(cc.propose(self.src,self.fit,self.held,limit=1)['attempts'],1)

    def test_overlap(self):
        with self.assertRaises(ValueError):cc.propose(self.src,self.fit,self.fit)

    def test_wrong_arity(self):
        with self.assertRaises(ValueError):cc.propose(self.src,self.fit,spec([((5,),1)]))

    def test_wrong_function(self):
        with self.assertRaises(ValueError):cc.propose(self.src,self.fit,spec([((5,7),12)],'g'))

    def test_already_correct_not_modified(self):
        r=cc.propose(self.src.replace('a-b','a+b'),self.fit,self.held)
        self.assertEqual(r['status'],'baseline_fits_search');self.assertIsNone(r['candidate'])

    def test_no_calls(self):
        with self.assertRaises(behavior.Unsupported):cc.propose('def f(a,b):\n    return abs(a)\n',self.fit,self.held)

    def test_no_imports_or_other_functions(self):
        for prefix in ('import os\n','def g():\n    return 1\n'):
            with self.assertRaises(behavior.Unsupported):cc.propose(prefix+self.src,self.fit,self.held)

    def test_undefined_names(self):
        with self.assertRaises(behavior.Unsupported):cc.propose('def f(a,b):\n    x=y\n    return x\n',self.fit,self.held)

    def test_type_sensitive(self):
        self.assertEqual(cc.check(cr.parse('def f(a):\n    return 1\n','f'),spec([((1,),True)]))['passed'],0)

    def test_utf8_offset(self):
        src='def f(a,b):\n    é=a-b\n    return é\n'
        r=cc.propose(src,self.fit,self.held)
        self.assertEqual(r['status'],'validated_proposal');self.assertIn('return é',r['candidate'])

    def test_conditional_local_correction(self):
        src='def f(a,b):\n    x=a+b\n    if x<0:\n        x=x-1\n    return x\n'
        f=spec([((a,b),abs(a+b)) for a in [-3,-1,0,2,4] for b in [-3,-1,0,2,4]])
        h=spec([((a,b),abs(a+b)) for a in [-5,-2,1,3,5] for b in [-5,-2,1,3,5]])
        self.assertEqual(cc.propose(src,f,h)['status'],'validated_proposal')

    def test_no_candidate_reports_no_edit(self):
        r=cc.propose(self.src,self.fit,self.held,limit=0)
        self.assertIsNone(r['candidate']);self.assertEqual(r['live_edits'],0)

    def test_main_cli_propose_and_zero_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            src=base/'source.py';src.write_text(self.src)
            ex=base/'fit.json';ex.write_text(json.dumps(self.fit))
            val=base/'held.json';val.write_text(json.dumps(self.held))
            def cli(*extra):
                old=sys.argv;sys.argv=['calculation_construct.py','calculation-propose',str(src),str(ex),str(val),*extra]
                buf=io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):cc.main()
                finally:sys.argv=old
                return json.loads(buf.getvalue())
            r=cli()
            self.assertEqual(r['status'],'validated_proposal');self.assertIn('# preserve this',r['candidate']);self.assertEqual(r['live_edits'],0)
            z=cli('--limit','0')
            self.assertEqual(z['attempts'],0);self.assertIsNone(z['candidate']);self.assertEqual(z['live_edits'],0)
