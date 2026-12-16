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
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";root.mkdir()
            for name in ("hardware.py","build_report.py","release_updater.py","test_hardware_refactor.py"):
                (root/name).write_text('value = 1\n')
            d.git(root,"init");d.git(root,"add",".")
            d.git(root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","fixture")
            ws=d.ScopedWorkspace(root,root,"unused")
            self.assertEqual(set(ws.files()),{"build_report.py","hardware.py"})
            with self.assertRaisesRegex(ValueError,"read scope"):
                ws.dispatch({"tool":"read","path":"release_updater.py"})
            with self.assertRaisesRegex(ValueError,"edit scope"):
                ws.dispatch({"tool":"replace","path":"build_report.py","old":"value = 1","new":"value = 2"})
            with self.assertRaisesRegex(ValueError,"edit scope"):
                ws.dispatch({"tool":"replace","path":"release_updater.py","old":"value = 1","new":"value = 2"})
    def test_docker_processes_do_not_inherit_environment(self):
        import json,os,subprocess
        from unittest.mock import patch
        image="sha256:"+"a"*64
        hostile={"GH_TOKEN":"secret","DOCKER_HOST":"tcp://evil.invalid:2375","DOCKER_CONFIG":"/tmp/evil"}
        with patch.dict(os.environ,hostile):
            with patch.object(d.subprocess,"run",return_value=subprocess.CompletedProcess([],0,stdout=image)) as run:
                self.assertEqual(d.image_id(),image)
            env=run.call_args.kwargs.get("env")
            self.assertIsNotNone(env)
            for k in hostile:self.assertNotIn(k,env)
            self.assertIn("PATH",env)
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/"root";root.mkdir()
                checks=Path(tmp)/"checks";checks.mkdir()
                def fake(cmd,**kwargs):
                    if cmd[:2]==["docker","run"]:
                        receipt={"suite":"regression","tests":2,"passed":True}
                        kwargs["stdout"].write(b"SETH_CHECKS "+json.dumps(receipt).encode()+b"\n")
                    return subprocess.CompletedProcess(cmd,0)
                with patch.object(d.subprocess,"run",side_effect=fake) as run:
                    result=d.sandbox(root,checks,"regression",image,timeout=5)
                    self.assertEqual(result["status"],"passed")
                    self.assertEqual(run.call_count,2)
                    for call in run.call_args_list:
                        env=call.kwargs.get("env")
                        self.assertIsNotNone(env)
                        for k in hostile:self.assertNotIn(k,env)
if __name__=="__main__":unittest.main()
