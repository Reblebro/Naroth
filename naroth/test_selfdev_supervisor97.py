import json,os,tempfile,unittest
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
    def test_impossible_calendar_date_is_corruption(self):
        for value in ("0000-00-00", "2023-02-30", "0000-01-01"):
            (self.state/"compute-budget.json").write_text(json.dumps(
                {"date":value,"reserved_seconds":0,"last_start":0}))
            with self.assertRaises(ValueError,msg=value):s.reserve(self.state,self.a,1700000000)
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
        self.assertEqual(r["format"],s.FORMAT)
        self.assertEqual(r["phase"],"observing")
        self.assertEqual(r["backend"],"mutation")
        self.assertIs(r["child_observed"],False)
        self.assertIsInstance(r["observed_at"],int)
        self.assertFalse(r["production_activated"]);self.assertFalse(r["live_inference"])
        self.assertNotIn(str(self.root),json.dumps(r))
        self.assertEqual(json.loads((self.state/"supervisor-status.json").read_text()),r)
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
    def test_completed_requires_valid_fresh_passing_summary(self):
        import self_develop96 as d
        ledger={"last_start":100}
        self.assertEqual(s.session_outcome(self.state,ledger,0,"child_exit")[0],"blocked")
        summary=dict(format="seth-development-status-v2",all_probes_passed=False,verified=0)
        d.atomic(self.state/"summary.json",summary)
        self.assertEqual(s.session_outcome(self.state,ledger,0,"child_exit")[0],"blocked")
        (self.state/"summary.json").write_text("{not json")
        self.assertEqual(s.session_outcome(self.state,ledger,0,"child_exit")[0],"blocked")
        summary["all_probes_passed"]=True;summary["verified"]=1
        d.atomic(self.state/"summary.json",summary)
        self.assertEqual(s.session_outcome(self.state,ledger,0,"child_exit")[0],"completed")
        os.utime(self.state/"summary.json",(50,50))
        self.assertEqual(s.session_outcome(self.state,ledger,0,"child_exit")[0],"blocked")
    def test_state_symlink(self):
        (self.state/"link").symlink_to(self.conf)
        with self.assertRaises(ValueError):s.usage(self.state)
if __name__=="__main__":unittest.main()
