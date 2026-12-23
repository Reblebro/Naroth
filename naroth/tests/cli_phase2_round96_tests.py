"""Round 96 tests: one-by-one caller gate, scan-root prune, and the four-kind limit."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import shutil
from unittest import mock

from naroth_cli import repo as repo_mod, selfdev, symbol_graph
from tests.cli_memory_fixtures import MISSING_IMAGE, NAROTH_DIR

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


def _r96_tree(root, name):
    base = Path(root) / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "tests").mkdir()
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "alpha.py").write_text(
        "def one():\n    return 1\n\ndef two():\n    return 2\n", encoding="utf-8",
    )
    return base


def _r96_cache_entries(root):
    resolved = Path(root).resolve()
    return [
        key for key in symbol_graph._SCAN_CACHE
        if Path(key[0]).is_relative_to(resolved)
    ]


def _r96_counting_parse():
    real_parse = ast.parse
    calls = []

    def counting_parse(*args, **kwargs):
        calls.append(kwargs.get("filename") or (args[1] if len(args) > 1 else "?"))
        return real_parse(*args, **kwargs)

    return calls, counting_parse


class R96Mixin:
    def _r96_full_theme_copy(self, name="r96-selfdev-18-files"):
        copy = self.root / name
        base = copy / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        shutil.copytree(
            NAROTH_DIR / "naroth_cli", base / "naroth_cli",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        shutil.copytree(
            NAROTH_DIR / "tests", base / "tests",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        for module_name in ("code_gate69.py", "project_structure.py", "synthesis65.py"):
            shutil.copy2(NAROTH_DIR / module_name, base / module_name)
        (base / "tests" / "test_theme_fg.py").write_text(_FG_TEST, encoding="utf-8")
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
        (copy / ".naroth.json").write_text(json.dumps(config) + "\n", encoding="utf-8")
        repo_mod.git(copy, "init")
        repo_mod.git(copy, "add", ".")
        repo_mod.git(
            copy, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-m", "round 96 self-development copy",
        )
        return copy

    def test_round96_self_develop_ignores_failing_caller_and_closes_with_passing_caller(self):
        copy = self._r96_full_theme_copy()
        base = copy / "naroth"
        self.assertEqual(len(list((base / "tests").glob("test_*.py"))), 18)
        home = self.root / "r96-selfdev-18-files-home"
        home.mkdir()
        failing = (
            "tests.test_naroth_cli.NarothCliTests."
            "test_self_check_known_gap_and_self_develop_real_copy_loop"
        )
        passing = "tests.test_theme_fg.T.test_fg"
        result = selfdev.self_develop(naroth_dir=base, home=home, level="Smart")
        self.assertEqual(result["status"], "passed_unverified", result.get("error"))
        self.assertNotEqual(result["status"], "gap_remains")
        self.assertTrue(result["gap_closed"])
        self.assertTrue(result["real_pass"])
        self.assertTrue(result["applied"])
        self.assertEqual(result["gap"], "theme-fg-operator-regression")
        self.assertEqual(result["callers"], [failing, passing])
        detail = result["call_count_detail"] or ""
        self.assertIn(passing, detail)
        self.assertIn("passes with 2 counted calls", detail)
        self.assertIn(failing, detail)
        self.assertIn("ignored", detail)
        self.assertIn("did not pass", detail)
        rendered = selfdev.format_self_develop(result, "Smart")
        self.assertIn(passing, rendered)
        self.assertIn(failing, rendered)
        self.assertIn("ignored", rendered)
        self.assertIn("did not pass", rendered)

    def test_round96_call_count_gate_needs_a_passing_caller_with_counted_call(self):
        base = _r96_tree(self.root, "r96-gate")
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_fail.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fail(self):\n"
            "        self.assertEqual(alpha.one(), 2)\n",
            encoding="utf-8",
        )
        (base / "tests" / "test_no_call.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_no_call(self):\n"
            "        self.assertIs(alpha.one, alpha.one)\n",
            encoding="utf-8",
        )
        (base / "tests" / "test_real.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_real(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n",
            encoding="utf-8",
        )
        failure = "tests.test_fail.T.test_fail"
        no_call = "tests.test_no_call.T.test_no_call"
        real = "tests.test_real.T.test_real"
        still_open, detail = selfdev._call_count_gate(
            base, [failure, no_call], ("alpha", "one"),
        )
        self.assertTrue(still_open, detail)
        self.assertIn(failure, detail)
        self.assertIn(no_call, detail)
        self.assertIn("ignored", detail)
        self.assertIn("did not pass", detail)
        self.assertIn("saw no call", detail)
        still_open, detail = selfdev._call_count_gate(
            base, [failure, real], ("alpha", "one"),
        )
        self.assertFalse(still_open, detail)
        self.assertIn(real, detail)
        self.assertIn("passes with 1 counted call", detail)
        self.assertIn(failure, detail)
        self.assertIn("ignored", detail)
        self.assertIn("did not pass", detail)

    def test_round96_symbol_graph_prunes_against_resolved_tests_scan_root(self):
        outer_base = self.root / "r96-nested-outer"
        (outer_base / "naroth_cli").mkdir(parents=True)
        (outer_base / "tests").mkdir(parents=True)
        (outer_base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (outer_base / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n", encoding="utf-8",
        )
        inner_base = outer_base / "naroth"
        (inner_base / "naroth_cli").mkdir(parents=True)
        (inner_base / "tests").mkdir(parents=True)
        (inner_base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (inner_base / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n", encoding="utf-8",
        )
        source = (
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_one(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n"
        )
        inner_test = inner_base / "tests" / "test_inner.py"
        inner_test.write_text(source, encoding="utf-8")
        (outer_base / "tests" / "test_outer.py").write_text(source, encoding="utf-8")
        inner = symbol_graph.build(inner_base)
        self.assertEqual(
            inner.who_calls("alpha", "one"), ["tests.test_inner.T.test_one"],
        )
        outer = symbol_graph.build(outer_base)
        self.assertEqual(
            outer.who_calls("alpha", "one"), ["tests.test_outer.T.test_one"],
        )
        inner_entries = _r96_cache_entries(inner_base)
        self.assertEqual(len(inner_entries), 1)
        self.assertEqual(inner_entries[0][0], str(inner_test.resolve()))
        calls, counting_parse = _r96_counting_parse()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(inner_base)
        self.assertEqual(calls, [])
        self.assertEqual(
            warm.who_calls("alpha", "one"), ["tests.test_inner.T.test_one"],
        )
        self.assertEqual(len(_r96_cache_entries(inner_base)), 1)

    def test_round96_symbol_graph_symlinked_tests_prune_drops_external_key(self):
        root = self.root / "r96-symlink"
        external = root / "external-tests"
        external.mkdir(parents=True)
        base = root / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n", encoding="utf-8",
        )
        external_test = external / "test_ext.py"
        external_test.write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_ext(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n",
            encoding="utf-8",
        )
        (base / "tests").symlink_to(external, target_is_directory=True)
        graph = symbol_graph.build(base)
        self.assertEqual(graph.pairs, [("alpha", "one")])
        self.assertEqual(graph.who_calls("alpha", "one"), ["tests.test_ext.T.test_ext"])
        entries = _r96_cache_entries(external)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0][0], str(external_test.resolve()))
        (base / "tests" / "test_ext.py").unlink()
        deleted = symbol_graph.build(base)
        self.assertEqual(deleted.pairs, [])
        self.assertEqual(deleted.edges(), [])
        self.assertEqual(_r96_cache_entries(external), [])
        self.assertFalse(any(
            key[0] == str(external_test.resolve()) for key in symbol_graph._SCAN_CACHE
        ))

    def test_round96_symbol_graph_known_limit_names_four_caller_kinds(self):
        doc = symbol_graph.__doc__ or ""
        for token in (
            "nested", "``lambda``", "reference-only", "embedded-string-only",
            "``who_calls`` returns ``[]``", "false negative",
        ):
            self.assertIn(token, doc)
        base = _r96_tree(self.root, "r96-four-kinds")
        (base / "tests" / "test_four.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_plain(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n"
            "    def test_nested(self):\n"
            "        def inner():\n"
            "            return alpha.two()\n"
            "        self.assertTrue(callable(inner))\n"
            "    def test_lambda(self):\n"
            "        fn = lambda: alpha.two()\n"
            "        self.assertTrue(callable(fn))\n"
            "    def test_ref(self):\n"
            "        fn = alpha.two\n"
            "        self.assertTrue(callable(fn))\n"
            "    def test_string(self):\n"
            '        text = "from naroth_cli import alpha\\nalpha.two()"\n'
            "        self.assertEqual(len(text.splitlines()), 2)\n",
            encoding="utf-8",
        )
        four = [
            "tests.test_four.T.test_lambda",
            "tests.test_four.T.test_nested",
            "tests.test_four.T.test_ref",
            "tests.test_four.T.test_string",
        ]
        pairs, sites = symbol_graph.gap_data(base)
        self.assertEqual(pairs, {("alpha", "one")})
        found = sorted({
            site["test_id"] for site in sites
            if (site["module"], site["name"]) == ("alpha", "two")
        })
        self.assertEqual(found, four)
        graph = symbol_graph.build(base)
        self.assertTrue(graph.has_pair("alpha", "one"))
        self.assertFalse(graph.has_pair("alpha", "two"))
        self.assertEqual(graph.who_calls("alpha", "two"), [])
        self.assertEqual(graph.caller_pairs("alpha", "two"), [])
        calls, counting_parse = _r96_counting_parse()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(warm.who_calls("alpha", "two"), [])
        self.assertEqual(
            warm.who_calls("alpha", "one"), ["tests.test_four.T.test_plain"],
        )
