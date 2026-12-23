"""Round 89 receiver and live-branch untested-function probe tests."""
from __future__ import annotations

from naroth_cli import gap_discovery, selfdev


class R89Mixin:
    def _r89_write_fixture(self, name, module_source, test_source):
        repo = self.root / name
        base = repo / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        return base

    def _r89_assert_gap_open(self, base, expected_detail="does not name"):
        inspect = selfdev._inspect_code(base)
        self.assertIn("samplemod.py.add_numbers", inspect["untested"])
        gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
        gap = next(gap for gap in gaps if gap["function_name"] == "add_numbers")
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn(expected_detail, detail)
        return inspect, gap

    def test_round89_same_named_test_method_does_not_close_gap(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    raise RuntimeError('still broken')\n"
        )
        test_source = (
            "import unittest\n\n"
            "class T(unittest.TestCase):\n"
            "    def add_numbers(self, a, b):\n"
            "        return a + b\n"
            "    def test_same_named_method(self):\n"
            "        self.assertEqual(self.add_numbers(2, 3), 5)\n"
        )
        base = self._r89_write_fixture("r89-self-method", module_source, test_source)
        self._r89_assert_gap_open(base)

    def test_round89_if_false_branch_does_not_close_gap(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    raise RuntimeError('still broken')\n"
        )
        test_source = (
            "import unittest\n"
            "from naroth_cli.samplemod import add_numbers\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_dead_branch(self):\n"
            "        if False:\n"
            "            add_numbers(2, 3)\n"
            "        self.assertTrue(True)\n"
        )
        base = self._r89_write_fixture("r89-if-false", module_source, test_source)
        self._r89_assert_gap_open(base)

    def test_round89_nested_def_never_called_does_not_close_gap(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    raise RuntimeError('still broken')\n"
        )
        test_source = (
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_nested_never_called(self):\n"
            "        def helper():\n"
            "            samplemod.add_numbers(2, 3)\n"
            "        self.assertTrue(callable(helper))\n"
        )
        base = self._r89_write_fixture("r89-nested-def", module_source, test_source)
        self._r89_assert_gap_open(base, "call-count wrapper saw no call")

    def test_round89_real_samplemod_call_still_closes_gap(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    return a + b\n"
        )
        placeholder = (
            "import unittest\n\nclass T(unittest.TestCase):\n"
            "    def test_small(self):\n        self.assertTrue(True)\n"
        )
        test_source = (
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_real_call(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n"
        )
        base = self._r89_write_fixture("r89-real-call", module_source, placeholder)
        inspect = selfdev._inspect_code(base)
        gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
        gap = next(gap for gap in gaps if gap["function_name"] == "add_numbers")
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        inspect = selfdev._inspect_code(base)
        self.assertNotIn("samplemod.py.add_numbers", inspect["untested"])
        closed, detail = gap["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests/test_naroth_cli.py:", detail)
        self.assertIn("tests.test_naroth_cli.T.test_real_call", detail)
        self.assertIn("pass", detail)
