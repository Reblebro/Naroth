"""Repeatable strict signing end-to-end test for the local_subprocess loop."""
import json,os,secrets,shutil,subprocess,sys,tempfile,time,unittest
from pathlib import Path

def _local_probe_skip_reason():
    if os.name!="posix":return "local_subprocess probes require a POSIX platform"
    if not hasattr(os,"fork") or not hasattr(os,"killpg"):
        return "local_subprocess probes require POSIX fork and process groups"
    try:
        import resource
    except ImportError:
        return "local_subprocess probes require the resource module"
    if sys.version_info<(3,8):return "local_subprocess probes require Python audit hooks"
    return None

LOCAL_SKIP_REASON=_local_probe_skip_reason()
if LOCAL_SKIP_REASON is None:
    import project_patch71 as patch
    import self_develop96 as d
    import self_evolve97 as e
    import selfdev_evidence97 as evidence
    import selfdev_policy97 as policy
    import selfdev_supervisor97 as supervisor
else:
    patch=d=e=evidence=policy=supervisor=None

@unittest.skipIf(LOCAL_SKIP_REASON is not None,LOCAL_SKIP_REASON or "")
class LocalStrictEndToEndTests(unittest.TestCase):
    def run_cli(self,script,args,timeout):
        return subprocess.run([sys.executable,"-B",str(Path(e.ROOT)/script),*args],
                              cwd=str(Path(e.ROOT)),capture_output=True,text=True,timeout=timeout)

    def test_strict_local_cycle_apply_supervisor_cli_rollback_and_chain(self):
        import hashlib,ed25519_98 as ed25519
        real={name:(Path(e.ROOT)/name).read_bytes() for name in policy.VIEW}
        root=None
        with tempfile.TemporaryDirectory(prefix="naroth-local-e2e-") as tmp:
            root=Path(tmp).resolve()
            repo=root/"repo";state=root/"state";key=root/"review.key";config=root/"supervisor.json"
            repo.mkdir();state.mkdir(mode=0o700)
            for name in policy.VIEW:shutil.copyfile(Path(e.ROOT)/name,repo/name)
            (repo/patch.POLICY_NAME).write_text(json.dumps({"format":patch.POLICY_FORMAT,"require_signed":True},sort_keys=True)+"\n")
            d.git(repo,"init");d.git(repo,"add","--",*policy.VIEW,patch.POLICY_NAME)
            d.git(repo,"-c","user.name=E2E Fixture","-c","user.email=fixture@invalid","commit","-m","base")
            base=d.oid(repo)
            seed=secrets.token_bytes(32)
            ed25519.write_private_key(key,seed)
            pub=ed25519.public_key_path(key)
            ed25519.write_public_key_beside(key,ed25519.public_from_seed(seed))
            key_id=hashlib.sha256(ed25519.public_from_seed(seed)).hexdigest()
            config.write_text(json.dumps(dict(format=supervisor.FORMAT,enabled=True,repo=str(repo),state=str(state),
                                              profile="laptop",session_seconds=120,daily_seconds=600,cycles=1),sort_keys=True)+"\n")
            config.chmod(0o600)
            self.assertEqual(key.stat().st_mode&0o777,0o600)
            self.assertEqual(config.stat().st_mode&0o777,0o600)
            # Real supervisor CLI process executes the strict local cycle.
            proc=self.run_cli("selfdev_supervisor97.py",["--config",str(config),"--review-key",str(key),"--local-runner"],180)
            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
            sup=d.load(state/"supervisor-status.json")
            if sup["phase"]=="completed" and d.load(state/"last.json").get("status")=="no_reproduced_public_defect":
                self.assertEqual(sup["exit_code"],0)
                self.assertEqual(sup["reason"],"child_exit")
                self.assertTrue(sup["audit_passed"])
                self.assertTrue(sup["summary_historical"])
                self.assertEqual(sup["isolation"],"local_subprocess")
                self.assertEqual(sup["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
                self.assertEqual(sup["signature_status"],"unavailable")
                self.assertFalse(sup["keyed"]);self.assertFalse(sup["unkeyed"])
                self.assertEqual(sup["chain_length"],0)
                self.assertEqual(sup["signature_algorithm"],"ed25519")
                self.assertEqual(sup["key_id"],key_id)
                self.assertNotIn("blocking_reason",sup)
                report=d.load(state/"last.json");summary=d.load(state/"summary.json")
                self.assertEqual(report["status"],"no_reproduced_public_defect")
                self.assertIsNone(report.get("target"))
                self.assertEqual(report["baseline"],base)
                self.assertEqual(report["next_baseline"],base)
                self.assertEqual(report["discoveries"],[])
                self.assertIsNone(report.get("candidates"));self.assertIsNone(report.get("evaluation"))
                self.assertEqual(report["isolation"],"local_subprocess")
                self.assertEqual(report["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
                self.assertTrue(report["evidence_bundle"]["signed"])
                self.assertEqual(report["evidence_bundle"]["signature_algorithm"],"ed25519")
                self.assertEqual(report["evidence_bundle"]["key_id"],key_id)
                self.assertEqual(report["evidence_bundle"]["chain_index"],0)
                self.assertEqual(report["signature_algorithm"],"ed25519")
                self.assertEqual(report["key_id"],key_id)
                self.assertEqual(summary["format"],"seth-development-status-v2")
                self.assertEqual(summary["signature_algorithm"],"ed25519")
                self.assertEqual(summary["key_id"],key_id)
                self.assertEqual(summary["cycles"],1)
                self.assertEqual(summary["verified"],0)
                self.assertEqual(summary["targets"],[None])
                self.assertEqual(summary["statuses"],["no_reproduced_public_defect"])
                self.assertTrue(summary["all_probes_passed"])
                self.assertFalse(summary["source_advanced"])
                self.assertEqual(summary["current_source"],base)
                self.assertEqual(summary["experimental_head"],base)
                self.assertEqual(summary["isolation"],"local_subprocess")
                self.assertEqual(summary["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
                self.assertFalse((state/"pending-promotion.json").exists())
                self.assertFalse((state/"active.json").exists())
                self.assertFalse(patch.recovery_status(state/"experimental-repo")["recovery_needed"])
                initial_path=evidence.bundle_path(state,report["id"])
                verified=evidence.verify_bundle(initial_path,public_key_path=pub,require_signed=True)
                self.assertTrue(verified["valid"])
                self.assertEqual(verified["signature_algorithm"],"ed25519")
                self.assertEqual(verified["key_id"],key_id)
                self.assertEqual(verified["chain_status"],"valid")
                self.assertEqual(verified["chain_length"],1)
                self.assertEqual(verified["record_count"],1)
                self.assertEqual(verified["signature_status"],"valid")
                self.assertEqual(verified["final_state"]["status"],"no_reproduced_public_defect")
                self.assertEqual(verified["final_state"]["final_commit"],base)
                self.assertEqual(verified["isolation"],"local_subprocess")
                self.assertEqual(verified["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
                after_real={name:(Path(e.ROOT)/name).read_bytes() for name in policy.VIEW}
                self.assertEqual(after_real,real)
                return
            self.assertIn(sup["phase"],("completed","awaiting_review"))
            self.assertEqual(sup["exit_code"],0 if sup["phase"]=="completed" else 2)
            self.assertEqual(sup["reason"],"child_exit")
            self.assertEqual(sup["audit_passed"],sup["phase"]=="completed")
            self.assertTrue(sup["summary_historical"])
            self.assertEqual(sup["isolation"],"local_subprocess")
            self.assertEqual(sup["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
            self.assertEqual(sup["signature_status"],"valid")
            self.assertTrue(sup["keyed"]);self.assertFalse(sup["unkeyed"])
            self.assertEqual(sup["chain_length"],1)
            self.assertEqual(sup["evidence_chain"]["signature_status"],"valid")
            self.assertEqual(sup["signature_algorithm"],"ed25519")
            self.assertEqual(sup["key_id"],key_id)
            self.assertEqual(sup["evidence_chain"]["signature_algorithm"],"ed25519")
            self.assertEqual(sup["evidence_chain"]["key_id"],key_id)
            self.assertNotIn("blocking_reason",sup)
            report=d.load(state/"last.json");summary=d.load(state/"summary.json")
            self.assertEqual(report["signature_algorithm"],"ed25519")
            self.assertEqual(report["key_id"],key_id)
            self.assertEqual(summary["signature_algorithm"],"ed25519")
            self.assertEqual(summary["key_id"],key_id)
            ident=report["id"];folder=state/"runs"/ident;base_repo=state/"experimental-repo"
            # Candidate discovery and probe evaluation.
            self.assertEqual(report["status"],"verified_candidate")
            target=report["target"]
            self.assertIn(report["selected_candidate"],range(len(report["candidates"])))
            selected=report["candidates"][report["selected_candidate"]]
            evaluation=report["evaluation"]
            if target in policy.BY_ID:
                self.assertEqual(report["component"],policy.BY_ID[target].path)
                discovery={row["id"]:row for row in report["discoveries"]}
                self.assertTrue(discovery[target]["eligible"])
                self.assertEqual(discovery[target]["observed"],"failed")
                self.assertEqual(discovery[target]["heldout_status"],"failed")
                self.assertEqual(selected["status"],"verified_candidate")
                self.assertEqual(selected["public"]["status"],"passed")
                self.assertEqual(evaluation["regression"]["status"],"passed")
                self.assertEqual(evaluation["public"][target]["status"],"passed")
                self.assertEqual(evaluation["heldout"][target]["status"],"passed")
            else:
                self.assertTrue(target.startswith("discovery:"),target)
                finding=report["discovery_finding"]
                self.assertEqual(report["component"],finding["path"])
                self.assertEqual(finding["signal"],"unused_import")
                self.assertFalse(finding["capability_before"]["passed"])
                self.assertEqual(selected["status"],"verified_candidate")
                self.assertTrue(selected["capability_check"]["passed"])
                self.assertEqual(evaluation["regression"]["status"],"passed")
                self.assertTrue(all(result["status"]=="passed" for result in e.all_results(evaluation)))
            for result in e.all_results(evaluation):
                self.assertEqual(result["isolation"],"local_subprocess")
                self.assertEqual(result["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
            self.assertEqual(report["isolation"],"local_subprocess")
            self.assertEqual(report["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
            # Review bundle and signed receipt.
            meta=report["promotion_review"]
            bundle_path=folder/meta["bundle"];receipt_path=folder/meta["receipt"]
            self.assertTrue(bundle_path.is_file());self.assertTrue(receipt_path.is_file())
            self.assertEqual(d.digest(bundle_path.read_bytes()),meta["bundle_sha256"])
            self.assertEqual(d.digest(receipt_path.read_bytes()),meta["receipt_sha256"])
            receipt=d.load(receipt_path)
            self.assertEqual(receipt["format"],patch.RECEIPT_FORMAT)
            self.assertEqual(receipt["signature_algorithm"],"ed25519")
            self.assertEqual(receipt["key_id"],key_id)
            self.assertEqual(len(receipt["signature"]),128)
            self.assertIn("apply_ready",receipt["authorized_actions"])
            self.assertIn("rollback_ready",receipt["authorized_actions"])
            review=patch.review_summary(repo,d.load(bundle_path),receipt_path,public_key_path=pub,require_signed=True)
            self.assertEqual(review["receipt"]["status"],"valid")
            self.assertEqual(review["receipt"]["signature_status"],"valid")
            self.assertEqual(review["signature_algorithm"],"ed25519")
            self.assertEqual(review["key_id"],key_id)
            self.assertTrue(review["apply_allowed"]);self.assertTrue(review["rollback_allowed"])
            # Summary gate and journaled apply.
            self.assertEqual(summary["format"],"seth-development-status-v2")
            self.assertEqual(summary["cycles"],1);self.assertEqual(summary["verified"],1)
            self.assertEqual(summary["targets"],[target])
            self.assertEqual(summary["statuses"],["verified_candidate"])
            self.assertEqual(summary["all_probes_passed"],sup["audit_passed"])
            self.assertEqual(summary["isolation"],"local_subprocess")
            self.assertEqual(summary["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
            candidate=report["candidate_commit"]
            self.assertEqual(report["baseline"],base)
            self.assertNotEqual(candidate,base)
            self.assertEqual(d.oid(base_repo),candidate)
            self.assertEqual(d.git(base_repo,"rev-parse",candidate+"^"),base)
            self.assertTrue(d.promotion_clean(base_repo))
            self.assertEqual(report["experimental_baseline_advanced"],True)
            self.assertFalse((state/"pending-promotion.json").exists())
            self.assertFalse((state/"active.json").exists())
            self.assertFalse(patch.recovery_status(base_repo)["recovery_needed"])
            self.assertEqual(sup["last_verified_candidate"],candidate)
            self.assertEqual(sup["final_state"]["record_type"],"session")
            self.assertEqual(sup["final_state"]["candidate_commit"],candidate)
            initial_path=evidence.bundle_path(state,ident)
            initial_after_sup=evidence.verify_bundle(initial_path,public_key_path=pub,require_signed=True)
            self.assertTrue(initial_after_sup["valid"])
            self.assertTrue(initial_after_sup["is_head"])
            self.assertEqual(initial_after_sup["signature_status"],"valid")
            self.assertEqual(initial_after_sup["signature_algorithm"],"ed25519")
            self.assertEqual(initial_after_sup["key_id"],key_id)
            self.assertEqual(initial_after_sup["chain_length"],1)
            self.assertEqual(initial_after_sup["record_count"],1)
            # Direct supervisor verification functions agree with CLI status.
            ledger=d.load(state/"compute-budget.json")
            direct_phase,direct_detail=supervisor.session_outcome(state,ledger,sup["exit_code"],"child_exit",public_key_path=pub)
            self.assertEqual(direct_phase,sup["phase"])
            for field in ("signature_status","keyed","unkeyed","chain_length","signature_algorithm",
                          "key_id","last_verified_candidate","isolation","isolation_notice",
                          "audit_passed","summary_historical","final_state"):
                self.assertEqual(direct_detail.get(field),sup.get(field))
            self.assertNotIn("blocking_reason",direct_detail)
            self.assertIsNone(supervisor.verify_promotion_review(state,report,public_key_path=pub))
            self.assertIsNone(supervisor.verify_evidence_chain(state,report,public_key_path=pub))
            # CLI blocked stale-receipt gate matches direct session_outcome gate.
            receipt_bytes=receipt_path.read_bytes()
            origin_bytes=(state/"origin.json").read_bytes()
            last_bytes=(state/"last.json").read_bytes()
            budget_bytes=(state/"compute-budget.json").read_bytes()
            receipt_path.write_bytes(b"{}\n")
            origin=d.load(state/"origin.json");origin["source"]=str(repo)+"-mismatch"
            d.atomic(state/"origin.json",origin)
            stale_last=d.load(state/"last.json");stale_last["finished_at"]=int(time.time())+60
            d.atomic(state/"last.json",stale_last)
            budget=d.load(state/"compute-budget.json");budget["last_start"]=int(time.time())-120
            d.atomic(state/"compute-budget.json",budget)
            direct_phase,direct_detail=supervisor.session_outcome(state,{"last_start":int(time.time())},1,"child_exit",public_key_path=pub)
            self.assertEqual(direct_phase,"blocked")
            self.assertEqual(direct_detail["blocking_reason"],"stale review receipt digest")
            blocked_proc=self.run_cli("selfdev_supervisor97.py",["--config",str(config),"--review-key",str(key),"--local-runner"],120)
            self.assertEqual(blocked_proc.returncode,2,blocked_proc.stdout+blocked_proc.stderr)
            blocked=d.load(state/"supervisor-status.json")
            self.assertEqual(blocked["phase"],"blocked")
            self.assertEqual(blocked["reason"],"stale review receipt digest")
            self.assertEqual(blocked["exit_code"],1)
            self.assertEqual(blocked["isolation"],"local_subprocess")
            self.assertEqual(blocked["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
            self.assertEqual(blocked["signature_status"],"unavailable")
            self.assertNotIn("blocking_reason",blocked)
            receipt_path.write_bytes(receipt_bytes)
            (state/"origin.json").write_bytes(origin_bytes)
            (state/"last.json").write_bytes(last_bytes)
            (state/"compute-budget.json").write_bytes(budget_bytes)
            # Rollback CLI restores base and appends a second signed record.
            rb_proc=self.run_cli("self_evolve97.py",["run","--repo",str(repo),"--state",str(state),
                                 "--rollback-experiment",ident,"--review-key",str(key),"--require-signed","--local-runner"],120)
            self.assertEqual(rb_proc.returncode,0,rb_proc.stdout+rb_proc.stderr)
            self.assertIn("ROLLBACK ",rb_proc.stdout)
            rolled=d.load(state/"last.json")
            self.assertEqual(rolled["status"],"experimental_rollback")
            self.assertEqual(rolled["reverted_experiment"],ident)
            self.assertEqual(rolled["next_baseline"],base)
            self.assertEqual(d.oid(base_repo),base)
            self.assertFalse((state/"pending-promotion.json").exists())
            self.assertFalse(patch.recovery_status(base_repo)["recovery_needed"])
            rollback_meta=rolled["evidence_bundle"]
            rollback_path=evidence.bundle_path(state,rollback_meta["record_id"])
            self.assertTrue(initial_path.is_file());self.assertTrue(rollback_path.is_file())
            no_key=evidence.verify_bundle(initial_path,require_signed=True)
            self.assertFalse(no_key["valid"])
            self.assertEqual(no_key["signature_status"],"key_required")
            initial_verify=evidence.verify_bundle(initial_path,public_key_path=pub,require_signed=True)
            self.assertTrue(initial_verify["valid"])
            self.assertEqual(initial_verify["signature_algorithm"],"ed25519")
            self.assertEqual(initial_verify["key_id"],key_id)
            self.assertEqual(initial_verify["chain_status"],"valid")
            self.assertEqual(initial_verify["record_count"],2)
            self.assertEqual(initial_verify["signatures_checked"],2)
            self.assertEqual(initial_verify["signature_status"],"valid")
            self.assertEqual(initial_verify["isolation"],"local_subprocess")
            self.assertEqual(initial_verify["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
            self.assertEqual(initial_verify["final_state"]["record_type"],"rollback")
            self.assertEqual(initial_verify["final_state"]["final_commit"],base)
            rollback_verify=evidence.verify_bundle(rollback_path,public_key_path=pub,require_signed=True)
            self.assertTrue(rollback_verify["valid"])
            self.assertTrue(rollback_verify["is_head"])
            self.assertEqual(rollback_verify["signature_algorithm"],"ed25519")
            self.assertEqual(rollback_verify["key_id"],key_id)
            self.assertEqual(rollback_verify["chain_status"],"valid")
            self.assertEqual(rollback_verify["chain_length"],2)
            self.assertEqual(rollback_verify["record_count"],2)
            self.assertEqual(rollback_verify["signatures_checked"],2)
            self.assertEqual(rollback_verify["signature_status"],"valid")
            self.assertEqual([row["record_type"] for row in rollback_verify["records"]],["session","rollback"])
            self.assertEqual([row["chain_index"] for row in rollback_verify["records"]],[0,1])
            self.assertEqual(rollback_verify["final_state"]["status"],"experimental_rollback")
            self.assertEqual(rollback_verify["final_state"]["final_commit"],base)
            self.assertEqual(rollback_verify["final_state"]["rollback_result"]["performed"],True)
            self.assertEqual(rollback_verify["isolation"],"local_subprocess")
            self.assertEqual(rollback_verify["isolation_notice"],d.LOCAL_ISOLATION_NOTICE)
            for path in (initial_path,rollback_path):
                body=d.load(path)
                self.assertEqual(body["signature_algorithm"],"ed25519")
                self.assertEqual(body["key_id"],key_id)
                self.assertEqual(len(body["signature"]),128)
        self.assertIsNotNone(root)
        self.assertFalse(root.exists())
        after_real={name:(Path(e.ROOT)/name).read_bytes() for name in policy.VIEW}
        self.assertEqual(after_real,real)

if __name__=="__main__":unittest.main()
