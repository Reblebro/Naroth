import fcntl,json,os,signal,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import selfdev_supervisor97 as s
class SupervisorTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.state=self.root/"state";self.state.mkdir()
        self.conf=self.root/"config.json";self.a=dict(format=s.FORMAT,enabled=True,repo=str(self.root/"repo"),state=str(self.state),profile="laptop",session_seconds=180,daily_seconds=360,cycles=1)
        self.write()
    def write(self):
        self.conf.write_text(json.dumps(self.a));self.conf.chmod(0o600)
    def test_budget_crash_reservation(self):
        first,why=s.reserve(self.state,self.a,1700000000);self.assertEqual(first["reserved_seconds"],180)
        self.assertEqual(s.reserve(self.state,self.a,1700000010)[1],"cooldown")
        second,why=s.reserve(self.state,self.a,1700000100);self.assertEqual(second["reserved_seconds"],360)
        self.assertEqual(s.reserve(self.state,self.a,1700000200)[1],"daily_budget")
    def test_new_day(self):
        s.reserve(self.state,self.a,1700000000)
        a,_=s.reserve(self.state,self.a,1700086400);self.assertEqual(a["reserved_seconds"],180)
    def test_corrupted_ledger(self):
        (self.state/"compute-budget.json").write_text('{"date":"garbage"}')
        with self.assertRaises((ValueError,KeyError)):s.reserve(self.state,self.a,1700000000)
    def test_config_scope_and_mode(self):
        self.assertEqual(s.config(self.conf),self.a)
        self.conf.chmod(0o644)
        with self.assertRaises(ValueError):s.config(self.conf)
        self.a["cycles"]=4;self.write()
        with self.assertRaises(ValueError):s.config(self.conf)
    def test_pause_and_revocation(self):
        self.assertTrue(s.authorized(self.conf,self.a,self.state))
        (self.state/"pause").touch();self.assertFalse(s.authorized(self.conf,self.a,self.state))
        (self.state/"pause").unlink();old=dict(self.a);self.a["enabled"]=False;self.write()
        self.assertFalse(s.authorized(self.conf,old,self.state));self.assertEqual(s.run(self.conf),0)
    def test_status_redacted(self):
        r=s.publish(self.state,"observing",child_observed=False)
        self.assertFalse(r["production_activated"]);self.assertFalse(r["live_inference"])
        self.assertNotIn(str(self.root),json.dumps(r))
    def test_partial_success_requires_fresh_matching_receipt(self):
        import self_develop96 as d
        ledger={"last_start":100}
        summary=dict(format="seth-development-status-v2",all_probes_passed=False,verified=1,experimental_head="a"*40)
        last=dict(policy="selfdev-v2-review-only",status="verified_candidate",finished_at=101,candidate_commit="a"*40,waypoint_checkpoint=3)
        d.atomic(self.state/"summary.json",summary);d.atomic(self.state/"last.json",last)
        phase,detail=s.session_outcome(self.state,ledger,2,"child_exit")
        self.assertEqual(phase,"awaiting_review");self.assertEqual(detail["last_verified_candidate"],"a"*40)
        last["finished_at"]=99;d.atomic(self.state/"last.json",last)
        self.assertEqual(s.session_outcome(self.state,ledger,2,"child_exit")[0],"blocked")
        last["finished_at"]=101;last["candidate_commit"]="b"*40;d.atomic(self.state/"last.json",last)
        self.assertEqual(s.session_outcome(self.state,ledger,2,"child_exit")[0],"blocked")
        self.assertEqual(s.session_outcome(self.state,ledger,2,"authorization_or_pause")[0],"paused")
    def test_partial_success_requires_verified_count(self):
        import self_develop96 as d
        ledger={"last_start":100}
        summary=dict(format="seth-development-status-v2",all_probes_passed=False,verified=0,experimental_head="a"*40)
        last=dict(policy="selfdev-v2-review-only",status="verified_candidate",finished_at=101,candidate_commit="a"*40,waypoint_checkpoint=3)
        d.atomic(self.state/"summary.json",summary);d.atomic(self.state/"last.json",last)
        phase,_=s.session_outcome(self.state,ledger,2,"child_exit")
        self.assertEqual(phase,"blocked")
    def test_terminate_stops_running_process(self):
        proc=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"],start_new_session=True)
        try:
            s.terminate(proc)
            self.assertIsNotNone(proc.poll())
            self.assertNotEqual(proc.returncode,0)
        finally:
            if proc.poll() is None:
                proc.kill();proc.wait(timeout=5)
    def test_terminate_ignores_finished_process(self):
        proc=subprocess.Popen([sys.executable,"-c","pass"]);proc.wait(timeout=10)
        rc=proc.returncode;s.terminate(proc);self.assertEqual(proc.returncode,rc)
    def test_stopped_blocks_authorization(self):
        old=s.STOP
        try:
            s.STOP=False;s.stopped(15,None)
            self.assertTrue(s.STOP)
            self.assertFalse(s.authorized(self.conf,self.a,self.state))
        finally:
            s.STOP=old
    def test_state_symlink(self):
        (self.state/"link").symlink_to(self.conf)
        with self.assertRaises(ValueError):s.usage(self.state)
    def test_main_disabled_config_returns_zero(self):
        self.a["enabled"]=False;self.write()
        old={sig:signal.getsignal(sig) for sig in (signal.SIGTERM,signal.SIGINT)}
        try:
            with patch.object(sys,"argv",["selfdev_supervisor97.py","--config",str(self.conf)]):
                self.assertEqual(s.main(),0)
        finally:
            for sig,handler in old.items():signal.signal(sig,handler)
    def test_run_records_sandbox_unavailable(self):
        (self.root/"repo").mkdir()
        empty=self.root/"empty-bin";empty.mkdir()
        with patch.dict(os.environ,{"PATH":str(empty)}):
            self.assertEqual(s.run(self.conf),2)
        status=json.loads((self.state/"supervisor-status.json").read_text())
        self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],"sandbox_unavailable")
        self.assertFalse(status["production_activated"])
    def test_run_returns_busy_when_supervisor_lock_held(self):
        (self.root/"repo").mkdir()
        with (self.state/"supervisor.lock").open("a") as held:
            fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(s.run(self.conf),3)
    def test_session_outcome_ignores_invalid_summary(self):
        (self.state/"summary.json").write_text("{bad")
        phase,summary=s.session_outcome(self.state,{"last_start":0},0,"child_exit")
        self.assertEqual((phase,summary),("completed",{}))
    def test_terminate_handles_process_lookup_race(self):
        proc=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"],start_new_session=True)
        try:
            with patch.object(s.os,"killpg",side_effect=ProcessLookupError):
                s.terminate(proc)
            self.assertIsNone(proc.poll())
            with self.assertRaises(subprocess.TimeoutExpired):
                proc.wait(timeout=0.2)
        finally:
            if proc.poll() is None:
                proc.kill();proc.wait(timeout=5)
    def test_terminate_escalates_when_sigterm_ignored(self):
        code="import signal,sys,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); print('ready',flush=True); time.sleep(30)"
        proc=subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.PIPE,text=True,start_new_session=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(),"ready")
            s.terminate(proc)
            self.assertIsNotNone(proc.poll())
            self.assertEqual(proc.returncode,-signal.SIGKILL)
        finally:
            if proc.poll() is None:
                proc.kill();proc.wait(timeout=5)
            proc.stdout.close()
if __name__=="__main__":unittest.main()
