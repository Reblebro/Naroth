"""Round 87 dynamic gap discovery tests."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from unittest import mock

from naroth_cli import core, gap_discovery, runner, selfdev


class R87Mixin:
    def _r87_write_naroth_fixture(self, name, module_source, test_source):
        repo = self.root / name
        base = repo / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        return base

    def test_round87_mine_failing_tests_parses_and_probe_flips(self):
        root = self.root / "r87-mine"
        (root / "tests").mkdir(parents=True)
        (root / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (root / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (root / "tests" / "test_calc.py").write_text(
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "    def test_boom(self):\n"
            "        raise ValueError('boom')\n",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-q", "tests.test_calc"],
            cwd=root, capture_output=True, text=True, timeout=30, check=False,
        )
        output = proc.stdout + proc.stderr
        self.assertIn("FAIL: test_add", output)
        self.assertIn("ERROR: test_boom", output)
        gaps = gap_discovery.mine_failing_tests(output, root, root)
        again = gap_discovery.mine_failing_tests(output, root, root)
        self.assertEqual(len(gaps), 2)
        self.assertEqual([gap["id"] for gap in gaps], [gap["id"] for gap in again])
        by_name = {gap["function_name"]: gap for gap in gaps}
        self.assertEqual(sorted(by_name), ["test_add", "test_boom"])
        self.assertEqual(len({gap["id"] for gap in gaps}), 2)
        for gap in gaps:
            self.assertEqual(gap["source"], "test_failure")
            self.assertEqual(gap["file"], "tests/test_calc.py")
            self.assertGreater(gap["traceback_line"], 0)
            self.assertIn("failing test", gap["goal"])
            self.assertTrue(gap["strategy"])
            self.assertTrue(callable(gap["probe"]))
            self.assertIsNotNone(selfdev._verified_type_key(gap["id"]))
        self.assertIn("assertEqual", by_name["test_add"]["failing_assertion"])
        self.assertIn("ValueError", by_name["test_boom"]["failing_assertion"])
        add_gap = by_name["test_add"]
        before = add_gap["probe"](root)
        self.assertTrue(before[0])
        (root / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        after = add_gap["probe"](root)
        self.assertFalse(after[0], after[1])
        self.assertIn("pass", after[1])

    def test_round87_scan_untested_functions_skips_private_and_display_wrappers(self):
        module_source = (
            "import sys\n\n"
            "def add_numbers(a, b):\n"
            "    return a + b\n\n"
            "def _secret_helper(x):\n"
            "    return x + 1\n\n"
            "def announce(message):\n"
            "    print(message)\n\n"
            "def label(name):\n"
            "    return f'hello {name}'\n\n"
            "def write_line(text):\n"
            "    sys.stdout.write(text)\n\n"
            "def lines_out(items):\n"
            "    lines = []\n"
            "    for item in items:\n"
            "        lines.append(str(item))\n"
            "    return '\\n'.join(lines)\n"
        )
        placeholder = (
            "import unittest\n\nclass T(unittest.TestCase):\n"
            "    def test_small(self):\n        self.assertTrue(True)\n"
        )
        base = self._r87_write_naroth_fixture("r87-untested", module_source, placeholder)
        inspect = selfdev._inspect_code(base)
        labels = {
            label.rsplit(".", 1)[1] for label in inspect["untested"]
            if label.startswith("samplemod.py.")
        }
        self.assertTrue({"add_numbers", "_secret_helper", "announce", "label",
                         "write_line", "lines_out"}.issubset(labels))
        gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
        self.assertEqual([gap["function_name"] for gap in gaps], ["add_numbers"])
        gap = gaps[0]
        self.assertEqual(gap["id"], "untested:samplemod:add_numbers")
        self.assertEqual(gap["source"], "untested")
        self.assertEqual(gap["file"], "naroth/naroth_cli/samplemod.py")
        self.assertEqual(gap["goal"], "Add a unit test for samplemod.add_numbers.")
        self.assertTrue(gap["strategy"])
        self.assertTrue(callable(gap["probe"]))
        before = gap["probe"](base)
        self.assertTrue(before[0])
        self.assertIn("does not name", before[1])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class SampleTests(unittest.TestCase):\n"
            "    def test_add_numbers(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
            encoding="utf-8",
        )
        after = gap["probe"](base)
        self.assertFalse(after[0], after[1])
        self.assertIn("pass", after[1])

    def test_round87_harvest_abstentions_dedupes_and_probe_tracks_recurrence(self):
        path = self.root / "r87-abstained.jsonl"
        path.write_text("\n".join([
            json.dumps({
                "task": "Add a server with 3 routes named \"alpha\"",
                "files": ["a.py"], "reason": "planner_failed", "day": "2026-12-22",
            }),
            json.dumps({
                "task": "ADD A SERVER WITH 5 ROUTES NAMED 'beta'",
                "files": ["b.py", "a.py"], "reason": "planner_failed", "day": "2026-12-23",
            }),
            json.dumps({
                "task": "Do something else 9 times",
                "files": ["c.py"], "reason": "planner_failed", "day": "2026-12-23",
            }),
        ]) + "\n", encoding="utf-8")
        gaps = gap_discovery.harvest_abstentions(path)
        self.assertEqual(len(gaps), 1)
        gap = gaps[0]
        self.assertEqual(gap["source"], "abstention")
        self.assertEqual(gap["count"], 2)
        self.assertEqual(gap["task_signature"], "add a server with # routes named <str>")
        self.assertEqual(gap["files"], ["a.py", "b.py"])
        self.assertTrue(gap["id"].startswith("abstention-"))
        self.assertIn("recurring", gap["goal"])
        self.assertTrue(gap["strategy"])
        self.assertTrue(callable(gap["probe"]))
        self.assertTrue(gap["probe"](self.root)[0])
        path.write_text(json.dumps({
            "task": "ADD A SERVER WITH 7 ROUTES NAMED 'gamma'",
            "files": ["a.py"], "reason": "planner_failed", "day": "2026-12-23",
        }) + "\n", encoding="utf-8")
        closed = gap["probe"](self.root)
        self.assertFalse(closed[0], closed[1])
        self.assertEqual(gap_discovery.harvest_abstentions(path), [])

    def test_round87_attempt_known_gap_uses_dynamic_probe_and_records_key(self):
        home = self.root / "r87-dyn-attempt-home"
        home.mkdir()
        base = self.root / "r87-dyn-attempt" / "naroth"
        base.mkdir(parents=True)
        state = {"open": True}
        seen_probe = []

        def probe(path):
            seen_probe.append(path)
            if state["open"]:
                return True, "still missing a unit test"
            return False, "unit test now passes"

        gap = {
            "id": "untested:samplemod:add_numbers",
            "source": "untested",
            "file": "naroth/naroth_cli/samplemod.py",
            "function_name": "add_numbers",
            "goal": "Add a unit test for samplemod.add_numbers.",
            "strategy": "add-unit-test",
            "probe": probe,
        }
        report = {
            "status": "passed_unverified",
            "evidence": "passed_unverified",
            "planner": {"strategy": "add-unit-test"},
            "tests": {"after": {
                "status": "passed_unverified", "evidence": "passed_unverified",
                "command": ["python3", "-m", "unittest", "-q"],
                "unittest": {"ran": 1, "failures": 0, "errors": 0, "skipped": 0},
            }},
            "changed_files": [],
            "apply": {"status": "applied"},
        }
        calls = []

        def fake_run_task(repo_root, **kwargs):
            calls.append((repo_root, kwargs))
            state["open"] = False
            return report

        with mock.patch.object(core, "run_task", side_effect=fake_run_task):
            result = selfdev._attempt_known_gap(base, base.parent, home, gap, "Smart")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], base.parent)
        self.assertEqual(calls[0][1]["task"], gap["goal"])
        self.assertEqual(seen_probe, [base])
        self.assertTrue(result["real_pass"])
        self.assertTrue(result["gap_closed"])
        self.assertEqual(result["status"], "passed_unverified")
        self.assertEqual(result["gap"], gap["id"])
        memory = selfdev.load_memory(home)
        self.assertEqual(memory["runs"][-1]["type"], "untested-samplemod-add-numbers")
        self.assertEqual(memory["runs"][-1]["status"], "passed_unverified")
        self.assertNotIn("untested-samplemod-add-numbers", memory["skills"])

    def test_round87_dynamic_gaps_orders_dedupes_and_skips_blocked(self):
        base = self.root / "r87-dyn-order" / "naroth"
        base.mkdir(parents=True)
        home = self.root / "r87-dyn-order-home"
        home.mkdir()
        probe = lambda _base: (True, "open")
        static_gap = {"id": "static-gap", "goal": "g", "strategy": "static-strategy", "probe": probe}
        blocked_static = {"id": "blocked-static", "goal": "g", "strategy": "blocked-strategy", "probe": probe}
        failing = {"id": "test-failure-abc123", "source": "test_failure", "goal": "g",
                   "strategy": "fix-failing-test", "probe": probe}
        untested = {"id": "untested:mod:fn", "source": "untested", "goal": "g",
                    "strategy": "add-unit-test", "probe": probe}
        blocked_untested = {"id": "untested:mod:blocked", "source": "untested", "goal": "g",
                            "strategy": "add-unit-test", "probe": probe}
        abstention = {"id": "abstention-abc123", "source": "abstention", "goal": "g",
                      "strategy": "recurring-abstention", "probe": probe}
        for blocked in (blocked_static, blocked_untested):
            key = selfdev._verified_type_key(blocked["id"]) or gap_discovery.dynamic_gap_key(blocked["id"])
            self.assertTrue(selfdev.record_self_develop(
                home, {"id": key, "goal": "g"}, blocked["strategy"],
                "tests_failed", False, "failed",
            ))
        self.assertEqual(selfdev._gap_blocked_strategy(home, blocked_static), "blocked-strategy")
        self.assertEqual(selfdev._gap_blocked_strategy(home, blocked_untested), "add-unit-test")
        with mock.patch.object(selfdev, "_open_known_gaps", return_value=[blocked_static, static_gap]), \
                mock.patch.object(gap_discovery, "live_test_source", return_value=("", base.parent)), \
                mock.patch.object(gap_discovery, "mine_failing_tests", return_value=[failing, dict(failing)]), \
                mock.patch.object(selfdev, "_inspect_code", return_value={"untested": []}), \
                mock.patch.object(gap_discovery, "scan_untested_functions",
                                  return_value=[untested, blocked_untested]), \
                mock.patch.object(gap_discovery, "harvest_abstentions",
                                  return_value=[abstention, dict(abstention)]):
            queue = selfdev.dynamic_gaps(base, home)
        self.assertEqual([gap["id"] for gap in queue], [
            "static-gap", "test-failure-abc123", "untested:mod:fn", "abstention-abc123",
        ])
        self.assertEqual([gap["id"] for gap, _avoid in queue.blocked],
                         ["blocked-static", "untested:mod:blocked"])
        self.assertTrue(all(callable(gap["probe"]) for gap in queue))

    def test_round87_self_develop_returns_no_gap_when_queue_empty(self):
        repo_root = self.root / "r87-empty"
        base = repo_root / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        home = self.root / "r87-empty-home"
        home.mkdir()
        with mock.patch.object(selfdev, "_open_known_gaps", return_value=[]):
            self.assertEqual(selfdev.dynamic_gaps(base, home), [])
            result = selfdev.self_develop(naroth_dir=base, home=home, level="Smart")
        self.assertEqual(result["status"], "no_gap")
        self.assertEqual(result["evidence"], "no_gap")
        self.assertIsNone(result["gap"])
        self.assertEqual(result["known_gaps"], [])
        self.assertFalse((repo_root / ".git").exists())

    def test_round87_free_text_planner_failure_writes_one_sanitized_log_line(self):
        repo = self.make_repo(name="r87-free-log")
        task = "Add a web server with 3 routes named 'Alice' and a database for 42 users."
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(repo, task=task, level="Smart", allow_tests=True)
        self.assertEqual(report["status"], "planner_failed")
        log_path = self.home / ".naroth" / "abstained-tasks.jsonl"
        self.assertTrue(log_path.is_file())
        raw = log_path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        self.assertEqual(len(lines), 1)
        entry = json.loads(lines[0])
        self.assertEqual(entry["task"], gap_discovery.normalize_abstention_task(task))
        self.assertIn("# routes", entry["task"])
        self.assertIn("<str>", entry["task"])
        self.assertNotIn("alice", entry["task"])
        self.assertNotIn("3 routes", entry["task"])
        self.assertEqual(entry["reason"], "planner_failed")
        self.assertRegex(entry["day"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertTrue(entry["files"])
        self.assertIn("calc.py", entry["files"])
        self.assertIn("test_calc.py", entry["files"])
        self.assertLessEqual(len(entry["files"]), 8)
        for rel in entry["files"]:
            self.assertFalse(rel.startswith("/"))
            self.assertNotIn("..", rel.split("/"))
            self.assertTrue((repo / rel).is_file())
        self.assertNotIn(str(repo), raw)
        self.assertNotIn("Alice", raw)
        self.assertEqual(log_path.stat().st_mode & 0o777, 0o600)

    def test_round87_task_file_run_writes_no_abstention_log(self):
        repo = self.make_repo(name="r87-task-file")
        plan = self.write_plan()
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(repo, task_file=plan, level="Smart", allow_tests=True)
        self.assertEqual(report["status"], "passed_unverified")
        log_path = self.home / ".naroth" / "abstained-tasks.jsonl"
        self.assertFalse(log_path.exists())
        bad_plan = self.write_plan(edits=[{
            "path": "calc.py", "old": "missing line\n", "new": "other line\n",
        }], name="r87-bad-plan.json")
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                contextlib.redirect_stderr(io.StringIO()):
            failed = core.run_task(repo, task_file=bad_plan, level="Smart", allow_tests=True)
        self.assertNotEqual(failed["status"], "passed_verified")
        self.assertFalse(log_path.exists())

    def test_round87_record_abstention_masks_secrets_filters_files_and_caps(self):
        repo = self.root / "r87-record-repo"
        (repo / "sub").mkdir(parents=True)
        (repo / "calc.py").write_text("x = 1\n", encoding="utf-8")
        (repo / "sub" / "b.py").write_text("y = 2\n", encoding="utf-8")
        outside = self.root / "r87-outside.py"
        outside.write_text("z = 3\n", encoding="utf-8")
        home = self.root / "r87-record-home"
        home.mkdir()
        task = "Use API_KEY=supersecret123 and password 'hunter2' for 7 users"
        self.assertTrue(selfdev.record_abstention(
            task, repo, ["calc.py", "../r87-outside.py", str(outside), str(repo / "sub" / "b.py")],
            "Planner Failed!", home=home,
        ))
        log_path = home / ".naroth" / "abstained-tasks.jsonl"
        raw = log_path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        self.assertEqual(len(lines), 1)
        entry = json.loads(lines[0])
        self.assertNotIn("supersecret123", raw)
        self.assertNotIn("hunter2", raw)
        self.assertNotIn(str(self.root), raw)
        self.assertIn("api_key", entry["task"])
        self.assertIn("<str>", entry["task"])
        self.assertIn("#", entry["task"])
        self.assertEqual(entry["reason"], "planner-failed")
        self.assertEqual(entry["files"], ["calc.py", "sub/b.py"])
        with mock.patch.object(gap_discovery, "MAX_ABSTENTION_LINES", 3):
            for index in range(5):
                self.assertTrue(selfdev.record_abstention(
                    f"Task number {index}", repo, ["calc.py"], "planner_failed", home=home,
                ))
        self.assertEqual(len(log_path.read_text(encoding="utf-8").splitlines()), 3)

