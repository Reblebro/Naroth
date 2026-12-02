"""Control-plane regression tests; no signer, model, or owner installation."""
import tempfile, unittest, sys, os, signal, subprocess, time, fcntl
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"perpetuity"))
import continuance as c

class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.d=c.Development(self.root,self.root,None)
        self.d.proc=Mock()
        self.d.proc.poll.return_value=None
        self.d.name="slot"
        self.d.started=c.time.monotonic()
        self.d.duration=120
        self.p={"enabled":True,"daily_seconds":240}
        self.d.admitted_policy=c.v.sha(c.v.canon(self.p))
        self.health={"ready":True,"slot":"slot"}
        self.stop=Mock(side_effect=lambda:setattr(self.d,"proc",None))
        self.d.stop=self.stop
        self.d.status=Mock(side_effect=lambda phase,**kw:dict(phase=phase,**kw))
    def tick(self,p,health,block=None):
        with patch.object(c,"policy",return_value=p),patch.object(c,"health_block",return_value=block):
            return self.d._tick(health)
    def test_changed_policy(self):
        self.assertEqual(self.tick(dict(self.p,daily_seconds=120),self.health)["reason"],"policy_changed")
        self.stop.assert_called_once()
    def test_disabled(self):
        self.assertEqual(self.tick(dict(self.p,enabled=False),self.health)["phase"],"disabled")
        self.stop.assert_called_once()
    def test_runtime_drift(self):
        self.assertEqual(self.tick(self.p,{"ready":True,"slot":"other"})["reason"],"runtime_changed")
        self.stop.assert_called_once()
    def test_pending_activation(self):
        (self.root/"pending.json").touch()
        self.assertEqual(self.tick(self.p,self.health)["reason"],"runtime_changed")
        self.stop.assert_called_once()
    def test_pause(self):
        (self.root/"pause").touch()
        self.assertEqual(self.tick(self.p,self.health)["phase"],"paused")
        self.stop.assert_called_once()
    def test_expiry_no_same_tick_readmission(self):
        self.d.started-=121
        self.assertEqual(self.tick(self.p,self.health)["reason"],"session_expired")
        self.stop.assert_called_once()
    def test_active_resource_preemption(self):
        for reason in ("disk_headroom","interactive_load","battery","power_unknown","inference_pending"):
            with self.subTest(reason=reason):
                self.d.proc=Mock();self.d.proc.poll.return_value=None;self.stop.reset_mock()
                r=self.tick(self.p,self.health,reason)
                self.assertEqual((r["phase"],r["reason"]),("deferred",reason))
                self.stop.assert_called_once()
    def test_unchanged(self):
        self.assertEqual(self.tick(self.p,self.health)["phase"],"running")
        self.stop.assert_not_called()

class LinuxLeaseTests(unittest.TestCase):
    def test_identity_and_owned_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=c.Development(root,root,None)
            child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"],start_new_session=True)
            try:
                d.proc=child;d.identity=c.process_identity(child.pid)
                self.assertEqual(d.identity["pid"],child.pid)
                d.stop()
                self.assertIsNotNone(child.poll())
            finally:
                if child.poll() is None:child.kill();child.wait()
    def test_live_lease_blocks_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=c.Development(root,root,None);d.dir.mkdir()
            with (d.dir/"worker-live.lock").open("a") as lease:
                fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
                child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"],pass_fds=(lease.fileno(),))
            try:
                self.assertEqual(d.tick(None)["reason"],"worker_lease_busy")
                self.assertFalse((d.dir/"scheduler.json").exists())
            finally:child.terminate();child.wait(timeout=5)
            self.assertEqual(d.tick(None)["phase"],"disabled")
    def test_supervisor_sigkill_releases_direct_worker_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=c.Development(root,root,None);d.dir.mkdir()
            script="""import os,sys,subprocess,fcntl,time
sys.path.insert(0,sys.argv[1])
import continuance as c
with open(sys.argv[2],'a') as lease:
    fcntl.flock(lease,fcntl.LOCK_EX)
    parent=os.getpid()
    p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'],pass_fds=(lease.fileno(),),preexec_fn=lambda:c.parent_death_guard(parent))
    print(p.pid,flush=True)
time.sleep(60)
"""
            sup=subprocess.Popen([sys.executable,"-c",script,str(Path(c.__file__).parent),str(d.dir/"worker-live.lock")],stdout=subprocess.PIPE,text=True)
            try:
                import select
                self.assertTrue(select.select([sup.stdout],[],[],5)[0])
                pid=int(sup.stdout.readline())
                self.assertEqual(d.tick(None)["reason"],"worker_lease_busy")
                sup.kill();sup.wait(timeout=5)
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    if d.tick(None)["phase"]=="disabled":break
                    time.sleep(.05)
                else:self.fail("direct worker lease not released")
                try:self.assertEqual(Path("/proc",str(pid),"stat").read_text().rsplit(")",1)[1].split()[0],"Z")
                except FileNotFoundError:pass
            finally:
                if sup.poll() is None:sup.kill();sup.wait()
                sup.stdout.close()

class FixtureProfileTests(unittest.TestCase):
    def test_public_only_manifest_scope(self):
        import continuance_service108 as h
        old=h.payload_paths("legacy")
        new=h.payload_paths("synchrony")
        self.assertEqual(set(new)-set(old),{"continuance_discovery110.py","continuance_public110.py","continuance/public-diagnostic110.json"})
        self.assertEqual({k:new[k] for k in old},old)
        dual=h.payload_paths("synchrony-dual")
        self.assertEqual(set(dual)-set(new),{"continuance/public-discovery110.json"})
        self.assertEqual({k:dual[k] for k in new},new)
        self.assertFalse(any("judge" in k or "holdout" in k or "signer" in k or "approval" in k or k.startswith("test_") for k in dual))
        self.assertFalse(any("judge" in k or "holdout" in k or "signer" in k or "approval" in k or k.startswith("test_") for k in new))
        with self.assertRaises(ValueError):h.payload_paths("unrecognized")
class SharedComputeTests(unittest.TestCase):
    def test_completion_child_inherits_exclusive_compute_lease(self):
        import bootstrap as b
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"compute.lock"
            with path.open("a") as lease:
                fcntl.flock(lease,fcntl.LOCK_EX)
                script="""import fcntl,json,sys
with open(sys.argv[1],'a') as f:
    try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:print(json.dumps({'blocked':True}))
    else:print(json.dumps({'blocked':False}))
"""
                self.assertEqual(b.run_json([sys.executable,"-c",script,str(path)],compute_fd=lease.fileno()),{"blocked":True})
            with path.open("a") as f:
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    def test_client_holds_compute_until_completion_receipt(self):
        import client
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);state=root
            model={"sha256":"model","probe_output_sha256":"probe"}
            result={"answer":"test","backend":"native-neural","model_sha256":"model","probe_output_sha256":"probe"}
            def check(*args,**kw):
                self.assertIsInstance(kw.get("compute_fd"),int)
                with (state/"compute.lock").open("a") as other:
                    with self.assertRaises(BlockingIOError):fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
                return result
            with patch.object(client.v,"ledger",return_value={"halted":False}),patch.object(client.v,"pointer",return_value="slot"),patch.object(client.v,"installed",return_value=(root,{"files":["native.py","settings.py"]})),patch.object(client.v,"model_contract",return_value=model),patch.object(client.b,"run_json",side_effect=check):
                self.assertEqual(client.complete(root,state,"test",1),result)
            with (state/"compute.lock").open("a") as other:
                fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
if __name__=="__main__":unittest.main()
