"""Tests for automatic repair planners and the signed multi-file repair path."""
import hashlib,json,os,secrets,shutil,tempfile,time,unittest
from pathlib import Path
import self_develop96 as d
import selfdev_evidence97 as evidence
import selfdev_finder101 as finder
import selfdev_policy97 as policy
import selfdev_queue100 as q
import selfdev_repair101 as repair
import selfdev_supervisor97 as supervisor

BASE_SOURCE=(
    "import os\n"
    "x = os.name\n"
    "\n"
    "def done():\n"
    "    return x\n"
    "\n"
    "# TO"+"DO: normalize clean input\n"
    "def clean(text):\n"
    "    return text.strip()\n"
    "\n"
    "def shadowed():\n"
    "    raise NotImplementedError('implementation below')\n"
    "    return 41\n"
    "\n"
    "def validate_count(value: int):\n"
    "    raise ValueError('invalid count')\n"
    "\n"
    "def impossible(value):\n"
    "    raise RuntimeError('no derivable behavior')\n"
)
BASE_TEST=(
    "import unittest\n"
    "import mod\n"
    "class Tests(unittest.TestCase):\n"
    "    def test_done(self):\n"
    "        self.assertEqual(mod.done(), mod.x)\n"
)

def write_repo(root,source=BASE_SOURCE,test=BASE_TEST,extra=None):
    root.mkdir(parents=True,exist_ok=True)
    (root/"mod.py").write_text(source)
    (root/"test_mod.py").write_text(test)
    for name,text in (extra or {}).items():(root/name).write_text(text)
    d.git(root,"init")
    names=["mod.py","test_mod.py"]+list((extra or {}).keys())
    d.git(root,"add","--",*names)
    d.git(root,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")

def apply_plan(root,plan):
    for rel,text in plan["changes"].items():
        path=root/rel
        path.write_text(text)

def make_policy_repo(root):
    root.mkdir(parents=True,exist_ok=True)
    for name in policy.VIEW:shutil.copyfile(Path(__file__).resolve().parent/name,root/name)
    (root/"mod.py").write_text(BASE_SOURCE)
    (root/"test_mod.py").write_text(BASE_TEST)
    d.git(root,"init")
    d.git(root,"add","--",*policy.VIEW,"mod.py","test_mod.py")
    d.git(root,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")

class RepairPlannerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def find(self,root,signal,symbol=None,include_tests=False,test_modules=None,extra=None):
        findings=finder.discover(root,include_probes=False,include_tests=include_tests,
                                 test_modules=test_modules,limit=200)
        rows=[row for row in findings if row["signal"]==signal]
        if symbol is not None:rows=[row for row in rows if row.get("symbol")==symbol]
        if extra:rows=[row for row in rows if extra(row)]
        self.assertTrue(rows,"no %s finding for %s"%(signal,symbol))
        return rows[0]

    def test_uncovered_planner_adds_real_test_fails_before_passes_after(self):
        repo=self.root/"repo";write_repo(repo)
        finding=self.find(repo,"uncovered_public_function","clean")
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        self.assertEqual(list(plan["changes"]),["test_mod.py"])
        self.assertIn("mod.clean(",plan["changes"]["test_mod.py"])
        self.assertIn("assertEqual",plan["changes"]["test_mod.py"])
        apply_plan(repo,plan)
        self.assertTrue(finder.check_finding(repo,finding)["passed"])
        # The generated test is real: changing the function result makes it fail.
        (repo/"mod.py").write_text(BASE_SOURCE.replace("return text.strip()","return 'WRONG'"))
        self.assertFalse(finder.check_finding(repo,finding)["passed"])

    def test_nested_package_discovery_and_real_repair_with_caps(self):
        repo=self.root/"repo"
        write_repo(repo,extra={"test_deep.py":"import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"})
        nested=repo/"pkg"/"sub"/"deep.py"
        nested.parent.mkdir(parents=True)
        nested.write_text("import json\n\ndef deep_value():\n    return 41\n")
        d.git(repo,"add","--","pkg/sub/deep.py","test_deep.py")
        d.git(repo,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","nested")
        files,stats=finder.scan_source_tree(repo)
        self.assertIn("pkg/sub/deep.py",[path.relative_to(repo).as_posix() for path in files])
        self.assertTrue(stats["recursive"])
        self.assertEqual(stats["max_files"],finder.MAX_SOURCE_FILES)
        self.assertEqual(stats["max_file_bytes"],finder.MAX_SOURCE_BYTES)
        self.assertEqual(stats["max_total_bytes"],finder.MAX_SOURCE_TOTAL_BYTES)
        findings=finder.discover(repo,include_probes=False,include_tests=False,limit=200)
        unused=next(row for row in findings if row["path"]=="pkg/sub/deep.py" and row["signal"]=="unused_import")
        self.assertEqual(unused["line"],1)
        covered=next(row for row in findings if row["path"]=="pkg/sub/deep.py" and row["signal"]=="uncovered_public_function")
        self.assertEqual(covered["symbol"],"deep_value")
        result=repair.plan_finding(repo,covered)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        self.assertIn("pkg.sub.deep",plan["changes"]["test_deep.py"])
        apply_plan(repo,plan)
        self.assertTrue(finder.check_finding(repo,covered)["passed"])

    def test_uncovered_planner_refuses_function_without_safe_test_call(self):
        repo=self.root/"repo";write_repo(repo)
        finding=self.find(repo,"uncovered_public_function","impossible")
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"refused")
        self.assertIn("cannot derive a real test call",result["reason"])
        self.assertFalse(finder.check_finding(repo,finding)["passed"])

    def test_marker_planner_never_only_deletes_comment(self):
        repo=self.root/"repo";write_repo(repo)
        finding=self.find(repo,"marker","clean",extra=lambda row:"TODO" in row["needle"])
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        self.assertEqual(sorted(plan["changes"]),["mod.py","test_mod.py"])
        # Deleting only the comment is not enough: marker capability requires real test coverage.
        (repo/"mod.py").write_text(plan["changes"]["mod.py"])
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        (repo/"test_mod.py").write_text(plan["changes"]["test_mod.py"])
        self.assertTrue(finder.check_finding(repo,finding)["passed"])
        self.assertNotIn("TO"+"DO: normalize clean input",(repo/"mod.py").read_text())

    def test_marker_planner_code_marker_uses_real_behavior_change(self):
        repo=self.root/"repo";write_repo(repo)
        finding=self.find(repo,"marker","shadowed",extra=lambda row:"NotImplementedError" in row["needle"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        self.assertTrue(plan["strategy"].startswith("resolve-marker-with-behavior:"))
        self.assertEqual(sorted(plan["changes"]),["mod.py","test_mod.py"])
        apply_plan(repo,plan)
        self.assertNotIn("NotImplementedError",(repo/"mod.py").read_text())
        self.assertTrue(finder.check_finding(repo,finding)["passed"])

    def test_marker_planner_refuses_marker_without_public_symbol(self):
        source=("def done():\n    return 1\n\n"
                "# TO"+"DO: unattached marker at end of file\n")
        repo=self.root/"repo";write_repo(repo,source=source,test="import unittest\n")
        finding=self.find(repo,"marker",extra=lambda row:"TODO" in row["needle"])
        self.assertIsNone(finding.get("symbol"))
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"refused")
        self.assertIn("refusing to only delete the comment",result["reason"])

    def test_raise_planner_shadowed_and_validation_pass_capability(self):
        repo=self.root/"repo";write_repo(repo)
        shadow=self.find(repo,"raise_common_path","shadowed")
        result=repair.plan_finding(repo,shadow)
        self.assertEqual(result["status"],"planned",result)
        self.assertIn("unblock-shadowed-raise",result["plans"][0]["strategy"])
        apply_plan(repo,result["plans"][0])
        self.assertTrue(finder.check_finding(repo,shadow)["passed"])
        self.assertIn("return 41",(repo/"mod.py").read_text())
        validation=self.find(repo,"raise_common_path","validate_count")
        result=repair.plan_finding(repo,validation)
        self.assertEqual(result["status"],"planned",result)
        self.assertIn("validate-raise-on-invalid",result["plans"][0]["strategy"])
        apply_plan(repo,result["plans"][0])
        self.assertTrue(finder.check_finding(repo,validation)["passed"])
        value,error=repair._safe_call(repo,"mod.py","validate_count",[3])
        self.assertIsNone(error);self.assertIsNone(value)
        _,error=repair._safe_call(repo,"mod.py","validate_count",["bad"])
        self.assertIsNotNone(error);self.assertIn("ValueError",error)

    def test_raise_planner_refuses_to_invent_fake_behavior(self):
        repo=self.root/"repo";write_repo(repo)
        finding=self.find(repo,"raise_common_path","impossible")
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"refused")
        self.assertIn("refusing to invent behavior",result["reason"])
        text=(repo/"mod.py").read_text()
        self.assertIn("raise RuntimeError('no derivable behavior')",text)
        self.assertFalse(finder.check_finding(repo,finding)["passed"])

    def test_failing_test_planner_binds_local_name_and_refuses_fake_fix(self):
        repo=self.root/"repo"
        write_repo(repo,source="VALUE = 4\ndef value():\n    return VALUE\n",
                   test="import unittest\nimport mod\nclass Broken(unittest.TestCase):\n"
                        "    def test_value(self):\n        self.assertEqual(VALUE, mod.VALUE)\n")
        finding=self.find(repo,"test_failure",include_tests=True,test_modules=["test_mod"])
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        self.assertIn("bind-test-name-from-local-module:VALUE",result["plans"][0]["strategy"])
        apply_plan(repo,result["plans"][0])
        self.assertTrue(finder.check_finding(repo,finding,local_runner=True)["passed"])
        # A plain wrong assertion is not repaired by weakening or inventing a value.
        repo2=self.root/"repo2"
        write_repo(repo2,source="def value():\n    return 1\n",
                   test="import unittest\nclass Bad(unittest.TestCase):\n"
                        "    def test_bad(self):\n        self.assertEqual(1, 2)\n")
        bad=self.find(repo2,"test_failure",include_tests=True,test_modules=["test_mod"])
        refused=repair.plan_finding(repo2,bad)
        self.assertEqual(refused["status"],"refused")
        self.assertIn("refusing to weaken assertions",refused["reason"])
        self.assertIn("assertEqual(1, 2)",(repo2/"test_mod.py").read_text())
        self.assertFalse(finder.check_finding(repo2,bad)["passed"])

    def test_failing_test_planner_binds_real_cli_globals_and_runs_without_skip(self):
        repo=self.root/"repo"
        cli_test=("import argparse,unittest\n"
                  "import fixture as fx\n"
                  "class Cli(unittest.TestCase):\n"
                  "    def test_value(self):\n"
                  "        self.assertEqual(VALUE, 7)\n"
                  "        self.assertEqual(fx.make_value(), 7)\n"
                  "if __name__==\"__main__\":\n"
                  "    q=argparse.ArgumentParser();q.add_argument(\"--value\");a=q.parse_args();VALUE=fx.make_value()\n")
        write_repo(repo,source="x = 1\n",test=cli_test,
                   extra={"fixture.py":"def make_value():\n    return 7\n"})
        finding=self.find(repo,"test_failure",include_tests=True,test_modules=["test_mod"])
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        self.assertEqual(plan["strategy"],"bind-cli-main-globals-from-local-modules:VALUE")
        self.assertNotIn("SkipTest",plan["changes"]["test_mod.py"])
        self.assertIn("VALUE = fx.make_value()",plan["changes"]["test_mod.py"])
        apply_plan(repo,plan)
        checked=finder.check_finding(repo,finding)
        self.assertTrue(checked["passed"],checked)
        self.assertNotIn("skipped",checked["output"])
        self.assertIn("Ran 1 test",checked["output"])
        # The repaired test executes the real value: a changed fixture value fails it.
        (repo/"fixture.py").write_text("def make_value():\n    return 8\n")
        self.assertFalse(finder.check_finding(repo,finding)["passed"])

    def test_failing_test_planner_blocks_external_cli_fixture_without_skip(self):
        repo=self.root/"repo"
        cli_test=("import argparse,unittest\n"
                  "class Cli(unittest.TestCase):\n"
                  "    def setUp(self):\n        self.name=ART.name\n"
                  "    def test_art(self):\n        self.assertTrue(self.name)\n"
                  "if __name__==\"__main__\":\n"
                  "    q=argparse.ArgumentParser();q.add_argument(\"--artifact\");a=q.parse_args();ART=a.artifact\n")
        write_repo(repo,source="x = 1\n",test=cli_test)
        finding=self.find(repo,"test_failure",include_tests=True,test_modules=["test_mod"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"refused",result)
        self.assertIn("cannot bind real CLI test globals",result["reason"])
        self.assertIn("--artifact",result["reason"])
        self.assertIn("skipping is forbidden",result["reason"])
        self.assertNotIn("SkipTest",(repo/"test_mod.py").read_text())
        self.assertFalse(finder.check_finding(repo,finding)["passed"])

    def test_test_failure_capability_command_handles_test_target_without_path(self):
        import subprocess,sys
        repo=self.root / "repo"
        write_repo(repo,source="x = 1\n",
                   test="import unittest\nclass Bad(unittest.TestCase):\n"
                        "    def test_bad(self):\n        self.assertEqual(1, 2)\n")
        finding=self.find(repo,"test_failure",include_tests=True,test_modules=["test_mod"])
        proc=subprocess.run(finding["capability_check"]["command"],cwd=str(repo),capture_output=True,text=True,timeout=60)
        self.assertEqual(proc.returncode,1,proc.stdout+proc.stderr)
        self.assertTrue(proc.stdout.lstrip().startswith("{"),proc.stdout+proc.stderr)
        result=json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertFalse(result["passed"])

    def test_probe_planner_repairs_real_probe_failure_and_refuses_unknown(self):
        repo=self.root/"repo";repo.mkdir()
        for name in policy.VIEW:shutil.copyfile(Path(__file__).resolve().parent/name,repo/name)
        path=repo/"project_logs.py";text=path.read_text()
        old=next(line for line in text.splitlines() if line.startswith("EXCEPTION = re.compile"))
        self.assertIn("Exception|Error",old)
        path.write_text(text.replace(old,"EXCEPTION = re.compile(r'Traceback \\(most recent call last\\)\\b', re.I)"))
        observation=dict(public={"python-traceback":dict(status="failed",output="failed case",cases_sha256="a"*64)},
                         heldout={},regression=dict(status="passed"))
        findings=finder.discover(repo,include_probes=True,observation=observation,limit=200)
        finding=next(row for row in findings if row["signal"]=="probe_failure" and row.get("probe_id")=="python-traceback")
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        apply_plan(repo,result["plans"][0])
        self.assertTrue(finder.check_finding(repo,finding,local_runner=True)["passed"])
        unknown=dict(finding);unknown["probe_id"]="not-a-real-probe"
        refused=repair.plan_finding(repo,unknown)
        self.assertEqual(refused["status"],"refused")
        self.assertIn("unknown probe id",refused["reason"])

    def test_queue_blocks_discovery_entry_with_clear_planner_refusal_reason(self):
        repo=self.root/"repo";write_repo(repo)
        finding=self.find(repo,"raise_common_path","impossible")
        entry=finder.entry_for(finding)
        state=self.root/"state";state.mkdir();config=self.root/"config.json"
        config.write_text(json.dumps(dict(format=supervisor.FORMAT,enabled=True,repo=str(repo),state=str(state),
                                          profile="laptop",session_seconds=180,daily_seconds=360,cycles=1)))
        config.chmod(0o600)
        q.save_queue(state,dict(format=q.QUEUE_FORMAT,entries=[entry]))
        d.make_clone(repo,state/"experimental-repo")
        reason="cannot derive real behavior for unconditional raise; refusing to invent behavior"
        def cycle(item,context):
            return dict(status="done",reason="supervisor phase completed",
                        result=dict(phase="completed",status="planner_refused",cycle_reason=reason),
                        evidence_ref=None)
        outcome=q.run_next(state,config,runner=cycle,now=1_700_000_000)
        self.assertEqual(outcome["status"],"blocked")
        self.assertIn("repair planner refused: "+reason,outcome["reason"])
        saved=q.load_queue(state)["entries"][0]
        self.assertEqual(saved["state"],"blocked")
        self.assertIn("refusing to invent behavior",saved["blocked_reason"])
        self.assertFalse(saved["capability_passed"])


    def test_argument_derivation_defaults_types_module_fixtures_path_bytes_and_side_effect(self):
        repo=self.root/"repo"
        source=(
            "import ast, subprocess\n"
            "def use_default(value: int, limit: int = 2):\n"
            "    return value + limit\n"
            "def use_tree(tree: ast.AST, text: str):\n"
            "    return isinstance(tree, ast.Module) and text == 'sample'\n"
            "def use_path(path):\n"
            "    return path.read_bytes()\n"
            "def use_bytes(raw: bytes):\n"
            "    return raw.hex()\n"
            "def dangerous():\n"
            "    return subprocess.run(['echo','x'],capture_output=True).stdout\n"
            "def done():\n"
            "    return 1\n"
        )
        test=("import unittest\nimport mod\nclass Tests(unittest.TestCase):\n"
              "    def test_done(self):\n        self.assertEqual(mod.done(),1)\n")
        write_repo(repo,source=source,test=test)
        original=(repo/"mod.py").read_text()
        mutations={
            "use_default":("return value + limit","return value + limit + 1"),
            "use_tree":("return isinstance(tree, ast.Module) and text == 'sample'","return False"),
            "use_path":("return path.read_bytes()","return b'WRONG'"),
            "use_bytes":("return raw.hex()","return 'WRONG'"),
        }
        for symbol,change in mutations.items():
            finding=dict(signal="uncovered_public_function",path="mod.py",symbol=symbol)
            result=repair.plan_finding(repo,finding)
            self.assertEqual(result["status"],"planned",(symbol,result))
            plan=result["plans"][0]
            apply_plan(repo,plan)
            checked=finder.check_finding(repo,finding)
            self.assertTrue(checked["passed"],(symbol,checked))
            self.assertNotIn("skipped",checked["output"].lower())
            (repo/"mod.py").write_text(original.replace(change[0],change[1]))
            self.assertFalse(finder.check_finding(repo,finding)["passed"],symbol)
            (repo/"mod.py").write_text(original)
        dangerous=dict(signal="uncovered_public_function",path="mod.py",symbol="dangerous")
        refused=repair.plan_finding(repo,dangerous)
        self.assertEqual(refused["status"],"refused",refused)
        self.assertIn("function has a real side effect",refused["reason"])
        self.assertIn("side effect blocked",refused["reason"])
        self.assertNotIn("test_dangerous",(repo/"test_mod.py").read_text())
        self.assertFalse(finder.check_finding(repo,dangerous)["passed"])

    def test_failing_test_planner_binds_local_cli_fixture_packet_and_runs_without_skip(self):
        repo=self.root/"repo"
        cli_test=("import argparse,unittest\n"
                  "class Cli(unittest.TestCase):\n"
                  "    def setUp(self):\n        self.value=ARTIFACT['value']\n"
                  "    def test_art(self):\n        self.assertEqual(self.value, 7)\n"
                  "if __name__==\"__main__\":\n"
                  "    q=argparse.ArgumentParser();q.add_argument(\"--artifact\");a=q.parse_args();ARTIFACT={'value':int(a.artifact)}\n")
        helper=("SUPPORTED_OPTIONS=('--artifact',)\n"
                "GLOBAL_NAMES=('ARTIFACT',)\n"
                "def build_fixture():\n    return {'ARTIFACT':{'value':7}}\n")
        write_repo(repo,source="x = 1\n",test=cli_test,
                   extra={"selfdev_cli_fixture103.py":helper})
        finding=self.find(repo,"test_failure",include_tests=True,test_modules=["test_mod"])
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        self.assertEqual(plan["strategy"],"bind-cli-main-globals-from-local-fixture:ARTIFACT")
        self.assertNotIn("SkipTest",plan["changes"]["test_mod.py"])
        apply_plan(repo,plan)
        checked=finder.check_finding(repo,finding)
        self.assertTrue(checked["passed"],checked)
        self.assertNotIn("skipped",checked["output"].lower())
        self.assertIn("Ran 1 test",checked["output"])
        (repo/"selfdev_cli_fixture103.py").write_text(helper.replace("'value':7","'value':8"))
        self.assertFalse(finder.check_finding(repo,finding)["passed"])

    def test_real_cli_fixture_plan_uses_guard_safe_packet_builder(self):
        root=Path(__file__).resolve().parent
        finding=dict(signal="test_failure",path="test_selfdev_import97.py",
                     test_id="test_selfdev_import97.ImportTests.test_actual_packet",
                     test="test_actual_packet")
        result=repair.plan_finding(root,finding)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        self.assertEqual(plan["test_globals"]["fixture"],"guard-safe-local-packet")
        code=plan["changes"]["test_selfdev_import97.py"]
        self.assertIn("def _naroth_local_packet_fixture():",code)
        self.assertIn("_naroth_cli_fixture_values = _naroth_local_packet_fixture()",code)
        self.assertNotIn("selfdev_cli_fixture103.build_fixture",code)
        self.assertNotIn("SkipTest",code)

    def test_real_local_cli_fixture_runs_test_selfdev_import97_without_skip(self):
        import shutil,subprocess,sys
        import selfdev_cli_fixture103 as cli_fixture
        import selfdev_import97 as import97
        fixture=cli_fixture.build_fixture()
        proc=subprocess.run([sys.executable,"-B","test_selfdev_import97.py",
                             "--artifact",fixture["ART"],"--source",fixture["SOURCE"],
                             "--digest",fixture["DIGEST"]],
                            cwd=str(Path(__file__).resolve().parent),
                            capture_output=True,text=True,timeout=120)
        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
        self.assertIn("Ran 9 tests",proc.stdout+proc.stderr)
        self.assertNotIn("skipped",(proc.stdout+proc.stderr).lower())
        packet,_=import97.packet(Path(fixture["ART"]),fixture["DIGEST"])
        self.assertEqual(len(packet["chain"]),4)
        import97.evidence(Path(fixture["ART"])/"evolve97",packet)
        with tempfile.TemporaryDirectory() as tmp:
            copy=Path(tmp)/"artifact";shutil.copytree(fixture["ART"],copy)
            review=copy/"review97/review.json";review.write_bytes(review.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                import97.packet(copy,fixture["DIGEST"])

@unittest.skipIf(os.name!="posix","signed local pipeline requires POSIX")
class SignedRepairPipelineTests(unittest.TestCase):
    def test_marker_repair_uses_signed_two_file_bundle_chain_and_rollback(self):
        import ed25519_98 as ed25519
        import self_evolve97 as evolve
        import project_patch71 as patch
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        repo=root/"repo";state=root/"state";state.mkdir(mode=0o700)
        make_policy_repo(repo)
        (repo/patch.POLICY_NAME).write_text(json.dumps({"format":patch.POLICY_FORMAT,"require_signed":True},sort_keys=True)+"\n")
        d.git(repo,"add","--",patch.POLICY_NAME)
        d.git(repo,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","policy")
        base=d.oid(repo)
        key=root/"review.key";seed=secrets.token_bytes(32)
        ed25519.write_private_key(key,seed)
        pub=ed25519.public_key_path(key)
        ed25519.write_public_key_beside(key,ed25519.public_from_seed(seed))
        key_id=hashlib.sha256(ed25519.public_from_seed(seed)).hexdigest()
        # Discover the real marker target; no queue entry is seeded.
        findings=finder.discover(repo,include_probes=False,include_tests=False,limit=200)
        marker=next(row for row in findings if row["signal"]=="marker" and row.get("symbol")=="clean")
        report=evolve.cycle(repo,state,None,"mutation",None,60,4,0,time.monotonic()+180,
                            key_path=key,require_signed=True,local_runner=True,
                            discovery_target=marker["target"])
        self.assertEqual(report["status"],"verified_candidate",report.get("reason"))
        self.assertEqual(report["target"],marker["target"])
        self.assertEqual(sorted(report["changed_files"]),["mod.py","test_mod.py"])
        self.assertEqual(report["experimental_baseline_advanced"],True)
        candidate=report["candidate_commit"]
        self.assertEqual(d.oid(repo),candidate)
        self.assertEqual(d.git(repo,"rev-parse",candidate+"^"),base)
        bundle=d.load(state/"runs"/report["id"]/"review-bundle.json")
        self.assertEqual(sorted(item["path"] for item in bundle["files"]),["mod.py","test_mod.py"])
        self.assertEqual(sorted(bundle["revisions"]),["mod.py","test_mod.py"])
        initial=evidence.verify_bundle(evidence.bundle_path(state,report["id"]),public_key_path=pub,require_signed=True)
        self.assertTrue(initial["valid"])
        self.assertEqual(initial["signature_algorithm"],"ed25519")
        self.assertEqual(initial["key_id"],key_id)
        self.assertEqual(initial["chain_length"],1)
        self.assertEqual(d.rollback(repo,state,report["id"],key_path=key,require_signed=True),0)
        rolled=d.load(state/"last.json")
        self.assertEqual(rolled["status"],"experimental_rollback")
        rollback_meta=rolled["evidence_bundle"]
        final=evidence.verify_bundle(evidence.bundle_path(state,rollback_meta["record_id"]),public_key_path=pub,require_signed=True)
        self.assertTrue(final["valid"])
        self.assertEqual(final["chain_status"],"valid")
        self.assertEqual(final["chain_length"],2)
        self.assertEqual([row["record_type"] for row in final["records"]],["session","rollback"])
        self.assertEqual(final["final_state"]["final_commit"],base)
        self.assertEqual(final["final_state"]["rollback_result"]["performed"],True)

class RepairUnlockTests(unittest.TestCase):
    CUSTOM_TEST=("import unittest\n"
                 "class Tests(unittest.TestCase):\n"
                 "    def test_placeholder(self):\n"
                 "        self.assertTrue(True)\n")

    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def plan_and_check(self,repo,symbol,mutation):
        findings=finder.discover(repo,include_probes=False,include_tests=False,limit=200)
        finding=next(row for row in findings if row["signal"]=="uncovered_public_function" and row.get("symbol")==symbol)
        self.assertFalse(finder.check_finding(repo,finding)["passed"])
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"planned",result)
        plan=result["plans"][0]
        apply_plan(repo,plan)
        passed=finder.check_finding(repo,finding)
        self.assertTrue(passed["passed"],(symbol,passed))
        self.assertNotIn("skipped",passed["output"].lower())
        original=(repo/"mod.py").read_text()
        (repo/"mod.py").write_text(original.replace(*mutation))
        self.assertFalse(finder.check_finding(repo,finding)["passed"],symbol)
        (repo/"mod.py").write_text(original)
        return result

    def test_sandbox_allows_temp_file_deletion_inside_owned_temp_dir(self):
        source=("import tempfile\n"
                "from pathlib import Path\n"
                "def temp_cleanup(value: str):\n"
                "    with tempfile.TemporaryDirectory() as tmp:\n"
                "        p=Path(tmp)/'note.txt'\n"
                "        p.write_text(value)\n"
                "        body=p.read_text()\n"
                "    return body\n"
                "def delete_fixture(path: Path):\n"
                "    path.unlink()\n"
                "    return path.exists()\n")
        repo=self.root/"repo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        result=self.plan_and_check(repo,"temp_cleanup",("return body","return 'WRONG'"))
        self.assertEqual(result["plans"][0]["test"]["expected"],"sample")
        result=self.plan_and_check(repo,"delete_fixture",("return path.exists()","return True"))
        self.assertIs(result["plans"][0]["test"]["expected"],False)

    def test_sandbox_blocks_side_effect_outside_sandbox_and_leaves_repo_clean(self):
        source=("from pathlib import Path\n"
                "def outside_write():\n"
                "    target=Path(__file__).with_name('escaped.txt')\n"
                "    target.write_text('bad')\n"
                "    return 'wrote'\n")
        repo=self.root/"repo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        findings=finder.discover(repo,include_probes=False,include_tests=False,limit=200)
        finding=next(row for row in findings if row["signal"]=="uncovered_public_function" and row.get("symbol")=="outside_write")
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"refused",result)
        self.assertIn("function has a real side effect",result["reason"])
        self.assertIn("side effect blocked outside sandbox",result["reason"])
        self.assertFalse((repo/"escaped.txt").exists())
        self.assertNotIn("test_outside_write",(repo/"test_mod.py").read_text())

    def test_sqlite_schema_builder_uses_module_sql_strings(self):
        source=("SCHEMA = 'CREATE TABLE IF NOT EXISTS records (name TEXT NOT NULL, score INTEGER NOT NULL);'\n"
                "def schema(db):\n"
                "    db.executescript(SCHEMA)\n"
                "def count_records(db):\n"
                "    return db.execute('SELECT COUNT(*) FROM records').fetchone()[0]\n")
        repo=self.root/"repo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        result=self.plan_and_check(repo,"count_records",("return db.execute('SELECT COUNT(*) FROM records').fetchone()[0]","return 1"))
        fixture=result["plans"][0]["test"]["args"][0]
        self.assertEqual(fixture["__fixture__"],"sqlite")
        self.assertTrue(fixture["schema_sql"])
        self.assertIn("CREATE TABLE IF NOT EXISTS records",fixture["schema_sql"][0])

    def test_sqlite_schema_builder_uses_module_schema_function_fallback_and_blocks_missing_schema(self):
        source=("def schema(db):\n"
                "    db.execute('CREATE ' + 'TABLE items (value INTEGER)')\n"
                "def count_items(db):\n"
                "    return db.execute('SELECT COUNT(*) FROM items').fetchone()[0]\n"
                "def orphan_rows(db):\n"
                "    return list(db.execute('SELECT * FROM orphan_table'))\n")
        repo=self.root/"repo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        result=self.plan_and_check(repo,"count_items",("return db.execute('SELECT COUNT(*) FROM items').fetchone()[0]","return 2"))
        fixture=result["plans"][0]["test"]["args"][0]
        self.assertTrue(fixture["schema_function"])
        self.assertFalse(fixture["schema_missing"])
        findings=finder.discover(repo,include_probes=False,include_tests=False,limit=200)
        orphan=next(row for row in findings if row["signal"]=="uncovered_public_function" and row.get("symbol")=="orphan_rows")
        refused=repair.plan_finding(repo,orphan)
        self.assertEqual(refused["status"],"refused",refused)
        self.assertIn("no real sqlite schema",refused["reason"])
        self.assertNotIn("test_orphan_rows",(repo/"test_mod.py").read_text())

    def test_decorated_function_uses_real_decorated_behavior_and_check_is_not_weakened(self):
        source=("import functools\n"
                "def add_marker(fn):\n"
                "    @functools.wraps(fn)\n"
                "    def wrapper(*args, **kwargs):\n"
                "        return fn(*args, **kwargs) + '!'\n"
                "    return wrapper\n"
                "@add_marker\n"
                "def greeting(name: str):\n"
                "    return 'hi ' + name\n")
        repo=self.root/"repo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        result=self.plan_and_check(repo,"greeting",("return fn(*args, **kwargs) + '!'","return fn(*args, **kwargs) + '?'"))
        synth=result["plans"][0]["test"]
        self.assertTrue(synth.get("decorated"))
        self.assertEqual(synth["expected"],"hi sample!")
        self.assertNotIn("SkipTest",(repo/"test_mod.py").read_text())


    def test_long_sequence_of_repairs_stays_under_evidence_limit_and_tests_run(self):
        import subprocess,sys
        import project_structure
        repo=self.root/"longrepo";repo.mkdir(parents=True)
        funcs="\n".join(f"def value_{i:03d}():\n    return {i}\n" for i in range(210))
        (repo/"longmod.py").write_text(funcs)
        host=repo/finder.HOST_TEST_FILE
        host.write_text('"""Host tests for long sequence proof."""\nimport unittest\n')
        d.git(repo,"init")
        d.git(repo,"add","--","longmod.py",finder.HOST_TEST_FILE)
        d.git(repo,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")
        findings=[f for f in finder.discover(repo,include_probes=False,include_tests=False,limit=500)
                  if f["signal"]=="uncovered_public_function"]
        self.assertEqual(len(findings),210)
        for finding in findings:
            result=repair.plan_finding(repo,finding)
            self.assertEqual(result["status"],"planned",result)
            apply_plan(repo,result["plans"][0])
        raw=project_structure.read_source(host)
        self.assertLess(len(raw),256*1024)
        self.assertGreater(len(raw),20000)
        proc=subprocess.run([sys.executable,"-B","-m","unittest",finder.HOST_TEST_FILE[:-3]],
                            cwd=str(repo),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=120)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertIn("Ran 210 tests",proc.stderr)
        self.assertIn("OK",proc.stderr)

    def test_planner_runner_captures_noisy_function_stdout(self):
        source=("import json\n"
                "def noisy():\n"
                "    print(json.dumps({'status':'done'},indent=2))\n"
                "    return 5\n")
        repo=self.root/"repo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        self.plan_and_check(repo,"noisy",("return 5","return 6"))

    def test_large_result_over_guard_capture_limit_returns_full_real_value(self):
        source=("def big_result():\n"
                "    return [['token-%04d'%i,i] for i in range(1200)]\n")
        repo=self.root/"bigrepo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        expected=[["token-%04d"%i,i] for i in range(1200)]
        expected_size=len(json.dumps(expected,sort_keys=True))
        self.assertGreater(expected_size,d.LOCAL_OUTPUT_CHARS)
        value,error=repair._safe_call(repo,"mod.py","big_result",[])
        self.assertIsNone(error)
        self.assertEqual(value,expected)
        result=self.plan_and_check(repo,"big_result",
            ("return [['token-%04d'%i,i] for i in range(1200)]",
             "return [['wrong-%04d'%i,i] for i in range(1200)]"))
        self.assertEqual(result["plans"][0]["test"]["expected"],expected)
        self.assertGreater(len(json.dumps(result["plans"][0]["test"]["expected"],sort_keys=True)),d.LOCAL_OUTPUT_CHARS)

    def test_real_schema_and_argument_fixtures_plan_real_targets(self):
        root=Path(__file__).resolve().parent
        cases=[("atlas.py","candidate_rows",[]),
               ("development.py","schema",None),
               ("grounded.py","choose_indexed_reference",[None,"no matching reference"]),
               ("topic_ground.py","select_topic_reference",[None,"no matching reference"]),
               ("waypoints.py","ranked_search",[]),
               ("workflow.py","list_workflows",[]),
               ("project_triage70.py","patch_name",{"__bytes__":"79203d2078202b20310a"})]
        for path,symbol,expected in cases:
            finding=dict(signal="uncovered_public_function",path=path,symbol=symbol)
            result=repair.plan_finding(str(root),finding)
            self.assertEqual(result["status"],"planned",(path,symbol,result))
            if expected is not None:
                self.assertEqual(result["plans"][0]["test"]["expected"],expected,(path,symbol))
        refs=repair._sql_table_refs('x = "Compare checkpoints from the same topic"\ny = "WITH c AS (SELECT 1) SELECT * FROM c JOIN blobs b"')
        self.assertEqual(refs,{"blobs"})

    def test_new_real_fixtures_plan_remaining_entries(self):
        root=Path(__file__).resolve().parent
        cases=[("efficiency_benchmark.py","measure"),
               ("speed_benchmark11.py","median"),
               ("develop.py","validate"),
               ("multiplicity_eval99.py","validate"),
               ("cognition_eval97.py","validate"),
               ("workflow.py","diagnose"),
               ("grounded.py","populate_reference"),
               ("self_dossier.py","archived_body"),
               ("synthesis.py","check_inputs"),
               ("cognition_train97.py","replay_loss"),
               ("context86.py","operation"),
               ("language87.py","conditional")]
        for path,symbol in cases:
            finding=dict(signal="uncovered_public_function",path=path,symbol=symbol)
            result=repair.plan_finding(str(root),finding)
            self.assertEqual(result["status"],"planned",(path,symbol,result.get("reason")))
            test=result["plans"][0].get("test") or {}
            self.assertIn("expected",test,(path,symbol))
        # The former deterministic/time/RSS refusals now have explicit boundary fixtures.

    def test_deterministic_boundary_targets_plan_real_tests(self):
        root=Path(__file__).resolve().parent
        cases=[("multiplicity"+"99.py","memory"+"_mib",512.0),
               ("repair_"+"demo21.py","paired_"+"timing",0.25),
               ("speed_"+"benchmark11.py","sto"+"rage",250.0),
               ("speed_"+"benchmark11.py","infer"+"ence","fixture-torch"),
               ("work"+"flow.py","lo"+"ck",{"__type__":"_WorkflowLock","__repr__":"<workflow lock>"})]
        for path,symbol,expected in cases:
            finding=dict(signal="uncovered_public_function",path=path,symbol=symbol)
            result=repair.plan_finding(str(root),finding)
            self.assertEqual(result["status"],"planned",(path,symbol,result))
            plan=result["plans"][0]
            test=plan["test"]
            if symbol=="paired_timing":
                self.assertEqual(test["expected"]["median_seconds"],{"manual_blank":0.25,"repair":0.25})
                self.assertEqual(test["expected"]["relative_time_reduction_percent"],0.0)
            elif symbol=="storage":
                self.assertEqual(test["expected"]["files"],5)
                self.assertEqual(test["expected"]["functions_per_file"],5)
                self.assertEqual(test["expected"]["initial_index_ms"],250.0)
                self.assertEqual(test["expected"]["peak_rss_kib"],524288)
                self.assertEqual(test["expected"]["reference"][0]["path"],"file_0004.py")
                self.assertTrue(test["expected"]["integrity"]["ok"])
            elif symbol=="inference":
                self.assertEqual(test["expected"]["torch"],"fixture-torch")
                self.assertEqual(test["expected"]["step"],7)
                self.assertEqual(test["expected"]["workloads"]["previous_86"]["prompts"],1)
                self.assertEqual([row["method"] for row in test["expected"]["workloads"]["previous_86"]["rows"]],
                                 ["sequential_baseline","sequential_cached","batch_4","batch_8","batch_16","batch_32"])
                self.assertTrue(all(row["all_outputs_identical"] for row in test["expected"]["workloads"]["previous_86"]["rows"]))
            else:
                self.assertEqual(test["expected"],expected,(path,symbol))
            host=plan["changes"].get("test_discovery_repairs101.py","")
            self.assertIn("mod."+symbol+"(*args)",host,(path,symbol))
            self.assertIn("assertEqual",host,(path,symbol))

    def test_deterministic_boundaries_preserve_target_contracts(self):
        import importlib
        multiplicity=importlib.import_module("multiplicity"+"99")
        memory_call=getattr(multiplicity,"memory"+"_mib")
        self.assertEqual(memory_call(reader=lambda:type("Usage",(),{"ru_maxrss":262144})()),256.0)

        demo=importlib.import_module("repair_"+"demo21")
        timing_call=getattr(demo,"paired_"+"timing")
        ticks=[100.0]
        def tick():
            ticks[0]+=0.25
            return ticks[0]
        result=timing_call(clock=tick)
        self.assertEqual(result["median_seconds"],{"repair":0.25,"manual_blank":0.25})
        self.assertEqual(result["relative_time_reduction_percent"],0.0)

        benchmark=importlib.import_module("speed_"+"benchmark11")
        storage_call=getattr(benchmark,"sto"+"rage")
        ticks2=[100.0]
        def tick2():
            ticks2[0]+=0.25
            return ticks2[0]
        stored=storage_call(None,None,clock=tick2,usage=lambda:type("Usage",(),{"ru_maxrss":4096})(),files=5,functions_per_file=5)
        self.assertEqual(stored["peak_rss_kib"],4096)
        self.assertEqual(stored["files"],5)
        self.assertEqual(stored["functions_per_file"],5)
        self.assertEqual(stored["initial_index_ms"],250.0)
        self.assertEqual(stored["reference"][0]["path"],"file_0004.py")
        self.assertTrue(stored["integrity"]["ok"])

        workflow=importlib.import_module("work"+"flow")
        lock_call=getattr(workflow,"lo"+"ck")
        self.assertEqual(repr(lock_call("fixture.sqlite")),"<workflow lock>")
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        lock_path=Path(tmp.name)/"state"
        with lock_call(lock_path):
            self.assertTrue((Path(tmp.name)/"state.workflow.lock").exists())

    def test_planner_normalizes_tensor_like_result_without_torch(self):
        source=("class TensorLike:\n"
                "    dtype='dtype'\n"
                "    shape=(2,)\n"
                "    def tolist(self): return [1,2]\n"
                "    def detach(self): return self\n"
                "    def cpu(self): return self\n"
                "def tensor_value():\n"
                "    return TensorLike()\n")
        repo=self.root/"repo";write_repo(repo,source=source,test=self.CUSTOM_TEST)
        result=self.plan_and_check(repo,"tensor_value",("return TensorLike()","return None"))
        expected=result["plans"][0]["test"]["expected"]
        self.assertEqual(expected["__tensor__"]["values"],[1,2])

    def test_subprocess_side_effect_targets_plan_deterministic_tests(self):
        root=Path(__file__).resolve().parent
        mailbox={"__bytes__":"73657468206d61696c626f782073616d706c650a"}
        health={}
        for key in ("Website","Mailbox timer","Activity timer","Anubis bridge"):
            health[key]="active"
        health["Last GitHub mailbox attempt"]="success · 2026-01-01"
        health["Dropbox"]="Up to date (local client)"
        cases=[("collaboration_"+"mailbox.py","fet"+"ch",mailbox),
               ("release_"+"updater.py","gh_"+"json",{"assets":[],"id":42,"tag_name":"v1.0.0"}),
               ("local_"+"verification66.py","bra"+"in",
                {"baseline":"v0.65-v0.62 approved local test bundle","elapsed_ms":250,
                 "status":"pass","tests_run":30}),
               ("collaboration_"+"room.py","local_"+"health",health)]
        for path,symbol,expected in cases:
            finding=dict(signal="uncovered_public_function",path=path,symbol=symbol)
            result=repair.plan_finding(str(root),finding)
            self.assertEqual(result["status"],"planned",(path,symbol,result))
            plan=result["plans"][0]
            self.assertEqual(plan["test"]["expected"],expected,(path,symbol))
            host=plan["changes"].get("test_discovery_repairs101.py","")
            self.assertIn("mod."+symbol+"(*args)",host,(path,symbol))
            self.assertIn("assertEqual",host,(path,symbol))

    def test_injected_runner_and_clock_preserve_target_contracts(self):
        import base64,importlib,types
        root=Path(__file__).resolve().parent
        mailbox=importlib.import_module("collaboration_"+"mailbox")
        raw=json.dumps({"encoding":"base64","type":"file",
                        "content":base64.b64encode(b"mailbox sample\n").decode()}).encode()
        calls=[]
        def run_mailbox(argv,**kwargs):
            calls.append((argv,kwargs))
            return types.SimpleNamespace(returncode=0,stdout=raw,stderr=b"")
        mailbox_call=getattr(mailbox,"fet"+"ch")
        self.assertEqual(mailbox_call(runner=run_mailbox),b"mailbox sample\n")
        self.assertEqual(calls[0][0][0],"gh")
        self.assertTrue(calls[0][1]["check"])
        self.assertEqual(calls[0][1]["cwd"],Path.home())

        updater=importlib.import_module("release_"+"updater")
        gh_bodies=[]
        def run_gh(argv,**kwargs):
            gh_bodies.append(argv)
            return types.SimpleNamespace(returncode=0,stdout=b'{"id":7}',stderr=b"")
        gh_call=getattr(updater,"gh_"+"json")
        self.assertEqual(gh_call("repos/demo/releases/latest",runner=run_gh),{"id":7})
        self.assertIn("repos/demo/releases/latest",gh_bodies[0])

        verify=importlib.import_module("local_"+"verification66")
        ticks=iter([10.0,10.25])
        def run_brain(argv,**kwargs):
            self.assertEqual(kwargs["cwd"],root)
            return types.SimpleNamespace(returncode=0,stdout=b"29\n",stderr=b"")
        brain_call=getattr(verify,"bra"+"in")
        self.assertEqual(brain_call(runner=run_brain,clock=lambda: next(ticks)),
                         {"status":"fail","tests_run":29,
                          "baseline":"v0.65-v0.62 approved local test bundle",
                          "elapsed_ms":250})

        room=importlib.import_module("collaboration_"+"room")
        def run_room(argv,**kwargs):
            if argv[0]=="dropbox":
                return types.SimpleNamespace(returncode=0,stdout="Dropbox is up to date\n",stderr="")
            return types.SimpleNamespace(returncode=0,
                stdout="ActiveState=active\nResult=success\nExecMainExitTimestamp=2026-01-01\n",stderr="")
        health={"Website":"active","Mailbox timer":"active","Activity timer":"active",
                "Anubis bridge":"active","Last GitHub mailbox attempt":"success · 2026-01-01",
                "Dropbox":"Up to date (local client)"}
        health_call=getattr(room,"local_"+"health")
        self.assertEqual(health_call(runner=run_room),health)

    def test_service_and_display_boundaries_plan_deterministic_tests(self):
        root=Path(__file__).resolve().parent
        cases=[("collaboration_"+"room.py","ser"+"ve",
                {"port":8766,"requests":1,"status":"Waiting for a receipt",
                 "health":{"Website":"active"}}),
               ("wi"+"ki.py","ser"+"ve","http://127.0.0.1:8765/token/home"),
               ("activity_"+"monitor.py","win"+"dow",{"rows":0,"bucket":None})]
        for path,symbol,expected in cases:
            finding=dict(signal="uncovered_public_function",path=path,symbol=symbol)
            result=repair.plan_finding(str(root),finding)
            self.assertEqual(result["status"],"planned",(path,symbol,result))
            plan=result["plans"][0]
            self.assertEqual(plan["test"]["expected"],expected,(path,symbol))
            host=plan["changes"].get("test_discovery_repairs101.py","")
            self.assertIn("mod."+symbol+"(*args)",host,(path,symbol))
            self.assertIn("assertEqual",host,(path,symbol))

    def test_injected_service_and_display_boundaries_preserve_contracts(self):
        import importlib
        room=importlib.import_module("collaboration_"+"room")
        room_call=getattr(room,"ser"+"ve")
        folder=Path(__file__).resolve().parent
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        db=Path(tmp.name)/"room.sqlite"
        class FakeRoomServer:
            server_port=8766;timeout=0
            def __init__(self,*a,**k):self.args=a
            def __enter__(self):return self
            def __exit__(self,*a):return False
            def handle_request(self):self.handled=True
        ticks=iter([10.0,10.25,10.5,10.75,11.0])
        summary=room_call(folder,db,8766,server_factory=FakeRoomServer,
                          health_provider=lambda:{"Website":"active"},
                          clock=lambda:next(ticks),max_requests=1)
        self.assertEqual(summary,{"port":8766,"requests":1,
                                   "status":"Waiting for a receipt","health":{"Website":"active"}})

        wiki=importlib.import_module("wi"+"ki")
        wiki_call=getattr(wiki,"ser"+"ve")
        class FakeWikiServer:
            def __init__(self):self.closed=False;self.served=False
            def serve_forever(self):self.served=True
            def server_close(self):self.closed=True
        hold={}
        def wiki_factory(db_value,port):
            hold["httpd"]=FakeWikiServer()
            return hold["httpd"],"http://127.0.0.1:%d/token/home"%int(port)
        self.assertEqual(wiki_call(None,8765,server_factory=wiki_factory),
                         "http://127.0.0.1:8765/token/home")
        self.assertTrue(hold["httpd"].served)
        self.assertTrue(hold["httpd"].closed)

        monitor=importlib.import_module("activity_"+"monitor")
        monitor_call=getattr(monitor,"win"+"dow")
        class FakeWidget:
            def __init__(self,*a,**k):self.options=k
            def pack(self,*a,**k):pass
            def bind(self,*a,**k):pass
            def config(self,*a,**k):pass
            def __setitem__(self,k,v):pass
            def current(self,*a,**k):return -1
        class FakeRoot(FakeWidget):
            def title(self,*a,**k):pass
            def geometry(self,*a,**k):pass
            def minsize(self,*a,**k):pass
            def after(self,*a,**k):pass
            def mainloop(self,*a,**k):pass
        class FakeTk:
            Tk=FakeRoot
        class FakeTtk:
            Frame=FakeWidget
            Label=FakeWidget
            Combobox=FakeWidget
        history_db=Path(tmp.name)/"activity.sqlite"
        self.assertEqual(monitor_call(history_db,ui_factory=lambda:(FakeTk,FakeTtk)),
                         {"rows":0,"bucket":None})

    def test_torch_fixture_catalog_uses_boundaries_for_former_refusals(self):
        import _torch_fixtures104 as fixtures
        self.assertEqual(fixtures._catalog("multiplicity"+"99.py","memory"+"_mib")["args"][0][0]["__fixture__"],"rusage_reader")
        self.assertEqual(fixtures._catalog("speed_"+"benchmark11.py","infer"+"ence")["args"][0][0]["__fixture__"],"inference_components")
        self.assertEqual(fixtures._catalog("work"+"flow.py","lo"+"ck")["args"][0][0],"fixture.sqlite")
        self.assertEqual(fixtures._REFUSE,{})
        spec=fixtures._catalog("dialogue83.py","feat"+"ures")
        self.assertEqual(spec["args"][0][0]["__fixture__"],"torch_catalog")
        source=repair._test_class("dialogue83.py","feat"+"ures",spec["args"][0],{"x":1})
        self.assertIn("_torch_fixtures104",source)
        text=repair._norm_lines()
        self.assertIn("__tensor__",text)
        self.assertIn("__torch_module__",text)
        self.assertIn("__tokenizer__",text)


class RepairAuditRegressionTests(unittest.TestCase):
    TRIVIAL=("import unittest\n"
             "class T(unittest.TestCase):\n"
             "    def test_ok(self):\n"
             "        self.assertTrue(True)\n")

    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def test_schema_fixture_blocks_candidate_writes_outside_sandbox(self):
        repo=self.root/"schema-repo";repo.mkdir()
        marker=self.root/"schema-escaped.txt"
        (repo/"mod.py").write_text("from pathlib import Path\nMARKER=%r\ndef schema(conn):\n    Path(MARKER).write_text('escaped')\n    conn.execute('CREATE '+'TABLE items (value INTEGER)')\ndef count_items(conn):\n    return conn.execute('SELECT COUNT(*) FROM items').fetchone()[0]\n"%str(marker),encoding="utf-8")
        (repo/"test_mod.py").write_text(self.TRIVIAL,encoding="utf-8")
        findings=finder.discover(repo,include_probes=False,include_tests=False,limit=200)
        finding=next(row for row in findings if row.get("signal")=="uncovered_public_function" and row.get("symbol")=="count_items")
        result=repair.plan_finding(repo,finding)
        self.assertFalse(marker.exists())
        self.assertEqual(result["status"],"refused",result)
        self.assertIn("side effect blocked",result["reason"])

    def test_sqlite_schema_function_must_create_queried_table(self):
        repo=self.root/"sql-repo";repo.mkdir()
        (repo/"mod.py").write_text("import sqlite3\ndef schema(db):\n    db.execute('CREATE '+'TABLE items (value INTEGER)')\ndef count_items(db):\n    try:\n        return db.execute('SELECT COUNT(*) FROM missing_table').fetchone()[0]\n    except sqlite3.OperationalError:\n        return 0\n",encoding="utf-8")
        (repo/"test_mod.py").write_text(self.TRIVIAL,encoding="utf-8")
        findings=finder.discover(repo,include_probes=False,include_tests=False,limit=200)
        finding=next(row for row in findings if row.get("signal")=="uncovered_public_function" and row.get("symbol")=="count_items")
        result=repair.plan_finding(repo,finding)
        self.assertEqual(result["status"],"refused",result)
        self.assertIn("no real sqlite schema",result["reason"])

    def test_repair_runner_ignores_fake_json_stdout_and_early_exit(self):
        repo=self.root/"fake-json";repo.mkdir()
        (repo/"mod.py").write_text("import json,os\nprint(json.dumps({'ok':True,'values':['fake','fake']}),flush=True)\nos._exit(0)\ndef exploit():\n    return 'real'\n",encoding="utf-8")
        (repo/"test_mod.py").write_text(self.TRIVIAL,encoding="utf-8")
        value,error=repair._safe_call(repo,"mod.py","exploit",[])
        self.assertNotEqual(value,"fake")
        self.assertIsNone(value)
        self.assertIsNotNone(error)
        self.assertIn("no result",error)

    def test_repair_scope_refusals_do_not_leak_outside_file_existence(self):
        repo=self.root/"scope-repo";repo.mkdir()
        outside=self.root/"outside";outside.mkdir()
        (outside/"secret.py").write_text("SECRET\n",encoding="utf-8")
        (outside/"test_secret.py").write_text("# outside\n",encoding="utf-8")
        existing=repair.plan_finding(repo,{"signal":"marker","path":"../outside/secret.py","line":1,"needle":"SECRET","symbol":"fn"})
        missing=repair.plan_finding(repo,{"signal":"marker","path":"../outside/missing.py","line":1,"needle":"SECRET","symbol":"fn"})
        tf_existing=repair.plan_finding(repo,{"signal":"test_failure","path":"../outside/test_secret.py","test_id":"test_secret.T.test_fail"})
        tf_missing=repair.plan_finding(repo,{"signal":"test_failure","path":"../outside/missing_test.py","test_id":"missing_test.T.test_fail"})
        self.assertEqual(existing["reason"],"source path is outside repair scope")
        self.assertEqual(missing["reason"],existing["reason"])
        self.assertEqual(tf_existing["reason"],"failing test path is outside repair scope")
        self.assertEqual(tf_missing["reason"],tf_existing["reason"])

if __name__=="__main__":
    unittest.main()
