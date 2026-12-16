import contextlib,io,json,shutil,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch as mock_patch
import project_patch71 as patchmod
import self_develop96 as d
import selfdev_evidence97 as evidence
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

class ContainerCycleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"source";self.source.mkdir()
        for name in p.VIEW:shutil.copyfile(e.ROOT/name,self.source/name)
        d.git(self.source,"init");d.git(self.source,"add","--",*p.VIEW)
        d.git(self.source,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")
        self.old=d.oid(self.source)
        self.state=self.root/"state";self.state.mkdir()
        self.base=self.state/"experimental-repo";d.make_clone(self.source,self.base)
        self.image="sha256:"+"b"*64
        self.key=self.root/"cycle.key";self.key.write_bytes(b"naroth-cycle-test-key");self.key.chmod(0o600)
        self.target=p.BY_ID["compiler-source-file"]
        self.baseline=(self.source/"build_report.py").read_bytes()
        self.expected={}
        for probe in p.PROBES:
            for row in probe.public+probe.hidden:
                self.expected[(row[0],row[1],json.dumps(row[2],sort_keys=True))]=row[-1]
    def mount_root(self,cmd,target):
        for i,arg in enumerate(cmd):
            if arg=="--mount":
                spec=cmd[i+1]
                if "target="+target in spec:
                    for part in spec.split(","):
                        if part.startswith("source="):return Path(part[7:])
        raise AssertionError("mount missing")
    def fake_runner(self,candidate_passes=True,container_error=None,container_rc=0):
        def run(cmd,*args,**kwargs):
            if cmd[:2]==["docker","rm"]:return subprocess.CompletedProcess(cmd,0)
            if cmd[:2]==["docker","image"]:
                return subprocess.CompletedProcess(cmd,0,stdout=self.image+"\n",stderr="")
            if cmd[:2]!=["docker","run"]:raise AssertionError(cmd)
            if container_error is not None:raise container_error
            checks=self.mount_root(cmd,"/checks");root=self.mount_root(cmd,"/work")
            out=kwargs.get("stdout")
            if container_rc:
                if hasattr(out,"write"):out.write(b"container failed\n");out.flush()
                return subprocess.CompletedProcess(cmd,container_rc)
            config=json.loads((checks/"cases.json").read_text())
            if config.get("regression"):
                line=dict(suite="regression",tests=2,passed=True)
            else:
                fixed=(root/self.target.path).read_bytes()!=self.baseline
                observed=[]
                for module,fn,args in config["requests"]:
                    expected=self.expected[(module,fn,json.dumps(args,sort_keys=True))]
                    if module=="build_report" and not (fixed and candidate_passes):
                        observed.append("wrong")
                    else:
                        observed.append(expected)
                line=dict(suite="regression",tests=2,passed=True,observed=observed)
            if hasattr(out,"write"):
                out.write(b"SETH_CHECKS "+json.dumps(line).encode()+b"\n");out.flush()
            return subprocess.CompletedProcess(cmd,0)
        return run
    def run_cycle(self,strict=False,local_runner=False,key_path=None):
        if strict:
            patchmod.policy_path(self.base).write_text(json.dumps({"format":patchmod.POLICY_FORMAT,
                                                                    "require_signed":True}))
        signing_key=self.key if key_path is None else key_path
        return e.cycle(self.base,self.state,self.image,"mutation",None,30,1,0,time.monotonic()+120,
                       key_path=signing_key if strict else None,require_signed=strict,local_runner=local_runner)
    def test_candidate_discovery_moves_to_review_gate(self):
        import selfdev_supervisor97 as supervisor
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        self.assertEqual(report["status"],"verified_candidate")
        self.assertEqual(d.oid(self.base),report["candidate_commit"])
        self.assertNotEqual(d.oid(self.base),self.old)
        self.assertNotEqual((self.base/"build_report.py").read_bytes(),self.baseline)
        folder=self.state/"runs"/report["id"]
        self.assertTrue((folder/"review-bundle.json").is_file())
        self.assertTrue((folder/"review-receipt.json").is_file())
        self.assertIn("promotion_review",report)
        self.assertIsNone(supervisor.verify_promotion_review(self.state,report,key_path=self.key))
        self.assertEqual(d.load(self.state/"observation.json")["phase"],"awaiting_review")
        self.assertFalse((self.state/"pending-promotion.json").exists())
    def test_ed25519_cycle_verifies_with_public_key_only_and_reports_status(self):
        import hashlib,ed25519_98 as ed25519
        priv=self.root/"edcycle.key";seed=b"Q"*32
        ed25519.write_private_key(priv,seed)
        pub=ed25519.public_key_path(priv)
        self.assertFalse(pub.exists())
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True,key_path=priv)
        self.assertTrue(pub.is_file())
        expected=hashlib.sha256(ed25519.public_from_seed(seed)).hexdigest()
        folder=self.state/"runs"/report["id"]
        receipt=json.loads((folder/"review-receipt.json").read_text())
        self.assertEqual(receipt["signature_algorithm"],"ed25519")
        self.assertEqual(receipt["key_id"],expected)
        self.assertEqual(len(receipt["signature"]),128)
        bundle_path=evidence.bundle_path(self.state,report["id"])
        bundle=d.load(bundle_path)
        self.assertEqual(bundle["signature_algorithm"],"ed25519")
        self.assertEqual(bundle["key_id"],expected)
        self.assertEqual(len(bundle["signature"]),128)
        self.assertEqual(report["evidence_bundle"]["signature_algorithm"],"ed25519")
        self.assertEqual(report["evidence_bundle"]["key_id"],expected)
        status=d.load(self.state/"observation.json")
        self.assertEqual(status["signature_algorithm"],"ed25519")
        self.assertEqual(status["key_id"],expected)
        checked=evidence.verify_bundle(bundle_path,public_key_path=pub,require_signed=True)
        self.assertTrue(checked["valid"])
        self.assertEqual(checked["signature_status"],"valid")
        self.assertTrue(checked["keyed"]);self.assertFalse(checked["unkeyed"])
        self.assertEqual(checked["signature_algorithm"],"ed25519")
        self.assertEqual(checked["key_id"],expected)
        review_bundle=json.loads((folder/"review-bundle.json").read_text())
        summary=patchmod.review_summary(self.base,review_bundle,folder/"review-receipt.json",
                                        public_key_path=pub,require_signed=True)
        self.assertTrue(summary["apply_allowed"] or summary["rollback_allowed"])
        self.assertEqual(summary["signature_algorithm"],"ed25519")
        self.assertEqual(summary["key_id"],expected)
        self.assertEqual(summary["receipt"]["signature_algorithm"],"ed25519")
        self.assertEqual(summary["receipt"]["key_id"],expected)
    def rollback_verified_cycle(self,report):
        with contextlib.redirect_stdout(io.StringIO()):
            rc=d.rollback(self.base,self.state,report["id"],key_path=self.key,require_signed=True)
        self.assertEqual(rc,0)
        last=d.load(self.state/"last.json")
        meta=last["evidence_bundle"]
        return self.state/"evidence"/meta["file"],last
    def test_rollback_appends_chained_evidence_record(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        initial_path=evidence.bundle_path(self.state,report["id"])
        initial_bytes=initial_path.read_bytes()
        initial=d.load(initial_path)
        rollback_path,last=self.rollback_verified_cycle(report)
        self.assertTrue(rollback_path.is_file())
        self.assertNotEqual(rollback_path,initial_path)
        self.assertEqual(initial_path.read_bytes(),initial_bytes)
        rollback=d.load(rollback_path)
        self.assertEqual(rollback["record_type"],"rollback")
        self.assertEqual(rollback["session_id"],report["id"])
        self.assertEqual(rollback["session_sequence"],1)
        self.assertNotEqual(rollback["record_id"],report["id"])
        self.assertEqual(rollback["previous_record_id"],report["id"])
        self.assertEqual(rollback["previous_bundle_sha256"],initial["bundle_sha256"])
        self.assertEqual(rollback["session_previous_record_id"],report["id"])
        self.assertEqual(rollback["session_previous_record_sha256"],initial["bundle_sha256"])
        self.assertEqual(rollback["base_commit"],self.old)
        self.assertEqual(rollback["candidate_commit"],report["candidate_commit"])
        self.assertEqual(rollback["status"],"experimental_rollback")
        self.assertTrue(rollback["rollback_result"]["performed"])
        self.assertEqual(rollback["rollback_result"]["status"],"experimental_rollback")
        self.assertEqual(rollback["rollback_result"]["next_baseline"],self.old)
        self.assertEqual(rollback["final_commits"]["head_commit"],self.old)
        self.assertEqual(rollback["final_commits"]["restored_commit"],self.old)
        self.assertEqual(rollback["final_commits"]["base_commit"],self.old)
        self.assertEqual(rollback["final_commits"]["candidate_commit"],report["candidate_commit"])
        self.assertEqual(rollback["bundle_sha256"],evidence.bundle_sha256(rollback))
        self.assertEqual(initial["rollback_result"]["status"],"not_run")
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"build_report.py").read_bytes(),self.baseline)
        self.assertEqual(last["evidence_bundle"]["record_id"],rollback["record_id"])
    def test_rollback_evidence_chain_across_both_records(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        rollback_path,last=self.rollback_verified_cycle(report)
        initial_path=evidence.bundle_path(self.state,report["id"])
        for path,is_head in ((rollback_path,True),(initial_path,False)):
            result=evidence.verify_bundle(path,key_path=self.key,require_signed=True)
            self.assertTrue(result["valid"])
            self.assertEqual(result["signature_status"],"valid")
            self.assertEqual(result["chain_status"],"valid")
            self.assertEqual(result["record_count"],2)
            self.assertEqual([row["record_type"] for row in result["records"]],["session","rollback"])
            self.assertEqual([row["session_sequence"] for row in result["records"]],[0,1])
            self.assertEqual(result["records"][0]["record_id"],report["id"])
            self.assertEqual(result["records"][1]["record_id"],last["evidence_bundle"]["record_id"])
            self.assertEqual(result["final_state"]["record_type"],"rollback")
            self.assertEqual(result["final_state"]["status"],"experimental_rollback")
            self.assertEqual(result["final_state"]["final_commit"],self.old)
            self.assertEqual(result["final_state"]["rollback_result"]["status"],"experimental_rollback")
            self.assertEqual(result["is_head"],is_head)
        rollback=evidence.verify_bundle(rollback_path,key_path=self.key,require_signed=True)
        self.assertEqual(rollback["chain_length"],2)
        self.assertEqual([row["record_type"] for row in rollback["chain"]],["rollback","session"])
        self.assertEqual(rollback["final_state"]["base_commit"],self.old)
        self.assertEqual(rollback["final_state"]["candidate_commit"],report["candidate_commit"])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=evidence.main(["verify","--state",str(self.state),"--record",last["evidence_bundle"]["record_id"],
                              "--review-key",str(self.key)])
        self.assertEqual(rc,0)
        printed=json.loads(out.getvalue().strip().split("EVIDENCE97 ",1)[1])
        self.assertTrue(printed["valid"])
        self.assertEqual(printed["signature_status"],"valid")
        self.assertTrue(printed["keyed"])
        self.assertFalse(printed["unkeyed"])
        self.assertEqual(printed["record_count"],2)
        self.assertEqual(printed["final_state"]["final_commit"],self.old)
    def test_signed_evidence_chain_accepted_with_key(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        rollback_path,last=self.rollback_verified_cycle(report)
        initial_path=evidence.bundle_path(self.state,report["id"])
        initial=d.load(initial_path)
        rollback=d.load(rollback_path)
        for bundle in (initial,rollback):
            self.assertEqual(bundle["signature_algorithm"],"hmac-sha256")
            self.assertRegex(bundle["signature"],r"^[a-f0-9]{64}$")
        result=evidence.verify_bundle(rollback_path,key_path=self.key,require_signed=True)
        self.assertTrue(result["valid"])
        self.assertEqual(result["signature_status"],"valid")
        self.assertTrue(result["keyed"])
        self.assertFalse(result["unkeyed"])
        self.assertIsNone(result["notice"])
        self.assertEqual(result["chain_status"],"valid")
        self.assertEqual(result["signatures_checked"],2)
        earlier=evidence.verify_bundle(initial_path,key_path=self.key,require_signed=True)
        self.assertTrue(earlier["valid"])
        self.assertEqual(earlier["signature_status"],"valid")
        other=self.root/"other.key";other.write_bytes(b"naroth-other-test-key");other.chmod(0o600)
        wrong=evidence.verify_bundle(rollback_path,key_path=other,require_signed=True)
        self.assertFalse(wrong["valid"])
        self.assertEqual(wrong["signature_status"],"mismatch")
        self.assertIn("signature mismatch",wrong["error"])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=evidence.main(["verify","--state",str(self.state),"--record",last["evidence_bundle"]["record_id"],
                              "--review-key",str(self.key)])
        self.assertEqual(rc,0)
        text=out.getvalue()
        printed=json.loads(text.strip().split("EVIDENCE97 ",1)[1])
        self.assertEqual(printed["signature_status"],"valid")
        self.assertTrue(printed["valid"])
        self.assertNotIn(str(self.key),text)
        self.assertNotIn(self.key.read_bytes().hex(),text)
    def test_rewritten_evidence_record_with_recomputed_hashes_detected(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        path=evidence.bundle_path(self.state,report["id"])
        bad=d.load(path)
        bad["status"]="forged"
        bad["bundle_sha256"]=evidence.bundle_sha256(bad)
        d.atomic(path,bad)
        check=evidence.verify_bundle(path)
        self.assertFalse(check["valid"])
        self.assertEqual(check["signature_status"],"key_required")
        result=evidence.verify_bundle(path,key_path=self.key,require_signed=True)
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"],"invalid")
        self.assertEqual(result["bundle_status"],"invalid")
        self.assertEqual(result["signature_status"],"mismatch")
        self.assertTrue(result["keyed"])
        self.assertIn("signature mismatch",result["error"])
    def test_signed_chain_refused_without_key_under_strict_policy(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        path=evidence.bundle_path(self.state,report["id"])
        result=evidence.verify_bundle(path,require_signed=True)
        self.assertFalse(result["valid"])
        self.assertEqual(result["signature_status"],"key_required")
        self.assertIn("signing policy",result["error"])
        self.assertIn("no review key",result["error"])
        automatic=evidence.verify_bundle(path)
        self.assertFalse(automatic["valid"])
        self.assertEqual(automatic["signature_status"],"key_required")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=evidence.main(["verify","--bundle",str(path),"--require-signed"])
        self.assertEqual(rc,2)
        printed=json.loads(out.getvalue().strip().split("EVIDENCE97 ",1)[1])
        self.assertFalse(printed["valid"])
        self.assertEqual(printed["signature_status"],"key_required")
        import selfdev_supervisor97 as supervisor
        reason=supervisor.verify_evidence_chain(self.state,report,key_path=None)
        self.assertTrue(reason.startswith("evidence chain signature verification refused:"))
        self.assertIn("no review key",reason)
    def test_unsigned_chain_works_and_reports_unkeyed(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle()
        path=evidence.bundle_path(self.state,report["id"])
        bundle=d.load(path)
        self.assertNotIn("signature",bundle)
        self.assertNotIn("signature_algorithm",bundle)
        result=evidence.verify_bundle(path)
        self.assertTrue(result["valid"])
        self.assertEqual(result["signature_status"],"unkeyed")
        self.assertFalse(result["keyed"])
        self.assertTrue(result["unkeyed"])
        self.assertIn("unkeyed",result["notice"])
        self.assertEqual(result["signatures_checked"],0)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=evidence.main(["verify","--bundle",str(path)])
        self.assertEqual(rc,0)
        printed=json.loads(out.getvalue().strip().split("EVIDENCE97 ",1)[1])
        self.assertEqual(printed["signature_status"],"unkeyed")
        self.assertIn("unkeyed",printed["notice"])
        self.assertTrue(printed["valid"])
        missing=evidence.verify_bundle(path,key_path=self.key)
        self.assertFalse(missing["valid"])
        self.assertEqual(missing["signature_status"],"missing")
        self.assertIn("signature missing",missing["error"])
    def test_tampered_rollback_record_detected(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        rollback_path,last=self.rollback_verified_cycle(report)
        tampered=d.load(rollback_path)
        tampered["rollback_result"]["status"]="forged"
        tampered["final_commits"]["head_commit"]="f"*40
        before=json.dumps(tampered,sort_keys=True).encode()
        rollback_path.write_bytes(before)
        result=evidence.verify_bundle(rollback_path)
        self.assertFalse(result["valid"])
        self.assertEqual(result["bundle_status"],"invalid")
        self.assertEqual(result["chain_status"],"invalid")
        self.assertIn("bundle digest mismatch",result["error"])
        self.assertEqual(rollback_path.read_bytes(),before)
        earlier=evidence.verify_bundle(evidence.bundle_path(self.state,report["id"]),
                                        key_path=self.key,require_signed=True)
        self.assertFalse(earlier["valid"])
        self.assertEqual(earlier["chain_status"],"broken")
        self.assertIn("session record invalid",earlier["error"])
    def test_verifier_refuses_rollback_record_missing_earlier_link(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        rollback_path,last=self.rollback_verified_cycle(report)
        bad=d.load(rollback_path)
        bad.pop("session_previous_record_id",None)
        bad.pop("session_previous_record_sha256",None)
        bad["bundle_sha256"]=evidence.bundle_sha256(bad)
        rollback_path.write_bytes(json.dumps(bad,sort_keys=True).encode())
        result=evidence.verify_bundle(rollback_path)
        self.assertFalse(result["valid"])
        self.assertEqual(result["bundle_status"],"invalid")
        self.assertIn("rollback record missing earlier session link",result["error"])
    def test_rollback_record_missing_earlier_link_refused(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        initial_path=evidence.bundle_path(self.state,report["id"])
        initial_path.unlink()
        with self.assertRaisesRegex(ValueError,"earlier session bundle missing"):
            d.rollback(self.base,self.state,report["id"],key_path=self.key,require_signed=True)
        self.assertEqual(d.oid(self.base),report["candidate_commit"])
        self.assertNotEqual((self.base/"build_report.py").read_bytes(),self.baseline)
        self.assertEqual([p for p in (self.state/"evidence").iterdir()
                          if p.name not in ("head.json",report["id"]+".json")],[])
    def test_local_runner_disabled_by_default_blocks_with_clear_reason(self):
        main_state=self.root/"local-disabled-state";main_state.mkdir()
        def missing(cmd,*args,**kwargs):
            if cmd[:2]==["docker","image"]:raise FileNotFoundError("docker")
            raise AssertionError(cmd)
        argv=["self_evolve97.py","run","--repo",str(self.source),"--state",str(main_state),
              "--cycles","1","--session-seconds","60","--agent-seconds","30","--rounds","1","--backoff","0"]
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=missing):
            with mock_patch.object(sys,"argv",argv):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=e.main()
        self.assertEqual(rc,2)
        self.assertIn("BLOCKED ",out.getvalue())
        files=[p for p in (main_state/"evidence").iterdir() if p.name!="head.json"]
        self.assertEqual(len(files),1)
        bundle=d.load(files[0])
        last=d.load(main_state/"last.json")
        self.assertEqual(bundle["status"],"infrastructure_unavailable")
        self.assertIn("local_subprocess runner is disabled by default",last["error"])
        self.assertIn("--local-runner",last["error"])
        self.assertIn("local_subprocess runner is disabled by default",bundle["review_reason"])
        self.assertEqual(bundle["isolation"],"docker")
        self.assertIsNone(bundle["isolation_notice"])
    def test_local_runner_cycle_marks_status_and_evidence_weaker_isolation(self):
        report=self.run_cycle(local_runner=True)
        self.assertIn(report["status"],("verified_candidate","no_reproduced_public_defect"))
        if report["status"]=="no_reproduced_public_defect":
            self.assertEqual(report["discoveries"],[])
            self.assertNotIn("target",report)
        self.assertEqual(report["isolation"],"local_subprocess")
        self.assertIn("weaker than a container",report["isolation_notice"])
        observation=d.load(self.state/"observation.json")
        self.assertEqual(observation["isolation"],"local_subprocess")
        self.assertIn("weaker than a container",observation["isolation_notice"])
        path=evidence.bundle_path(self.state,report["id"])
        bundle=d.load(path)
        self.assertEqual(bundle["isolation"],"local_subprocess")
        self.assertIn("local_subprocess",bundle["isolation_notice"])
        self.assertIn("weaker than a container",bundle["isolation_notice"])
        result=evidence.verify_bundle(path)
        self.assertTrue(result["valid"])
        self.assertEqual(result["isolation"],"local_subprocess")
        self.assertEqual(result["final_state"]["isolation"],"local_subprocess")
        self.assertIn("weaker than a container",result["final_state"]["isolation_notice"])
        self.assertEqual((self.source/"build_report.py").read_bytes(),self.baseline)
    def test_local_runner_ctypes_refusal_blocks_cycle_without_apply(self):
        path=self.base/"hardware.py";injected=b"import ctypes\n"+path.read_bytes()
        path.write_bytes(injected)
        d.git(self.base,"add","--","hardware.py")
        d.git(self.base,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","inject-ctypes")
        base_head=d.oid(self.base)
        source_head=d.oid(self.source);source_bytes=(self.source/"hardware.py").read_bytes()
        report=self.run_cycle(local_runner=True)
        self.assertEqual(report["status"],"infrastructure_unavailable")
        self.assertEqual(report["isolation"],"local_subprocess")
        self.assertIn("weaker than a container",report["isolation_notice"])
        self.assertEqual(d.oid(self.base),base_head)
        self.assertEqual((self.base/"hardware.py").read_bytes(),injected)
        self.assertEqual(d.oid(self.source),source_head)
        self.assertEqual((self.source/"hardware.py").read_bytes(),source_bytes)
        self.assertFalse((self.state/"pending-promotion.json").exists())
        observation=d.load(self.state/"observation.json")
        self.assertEqual(observation["phase"],"blocked")
        self.assertEqual(observation["isolation"],"local_subprocess")
        last=d.load(self.state/"last.json")
        regression=last["observation"]["regression"]
        self.assertEqual(regression["status"],"refused")
        self.assertIn("ctypes use blocked",regression["error"])
    def test_local_runner_probe_timeout_blocks_cycle_without_apply(self):
        real=d.sandbox
        def short_timeout(*args,**kwargs):
            if kwargs.get("local_runner"):
                kwargs={**kwargs,"timeout":0.0001}
            return real(*args,**kwargs)
        with mock_patch.object(d,"sandbox",side_effect=short_timeout):
            report=self.run_cycle(local_runner=True)
        self.assertEqual(report["status"],"infrastructure_unavailable")
        self.assertEqual(report["isolation"],"local_subprocess")
        self.assertIn("weaker than a container",report["isolation_notice"])
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"build_report.py").read_bytes(),self.baseline)
        self.assertEqual((self.source/"build_report.py").read_bytes(),self.baseline)
        self.assertFalse((self.state/"pending-promotion.json").exists())
        observation=d.load(self.state/"observation.json")
        self.assertEqual(observation["phase"],"blocked")
        self.assertEqual(observation["isolation"],"local_subprocess")
    def test_verify_observations_preserves_audit_refusal(self):
        refusal=dict(kind="network socket use",event="socket.__new__",
                     reason="local_subprocess audit refused: network socket use blocked (socket.__new__)")
        transport=dict(status="refused",exit_code=86,
                       output="SETH_LOCAL_REFUSAL "+d.canonical(refusal)+"\n",
                       error=refusal["reason"],refusal=refusal,
                       isolation="local_subprocess",isolation_notice=d.LOCAL_ISOLATION_NOTICE)
        result=e.verify_observations(transport,[])
        self.assertEqual(result["status"],"refused")
        self.assertEqual(result["error"],refusal["reason"])
        self.assertEqual(result["refusal"],refusal)
        self.assertEqual(result["isolation"],"local_subprocess")
    def test_local_runner_audit_refusal_blocks_cycle_without_crash(self):
        refusal=dict(kind="network socket use",event="socket.__new__",
                     reason="local_subprocess audit refused: network socket use blocked (socket.__new__)")
        blocked=dict(status="refused",exit_code=86,output="SETH_LOCAL_REFUSAL "+d.canonical(refusal)+"\n",
                     error=refusal["reason"],refusal=refusal,receipt=None,
                     isolation="local_subprocess",isolation_notice=d.LOCAL_ISOLATION_NOTICE)
        with mock_patch.object(d,"sandbox",return_value=blocked):
            report=self.run_cycle(local_runner=True)
        self.assertEqual(report["status"],"infrastructure_unavailable")
        self.assertEqual(report["isolation"],"local_subprocess")
        self.assertIn("weaker than a container",report["isolation_notice"])
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"build_report.py").read_bytes(),self.baseline)
        self.assertEqual((self.source/"build_report.py").read_bytes(),self.baseline)
        self.assertFalse((self.state/"pending-promotion.json").exists())
        observation=d.load(self.state/"observation.json")
        self.assertEqual(observation["phase"],"blocked")
        self.assertEqual(observation["isolation"],"local_subprocess")
    def test_main_missing_container_writes_blocked_evidence(self):
        main_state=self.root/"main-state";main_state.mkdir()
        def missing(cmd,*args,**kwargs):
            if cmd[:2]==["docker","image"]:raise FileNotFoundError("docker")
            raise AssertionError(cmd)
        argv=["self_evolve97.py","run","--repo",str(self.source),"--state",str(main_state),
              "--cycles","1","--session-seconds","60","--agent-seconds","30","--rounds","1","--backoff","0"]
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=missing):
            with mock_patch.object(sys,"argv",argv):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc=e.main()
        self.assertEqual(rc,2)
        self.assertIn("BLOCKED ",out.getvalue())
        files=[p for p in (main_state/"evidence").iterdir() if p.name!="head.json"]
        self.assertEqual(len(files),1)
        result=evidence.verify_bundle(files[0])
        self.assertTrue(result["valid"])
        bundle=d.load(files[0])
        self.assertEqual(bundle["status"],"infrastructure_unavailable")
        self.assertEqual(bundle["review_verdict"],"not_reviewed")
        self.assertTrue(bundle["review_reason"])
        self.assertEqual(bundle["rollback_result"]["status"],"not_run")
        self.assertEqual(bundle["chain_index"],0)
    def run_two_cycles(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            return self.run_cycle(),self.run_cycle()
    def test_valid_evidence_bundle_and_chain(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle(strict=True)
        folder=self.state/"runs"/report["id"]
        path=evidence.bundle_path(self.state,report["id"])
        self.assertTrue(path.is_file())
        bundle=d.load(path)
        self.assertEqual(bundle["format"],evidence.FORMAT)
        self.assertEqual(bundle["session_id"],report["id"])
        self.assertEqual(bundle["base_commit"],self.old)
        self.assertEqual(bundle["candidate_commit"],report["candidate_commit"])
        self.assertEqual(bundle["status"],"verified_candidate")
        self.assertIn("regression",bundle["test_commands"])
        self.assertIn("probe:compiler-source-file:public",bundle["test_commands"])
        self.assertEqual(len(bundle["test_commands"]),len(bundle["test_results"]))
        self.assertTrue(any(r["command"]=="regression" and r["status"]=="passed" for r in bundle["test_results"]))
        receipt_raw=(folder/"review-receipt.json").read_bytes()
        self.assertEqual(bundle["review_verdict"],"apply_ready")
        self.assertTrue(bundle["review_reason"])
        self.assertEqual(bundle["receipt_digest"],d.digest(receipt_raw))
        self.assertEqual(bundle["rollback_result"]["status"],"not_run")
        self.assertIsNone(bundle["previous_session_id"])
        self.assertIsNone(bundle["previous_bundle_sha256"])
        self.assertEqual(bundle["chain_index"],0)
        self.assertEqual(bundle["bundle_sha256"],evidence.bundle_sha256(bundle))
        result=evidence.verify_bundle(path,key_path=self.key,require_signed=True)
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"],"valid")
        self.assertEqual(result["signature_status"],"valid")
        self.assertEqual(result["bundle_status"],"valid")
        self.assertEqual(result["chain_status"],"valid")
        self.assertEqual(result["chain_length"],1)
        self.assertTrue(result["is_head"])
        self.assertTrue(result["read_only"])
        self.assertFalse(result["production_activated"])
    def test_tampered_evidence_bundle_rejected(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner()):
            report=self.run_cycle()
        path=evidence.bundle_path(self.state,report["id"])
        bundle=d.load(path)
        bundle["test_results"][0]["status"]="forged"
        before=json.dumps(bundle,sort_keys=True).encode()
        path.write_bytes(before)
        result=evidence.verify_bundle(path)
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"],"invalid")
        self.assertEqual(result["bundle_status"],"invalid")
        self.assertEqual(result["chain_status"],"invalid")
        self.assertIn("bundle digest mismatch",result["error"])
        self.assertEqual(path.read_bytes(),before)
    def test_broken_evidence_chain_link_rejected(self):
        first,second=self.run_two_cycles()
        first_path=evidence.bundle_path(self.state,first["id"])
        second_path=evidence.bundle_path(self.state,second["id"])
        original=second_path.read_bytes()
        bad=d.load(second_path)
        bad["previous_bundle_sha256"]="0"*64
        bad["bundle_sha256"]=evidence.bundle_sha256(bad)
        d.atomic(second_path,bad)
        result=evidence.verify_bundle(second_path)
        self.assertFalse(result["valid"])
        self.assertEqual(result["bundle_status"],"valid")
        self.assertEqual(result["chain_status"],"broken")
        self.assertIn("previous bundle digest mismatch",result["error"])
        second_path.write_bytes(original)
        first_path.unlink()
        result=evidence.verify_bundle(second_path)
        self.assertFalse(result["valid"])
        self.assertEqual(result["bundle_status"],"valid")
        self.assertEqual(result["chain_status"],"broken")
        self.assertIn("previous bundle missing",result["error"])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=evidence.main(["verify","--bundle",str(second_path)])
        self.assertEqual(rc,2)
        self.assertIn("EVIDENCE97 ",out.getvalue())
    def test_evidence_verify_loads_earlier_bundle(self):
        first,second=self.run_two_cycles()
        first_path=evidence.bundle_path(self.state,first["id"])
        second_path=evidence.bundle_path(self.state,second["id"])
        first_bundle=d.load(first_path)
        second_bundle=d.load(second_path)
        self.assertEqual(first_bundle["chain_index"],0)
        self.assertEqual(second_bundle["chain_index"],1)
        self.assertEqual(second_bundle["previous_session_id"],first["id"])
        self.assertEqual(second_bundle["previous_bundle_sha256"],first_bundle["bundle_sha256"])
        snapshot={p.name:p.read_bytes() for p in (self.state/"evidence").iterdir() if p.is_file()}
        earlier=evidence.verify_bundle(first_path)
        self.assertTrue(earlier["valid"])
        self.assertEqual(earlier["chain_status"],"valid")
        self.assertEqual(earlier["chain_length"],1)
        self.assertEqual(earlier["session_id"],first["id"])
        self.assertFalse(earlier["is_head"])
        latest=evidence.verify_bundle(second_path)
        self.assertTrue(latest["valid"])
        self.assertEqual(latest["chain_status"],"valid")
        self.assertEqual(latest["chain_length"],2)
        self.assertEqual([row["session_id"] for row in latest["chain"]],[second["id"],first["id"]])
        self.assertTrue(latest["is_head"])
        with mock_patch.object(sys,"argv",["self_evolve97.py","verify-evidence","--bundle",str(first_path)]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc=e.main()
        self.assertEqual(rc,0)
        printed=json.loads(out.getvalue().strip().split("EVIDENCE97 ",1)[1])
        self.assertTrue(printed["valid"])
        self.assertEqual(printed["session_id"],first["id"])
        self.assertTrue(printed["read_only"])
        after={p.name:p.read_bytes() for p in (self.state/"evidence").iterdir() if p.is_file()}
        self.assertEqual(after,snapshot)
    def test_probe_failure_does_not_apply(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner(candidate_passes=False)):
            report=self.run_cycle()
        self.assertEqual(report["status"],"rejected")
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual((self.base/"build_report.py").read_bytes(),self.baseline)
        self.assertFalse((self.state/"pending-promotion.json").exists())
        self.assertEqual(list((self.state/"runs").rglob("review-receipt.json")),[])
        self.assertTrue(report["candidates"] and report["candidates"][0]["status"]=="rejected")
    def test_missing_container_blocks(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",
                               side_effect=self.fake_runner(container_error=FileNotFoundError("docker"))):
            report=self.run_cycle()
        self.assertEqual(report["status"],"infrastructure_unavailable")
        self.assertEqual(d.load(self.state/"observation.json")["phase"],"blocked")
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual(list((self.state/"runs").rglob("review-receipt.json")),[])
    def test_failing_container_blocks(self):
        with mock_patch.object(d,"CONTAINER_RUNNER",side_effect=self.fake_runner(container_rc=125)):
            report=self.run_cycle()
        self.assertEqual(report["status"],"infrastructure_unavailable")
        self.assertEqual(d.load(self.state/"observation.json")["phase"],"blocked")
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual(list((self.state/"runs").rglob("review-receipt.json")),[])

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
