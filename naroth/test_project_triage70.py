import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
import unittest
from unittest.mock import patch
import project_triage70 as t

class TriageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
    def file(self,name,body):
        p=self.root/name
        p.write_text(body)
        return p
    def spec(self):
        return {'maths.py:total':{'search':[{'args':[[1,2]],'expected':3},{'args':[[]],'expected':0}],'validation':[{'args':[[5,-2]],'expected':3},{'args':[[0,-3]],'expected':-3}]}}
    def typo(self):
        return self.file('maths.py','def total(values):\n    return sum(valus)\n')
    def test_typo(self):
        r=t.report([self.typo()])
        self.assertEqual(r['findings'][0]['possible_parameter'],'values')
        self.assertEqual(r['proposals'][0]['status'],'unverified_hint')
    def test_validated(self):
        p=self.typo(); old=p.read_bytes()
        r=t.report([p],self.spec())
        self.assertEqual(r['proposals'][0]['status'],'validated_proposal')
        self.assertEqual(p.read_bytes(),old)
        self.assertEqual(r['live_edits'],0)
    def test_wrong_expected(self):
        s=self.spec();s['maths.py:total']['validation'][0]['expected']=99
        self.assertEqual(t.report([self.typo()],s)['proposals'][0]['status'],'validation_failed')
    def test_dependency_chain(self):
        p=self.typo();a=self.file('app.py','from maths import total\n');b=self.file('cli.py','import app\n')
        r=t.report([p,a,b])
        self.assertEqual(r['findings'][0]['affected_files'],['app.py','cli.py'])
    def test_cycle(self):
        p=self.file('maths.py','import app\ndef total(values):\n    return sum(valus)\n')
        a=self.file('app.py','import maths\n')
        self.assertEqual(t.report([a,p])['findings'][0]['affected_files'],['app.py'])
    def test_parse_error(self):
        self.assertEqual(t.report([self.file('broken.py','def :')])['findings'][0]['kind'],'parse_error')
    def test_known_global(self):
        p=self.file('a.py','scale=2\ndef f(value):\n    return scale*value\n')
        self.assertEqual(t.report([p])['findings'],[])
    def test_import_binding(self):
        p=self.file('a.py','from math import sqrt\ndef f(value):\n    return sqrt(value)\n')
        self.assertEqual(t.report([p])['findings'],[])
    def test_scope_comprehension(self):
        p=self.file('a.py','def f(values):\n    return [x for x in values]\n')
        self.assertEqual(t.report([p])['findings'],[])
    def test_ambiguous(self):
        p=self.file('a.py','def f(cats, bats):\n    return hats\n')
        self.assertEqual(t.report([p])['proposals'],[])
    def test_multiple_unknown(self):
        p=self.file('a.py','def f(values):\n    return valus+valuez\n')
        self.assertEqual(t.report([p])['proposals'],[])
    def test_duplicate_definition(self):
        p=self.file('a.py','def f(values):\n    return valus\ndef f(values):\n    return values\n')
        self.assertEqual(t.report([p])['proposals'],[])
    def test_utf8(self):
        p=self.file('a.py','# café\ndef f(values):\n    return valus # café\n')
        r=t.report([p]); self.assertIn('+    return values # café',r['proposals'][0]['diff'])
    def test_overlapping(self):
        s=self.spec();s['maths.py:total']['validation'][0]=s['maths.py:total']['search'][0]
        with self.assertRaises(ValueError): t.report([self.typo()],s)
    def test_bad_arity(self):
        s=self.spec();s['maths.py:total']['search'][0]['args']=[[1],2]
        with self.assertRaises(ValueError): t.report([self.typo()],s)
    def test_no_execution(self):
        p=self.file('a.py','raise RuntimeError("not executed")\ndef f(value):\n    return value\n')
        self.assertFalse(t.report([p])['project_code_executed'])
    def test_symlink(self):
        p=self.typo();q=self.root/'linked.py';q.symlink_to(p)
        with self.assertRaises(OSError):t.report([q])
    def test_duplicate_input(self):
        s=self.spec();s['maths.py:total']['search'][1]=s['maths.py:total']['search'][0]
        with self.assertRaises(ValueError): t.report([self.typo()],s)
    def test_cli_prints_report(self):
        p=self.typo();out=io.StringIO()
        with patch.object(sys,'argv',['project_triage70.py',str(p)]),redirect_stdout(out):
            t.main()
        r=json.loads(out.getvalue())
        self.assertEqual(r['format'],'seth-project-triage-v1')
        self.assertEqual(r['findings'][0]['possible_parameter'],'values')
        self.assertEqual(r['live_edits'],0)
