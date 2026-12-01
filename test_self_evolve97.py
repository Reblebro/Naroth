import tempfile,unittest
from pathlib import Path
import self_evolve97 as e
import selfdev_policy97 as p
class EvolutionTests(unittest.TestCase):
    def test_mutation_regex(self):
        src="import re\nEXCEPTION = re.compile(r'\\b(?:test:|failure)\\b')\n"
        options=list(e.mutations(src,p.BY_ID["python-traceback"]))
        self.assertGreaterEqual(len(options),3)
        self.assertTrue(any("(?!\\\\w)" in s for _,s in options))
    def test_missing_regex_boundary(self):
        src="import re\nPANIC = re.compile(r'panic[:!]')\n"
        opts=list(e.mutations(src,p.BY_ID["panic-punctuation"]))
        self.assertGreaterEqual(len(opts),3)
        self.assertTrue(all(s!=src for _,s in opts))
    def test_mutation_membership(self):
        src="def classify(message,kind):\n    s=message.lower()\n    if 'cannot open include file' in s: return 'missing_file'\n"
        opts=list(e.mutations(src,p.BY_ID["compiler-source-file"]))
        self.assertTrue(any("cannot open source file" in s and "cannot open include file" in s for _,s in opts))
    def test_priority_and_backoff(self):
        o={"public":{},"heldout":{},"source":{}}
        for probe in p.PROBES:
            r=dict(status="failed",cases_sha256="x",output="failure")
            o["public"][probe.id]=r;o["heldout"][probe.id]=r;o["source"][probe.path]="hash"
        q=e.discover(o,[])
        self.assertEqual(q[0]["id"],"python-traceback")
        records=[dict(target=q[0]["id"],source_sha256="hash",status="rejected")]*2
        q=e.discover(o,records)
        self.assertFalse(next(r for r in q if r["id"]=="python-traceback")["eligible"])
        self.assertEqual(next(r for r in q if r["eligible"])["id"],"compiler-source-file")
    def test_compare_preserves_preexisting_passes(self):
        def ob(a,b):return {"regression":{"status":"passed"},"public":{"a":{"status":a},"b":{"status":b}},"heldout":{"a":{"status":a},"b":{"status":b}}}
        self.assertEqual(e.compare(ob("failed","passed"),ob("passed","passed"),"a"),"verified_candidate")
        self.assertEqual(e.compare(ob("failed","passed"),ob("passed","failed"),"a"),"regression")
        self.assertEqual(e.compare(ob("failed","passed"),ob("timeout","passed"),"a"),"infrastructure_unavailable")
    def test_no_controller_edit(self):
        self.assertFalse({"self_evolve97.py","selfdev_policy97.py","release_updater.py","seth_code91.py"}&p.EDITABLE)
if __name__=="__main__":unittest.main()
