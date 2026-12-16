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
    def test_allowed_paths(self):
        self.assertNotIn("release_updater.py",d.ALLOWED)
        self.assertNotIn("self_develop96.py",d.ALLOWED)
        self.assertNotIn("test_hardware_refactor.py",d.ALLOWED)
        self.assertEqual(d.EDITABLE,{"hardware.py"})
        self.assertNotIn("memory_unknown",d.AGENT_SUITES)
    def test_scoped_workspace_read_and_edit_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";src=root/"naroth";src.mkdir(parents=True)
            (src/"native.py").write_text("# layout marker\n")
            (src/"hardware.py").write_text("value = 1\n")
            (src/"build_report.py").write_text("value = 2\n")
            (src/"secret.py").write_text("value = 3\n")
            (root/"README.md").write_text("private\n")
            d.git(root,"init");d.git(root,"add",".")
            d.git(root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","fixture")
            ws=d.ScopedWorkspace(root,root/"checks","sha256:"+"0"*64)
            self.assertEqual(ws.files(),["build_report.py","hardware.py"])
            r=ws.dispatch({"tool":"read","path":"build_report.py"})
            self.assertEqual(r["path"],"build_report.py")
            self.assertIn("1: value = 2",r["text"])
            for action,message in [
                ({"tool":"read","path":"secret.py"},"outside owner read scope"),
                ({"tool":"read","path":"native.py"},"outside owner read scope"),
                ({"tool":"replace","path":"build_report.py","old":"2","new":"4"},"outside owner edit scope"),
                ({"tool":"create","path":"new.py","content":"x"},"new files not authorized"),
                ({"tool":"test","index":2},"invalid test"),
                ({"tool":"test","index":True},"invalid test"),
            ]:
                with self.subTest(action=action),self.assertRaisesRegex(ValueError,message):
                    ws.dispatch(action)
    def test_state_containing_source_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state";source=state/"repo";source.mkdir(parents=True)
            with self.assertRaises(ValueError):d.safe_state(source,state)
    def test_checks_digest_tracks_python_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            checks=Path(tmp)
            (checks/"a.py").write_text("one\n")
            (checks/"b.py").write_text("two\n")
            (checks/"ignore.txt").write_text("ignored\n")
            first=d.checks_digest(checks)
            self.assertEqual(len(first),64)
            (checks/"ignore.txt").write_text("still ignored\n")
            self.assertEqual(first,d.checks_digest(checks))
            (checks/"b.py").write_text("changed\n")
            second=d.checks_digest(checks)
            self.assertNotEqual(first,second)
if __name__=="__main__":unittest.main()
