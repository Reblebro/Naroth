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

    def test_candidates_mutation_apply_real_patch(self):
        import shutil
        import self_develop96 as d
        source_root=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";src=root/"naroth";src.mkdir(parents=True)
            (src/"native.py").write_text("# layout marker\n")
            for name in p.VIEW:
                shutil.copyfile(source_root/name,src/name)
            d.git(root,"init");d.git(root,"add",".")
            d.git(root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","fixture")
            probe=p.BY_ID["python-traceback"];old=(src/"project_logs.py").read_text()
            folder=Path(tmp)/"folder";folder.mkdir()
            options=list(e.candidates(root,probe,"unused-image",folder,"mutation",None,None,None))
            self.assertGreaterEqual(len(options),1)
            self.assertLessEqual(len(options),e.MAX_CANDIDATES)
            strategy,patch=options[0]
            self.assertIsInstance(strategy,str)
            self.assertTrue(patch.startswith(b"--- "))
            self.assertIn(b"naroth/project_logs.py",patch)
            e.apply(root,probe,patch)
            self.assertNotEqual((src/"project_logs.py").read_text(),old)
            d.git(root,"checkout","--","naroth/project_logs.py")
            self.assertTrue(d.clean(root))

    def test_promote_commits_verifies_and_writes_review_handoff(self):
        import json
        import shutil
        import self_develop96 as d
        source_root=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";src=root/"naroth";src.mkdir(parents=True)
            (src/"native.py").write_text("# layout marker\n")
            shutil.copyfile(source_root/"hardware.py",src/"hardware.py")
            d.git(root,"init");d.git(root,"add",".")
            d.git(root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","fixture")
            base=root;work=Path(tmp)/"work";d.make_clone(base,work)
            state=Path(tmp)/"state";folder=Path(tmp)/"folder";state.mkdir();folder.mkdir()
            probe=p.BY_ID["meminfo-unit-integrity"]
            newtext=(src/"hardware.py").read_text()+"# promoted candidate\n"
            patch=e.patch_for(base,probe,newtext)
            e.apply(work,probe,patch)
            baseline=d.oid(base)
            report={"id":"experiment-1","component":"hardware.py","baseline":baseline}
            e.promote(base,work,state,folder,report,patch)
            candidate=report["candidate_commit"]
            self.assertEqual(report["status"],"verified_candidate")
            self.assertTrue(report["experimental_baseline_advanced"])
            self.assertEqual(report["rollback_commit"],baseline)
            self.assertNotEqual(candidate,baseline)
            self.assertEqual(d.oid(base),candidate)
            self.assertTrue(d.clean(base))
            self.assertEqual(report["candidate_tree"],d.git(base,"rev-parse","HEAD^{tree}"))
            self.assertEqual((folder/"changes.patch").read_bytes(),patch)
            self.assertTrue((folder/"candidate.bundle").is_file())
            pending=json.loads((state/"pending-promotion.json").read_text())
            self.assertEqual(pending,{"id":"experiment-1","baseline":baseline,"candidate":candidate})
            review=json.loads((folder/"integration-review.json").read_text())
            self.assertEqual(review["format"],"seth-integration-review-v1")
            self.assertEqual(review["base"],baseline)
            self.assertEqual(review["candidate"],candidate)
            self.assertFalse(review["authorized"])
            self.assertFalse(review["installed"])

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
            (root/"native.py").write_text("# ambiguous\n")
            with self.assertRaises(ValueError):
                d.source_dir(root)

    def test_resume_rejects_wrong_active_baseline(self):
        import self_develop96 as d
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/"repo"; base.mkdir()
            d.git(base,"init")
            (base/"a.txt").write_text("x\n")
            d.git(base,"add","a.txt")
            d.git(base,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","init")
            state=Path(tmp)/"state"; state.mkdir()
            d.atomic(state/"active.json",{"id":"a"*32,"baseline":"b"*40})
            with self.assertRaises(ValueError):
                e.resume(base,state)
    def test_history_returns_newest_records(self):
        import self_develop96 as d
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"waypoints.sqlite"
            self.assertEqual(e.history(db),[])
            d.archive(db,{"id":"first","status":"rejected"})
            d.archive(db,{"id":"second","status":"verified_candidate"})
            self.assertEqual([r["id"] for r in e.history(db)],["second","first"])
    def test_publish_status_redacts_report_fields(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)
            report={"status":"error","target":"meminfo","backend":"mutation","baseline":"a"*40,
                    "next_baseline":"b"*40,"candidate_commit":"c"*40,"previous_candidate":"d"*40,
                    "waypoint_checkpoint":7,"error":"/private/path","prompt":"secret"}
            e.publish_status(state,report,"completed")
            raw=(state/"observation.json").read_text();data=json.loads(raw)
            self.assertEqual(data["format"],"seth-development-observation-v2")
            self.assertEqual(data["policy"],e.VERSION)
            self.assertEqual(data["phase"],"completed")
            self.assertEqual(data["status"],"error")
            self.assertEqual(data["experimental_head"],"b"*40)
            self.assertEqual(data["last_verified_candidate"],"c"*40)
            self.assertEqual(data["waypoint_checkpoint"],7)
            self.assertFalse(data["active"]);self.assertFalse(data["production_activated"])
            self.assertIsInstance(data["observed_at"],int)
            self.assertNotIn("secret",raw);self.assertNotIn("/private",raw)
    def test_scoped_agent_tool_scope(self):
        import self_develop96 as d
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";src=root/"naroth";src.mkdir(parents=True)
            (src/"native.py").write_text("# layout marker\n")
            (src/"hardware.py").write_text("value = 1\n")
            (src/"project_logs.py").write_text("value = 2\n")
            (root/"README.md").write_text("private\n")
            d.git(root,"init");d.git(root,"add",".")
            d.git(root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","fixture")
            probe=p.BY_ID["meminfo-unit-integrity"]
            ws=e.ScopedAgent(root,probe,"sha256:"+"0"*64)
            self.assertEqual(ws.files(),["hardware.py","project_logs.py"])
            r=ws.dispatch({"tool":"read","path":"hardware.py"})
            self.assertEqual(r["path"],"hardware.py")
            self.assertIn("1: value = 1",r["text"])
            self.assertEqual(r["sha256"],e.code.sha(b"value = 1\n"))
            for action,message in [
                ({"tool":"read","path":"native.py"},"read scope"),
                ({"tool":"read","path":"README.md"},"read scope"),
                ({"tool":"replace","path":"project_logs.py","old":"2","new":"3"},"edit scope"),
                ({"tool":"create","path":"new.py","content":"x"},"no new files"),
                ({"tool":"test","index":2},"test scope"),
                ({"tool":"test","index":True},"test scope"),
            ]:
                with self.subTest(action=action),self.assertRaisesRegex(ValueError,message):
                    ws.dispatch(action)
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
