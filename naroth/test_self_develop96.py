import json,os,subprocess,tempfile,unittest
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
        self.assertEqual(cmd[cmd.index("--tmpfs")+1],"/tmp:rw,noexec,nosuid,nodev,size=32m")
        self.assertIn("--env",cmd);self.assertIn("TMPDIR=/tmp",cmd)
        mounts=[cmd[i+1] for i,arg in enumerate(cmd) if arg=="--mount"]
        self.assertEqual(len(mounts),2)
        self.assertTrue(any("target=/work,readonly" in m and f"source={root}" in m for m in mounts))
        self.assertTrue(any("target=/checks,readonly" in m and f"source={checks}" in m for m in mounts))
    def test_isolation_command_mounts_only_derived_view_and_selected_checks(self):
        image="sha256:"+"d"*64
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/"derived";checks=base/"selected";root.mkdir();checks.mkdir()
            state=base/"state";state.mkdir();(state/"secret.key").write_bytes(b"never mount this")
            cmd=d.container_command(root,checks,"memory_cap",image,"seth-name")
            self.assertEqual(cmd[cmd.index("--network")+1],"none")
            self.assertIn("--read-only",cmd)
            self.assertEqual(cmd[cmd.index("--pull")+1],"never")
            self.assertEqual(cmd[cmd.index("--cap-drop")+1],"ALL")
            self.assertIn("no-new-privileges",cmd[cmd.index("--security-opt")+1])
            self.assertEqual(cmd[cmd.index("--tmpfs")+1],"/tmp:rw,noexec,nosuid,nodev,size=32m")
            mounts=[cmd[i+1] for i,arg in enumerate(cmd) if arg=="--mount"]
            sources=[]
            for spec in mounts:
                target=[part for part in spec.split(",") if part.startswith("target=")][0]
                source=[part for part in spec.split(",") if part.startswith("source=")][0]
                sources.append((source,target,spec.endswith(",readonly")))
            self.assertEqual(sources,[(f"source={root}","target=/work",True),
                                      (f"source={checks}","target=/checks",True)])
            self.assertNotIn(str(state)," ".join(cmd))
            self.assertEqual(cmd[-5:],["python","-I","-B","/checks/probe.py","memory_cap"])
    def test_docker_preflight_missing_daemon_reports_clear_fallback_reason(self):
        with patch.object(d,"image_id",side_effect=FileNotFoundError("docker")):
            preflight=d.docker_preflight()
        self.assertFalse(preflight["available"])
        self.assertIsNone(preflight["image"])
        self.assertIn("Docker CLI not found",preflight["reason"])
        self.assertIn("unavailable",preflight["reason"])
        error=subprocess.CalledProcessError(1,["docker","image","inspect"])
        with patch.object(d,"image_id",side_effect=error):
            preflight=d.docker_preflight()
        self.assertFalse(preflight["available"])
        self.assertIn("Docker daemon did not answer",preflight["reason"])
    def test_inherited_key_descriptor_environment_is_removed(self):
        with patch.dict(os.environ,{"NAROTH_REVIEW_KEY_PATH":"/private/signing.key",d.REVIEW_KEY_FD_ENV:"7"},clear=False):
            self.assertEqual(d.take_inherited_review_key(),"/proc/self/fd/7")
            self.assertNotIn(d.REVIEW_KEY_FD_ENV,os.environ)
            self.assertNotIn("NAROTH_REVIEW_KEY_PATH",os.environ)
    def test_real_container_cannot_read_file_outside_mount(self):
        preflight=d.docker_preflight()
        if not preflight.get("available"):
            self.skipTest("Docker container run unverified: "+str(preflight.get("reason")))
        image=preflight["image"]
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/"view";root.mkdir();checks=base/"checks";checks.mkdir()
            (root/"hardware.py").write_text("value=1\n")
            outside=base/"secret.txt";outside.write_text("outside-secret")
            (checks/"probe.py").write_text(
                "import json\nfrom pathlib import Path\n"
                "blocked=False\n"
                "try:\n"
                "    Path("+repr(str(outside))+").read_text()\n"
                "except OSError:\n"
                "    blocked=True\n"
                "print('SETH_CHECKS '+json.dumps({'suite':'regression','tests':2,'passed':blocked}))\n")
            result=d.sandbox(root,checks,"regression",image,timeout=30)
            self.assertEqual(result["status"],"passed",result.get("output"))

class LocalRunnerTests(unittest.TestCase):
    def tree(self,tmp,probe,marker="original"):
        root=Path(tmp)/"root";checks=Path(tmp)/"checks";root.mkdir();checks.mkdir()
        (root/"marker.txt").write_text(marker)
        (checks/"probe.py").write_text(probe)
        return root,checks
    def test_local_runner_disabled_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"print('should not run')\n")
            with self.assertRaisesRegex(ValueError,"local_subprocess runner is disabled by default.*--local-runner"):
                d.local_sandbox(root,checks,"regression")
            with self.assertRaisesRegex(ValueError,"local_subprocess runner is disabled by default.*--local-runner"):
                d.local_sandbox(root,checks,"regression",timeout=1,enabled=False)
    def test_local_runner_runs_probe_in_temp_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import json\nfrom pathlib import Path\n'
                'p=Path("marker.txt");p.write_text("changed by probe")\n'
                'Path("created.txt").write_text("new")\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"passed")
            self.assertNotIn("SETH_LOCAL_REFUSAL",result["output"])
            self.assertNotIn("refusal",result)
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertIn("local_subprocess",result["isolation_notice"])
            self.assertIn("weaker than a container",result["isolation_notice"])
            self.assertEqual(result["limits"]["memory_bytes"],d.LOCAL_MEMORY_BYTES)
            self.assertEqual(result["limits"]["pids"],d.LOCAL_PIDS_LIMIT)
            self.assertEqual((root/"marker.txt").read_text(),"original")
            self.assertFalse((root/"created.txt").exists())
            self.assertFalse((checks/"created.txt").exists())
    def test_local_runner_blocks_network_socket_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import json,socket\n'
                's=socket.socket()\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"refused")
            self.assertEqual(result["exit_code"],86)
            self.assertIn("local_subprocess audit refused",result["error"])
            self.assertIn("network socket use blocked",result["error"])
            self.assertIn("socket.__new__",result["error"])
            self.assertEqual(result["refusal"]["kind"],"network socket use")
            self.assertIn("SETH_LOCAL_REFUSAL ",result["output"])
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertIn("weaker than a container",result["isolation_notice"])
    def test_local_runner_blocks_child_process_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import json,subprocess\n'
                'subprocess.Popen(["true"]).wait()\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"refused")
            self.assertEqual(result["exit_code"],86)
            self.assertIn("local_subprocess audit refused",result["error"])
            self.assertIn("child process creation blocked",result["error"])
            self.assertIn("subprocess.Popen",result["error"])
            self.assertEqual(result["refusal"]["kind"],"child process creation")
            self.assertIn("SETH_LOCAL_REFUSAL ",result["output"])
            self.assertEqual(result["isolation"],"local_subprocess")
    def test_local_runner_blocks_write_outside_temp_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"placeholder")
            outside=root/"marker.txt"
            (checks/"probe.py").write_text(
                'import json\nfrom pathlib import Path\n'
                'Path('+repr(str(outside))+').write_text("changed outside")\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"refused")
            self.assertEqual(result["exit_code"],86)
            self.assertIn("local_subprocess audit refused",result["error"])
            self.assertIn("write outside temporary copy blocked",result["error"])
            self.assertEqual(result["refusal"]["kind"],"write outside temporary copy")
            self.assertIn("SETH_LOCAL_REFUSAL ",result["output"])
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertEqual(outside.read_text(),"original")
            self.assertFalse((root/"created.txt").exists())
    def test_local_runner_blocks_ctypes_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import ctypes\n'
                'import json\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"refused")
            self.assertEqual(result["exit_code"],86)
            self.assertIn("local_subprocess audit refused",result["error"])
            self.assertIn("ctypes use blocked",result["error"])
            self.assertIn("ctypes",result["error"])
            self.assertEqual(result["refusal"]["kind"],"ctypes use")
            self.assertIn("SETH_LOCAL_REFUSAL ",result["output"])
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertIn("weaker than a container",result["isolation_notice"])
    def test_local_runner_blocks_native_extension_module_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import _sqlite3\n'
                'import json\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"refused")
            self.assertEqual(result["exit_code"],86)
            self.assertIn("local_subprocess audit refused",result["error"])
            self.assertIn("native extension module loading blocked",result["error"])
            self.assertIn("_sqlite3",result["error"])
            self.assertEqual(result["refusal"]["kind"],"native extension module loading")
            self.assertIn("SETH_LOCAL_REFUSAL ",result["output"])
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertIn("weaker than a container",result["isolation_notice"])
    def test_local_runner_normal_pure_python_probe_still_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import json,hashlib\n'
                'digest=hashlib.sha256(b"pure-python").hexdigest()\n'
                'print("DIGEST="+digest)\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"passed")
            self.assertNotIn("SETH_LOCAL_REFUSAL",result["output"])
            self.assertNotIn("refusal",result)
            self.assertIn("DIGEST=",result["output"])
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertIn("weaker than a container",result["isolation_notice"])
    def test_local_runner_timeout_is_clear_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import json,time\nfrom pathlib import Path\n'
                'Path("marker.txt").write_text("changed before timeout")\n'
                'time.sleep(5)\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            result=d.sandbox(root,checks,"regression",None,timeout=0.3,local_runner=True)
            self.assertEqual(result["status"],"timeout")
            self.assertIsNone(result["exit_code"])
            self.assertIn("timeout",result["error"])
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertIn("weaker than a container",result["isolation_notice"])
            self.assertLess(result["seconds"],3)
            self.assertEqual((root/"marker.txt").read_text(),"original")
    def test_local_runner_does_not_inherit_environment_secrets(self):
        secret="naroth-local-secret-value-never-expose"
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,
                'import json,os\n'
                'value=os.environ.get("NAROTH_TEST_SECRET")\n'
                'print("SECRET_SEEN="+(value or "missing"))\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n')
            with patch.dict(os.environ,{"NAROTH_TEST_SECRET":secret}):
                result=d.sandbox(root,checks,"regression",None,timeout=5,local_runner=True)
            self.assertEqual(result["status"],"passed")
            self.assertIn("SECRET_SEEN=missing",result["output"])
            self.assertNotIn(secret,result["output"])
            self.assertEqual(result["isolation"],"local_subprocess")
            self.assertIn("weaker than a container",result["isolation_notice"])

if __name__=="__main__":unittest.main()
