import tempfile,unittest
from pathlib import Path
import self_develop96 as d
class LoopTests(unittest.TestCase):
    def test_policy(self):
        a={s:{"status":"passed"} for s in d.SUITES}
        b={**a,"memory_cap":{"status":"failed"}}
        self.assertEqual(d.decision(b,a),"verified_candidate")
        self.assertEqual(d.decision(a,a),"no_measured_improvement")
        self.assertEqual(d.decision(b,b),"rejected")
        self.assertEqual(d.decision(b,{**a,"memory_cap":{"status":"timeout"}}),"infrastructure_unavailable")
    def test_missing_suite_cannot_verify(self):
        before={**{s:{"status":"passed"} for s in d.SUITES},"memory_cap":{"status":"failed"}}
        after={s:{"status":"passed"} for s in d.SUITES}
        for partial in ({s:{"status":"passed"} for s in d.SUITES if s!="regression"},{"regression":{"status":"passed"},"memory_cap":{"status":"passed"}},{}):
            self.assertEqual(d.decision(before,partial),"infrastructure_unavailable")
        self.assertEqual(d.decision({k:v for k,v in before.items() if k!="memory_unknown"},after),"infrastructure_unavailable")
    def test_waypoint_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"w.sqlite"
            a={"id":"first","status":"rejected"};b={"id":"second","status":"verified_candidate","previous_experiment":"first"}
            self.assertIsNone(d.previous(db))
            x=d.archive(db,a);self.assertEqual(d.previous(db),a)
            y=d.archive(db,b);self.assertGreater(y,x);self.assertEqual(d.previous(db),b)
    def test_state_separation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";root.mkdir()
            with self.assertRaises(ValueError):d.safe_state(root,root/"experiments")
    def test_existing_state_must_be_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";root.mkdir()
            state=Path(tmp)/"state";state.mkdir(mode=0o755)
            with self.assertRaises(ValueError):d.safe_state(root,state)
            state.chmod(0o700)
            (Path(tmp)/"state-link").symlink_to(state,target_is_directory=True)
            with self.assertRaises(ValueError):d.safe_state(root,Path(tmp)/"state-link")
            _,ready=d.safe_state(root,state)
            self.assertEqual(ready.stat().st_mode&0o077,0)
    def test_allowed_paths(self):
        self.assertNotIn("release_updater.py",d.ALLOWED)
        self.assertNotIn("self_develop96.py",d.ALLOWED)
        self.assertNotIn("test_hardware_refactor.py",d.ALLOWED)
        self.assertEqual(d.EDITABLE,{"hardware.py"})
        self.assertNotIn("memory_unknown",d.AGENT_SUITES)
if __name__=="__main__":unittest.main()
