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
    def test_host_comparison_refuses_marker_only_and_truncation(self):
        rows=[("project_logs","classify",["","ValueError: x",""],"exception")]
        import json
        def transport(observed):
            receipt=dict(suite="regression",tests=2,passed=True,observed=observed)
            return dict(status="passed",receipt=receipt,output="SETH_CHECKS "+json.dumps(receipt)+"\n")
        self.assertEqual(e.verify_observations(transport(["exception"]),rows)["status"],"passed")
        self.assertEqual(e.verify_observations(transport([None]),rows)["status"],"failed")
        self.assertEqual(e.verify_observations(transport([]),rows)["status"],"unavailable")
        r=transport(["exception"]);r["output"]+="forged"
        self.assertEqual(e.verify_observations(r,rows)["status"],"unavailable")
        r=transport(["exception"]);r["output"]=r["output"][:-5]
        self.assertEqual(e.verify_observations(r,rows)["status"],"unavailable")
        for receipt in (dict(suite="other",tests=2,passed=True,observed=["exception"]),
                        dict(suite="regression",tests=1,passed=True,observed=["exception"]),
                        dict(suite="regression",tests=2,passed=False,observed=["exception"])):
            bad=dict(status="passed",receipt=receipt,output="SETH_CHECKS "+json.dumps(receipt)+"\n")
            self.assertEqual(e.verify_observations(bad,rows)["status"],"unavailable")
    def test_compare_rejects_missing_or_dropped_evidence(self):
        def ob(a,b):return {"regression":{"status":"passed"},"public":{"a":{"status":a},"b":{"status":b}},"heldout":{"a":{"status":a},"b":{"status":b}}}
        before=ob("failed","failed")
        after={**ob("passed","failed"),"public":{"a":{"status":"passed"}},"heldout":{"a":{"status":"passed"}}}
        self.assertEqual(e.compare(before,after,"a"),"infrastructure_unavailable")
        before_pass=ob("failed","passed");dropped=ob("passed","passed");del dropped["public"]["b"];del dropped["heldout"]["b"]
        self.assertEqual(e.compare(before_pass,dropped,"a"),"infrastructure_unavailable")
        missing=ob("failed","passed");del missing["regression"]
        self.assertEqual(e.compare(before_pass,missing,"a"),"infrastructure_unavailable")
        after=ob("passed","passed")
        missing_target=dict(after);missing_target["public"]={"b":{"status":"passed"}}
        self.assertEqual(e.compare(before_pass,missing_target,"a"),"infrastructure_unavailable")
        with_source=dict(before_pass,source={})
        self.assertEqual(e.compare(with_source,after,"a"),"verified_candidate")
    def test_generated_discovery_disjoint(self):
        probe=p.BY_ID["python-builtins-errors"]
        a={row[2][1].split(":")[0] for row in probe.public if row[-1]=="exception"}
        b={row[2][1].split(":")[0] for row in probe.hidden if row[-1]=="exception"}
        self.assertGreater(len(a),3);self.assertGreater(len(b),3);self.assertFalse(a&b)
    def test_resource_contract_and_proposal(self):
        probe=p.BY_ID["meminfo-unit-integrity"]
        self.assertEqual(probe.path,"hardware.py")
        self.assertTrue(any(row[-1]=={} for row in probe.public))
        src="def memory_values(text):\n    fields=text.split()\n    if len(fields)>=2: return {fields[0]:int(fields[1])*1024}\n    return {}\n"
        self.assertEqual(len(list(e.mutations(src,probe))),4)
        self.assertTrue(e.valid_observation({"MemTotal":1024}))
        self.assertFalse(e.valid_observation({"MemTotal":True}))
        self.assertFalse(e.valid_observation({"MemTotal":-1}))
    def test_no_controller_edit(self):
        self.assertFalse({"self_evolve97.py","selfdev_policy97.py","release_updater.py","seth_code91.py"}&p.EDITABLE)
        import types
        import self_develop96 as d
        self.assertIn("report_bridge.py",p.VIEW)
        self.assertNotIn("report_bridge.py",p.EDITABLE)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";root.mkdir()
            (root/"report_bridge.py").write_text("value = 1\n")
            d.git(root,"init");d.git(root,"add",".")
            d.git(root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","fixture")
            probe=types.SimpleNamespace(path="report_bridge.py")
            patch=e.patch_for(root,probe,"value = 2\n")
            with self.assertRaisesRegex(ValueError,"scope violation"):
                e.apply(root,probe,patch)
            self.assertEqual(d.git(root,"diff","--name-only","HEAD","--"),"report_bridge.py")
            d.git(root,"reset","--hard","HEAD")
    def test_worker_process_does_not_inherit_environment(self):
        import os,subprocess
        from unittest.mock import patch
        probe=p.BY_ID["meminfo-unit-integrity"]
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"run";folder.mkdir()
            with patch.dict(os.environ,{"GH_TOKEN":"secret","SETH_IOS_TOKEN":"secret"}), \
                 patch.object(e,"source_file",return_value=(b"","text\n")), \
                 patch.object(e.d,"make_clone"), \
                 patch.object(e.subprocess,"run",return_value=subprocess.CompletedProcess([],1)) as run:
                self.assertEqual(list(e.candidates(Path(tmp)/"repo",probe,"sha256:"+"a"*64,folder,"ollama","model",1,1)),[])
                run.assert_called_once()
                env=run.call_args.kwargs.get("env")
                self.assertIsNotNone(env)
                self.assertNotIn("GH_TOKEN",env)
                self.assertNotIn("SETH_IOS_TOKEN",env)
                self.assertIn("PATH",env)

class CompactLayoutTests(unittest.TestCase):
    def test_source_dir_and_patch_path(self):
        import self_develop96 as d
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/"naroth"; src.mkdir()
            (src/"native.py").write_text("# layout marker\n")
            self.assertEqual(d.source_dir(root),src)
            self.assertEqual(d.repo_path(root,"hardware.py"),"naroth/hardware.py")
            self.assertEqual(d.repo_path(src,"hardware.py"),"hardware.py")
            with self.assertRaises(ValueError):
                d.repo_path(root,"../hardware.py")
            for bad in ("",".","..","..\\hardware.py","a/b"):
                with self.assertRaises(ValueError):
                    d.repo_path(root,bad)
            (root/"native.py").write_text("# ambiguous\n")
            with self.assertRaises(ValueError):
                d.source_dir(root)

    def test_real_compact_patch_and_scope(self):
        import self_develop96 as d
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/"naroth"; src.mkdir()
            (src/"native.py").write_text("# layout marker\n")
            (src/"hardware.py").write_text("value = 1\n")
            (root/"README.md").write_text("protected\n")
            d.git(root,"init")
            d.git(root,"add",".")
            d.git(root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","fixture")
            probe=p.BY_ID["meminfo-unit-integrity"]
            patch=e.patch_for(root,probe,"value = 2\n")
            self.assertIn(b"a/naroth/hardware.py",patch)
            e.apply(root,probe,patch)
            self.assertEqual((src/"hardware.py").read_text(),"value = 2\n")
            self.assertEqual(d.git(root,"diff","--name-only","HEAD","--"),"naroth/hardware.py")
            d.git(root,"reset","--hard","HEAD")
            ws=e.ScopedAgent(root,probe,"unused")
            self.assertIn("hardware.py",ws.files())
            self.assertNotIn("README.md",ws.files())
            self.assertEqual(e.source_file(root,"hardware.py")[1],"value = 1\n")

if __name__=="__main__":unittest.main()
