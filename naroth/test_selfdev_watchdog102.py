"""Tests for crash/resume and the work-queue watchdog."""
import copy,hashlib,json,os,signal,subprocess,sys,tempfile,time,unittest
from pathlib import Path
import self_develop96 as d
import selfdev_queue100 as q
import selfdev_supervisor97 as supervisor
import selfdev_watchdog102 as w

ROOT=Path(__file__).resolve().parent
WATCHDOG=ROOT/"selfdev_watchdog102.py"
FAKE_SERVICE=r"""
import json,os,sys,time
from pathlib import Path
state=Path(sys.argv[sys.argv.index("--state")+1])
starts=state/"fake-child-starts.jsonl"
with starts.open("a",encoding="utf-8") as f:
    f.write(json.dumps(dict(pid=os.getpid(),argv=sys.argv[1:]))+"\n")
mode=(state/"fake-mode.txt").read_text(encoding="utf-8").strip()
if mode=="hang":
    time.sleep(30)
elif mode=="fail":
    raise SystemExit(1)
elif mode=="run_and_stop":
    count=len(starts.read_text(encoding="utf-8").splitlines())
    if count==1:
        time.sleep(30)
    heartbeat=dict(format="seth-work-queue-service-heartbeat-v1",alive=False,
                   status="stopped",stop_reason="run_limit",current_entry=None,
                   last_outcome="done",last_entry_id="quick",last_work_at=int(time.time()))
    tmp=state/"heartbeat.tmp";tmp.write_text(json.dumps(heartbeat)+"\n",encoding="utf-8")
    os.replace(tmp,state/"service-heartbeat.json")
    raise SystemExit(0)
"""
RESUME_RUNNER=r"""
import hashlib,sys
sys.path.insert(0,%r)
import selfdev_queue100 as q
state,conf,cooldown,max_runs=sys.argv[1],sys.argv[2],float(sys.argv[3]),int(sys.argv[4])
def runner(item,context):
    token=hashlib.sha256(item["id"].encode()).hexdigest()
    return dict(status="completed",reason="cycle done",result={"phase":"completed"},
                evidence_ref=dict(record_id=token[:32],session_id=token[:32],
                                  bundle_sha256=token[:64],chain_index=0,signed=True))
q.run_service(state,conf,runner=runner,max_runs=max_runs,daily_limit=50,
              cooldown_seconds=cooldown,refusal_wait=0)
"""

def wait_for(predicate,timeout=15,interval=0.05):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=predicate()
        if value:return value
        time.sleep(interval)
    raise AssertionError("timed out waiting for condition")

def queue_entry(ident,impact,risk):
    return dict(id=ident,title="Task "+ident,target="test.target",impact=impact,risk=risk,
                evidence_needed="test evidence",state="open",
                capability_check=[sys.executable,"-B","-c","print('capability check ok')"])

def parse_watchdog(stdout):
    rows=[json.loads(line.split("WATCHDOG102 ",1)[1]) for line in stdout.splitlines()
          if line.startswith("WATCHDOG102 ")]
    return rows

class WatchdogTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.state=self.root/"state";self.state.mkdir()
        self.conf=self.root/"supervisor.json"
        self.conf.write_text(json.dumps(dict(format=supervisor.FORMAT,enabled=True,
                                             repo=str(self.root/"repo"),state=str(self.state),
                                             profile="laptop",session_seconds=180,
                                             daily_seconds=360,cycles=1)))
        self.conf.chmod(0o600)
        self.fake=self.root/"fake_service.py";self.fake.write_text(FAKE_SERVICE)
    def set_mode(self,mode):(self.state/"fake-mode.txt").write_text(mode+"\n")
    def starts(self):
        path=self.state/"fake-child-starts.jsonl"
        if not path.exists():return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    def launch_watchdog(self,extra=None):
        cmd=[sys.executable,"-B",str(WATCHDOG),"--state",str(self.state),
             "--config",str(self.conf),"--service-script",str(self.fake),
             "--max-restarts","2","--restart-delay","0.05"]
        cmd.extend(extra or [])
        return subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)

    def test_watchdog_restarts_killed_service_and_does_not_restart_after_clean_stop(self):
        self.set_mode("run_and_stop")
        proc=self.launch_watchdog(["--max-total-runs","20"])
        first=wait_for(lambda:self.starts()[0] if self.starts() else None)
        os.kill(first["pid"],signal.SIGKILL)
        second=wait_for(lambda:self.starts()[1] if len(self.starts())>=2 else None)
        stdout,_=proc.communicate(timeout=15)
        self.assertEqual(proc.returncode,0,stdout)
        self.assertNotEqual(first["pid"],second["pid"])
        events=parse_watchdog(stdout)
        final_events=[row for row in events if row.get("status")=="stopped"]
        self.assertTrue(final_events,stdout)
        final=final_events[-1]
        self.assertEqual(final["reason"],"run_limit")
        self.assertTrue(final["clean"])
        self.assertEqual(final["launches"],2)
        self.assertEqual(final["restarts"],1)
        self.assertEqual([row["event"] for row in events],["launch","restart","launch","stop"])
        status=json.loads((self.state/w.STATUS_NAME).read_text())
        self.assertEqual(status["reason"],"run_limit")
        self.assertTrue(status["clean"])
        self.assertEqual(status["launches"],2)
        self.assertEqual(status["restarts"],1)
        heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(heartbeat["alive"],False)
        self.assertEqual(heartbeat["stop_reason"],"run_limit")

    def test_watchdog_stop_file_prevents_start_and_prevents_restart_after_kill(self):
        stop=self.state/q.SERVICE_STOP_NAME
        stop.write_text("owner stop\n")
        direct=w.parser().parse_args(["--state",str(self.state),"--config",str(self.conf),
                                      "--service-script",str(self.fake)])
        self.assertEqual(w.stop_path(direct),stop)
        result=w.run_watchdog(direct)
        self.assertEqual(result["reason"],"stop_file")
        self.assertEqual(result["launches"],0)
        proc=self.launch_watchdog()
        stdout,_=proc.communicate(timeout=10)
        self.assertEqual(proc.returncode,0,stdout)
        final=parse_watchdog(stdout)[-1]
        self.assertEqual(final["reason"],"stop_file")
        self.assertEqual(final["launches"],0)
        self.assertEqual(self.starts(),[])
        stop.unlink()
        self.set_mode("hang")
        proc=self.launch_watchdog(["--max-restarts","2"])
        first=wait_for(lambda:self.starts()[0] if self.starts() else None)
        stop.write_text("owner stop during run\n")
        os.kill(first["pid"],signal.SIGKILL)
        stdout,_=proc.communicate(timeout=15)
        self.assertEqual(proc.returncode,0,stdout)
        events=parse_watchdog(stdout);final=events[-1]
        self.assertEqual(final["reason"],"stop_file")
        self.assertEqual(final["launches"],1)
        self.assertEqual(final["restarts"],0)
        self.assertEqual(len(self.starts()),1)

    def test_watchdog_stops_at_restart_limit(self):
        self.set_mode("fail")
        proc=self.launch_watchdog(["--max-restarts","1"])
        stdout,_=proc.communicate(timeout=15)
        self.assertEqual(proc.returncode,0,stdout)
        final=parse_watchdog(stdout)[-1]
        self.assertEqual(final["reason"],"restart_limit")
        self.assertFalse(final["clean"])
        self.assertEqual(final["launches"],2)
        self.assertEqual(final["restarts"],1)
        self.assertEqual(len(self.starts()),2)

    def test_watchdog_overall_limit_does_not_report_failed_child_clean(self):
        import contextlib,io
        state=self.root/"state-overall";state.mkdir()
        cfg=self.root/"supervisor-overall.json";cfg.write_text("{}")
        args=w.parser().parse_args(["--state",str(state),"--config",str(cfg),
                                    "--service-script",str(self.fake),
                                    "--max-total-runs","1","--max-runs","1",
                                    "--max-restarts","0","--restart-delay","0"])
        class FakeProc:
            pid=424242
            def poll(self):return 1
        def launch(command):
            q.append_run_log(state,"task-watchdog",{"id":"task-watchdog"},
                             "done",None,{},"done",int(time.time()))
            return FakeProc()
        with contextlib.redirect_stdout(io.StringIO()):
            final=w.run_watchdog(args,launch=launch,poll=lambda proc,timeout:1)
        self.assertFalse(final["clean"])
        self.assertEqual(final["child_returncode"],1)

    def test_watchdog_stop_file_does_not_mask_failed_child(self):
        import contextlib,io
        state=self.root/"state-stop";state.mkdir()
        cfg=self.root/"supervisor-stop.json";cfg.write_text("{}")
        args=w.parser().parse_args(["--state",str(state),"--config",str(cfg),
                                    "--service-script",str(self.fake),
                                    "--max-restarts","0","--restart-delay","0"])
        class FakeProc:
            pid=424243
            def poll(self):return 1
        def launch(command):
            (state/q.SERVICE_STOP_NAME).write_text("stop\n")
            return FakeProc()
        with contextlib.redirect_stdout(io.StringIO()):
            final=w.run_watchdog(args,launch=launch,poll=lambda proc,timeout:1)
        self.assertEqual(final["reason"],"stop_file")
        self.assertFalse(final["clean"])
        self.assertEqual(final["child_returncode"],1)

    def test_watchdog_respects_overall_run_limit_and_caps_child_runs(self):
        for index in range(2):
            q.append_run_log(self.state,"done-%d"%index,dict(id="done-%d"%index,title="Done"),
                             "done",None,{},"done",1_700_000_000+index)
        proc=self.launch_watchdog(["--max-total-runs","2"])
        stdout,_=proc.communicate(timeout=10)
        self.assertEqual(proc.returncode,0,stdout)
        final=parse_watchdog(stdout)[-1]
        self.assertEqual(final["reason"],"overall_limit")
        self.assertEqual(final["launches"],0)
        self.assertEqual(self.starts(),[])
        args=w.parser().parse_args(["--state",str(self.state),"--config",str(self.conf),
                                    "--max-runs","50","--max-total-runs","40"])
        command=w.service_command(args,7)
        self.assertEqual(command[command.index("--max-runs")+1],"7")


class ResumeAfterKillTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.state=self.root/"state";self.state.mkdir()
        self.repo=self.root/"repo";self.repo.mkdir()
        self.conf=self.root/"supervisor.json"
        self.conf.write_text(json.dumps(dict(format=supervisor.FORMAT,enabled=True,
                                             repo=str(self.repo),state=str(self.state),
                                             profile="laptop",session_seconds=180,
                                             daily_seconds=360,cycles=1)))
        self.conf.chmod(0o600)
        entries=[queue_entry("task-%d"%index,9-index,1) for index in range(5)]
        q.save_queue(self.state,dict(format=q.QUEUE_FORMAT,entries=entries))
        self.runner=self.root/"resume_service.py"
        self.runner.write_text(RESUME_RUNNER % str(ROOT))

    def start_service(self,cooldown,max_runs):
        return subprocess.Popen([sys.executable,"-B",str(self.runner),str(self.state),
                                 str(self.conf),str(cooldown),str(max_runs)],
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)

    def test_service_drain_completes_all_entries_at_exact_run_limit(self):
        entries=[queue_entry("task-%d"%index,9-index,1) for index in range(3)]
        q.save_queue(self.state,dict(format=q.QUEUE_FORMAT,entries=entries))
        def runner(item,context):
            if item["id"]=="task-1":
                return dict(status="blocked",reason="clear refusal",result={"phase":"blocked"},evidence_ref=None)
            token=hashlib.sha256(item["id"].encode()).hexdigest()
            return dict(status="completed",reason="cycle done",result={"phase":"completed"},
                        evidence_ref=dict(record_id=token[:32],session_id=token[:32],
                                          bundle_sha256=token[:64],chain_index=0,signed=True))
        summary=q.run_service(self.state,self.conf,runner=runner,max_runs=3,daily_limit=50,
                              cooldown_seconds=0,refusal_wait=0)
        self.assertEqual(summary["stop_reason"],"no_acceptable_entry",summary.get("detail"))
        self.assertEqual(summary["entries_run"],3)
        self.assertEqual(summary["done"],2)
        self.assertEqual(summary["blocked"],1)
        self.assertEqual(summary["attempted"],0)
        final=q.load_queue(self.state)
        states={row["id"]:row["state"] for row in final["entries"]}
        self.assertEqual(states,{"task-0":"done","task-1":"blocked","task-2":"done"})
        self.assertFalse(any(row["state"] in ("open","active","attempted") for row in final["entries"]))
        log=q.load_run_log(self.state)
        self.assertEqual([row["entry_id"] for row in log],["task-0","task-1","task-2"])
        self.assertEqual(len(log),3)
        self.assertEqual(q.load_service_heartbeat(self.state)["stop_reason"],"no_acceptable_entry")

    def test_service_resumes_after_sigkill_without_lost_or_double_entry(self):
        first_proc=self.start_service(30,5)
        heartbeat=wait_for(lambda:q.load_service_heartbeat(self.state)
                           if q.load_service_heartbeat(self.state) and
                           q.load_service_heartbeat(self.state).get("status")=="waiting"
                           else None)
        self.assertTrue(heartbeat["alive"])
        self.assertEqual(heartbeat["current_entry"],"task-1")
        self.assertEqual(heartbeat["last_entry_id"],"task-0")
        before_log=q.load_run_log(self.state)
        self.assertEqual([row["entry_id"] for row in before_log],["task-0"])
        before_queue=q.load_queue(self.state)
        states={row["id"]:row["state"] for row in before_queue["entries"]}
        self.assertEqual(states["task-0"],"done")
        self.assertEqual(states["task-1"],"open")
        os.kill(first_proc.pid,signal.SIGKILL)
        first_proc.wait(timeout=5)
        if first_proc.stdout:first_proc.stdout.close()
        stale_heartbeat=q.load_service_heartbeat(self.state)
        self.assertTrue(stale_heartbeat["alive"])
        self.assertEqual(len(q.load_run_log(self.state)),1)
        second_proc=self.start_service(0,5)
        stdout,_=second_proc.communicate(timeout=20)
        self.assertEqual(second_proc.returncode,0,stdout)
        final_heartbeat=q.load_service_heartbeat(self.state)
        self.assertEqual(final_heartbeat["alive"],False)
        self.assertEqual(final_heartbeat["status"],"stopped")
        self.assertEqual(final_heartbeat["stop_reason"],"no_acceptable_entry")
        final_log=q.load_run_log(self.state)
        ids=[row["entry_id"] for row in final_log]
        self.assertEqual(ids,["task-0","task-1","task-2","task-3","task-4"])
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(final_log[0]["entry_id"],before_log[0]["entry_id"])
        final_queue=q.load_queue(self.state)
        self.assertTrue(all(row["state"]=="done" for row in final_queue["entries"]))
        self.assertEqual(sorted(row["id"] for row in final_queue["entries"]),
                         ["task-%d"%index for index in range(5)])
        self.assertFalse(any(row["state"]=="active" for row in final_queue["entries"]))

if __name__=="__main__":
    unittest.main()
