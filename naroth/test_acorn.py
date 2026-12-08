"""Independent cold/warm task and persistence witnesses for Acorn."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import acorn
import topics

class AcornTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name)/"waypoints.sqlite"
        self.source = Path(topics.__file__).read_bytes().decode("utf-8")
        self.sha = acorn.digest(self.source)

    def check(self, expression):
        return acorn.inspect_call(self.db,"topics",self.sha,expression)

    def test_cold_warm_cross_process(self):
        # Fixed independent cases use a real existing Naroth API, not a
        # generated implementation or a memorized answer in the learner.
        cases = [("topics.read_knowledge(db, record)", "arity_matches_declaration"),
                 ("topics.read_knowledge(db)", "arity_mismatch"),
                 ("topics.read_knowledge(db, record, extra)", "arity_mismatch")]
        cold = sum(self.check(expr)["status"] == expected for expr,expected in cases)
        receipt = acorn.learn(self.db,"topics","read_knowledge",self.source,"Naroth topics.py checkout")
        warm = 0
        for expr,expected in cases:
            result = json.loads(subprocess.check_output([sys.executable,"-B",str(Path(acorn.__file__)),
                "--db",str(self.db),"inspect","--module","topics","--sha",self.sha,"--expression",expr],text=True))
            warm += result["status"] == expected
            self.assertEqual(result["knowledge"],receipt["knowledge"])
            self.assertFalse(result["source_executed"])
        self.assertEqual((cold,warm),(0,3))
        self.assertTrue(topics.verify(self.db)["ok"])
        self.assertIn(receipt["knowledge"],topics.read_checkpoint(self.db,receipt["checkpoint"])["knowledge"])
        print("ACORN_TRANSFER",json.dumps(dict(cold_correct=cold,warm_correct=warm,cases=len(cases),fresh_process=True)))

    def test_dedup_and_revision_guard(self):
        first = acorn.learn(self.db,"topics","read_knowledge",self.source,"local checkout")
        self.assertEqual(first,acorn.learn(self.db,"topics","read_knowledge",self.source,"local checkout"))
        self.assertEqual(acorn.inspect_call(self.db,"topics",acorn.digest(self.source+"\n"),"topics.read_knowledge(a,b)")["status"],"unknown")

    def test_refuse_dynamic_call_shapes(self):
        for expr in ["topics.read_knowledge(*x)","topics.read_knowledge(path=a,kid=b)","other.read_knowledge(a,b)"]:
            self.assertEqual(self.check(expr)["status"],"unsupported_call")

    def test_no_source_execution_and_optional_argument(self):
        source = "raise RuntimeError('must never execute')\ndef f(a,b=1):\n    return a+b\n"
        sha = acorn.learn(self.db,"sample","f",source,"explicit fixture")["source_sha256"]
        for expr,status in [("sample.f(a)","arity_matches_declaration"),("sample.f(a,b)","arity_matches_declaration"),("sample.f()","arity_mismatch")]:
            self.assertEqual(acorn.inspect_call(self.db,"sample",sha,expr)["status"],status)

    def test_unsupported_or_ambiguous_declarations(self):
        for source in ["def f(*a): pass", "def f(a): pass\ndef f(b): pass", "@decorator\ndef f(a): pass"]:
            with self.assertRaises(ValueError):
                acorn.learn(self.db,"sample","f",source,"explicit fixture")

    def test_tampered_evidence_fails_closed(self):
        acorn.learn(self.db,"topics","read_knowledge",self.source,"local checkout")
        with topics.dbopen(self.db,True) as conn:
            conn.execute("UPDATE blobs SET body=? WHERE digest=?",("modified",self.sha))
        self.assertEqual(self.check("topics.read_knowledge(a,b)")["status"],"unknown")
        self.assertFalse(topics.verify(self.db)["ok"])

if __name__ == "__main__":
    unittest.main()
