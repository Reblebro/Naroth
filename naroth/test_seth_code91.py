import os,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from seth_code91 import Workspace,git,sha,snapshot,run_agent,relpath,sandbox_test

class CodeAgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"original";self.root.mkdir()
        git(self.root,"init")
        (self.root/"calc.py").write_text("def add(a, b):\n    return a - b\n")
        (self.root/"README.md").write_text("Example\n")
        git(self.root,"add",".")
        git(self.root,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","initial")
        self.scratch=Path(self.tmp.name)/"scratch"
        self.source,self.head,self.dirty=snapshot(self.root,self.scratch)
        self.ws=Workspace(self.scratch)
    def test_multi_file_loop(self):
        calls=iter(range(5))
        def model(messages):
            i=next(calls)
            actions=[{"tool":"read","path":"calc.py"},
                     {"tool":"replace","path":"calc.py","sha256":sha((self.scratch/"calc.py").read_bytes()),"old":"a - b","new":"a + b"},
                     {"tool":"create","path":"test_calc.py","content":"from calc import add\nassert add(2,3)==5\n"},
                     {"tool":"diff"},{"tool":"finish","summary":"Changed calculation and added a test"}]
            return actions[i]
        p,r=run_agent(self.ws,"repair add",model,10)
        self.assertEqual(r["status"],"finished")
        self.assertIn(b"a + b",p)
        self.assertIn(b"test_calc.py",p)
        self.assertEqual((self.root/"calc.py").read_text(),"def add(a, b):\n    return a - b\n")
        self.assertFalse((self.root/"test_calc.py").exists())
        self.assertFalse(r["all_approved_tests_passed_on_final_patch"])
        patchfile=Path(self.tmp.name)/"change.patch";patchfile.write_bytes(p)
        git(self.root,"apply","--check",str(patchfile))
    def test_stale_and_paths(self):
        with self.assertRaises(ValueError):
            self.ws.dispatch({"tool":"replace","path":"calc.py","sha256":"wrong","old":"a - b","new":"a + b"})
        for p in ("../outside","/etc/passwd",".git/config",".env.local","key.pem"):
            with self.assertRaises(ValueError):relpath(p)
        (self.scratch/"link").symlink_to(self.root/"calc.py")
        self.ws.tracked.add("link")
        with self.assertRaises(ValueError):self.ws.dispatch({"tool":"read","path":"link"})
    def test_create_refuses_existing_file(self):
        before=(self.scratch/"calc.py").read_text()
        with self.assertRaises(ValueError):
            self.ws.dispatch({"tool":"create","path":"calc.py","content":"overwritten\n"})
        self.assertEqual((self.scratch/"calc.py").read_text(),before)
    def test_only_approved_test(self):
        with self.assertRaises(ValueError):self.ws.dispatch({"tool":"test","index":0})
        ws=Workspace(self.scratch,[["python3","-m","unittest"]])
        with patch("seth_code91.sandbox_test",return_value={"status":"passed","command":["python3","-m","unittest"]}):
            result=ws.dispatch({"tool":"test","index":0})
        self.assertEqual(result["patch_sha256"],sha(ws.patch()))
    def test_dirty_snapshot(self):
        (self.root/"calc.py").write_text("dirty\n")
        dest=Path(self.tmp.name)/"second"
        _,_,dirty=snapshot(self.root,dest)
        self.assertTrue(dirty)
        self.assertIn("a - b",(dest/"calc.py").read_text())
    def test_no_unsandboxed_execution(self):
        with patch("seth_code91.shutil.which",return_value=None):
            self.assertEqual(sandbox_test(self.scratch,["python3"],10)["status"],"unavailable")
    def test_git_metadata_readonly_mount(self):
        from unittest.mock import MagicMock
        proc=MagicMock();proc.returncode=0
        with patch("seth_code91.shutil.which",return_value="/usr/bin/bwrap"), patch("seth_code91.subprocess.Popen",return_value=proc) as popen:
            sandbox_test(self.scratch,["python3","--version"],10)
        cmd=popen.call_args.args[0]
        i=cmd.index("/work/.git")
        self.assertEqual(cmd[i-2:i+1],["--ro-bind",str(self.scratch/".git"),"/work/.git"])
        self.assertIn("--unshare-all",cmd)
        self.assertIn("--clearenv",cmd)
    def test_retry_after_timeout(self):
        actions=iter([TimeoutError("timed out"),{"tool":"read","path":"calc.py"},{"tool":"finish","summary":"No edit"}])
        def model(messages):
            a=next(actions)
            if isinstance(a,Exception):raise a
            return a
        p,r=run_agent(self.ws,"inspect",model,5)
        self.assertEqual(r["status"],"finished")
        self.assertEqual(r["actions"][0]["status"],"retry")
    def test_identical_read_stalls(self):
        def model(messages):return {"tool":"read","path":"calc.py"}
        p,r=run_agent(self.ws,"inspect",model,20)
        self.assertEqual(r["status"],"stalled")
        self.assertLess(len(r["actions"]),20)
        self.assertEqual(p,b"")
    def test_distinct_ranges_allowed(self):
        actions=iter([{"tool":"read","path":"calc.py","start":1,"end":1},{"tool":"read","path":"calc.py","start":2,"end":2},{"tool":"finish","summary":"No edit"}])
        _,r=run_agent(self.ws,"inspect",lambda m:next(actions),5)
        self.assertEqual(r["actions"][1]["status"],"ok")
    def test_read_only_loop_diffs_only_at_finalization(self):
        actions=iter([{"tool":"read","path":"calc.py"},{"tool":"list"},{"tool":"search","query":"return"},{"tool":"finish","summary":"Inspected"}])
        with patch.object(self.ws,"patch",wraps=self.ws.patch) as diff:
            _,report=run_agent(self.ws,"inspect",lambda m:next(actions),8)
        self.assertEqual(report["status"],"finished")
        self.assertEqual(diff.call_count,1)
    def test_timeout_allows_source_reread(self):
        read={"tool":"read","path":"calc.py"}
        actions=iter([read,TimeoutError("timed out"),read,{"tool":"finish","summary":"Inspected"}])
        def model(messages):
            a=next(actions)
            if isinstance(a,Exception):raise a
            return a
        _,report=run_agent(self.ws,"inspect",model,8)
        self.assertEqual(report["actions"][2]["status"],"ok")
    def test_test_attempt_invalidates_observations(self):
        read={"tool":"read","path":"calc.py"}
        actions=iter([read,{"tool":"test","index":0},read,{"tool":"finish","summary":"Inspected"}])
        _,report=run_agent(self.ws,"inspect",lambda m:next(actions),8)
        self.assertEqual(report["actions"][1]["status"],"error")
        self.assertEqual(report["actions"][2]["status"],"ok")
    def test_search(self):
        self.assertEqual(self.ws.dispatch({"tool":"search","query":"return"})["matches"][0]["path"],"calc.py")
    def test_replace_requires_unique_existing_text(self):
        before=(self.scratch/"calc.py").read_bytes()
        self.assertGreater(before.decode().count("a"),1)
        for old in ("absent text","a"):
            with self.subTest(old=old),self.assertRaisesRegex(ValueError,"old text must occur exactly once"):
                self.ws.dispatch({"tool":"replace","path":"calc.py","sha256":sha(before),
                                  "old":old,"new":"replacement"})
            self.assertEqual((self.scratch/"calc.py").read_bytes(),before)
    def test_model_errors_three_times_report_model_error(self):
        calls=[]
        def model(messages):
            calls.append(messages)
            raise ValueError("local model failed")
        patch_bytes,report=run_agent(self.ws,"inspect",model,5)
        self.assertEqual(len(calls),3)
        self.assertEqual(report["status"],"model_error")
        self.assertEqual(report["summary"],"local model failed")
        self.assertEqual([a["status"] for a in report["actions"]],["retry","retry","model_error"])
        self.assertEqual(patch_bytes,b"")
if __name__=="__main__":unittest.main()
