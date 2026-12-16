import contextlib,io,json,shlex,subprocess,tempfile,unittest
from pathlib import Path
import quality_gate98 as qg

class FakeRunner:
    def __init__(self,fail=()):
        self.fail=set(fail);self.calls=[]
    def __call__(self,argv,**kwargs):
        self.calls.append(list(argv))
        text=" ".join(argv)
        if any(name in text for name in self.fail):
            return subprocess.CompletedProcess(argv,1,
                stdout="Ran 10 tests in 0.1s\n\nFAILED (failures=2, errors=1)\n",stderr="")
        tests=3 if "test_selfdev_local_e2e97" in argv else 5
        return subprocess.CompletedProcess(argv,0,
            stdout=f"Ran {tests} tests in 0.1s\n\nOK\n",stderr="")

class QualityGateTests(unittest.TestCase):
    def run_gate(self,state,fast=False,runner=None):
        argv=["--state",str(state)]+(["--fast"] if fast else [])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=qg.main(argv,runner=runner)
        return rc,out.getvalue()

    def test_report_format_and_default_runs_all_suites(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            runner=FakeRunner()
            rc,out=self.run_gate(state,runner=runner)
            self.assertEqual(rc,0)
            report_path=state/"quality-report.json"
            self.assertTrue(report_path.is_file())
            self.assertEqual(report_path.stat().st_mode&0o777,0o600)
            report=json.loads(report_path.read_text())
            self.assertEqual(report["format"],qg.FORMAT)
            for key in ("started_at","finished_at","written_at","written_at_iso","fast",
                        "end_to_end_skipped","end_to_end_skip_reason","total_seconds","exit_code",
                        "commands","passed","failed","tests_run","commands_passed","commands_failed",
                        "commands_skipped","report_path"):
                self.assertIn(key,report)
            self.assertFalse(report["fast"])
            self.assertFalse(report["end_to_end_skipped"])
            self.assertIsNone(report["end_to_end_skip_reason"])
            self.assertEqual(report["exit_code"],0)
            self.assertEqual(report["failed"],0)
            self.assertGreater(report["passed"],0)
            self.assertEqual(report["commands_passed"],4)
            self.assertEqual(report["commands_failed"],0)
            self.assertEqual(report["commands_skipped"],0)
            self.assertEqual(report["report_path"],str(report_path.resolve()))
            self.assertIsInstance(report["written_at"],int)
            self.assertTrue(report["written_at_iso"].endswith("Z"))
            self.assertGreaterEqual(report["total_seconds"],0)
            names=[row["name"] for row in report["commands"]]
            self.assertEqual(names,["focused","targeted","wider","end_to_end"])
            self.assertTrue(all(row["status"]=="passed" for row in report["commands"]))
            self.assertTrue(all(row["exit_code"]==0 for row in report["commands"]))
            self.assertTrue(all(row["command"]==shlex.join(row["argv"]) for row in report["commands"]))
            self.assertIn("test_selfdev_local_e2e97",runner.calls[-1])
            self.assertEqual(len(runner.calls),4)
            self.assertIn("QUALITY_GATE PASS",out)
            self.assertIn("passed=",out)
            self.assertIn("failed=0",out)
            self.assertIn("total_seconds=",out)
            self.assertIn("exit_code=0",out)
            self.assertIn("COMMAND focused [PASSED] "+qg.suite_commands()[0]["command"],out)
            self.assertIn("COMMAND targeted [PASSED] "+qg.suite_commands()[1]["command"],out)
            self.assertIn("COMMAND wider [PASSED] "+qg.suite_commands()[2]["command"],out)
            self.assertIn("COMMAND end_to_end [PASSED] "+qg.suite_commands()[3]["command"],out)
            self.assertIn(f"REPORT_WRITTEN {report_path.resolve()}",out)
            self.assertIn(f"written_at={report['written_at_iso']}",out)
            self.assertIn("EXIT_CODE 0",out)
            self.assertNotIn("END_TO_END_SKIPPED",out)
        self.assertFalse(state.exists())

    def test_fast_skips_only_end_to_end_and_states_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            runner=FakeRunner()
            rc,out=self.run_gate(state,fast=True,runner=runner)
            self.assertEqual(rc,0)
            report=json.loads((state/"quality-report.json").read_text())
            self.assertTrue(report["fast"])
            self.assertTrue(report["end_to_end_skipped"])
            self.assertIn("skipped",report["end_to_end_skip_reason"])
            self.assertIn("end-to-end",report["end_to_end_skip_reason"])
            self.assertEqual(report["exit_code"],0)
            self.assertEqual(report["commands_passed"],3)
            self.assertEqual(report["commands_skipped"],1)
            e2e=[row for row in report["commands"] if row["name"]=="end_to_end"][0]
            self.assertEqual(e2e["status"],"skipped")
            self.assertIsNone(e2e["exit_code"])
            self.assertIn("test_selfdev_local_e2e97",e2e["command"])
            self.assertEqual(len(runner.calls),3)
            self.assertFalse(any("test_selfdev_local_e2e97" in argv for argv in runner.calls))
            self.assertIn("END_TO_END_SKIPPED:",out)
            self.assertIn("strict local end-to-end test was skipped",out)
            self.assertIn("COMMAND end_to_end [SKIPPED] "+qg.suite_commands()[3]["command"],out)
            self.assertIn("EXIT_CODE 0",out)

    def test_failing_suite_produces_nonzero_exit_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            runner=FakeRunner(fail=("tests.test_acorn_verification",))
            rc,out=self.run_gate(state,runner=runner)
            self.assertEqual(rc,1)
            report=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(report["exit_code"],1)
            self.assertEqual(report["commands_failed"],1)
            self.assertGreater(report["failed"],0)
            self.assertGreater(report["passed"],0)
            failed=[row for row in report["commands"] if row["status"]=="failed"][0]
            self.assertEqual(failed["name"],"targeted")
            self.assertEqual(failed["exit_code"],1)
            self.assertEqual(failed["tests_run"],10)
            self.assertEqual(failed["tests_failed"],3)
            self.assertEqual(failed["tests_passed"],7)
            self.assertIn("FAILED",failed["output_tail"])
            self.assertIn("QUALITY_GATE FAIL",out)
            self.assertIn("failed=3",out)
            self.assertIn("exit_code=1",out)
            self.assertIn("COMMAND targeted [FAILED] "+qg.suite_commands()[1]["command"]+" exit_code=1",out)
            self.assertIn("EXIT_CODE 1",out)

if __name__=="__main__":unittest.main()
