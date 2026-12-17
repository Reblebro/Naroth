"""Independent cold/warm task and persistence witnesses for Acorn."""
import contextlib
import io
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


    def test_signature_transfer_actual_api(self):
        # The runtime oracle is an existing trusted Naroth function; the learner
        # only parses the source and never invokes the function.
        import inspect
        cases=[("topics.read_knowledge(db, kid=record)",(None,),{"kid":None}),
               ("topics.read_knowledge(path=db, kid=record)",(),{"path":None,"kid":None}),
               ("topics.read_knowledge(db, path=other)",(None,),{"path":None}),
               ("topics.read_knowledge(kid=record)",(),{"kid":None}),
               ("topics.read_knowledge(db, unknown=x)",(None,),{"unknown":None}),
               ("topics.read_knowledge(record, db, kid=x)",(None,None),{"kid":None})]
        receipt=acorn.learn(self.db,"topics","read_knowledge",self.source,"Naroth topics.py checkout")
        old=0;new=0
        for expr,args,kwargs in cases:
            try:
                inspect.signature(topics.read_knowledge).bind(*args,**kwargs)
                expected="binding_matches_declaration"
            except TypeError:
                expected="binding_mismatch"
            legacy=self.check(expr)["status"]
            old+=legacy==expected
            actual=json.loads(subprocess.check_output([sys.executable,"-B",str(Path(acorn.__file__)),
                "--db",str(self.db),"inspect-binding","--module","topics","--sha",self.sha,"--expression",expr],text=True))
            new+=actual["status"]==expected
            self.assertEqual(actual["knowledge"],receipt["knowledge"])
        self.assertEqual((old,new),(0,6))
        print("ACORN_BINDING",json.dumps(dict(previous_supported=old,correct=new,cases=len(cases),fresh_process=True)))

    def test_full_parameter_shapes(self):
        source="raise RuntimeError('never execute')\ndef f(a, /, b=1, *args, c, d=2, **kw): pass\n"
        receipt=acorn.learn_signature(self.db,"sample","f",source,"explicit fixture")
        sha=receipt["source_sha256"]
        cases=[("sample.f(1,c=2)",True),("sample.f(1,2,3,c=4,x=5)",True),
               ("sample.f(a=1,c=2)",False),("sample.f(1)",False),
               ("sample.f(1,2,b=3,c=4)",False),("sample.f(1,c=2,a=3)",True)]
        for expr,valid in cases:
            result=acorn.inspect_binding(self.db,"sample",sha,expr)
            self.assertEqual(result["status"],"binding_matches_declaration" if valid else "binding_mismatch")
            self.assertFalse(result["source_executed"])
        self.assertTrue(topics.verify(self.db)["ok"])

    def test_signature_rejects_unresolved_expansions_and_stale_revision(self):
        r=acorn.learn_signature(self.db,"topics","read_knowledge",self.source,"local checkout")
        for expr in ["topics.read_knowledge(*values)","topics.read_knowledge(**values)","other.read_knowledge(a,b)"]:
            self.assertEqual(acorn.inspect_binding(self.db,"topics",self.sha,expr)["status"],"unsupported_call")
        self.assertEqual(acorn.inspect_binding(self.db,"topics",acorn.digest(self.source+"\n"),"topics.read_knowledge(a,b)")["status"],"unknown")
        with topics.dbopen(self.db,True) as conn:
            conn.execute("UPDATE blobs SET body=? WHERE digest=?",("modified",self.sha))
        self.assertEqual(acorn.inspect_binding(self.db,"topics",self.sha,"topics.read_knowledge(a,b)")["status"],"unknown")

    def test_async_signature_preserves_async_flag(self):
        source="async def f(a,b=1):\n    return a+b\n"
        receipt=acorn.learn_signature(self.db,"sample","f",source,"explicit fixture")
        result=acorn.inspect_binding(self.db,"sample",receipt["source_sha256"],"sample.f(1)")
        self.assertEqual(result["status"],"binding_matches_declaration");self.assertTrue(result["asynchronous"])

    def test_main_cli_learn_signature_inspect_and_binding(self):
        source = "def add(a,b=1):\n    return a+b\n"
        f = Path(self.temp.name)/'source.py'; f.write_text(source)
        def cli(*args):
            old = sys.argv; sys.argv = ['acorn.py', *map(str, args)]
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf): acorn.main()
            finally: sys.argv = old
            return json.loads(buf.getvalue())
        learned = cli('--db', self.db, 'learn', '--module', 'sample', '--function', 'add', '--provenance', 'fixture', '--source', f)
        sha = acorn.digest(source)
        self.assertEqual(learned['source_sha256'], sha)
        self.assertIn('knowledge', learned)
        called = cli('--db', self.db, 'inspect', '--module', 'sample', '--sha', sha, '--expression', 'sample.add(1)')
        self.assertEqual(called['status'], 'arity_matches_declaration')
        self.assertFalse(called['source_executed'])
        signed = cli('--db', self.db, 'learn-signature', '--module', 'sample', '--function', 'add', '--provenance', 'fixture', '--source', f)
        self.assertEqual(signed['source_sha256'], sha)
        bound = cli('--db', self.db, 'inspect-binding', '--module', 'sample', '--sha', sha, '--expression', 'sample.add(1,b=2)')
        self.assertEqual(bound['status'], 'binding_matches_declaration')
        self.assertFalse(bound['source_executed'])
        self.assertTrue(topics.verify(self.db)['ok'])

if __name__ == "__main__":
    unittest.main()
