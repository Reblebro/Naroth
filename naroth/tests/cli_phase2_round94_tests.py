"""Round 94 tests: cache fixes and real self-development wiring."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import shutil
from unittest import mock

from naroth_cli import gap_discovery, repo as repo_mod, selfdev, skills, symbol_graph
from tests.cli_memory_fixtures import MISSING_IMAGE, NAROTH_DIR
from tests.cli_phase2_round95_tests import R95Mixin

_FG_OLD = (
    "def _fg(rgb, bright=False):\n"
    "    prefix = \"\\x1b[1m\" if bright else \"\"\n"
    "    return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"\n"
)
_FG_TEST = (
    "import unittest\n"
    "from naroth_cli import theme\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_fg(self):\n"
    "        self.assertEqual(theme._fg((1, 2, 3)), \"\\x1b[38;2;1;2;3m\")\n"
    "        self.assertEqual(theme._fg((1, 2, 3), True), \"\\x1b[1m\\x1b[38;2;1;2;3m\")\n"
)
_PLACEHOLDER_OWN_TEST = (
    "import unittest\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertTrue(True)\n"
)
_REAL_TEST_NAMES = (
    "test.py", "tests.py", "pkg/tests.py", "foo_tests.py", "TestFoo.py",
    "pkg/testing.py", "pkg/testdata/x.py", "test_calc.py", "pkg/tests/a.py",
    "foo_test.py", "conftest.py", "web/app.test.js", "spec/thing.spec.ts",
    "src/foo_spec.py",
)


class R94Mixin(R95Mixin):
    def _r94_theme_copy(self, name="r94-selfdev-theme"):
        copy = self.root / name
        base = copy / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        shutil.copytree(
            NAROTH_DIR / "naroth_cli", base / "naroth_cli",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(
            _PLACEHOLDER_OWN_TEST, encoding="utf-8",
        )
        (base / "tests" / "test_theme_fg.py").write_text(
            _FG_TEST, encoding="utf-8",
        )
        edits = selfdev._clip_gap_edits(base, copy)
        self.assertTrue(edits)
        repo_path = base / "naroth_cli" / "repo.py"
        repo_path.write_text(
            repo_path.read_text(encoding="utf-8").replace(
                edits[0]["old"], edits[0]["new"], 1,
            ),
            encoding="utf-8",
        )
        theme_path = base / "naroth_cli" / "theme.py"
        theme_text = theme_path.read_text(encoding="utf-8")
        self.assertIn(_FG_OLD, theme_text)
        theme_path.write_text(
            theme_text.replace(
                _FG_OLD, _FG_OLD.replace("return prefix + f", "return prefix - f"), 1,
            ),
            encoding="utf-8",
        )
        config = {
            "test": [
                "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
                "discover", "-s", "naroth/tests", "-p", "test_theme_fg.py", "-q",
            ],
            "docker_image": MISSING_IMAGE,
        }
        (copy / ".naroth.json").write_text(
            json.dumps(config) + "\n", encoding="utf-8",
        )
        repo_mod.git(copy, "init")
        repo_mod.git(copy, "add", ".")
        repo_mod.git(
            copy, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-m", "round 94 self-development copy",
        )
        return copy

    def test_round94_symbol_graph_cache_key_tracks_local_modules(self):
        base = self.root / "r94-local-modules" / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "tests").mkdir()
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n", encoding="utf-8",
        )
        (base / "tests" / "test_alpha.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha, newmod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_one(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n"
            "        self.assertEqual(newmod.f(), 7)\n",
            encoding="utf-8",
        )
        real_parse = ast.parse
        calls = []

        def counting_parse(*args, **kwargs):
            calls.append(kwargs.get("filename") or (args[1] if len(args) > 1 else "?"))
            return real_parse(*args, **kwargs)

        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            first = symbol_graph.build(base)
        self.assertEqual(len(calls), 1)
        self.assertEqual(first.pairs, [("alpha", "one")])
        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(warm.pairs, first.pairs)

        (base / "naroth_cli" / "newmod.py").write_text(
            "def f():\n    return 7\n", encoding="utf-8",
        )
        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            added = symbol_graph.build(base)
        self.assertEqual(len(calls), 1)
        self.assertEqual(added.pairs, [("alpha", "one"), ("newmod", "f")])
        self.assertEqual(
            added.who_calls("newmod", "f"), ["tests.test_alpha.T.test_one"],
        )
        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm_added = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(warm_added.pairs, added.pairs)

    def test_round94_symbol_graph_warm_build_parses_zero_at_300_files(self):
        base = self.root / "r94-300-files" / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "tests").mkdir()
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n", encoding="utf-8",
        )
        test_source = (
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_one(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n"
        )
        for number in range(300):
            (base / "tests" / f"test_m{number:03d}.py").write_text(
                test_source, encoding="utf-8",
            )
        real_parse = ast.parse
        calls = []

        def counting_parse(*args, **kwargs):
            calls.append(kwargs.get("filename") or (args[1] if len(args) > 1 else "?"))
            return real_parse(*args, **kwargs)

        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            cold = symbol_graph.build(base)
        self.assertGreaterEqual(len(calls), 300)
        self.assertEqual(cold.pairs, [("alpha", "one")])
        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(warm.pairs, cold.pairs)

    def test_round94_tester_like_source_names_record_skill(self):
        for name in ("tester.py", "testimonial.py", "testing_utils.py",
                     "testament.py", "pkg/tester.py"):
            with self.subTest(name=name):
                self.assertFalse(skills.is_test_file(name))
                report = {"changed_files": [name], "status": "passed_unverified"}
                self.assertEqual(skills.changed_source_files(report), [name])
                recorded = skills.skills_for_report(report)
                self.assertEqual(
                    [item["id"] for item in recorded],
                    ["source-change:" + name],
                )
                library = skills.SkillLibrary()
                self.assertEqual(library.record(report), recorded)
                self.assertEqual(library.skills, recorded)
        for name in _REAL_TEST_NAMES:
            with self.subTest(test_name=name):
                self.assertTrue(skills.is_test_file(name))
                self.assertEqual(
                    skills.changed_source_files({"changed_files": [name]}), [],
                )

    def test_round94_self_develop_wires_graph_and_skills_with_counted_call(self):
        copy = self._r94_theme_copy()
        base = copy / "naroth"
        home = self.root / "r94-selfdev-home"
        home.mkdir()
        real_build = symbol_graph.build
        with mock.patch.object(symbol_graph, "build", wraps=real_build) as build_mock, \
                mock.patch.object(
                    gap_discovery, "called_functions",
                    side_effect=AssertionError("called_functions should not re-parse"),
                ), mock.patch.object(
                    gap_discovery, "test_call_sites",
                    side_effect=AssertionError("test_call_sites should not re-parse"),
                ):
            result = selfdev.self_develop(
                naroth_dir=base, home=home, level="Smart",
            )
        self.assertEqual(build_mock.call_count, 1)
        self.assertEqual(result["status"], "passed_unverified", result.get("error"))
        self.assertEqual(result["gap"], "theme-fg-operator-regression")
        self.assertEqual(
            result["goal"],
            "Fix theme._fg so it combines the prefix and truecolor escape sequence.",
        )
        self.assertEqual(result["strategy"], "example-repair")
        self.assertTrue(result["real_pass"])
        self.assertTrue(result["gap_closed"])
        self.assertTrue(result["applied"])
        self.assertEqual(result["changed_files"], ["naroth/naroth_cli/theme.py"])
        self.assertEqual(result["callers"], ["tests.test_theme_fg.T.test_fg"])
        self.assertEqual(result["probe_detail"], "theme._fg uses a valid combination")
        self.assertIn("tests.test_theme_fg.T.test_fg", result["call_count_detail"])
        self.assertIn("passes", result["call_count_detail"])
        self.assertIn("2 counted calls", result["call_count_detail"])
        self.assertIn(
            "return prefix + f",
            (base / "naroth_cli" / "theme.py").read_text(encoding="utf-8"),
        )
        expected_skill = {
            "id": "source-change:naroth/naroth_cli/theme.py",
            "name": "source-change:naroth/naroth_cli/theme.py",
            "kind": "source-change",
            "file": "naroth/naroth_cli/theme.py",
            "language": "python",
            "evidence": "source-changed",
        }
        self.assertEqual(result["recorded_skills"], [expected_skill])
        self.assertEqual(result["skills"], [expected_skill])
        library_path = selfdev.skills_library_path(home, base)
        self.assertTrue(library_path.is_file())
        self.assertEqual(library_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(skills.SkillLibrary(library_path).skills, [expected_skill])
        rendered = selfdev.format_self_develop(result, "Smart")
        self.assertIn("source-change:naroth/naroth_cli/theme.py", rendered)
        self.assertIn("2 counted calls", rendered)

        runs = sorted((copy / ".git" / "naroth-runs").iterdir())
        report = json.loads((runs[-1] / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["planner"]["step_cap"], 4)
        self.assertLessEqual(report["planner"]["steps"], 4)
        self.assertEqual(report["changed_files"], ["naroth/naroth_cli/theme.py"])

        (base / "tests" / "test_naroth_cli.py").unlink()
        second = selfdev.self_develop(naroth_dir=base, home=home, level="Smart")
        self.assertEqual(second["status"], "no_gap")
        self.assertEqual(second["recorded_skills"], [])
        self.assertEqual(second["skills"], [expected_skill])

    def test_round94_skill_gate_needs_applied_non_test_source_change(self):
        library = skills.SkillLibrary()
        report = {
            "changed_files": [
                "naroth/naroth_cli/theme.py", "tests/test_theme.py", "README.md",
            ],
            "status": "passed_unverified",
        }
        recorded = selfdev._record_run_skills(
            library, report, {"status": "applied"},
        )
        self.assertEqual(
            [item["file"] for item in recorded], ["naroth/naroth_cli/theme.py"],
        )
        self.assertEqual(
            [item["file"] for item in library.skills],
            ["naroth/naroth_cli/theme.py"],
        )
        for label, changed, apply_info in (
            ("test-only", ["tests/test_x.py", "web/app.test.js", "test_help.py"],
             {"status": "applied"}),
            ("non-source", ["README.md", "notes.txt"], {"status": "applied"}),
            ("not-applied", ["calc.py"], {"status": "not_applied"}),
            ("not-requested", ["calc.py"], {"status": "not_requested"}),
        ):
            with self.subTest(case=label):
                self.assertEqual(
                    selfdev._record_run_skills(
                        skills.SkillLibrary(),
                        {"changed_files": changed, "status": "passed_unverified"},
                        apply_info,
                    ),
                    [],
                )
        own_library = skills.SkillLibrary()
        recorded = selfdev._record_run_skills(
            own_library, {"changed_files": ["tester.py", "tests/test_x.py"]},
            {"status": "applied"},
        )
        self.assertEqual([item["file"] for item in recorded], ["tester.py"])
        self.assertEqual(own_library.skills, recorded)
