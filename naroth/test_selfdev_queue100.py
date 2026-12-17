import contextlib,copy,hashlib,io,json,os,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import ed25519_98 as ed25519
import project_patch71 as patchmod
import selfdev_evidence97 as evidence
import selfdev_queue100 as q
import selfdev_supervisor97 as supervisor

PASS_CHECK=[sys.executable,"-B","-c","print('capability check ok')"]
FAIL_CHECK=[sys.executable,"-B","-c","print('capability gap still open'); raise SystemExit(1)"]

def entry(ident,impact,risk,state="open",**extra):
    item=dict(id=ident,title="Task "+ident,target="test.target",impact=impact,risk=risk,
              evidence_needed="test evidence",state=state,capability_check=list(PASS_CHECK))
    item.update(extra)
    return item

class WorkQueueTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/"state";self.state.mkdir()
        self.repo=self.root/"repo";self.repo.mkdir()
        self.conf=self.root/"supervisor.json"
        self.config=dict(format=supervisor.FORMAT,enabled=True,repo=str(self.repo),state=str(self.state),
                         profile="laptop",session_seconds=180,daily_seconds=360,cycles=1)
        self.write_config()

    def write_config(self,path=None,config=None):
        path=self.conf if path is None else path
        config=self.config if config is None else config
        path.write_text(json.dumps(config));path.chmod(0o600)

    def write_queue(self,entries,state=None):
        return q.save_queue(self.state if state is None else state,
                            dict(format=q.QUEUE_FORMAT,entries=entries))

    def test_seed_contains_real_remaining_gaps(self):
        queue=q.seed_queue(self.state)
        ids={item["id"] for item in queue["entries"]}
        expected={"live-docker-run","single-version-delete","history-pruning",
                  "old-store-migration","listing-pagination","non-loopback-live-tls"}
        self.assertEqual(ids,expected)
        for item in queue["entries"]:
            for key in ("id","title","target","impact","risk","evidence_needed","state"):
                self.assertIn(key,item)
            self.assertEqual(item["state"],"open")
            self.assertTrue(item["evidence_needed"])
            self.assertTrue(item.get("capability_check"),item["id"])
        self.assertTrue(q.queue_path(self.state).is_file())
        self.assertEqual(q.queue_path(self.state).stat().st_mode&0o077,0)
        with self.assertRaisesRegex(ValueError,"work queue already exists"):
            q.seed_queue(self.state)

    def test_seed_store_capability_checks_cover_local_and_route_behavior(self):
        queue=q.seed_queue(self.state)
        expected={"old-store-migration":"test_network_migrate_keeps_bytes_and_refuses_half_done",
                  "single-version-delete":"test_network_delete_one_version_keeps_rest",
                  "history-pruning":"test_network_prune_keeps_newest_and_refuses_referenced",
                  "listing-pagination":"test_network_paging_cursor_and_walk"}
        for item in queue["entries"]:
            if item["id"] not in expected:continue
            check=item["capability_check"]
            self.assertEqual(check["cwd"],"source")
            command=check["command"]
            self.assertIn("test_selfdev_evidence_share99.BundleStoreCapabilityTests."," ".join(command))
            self.assertIn("test_selfdev_evidence_share99.BundleStoreRouteCapabilityTests."+expected[item["id"]],
                          command)

    def live_evidence(self,**overrides):
        data=dict(format="seth-live-tls-evidence-v1",verified=True,loopback=False,
                  address="10.0.0.5",port=8443,certificate_fingerprint="a"*64,
                  time="2026-12-16T10:00:00Z",
                  routes_proved=["list","delete_version","prune","migrate","node_pull","node_push"])
        data.update(overrides)
        return data

    def test_non_loopback_live_tls_evidence_rejects_loopback_and_missing_fields(self):
        ok,reason=q.validate_live_tls_evidence(self.live_evidence())
        self.assertTrue(ok,reason)
        valid_path=self.root/"live-valid.json"
        valid_path.write_text(json.dumps(self.live_evidence()),encoding="utf-8")
        ok,reason=q.validate_live_tls_evidence_file(valid_path)
        self.assertTrue(ok,reason)
        ok,reason=q.validate_live_tls_evidence(self.live_evidence(loopback=True))
        self.assertFalse(ok)
        self.assertIn("loopback",reason)
        for field in ("address","port","certificate_fingerprint","time","routes_proved"):
            data=self.live_evidence();data.pop(field)
            ok,reason=q.validate_live_tls_evidence(data)
            self.assertFalse(ok,field)
            self.assertIn(field,reason)
        ok,reason=q.validate_live_tls_evidence(self.live_evidence(routes_proved=["list"]))
        self.assertFalse(ok)
        self.assertIn("routes_proved",reason)
        ok,reason=q.validate_live_tls_evidence(self.live_evidence(verified=False))
        self.assertFalse(ok)
        ok,reason=q.validate_live_tls_evidence(self.live_evidence(address="127.0.0.1"))
        self.assertFalse(ok)
        for unspecified in ("0.0.0.0","::"):
            ok,reason=q.validate_live_tls_evidence(self.live_evidence(address=unspecified))
            self.assertFalse(ok,unspecified)
        bad_path=self.root/"live-bad.json"
        bad_path.write_text(json.dumps(self.live_evidence(loopback=True)),encoding="utf-8")
        ok,reason=q.validate_live_tls_evidence_file(bad_path)
        self.assertFalse(ok)
        missing=next(item for item in q.seed_queue(self.state)["entries"]
                     if item["id"]=="non-loopback-live-tls")["capability_check"]
        self.assertIn("validate_live_tls_evidence_file"," ".join(missing["command"]))

    def test_ranking_picks_highest_impact_with_acceptable_risk(self):
        rows,skipped=q.rank_entries([
            entry("low",5,1),
            entry("high-risk",10,8),
            entry("top",9,2),
            entry("next",8,1),
        ])
        self.assertEqual([row["id"] for row in rows],["top","next","low"])
        self.assertEqual([row["rank"] for row in rows],[1,2,3])
        self.assertIn("impact 9",rows[0]["why"])
        self.assertIn("risk 2",rows[0]["why"])
        self.assertIn("acceptable risk 5",rows[0]["why"])
        self.assertIn("top pick",rows[0]["why"])
        self.assertIn("rank 2",rows[1]["why"])
        high=next(item for item in skipped if item["id"]=="high-risk")
        self.assertEqual(high["state"],"open")
        self.assertIn("exceeds acceptable threshold 5",high["reason"])
        self.assertEqual([item["id"] for item in skipped],["high-risk"])

    def test_blocked_entry_is_skipped_with_its_reason(self):
        queue=self.write_queue([
            entry("blocked-top",10,1,state="blocked",blocked_reason="waiting for Docker host"),
            entry("open-lower",6,2),
        ])
        rows,skipped=q.rank_entries(queue["entries"])
        self.assertEqual([row["id"] for row in rows],["open-lower"])
        blocked=next(item for item in skipped if item["id"]=="blocked-top")
        self.assertEqual(blocked["state"],"blocked")
        self.assertIn("waiting for Docker host",blocked["reason"])
        summary=q.summarize_queue(queue)
        listed=next(item for item in summary["skipped"] if item["id"]=="blocked-top")
        self.assertIn("waiting for Docker host",listed["reason"])
        self.assertEqual([item["id"] for item in summary["top_three"]],["open-lower"])

    def test_cycle_moves_entry_to_done_with_passing_capability_check_and_evidence_reference(self):
        self.write_queue([entry("task-a",9,2),entry("task-b",7,1)])
        seen={}
        evidence_ref=dict(record_id="a"*32,session_id="a"*32,bundle_sha256="b"*64,
                          chain_index=0,signed=True,signature_algorithm="ed25519",key_id="c"*64)
        def fake_cycle(item,context):
            seen["entry"]=copy.deepcopy(item);seen["context"]=dict(context)
            during=q.load_queue(self.state)
            seen["during"]=next(row["state"] for row in during["entries"] if row["id"]=="task-a")
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed"},evidence_ref=evidence_ref)
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"done")
        self.assertEqual(result["entry_id"],"task-a")
        self.assertEqual(seen["entry"]["state"],"active")
        self.assertEqual(seen["during"],"active")
        self.assertEqual(seen["context"]["state"],str(self.state.resolve()))
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-a")
        self.assertEqual(row["state"],"done")
        self.assertEqual(row["reason"],"capability check passed")
        self.assertEqual(row["evidence_ref"]["record_id"],"a"*32)
        self.assertEqual(row["evidence_ref"]["bundle_sha256"],"b"*64)
        self.assertEqual(row["evidence_ref"]["chain_index"],0)
        self.assertEqual(row["evidence_ref"]["signature_status"],"pending")
        self.assertEqual(row["result"]["phase"],"completed")
        self.assertTrue(row["capability_check_result"]["passed"])
        self.assertIn("capability check ok",row["capability_output"])
        self.assertEqual(row["finished_at"],2_000_000_000)
        self.assertEqual(saved["last_run"]["entry_id"],"task-a")
        self.assertEqual(saved["last_run"]["state"],"done")
        self.assertEqual(saved["last_run"]["evidence_ref"]["record_id"],"a"*32)
        other=next(item for item in saved["entries"] if item["id"]=="task-b")
        self.assertEqual(other["state"],"open")

    def test_completed_cycle_without_passing_capability_check_moves_to_attempted(self):
        self.write_queue([entry("task-no-pass",9,2,capability_check=list(FAIL_CHECK))])
        evidence_ref=dict(record_id="a"*32,session_id="a"*32,bundle_sha256="b"*64,
                          chain_index=0,signed=True,signature_algorithm="ed25519",key_id="c"*64)
        def fake_cycle(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed"},evidence_ref=evidence_ref)
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"attempted")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-no-pass")
        self.assertEqual(row["state"],"attempted")
        self.assertNotEqual(row["state"],"done")
        self.assertIn("capability check failed",row["reason"])
        self.assertEqual(row["evidence_ref"]["record_id"],"a"*32)
        check=row["capability_check_result"]
        self.assertFalse(check["passed"])
        self.assertEqual(check["status"],"failed")
        self.assertEqual(check["exit_code"],1)
        self.assertIn("capability gap still open",check["output"])
        self.assertIn("capability gap still open",row["capability_output"])
        self.assertEqual(saved["last_run"]["state"],"attempted")
        log=q.load_run_log(self.state)
        self.assertEqual(log[0]["outcome"],"attempted")
        self.assertFalse(log[0]["capability_check_result"]["passed"])

    def test_no_reproduced_public_defect_without_passing_check_moves_to_attempted(self):
        self.write_queue([entry("task-no-change",9,2,capability_check=list(FAIL_CHECK))])
        evidence_ref=dict(record_id="d"*32,session_id="d"*32,bundle_sha256="e"*64,chain_index=0)
        def fake_cycle(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed","status":"no_reproduced_public_defect"},
                        evidence_ref=evidence_ref)
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"attempted")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-no-change")
        self.assertEqual(row["state"],"attempted")
        self.assertFalse(row["capability_check_result"]["passed"])
        self.assertIn("no_reproduced_public_defect",row["reason"])
        self.assertEqual(row["evidence_ref"]["record_id"],"d"*32)
        self.assertEqual(saved["last_run"]["state"],"attempted")

    def test_no_reproduced_public_defect_with_passing_check_can_set_done(self):
        self.write_queue([entry("task-no-change-pass",9,2)])
        evidence_ref=dict(record_id="e"*32,session_id="e"*32,bundle_sha256="f"*64,chain_index=0)
        def fake_cycle(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed","status":"no_reproduced_public_defect"},
                        evidence_ref=evidence_ref)
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"done")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-no-change-pass")
        self.assertEqual(row["state"],"done")
        self.assertEqual(row["reason"],"capability check passed")
        self.assertTrue(row["capability_check_result"]["passed"])
        self.assertEqual(row["evidence_ref"]["record_id"],"e"*32)
        self.assertEqual(saved["last_run"]["state"],"done")

    def test_passing_capability_check_sets_done_with_output(self):
        check=[sys.executable,"-B","-c","print('capability output marker 100')"]
        self.write_queue([entry("task-pass",9,2,capability_check=check)])
        def fake_cycle(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed"},
                        evidence_ref=dict(record_id="f"*32,chain_index=0))
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"done")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-pass")
        self.assertEqual(row["state"],"done")
        self.assertEqual(row["reason"],"capability check passed")
        check_result=row["capability_check_result"]
        self.assertTrue(check_result["passed"])
        self.assertEqual(check_result["exit_code"],0)
        self.assertIn("capability output marker 100",check_result["output"])
        self.assertIn("capability output marker 100",row["capability_output"])
        self.assertTrue(row["capability_passed"])
        log=q.load_run_log(self.state)
        self.assertEqual(log[0]["outcome"],"done")
        self.assertTrue(log[0]["capability_check_result"]["passed"])
        self.assertIn("capability output marker 100",log[0]["capability_check_result"]["output"])
        self.assertIn("capability output marker 100",log[0]["entry"]["capability_output"])

    def test_reopened_entry_keeps_prior_evidence_as_prior_attempt(self):
        evidence_ref=dict(record_id="a"*32,session_id="a"*32,bundle_sha256="b"*64,
                          chain_index=0,signed=True,signature_algorithm="ed25519",
                          key_id="c"*64,signature_status="valid")
        self.write_queue([entry("task-reopen",9,2,state="done",
                                reason="capability check passed",evidence_ref=evidence_ref,
                                result={"phase":"completed"},
                                capability_check_result={"passed":True,"output":"ok"},
                                capability_output="ok",capability_passed=True)])
        reopened=q.reopen_entry(self.state,"task-reopen",reason="capability check needs review",
                                now=2_100_000_000)
        self.assertEqual(reopened["state"],"open")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-reopen")
        self.assertEqual(row["state"],"open")
        self.assertEqual(row["reason"],"capability check needs review")
        self.assertEqual(row["reopened_at"],2_100_000_000)
        self.assertEqual(row["evidence_ref"]["record_id"],"a"*32)
        self.assertEqual(row["evidence_ref"]["bundle_sha256"],"b"*64)
        self.assertNotIn("capability_check_result",row)
        self.assertEqual(len(row["prior_attempts"]),1)
        prior=row["prior_attempts"][0]
        self.assertEqual(prior["state"],"done")
        self.assertEqual(prior["reason"],"capability check passed")
        self.assertEqual(prior["evidence_ref"]["record_id"],"a"*32)
        self.assertEqual(prior["evidence_ref"]["bundle_sha256"],"b"*64)
        self.assertEqual(prior["result"]["phase"],"completed")
        self.assertEqual(saved["last_reopen"]["entry_id"],"task-reopen")

    def test_recorded_reference_reports_verified_status(self):
        session="a"*32
        evidence_dir=self.state/"evidence";evidence_dir.mkdir()
        (evidence_dir/(session+".json")).write_text("{}\n")
        self.write_queue([entry("task-verify",9,2)])
        ref=dict(record_id=session,session_id=session,bundle_file="evidence/"+session+".json",
                 bundle_sha256="b"*64,chain_index=0,signed=True,
                 signature_algorithm="ed25519",key_id="d"*64,signature_status="unavailable")
        def fake_cycle(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed"},evidence_ref=ref)
        verified=dict(valid=True,signature_status="valid",chain_status="valid",chain_length=1,
                      keyed=True,unkeyed=False,signature_algorithm="ed25519",key_id="d"*64)
        with patch.object(q.evidence,"verify_bundle",return_value=verified) as check:
            result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertTrue(check.called)
        self.assertEqual(result["status"],"done")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-verify")
        self.assertEqual(row["evidence_ref"]["signature_status"],"valid")
        self.assertEqual(row["evidence_ref"]["chain_status"],"valid")
        self.assertEqual(row["evidence_ref"]["chain_length"],1)
        self.assertEqual(row["evidence_ref"]["verification"],"verified")
        self.assertEqual(saved["last_run"]["evidence_ref"]["signature_status"],"valid")
        log=q.load_run_log(self.state)
        self.assertEqual(log[0]["evidence_ref"]["signature_status"],"valid")
        self.assertEqual(log[0]["evidence_ref"]["verification"],"verified")

    def test_recorded_reference_marks_unverified_bundle_pending(self):
        self.write_queue([entry("task-pending",9,2)])
        ref=dict(record_id="a"*32,session_id="a"*32,bundle_sha256="b"*64,
                 chain_index=0,signed=True,signature_algorithm="ed25519",
                 key_id="d"*64,signature_status="unavailable")
        def fake_cycle(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed"},evidence_ref=ref)
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"done")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-pending")
        self.assertEqual(row["evidence_ref"]["signature_status"],"pending")
        self.assertEqual(row["evidence_ref"]["verification"],"pending")
        self.assertIn("not available",row["evidence_ref"]["verification_reason"])

    def test_cycle_failure_moves_entry_to_blocked_with_reason(self):
        self.write_queue([entry("task-failure",9,2)])
        def failing_cycle(item,context):
            raise RuntimeError("probe failed clearly")
        result=q.run_next(self.state,self.conf,runner=failing_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"blocked")
        self.assertIn("probe failed clearly",result["reason"])
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-failure")
        self.assertEqual(row["state"],"blocked")
        self.assertIn("probe failed clearly",row["blocked_reason"])
        self.assertIn("probe failed clearly",row["reason"])
        self.assertIsNone(row["evidence_ref"])
        self.assertEqual(saved["last_run"]["state"],"blocked")

    def test_guardrail_failure_refuses_and_records_why(self):
        q.seed_queue(self.state)
        (self.state/"pause").touch()
        called=[]
        def fake_cycle(item,context):
            called.append(item["id"])
            return dict(status="completed")
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"refused")
        self.assertEqual(called,[])
        self.assertTrue(result["reason"].startswith("guardrail:"))
        self.assertIn("pause",result["reason"])
        self.assertEqual(result["entry_id"],"live-docker-run")
        saved=q.load_queue(self.state)
        self.assertEqual(saved["last_refusal"]["reason"],result["reason"])
        self.assertEqual(saved["last_refusal"]["entry_id"],"live-docker-run")
        row=next(item for item in saved["entries"] if item["id"]=="live-docker-run")
        self.assertEqual(row["state"],"open")
        self.assertEqual(row["last_refusal"]["reason"],result["reason"])
        self.assertNotIn("last_run",saved)

    def test_cli_guardrail_failure_refuses_records_and_returns_nonzero(self):
        state=self.root/"state-cli";state.mkdir()
        repo=self.root/"repo-cli";repo.mkdir()
        conf=self.root/"supervisor-cli.json"
        self.write_config(conf,dict(self.config,repo=str(repo),state=str(state)))
        q.seed_queue(state);(state/"pause").touch()
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=q.main(["run","--state",str(state),"--config",str(conf)])
        self.assertEqual(rc,2)
        text=out.getvalue()
        self.assertTrue(text.startswith("WORK_QUEUE_REFUSED "))
        payload=json.loads(text.split("WORK_QUEUE_REFUSED ",1)[1])
        self.assertEqual(payload["status"],"refused")
        self.assertIn("pause",payload["reason"])
        saved=q.load_queue(state)
        self.assertEqual(saved["last_refusal"]["reason"],payload["reason"])
        self.assertEqual(saved["entries"][0]["state"],"open")

    def test_summary_lists_top_three_with_reasons(self):
        q.seed_queue(self.state)
        summary=q.summarize(self.state)
        self.assertEqual(summary["format"],q.SUMMARY_FORMAT)
        self.assertEqual(summary["queue_file"],"work-queue.json")
        self.assertEqual(summary["risk_threshold"],q.MAX_ACCEPTABLE_RISK)
        self.assertEqual(len(summary["entries"]),6)
        self.assertEqual(len(summary["top_three"]),3)
        self.assertEqual([row["id"] for row in summary["top_three"]],
                         ["live-docker-run","old-store-migration","non-loopback-live-tls"])
        self.assertEqual([row["rank"] for row in summary["top_three"]],[1,2,3])
        for row in summary["top_three"]:
            self.assertIn("impact",row["why"])
            self.assertIn("risk",row["why"])
            self.assertIn("acceptable risk 5",row["why"])
        self.assertEqual(summary["top_three"],summary["top_picks"])
        self.assertEqual(summary["top_three"],summary["next_picks"])
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=q.main(["summary","--state",str(self.state)])
        self.assertEqual(rc,0)
        text=out.getvalue()
        self.assertTrue(text.startswith("WORK_QUEUE_SUMMARY "))
        printed=json.loads(text.split("WORK_QUEUE_SUMMARY ",1)[1])
        self.assertEqual([row["id"] for row in printed["top_three"]],
                         ["live-docker-run","old-store-migration","non-loopback-live-tls"])
        self.assertTrue(all(row.get("why") for row in printed["top_three"]))

    def test_summary_seeds_missing_queue_and_shows_seed_picks(self):
        fresh=self.root/"fresh-state"
        summary=q.summarize(fresh)
        self.assertTrue((fresh/"work-queue.json").is_file())
        self.assertEqual(len(summary["top_three"]),3)
        self.assertEqual(summary["top_three"][0]["id"],"live-docker-run")

    def test_strict_signing_policy_guardrail_refuses_without_key(self):
        patchmod.policy_path(self.repo).write_text(json.dumps({"format":patchmod.POLICY_FORMAT,"require_signed":True}))
        q.seed_queue(self.state)
        called=[]
        def fake_cycle(item,context):
            called.append(item["id"])
            return dict(status="completed")
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"refused")
        self.assertEqual(called,[])
        self.assertIn(supervisor.STRICT_KEY_REQUIRED,result["reason"])
        saved=q.load_queue(self.state)
        self.assertEqual(saved["last_refusal"]["reason"],result["reason"])
        self.assertEqual(saved["entries"][0]["state"],"open")

    def done_cycle(self,calls):
        def run(item,context):
            calls.append(item["id"])
            token=hashlib.sha256(item["id"].encode()).hexdigest()
            return dict(status="completed",reason="cycle done",
                        result={"phase":"completed","entry":item["id"]},
                        evidence_ref=dict(record_id=token[:32],session_id=token[:32],
                                          bundle_sha256=token[:64],chain_index=0,signed=True))
        return run

    def test_unattended_picks_entries_in_order_and_logs_each_cycle(self):
        self.write_queue([entry("first",9,2),entry("second",7,1)])
        calls=[]
        result=q.run_unattended(self.state,self.conf,runner=self.done_cycle(calls),
                                max_entries=5,max_seconds=60,now=1_700_000_000)
        self.assertEqual(calls,["first","second"])
        self.assertEqual(result["status"],"completed")
        self.assertEqual(result["stop_reason"],"no_acceptable_entry")
        self.assertEqual(result["entries_run"],2)
        self.assertEqual(result["done"],2)
        self.assertEqual(result["blocked"],0)
        self.assertEqual(result["log_file"],q.RUN_LOG_NAME)
        saved=q.load_queue(self.state)
        self.assertTrue(all(item["state"]=="done" for item in saved["entries"]))
        self.assertTrue(all(item["evidence_ref"] for item in saved["entries"]))
        self.assertEqual(saved["last_unattended"]["stop_reason"],"no_acceptable_entry")
        log=q.load_run_log(self.state)
        self.assertEqual([row["entry_id"] for row in log],["first","second"])
        self.assertEqual([row["entry"]["id"] for row in log],["first","second"])
        for row in log:
            self.assertEqual(row["format"],q.RUN_LOG_FORMAT)
            self.assertEqual(row["outcome"],"done")
            self.assertTrue(row["evidence_ref"]["record_id"])
            self.assertEqual(row["at"],1_700_000_000)
            self.assertEqual(row["time"],1_700_000_000)
            self.assertEqual(row["entry"]["state"],"done")
        self.assertEqual((self.state/q.RUN_LOG_NAME).stat().st_mode&0o777,0o600)

    def test_unattended_continues_after_attempted_and_stops_at_entry_limit(self):
        self.write_queue([entry("first",9,2,capability_check=list(FAIL_CHECK)),
                          entry("second",7,1,capability_check=list(FAIL_CHECK))])
        calls=[]
        result=q.run_unattended(self.state,self.conf,runner=self.done_cycle(calls),
                                max_entries=2,max_seconds=60,now=1_700_000_000)
        self.assertEqual(calls,["first","second"])
        self.assertEqual(result["status"],"stopped")
        self.assertEqual(result["stop_reason"],"entry_limit")
        self.assertEqual(result["entries_run"],2)
        self.assertEqual(result["attempted"],2)
        self.assertEqual(result["done"],0)
        saved=q.load_queue(self.state)
        self.assertEqual({item["id"]:item["state"] for item in saved["entries"]},
                         {"first":"attempted","second":"attempted"})
        log=q.load_run_log(self.state)
        self.assertEqual([row["entry_id"] for row in log],["first","second"])
        self.assertEqual([row["outcome"] for row in log],["attempted","attempted"])
        self.assertTrue(all(not row["capability_check_result"]["passed"] for row in log))

    def test_unattended_stops_at_entry_limit(self):
        self.write_queue([entry("first",9,2),entry("second",7,1)])
        calls=[]
        result=q.run_unattended(self.state,self.conf,runner=self.done_cycle(calls),
                                max_entries=1,max_seconds=60,now=1_700_000_000)
        self.assertEqual(calls,["first"])
        self.assertEqual(result["status"],"stopped")
        self.assertEqual(result["stop_reason"],"entry_limit")
        self.assertEqual(result["entries_run"],1)
        saved=q.load_queue(self.state)
        states={item["id"]:item["state"] for item in saved["entries"]}
        self.assertEqual(states,{"first":"done","second":"open"})
        self.assertEqual(saved["last_unattended"]["stop_reason"],"entry_limit")
        self.assertEqual(len(q.load_run_log(self.state)),1)

    def test_unattended_stops_at_time_limit(self):
        self.write_queue([entry("first",9,2),entry("second",7,1)])
        ticks=[0.0];calls=[]
        def clock():return ticks[0]
        def timed_cycle(item,context):
            calls.append(item["id"]);ticks[0]=10.0
            token=hashlib.sha256(item["id"].encode()).hexdigest()
            return dict(status="completed",reason="cycle done",
                        evidence_ref=dict(record_id=token[:32],bundle_sha256=token[:64],chain_index=0))
        result=q.run_unattended(self.state,self.conf,runner=timed_cycle,clock=clock,
                                max_entries=5,max_seconds=5,now=1_700_000_000)
        self.assertEqual(calls,["first"])
        self.assertEqual(result["status"],"stopped")
        self.assertEqual(result["stop_reason"],"time_limit")
        self.assertGreaterEqual(result["elapsed_seconds"],5)
        saved=q.load_queue(self.state)
        states={item["id"]:item["state"] for item in saved["entries"]}
        self.assertEqual(states,{"first":"done","second":"open"})
        self.assertEqual(saved["last_unattended"]["stop_reason"],"time_limit")
        self.assertIn("time limit",saved["last_unattended"]["reason"])
        self.assertEqual(len(q.load_run_log(self.state)),1)

    def test_unattended_restart_does_not_rerun_done_entry(self):
        self.write_queue([entry("first",9,2),entry("second",7,1)])
        first_calls=[]
        first=q.run_unattended(self.state,self.conf,runner=self.done_cycle(first_calls),
                               max_entries=1,max_seconds=60,now=1_700_000_000)
        self.assertEqual(first["stop_reason"],"entry_limit")
        self.assertEqual(first_calls,["first"])
        after_first=q.load_queue(self.state)
        first_entry=next(item for item in after_first["entries"] if item["id"]=="first")
        first_ref=copy.deepcopy(first_entry["evidence_ref"])
        second_calls=[]
        second=q.run_unattended(self.state,self.conf,runner=self.done_cycle(second_calls),
                                max_entries=5,max_seconds=60,now=1_700_000_100)
        self.assertEqual(second_calls,["second"])
        self.assertEqual(second["stop_reason"],"no_acceptable_entry")
        self.assertEqual(second["entries_run"],1)
        saved=q.load_queue(self.state)
        states={item["id"]:item["state"] for item in saved["entries"]}
        self.assertEqual(states,{"first":"done","second":"done"})
        first_after=next(item for item in saved["entries"] if item["id"]=="first")
        self.assertEqual(first_after["evidence_ref"],first_ref)
        log=q.load_run_log(self.state)
        self.assertEqual([row["entry_id"] for row in log],["first","second"])
        self.assertEqual([row["at"] for row in log],[1_700_000_000,1_700_000_100])

    def test_unattended_wait_cooldown_retries_same_entry(self):
        self.write_queue([entry("first",9,2)])
        now=1_700_000_000
        (self.state/"compute-budget.json").write_text(json.dumps(dict(
            date=supervisor.day(now),reserved_seconds=10,last_start=now-30)))
        calls=[];slept=[]
        result=q.run_unattended(self.state,self.conf,runner=self.done_cycle(calls),
                                max_entries=5,max_seconds=60,now=now,wait_cooldown=True,
                                sleep=lambda seconds:slept.append(seconds))
        self.assertEqual(calls,["first"])
        self.assertEqual(slept,[31.0])
        self.assertEqual(result["cooldown_waits"],1)
        self.assertIn("31",str(result["cooldown_seconds_waited"]))
        self.assertEqual(result["entries_run"],1)
        self.assertEqual(result["done"],1)
        self.assertEqual(result["stop_reason"],"no_acceptable_entry")
        saved=q.load_queue(self.state)
        self.assertEqual(saved["entries"][0]["state"],"done")
        self.assertEqual(len(q.load_run_log(self.state)),1)

    def test_unattended_stops_on_guardrail_refusal(self):
        q.seed_queue(self.state)
        (self.state/"pause").touch()
        calls=[]
        result=q.run_unattended(self.state,self.conf,runner=self.done_cycle(calls),
                                max_entries=5,max_seconds=60,now=1_700_000_000)
        self.assertEqual(calls,[])
        self.assertEqual(result["status"],"refused")
        self.assertEqual(result["stop_reason"],"guardrail_refusal")
        self.assertIn("pause",result["reason"])
        self.assertEqual(result["entries_run"],0)
        self.assertEqual(q.load_run_log(self.state),[])
        saved=q.load_queue(self.state)
        self.assertEqual(saved["last_unattended"]["stop_reason"],"guardrail_refusal")
        self.assertEqual(saved["last_refusal"]["reason"],result["reason"])

    def test_unattended_stops_at_blocked_limit(self):
        self.write_queue([entry("first",9,2),entry("second",7,1)])
        calls=[]
        def blocked_cycle(item,context):
            calls.append(item["id"])
            return dict(status="blocked",reason="probe infrastructure unavailable")
        result=q.run_unattended(self.state,self.conf,runner=blocked_cycle,
                                max_entries=5,max_seconds=60,max_blocked=1,now=1_700_000_000)
        self.assertEqual(calls,["first"])
        self.assertEqual(result["status"],"stopped")
        self.assertEqual(result["stop_reason"],"blocked_limit")
        self.assertEqual(result["blocked"],1)
        saved=q.load_queue(self.state)
        states={item["id"]:item["state"] for item in saved["entries"]}
        self.assertEqual(states,{"first":"blocked","second":"open"})
        log=q.load_run_log(self.state)
        self.assertEqual(len(log),1)
        self.assertEqual(log[0]["outcome"],"blocked")
        self.assertEqual(log[0]["entry_id"],"first")

    def test_default_runner_maps_supervisor_cycle_and_evidence_reference(self):
        self.write_queue([entry("task-default",9,2)])
        session="a"*32
        evidence_dir=self.state/"evidence";evidence_dir.mkdir()
        (evidence_dir/(session+".json")).write_text("{}\n")
        calls=[]
        def fake_supervisor(path,key_path=None,local_runner=False):
            calls.append((path,key_path,local_runner))
            supervisor.publish(self.state,"awaiting_review",reason="child_exit",exit_code=2,
                               isolation="docker",isolation_notice=None,signature_status="valid",
                               signature_algorithm="ed25519",key_id="d"*64)
            report=dict(id=session,status="verified_candidate",baseline="b"*40,
                        candidate_commit="e"*40,finished_at=2_000_000_000,
                        evidence_bundle=dict(record_id=session,session_id=session,
                                             bundle_sha256="c"*64,chain_index=0,signed=True,
                                             signature_algorithm="ed25519",key_id="d"*64,
                                             file=session+".json"))
            q.d.atomic(self.state/"last.json",report)
            return 2
        verified=dict(valid=True,signature_status="valid",chain_status="valid",chain_length=1,
                      keyed=True,unkeyed=False,signature_algorithm="ed25519",key_id="d"*64)
        with patch.object(q.supervisor,"run",side_effect=fake_supervisor), \
             patch.object(q.evidence,"verify_bundle",return_value=verified) as check:
            result=q.run_next(self.state,self.conf,now=2_000_000_000)
        self.assertTrue(check.called)
        self.assertEqual(calls,[(self.conf,None,False)])
        self.assertEqual(result["status"],"done")
        saved=q.load_queue(self.state)
        row=saved["entries"][0]
        self.assertEqual(row["state"],"done")
        self.assertEqual(row["reason"],"capability check passed")
        self.assertTrue(row["capability_check_result"]["passed"])
        self.assertEqual(row["evidence_ref"]["record_id"],session)
        self.assertEqual(row["evidence_ref"]["bundle_sha256"],"c"*64)
        self.assertEqual(row["evidence_ref"]["chain_index"],0)
        self.assertEqual(row["evidence_ref"]["bundle_file"],"evidence/"+session+".json")
        self.assertEqual(row["evidence_ref"]["signature_status"],"valid")
        self.assertEqual(row["evidence_ref"]["verification"],"verified")
        self.assertEqual(row["result"]["phase"],"awaiting_review")
        self.assertEqual(row["result"]["candidate_commit"],"e"*40)

    def write_signed_bundle(self,seed=b"S"*32):
        key=self.root/"review.key"
        ed25519.write_private_key(key,seed=seed)
        report=dict(id="c"*32,policy="selfdev-v2-review-only",baseline="a"*40,
                    rollback_commit="a"*40,component="hardware.py",status="verified_candidate",
                    finished_at=2_000_000_000,waypoint_checkpoint=3)
        bundle=evidence.write_bundle(self.state,report,key_path=key,require_signed=True)
        return key,bundle

    def test_capability_check_fails_closed_on_false_json(self):
        check=[sys.executable,"-B","-c","print('{\"passed\": false}')"]
        self.write_queue([entry("task-false-json",9,2,capability_check=check)])
        def fake_cycle(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed"},evidence_ref=None)
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"attempted")
        self.assertFalse(result["capability_check_result"]["passed"])
        self.assertEqual(result["capability_check_result"]["status"],"failed")
        self.assertEqual(result["capability_check_result"]["exit_code"],0)

    def test_service_does_not_mark_done_when_evidence_verification_fails(self):
        key,bundle=self.write_signed_bundle()
        path=self.state/"evidence"/(bundle["record_id"]+".json")
        data=json.loads(path.read_text(encoding="utf-8"));data["status"]="tampered"
        path.write_text(json.dumps(data),encoding="utf-8")
        self.write_queue([entry("task-tampered",9,2)])
        def runner(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"status":"completed"},
                        evidence_ref=dict(record_id=bundle["record_id"],session_id=bundle["record_id"],
                                          bundle_file="evidence/"+bundle["record_id"]+".json",
                                          signed=True,signature_status="unavailable"))
        result=q.run_next(self.state,self.conf,key_path=key,runner=runner,now=1000)
        ref=result.get("evidence_ref") or {}
        self.assertNotEqual(result["status"],"done")
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(ref.get("verification"),"failed")
        self.assertIn(ref.get("signature_status"),("invalid","mismatch","malformed","missing"))

    def test_claimed_valid_ref_without_bundle_is_pending(self):
        self.write_queue([entry("task-claimed",9,2)])
        def runner(item,context):
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed"},
                        evidence_ref=dict(record_id="b"*32,session_id="b"*32,
                                          signed=True,signature_status="valid"))
        result=q.run_next(self.state,self.conf,runner=runner,now=1000)
        ref=result.get("evidence_ref") or {}
        self.assertEqual(ref.get("signature_status"),"pending")
        self.assertEqual(ref.get("verification"),"pending")
        self.assertFalse((self.state/"evidence"/("b"*32+".json")).exists())

    def test_live_temp_receipt_is_not_cleaned(self):
        self.write_queue([entry("task-live-temp",9,2)])
        live=self.state/".receipt-live"
        handle=live.open("w",encoding="utf-8")
        try:
            handle.write("partial");handle.flush()
            result=q.recover_stale_active(self.state,now=int(time.time()))
            exists=live.exists()
        finally:
            handle.close()
        self.assertTrue(exists)
        self.assertNotIn(".receipt-live",result.get("cleaned_temp_receipts") or [])

    def test_recovery_leaves_active_entry_alone_while_heartbeat_alive(self):
        self.write_queue([entry("task-live",9,2,state="active",started_at=1_700_000_000)])
        heartbeat=dict(format=q.SERVICE_HEARTBEAT_FORMAT,alive=True,status="running",
                       pid=os.getpid(),started_at=1_700_000_000,current_entry="task-live",
                       current_entry_id="task-live",entry_id="task-live",stop_reason=None,
                       time=1_700_000_000,updated_at=1_700_000_000,heartbeat_at=1_700_000_000)
        q.write_service_heartbeat(self.state,heartbeat)
        result=q.recover_stale_active(self.state,now=1_700_000_100)
        row=next(item for item in q.load_queue(self.state)["entries"] if item["id"]=="task-live")
        self.assertEqual(result.get("reopened"),0)
        self.assertEqual(row["state"],"active")

    def test_same_second_old_done_row_does_not_finalize_new_attempt(self):
        started=1_700_000_000
        self.write_queue([entry("task-old",9,2,state="active",started_at=started)])
        q.append_run_log(self.state,"task-old",{"id":"task-old","title":"Old row task"},
                         "done",None,{"phase":"completed"},"old done row",started)
        result=q.recover_stale_active(self.state,now=started+100)
        row=next(item for item in q.load_queue(self.state)["entries"] if item["id"]=="task-old")
        self.assertEqual(result.get("finalized"),0)
        self.assertEqual(row["state"],"open")

    def test_capability_timeout_kills_grandchild(self):
        marker=self.root/"grandchild-survived.txt"
        grandchild=self.root/"grandchild.py"
        grandchild.write_text("import time\nfrom pathlib import Path\n"
                              "time.sleep(0.8)\nPath(%r).write_text('GRANDCHILD_SURVIVED')\n" % str(marker),
                              encoding="utf-8")
        parent=self.root/"parent.py"
        parent.write_text("import subprocess,sys,time\n"
                          "subprocess.Popen([sys.executable,'-B',%r],stdin=subprocess.DEVNULL,"
                          "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n"
                          "print('parent-started',flush=True)\n"
                          "time.sleep(5)\n" % str(grandchild),encoding="utf-8")
        result=q.run_capability_check(
            {"id":"audit-timeout","capability_check":{
                "command":[sys.executable,"-B",str(parent)],"timeout":0.5,"cwd":"state"}},
            {"state":str(self.state),"config_path":str(self.root/"missing-supervisor.json")},
            now=1_700_000_000)
        time.sleep(1.0)
        self.assertEqual(result.get("status"),"timeout")
        self.assertFalse(marker.exists())

    def test_queue_save_and_load_share_byte_bound(self):
        base_entry=entry("task-size",9,2,padding="")
        base_queue={"format":q.QUEUE_FORMAT,"entries":[base_entry]}
        normalized=q._validate_queue(base_queue)
        base_len=len((q.d.canonical(normalized)+"\n").encode("utf-8"))
        pad_len=q.MAX_QUEUE_BYTES-base_len-64
        self.assertGreater(pad_len,2*1024*1024)
        below=q._validate_queue({"format":q.QUEUE_FORMAT,
                                 "entries":[entry("task-size",9,2,padding="x"*pad_len)]})
        q.save_queue(self.state,below)
        loaded=q.load_queue(self.state)
        self.assertEqual(len(loaded["entries"][0]["padding"]),pad_len)
        before=q.queue_path(self.state).read_bytes()
        above={"format":q.QUEUE_FORMAT,"entries":[entry("task-size",9,2,padding="x"*(pad_len+256))]}
        with self.assertRaisesRegex(ValueError,"too large"):
            q.save_queue(self.state,above)
        self.assertEqual(q.queue_path(self.state).read_bytes(),before)
        self.assertEqual(q.load_queue(self.state)["entries"][0]["id"],"task-size")

    def test_budget_invalid_calendar_date_is_malformed(self):
        ledger_path=self.state/"compute-budget.json"
        config={"session_seconds":180,"daily_seconds":360}
        now=1_700_000_000
        for bad in ("0000-00-00","2024-02-30"):
            ledger_path.write_text(json.dumps({"date":bad,"reserved_seconds":0,"last_start":0}),
                                   encoding="utf-8")
            self.assertEqual(q._budget_guardrail(self.state,config,now),
                             "guardrail: compute budget ledger malformed")
            self.assertEqual(q._budget_ledger_problem(self.state,config,now),
                             "compute budget ledger malformed")

class QueueServiceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/"state";self.state.mkdir()
        self.repo=self.root/"repo";self.repo.mkdir()
        self.conf=self.root/"supervisor.json"
        self.config=dict(format=supervisor.FORMAT,enabled=True,repo=str(self.repo),state=str(self.state),
                         profile="laptop",session_seconds=180,daily_seconds=360,cycles=1)
        self.write_config()

    def write_config(self,path=None,config=None):
        path=self.conf if path is None else path
        config=self.config if config is None else config
        path.write_text(json.dumps(config));path.chmod(0o600)

    def write_queue(self,entries):
        return q.save_queue(self.state,dict(format=q.QUEUE_FORMAT,entries=entries))

    def done_cycle(self,calls):
        def run(item,context):
            calls.append(item["id"])
            token=hashlib.sha256(item["id"].encode()).hexdigest()
            return dict(status="completed",reason="cycle done",
                        result={"phase":"completed","entry":item["id"]},
                        evidence_ref=dict(record_id=token[:32],session_id=token[:32],
                                          bundle_sha256=token[:64],chain_index=0,signed=True))
        return run

    def test_service_loop_runs_entries_and_writes_heartbeat(self):
        self.write_queue([entry("first",9,2),entry("second",7,1),entry("third",5,1)])
        calls=[];slept=[];seen=[]
        done=self.done_cycle(calls)
        def runner(item,context):
            seen.append(q.load_service_heartbeat(self.state))
            return done(item,context)
        result=q.run_service(self.state,self.conf,runner=runner,max_runs=2,
                             now=1_700_000_000,sleep=lambda seconds:slept.append(seconds))
        self.assertEqual(calls,["first","second"])
        self.assertEqual(result["status"],"stopped")
        self.assertEqual(result["stop_reason"],"run_limit")
        self.assertEqual(result["runs_this_start"],2)
        self.assertEqual(result["done"],2)
        self.assertEqual(slept,[60.0])
        self.assertEqual([hb["alive"] for hb in seen],[True,True])
        self.assertEqual(seen[0]["status"],"running")
        self.assertEqual(seen[0]["current_entry"],"first")
        self.assertEqual(seen[1]["current_entry"],"second")
        self.assertEqual(seen[1]["last_outcome"],"done")
        self.assertEqual(seen[1]["last_work_at"],1_700_000_000)
        self.assertEqual(seen[1]["next_planned_run"],1_700_000_061)
        heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(heartbeat["format"],q.SERVICE_HEARTBEAT_FORMAT)
        self.assertEqual(heartbeat["alive"],False)
        self.assertEqual(heartbeat["status"],"stopped")
        self.assertEqual(heartbeat["stop_reason"],"run_limit")
        self.assertIsNone(heartbeat["current_entry"])
        self.assertEqual(heartbeat["last_outcome"],"done")
        self.assertEqual(heartbeat["last_entry_id"],"second")
        self.assertEqual(heartbeat["last_work_at"],1_700_000_061)
        self.assertIsInstance(heartbeat["time"],int)
        self.assertIsNone(heartbeat["next_planned_run"])
        self.assertEqual(heartbeat["resume_point"]["entry_id"],"third")
        self.assertEqual(heartbeat["resume_entry_id"],"third")
        self.assertEqual(heartbeat["runs_this_start"],2)
        self.assertEqual((self.state/q.SERVICE_HEARTBEAT_NAME).stat().st_mode&0o777,0o600)
        log=q.load_run_log(self.state)
        self.assertEqual([row["entry_id"] for row in log],["first","second"])
        saved=q.load_queue(self.state)
        self.assertEqual({item["id"]:item["state"] for item in saved["entries"]},
                         {"first":"done","second":"done","third":"open"})

    def test_service_cooldown_refusal_waits_and_continues(self):
        self.write_queue([entry("first",9,2)])
        now=1_700_000_000
        (self.state/"compute-budget.json").write_text(json.dumps(dict(
            date=supervisor.day(now),reserved_seconds=10,last_start=now-30)))
        calls=[];slept=[]
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),max_runs=1,
                             now=now,sleep=lambda seconds:slept.append(seconds))
        self.assertEqual(calls,["first"])
        self.assertEqual(slept,[31.0])
        self.assertEqual(result["stop_reason"],"no_acceptable_entry")
        self.assertEqual(result["done"],1)
        self.assertEqual(result["refusals_total"],1)
        self.assertEqual(result["cooldown_waits"],1)
        self.assertEqual(result["refusal_waits"],0)
        self.assertIn("compute cooldown active",result["refusals"][0]["reason"])
        self.assertEqual(result["refusals"][0]["wait_seconds"],31.0)
        saved=q.load_queue(self.state)
        self.assertIn("compute cooldown active",saved["last_refusal"]["reason"])
        self.assertEqual(saved["entries"][0]["state"],"done")
        heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(heartbeat["stop_reason"],"no_acceptable_entry")
        self.assertEqual(heartbeat["last_outcome"],"done")
        self.assertEqual(heartbeat["last_refusal"]["wait_seconds"],31.0)
        log=q.load_run_log(self.state)
        self.assertEqual(len(log),1)
        self.assertEqual(log[0]["entry_id"],"first")

    def test_service_other_guardrail_refusal_is_recorded_then_waits_and_continues(self):
        self.write_queue([entry("first",9,2)])
        pause=self.state/"pause";pause.touch()
        calls=[];slept=[]
        def sleeper(seconds):
            slept.append(seconds);pause.unlink()
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),max_runs=1,
                             now=1_700_000_000,refusal_wait=5,sleep=sleeper)
        self.assertEqual(calls,["first"])
        self.assertEqual(slept,[5.0])
        self.assertEqual(result["refusals_total"],1)
        self.assertEqual(result["refusal_waits"],1)
        self.assertEqual(result["cooldown_waits"],0)
        self.assertIn("pause marker",result["refusals"][0]["reason"])
        self.assertEqual(result["refusals"][0]["wait_seconds"],5.0)
        saved=q.load_queue(self.state)
        self.assertIn("pause marker",saved["last_refusal"]["reason"])
        self.assertEqual(saved["entries"][0]["state"],"done")
        self.assertEqual(q.load_service_heartbeat(self.state)["last_outcome"],"done")

    def test_service_stop_file_ends_loop_cleanly_during_cooldown_wait(self):
        self.write_queue([entry("first",9,2),entry("second",7,1)])
        calls=[];slept=[];stop_file=self.state/q.SERVICE_STOP_NAME
        def sleeper(seconds):
            slept.append(seconds);stop_file.write_text("owner stop\n")
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),max_runs=5,
                             now=1_700_000_000,sleep=sleeper)
        self.assertEqual(calls,["first"])
        self.assertEqual(slept,[60.0])
        self.assertEqual(result["status"],"stopped")
        self.assertEqual(result["stop_reason"],"stop_file")
        self.assertEqual(result["exit_reason"],"stop_file")
        self.assertIn("owner stop",result["reason"])
        self.assertEqual(result["entries_run"],1)
        heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(heartbeat["alive"],False)
        self.assertEqual(heartbeat["status"],"stopped")
        self.assertEqual(heartbeat["stop_reason"],"stop_file")
        self.assertIsNone(heartbeat["current_entry"])
        self.assertEqual(heartbeat["resume_point"]["entry_id"],"second")
        self.assertEqual(heartbeat["last_outcome"],"done")
        saved=q.load_queue(self.state)
        self.assertEqual({item["id"]:item["state"] for item in saved["entries"]},
                         {"first":"done","second":"open"})
        self.assertEqual(len(q.load_run_log(self.state)),1)

    def test_service_restart_does_not_rerun_done_entry_and_shows_resume_point(self):
        self.write_queue([entry("first",9,2),entry("second",7,1),entry("third",5,1)])
        first_calls=[]
        first=q.run_service(self.state,self.conf,runner=self.done_cycle(first_calls),
                            max_runs=1,now=1_700_000_000,sleep=lambda seconds:None)
        self.assertEqual(first_calls,["first"])
        self.assertEqual(first["stop_reason"],"run_limit")
        first_heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(first_heartbeat["resume_point"]["entry_id"],"second")
        saved=q.load_queue(self.state)
        first_row=next(item for item in saved["entries"] if item["id"]=="first")
        first_ref=copy.deepcopy(first_row["evidence_ref"])
        second_calls=[]
        second=q.run_service(self.state,self.conf,runner=self.done_cycle(second_calls),
                             max_runs=1,now=1_700_000_100,sleep=lambda seconds:None)
        self.assertEqual(second_calls,["second"])
        self.assertEqual(second["stop_reason"],"run_limit")
        self.assertEqual(second["resumed_from_entry_id"],"first")
        second_heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(second_heartbeat["resumed_from_entry_id"],"first")
        self.assertEqual(second_heartbeat["previous_session_stop_reason"],"run_limit")
        self.assertEqual(second_heartbeat["last_outcome"],"done")
        self.assertEqual(second_heartbeat["last_entry_id"],"second")
        self.assertEqual(second_heartbeat["resume_point"]["entry_id"],"third")
        self.assertEqual(second_heartbeat["last_work_at"],1_700_000_100)
        saved=q.load_queue(self.state)
        self.assertEqual({item["id"]:item["state"] for item in saved["entries"]},
                         {"first":"done","second":"done","third":"open"})
        first_after=next(item for item in saved["entries"] if item["id"]=="first")
        self.assertEqual(first_after["evidence_ref"],first_ref)
        log=q.load_run_log(self.state)
        self.assertEqual([row["entry_id"] for row in log],["first","second"])

    def test_service_daily_limit_stops_and_persists_across_restart(self):
        self.write_queue([entry("first",9,2),entry("second",7,1)])
        calls=[]
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),
                             max_runs=5,daily_limit=1,now=1_700_000_000,
                             sleep=lambda seconds:None)
        self.assertEqual(calls,["first"])
        self.assertEqual(result["stop_reason"],"daily_limit")
        self.assertEqual(result["done"],1)
        self.assertEqual(result["runs_today"],1)
        heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(heartbeat["stop_reason"],"daily_limit")
        self.assertEqual(heartbeat["runs_today"],1)
        self.assertEqual(heartbeat["daily_limit"],1)
        self.assertEqual(heartbeat["resume_point"]["entry_id"],"second")
        second_calls=[]
        second=q.run_service(self.state,self.conf,runner=self.done_cycle(second_calls),
                             max_runs=5,daily_limit=1,now=1_700_000_100,
                             sleep=lambda seconds:None)
        self.assertEqual(second_calls,[])
        self.assertEqual(second["stop_reason"],"daily_limit")
        self.assertEqual(second["entries_run"],0)
        saved=q.load_queue(self.state)
        self.assertEqual({item["id"]:item["state"] for item in saved["entries"]},
                         {"first":"done","second":"open"})
        self.assertEqual(len(q.load_run_log(self.state)),1)

    def test_service_broken_state_refuses_to_start_and_says_why(self):
        check=q.service_self_check(self.state,self.conf,now=1_700_000_000)
        self.assertFalse(check["ok"])
        self.assertEqual(check["check"],"queue")
        self.assertIn("work queue missing",check["reason"])
        calls=[]
        refused=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),
                              max_runs=1,now=1_700_000_000,sleep=lambda seconds:None)
        self.assertEqual(calls,[])
        self.assertEqual(refused["status"],"refused")
        self.assertEqual(refused["code"],"service_self_check_failed")
        self.assertEqual(refused["check"],"queue")
        self.assertIn("work queue missing",refused["reason"])
        self.assertFalse((self.state/q.SERVICE_HEARTBEAT_NAME).exists())
        self.write_queue([entry("first",9,2)])
        valid=q.service_self_check(self.state,self.conf,now=1_700_000_000)
        self.assertTrue(valid["ok"],valid["reason"])
        self.assertEqual(set(valid["checks"]),{"config","key","state","queue","budget"})
        self.assertTrue(all(item["ok"] for item in valid["checks"].values()))
        bad_budget=self.state/"compute-budget.json"
        bad_budget.write_text("{not json")
        check=q.service_self_check(self.state,self.conf,now=1_700_000_000)
        self.assertFalse(check["ok"])
        self.assertEqual(check["check"],"budget")
        self.assertIn("budget",check["reason"])
        bad_budget.write_text(json.dumps(dict(date=supervisor.day(1_700_000_000),
                                              reserved_seconds=999999,last_start=1)))
        check=q.service_self_check(self.state,self.conf,now=1_700_000_000)
        self.assertFalse(check["ok"])
        self.assertEqual(check["check"],"budget")
        bad_budget.unlink()
        patchmod.policy_path(self.repo).write_text(json.dumps(
            {"format":patchmod.POLICY_FORMAT,"require_signed":True}))
        check=q.service_self_check(self.state,self.conf,now=1_700_000_000)
        self.assertFalse(check["ok"])
        self.assertEqual(check["check"],"key")
        self.assertIn(supervisor.STRICT_KEY_REQUIRED,check["reason"])
        patchmod.policy_path(self.repo).unlink()
        self.write_config()
        bad_conf=self.root/"bad-supervisor.json"
        bad_conf.write_text("{broken");bad_conf.chmod(0o600)
        check=q.service_self_check(self.state,bad_conf,now=1_700_000_000)
        self.assertFalse(check["ok"])
        self.assertEqual(check["check"],"config")
        self.assertIn("configuration invalid",check["reason"])
        missing_state=self.root/"missing-state"
        missing_conf=self.root/"missing-state-supervisor.json"
        self.write_config(missing_conf,dict(self.config,state=str(missing_state)))
        check=q.service_self_check(missing_state,missing_conf,now=1_700_000_000)
        self.assertFalse(check["ok"])
        self.assertEqual(check["check"],"state")
        self.assertIn("state",check["reason"])
        q.queue_path(self.state).write_text("{broken")
        check=q.service_self_check(self.state,self.conf,now=1_700_000_000)
        self.assertFalse(check["ok"])
        self.assertEqual(check["check"],"queue")
        self.assertIn("unreadable or malformed",check["reason"])

    def test_service_cli_prints_payload_and_refuses_broken_state(self):
        missing=self.root/"cli-state";missing.mkdir()
        missing_conf=self.root/"cli-supervisor.json"
        self.write_config(missing_conf,dict(self.config,state=str(missing)))
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=q.main(["service","--state",str(missing),"--config",str(missing_conf)])
        self.assertEqual(rc,2)
        text=out.getvalue()
        self.assertTrue(text.startswith("WORK_QUEUE_SERVICE_REFUSED "))
        payload=json.loads(text.split("WORK_QUEUE_SERVICE_REFUSED ",1)[1])
        self.assertEqual(payload["status"],"refused")
        self.assertEqual(payload["check"],"queue")
        self.assertIn("work queue missing",payload["reason"])
        self.write_queue([entry("first",9,2)])
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=q.main(["service","--state",str(missing),"--config",str(missing_conf),
                       "--review-key",str(self.root/"no-key"),"--max-runs","1"])
        self.assertEqual(rc,2)
        text=out.getvalue()
        self.assertTrue(text.startswith("WORK_QUEUE_SERVICE_REFUSED "))
        payload=json.loads(text.split("WORK_QUEUE_SERVICE_REFUSED ",1)[1])
        self.assertEqual(payload["check"],"key")
        self.assertIn("signing key unreadable",payload["reason"])

    def test_recover_stale_active_reopens_entry_cleans_temp_receipts_and_runs_once(self):
        self.write_queue([entry("first",9,2,state="active",started_at=1_700_000_000,
                                reason="cycle started before crash")])
        receipt=self.state/".receipt-stale"
        receipt.write_text("half written")
        os.utime(receipt,(1_699_999_000,1_699_999_000))
        evidence_dir=self.state/"evidence";evidence_dir.mkdir()
        evidence_receipt=evidence_dir/".receipt-evidence"
        evidence_receipt.write_text("half written evidence")
        os.utime(evidence_receipt,(1_699_999_000,1_699_999_000))
        calls=[]
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),max_runs=1,
                             now=1_700_000_100,sleep=lambda seconds:None)
        self.assertEqual(calls,["first"])
        self.assertEqual(result["status"],"stopped")
        self.assertEqual(result["done"],1)
        self.assertEqual(result["crash_recovery"]["recovered"],1)
        self.assertEqual(result["crash_recovery"]["reopened"],1)
        self.assertIn(".receipt-stale",result["crash_recovery"]["cleaned_temp_receipts"])
        self.assertIn("evidence/.receipt-evidence",result["crash_recovery"]["cleaned_temp_receipts"])
        self.assertFalse(receipt.exists())
        self.assertFalse(evidence_receipt.exists())
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="first")
        self.assertEqual(row["state"],"done")
        self.assertTrue(row["prior_attempts"])
        self.assertEqual(row["prior_attempts"][-1]["state"],"active")
        self.assertEqual(row["recovery_reason"],"recovered stale active entry after interrupted active cycle")
        log=q.load_run_log(self.state)
        self.assertEqual([item["entry_id"] for item in log],["first"])
        self.assertEqual(log[0]["outcome"],"done")
        self.assertEqual(saved["last_recovery"]["reopened"],1)

    def test_recover_active_with_completed_run_log_entry_is_finalized_without_rerun(self):
        self.write_queue([entry("first",9,2,state="active",started_at=1_700_000_000)])
        token="a"*32
        q.append_run_log(self.state,"first",entry("first",9,2),"done",
                         dict(record_id=token,session_id=token,bundle_sha256="b"*64,
                              chain_index=0,bundle_file="evidence/"+token+".json",
                              signature_status="valid",verification="verified"),
                         {"phase":"completed"},"capability check passed",1_700_000_050,
                         capability_check_result={"passed":True,"output":"ok","status":"passed"})
        calls=[]
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),max_runs=1,
                             now=1_700_000_100,sleep=lambda seconds:None)
        self.assertEqual(calls,[])
        self.assertEqual(result["crash_recovery"]["finalized"],1)
        self.assertEqual(result["crash_recovery"]["reopened"],0)
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="first")
        self.assertEqual(row["state"],"done")
        self.assertEqual(row["reason"],"capability check passed")
        self.assertEqual(row["recovery_reason"],"recovered completed run-log row after interrupted active cycle")
        self.assertEqual(len(q.load_run_log(self.state)),1)
        self.assertEqual(saved["last_recovery"]["finalized"],1)


    def test_stale_last_json_is_not_attached_to_new_cycle(self):
        key=self.root/"review.key"
        ed25519.write_private_key(key,seed=b"S"*32)
        report=dict(id="d"*32,policy="selfdev-v2-review-only",baseline="a"*40,
                    rollback_commit="a"*40,component="hardware.py",status="verified_candidate",
                    finished_at=2_000_000_000,waypoint_checkpoint=3)
        bundle=evidence.write_bundle(self.state,report,key_path=key,require_signed=True)
        (self.state/"last.json").write_text(
            json.dumps({"id":bundle["record_id"],"evidence_bundle":bundle}),encoding="utf-8")
        self.write_queue([entry("entry-stale",9,2)])
        def runner(item,context):
            return {"status":"completed","reason":"cycle completed","result":{"status":"completed"}}
        result=q.run_next(self.state,self.conf,key_path=key,runner=runner,now=1000)
        ref=result.get("evidence_ref") or {}
        self.assertEqual(result["status"],"done")
        self.assertNotEqual(ref.get("record_id"),bundle["record_id"])
        self.assertNotEqual(ref.get("verification"),"verified")
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="entry-stale")
        self.assertNotEqual((row.get("evidence_ref") or {}).get("record_id"),bundle["record_id"])

    def test_service_does_not_reopen_entry_with_live_heartbeat(self):
        self.write_queue([entry("entry-a",9,2,state="active",started_at=100)])
        heartbeat=dict(format=q.SERVICE_HEARTBEAT_FORMAT,alive=True,status="running",
                       pid=os.getpid(),started_at=100,current_entry="entry-a",
                       current_entry_id="entry-a",entry_id="entry-a",stop_reason=None,
                       time=100,updated_at=100,heartbeat_at=100)
        q.write_service_heartbeat(self.state,heartbeat)
        calls=[]
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),max_runs=1,
                             now=1000,clock=lambda:0.0,sleep=lambda seconds:None,
                             cooldown_seconds=0,refusal_wait=0)
        row=next(item for item in q.load_queue(self.state)["entries"] if item["id"]=="entry-a")
        self.assertEqual(calls,[])
        self.assertEqual(row["state"],"active")
        self.assertEqual(result.get("crash_recovery",{}).get("reopened"),0)

    def test_service_runs_entry_instead_of_using_old_same_second_done_row(self):
        self.write_queue([entry("entry-a",9,2,state="active",started_at=100)])
        q.append_run_log(self.state,"entry-a",{"id":"entry-a","title":"Audit entry"},
                         "done",None,{"phase":"completed"},"old done row",100)
        calls=[]
        result=q.run_service(self.state,self.conf,runner=self.done_cycle(calls),max_runs=1,
                             now=1000,clock=lambda:0.0,sleep=lambda seconds:None,
                             cooldown_seconds=0,refusal_wait=0)
        row=next(item for item in q.load_queue(self.state)["entries"] if item["id"]=="entry-a")
        self.assertEqual(calls,["entry-a"])
        self.assertEqual(row["state"],"done")
        self.assertEqual(result.get("crash_recovery",{}).get("finalized"),0)
        self.assertEqual(result.get("entries_run"),1)

if __name__=="__main__":
    unittest.main()
