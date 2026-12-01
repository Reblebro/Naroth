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
    def test_state_symlink(self):
        (self.state/"link").symlink_to(self.conf)
        with self.assertRaises(ValueError):s.usage(self.state)
if __name__=="__main__":unittest.main()
