import contextlib,copy,hashlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import project_patch71 as patchmod
import selfdev_queue100 as q
import selfdev_supervisor97 as supervisor

def entry(ident,impact,risk,state="open",**extra):
    item=dict(id=ident,title="Task "+ident,target="test.target",impact=impact,risk=risk,
              evidence_needed="test evidence",state=state)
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
        self.assertTrue(q.queue_path(self.state).is_file())
        self.assertEqual(q.queue_path(self.state).stat().st_mode&0o077,0)
        with self.assertRaisesRegex(ValueError,"work queue already exists"):
            q.seed_queue(self.state)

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

    def test_cycle_moves_entry_to_done_with_evidence_reference(self):
        self.write_queue([entry("task-a",9,2),entry("task-b",7,1)])
        seen={}
        evidence_ref=dict(record_id="a"*32,session_id="a"*32,bundle_sha256="b"*64,
                          chain_index=0,signed=True,signature_algorithm="ed25519",key_id="c"*64)
        def fake_cycle(item,context):
            seen["entry"]=copy.deepcopy(item);seen["context"]=dict(context)
            during=q.load_queue(self.state)
            seen["during"]=next(row["state"] for row in during["entries"] if row["id"]=="task-a")
            return dict(status="completed",reason="cycle completed",
                        result={"phase":"completed","status":"no_reproduced_public_defect"},
                        evidence_ref=evidence_ref)
        result=q.run_next(self.state,self.conf,runner=fake_cycle,now=2_000_000_000)
        self.assertEqual(result["status"],"done")
        self.assertEqual(result["entry_id"],"task-a")
        self.assertEqual(seen["entry"]["state"],"active")
        self.assertEqual(seen["during"],"active")
        self.assertEqual(seen["context"]["state"],str(self.state.resolve()))
        saved=q.load_queue(self.state)
        row=next(item for item in saved["entries"] if item["id"]=="task-a")
        self.assertEqual(row["state"],"done")
        self.assertEqual(row["reason"],"cycle completed")
        self.assertEqual(row["evidence_ref"],evidence_ref)
        self.assertEqual(row["result"]["phase"],"completed")
        self.assertEqual(row["finished_at"],2_000_000_000)
        self.assertEqual(saved["last_run"]["entry_id"],"task-a")
        self.assertEqual(saved["last_run"]["state"],"done")
        self.assertEqual(saved["last_run"]["evidence_ref"],evidence_ref)
        other=next(item for item in saved["entries"] if item["id"]=="task-b")
        self.assertEqual(other["state"],"open")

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
        self.assertEqual(row["evidence_ref"]["record_id"],session)
        self.assertEqual(row["evidence_ref"]["bundle_sha256"],"c"*64)
        self.assertEqual(row["evidence_ref"]["chain_index"],0)
        self.assertEqual(row["evidence_ref"]["bundle_file"],"evidence/"+session+".json")
        self.assertEqual(row["result"]["phase"],"awaiting_review")
        self.assertEqual(row["result"]["candidate_commit"],"e"*40)

if __name__=="__main__":
    unittest.main()
