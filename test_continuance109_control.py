"""Control-plane regression tests; no signer, model, or owner installation."""
import tempfile, unittest, sys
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
    def tick(self,p,health):
        with patch.object(c,"policy",return_value=p):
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
    def test_unchanged(self):
        self.assertEqual(self.tick(self.p,self.health)["phase"],"running")
        self.stop.assert_not_called()

if __name__=="__main__":unittest.main()
