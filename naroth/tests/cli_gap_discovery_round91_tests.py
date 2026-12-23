"""Round 91 call-count confirmation for the untested-function probe."""
from __future__ import annotations

from naroth_cli import gap_discovery, selfdev
from tests.cli_phase2_round92_tests import R92Mixin

_BROKEN_MODULE = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('still broken')\n"
)
_WORKING_MODULE = (
    "def add_numbers(a, b):\n"
    "    return a + b\n"
)
_PLACEHOLDER = (
    "import unittest\n\nclass T(unittest.TestCase):\n"
    "    def test_small(self):\n        self.assertTrue(True)\n"
)


class R91Mixin(R92Mixin):
    def _r91_write_fixture(self, name, module_source, test_source):
        repo = self.root / name
        base = repo / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        return base

    def _r91_gap(self, base, function_name="add_numbers"):
        inspect = selfdev._inspect_code(base)
        self.assertIn(f"samplemod.py.{function_name}", inspect["untested"])
        gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
        return next(gap for gap in gaps if gap["function_name"] == function_name)

    def _r91_dead_shape_open(self, name, test_source, module_source=_BROKEN_MODULE):
        base = self._r91_write_fixture(name, module_source, _PLACEHOLDER)
        gap = self._r91_gap(base)
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("call-count wrapper saw no call", detail)

    def test_round91_false_and_call_keeps_gap_open(self):
        self._r91_dead_shape_open(
            "r91-short-and",
            "import unittest\n"
            "from naroth_cli.samplemod import add_numbers\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_short_and(self):\n"
            "        ok = False and add_numbers(2, 3)\n"
            "        self.assertFalse(ok)\n",
        )

    def test_round91_ternary_unpicked_call_keeps_gap_open(self):
        self._r91_dead_shape_open(
            "r91-ternary",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_ternary(self):\n"
            "        flag = False\n"
            "        value = samplemod.add_numbers(2, 3) if flag else 0\n"
            "        self.assertEqual(value, 0)\n",
        )

    def test_round91_comprehension_zero_call_keeps_gap_open(self):
        self._r91_dead_shape_open(
            "r91-comprehension",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_comprehension(self):\n"
            "        values = [samplemod.add_numbers(2, 3) for _ in range(0)]\n"
            "        self.assertEqual(values, [])\n",
        )

    def test_round91_same_line_dead_and_live_call_keeps_gap_open(self):
        module_source = (
            "def helper():\n"
            "    return 1\n\n"
            "def add_numbers(a, b):\n"
            "    raise RuntimeError('still broken')\n"
        )
        self._r91_dead_shape_open(
            "r91-same-line",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_same_line(self):\n"
            "        flag = False\n"
            "        self.assertEqual(samplemod.helper(), 1); ok = samplemod.add_numbers(2, 3) if flag else 0\n"
            "        self.assertFalse(ok)\n",
            module_source=module_source,
        )

    def test_round91_or_short_circuit_keeps_gap_open(self):
        self._r91_dead_shape_open(
            "r91-short-or",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_short_or(self):\n"
            "        ok = True or samplemod.add_numbers(2, 3)\n"
            "        self.assertTrue(ok)\n",
        )

    def test_round91_thread_call_closes_gap(self):
        base = self._r91_write_fixture("r91-thread", _WORKING_MODULE, _PLACEHOLDER)
        gap = self._r91_gap(base)
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import threading\n"
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_thread_call(self):\n"
            "        results = []\n"
            "        def worker():\n"
            "            results.append(samplemod.add_numbers(2, 3))\n"
            "        thread = threading.Thread(target=worker)\n"
            "        thread.start()\n"
            "        thread.join(timeout=10)\n"
            "        self.assertEqual(results, [5])\n",
            encoding="utf-8",
        )
        closed, detail = gap["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests.test_naroth_cli.T.test_thread_call", detail)
        self.assertIn("pass", detail)
        self.assertIn("1 counted call", detail)

    def test_round91_thread_function_reference_closes_gap(self):
        base = self._r91_write_fixture("r91-thread-ref", _WORKING_MODULE, _PLACEHOLDER)
        gap = self._r91_gap(base)
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "from concurrent.futures import ThreadPoolExecutor\n"
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_executor_call(self):\n"
            "        with ThreadPoolExecutor(max_workers=1) as pool:\n"
            "            future = pool.submit(samplemod.add_numbers, 2, 3)\n"
            "            self.assertEqual(future.result(timeout=10), 5)\n",
            encoding="utf-8",
        )
        closed, detail = gap["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests.test_naroth_cli.T.test_executor_call", detail)
        self.assertIn("1 counted call", detail)

    def test_round91_nested_subprocess_call_closes_gap(self):
        base = self._r91_write_fixture("r91-subprocess", _WORKING_MODULE, _PLACEHOLDER)
        gap = self._r91_gap(base)
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import subprocess\n"
            "import sys\n"
            "import unittest\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_subprocess_call(self):\n"
            "        code = 'from naroth_cli import samplemod; print(samplemod.add_numbers(2, 3))'\n"
            "        proc = subprocess.run(\n"
            "            [sys.executable, '-B', '-c', code],\n"
            "            capture_output=True, text=True, timeout=30, check=False,\n"
            "        )\n"
            "        self.assertEqual(proc.returncode, 0, proc.stderr)\n"
            "        self.assertEqual(proc.stdout.strip(), '5')\n",
            encoding="utf-8",
        )
        closed, detail = gap["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests.test_naroth_cli.T.test_subprocess_call", detail)
        self.assertIn("pass", detail)
        self.assertIn("1 counted call", detail)

    def test_round91_real_call_in_passing_test_closes_gap(self):
        base = self._r91_write_fixture("r91-real-call", _WORKING_MODULE, _PLACEHOLDER)
        gap = self._r91_gap(base)
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_real_call(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
            encoding="utf-8",
        )
        inspect = selfdev._inspect_code(base)
        self.assertNotIn("samplemod.py.add_numbers", inspect["untested"])
        closed, detail = gap["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests/test_naroth_cli.py:", detail)
        self.assertIn("tests.test_naroth_cli.T.test_real_call", detail)
        self.assertIn("pass", detail)
        self.assertIn("1 counted call", detail)

    def test_round91_unreplaceable_function_keeps_gap_open(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    return a + b\n\n"
            "add_numbers = abs\n"
        )
        base = self._r91_write_fixture("r91-builtin", module_source, _PLACEHOLDER)
        gap = self._r91_gap(base)
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_builtin(self):\n"
            "        self.assertEqual(samplemod.add_numbers(-2), 2)\n",
            encoding="utf-8",
        )
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("could not replace the target", detail)
        self.assertIn("built-in", detail)

    def test_round91_wrapper_failure_keeps_gap_open(self):
        base = self._r91_write_fixture("r91-wrapper-fail", _WORKING_MODULE, _PLACEHOLDER)
        gap = self._r91_gap(base)
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_wrapper_visible(self):\n"
            "        self.assertIsNone(getattr(samplemod.add_numbers, '__wrapped__', None))\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
            encoding="utf-8",
        )
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("did not pass with the call-count wrapper", detail)

    def test_round91_two_functions_same_line_counted_separately(self):
        module_source = (
            "def first(n):\n"
            "    return n - 1\n\n"
            "def second(n):\n"
            "    return n - 2\n"
        )
        base = self._r91_write_fixture("r91-two-functions", module_source, _PLACEHOLDER)
        inspect = selfdev._inspect_code(base)
        gaps = {
            gap["function_name"]: gap
            for gap in gap_discovery.scan_untested_functions(inspect, base.parent)
        }
        first_gap = gaps["first"]
        second_gap = gaps["second"]
        self.assertTrue(first_gap["probe"](base)[0])
        self.assertTrue(second_gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_two_functions(self):\n"
            "        flag = False\n"
            "        self.assertEqual(samplemod.second(3), 1); value = samplemod.first(3) if flag else 0\n"
            "        self.assertEqual(value, 0)\n",
            encoding="utf-8",
        )
        first_open, first_detail = first_gap["probe"](base)
        self.assertTrue(first_open, first_detail)
        self.assertIn("saw no call", first_detail)
        second_open, second_detail = second_gap["probe"](base)
        self.assertFalse(second_open, second_detail)
        self.assertIn("pass", second_detail)
        self.assertIn("1 counted call", second_detail)
