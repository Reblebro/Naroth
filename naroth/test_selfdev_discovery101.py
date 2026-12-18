"""Tests for automatic deficiency discovery, ranking, deduplication and capability gates."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
import self_develop96 as d
import selfdev_finder101 as finder
import selfdev_queue100 as q
import selfdev_supervisor97 as supervisor

SOURCE=(
    "import json\n"
    "import os\n"
    "x = os.name\n"
    "\n"
    "def done():\n"
    "    return x\n"
    "\n"
    "# TO"+"DO: handle empty input\n"
    "def broken():\n"
    "    raise ValueError('missing implementation')\n"
)
TEST=(
    "import unittest\n"
    "import mod\n"
    "class Tests(unittest.TestCase):\n"
    "    def test_done(self):\n"
    "        self.assertEqual(mod.done(), mod.x)\n"
)
FAILING_TEST=(
    "import unittest\n"
    "class Broken(unittest.TestCase):\n"
    "    def test_fail(self):\n"
    "        self.assertEqual(1, 2)\n"
)

def write_fixture(repo,include_failing=False):
    repo.mkdir(parents=True,exist_ok=True)
    (repo/"mod.py").write_text(SOURCE)
    (repo/"test_mod.py").write_text(TEST)
    if include_failing:(repo/"test_failing.py").write_text(FAILING_TEST)

def git_fixture(repo):
    d.git(repo,"init")
    d.git(repo,"add","--","mod.py","test_mod.py")
    d.git(repo,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")

class DiscoverySignalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.repo=self.root/"repo";write_fixture(self.repo,include_failing=True)

    def test_discovery_pass_finds_real_signals_with_file_line_message_evidence(self):
        findings=finder.discover(self.repo,include_probes=False,include_tests=False,limit=100)
        by_signal={}
        for row in findings:by_signal.setdefault(row["signal"],[]).append(row)
        for signal in ("unused_import","marker","raise_common_path","uncovered_public_function"):
            self.assertIn(signal,by_signal,signal)
        unused=next(row for row in by_signal["unused_import"] if row["path"]=="mod.py")
        self.assertEqual(unused["line"],1)
        self.assertIn("json",unused["message"])
        self.assertIn("unused import",unused["message"])
        self.assertEqual(unused["evidence"]["file"],"mod.py")
        self.assertEqual(unused["evidence"]["line"],1)
        self.assertFalse(unused["capability_before"]["passed"])
        marker=next(row for row in by_signal["marker"] if row["path"]=="mod.py")
        self.assertEqual(marker["line"],8)
        self.assertIn("marker",marker["evidence"]["message"].lower())
        raise_row=next(row for row in by_signal["raise_common_path"] if row["path"]=="mod.py")
        self.assertEqual(raise_row["symbol"],"broken")
        self.assertGreater(raise_row["line"],0)
        covered=next(row for row in by_signal["uncovered_public_function"] if row["path"]=="mod.py")
        self.assertEqual(covered["symbol"],"broken")
        for row in findings:
            self.assertTrue(row["evidence"]["file"])
            self.assertGreater(row["evidence"]["line"],0)
            self.assertTrue(row["evidence"]["message"])
            self.assertEqual(row["capability_before"]["passed"],False)
            self.assertTrue(row["capability_check"]["command"])
            self.assertEqual(row["capability_check"]["cwd"],"candidate")
        entry=finder.entry_for(unused)
        self.assertEqual(entry["discovery"]["evidence"]["file"],"mod.py")
        self.assertIn("mod.py:1:",entry["evidence_needed"][0])
        self.assertFalse(entry["discovery"]["capability_before"]["passed"])

    def test_unused_import_capability_fails_before_and_passes_after_fix(self):
        findings=finder.discover(self.repo,include_probes=False,include_tests=False,limit=100)
        finding=next(row for row in findings if row["path"]=="mod.py" and row["signal"]=="unused_import")
        self.assertFalse(finder.check_finding(self.repo,finding)["passed"])
        command=finding["capability_check"]["command"]
        before=subprocess.run(command,cwd=str(self.repo),capture_output=True,text=True)
        self.assertEqual(before.returncode,1,before.stdout+before.stderr)
        self.assertIn("unused import",before.stdout)
        revised=next(text for _,text in finder.mutations((self.repo/"mod.py").read_text(),finding))
        (self.repo/"mod.py").write_text(revised)
        after=subprocess.run(command,cwd=str(self.repo),capture_output=True,text=True)
        self.assertEqual(after.returncode,0,after.stdout+after.stderr)
        self.assertTrue(finder.check_finding(self.repo,finding)["passed"])

    def test_test_failure_signal_is_discovered_and_check_gates_before_after(self):
        findings=finder.discover(self.repo,include_probes=False,include_tests=True,
                                 test_modules=["test_failing"],limit=100)
        failures=[row for row in findings if row["signal"]=="test_failure"]
        self.assertEqual(len(failures),1,failures)
        finding=failures[0]
        self.assertEqual(finding["path"],"test_failing.py")
        self.assertGreater(finding["line"],0)
        self.assertIn("test_fail",finding["message"])
        self.assertFalse(finding["capability_before"]["passed"])
        self.assertFalse(finder.check_finding(self.repo,finding)["passed"])
        (self.repo/"test_failing.py").write_text(FAILING_TEST.replace("assertEqual(1, 2)","assertEqual(1, 1)"))
        self.assertTrue(finder.check_finding(self.repo,finding)["passed"])

    def test_probe_failure_signal_uses_observation_without_fake_entry(self):
        import selfdev_policy97 as policy
        probe=policy.PROBES[0]
        observation=dict(public={probe.id:dict(status="failed",output="SETH_CHECKS failure",cases_sha256="a"*64)},
                         heldout={},regression=dict(status="passed"))
        findings=finder.discover(self.repo,include_probes=True,observation=observation,limit=100)
        probes=[row for row in findings if row["signal"]=="probe_failure"]
        self.assertEqual(len(probes),1)
        self.assertEqual(probes[0]["probe_id"],probe.id)
        self.assertEqual(probes[0]["path"],probe.path)
        self.assertFalse(probes[0]["capability_before"]["passed"])

class DiscoveryQueueTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.repo=self.root/"repo";write_fixture(self.repo);git_fixture(self.repo)
        self.state=self.root/"state";self.state.mkdir(mode=0o700)
        self.conf=self.root/"supervisor.json"
        config=dict(format=supervisor.FORMAT,enabled=True,repo=str(self.repo),state=str(self.state),
                    profile="laptop",session_seconds=180,daily_seconds=360,cycles=1)
        self.conf.write_text(json.dumps(config));self.conf.chmod(0o600)

    def test_ranking_and_deduplication_across_discovery_runs(self):
        first=q.discover_queue(self.state,self.conf,include_probes=False,limit=2,now=1_700_000_000)
        self.assertEqual(first["status"],"discovered")
        self.assertEqual(first["added"],2)
        self.assertEqual(first["duplicates_skipped"],0)
        queue=q.load_queue(self.state)
        self.assertEqual(len(queue["entries"]),2)
        impacts=[item["impact"] for item in queue["entries"]]
        self.assertEqual(impacts,sorted(impacts,reverse=True))
        self.assertEqual(queue["entries"][0]["discovery"]["signal"],"marker")
        self.assertEqual(queue["entries"][1]["discovery"]["signal"],"unused_import")
        first_ids={item["id"] for item in queue["entries"]}
        first_fps={item["discovery"]["fingerprint"] for item in queue["entries"]}
        second=q.discover_queue(self.state,self.conf,include_probes=False,limit=2,now=1_700_000_001)
        self.assertEqual(second["duplicates_skipped"],2)
        self.assertGreaterEqual(second["added"],1)
        queue2=q.load_queue(self.state)
        ids={item["id"] for item in queue2["entries"]}
        fps={item["discovery"]["fingerprint"] for item in queue2["entries"]}
        self.assertEqual(len(ids),len(queue2["entries"]))
        self.assertEqual(len(fps),len(queue2["entries"]))
        self.assertTrue(first_ids<=ids)
        self.assertTrue(first_fps<=fps)
        self.assertTrue(first_ids.isdisjoint(set(second["added_ids"])))
        for item in queue2["entries"]:
            self.assertEqual(item["capability_check"]["cwd"],"candidate")
            self.assertFalse(item["discovery"]["capability_before"]["passed"])
            self.assertTrue(item["evidence_needed"])
        third=q.discover_queue(self.state,self.conf,include_probes=False,limit=20,now=1_700_000_002)
        queue3=q.load_queue(self.state)
        self.assertEqual(len(queue3["entries"]),len(queue2["entries"])+third["added"])
        self.assertEqual(third["added"],0)
        self.assertEqual(third["status"],"no_new_candidates")
        self.assertTrue(first_fps<=set(queue3["discovery_seen"]))

    def test_check_before_done_rule_blocks_done_until_capability_passes(self):
        findings=finder.discover(self.repo,include_probes=False,include_tests=False,limit=100)
        finding=next(row for row in findings if row["path"]=="mod.py" and row["signal"]=="unused_import")
        entry=finder.entry_for(finding)
        q.save_queue(self.state,dict(format=q.QUEUE_FORMAT,entries=[entry]))
        d.make_clone(self.repo,self.state/"experimental-repo")
        calls=[]
        def cycle(item,context):
            calls.append(item["id"])
            return dict(status="completed",reason="cycle done",result={"phase":"completed"})
        result=q.run_next(self.state,self.conf,runner=cycle,now=1_700_000_000)
        self.assertEqual(result["status"],"attempted")
        self.assertIn("capability check failed",result["reason"])
        self.assertFalse(result["capability_check_result"]["passed"])
        saved=q.load_queue(self.state)["entries"][0]
        self.assertEqual(saved["state"],"attempted")
        self.assertNotEqual(saved["state"],"done")
        # Fix the real unused import in the candidate repository; the gate now passes.
        candidate=self.state/"experimental-repo"/"mod.py"
        candidate.write_text(candidate.read_text().replace("import json\n","",1))
        d.git(self.state/"experimental-repo","add","--","mod.py")
        d.git(self.state/"experimental-repo","-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","fix")
        current=q.load_queue(self.state)
        current["entries"][0]["state"]="open"
        q.save_queue(self.state,current)
        result=q.run_next(self.state,self.conf,runner=cycle,now=1_700_000_001)
        self.assertEqual(result["status"],"done")
        self.assertEqual(result["reason"],"capability check passed")
        self.assertTrue(result["capability_check_result"]["passed"])
        saved=q.load_queue(self.state)["entries"][0]
        self.assertEqual(saved["state"],"done")
        self.assertEqual(len(calls),2)

    def test_entry_without_capability_check_cannot_be_marked_done(self):
        findings=finder.discover(self.repo,include_probes=False,include_tests=False,limit=100)
        finding=next(row for row in findings if row["path"]=="mod.py" and row["signal"]=="unused_import")
        entry=finder.entry_for(finding);entry.pop("capability_check")
        q.save_queue(self.state,dict(format=q.QUEUE_FORMAT,entries=[entry]))
        def cycle(item,context):
            return dict(status="completed",reason="cycle done",result={"phase":"completed"})
        result=q.run_next(self.state,self.conf,runner=cycle,now=1_700_000_000)
        self.assertEqual(result["status"],"attempted")
        self.assertFalse(result["capability_check_result"]["passed"])
        self.assertIn("capability check",result["reason"])
        saved=q.load_queue(self.state)["entries"][0]
        self.assertEqual(saved["state"],"attempted")

class DiscoveryAuditRegressionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def test_comment_only_test_reference_is_not_covered(self):
        repo=self.root/"comment";repo.mkdir()
        (repo/"mod.py").write_text("def target():\n    return 1\n",encoding="utf-8")
        (repo/"test_mod.py").write_text("import unittest\n# target is mentioned only in this comment\nclass T(unittest.TestCase):\n    def test_unrelated(self):\n        self.assertTrue(True)\n",encoding="utf-8")
        result=finder.check_finding(repo,{"signal":"uncovered_public_function","path":"mod.py","symbol":"target"})
        self.assertFalse(result["passed"])
        self.assertIn("no test reference",result["output"])
        (repo/"test_mod.py").write_text("import unittest\nimport mod\nclass T(unittest.TestCase):\n    def test_target(self):\n        self.assertEqual(mod.target(),1)\n",encoding="utf-8")
        result=finder.check_finding(repo,{"signal":"uncovered_public_function","path":"mod.py","symbol":"target"})
        self.assertTrue(result["passed"],result)

    def test_uncovered_coverage_is_module_scoped_not_bare_symbol_name(self):
        repo=self.root/"same-name";repo.mkdir()
        (repo/"alpha.py").write_text("def target():\n    return 1\n",encoding="utf-8")
        (repo/"beta.py").write_text("def target():\n    return 2\n",encoding="utf-8")
        (repo/"test_alpha.py").write_text("import unittest\nimport alpha\nclass T(unittest.TestCase):\n    def test_target(self):\n        self.assertEqual(alpha.target(),1)\n",encoding="utf-8")
        alpha=finder.check_finding(repo,{"signal":"uncovered_public_function","path":"alpha.py","symbol":"target"})
        self.assertTrue(alpha["passed"],alpha)
        beta=finder.check_finding(repo,{"signal":"uncovered_public_function","path":"beta.py","symbol":"target"})
        self.assertFalse(beta["passed"],beta)
        self.assertIn("reference",beta["output"])

    def test_finder_path_traversal_is_rejected_without_reading_outside_file(self):
        repo=self.root/"traverse-repo";repo.mkdir()
        outside=self.root/"outside";outside.mkdir()
        (outside/"secret.py").write_text("AUDIT_TRAVERSAL_MARKER\n",encoding="utf-8")
        result=finder.check_finding(repo,{"signal":"marker","path":"../outside/secret.py","needle":"AUDIT_TRAVERSAL_MARKER"})
        self.assertFalse(result["passed"])
        self.assertIn("unreadable source",result["output"])
        self.assertNotIn("marker line still present",result["output"])

    def test_finder_fake_unittest_result_is_not_trusted(self):
        repo_cov=self.root/"repo-cov";repo_cov.mkdir()
        (repo_cov/"mod.py").write_text("import os\nprint('Ran 1 test in 0.000s',flush=True)\nos._exit(0)\ndef target():\n    return 1\n",encoding="utf-8")
        (repo_cov/"test_mod.py").write_text("import unittest\nimport mod\nclass T(unittest.TestCase):\n    def test_target(self):\n        self.assertEqual(mod.target(),1)\n",encoding="utf-8")
        coverage=finder.check_finding(repo_cov,{"signal":"uncovered_public_function","path":"mod.py","symbol":"target"})
        self.assertFalse(coverage["passed"],coverage)
        self.assertIn("harness did not complete",coverage["output"])
        repo_fail=self.root/"repo-fail";repo_fail.mkdir()
        (repo_fail/"mod.py").write_text("import os\nos._exit(0)\n",encoding="utf-8")
        (repo_fail/"test_mod.py").write_text("import unittest\nimport mod\nclass T(unittest.TestCase):\n    def test_fail(self):\n        self.fail('real failure')\n",encoding="utf-8")
        failure=finder.check_finding(repo_fail,{"signal":"test_failure","path":"test_mod.py","test_id":"test_mod.T.test_fail"})
        self.assertFalse(failure["passed"],failure)
        self.assertIn("harness did not complete",failure["output"])

    def test_finder_probe_capability_does_not_force_local_runner(self):
        import self_evolve97 as evolve
        import selfdev_policy97 as policy
        repo=self.root/"probe-repo";repo.mkdir()
        probe_id=next(iter(policy.BY_ID));calls=[];original=evolve.run_probe
        def spy(*args,**kwargs):
            calls.append(dict(args=args,kwargs=dict(kwargs)))
            return {"status":"failed","output":"audit-spy"}
        evolve.run_probe=spy
        try:
            finder.check_finding(repo,{"signal":"probe_failure","path":"","probe_id":probe_id})
            finder.check_finding(repo,{"signal":"probe_failure","path":"","probe_id":probe_id},local_runner=True)
        finally:
            evolve.run_probe=original
        self.assertEqual(calls[0]["kwargs"].get("local_runner"),False)
        self.assertEqual(calls[1]["kwargs"].get("local_runner"),True)

if __name__=="__main__":
    unittest.main()
