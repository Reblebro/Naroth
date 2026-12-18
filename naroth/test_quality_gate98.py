import contextlib,io,json,shlex,subprocess,tempfile,unittest
from pathlib import Path
import quality_gate98 as qg

class FakeRunner:
    def __init__(self,fail=(),skipped=()):
        self.fail=set(fail);self.skipped=set(skipped);self.calls=[]
    def __call__(self,argv,**kwargs):
        self.calls.append(list(argv))
        text=" ".join(argv)
        if any(name in text for name in self.fail):
            return subprocess.CompletedProcess(argv,1,
                stdout="Ran 10 tests in 0.1s\n\nFAILED (failures=2, errors=1)\n",stderr="")
        tests=3 if "test_selfdev_local_e2e97" in argv else 5
        if any(name in text for name in self.skipped):
            return subprocess.CompletedProcess(argv,0,
                stdout=f"Ran {tests} tests in 0.1s\n\nOK (skipped=1)\n",stderr="")
        return subprocess.CompletedProcess(argv,0,
            stdout=f"Ran {tests} tests in 0.1s\n\nOK\n",stderr="")

class QualityGateTests(unittest.TestCase):
    def run_gate(self,state,fast=False,runner=None,extra=()):
        argv=["--state",str(state)]+(["--fast"] if fast else [])+list(extra)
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
            self.assertEqual(report["state"],"pass")
            self.assertEqual(report["selected_suites"],["focused","targeted","wider","end_to_end"])
            self.assertEqual(set(report["suites"]),{"focused","targeted","wider","end_to_end"})
            self.assertTrue(all(row["status"]=="passed" for row in report["suites"].values()))
            for key in ("started_at","finished_at","written_at","written_at_iso","fast",
                        "end_to_end_skipped","end_to_end_skip_reason","total_seconds","exit_code",
                        "commands","passed","failed","tests_run","tests_skipped","commands_passed","commands_failed",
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
            self.assertEqual(report["tests_skipped"],0)
            self.assertIn("skipped_tests=0",out)
            self.assertIn("skipped_commands=0",out)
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

    def test_skipped_unittest_test_fails_gate_and_is_reported_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            runner=FakeRunner(skipped=("test_synthesis65",))
            rc,out=self.run_gate(state,runner=runner)
            self.assertEqual(rc,1)
            report=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(report["state"],"fail")
            self.assertEqual(report["exit_code"],1)
            self.assertEqual(report["tests_skipped"],1)
            self.assertEqual(report["commands_skipped"],0)
            self.assertEqual(report["commands_failed"],1)
            self.assertEqual(report["failed"],0)
            failed=[row for row in report["commands"] if row["status"]=="failed"][0]
            self.assertEqual(failed["name"],"wider")
            self.assertEqual(failed["tests_skipped"],1)
            self.assertEqual(failed["tests_run"],5)
            self.assertEqual(failed["tests_passed"],4)
            self.assertEqual(failed["tests_failed"],0)
            self.assertEqual(failed["exit_code"],1)
            self.assertIn("skipped tests are not allowed",failed["output_tail"])
            self.assertEqual(report["suites"]["wider"]["tests_skipped"],1)
            self.assertIn("QUALITY_GATE FAIL",out)
            self.assertIn("skipped_tests=1",out)
            self.assertIn("skipped_commands=0",out)
            self.assertIn("COMMAND wider [FAILED]",out)
            self.assertIn("EXIT_CODE 1",out)
            rc_fast,out_fast=self.run_gate(state,fast=True,runner=FakeRunner())
            self.assertEqual(rc_fast,0,out_fast)
            self.assertIn("skipped_tests=0",out_fast)
            self.assertIn("skipped_commands=1",out_fast)

    def test_single_suite_run_writes_partial_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            runner=FakeRunner()
            rc,out=self.run_gate(state,runner=runner,extra=["--only","focused"])
            self.assertEqual(rc,0,out)
            report=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(report["state"],"partial")
            self.assertEqual(report["selected_suites"],["focused"])
            self.assertEqual(set(report["suites"]),{"focused"})
            entry=report["suites"]["focused"]
            self.assertEqual(entry["status"],"passed")
            self.assertEqual(entry["exit_code"],0)
            self.assertEqual(entry["tests_run"],5)
            self.assertEqual(entry["tests_passed"],5)
            self.assertEqual(entry["tests_failed"],0)
            self.assertEqual([row["name"] for row in report["commands"]],["focused"])
            self.assertEqual(report["commands_passed"],1)
            self.assertEqual(report["commands_failed"],0)
            self.assertEqual(report["passed"],5)
            self.assertEqual(report["tests_run"],5)
            self.assertEqual(len(runner.calls),1)
            self.assertIn("QUALITY_GATE PARTIAL",out)
            self.assertIn("state=partial",out)
            self.assertIn("COMMAND focused [PASSED]",out)
            self.assertNotIn("COMMAND targeted",out)
            self.assertIn("REPORT_WRITTEN ",out)
            self.assertIn("EXIT_CODE 0",out)

    def test_two_selected_suites_write_both_entries_and_update_same_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state";runner=FakeRunner()
            rc,out=self.run_gate(state,runner=runner,
                                 extra=["--only","focused","--only","targeted"])
            self.assertEqual(rc,0,out)
            report=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(report["state"],"partial")
            self.assertEqual(report["selected_suites"],["focused","targeted"])
            self.assertEqual(set(report["suites"]),{"focused","targeted"})
            self.assertTrue(all(row["status"]=="passed" for row in report["suites"].values()))
            self.assertEqual([row["name"] for row in report["commands"]],["focused","targeted"])
            self.assertEqual(len(runner.calls),2)
            self.assertIn("QUALITY_GATE PARTIAL",out)

            runner2=FakeRunner()
            rc2,out2=self.run_gate(state,runner=runner2,extra=["--only","wider"])
            self.assertEqual(rc2,0,out2)
            report2=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(report2["report_path"],report["report_path"])
            self.assertEqual(report2["state"],"partial")
            self.assertEqual(report2["selected_suites"],["wider"])
            self.assertEqual(set(report2["suites"]),{"focused","targeted","wider"})
            self.assertEqual(report2["suites"]["focused"]["status"],"passed")
            self.assertEqual(report2["suites"]["targeted"]["status"],"passed")
            self.assertEqual(report2["suites"]["wider"]["status"],"passed")
            self.assertEqual([row["name"] for row in report2["commands"]],["wider"])
            self.assertIn("QUALITY_GATE PARTIAL",out2)

            state2=Path(tmp)/"state2";runner3=FakeRunner()
            rc3,out3=self.run_gate(state2,runner=runner3,
                                   extra=["--only","targeted","focused"])
            self.assertEqual(rc3,0,out3)
            report3=json.loads((state2/"quality-report.json").read_text())
            self.assertEqual(report3["selected_suites"],["focused","targeted"])
            self.assertEqual(set(report3["suites"]),{"focused","targeted"})
            self.assertEqual(report3["state"],"partial")

    def test_partial_run_marks_previous_suite_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            rc1,out1=self.run_gate(state,runner=FakeRunner(),extra=["--only","focused"])
            self.assertEqual(rc1,0,out1)
            report1=json.loads((state/"quality-report.json").read_text())
            focused1=report1["suites"]["focused"]
            self.assertFalse(focused1["stale"])
            self.assertIsInstance(focused1["last_run_at"],int)
            self.assertTrue(focused1["last_run_iso"].endswith("Z"))
            self.assertEqual(report1["stale_suites"],[])

            rc2,out2=self.run_gate(state,runner=FakeRunner(),extra=["--only","targeted"])
            self.assertEqual(rc2,0,out2)
            report2=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(report2["state"],"partial")
            self.assertEqual(report2["selected_suites"],["targeted"])
            self.assertEqual(set(report2["suites"]),{"focused","targeted"})
            self.assertTrue(report2["suites"]["focused"]["stale"])
            self.assertFalse(report2["suites"]["targeted"]["stale"])
            self.assertEqual(report2["stale_suites"],["focused"])
            self.assertEqual(report2["suites"]["focused"]["last_run_at"],
                             focused1["last_run_at"])
            self.assertEqual(report2["suites"]["focused"]["last_run_iso"],
                             focused1["last_run_iso"])
            self.assertTrue(report2["suites"]["focused"]["last_run_iso"].endswith("Z"))
            self.assertTrue(report2["suites"]["targeted"]["last_run_iso"].endswith("Z"))
            self.assertIn("COMMAND focused [STALE]",out2)
            self.assertIn("stale=true",out2)
            self.assertIn("last_run_at=",out2)
            self.assertIn("last_run_iso=",out2)
            self.assertIn("QUALITY_GATE PARTIAL",out2)

    def test_full_run_clears_stale_marks(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            rc1,out1=self.run_gate(state,runner=FakeRunner(),extra=["--only","focused"])
            self.assertEqual(rc1,0,out1)
            rc2,out2=self.run_gate(state,runner=FakeRunner(),extra=["--only","targeted"])
            self.assertEqual(rc2,0,out2)
            before=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(before["stale_suites"],["focused"])
            self.assertTrue(before["suites"]["focused"]["stale"])
            rc3,out3=self.run_gate(state,runner=FakeRunner())
            self.assertEqual(rc3,0,out3)
            report=json.loads((state/"quality-report.json").read_text())
            self.assertEqual(report["state"],"pass")
            self.assertEqual(set(report["suites"]),{"focused","targeted","wider","end_to_end"})
            self.assertEqual(report["stale_suites"],[])
            for row in report["suites"].values():
                self.assertFalse(row["stale"])
                self.assertEqual(row["status"],"passed")
                self.assertIsInstance(row["last_run_at"],int)
                self.assertTrue(row["last_run_iso"].endswith("Z"))
            self.assertIn("QUALITY_GATE PASS state=pass",out3)
            self.assertNotIn("[STALE]",out3)
            self.assertNotIn("stale=true",out3)

class QualityGateAuditTests(unittest.TestCase):
    def test_parse_unittest_counts_subtracts_skipped_from_failed_totals(self):
        counts=qg.parse_unittest_counts("Ran 10 tests in 0.100s\n\nFAILED (failures=2, errors=1, skipped=2)\n",1)
        self.assertEqual(counts["tests_run"],10)
        self.assertEqual(counts["tests_failed"],3)
        self.assertEqual(counts["tests_passed"],5)
        self.assertEqual(counts["tests_skipped"],2)

    def test_zero_tests_is_a_failed_gate(self):
        import types
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state"
            def runner(*args,**kwargs):
                return types.SimpleNamespace(returncode=0,stdout="Ran 0 tests in 0.000s\n\nOK\n",stderr="")
            report=qg.run_gate(state,runner=runner)
            self.assertEqual(report["state"],"fail")
            self.assertNotEqual(report["exit_code"],0)
            self.assertTrue(all(row["status"]=="failed" for row in report["commands"]))

if __name__=="__main__":unittest.main()
