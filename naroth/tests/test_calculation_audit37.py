import io,json,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import calculation_audit as a
import behavior as b

REF='def f(x):\n if x<0:\n  return -x\n return x\n'
VAR={'negative':'def f(x):return x', 'boundary':'def f(x):\n if x==0:\n  return 1\n return -x if x<0 else x', 'negative_offset':'def f(x):return -x+1 if x<0 else x', 'always_offset':'def f(x):return (-x if x<0 else x)+1', 'equivalent':'def f(x):return -x if x<0 else x'}
AX=[list(range(-5,6))]
SUITE={'function':'f','cases':[{'args':[1],'expected':1},{'args':[2],'expected':2}]}

class AuditTests(unittest.TestCase):
    def test_missed(self):
        r=a.audit(REF,VAR,SUITE,AX);self.assertEqual((r['detected'],r['missed'],r['domain_equivalent']),(1,3,1));self.assertEqual(r['live_edits'],0)
    def test_witness(self):
        r=a.audit(REF,VAR,SUITE,AX);w=r['rows'][0]['outside_suite_example'];self.assertEqual(w,{'args':[-5],'expected':{'value':5},'actual':{'value':-5}})
    def test_broader_suite(self):
        s={'function':'f','cases':SUITE['cases']+[{'args':[-5],'expected':5},{'args':[0],'expected':0}]};r=a.audit(REF,VAR,s,AX);self.assertEqual((r['detected'],r['missed']),(4,0))
    def test_wrong_expectation(self):
        with self.assertRaises(ValueError):a.audit(REF,VAR,{'function':'f','cases':[{'args':[1],'expected':0}]},AX)
    def test_outside_domain(self):
        with self.assertRaises(ValueError):a.audit(REF,VAR,SUITE,[[0]])
    def test_reference_error(self):
        with self.assertRaisesRegex(ValueError, 'Reference fails within the audit domain'):a.audit('def f(x):return 1//x',VAR,SUITE,AX)
    def test_type_exact(self):
        r=a.audit('def f(x):return x',{'bool':'def f(x):return x==1'},{'function':'f','cases':[{'args':[1],'expected':1}]},[[1]]);self.assertEqual(r['detected'],1)
    def test_variant_limit(self):
        with self.assertRaises(ValueError):a.audit(REF,{str(i):REF for i in range(17)},SUITE,AX)
    def test_unsupported(self):
        with self.assertRaises(b.Unsupported):a.audit(REF,{'bad':'def f(x):return open(x)'},SUITE,AX)
    def test_arity(self):
        with self.assertRaises(ValueError):a.audit(REF,{'bad':'def f(x,y):return x+y'},SUITE,AX)
    def test_loop(self):
        r=a.audit('def f(x):return 3*x',{'loop':'def f(x):\n y=0\n for i in range(2):\n  y=y+x\n return y'},{'function':'f','cases':[{'args':[0],'expected':0}]},[[0,1]],literal_loops=True);self.assertEqual(r['missed'],1)
    def test_variant_error(self):
        r=a.audit(REF,{'bad':'def f(x):return 1//x'},SUITE,AX);self.assertGreater(r['rows'][0]['domain_failures'],0)
    def test_cli_audit_reads_files_and_prints_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);paths={}
            for name,value in [('reference',REF),('variants',VAR),('suite',SUITE),('axes',AX)]:
                p=base/(name+'.json');p.write_text(value if name=='reference' else json.dumps(value));paths[name]=str(p)
            out=io.StringIO()
            with patch.object(sys,'argv',['calculation_audit.py','calculation-audit',paths['reference'],paths['variants'],paths['suite'],paths['axes']]),redirect_stdout(out):
                a.main()
            r=json.loads(out.getvalue())
            self.assertEqual(r['engine'],'calculation-suite-audit-v1')
            self.assertEqual((r['detected'],r['missed'],r['domain_equivalent']),(1,3,1))
            self.assertEqual(r['live_edits'],0)
