import contextlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch as mock_patch
import project_patch71 as patchmod
import self_develop96 as d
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

class PromotionReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"source";self.source.mkdir()
        (self.source/"hardware.py").write_text("def value():\n    return 1\n")
        d.git(self.source,"init")
        d.git(self.source,"add","hardware.py")
        d.git(self.source,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")
        self.old=d.oid(self.source)
        self.state=self.root/"state";self.state.mkdir()
        self.base=self.state/"experimental-repo";d.make_clone(self.source,self.base)
        self.ident="a"*32
        self.folder=self.state/"runs"/self.ident;self.folder.mkdir(parents=True)
        self.work=self.root/"work";d.make_clone(self.base,self.work)
        (self.work/"hardware.py").write_text("def value():\n    return 2\n")
        before=b"def value():\n    return 1\n"
        after=b"def value():\n    return 2\n"
        self.patch=patchmod.diff_for("hardware.py",before,after).encode()
        self.report=dict(id=self.ident,baseline=self.old,rollback_commit=self.old,
                         component="hardware.py",status="verified_candidate")
    def unchanged(self):
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"hardware.py").read_text(),"def value():\n    return 1\n")
        self.assertTrue(d.promotion_clean(self.base))
        self.assertFalse(patchmod.recovery_status(self.base)["recovery_needed"])
        self.assertFalse((self.state/"pending-promotion.json").exists())
    def test_apply_refuses_missing_or_stale_receipt(self):
        with self.assertRaisesRegex(ValueError,"review receipt missing"):
            e.promote(self.base,self.work,self.state,self.folder,self.report,self.patch,
                      receipt_path=self.folder/"missing-receipt.json")
        self.unchanged()
        receipt=e.prepare_promotion(self.base,self.work,self.state,self.folder,self.report,self.patch)
        self.assertEqual(d.oid(self.base),self.old)
        self.assertTrue(receipt.is_file())
        before=(self.base/"hardware.py").read_bytes();after=b"def value():\n    return 9\n"
        text=patchmod.diff_for("hardware.py",before,after)
        alt=dict(format="seth-patch-bundle-v1",scope=patchmod.SCOPE,
                 revisions={"hardware.py":patchmod.sha(before)},
                 files=[dict(path="hardware.py",base_sha256=patchmod.sha(before),
                             candidate_sha256=patchmod.sha(after),edits=1,evidence=[],
                             affected_files=["hardware.py"])],
                 skipped=[],patch=text,patch_sha256=patchmod.sha(text.encode()),
                 live_edits=0,project_tests_executed=0)
        bundle_path=self.folder/"review-bundle.json"
        bundle_path.write_text(json.dumps(alt))
        self.report["promotion_review"]["bundle_sha256"]=d.digest(bundle_path.read_bytes())
        with self.assertRaisesRegex(ValueError,"stale receipt patch digest"):
            e.promote(self.base,self.work,self.state,self.folder,self.report,self.patch,
                      receipt_path=receipt)
        self.unchanged()
    def test_apply_valid_receipt_then_rollback(self):
        receipt=e.prepare_promotion(self.base,self.work,self.state,self.folder,self.report,self.patch)
        result=e.promote(self.base,self.work,self.state,self.folder,self.report,self.patch,
                         receipt_path=receipt)
        self.assertEqual(result["status"],"applied")
        new=self.report["candidate_commit"]
        self.assertEqual(d.oid(self.base),new)
        self.assertEqual((self.base/"hardware.py").read_text(),"def value():\n    return 2\n")
        self.assertTrue(d.promotion_clean(self.base))
        self.assertTrue((self.state/"pending-promotion.json").exists())
        (self.state/"pending-promotion.json").unlink()
        d.atomic(self.folder/"report.json",self.report)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(d.rollback(self.base,self.state,self.ident),0)
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"hardware.py").read_text(),"def value():\n    return 1\n")
        self.assertTrue(d.promotion_clean(self.base))
        self.assertEqual(d.previous(self.state/"waypoints.sqlite")["status"],"experimental_rollback")
    def test_strict_signed_full_loop_apply_journal_and_rollback(self):
        import selfdev_supervisor97 as supervisor
        key=self.root/"strict.key";key.write_bytes(b"naroth-e2e-test-key");key.chmod(0o600)
        patchmod.policy_path(self.base).write_text(json.dumps({"format":patchmod.POLICY_FORMAT,
                                                               "require_signed":True}))
        receipt=e.prepare_promotion(self.base,self.work,self.state,self.folder,self.report,
                                    self.patch,key_path=key)
        bundle=json.loads((self.folder/"review-bundle.json").read_text())
        summary=patchmod.review_summary(self.base,bundle,receipt,key_path=key,require_signed=True)
        self.assertTrue(summary["apply_allowed"]);self.assertTrue(summary["rollback_allowed"])
        self.assertEqual(summary["receipt"]["signing_policy"],"required")
        self.assertEqual(summary["receipt"]["policy_source"],"config")
        self.assertEqual(summary["receipt"]["signature_status"],"valid")
        seen=[];real=patchmod._replace_file
        def observed(path,data):
            seen.append(patchmod.journal_status(self.base)["status"])
            return real(path,data)
        with mock_patch.object(patchmod,"_replace_file",side_effect=observed):
            result=e.promote(self.base,self.work,self.state,self.folder,self.report,self.patch,
                             receipt_path=receipt,key_path=key,require_signed=True)
        self.assertEqual(result["status"],"applied")
        self.assertTrue(seen and all(s=="pending" for s in seen))
        self.assertEqual(patchmod.journal_status(self.base)["status"],"clean")
        self.assertEqual(d.oid(self.base),self.report["candidate_commit"])
        self.assertEqual((self.base/"hardware.py").read_text(),"def value():\n    return 2\n")
        self.assertIsNone(supervisor.verify_promotion_review(self.state,self.report,key_path=key))
        (self.state/"pending-promotion.json").unlink(missing_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(d.rollback(self.base,self.state,self.ident,key_path=key,
                                        require_signed=True),0)
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"hardware.py").read_text(),"def value():\n    return 1\n")
        self.assertTrue(d.promotion_clean(self.base))
        self.assertEqual(patchmod.journal_status(self.base)["status"],"clean")
        self.assertEqual(d.previous(self.state/"waypoints.sqlite")["status"],"experimental_rollback")
    def test_pending_journal_requires_recovery_before_apply(self):
        class Crash(BaseException):
            pass
        receipt=e.prepare_promotion(self.base,self.work,self.state,self.folder,self.report,self.patch)
        bundle=json.loads((self.folder/"review-bundle.json").read_text())
        real=patchmod._replace_file
        def crash(path,data):
            raise Crash("crash")
        with mock_patch.object(patchmod,"_replace_file",side_effect=crash):
            with self.assertRaises(Crash):
                patchmod.apply_receipt_transaction(self.base,bundle,receipt)
        self.assertTrue(patchmod.recovery_status(self.base)["recovery_needed"])
        with self.assertRaisesRegex(ValueError,"recovery needed before apply or rollback: pending transaction journal"):
            e.promote(self.base,self.work,self.state,self.folder,self.report,self.patch,
                      receipt_path=receipt)
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"hardware.py").read_text(),"def value():\n    return 1\n")
        self.assertTrue(patchmod.recovery_status(self.base)["recovery_needed"])
        recovered=patchmod.recover_transaction(self.base)
        self.assertEqual(recovered["status"],"recovered")
        self.assertFalse(patchmod.recovery_status(self.base)["recovery_needed"])
        self.assertTrue(d.promotion_clean(self.base))
        result=e.promote(self.base,self.work,self.state,self.folder,self.report,self.patch,
                         receipt_path=receipt)
        self.assertEqual(result["status"],"applied")
        self.assertEqual(d.oid(self.base),self.report["candidate_commit"])
        self.assertEqual((self.base/"hardware.py").read_text(),"def value():\n    return 2\n")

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
