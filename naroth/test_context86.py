import unittest
import torch
from context86 import Pointer,MAX_RECORDS,encode_batch,predict,read,solve,parse_context,context_answer,reference,train_pointer
from neural76 import facts

def exact_digits():
    x,y=facts()
    return {tuple(a):divmod(b,10) for a,b in zip(x.tolist(),y.tolist())}

class Context86Tests(unittest.TestCase):
    def setUp(self):
        self.m=Pointer()
        # Fixture for controller tests, not evidence of successful learning.
        with torch.no_grad():
            self.m.match.fill_(12);self.m.mismatch.fill_(-12)
            self.m.recency.fill_(5);self.m.absent.fill_(7)
        self.t=exact_digits()

    def test_updates_and_near_collision(self):
        r=[("alpha",1),("alphb",9),("alpha",-300)]
        self.assertEqual(read(self.m,r,["alpha","alphb","other"]),[-300,9,None])

    def test_verifier_abstains(self):
        r=[("alpha",1),("alpha",2)]
        with torch.no_grad():self.m.recency.fill_(-5)
        with self.assertRaises(ValueError):read(self.m,r,["alpha"])

    def test_chain(self):
        r=[("alpha",1000),("beta",10),("gamma",-3)]
        trace,calls=solve(self.m,self.t,r,"alpha",[(0,"beta"),(2,"gamma"),("if","beta","alpha","gamma")])
        self.assertEqual(trace,[1010,-3030,-3027])
        self.assertGreater(calls,0)

    def test_missing(self):
        with self.assertRaises(ValueError):solve(self.m,self.t,[("alpha",1)],"alpha",[(0,"beta")])

    def test_context_parser(self):
        p="User: Remember amber = 100.\nSeth: Noted.\nUser: Remember cedar = 250.\nSeth: Noted.\nUser: Change amber to 9.\nSeth: Updated.\nUser: What is amber plus cedar?\nSeth:"
        self.assertEqual(context_answer(self.m,self.t,p),"259.")
        with self.assertRaises(ValueError):parse_context(p+"\nextra")

    def test_labels(self):
        r=[("x",1),("x",2)]
        _,_,_,y=encode_batch([(r,"x"),(r,"y")])
        self.assertEqual(y.tolist(),[1,MAX_RECORDS])

class ContextMainTests(unittest.TestCase):
    def test_main_runs_short_real_training(self):
        import contextlib
        import io
        import json
        import sys
        import tempfile
        from pathlib import Path
        import context86
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out'
            digits=Path('trained76/digit-brain.pt').resolve()
            old=sys.argv
            sys.argv=['context86.py','--digits',str(digits),'--out',str(out),'--steps','100']
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(SystemExit,'research gate failed'):
                        context86.main()
            finally:
                sys.argv=old
            report=json.loads((out/'report.json').read_text())
            self.assertEqual(report['steps'],100)
            self.assertFalse(report['research_gate'])
            self.assertIn('results',report)
            self.assertIn('old_context',report)
            self.assertEqual(report['digit_sha256'],__import__('hashlib').sha256(digits.read_bytes()).hexdigest())


class ApprovalContextTests(unittest.TestCase):
    def test_main_packages_real_passing_context_candidate(self):
        import contextlib
        import hashlib
        import io
        import json
        import sys
        import tempfile
        from pathlib import Path
        import binding87
        import approve_context89
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);pointer=tmp/'pointer.pt'
            with contextlib.redirect_stdout(io.StringIO()):
                torch.manual_seed(87)
                model=binding87.train(50)
            torch.save(model.state_dict(),pointer)
            digits=Path('trained76/digit-brain.pt').resolve()
            out=tmp/'out'
            old=sys.argv
            sys.argv=['approve_context89.py','--pointer',str(pointer),'--digits',str(digits),'--out',str(out)]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    approve_context89.main()
            finally:
                sys.argv=old
            report=json.loads((out/'report.json').read_text())
            self.assertTrue(report['research_gate'])
            self.assertEqual(report['stress'],{'correct':256,'total':256})
            self.assertEqual(report['pointer_sha256'],hashlib.sha256(pointer.read_bytes()).hexdigest())
            self.assertEqual(report['digit_sha256'],hashlib.sha256(digits.read_bytes()).hexdigest())
            self.assertEqual((out/'pointer.pt').read_bytes(),pointer.read_bytes())
            self.assertEqual((out/'digit-brain.pt').read_bytes(),digits.read_bytes())


if __name__=="__main__":unittest.main()
