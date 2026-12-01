"""Actual process-level supervisor boundary tests, no owner service installation."""
import fcntl,json,os,subprocess,sys,tempfile,time,unittest
from pathlib import Path
import selfdev_supervisor97 as s
class ProcessTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.state=self.root/"state";self.state.mkdir()
        self.conf=self.root/"config.json"
        self.conf.write_text(json.dumps(dict(format=s.FORMAT,enabled=True,repo=str(Path.cwd()),state=str(self.state),profile="laptop",session_seconds=60,daily_seconds=60,cycles=1)));self.conf.chmod(0o600)
    def call(self):
        return subprocess.run([sys.executable,"-B","selfdev_supervisor97.py","--config",str(self.conf)],capture_output=True,timeout=15).returncode
    def test_lock_contention_real(self):
        with (self.state/"supervisor.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);self.assertEqual(self.call(),3)
        self.assertFalse((self.state/"compute-budget.json").exists())
    def test_pause_real(self):
        (self.state/"pause").touch();self.assertEqual(self.call(),0)
        self.assertEqual(json.loads((self.state/"supervisor-status.json").read_text())["phase"],"paused")
        self.assertFalse((self.state/"compute-budget.json").exists())
    def test_disk_growth_real(self):
        with (self.state/"oversize").open("wb") as f:f.truncate(s.MAX_STATE+1)
        self.assertEqual(self.call(),2);self.assertEqual(json.loads((self.state/"supervisor-status.json").read_text())["reason"],"storage_budget")
        self.assertFalse((self.state/"compute-budget.json").exists())
    def test_process_group_cancel(self):
        proc=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"],start_new_session=True)
        try:s.terminate(proc);self.assertIsNotNone(proc.poll())
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
if __name__=="__main__":unittest.main()
