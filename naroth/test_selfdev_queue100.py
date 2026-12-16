import contextlib,copy,hashlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import project_patch71 as patchmod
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
        with patch.object(q.supervisor,"run",side_effect=fake_supervisor):
            result=q.run_next(self.state,self.conf,now=2_000_000_000)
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

if __name__=="__main__":
    unittest.main()
