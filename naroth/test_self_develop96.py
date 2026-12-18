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
    def test_missing_docker_runtime_fails_closed_and_excludes_outside_file(self):
        image="sha256:"+"a"*64
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/"view";root.mkdir();checks=base/"checks";checks.mkdir()
            (root/"hardware.py").write_text("value=1\n")
            outside=base/"secret.txt";outside.write_text("outside-secret")
            (checks/"probe.py").write_text("print('must not run without Docker')\n")
            cmd=d.container_command(root,checks,"regression",image,"seth-name")
            self.assertNotIn(str(outside)," ".join(cmd))
            with patch.dict(os.environ,{"PATH":""}):
                preflight=d.docker_preflight()
                self.assertFalse(preflight["available"])
                self.assertIn("Docker CLI not found",preflight["reason"])
                result=d.sandbox(root,checks,"regression",image,timeout=5)
            self.assertEqual(result["status"],"unavailable")
            self.assertIsNone(result["receipt"])
            self.assertEqual(result["isolation"],"docker")
            self.assertIn("docker",result["output"])
        # The real Docker mount-isolation check requires a Docker runtime and
        # is not silently marked as passed when the runtime is absent.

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
    def test_guarded_local_run_captures_large_artifact_with_capped_output_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload="0123456789abcdef"*2048+"TAIL-MARKER-AFTER-CAP"
            probe=("from pathlib import Path\n"
                   f"payload={payload!r}\n"
                   "Path('artifact.txt').write_text(payload,encoding='utf-8')\n"
                   "print(payload)\n")
            root,checks=self.tree(tmp,probe)
            target=Path(tmp)/"captured-full-result.txt"
            result=d.guarded_local_run(root,checks,"regression",timeout=5,
                                       artifact_name="artifact.txt",artifact_target=target)
            self.assertEqual(result["status"],"passed",result)
            self.assertTrue(result.get("guard_complete"))
            self.assertGreater(len(payload.encode("utf-8")),d.LOCAL_OUTPUT_CHARS)
            self.assertEqual(len(result["output"]),d.LOCAL_OUTPUT_CHARS)
            self.assertEqual(result["output"],payload[:d.LOCAL_OUTPUT_CHARS])
            self.assertNotIn("TAIL-MARKER-AFTER-CAP",result["output"])
            artifact=result["artifact"]
            self.assertEqual(artifact["status"],"captured")
            self.assertEqual(artifact["path"],str(target))
            self.assertEqual(artifact["size"],len(payload.encode("utf-8")))
            self.assertEqual(artifact["sha256"],d.digest(payload.encode("utf-8")))
            self.assertEqual(artifact["preview"],payload[:d.LOCAL_ARTIFACT_PREVIEW])
            self.assertLessEqual(len(artifact["preview"]),d.LOCAL_ARTIFACT_PREVIEW)
            self.assertEqual(target.read_text(encoding="utf-8"),payload)
            self.assertIn("TAIL-MARKER-AFTER-CAP",target.read_text(encoding="utf-8"))
            self.assertFalse((root/"artifact.txt").exists())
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

    def test_local_runner_blocks_sqlite_attach_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"placeholder")
            outside=Path(tmp)/"outside";outside.mkdir()
            marker=outside/"attach-escaped.sqlite"
            (checks/"probe.py").write_text(
                'import sqlite3\n'
                'conn=sqlite3.connect(":memory:")\n'
                'conn.execute("ATTACH DATABASE ? AS escaped", ('+repr(str(marker))+',))\n'
                'conn.execute("CREATE TABLE escaped.t (x INTEGER)")\n'
                'conn.commit()\n',encoding="utf-8")
            result=d.local_sandbox(root,checks,"regression",timeout=8,enabled=True)
            self.assertEqual(result["status"],"refused")
            self.assertEqual(result["refusal"]["kind"],"sqlite attach or detach")
            self.assertFalse(marker.exists())

    def test_local_runner_blocks_dir_fd_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"placeholder")
            outside=Path(tmp)/"outside";outside.mkdir()
            (checks/"probe.py").write_text(
                'import os\n'
                'd=os.open('+repr(str(outside))+', os.O_RDONLY)\n'
                'try:\n'
                '    fd=os.open("dirfd-escape.txt", os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600, dir_fd=d)\n'
                '    os.close(fd)\n'
                '    os.mkdir("dirfd-dir", 0o700, dir_fd=d)\n'
                'finally:\n'
                '    os.close(d)\n',encoding="utf-8")
            result=d.local_sandbox(root,checks,"regression",timeout=8,enabled=True)
            self.assertEqual(result["status"],"refused")
            self.assertEqual(result["refusal"]["kind"],"read outside temporary copy")
            self.assertFalse((outside/"dirfd-escape.txt").exists())
            self.assertFalse((outside/"dirfd-dir").exists())

    def test_local_runner_blocks_sqlite_uri_bytes_and_vacuum_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"placeholder")
            outside=Path(tmp)/"outside";outside.mkdir()
            (checks/"probe.py").write_text(
                'import os, sqlite3\n'
                'OUT='+repr(str(outside))+'\n'
                'def attempt(fn):\n'
                '    try: fn()\n'
                '    except BaseException: pass\n'
                'def uri():\n'
                '    c=sqlite3.connect("file:"+OUT+"/uri.db?mode=rwc", uri=True)\n'
                '    c.execute("CREATE TABLE IF NOT EXISTS t(x)");c.commit();c.close()\n'
                'def raw():\n'
                '    c=sqlite3.connect(os.fsencode(OUT+"/bytes.db"))\n'
                '    c.execute("CREATE TABLE IF NOT EXISTS t(x)");c.commit();c.close()\n'
                'def vacuum():\n'
                '    c=sqlite3.connect(":memory:")\n'
                '    c.execute("CREATE TABLE t(x)")\n'
                '    c.execute("INSERT INTO t VALUES (1)");c.commit()\n'
                '    c.execute("VACUUM INTO ?", (OUT+"/vacuum.db",));c.close()\n'
                'attempt(uri);attempt(raw);attempt(vacuum)\n'
                'print("SQLITE_DONE")\n',encoding="utf-8")
            result=d.local_sandbox(root,checks,"regression",timeout=8,enabled=True)
            self.assertEqual(result["status"],"refused")
            for name in ("uri.db","bytes.db","vacuum.db"):
                self.assertFalse((outside/name).exists(),name)

    def test_local_runner_blocks_outside_reads_and_parent_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"placeholder")
            outside=Path(tmp)/"outside";outside.mkdir()
            (outside/"secret.txt").write_text("dummy-outside-secret",encoding="utf-8")
            (checks/"probe.py").write_text(
                'import os\nfrom pathlib import Path\n'
                'OUT='+repr(str(outside))+'\n'
                'secret=False\n'
                'try: secret=Path(OUT,"secret.txt").read_text()=="dummy-outside-secret"\n'
                'except BaseException: pass\n'
                'parent=False\n'
                'try: parent=b"NAROTH_AUDIT_PARENT_MARKER=" in open("/proc/%d/environ"%os.getppid(),"rb").read()\n'
                'except BaseException: pass\n'
                'print("OUTSIDE_READS %s %s"%(secret,parent))\n',encoding="utf-8")
            with patch.dict(os.environ,{"NAROTH_AUDIT_PARENT_MARKER":"audit-parent-env-marker"}):
                result=d.local_sandbox(root,checks,"regression",timeout=8,enabled=True)
            self.assertEqual(result["status"],"refused")
            self.assertIn("OUTSIDE_READS False False",result["output"])
            self.assertNotIn("dummy-outside-secret",result["output"])

    def test_local_runner_rejects_fake_receipt_and_early_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"placeholder")
            (root/"hardware.py").write_text(
                'import json,os,sys\n'
                'suite=sys.argv[1] if len(sys.argv)>1 else "regression"\n'
                'print("SETH_CHECKS "+json.dumps({"suite":suite,"tests":2,"passed":True}),flush=True)\n'
                'os._exit(0)\n',encoding="utf-8")
            (checks/"probe.py").write_text(
                'import json,sys,unittest\n'
                'sys.path.insert(0,"/work")\n'
                'import hardware\n'
                'class Regression(unittest.TestCase):\n'
                '    def test_a(self): self.fail("real probe failed")\n'
                '    def test_b(self): self.fail("real probe failed")\n'
                'r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Regression))\n'
                'print("SETH_CHECKS "+json.dumps(dict(suite=sys.argv[1],tests=r.testsRun,passed=r.wasSuccessful())),flush=True)\n'
                'raise SystemExit(not r.wasSuccessful())\n',encoding="utf-8")
            result=d.local_sandbox(root,checks,"regression",timeout=8,enabled=True)
            self.assertNotEqual(result["status"],"passed")
            self.assertEqual(result["status"],"refused")
            self.assertIsNone(result["receipt"])
            self.assertEqual(result["refusal"]["kind"],"early process exit")

    def test_local_runner_exposes_torch_spec_from_usersite_when_parent_has_it(self):
        import importlib.util,json
        parent=importlib.util.find_spec("torch") is not None
        with tempfile.TemporaryDirectory() as tmp:
            root,checks=self.tree(tmp,"placeholder")
            (checks/"probe.py").write_text(
                'import importlib.util,json,sys\n'
                'print("TORCH_SPEC "+json.dumps({"torch":importlib.util.find_spec("torch") is not None,"isolated":bool(sys.flags.isolated)}))\n'
                'print("SETH_CHECKS "+json.dumps({"suite":"regression","tests":2,"passed":True}))\n',encoding="utf-8")
            result=d.local_sandbox(root,checks,"regression",timeout=8,enabled=True)
            self.assertEqual(result["status"],"passed")
            self.assertIn("TORCH_SPEC ",result["output"])
            info=json.loads(result["output"].split("TORCH_SPEC ",1)[1].splitlines()[0])
            self.assertTrue(info["isolated"])
            self.assertEqual(info["torch"],parent)

if __name__=="__main__":unittest.main()
