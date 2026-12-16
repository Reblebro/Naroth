import subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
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
class ContainerRunnerTests(unittest.TestCase):
    def test_real_runner_path_uses_pinned_docker_command(self):
        image="sha256:"+"c"*64
        commands=[]
        def fake(cmd,*args,**kwargs):
            commands.append(list(cmd))
            if cmd[:2]==["docker","image"]:
                return subprocess.CompletedProcess(cmd,0,stdout=image+"\n",stderr="")
            if cmd[:2]==["docker","rm"]:return subprocess.CompletedProcess(cmd,0)
            self.assertEqual(cmd[:2],["docker","run"])
            out=kwargs.get("stdout")
            if hasattr(out,"write"):
                out.write(b'SETH_CHECKS {"suite":"regression","tests":2,"passed":true}\n');out.flush()
            return subprocess.CompletedProcess(cmd,0)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"root";root.mkdir()
            checks=Path(tmp)/"checks";checks.mkdir()
            with patch.object(d,"CONTAINER_RUNNER",side_effect=fake):
                self.assertEqual(d.image_id(),image)
                result=d.sandbox(root,checks,"regression",image,timeout=5)
            self.assertEqual(result["status"],"passed")
        inspect=[c for c in commands if c[:2]==["docker","image"]]
        runs=[c for c in commands if c[:2]==["docker","run"]]
        self.assertEqual(inspect,[["docker","image","inspect","--format","{{.Id}}","python:3.12-slim"]])
        self.assertEqual(len(runs),1)
        cmd=runs[0]
        self.assertEqual(cmd[:2],["docker","run"])
        self.assertEqual(cmd[cmd.index("--pull")+1],"never")
        self.assertEqual(cmd[cmd.index("--network")+1],"none")
        self.assertIn("--read-only",cmd)
        self.assertIn(image,cmd)
        self.assertEqual(cmd[cmd.index(image)+1:cmd.index(image)+6],
                         ["timeout","-k","2s","48s","python"])
        self.assertEqual(cmd[-5:],["python","-I","-B","/checks/probe.py","regression"])
if __name__=="__main__":unittest.main()
