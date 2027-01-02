import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import discovery_context, native_planner


def _extract_function(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            seg = ast.get_source_segment(text, node)
            if seg:
                return seg
    raise AssertionError("function not found: " + name)


def _extract_class(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            seg = ast.get_source_segment(text, node)
            if seg:
                return seg
    raise AssertionError("class not found: " + name)


def _extract_assignment(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == name:
                    return ast.get_source_segment(text, node)
    raise AssertionError("assignment not found: " + name)


class TestDictValueSwapRealFunction(unittest.TestCase):
    def _make_repo(self, code: str, test: str):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        (repo / "calc.py").write_text(code, encoding="utf-8")
        (repo / "test_calc.py").write_text(test, encoding="utf-8")
        (repo / ".naroth.json").write_text(
            json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"]}) + "\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=str(repo), check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-m", "initial"], cwd=str(repo), check=True, capture_output=True)
        return repo

    def test_dict_value_swap_voice_shape(self):
        base = NAROTH_DIR / "naroth_cli" / "voice.py"
        repl = _extract_assignment(base, "_REPLIES")
        func = _extract_function(base, "general_question_reply")
        defect_func = func.replace('return _REPLIES[spec.name]["question"]',
                                  'return _REPLIES[spec.name]["unclear"]')
        self.assertNotEqual(defect_func, func)
        code = ("class _Spec:\n    def __init__(self, name):\n        self.name = name\n\ndef get_level(level):\n    return _Spec(level)\n\nlevels = type('levels', (), {'get_level': staticmethod(get_level)})\n\n" + repl + "\n\n" + defect_func + "\n")
        test = (
            "import unittest\n"
            "from calc import general_question_reply, _REPLIES\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_general_question_reply_returns_question_message(self):\n"
            "        self.assertEqual(general_question_reply('Simple'), _REPLIES['Simple']['question'])\n"
        )
        repo = self._make_repo(code, test)
        tc = ["python3", "-B", "-m", "unittest", "-q"]
        proc = subprocess.run(tc, cwd=str(repo), capture_output=True, text=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc.general_question_reply", step_budget=8, retry_budget=1,
            test_command=tc, test_failure_context=ctx, plan_deadline=300,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "dict-value-swap")
        edits = (res.get("plan") or {}).get("edits") or []
        self.assertEqual(len(edits), 1)
        old = edits[0]["old"]
        new = edits[0]["new"]
        self.assertEqual(new, old.replace('return _REPLIES[spec.name]["unclear"]',
                                         'return _REPLIES[spec.name]["question"]'))

    def test_exception_class_swap_config_shape(self):
        base = NAROTH_DIR / "naroth_cli" / "config.py"
        cls = _extract_class(base, "CliError")
        func = _extract_function(base, "_parse_json")
        defect_func = func.replace("except (ValueError, RecursionError)",
                                  "except (TypeError, RecursionError)")
        self.assertNotEqual(defect_func, func)
        code = "import json\n\n" + cls + "\n\n" + defect_func + "\n"
        test = (
            "import unittest\n"
            "import json\n"
            "from calc import _parse_json, CliError\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_parse_json_raises_cli_error_for_invalid_json(self):\n"
            "        with self.assertRaises(CliError):\n"
            "            _parse_json('{bad', 'x')\n"
        )
        repo = self._make_repo(code, test)
        tc = ["python3", "-B", "-m", "unittest", "-q"]
        proc = subprocess.run(tc, cwd=str(repo), capture_output=True, text=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "calc._parse_json", step_budget=8, retry_budget=1,
            test_command=tc, test_failure_context=ctx, plan_deadline=300,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "exception-class-swap")
        edits = (res.get("plan") or {}).get("edits") or []
        self.assertEqual(len(edits), 1)
        old = edits[0]["old"]
        new = edits[0]["new"]
        self.assertEqual(new, old.replace("except (TypeError, RecursionError)",
                                         "except (ValueError, RecursionError)"))


if __name__ == "__main__":
    unittest.main()
