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

    def unpacking_fixture(self):
        source="raise RuntimeError('must never execute')\ndef f(a, b, /, c=3, *, flag=False, **extra):\n    return (a, b, c, flag, extra)\n"
        receipt=acorn.learn_signature(self.db,"sample","f",source,"explicit unpacking fixture")
        return source,receipt["source_sha256"],receipt

    def test_literal_unpacking_valid_binding(self):
        _,sha,receipt=self.unpacking_fixture()
        cases=[('sample.f(*(1, 2), **{"flag": True})',True),
               ('sample.f(*[1, 2], flag=True)',True),
               ('sample.f(1, *(2,), **{}, **{"extra": 4})',True),
               ('sample.f(*(1, 2), **{"c": 4, "extra": 5})',True),
               ('sample.f(*(1,), **{"flag": True})',False),
               ('sample.f(*(), **{"flag": True})',False),
               ('sample.f(*(1, 2, 3, 4))',False),
               ('sample.f(*(1, 2, 3), **{"c": 4})',False)]
        for expression,valid in cases:
            result=acorn.inspect_binding(self.db,"sample",sha,expression)
            self.assertEqual(result["status"],"binding_matches_declaration" if valid else "binding_mismatch",expression)
            self.assertEqual(result["knowledge"],receipt["knowledge"])
            self.assertFalse(result["source_executed"])

    def test_literal_unpacking_repeated_dict_keys(self):
        _,sha,_=self.unpacking_fixture()
        cases=['sample.f(*(1, 2), **{"flag": True, "flag": False})',
               'sample.f(1, 2, **{"extra": 1, "extra": 2})',
               'sample.f(*(1, 2), **{"flag": boom(), "flag": False})']
        for expression in cases:
            result=acorn.inspect_binding(self.db,"sample",sha,expression)
            self.assertEqual(result["status"],"binding_matches_declaration",expression)
            self.assertFalse(result["source_executed"])
        shape=acorn.literal_call_shape(acorn.parse('sample.f(**{"a": boom(), "b": 2, "a": 3})',"eval").body)
        self.assertEqual(shape,(0,["a","b"]))

    def test_literal_unpacking_duplicate_keywords(self):
        _,sha,_=self.unpacking_fixture()
        cases=['sample.f(*(1, 2), flag=True, flag=False)',
               'sample.f(1, 2, flag=True, **{"flag": False})',
               'sample.f(*(1, 2), **{"flag": True}, **{"flag": False})',
               'sample.f(1, 2, flag=False, **{"flag": True, "flag": False})',
               'sample.f(1, 2, **{"flag": True, "flag": False}, **{"flag": False})']
        for expression in cases:
            result=acorn.inspect_binding(self.db,"sample",sha,expression)
            self.assertEqual(result["status"],"binding_mismatch",expression)
            self.assertEqual(result["reason"],"duplicate_keyword",expression)
            self.assertFalse(result["source_executed"])

    def test_literal_unpacking_combined_expansion_budget(self):
        receipt=acorn.learn_signature(self.db,"sample","g","raise RuntimeError('must never execute')\ndef g(*args, **kw): pass\n","explicit budget fixture")
        sha=receipt["source_sha256"]
        def mixed(positional,keywords):
            args=", ".join(["1"]*positional)
            items=", ".join(f'"k{i}": {i}' for i in range(keywords))
            return f'sample.g(*({args}), **{{{items}}})'
        for positional,keywords,status in [(32,32,"binding_matches_declaration"),
                                           (32,33,"unsupported_call"),
                                           (40,40,"unsupported_call")]:
            result=acorn.inspect_binding(self.db,"sample",sha,mixed(positional,keywords))
            self.assertEqual(result["status"],status,f"{positional}+{keywords}")
            self.assertFalse(result["source_executed"])
        explicit=", ".join(["0"]*70)
        expanded=", ".join(["1"]*acorn.EXPANSION_LIMIT)
        result=acorn.inspect_binding(self.db,"sample",sha,f"sample.g({explicit}, *({expanded}))")
        self.assertEqual(result["status"],"binding_matches_declaration")
        self.assertFalse(result["source_executed"])

    def test_literal_unpacking_repeated_raw_entries_use_budget(self):
        _,sha,_=self.unpacking_fixture()
        at_limit='sample.f(1, 2, **{'+", ".join(['"flag": True']*acorn.EXPANSION_LIMIT)+'})'
        over_limit='sample.f(1, 2, **{'+", ".join(['"flag": True']*(acorn.EXPANSION_LIMIT+1))+'})'
        result=acorn.inspect_binding(self.db,"sample",sha,at_limit)
        self.assertEqual(result["status"],"binding_matches_declaration")
        self.assertFalse(result["source_executed"])
        result=acorn.inspect_binding(self.db,"sample",sha,over_limit)
        self.assertEqual(result["status"],"unsupported_call")
        self.assertFalse(result["source_executed"])

    def test_literal_unpacking_rejects_dynamic_ambiguous_and_oversized(self):
        _,sha,_=self.unpacking_fixture()
        boundary=acorn.learn_signature(self.db,"sample","g","def g(*args): pass\n","explicit boundary fixture")
        at_limit="sample.g(*("+", ".join(["1"]*acorn.EXPANSION_LIMIT)+"))"
        self.assertEqual(acorn.inspect_binding(self.db,"sample",boundary["source_sha256"],at_limit)["status"],"binding_matches_declaration")
        too_many="sample.f(*("+", ".join(["1"]*(acorn.EXPANSION_LIMIT+1))+"))"
        too_many_list="sample.f(*["+", ".join(["1"]*(acorn.EXPANSION_LIMIT+1))+"])"
        too_many_dict='sample.f(1, 2, **{'+", ".join(f'"k{i}": {i}' for i in range(acorn.EXPANSION_LIMIT+1))+'} )'
        for expression in ["sample.f(*values)","sample.f(**values)",
                           "sample.f(*(1, *values))","sample.f(*[1, *values])",
                           "sample.f(*range(2))","sample.f(*(x for x in (1, 2)))",
                           'sample.f(*"ab")','sample.f(**dict(flag=True))',
                           'sample.f(**{"flag": True, **values})','sample.f(**{key: True})',
                           'sample.f(**{1: True})','sample.f(**{"flag" + "": True})',
                           too_many,too_many_list,too_many_dict]:
            result=acorn.inspect_binding(self.db,"sample",sha,expression)
            self.assertEqual(result["status"],"unsupported_call",expression)
            self.assertFalse(result["source_executed"])

    def test_literal_unpacking_stale_source_hash(self):
        source,sha,_=self.unpacking_fixture()
        stale=acorn.digest(source+"\n# changed\n")
        self.assertNotEqual(stale,sha)
        self.assertEqual(acorn.inspect_binding(self.db,"sample",sha,'sample.f(*(1, 2), **{"flag": True})')["status"],"binding_matches_declaration")
        result=acorn.inspect_binding(self.db,"sample",stale,'sample.f(*(1, 2), **{"flag": True})')
        self.assertEqual(result["status"],"unknown")
        self.assertFalse(result["source_executed"])
        self.assertTrue(topics.verify(self.db)["ok"])

    def test_literal_unpacking_reuse_after_fresh_process(self):
        source=("raise RuntimeError('must never execute')\n"
                "def f(a, b, /, c=3, *, flag=False, **extra):\n"
                "    return (a, b, c, flag, extra)\n")
        path=Path(self.temp.name)/"sample.py"
        path.write_text(source,encoding="utf-8")
        learn=json.loads(subprocess.check_output([sys.executable,"-B",str(Path(acorn.__file__)),
            "--db",str(self.db),"learn-signature","--module","sample","--function","f",
            "--provenance","fresh process fixture","--source",str(path)],text=True))
        sha=learn["source_sha256"]
        cases=[('sample.f(*(1, 2), **{"flag": True})',"binding_matches_declaration"),
               ('sample.f(1, 2, flag=True, **{"flag": False})',"binding_mismatch"),
               ('sample.f(*values)',"unsupported_call")]
        for expression,status in cases:
            result=json.loads(subprocess.check_output([sys.executable,"-B",str(Path(acorn.__file__)),
                "--db",str(self.db),"inspect-binding","--module","sample","--sha",sha,"--expression",expression],text=True))
            self.assertEqual(result["status"],status,expression)
            self.assertFalse(result["source_executed"])
            if status=="binding_matches_declaration":
                self.assertEqual(result["knowledge"],learn["knowledge"])
        self.assertTrue(topics.verify(self.db)["ok"])

    def test_source_call_audit(self):
        _,sha,receipt=self.unpacking_fixture()
        caller=("raise RuntimeError('must never execute')\n"
                "sample.f(*(1, 2), **{\"flag\": True})\n"
                "sample.f(*(1,), **{\"flag\": True})\n"
                "sample.f(*values)\n"
                "sample.f(1, 2, flag=True, **{\"flag\": False})\n"
                "other.f(*values)\n"
                "renamed = sample.f\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertFalse(result["source_executed"])
        self.assertEqual(result["matched_calls"],4)
        calls=result["calls"]
        self.assertEqual([c["line"] for c in calls],[2,3,4,5])
        self.assertEqual([c["status"] for c in calls],
                         ["binding_matches_declaration","binding_mismatch",
                          "unsupported_call","binding_mismatch"])
        self.assertEqual(calls[3]["reason"],"duplicate_keyword")
        self.assertTrue(all(not c["source_executed"] for c in calls))
        self.assertEqual(calls[0]["knowledge"],receipt["knowledge"])
        self.assertEqual(calls[1]["knowledge"],receipt["knowledge"])

    def test_source_call_audit_stale_and_limit(self):
        _,sha,_=self.unpacking_fixture()
        expression='sample.f(*(1, 2), **{\"flag\": True})\n'
        stale=acorn.digest("changed")
        result=acorn.inspect_calls(self.db,"sample",stale,expression)
        self.assertEqual(result["calls"][0]["status"],"unknown")
        self.assertFalse(result["source_executed"])
        with topics.dbopen(self.db,True) as conn:
            conn.execute("UPDATE blobs SET body=? WHERE digest=?",("modified",sha))
        result=acorn.inspect_calls(self.db,"sample",sha,expression)
        self.assertEqual(result["calls"][0]["status"],"unknown")
        too_many="".join('sample.f(*values)\n' for _ in range(acorn.CALL_LIMIT+1))
        result=acorn.inspect_calls(self.db,"sample",sha,too_many)
        self.assertEqual(result["status"],"unsupported_source")
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_rejects_module_shadowing(self):
        _,sha,_=self.unpacking_fixture()
        result=acorn.inspect_calls(self.db,"sample",sha,
            "import sample\nsample.f(*(1, 2), **{'flag': True})\n")
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration")
        cases=[
            "def h(sample):\n    sample.f(*(1, 2), **{'flag': True})\n",
            "sample = other\nsample.f(*(1, 2), **{'flag': True})\n",
            "import other as sample\nsample.f(*(1, 2), **{'flag': True})\n",
            "from other import sample\nsample.f(*(1, 2), **{'flag': True})\n",
            "def sample(): pass\nsample.f(*(1, 2), **{'flag': True})\n",
        ]
        for caller in cases:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],"module name shadowed",caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result, caller)

    def test_source_call_audit_module_alias(self):
        _,sha,receipt=self.unpacking_fixture()
        caller=("import sample as s\n"
                "s.f(*(1, 2), **{\"flag\": True})\n"
                "s.f(*(1,), **{\"flag\": True})\n"
                "sample.f(*(1, 2), **{\"flag\": True})\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],3)
        calls=result["calls"]
        self.assertEqual([c["line"] for c in calls],[2,3,4])
        self.assertEqual([c["status"] for c in calls],
                         ["binding_matches_declaration","binding_mismatch",
                          "binding_matches_declaration"])
        self.assertEqual(calls[0]["knowledge"],receipt["knowledge"])
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_rejects_alias_shadowing(self):
        _,sha,_=self.unpacking_fixture()
        cases=[
            "import sample as s\ndef h(s):\n    s.f(*(1, 2), **{'flag': True})\n",
            "import sample as s\ns = other\ns.f(*(1, 2), **{'flag': True})\n",
            "import sample as s\nimport other as s\ns.f(*(1, 2), **{'flag': True})\n",
            "import sample as s\nfrom other import sample as s\ns.f(*(1, 2), **{'flag': True})\n",
        ]
        for caller in cases:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],"module alias shadowed",caller)
            self.assertFalse(result["source_executed"],caller)
        nested="def h():\n    import sample as s\n    s.f(*(1, 2), **{'flag': True})\n"
        result=acorn.inspect_calls(self.db,"sample",sha,nested)
        self.assertEqual(result["status"],"unsupported_source")
        self.assertEqual(result["reason"],"module alias must be top-level")
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_rejects_wildcard_before_bare_call(self):
        _,sha,_=self.unpacking_fixture()
        cases=[
            ("from other import *\nsample.f(*(1, 2), **{'flag': True})\n","module name shadowed"),
            ("from sample import *\nsample.f(*(1, 2), **{'flag': True})\n","module name shadowed"),
            ("from . import *\nsample.f(*(1, 2), **{'flag': True})\n","module name shadowed"),
            ("import sample\nfrom other import *\nsample.f(*(1, 2), **{'flag': True})\n","module name shadowed"),
            ("def h():\n    from other import *\nsample.f(*(1, 2), **{'flag': True})\n","module name shadowed"),
            ("import sample\ndef h():\n    sample.f(*(1, 2), **{'flag': True})\nfrom other import *\n","module name shadowed"),
        ]
        for caller,reason in cases:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],reason,caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result,caller)

    def test_holdout_tp15_type_parameter_scoped_to_class(self):
        _,sha,_=self.unpacking_fixture()
        caller=("import sample\n"
                "class C[sample]:\n"
                "    pass\n"
                "sample.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_holdout_tp16_type_parameter_scoped_to_function(self):
        _,sha,_=self.unpacking_fixture()
        caller=("import sample\n"
                "def h[sample]():\n"
                "    pass\n"
                "sample.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_holdout_tp17_alias_type_parameter_scoped_to_function(self):
        _,sha,_=self.unpacking_fixture()
        caller=("import sample as s\n"
                "def h[s]():\n"
                "    pass\n"
                "s.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_holdout_tp18_type_parameter_scoped_to_type_alias(self):
        _,sha,_=self.unpacking_fixture()
        caller=("import sample\n"
                "type A[sample] = int\n"
                "sample.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_rejects_type_parameter_shadowing(self):
        _,sha,_=self.unpacking_fixture()
        callers=[
            "def h[sample]():\n    sample.f(1)\n",
            "def h[**sample]():\n    sample.f(1)\n",
            "class C[*sample]:\n    x = sample.f(1)\n",
            "class C[sample]:\n    x = sample.f(1)\n",
            "type A[sample] = sample.f(1)\n",
            "def h[sample](x: sample.f(1)): pass\n",
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],"module name shadowed",caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result,caller)

    def test_source_call_audit_rejects_wildcard_after_alias_import(self):
        _,sha,_=self.unpacking_fixture()
        caller=("import sample as s\n"
                "from other import *\n"
                "s.f(*(1, 2), **{'flag': True})\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"unsupported_source")
        self.assertEqual(result["reason"],"module alias shadowed")
        self.assertFalse(result["source_executed"])
        self.assertNotIn("calls",result)

    def test_source_call_audit_wildcard_unrelated_module_stays_checked(self):
        _,sha,_=self.unpacking_fixture()
        caller=("from other import *\n"
                "import other\n"
                "other.f(*(1, 2), **{'flag': True})\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],0)
        self.assertEqual(result["calls"],[])
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_accepts_explicit_import_in_same_suite(self):
        _,sha,receipt=self.unpacking_fixture()
        callers=[
            ("from other import *\n"
             "if c:\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "if c:\n"
             "    pass\n"
             "else:\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "with ctx():\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "try:\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"
             "except Exception:\n"
             "    pass\n"),
            ("from other import *\n"
             "try:\n"
             "    pass\n"
             "finally:\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "try:\n"
             "    pass\n"
             "except Exception:\n"
             "    pass\n"
             "else:\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "for x in items:\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "while c:\n"
             "    import sample\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "match x:\n"
             "    case 1:\n"
             "        import sample\n"
             "        sample.f(1, 2, flag=True)\n"),
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"checked",caller)
            self.assertEqual(result["matched_calls"],1,caller)
            self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration",caller)
            self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"],caller)
            self.assertFalse(result["source_executed"],caller)

    def test_source_call_audit_allows_call_in_generator_first_iterable_before_wildcard(self):
        _,sha,receipt=self.unpacking_fixture()
        callers=[
            ("import sample\n"
             "g = (x for x in sample.f(1, 2, flag=True))\n"
             "from other import *\n"),
            ("import sample\n"
             "g = (x for x in sample.f(1, 2, flag=True) for y in range(2))\n"
             "from other import *\n"),
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"checked",caller)
            self.assertEqual(result["matched_calls"],1,caller)
            self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration",caller)
            self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"],caller)
            self.assertFalse(result["source_executed"],caller)
        negative=("from other import *\n"
                  "g = (x for x in sample.f(1, 2, flag=True))\n")
        result=acorn.inspect_calls(self.db,"sample",sha,negative)
        self.assertEqual(result["status"],"unsupported_source")
        self.assertEqual(result["reason"],"module name shadowed")
        self.assertNotIn("calls",result)

    def test_holdout_ua04_unrelated_function_local_does_not_shadow_alias(self):
        _,sha,_=self.unpacking_fixture()
        caller=("import sample as s\n"
                "def unrelated():\n"
                "    s = 1\n"
                "s.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_holdout_ua05_unrelated_class_attribute_does_not_shadow_alias(self):
        _,sha,_=self.unpacking_fixture()
        caller=("import sample as s\n"
                "class C:\n"
                "    s = 1\n"
                "s.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_ignores_shadowing_of_unused_alias(self):
        _,sha,receipt=self.unpacking_fixture()
        callers=[
            ("import sample\n"
             "import sample as s\n"
             "s = other\n"
             "sample.f(1, 2, flag=True)\n"),
            ("import sample\n"
             "import sample as s\n"
             "def h(s):\n"
             "    sample.f(1, 2, flag=True)\n"),
            ("import sample\n"
             "import sample as s\n"
             "import other as s\n"
             "sample.f(1, 2, flag=True)\n"),
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"checked",caller)
            self.assertEqual(result["matched_calls"],1,caller)
            self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration",caller)
            self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"],caller)
            self.assertFalse(result["source_executed"],caller)

    def test_source_call_audit_accepts_enclosing_function_import_in_nested_scope(self):
        _,sha,receipt=self.unpacking_fixture()
        callers=[
            ("from other import *\n"
             "def h():\n"
             "    import sample\n"
             "    def inner():\n"
             "        sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "def h():\n"
             "    import sample\n"
             "    class C:\n"
             "        sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "def h():\n"
             "    import sample\n"
             "    class C:\n"
             "        def m(self):\n"
             "            sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "def h():\n"
             "    import sample\n"
             "    class A:\n"
             "        class B:\n"
             "            sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "def h():\n"
             "    import sample\n"
             "    def inner(x=sample.f(1, 2, flag=True)): pass\n"),
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"checked",caller)
            self.assertEqual(result["matched_calls"],1,caller)
            self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration",caller)
            self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"],caller)
            self.assertFalse(result["source_executed"],caller)

    def test_source_call_audit_accepts_submodule_import_binding_package(self):
        _,sha,receipt=self.unpacking_fixture()
        callers=[
            ("import sample.submodule\n"
             "sample.f(1, 2, flag=True)\n"),
            ("from other import *\n"
             "import sample.submodule\n"
             "sample.f(1, 2, flag=True)\n"),
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"checked",caller)
            self.assertEqual(result["matched_calls"],1,caller)
            self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration",caller)
            self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"],caller)
            self.assertFalse(result["source_executed"],caller)
        negative=("import sample.submodule as sample\n"
                  "sample.f(1, 2, flag=True)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,negative)
        self.assertEqual(result["status"],"unsupported_source")
        self.assertEqual(result["reason"],"module name shadowed")
        self.assertNotIn("calls",result)

    def test_cli_reports_bad_source_without_traceback(self):
        _,sha,_=self.unpacking_fixture()
        bad_utf8=Path(self.temp.name)/"bad_utf8.py"
        bad_utf8.write_bytes(b"import sample\n\xff\n")
        bad_syntax=Path(self.temp.name)/"bad_syntax.py"
        bad_syntax.write_bytes(b"def (:\n")
        for path,expected in [(bad_utf8,"source must be valid UTF-8"),(bad_syntax,"invalid syntax")]:
            proc=subprocess.run([sys.executable,"-B",str(Path(acorn.__file__)),"--db",str(self.db),
                "inspect-calls","--module","sample","--sha",sha,"--source",str(path)],
                capture_output=True,text=True)
            self.assertEqual(proc.returncode,2,proc.stderr)
            self.assertEqual(proc.stdout,"")
            self.assertIn("acorn error:",proc.stderr)
            self.assertIn(expected,proc.stderr)
            self.assertNotIn("Traceback",proc.stderr)

    def test_holdout_bi10_deep_unary_minus_reports_clean_cli_error(self):
        _,sha,_=self.unpacking_fixture()
        bad_input=Path(self.temp.name)/"deep_unary.py"
        bad_input.write_bytes(b"x = " + b"-"*10000 + b"1\nsample.f(1)\n")
        proc=subprocess.run([sys.executable,"-B",str(Path(acorn.__file__)),"--db",str(self.db),
            "inspect-calls","--module","sample","--sha",sha,"--source",str(bad_input)],
            capture_output=True,text=True)
        self.assertEqual(proc.returncode,2,proc.stderr)
        self.assertEqual(proc.stdout,"")
        self.assertIn("acorn error:",proc.stderr)
        self.assertNotIn("Traceback",proc.stderr)

    def test_source_call_audit_refuses_deeply_nested_source(self):
        _,sha,_=self.unpacking_fixture()
        caller="x="+"+".join(["1"]*10000)+"\nsample.f(1)\n"
        with self.assertRaisesRegex(ValueError,"source nesting limit"):
            acorn.inspect_calls(self.db,"sample",sha,caller)

    def test_source_call_audit_fixture_wildcard_case(self):
        _,sha,_=self.unpacking_fixture()
        result=acorn.inspect_calls(self.db,"sample",sha,
            "from other import *\nsample.f(1, 2, flag=True)\n")
        self.assertEqual(result["status"],"unsupported_source")
        self.assertEqual(result["reason"],"module name shadowed")
        self.assertFalse(result["source_executed"])
        self.assertNotIn("calls",result)

    def test_source_call_audit_wildcard_then_explicit_import_stays_checked(self):
        _,sha,receipt=self.unpacking_fixture()
        caller=("from other import *\n"
                "import sample\n"
                "sample.f(*(1, 2), **{'flag': True})\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration")
        self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"])
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_wildcard_then_alias_import_stays_checked(self):
        _,sha,receipt=self.unpacking_fixture()
        caller=("from other import *\n"
                "import sample as s\n"
                "s.f(*(1, 2), **{'flag': True})\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration")
        self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"])
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_call_before_wildcard_stays_checked(self):
        _,sha,receipt=self.unpacking_fixture()
        caller=("import sample\n"
                "sample.f(*(1, 2), **{'flag': True})\n"
                "from other import *\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration")
        self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"])
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_rejects_early_evaluated_header_calls(self):
        _,sha,_=self.unpacking_fixture()
        cases=[
            "from other import *\n@sample.f(1, 2, flag=True)\ndef h(): pass\nimport sample\n",
            "from other import *\ndef h(x=sample.f(1, 2, flag=True)): pass\nimport sample\n",
            "from other import *\ndef h(x: sample.f(1, 2, flag=True)): pass\nimport sample\n",
            "from other import *\nh = lambda x=sample.f(1, 2, flag=True): x\nimport sample\n",
            "from other import *\n@sample.f(1, 2, flag=True)\nclass C: pass\nimport sample\n",
        ]
        for caller in cases:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],"module name shadowed",caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result,caller)

    def test_source_call_audit_rejects_generator_expression_before_wildcard(self):
        _,sha,_=self.unpacking_fixture()
        callers=[
            "import sample\ng = (sample.f(1, 2, flag=True) for _ in range(1))\nfrom other import *\n",
            "import sample\ng = (x for x in range(1) if sample.f(1, 2, flag=True))\nfrom other import *\n",
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],"module name shadowed",caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result,caller)

    def test_source_call_audit_rejects_function_called_before_restoring_import(self):
        _,sha,_=self.unpacking_fixture()
        callers=[
            "from other import *\ndef h():\n    sample.f(1, 2, flag=True)\nh()\nimport sample\n",
            "import sample\ndef h():\n    sample.f(1, 2, flag=True)\nfrom other import *\nh()\nimport sample\n",
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],"module name shadowed",caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result,caller)

    def test_source_call_audit_function_defined_after_restoring_import_stays_checked(self):
        _,sha,receipt=self.unpacking_fixture()
        caller=("from other import *\n"
                "import sample\n"
                "def h():\n"
                "    sample.f(1, 2, flag=True)\n"
                "h()\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration")
        self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"])
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_function_local_import_wins_over_wildcard(self):
        _,sha,receipt=self.unpacking_fixture()
        callers=[
            ("from other import *\n"
             "def h():\n"
             "    import sample\n"
             "    sample.f(*(1, 2), **{'flag': True})\n"),
            ("def h():\n"
             "    import sample\n"
             "    sample.f(*(1, 2), **{'flag': True})\n"
             "from other import *\n"),
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"checked",caller)
            self.assertEqual(result["matched_calls"],1,caller)
            self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration",caller)
            self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"],caller)
            self.assertFalse(result["source_executed"],caller)

    def test_source_call_audit_rejects_function_local_import_after_call(self):
        _,sha,_=self.unpacking_fixture()
        cases=[
            ("import sample\n"
             "def h():\n"
             "    sample.f(1)\n"
             "    import sample\n","module name shadowed"),
            ("def h():\n"
             "    sample.f(1)\n"
             "    import sample\n","module name shadowed"),
            ("import sample as s\n"
             "def h():\n"
             "    s.f(1)\n"
             "    import sample as s\n","module alias shadowed"),
            ("import sample\n"
             "def h(c):\n"
             "    if c:\n"
             "        import sample\n"
             "    sample.f(1)\n","module name shadowed"),
            ("import sample\n"
             "def h(c):\n"
             "    sample.f(1)\n"
             "    if c:\n"
             "        import sample\n","module name shadowed"),
            ("def h():\n"
             "    class C:\n"
             "        sample.f(1)\n"
             "        import sample\n"
             "    import sample\n"
             "h()\n","module name shadowed"),
        ]
        for caller,reason in cases:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],reason,caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result,caller)

    def test_holdout_br08_if_else_imports_bind_name(self):
        _,sha,_=self.unpacking_fixture()
        caller=("def h(c):\n"
                "    if c:\n"
                "        import sample\n"
                "    else:\n"
                "        import sample\n"
                "    sample.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_holdout_br09_finally_import_binds_name(self):
        _,sha,_=self.unpacking_fixture()
        caller=("def h():\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        import sample\n"
                "    sample.f(1)\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertFalse(result["source_executed"])

    def test_holdout_ns08_class_body_later_import_leaves_call_unbound(self):
        _,sha,_=self.unpacking_fixture()
        caller=("def h():\n"
                "    import sample\n"
                "    class C:\n"
                "        sample.f(1)\n"
                "        import sample\n"
                "h()\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"unsupported_source")
        self.assertEqual(result["reason"],"module name shadowed")
        self.assertFalse(result["source_executed"])
        self.assertNotIn("calls",result)

    def test_source_call_audit_rejects_class_body_call_satisfied_only_by_function_import(self):
        _,sha,_=self.unpacking_fixture()
        caller=("from other import *\n"
                "def h():\n"
                "    import sample\n"
                "    class C:\n"
                "        sample.f(1)\n"
                "        import sample\n"
                "h()\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"unsupported_source")
        self.assertEqual(result["reason"],"module name shadowed")
        self.assertFalse(result["source_executed"])
        self.assertNotIn("calls",result)

    def test_source_call_audit_class_body_import_before_call_stays_checked(self):
        _,sha,receipt=self.unpacking_fixture()
        caller=("from other import *\n"
                "def h():\n"
                "    import sample\n"
                "    class C:\n"
                "        import sample\n"
                "        sample.f(1, 2, flag=True)\n"
                "h()\n")
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],"checked")
        self.assertEqual(result["matched_calls"],1)
        self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration")
        self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"])
        self.assertFalse(result["source_executed"])

    def test_source_call_audit_rejects_deferred_body_under_wildcard(self):
        _,sha,_=self.unpacking_fixture()
        cases=[
            ("from other import *\n"
             "class C:\n"
             "    import sample\n"
             "    f = lambda: sample.f(1)\n"),
            ("from other import *\n"
             "class C:\n"
             "    import sample\n"
             "    g = (sample.f(1, 2, flag=True) for _ in range(1))\n"),
            ("from other import *\n"
             "class C:\n"
             "    import sample\n"
             "    values = [sample.f(1, 2, flag=True) for _ in range(1)]\n"),
            ("from other import *\n"
             "def h():\n"
             "    import sample\n"
             "    f = lambda: sample.f(1, 2, flag=True)\n"),
        ]
        for caller in cases:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"unsupported_source",caller)
            self.assertEqual(result["reason"],"module name shadowed",caller)
            self.assertFalse(result["source_executed"],caller)
            self.assertNotIn("calls",result,caller)

    def test_source_call_audit_deferred_bodies_without_wildcard_stay_checked(self):
        _,sha,receipt=self.unpacking_fixture()
        callers=[
            ("class C:\n"
             "    import sample\n"
             "    f = lambda: sample.f(1, 2, flag=True)\n"),
            ("class C:\n"
             "    import sample\n"
             "    g = (sample.f(1, 2, flag=True) for _ in range(1))\n"),
            ("class C:\n"
             "    import sample\n"
             "    values = [sample.f(1, 2, flag=True) for _ in range(1)]\n"),
            ("def h():\n"
             "    import sample\n"
             "    f = lambda: sample.f(1, 2, flag=True)\n"),
        ]
        for caller in callers:
            result=acorn.inspect_calls(self.db,"sample",sha,caller)
            self.assertEqual(result["status"],"checked",caller)
            self.assertEqual(result["matched_calls"],1,caller)
            self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration",caller)
            self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"],caller)
            self.assertFalse(result["source_executed"],caller)

    def test_source_call_audit_fresh_process(self):
        _,sha,receipt=self.unpacking_fixture()
        path=Path(self.temp.name)/"caller.py"
        path.write_text("raise RuntimeError('must never execute')\nsample.f(*(1, 2), **{'flag': True})\n",encoding="utf-8")
        result=json.loads(subprocess.check_output([sys.executable,"-B",str(Path(acorn.__file__)),
            "--db",str(self.db),"inspect-calls","--module","sample","--sha",sha,
            "--source",str(path)],text=True))
        self.assertEqual(result["status"],"checked")
        self.assertFalse(result["source_executed"])
        self.assertEqual(result["calls"][0]["status"],"binding_matches_declaration")
        self.assertEqual(result["calls"][0]["knowledge"],receipt["knowledge"])
        self.assertTrue(topics.verify(self.db)["ok"])

    def _holdout_audit(self,caller,status,reason=None,matched_calls=None):
        _,sha,_=self.unpacking_fixture()
        result=acorn.inspect_calls(self.db,"sample",sha,caller)
        self.assertEqual(result["status"],status,caller)
        self.assertFalse(result["source_executed"],caller)
        if matched_calls is None:
            self.assertNotIn("calls",result,caller)
        else:
            self.assertEqual(result["matched_calls"],matched_calls,caller)
        if reason is not None:
            self.assertEqual(result["reason"],reason,caller)
        return result

    def test_holdout_sc07_module_if_without_else_refused(self):
        self._holdout_audit("if flag:\n    import sample\nelse:\n    pass\nsample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_sh08_global_rebind_function_refused(self):
        self._holdout_audit("import sample\nimport other\ndef rebind():\n    global sample\n    sample = other\nrebind()\nsample.f(2)\n",
                            "unsupported_source","module name rebound")

    def test_holdout_own01_if_without_else_refused(self):
        self._holdout_audit("if ready:\n    import sample\nsample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_own02_if_elif_without_else_refused(self):
        self._holdout_audit("if a:\n    import sample\nelif b:\n    import sample\nsample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_own03_if_elif_else_all_import_checked(self):
        self._holdout_audit("if a:\n    import sample\nelif b:\n    import sample\nelse:\n    import sample\nsample.f(1)\n",
                            "checked",matched_calls=1)

    def test_holdout_own04_try_except_both_import_checked(self):
        self._holdout_audit("try:\n    import sample\nexcept Exception:\n    import sample\nsample.f(1)\n",
                            "checked",matched_calls=1)

    def test_holdout_own05_try_only_except_import_refused(self):
        self._holdout_audit("try:\n    pass\nexcept Exception:\n    import sample\nsample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_own06_try_finally_import_checked(self):
        self._holdout_audit("try:\n    risky()\nfinally:\n    import sample\nsample.f(1)\n",
                            "checked",matched_calls=1)

    def test_holdout_own07_for_body_import_refused(self):
        self._holdout_audit("for item in items:\n    import sample\nsample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_own08_for_body_and_else_import_checked(self):
        self._holdout_audit("for item in items:\n    import sample\nelse:\n    import sample\nsample.f(1)\n",
                            "checked",matched_calls=1)

    def test_holdout_own09_while_body_import_refused(self):
        self._holdout_audit("while flag:\n    import sample\nsample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_own10_with_body_import_checked(self):
        self._holdout_audit("with context():\n    import sample\nsample.f(1)\n",
                            "checked",matched_calls=1)

    def test_holdout_own11_match_case_only_refused(self):
        self._holdout_audit("match value:\n    case 1:\n        import sample\nsample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_own12_match_exhaustive_import_checked(self):
        self._holdout_audit("match value:\n    case 1:\n        import sample\n    case _:\n        import sample\nsample.f(1)\n",
                            "checked",matched_calls=1)

    def test_holdout_own13_global_assignment_called_before_refused(self):
        self._holdout_audit("import sample\nimport other\ndef reset():\n    global sample\n    sample = other\nreset()\nsample.f(2)\n",
                            "unsupported_source","module name rebound")

    def test_holdout_own14_global_del_called_before_refused(self):
        self._holdout_audit("import sample\ndef wipe():\n    global sample\n    del sample\nwipe()\nsample.f(2)\n",
                            "unsupported_source","module name rebound")

    def test_holdout_own15_global_assignment_never_called_checked(self):
        self._holdout_audit("import sample\nimport other\ndef reset():\n    global sample\n    sample = other\nsample.f(2)\n",
                            "checked",matched_calls=1)

    def test_holdout_own16_global_assignment_wrapper_call_refused(self):
        self._holdout_audit("import sample\nimport other\ndef reset():\n    global sample\n    sample = other\ndef wrapper():\n    reset()\nwrapper()\nsample.f(2)\n",
                            "unsupported_source","module name rebound")

    def test_holdout_own17_module_del_refused(self):
        self._holdout_audit("import sample\ndel sample\nsample.f(2)\n",
                            "unsupported_source","module name shadowed")

    def test_holdout_own18_module_level_rebind_refused(self):
        self._holdout_audit("import sample\ndef sample():\n    pass\nsample.f(2)\n",
                            "unsupported_source","module name shadowed")

    def test_holdout_own19_module_rebind_after_import_refused(self):
        self._holdout_audit("import sample\nimport other\nsample = other\nsample.f(2)\n",
                            "unsupported_source","module name shadowed")

    def test_holdout_own20_class_body_rebind_before_call_refused(self):
        self._holdout_audit("import sample\nimport other\nclass C:\n    sample = other\n    value = sample.f(2)\n",
                            "unsupported_source","module name shadowed")

    def test_holdout_own21_class_global_rebind_refused(self):
        self._holdout_audit("import sample\nimport other\nclass C:\n    global sample\n    sample = other\nsample.f(2)\n",
                            "unsupported_source","module name rebound")

    def test_holdout_own22_class_attribute_method_call_checked(self):
        self._holdout_audit("import sample\nimport other\nclass C:\n    sample = other\n    def m(self):\n        return sample.f(2)\n",
                            "checked",matched_calls=1)

    def test_holdout_own23_alias_global_rebind_refused(self):
        self._holdout_audit("import sample as s\nimport other\ndef reset():\n    global s\n    s = other\nreset()\ns.f(2)\n",
                            "unsupported_source","module alias rebound")

    def test_holdout_own24_star_import_before_call_refused(self):
        self._holdout_audit("from other import *\nsample.f(2)\n",
                            "unsupported_source","module name shadowed")

    def test_holdout_own25_star_then_explicit_import_checked(self):
        self._holdout_audit("from other import *\nimport sample\nsample.f(2)\n",
                            "checked",matched_calls=1)

    def test_holdout_own26_nested_star_import_refused(self):
        self._holdout_audit("with context():\n    from other import *\nsample.f(2)\n",
                            "unsupported_source","module name shadowed")

    def test_holdout_own27_conditional_alias_all_paths_checked(self):
        self._holdout_audit("import sample as s\nif flag:\n    import sample as s\nelse:\n    import sample as s\ns.f(2)\n",
                            "checked",matched_calls=1)

    def test_holdout_own28_call_in_unimported_else_refused(self):
        self._holdout_audit("if flag:\n    import sample\nelse:\n    sample.f(1)\n",
                            "unsupported_source","module name may be unbound")

    def test_holdout_own29_call_inside_importing_branch_checked(self):
        self._holdout_audit("if flag:\n    import sample\n    sample.f(1)\nelse:\n    pass\n",
                            "checked",matched_calls=1)

    def test_holdout_own30_function_try_except_both_checked(self):
        self._holdout_audit("def h():\n    try:\n        import sample\n    except Exception:\n        import sample\n    return sample.f(1)\n",
                            "checked",matched_calls=1)

    def test_holdout_b06_subscript_call_with_rebind_refused(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "def swap():\n"
            "    global sample\n"
            "    sample = other\n"
            "table = {'swap': swap}\n"
            "table['swap']()\n"
            "sample.f(2)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def test_holdout_b07_getattr_call_with_rebind_refused(self):
        self._holdout_audit(
            "import sys\n"
            "import sample\n"
            "import other\n"
            "def swap():\n"
            "    global sample\n"
            "    sample = other\n"
            "getattr(sys.modules[__name__], 'swap')()\n"
            "sample.f(2)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def test_holdout_b08_stored_function_with_rebind_refused(self):
        actions = [
            "callbacks = [swap]\nfor callback in callbacks:\n    callback()\n",
            "callbacks = {swap}\nfor callback in callbacks:\n    callback()\n",
            "table = {'swap': swap}\ntable['swap']()\n",
            "ns = types.SimpleNamespace(run=swap)\nns.run()\n",
        ]
        for action in actions:
            caller = ("import types\n"
                      "import sample\n"
                      "import other\n"
                      "def swap():\n"
                      "    global sample\n"
                      "    sample = other\n"
                      + action +
                      "sample.f(2)\n")
            self._holdout_audit(caller, "unsupported_source",
                                "module name may be rebound through an indirect call")

    def test_holdout_b09_function_argument_with_rebind_refused(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "def swap():\n"
            "    global sample\n"
            "    sample = other\n"
            "def invoke(callback):\n"
            "    callback()\n"
            "invoke(swap)\n"
            "sample.f(2)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def test_holdout_b10_importlib_attribute_call_with_rebind_refused(self):
        callers = [
            ("import importlib\n"
             "import sample\n"
             "import other\n"
             "def swap():\n"
             "    global sample\n"
             "    sample = other\n"
             "helper = importlib.import_module('helper')\n"
             "helper.swap()\n"
             "sample.f(2)\n"),
            ("import importlib\n"
             "import sample\n"
             "import other\n"
             "def swap():\n"
             "    global sample\n"
             "    sample = other\n"
             "importlib.import_module('helper').swap()\n"
             "sample.f(2)\n"),
        ]
        for caller in callers:
            self._holdout_audit(caller, "unsupported_source",
                                "module name may be rebound through an indirect call")

    def test_indirect_calls_without_rebinding_stay_checked(self):
        callers = [
            ("import sample\n"
             "def helper():\n"
             "    pass\n"
             "table = {'run': helper}\n"
             "table['run']()\n"
             "sample.f(1, 2, flag=True)\n"),
            ("import sample\n"
             "getattr(object(), 'run')()\n"
             "sample.f(1, 2, flag=True)\n"),
            ("import sample\n"
             "def helper():\n"
             "    pass\n"
             "callbacks = [helper]\n"
             "for callback in callbacks:\n"
             "    callback()\n"
             "sample.f(1, 2, flag=True)\n"),
            ("import sample\n"
             "def helper():\n"
             "    pass\n"
             "def invoke(callback):\n"
             "    callback()\n"
             "invoke(helper)\n"
             "sample.f(1, 2, flag=True)\n"),
            ("import importlib\n"
             "import sample\n"
             "helper = importlib.import_module('helper')\n"
             "helper.run()\n"
             "sample.f(1, 2, flag=True)\n"),
        ]
        for caller in callers:
            result = self._holdout_audit(caller, "checked", matched_calls=1)
            self.assertEqual(result["calls"][0]["status"], "binding_matches_declaration", caller)

    def test_indirect_call_with_unrelated_rebind_stays_checked(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "def swap():\n"
            "    global other\n"
            "    other = 1\n"
            "table = {'swap': swap}\n"
            "table['swap']()\n"
            "sample.f(1, 2, flag=True)\n",
            "checked", matched_calls=1)

    def test_indirect_subscript_alias_rebind_refused(self):
        self._holdout_audit(
            "import sample as s\n"
            "import other\n"
            "def swap():\n"
            "    global s\n"
            "    s = other\n"
            "table = {'swap': swap}\n"
            "table['swap']()\n"
            "s.f(2)\n",
            "unsupported_source",
            "module alias may be rebound through an indirect call")

    def test_holdout_R10_decorator_rebind_refused(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "def rebinder(fn):\n"
            "    global sample\n"
            "    sample = other\n"
            "    return fn\n"
            "@rebinder\n"
            "def work():\n"
            "    return 1\n"
            "sample.f(10)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def test_holdout_O03_class_attribute_with_indirect_call_checked(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "class Holder:\n"
            "    sample = other\n"
            "handlers = {'go': lambda: 1}\n"
            "handlers['go']()\n"
            "sample.f(3)\n",
            "checked", matched_calls=1)

    def test_holdout_O05_class_method_with_simplenamespace_call_checked(self):
        self._holdout_audit(
            "import types\n"
            "import sample\n"
            "import other\n"
            "class Holder:\n"
            "    def sample(self):\n"
            "        return other\n"
            "handlers = types.SimpleNamespace(go=lambda: 1)\n"
            "handlers.go()\n"
            "sample.f(3)\n",
            "checked", matched_calls=1)

    def test_holdout_N05_exec_assignment_with_subscript_call_refused(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "exec(\"sample = other\")\n"
            "handlers = {'go': lambda: 1}\n"
            "handlers['go']()\n"
            "sample.f(7)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def test_holdout_N07_class_attribute_call_refused(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "def swap():\n"
            "    global sample\n"
            "    sample = other\n"
            "class Box:\n"
            "    action = swap\n"
            "Box.action()\n"
            "sample.f(7)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def _check_indirect_shape(self, refused_action, clean_action):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "def swap():\n"
            "    global sample\n"
            "    sample = other\n"
            + refused_action +
            "sample.f(7)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")
        self._holdout_audit(
            "import sample\n"
            "def helper():\n"
            "    pass\n"
            + clean_action +
            "sample.f(1, 2, flag=True)\n",
            "checked", matched_calls=1)

    def test_indirect_shape_tuple_stored_function(self):
        self._check_indirect_shape(
            "handlers = (swap,)\nfor callback in handlers:\n    callback()\n",
            "handlers = (helper,)\nfor callback in handlers:\n    callback()\n")

    def test_indirect_shape_frozenset_stored_function(self):
        self._check_indirect_shape(
            "handlers = frozenset([swap])\nfor callback in handlers:\n    callback()\n",
            "handlers = frozenset([helper])\nfor callback in handlers:\n    callback()\n")

    def test_indirect_shape_generator_stored_function(self):
        self._check_indirect_shape(
            "handlers = (swap for _ in range(1))\nfor callback in handlers:\n    callback()\n",
            "handlers = (helper for _ in range(1))\nfor callback in handlers:\n    callback()\n")

    def test_indirect_shape_exec_call(self):
        self._check_indirect_shape("exec('x = 1')\n", "exec('x = 1')\n")

    def test_indirect_shape_eval_call(self):
        self._check_indirect_shape("eval('1 + 1')\n", "eval('1 + 1')\n")

    def test_indirect_shape_compile_call(self):
        self._check_indirect_shape("compile('x = 1', '<x>', 'exec')\n",
                                   "compile('x = 1', '<x>', 'exec')\n")

    def test_indirect_shape_setattr_call(self):
        self._check_indirect_shape("setattr(object(), 'x', 1)\n",
                                   "setattr(object(), 'x', 1)\n")

    def test_indirect_shape_globals_call(self):
        self._check_indirect_shape("globals()\n", "globals()\n")

    def test_indirect_shape_locals_call(self):
        self._check_indirect_shape("locals()\n", "locals()\n")

    def test_indirect_shape_attribute_on_file_object(self):
        self._check_indirect_shape(
            "class Box:\n    action = swap\nbox = Box()\nbox.action()\n",
            "class Box:\n    action = helper\nbox = Box()\nbox.action()\n")

    def test_indirect_shape_decorator_factory_call(self):
        factory = (
            "def factory(tag):\n"
            "    def decorate(fn):\n"
            "        return fn\n"
            "    return decorate\n"
            "@factory('x')\n"
            "def work():\n"
            "    return 1\n")
        self._check_indirect_shape(factory, factory)

    def test_rebind_eval_can_assign_name_refused(self):
        self._holdout_audit(
            "import sample\n"
            "import other\n"
            "eval(\"globals().__setitem__('sample', other)\")\n"
            "sample.f(7)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def test_rebind_dynamic_exec_can_assign_name_refused(self):
        self._holdout_audit(
            "import sample\n"
            "exec(code)\n"
            "sample.f(7)\n",
            "unsupported_source",
            "module name may be rebound through an indirect call")

    def test_internal_helpers_stay_private_for_discovery(self):
        import ast
        import selfdev_finder101
        root = Path(__file__).resolve().parent.parent
        identifiers = selfdev_finder101._test_identifiers(root)
        tree = ast.parse((Path(__file__).resolve().parent / "acorn.py").read_text(encoding="utf-8"))
        public_untested = {
            node.name for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not node.name.startswith("_") and node.name != "main"
            and node.name not in identifiers
        }
        self.assertEqual(public_untested, {
            "bind_signature", "declaration", "has_wildcard_import",
            "identifier", "imported_functions", "module_aliases",
            "name_shadowed", "title", "verified_signature"})

    def test_public_import_helpers_preserved(self):
        import ast
        imported = getattr(acorn, "imported_functions")
        wildcard = getattr(acorn, "has_wildcard_import")
        tree = ast.parse("from sample import f as g\nfrom sample import *\n")
        self.assertEqual(imported(tree, "sample"), ({"g": "f"}, {}))
        self.assertTrue(wildcard(tree, "sample"))
        self.assertFalse(wildcard(ast.parse("from sample import f\n"), "sample"))

if __name__ == "__main__":
    unittest.main()
