import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import native_planner, repo as repo_mod


def _make_repo(files):
    temp = tempfile.TemporaryDirectory()
    repo = Path(temp.name) / "repo"
    repo.mkdir()
    for rel, content in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    repo_mod.git(repo, "init")
    repo_mod.git(repo, "add", ".")
    repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-m", "initial")
    return repo, temp


class TestImportTargetResolution(unittest.TestCase):
    def test_duplicate_resolves_to_imported_module(self):
        repo, temp = _make_repo({
            "mod_a.py": "def foo(x):\n    return x + 1\n",
            "mod_b.py": "def foo(x):\n    return x * 2\n",
            "test_mod.py": ("import unittest\nfrom mod_a import foo\n\nclass T(unittest.TestCase):\n"
                            "    def test_foo(self):\n        self.assertEqual(foo(3), 999)\n"),
        })
        self.addCleanup(temp.cleanup)
        files, functions, info = native_planner._scan(str(repo))
        ctx = {
            "frames": [],
            "target_candidates": [],
            "target_frame": None,
            "deepest_target_frame": None,
            "assertion_calls": [{"function": "foo", "module_path": None}],
            "method_calls": [],
            "failing_assertion": "assert foo(3) == 999",
            "test_id": "test_mod.T.test_foo",
        }
        name, reason, target = native_planner._find_target_from_failure(
            functions, ctx, work=str(repo)
        )
        self.assertEqual(name, "foo")
        self.assertEqual(reason, "")
        self.assertIsNotNone(target)
        self.assertEqual(target.get("path"), "mod_a.py")

    def test_wildcard_import_refuses(self):
        repo, temp = _make_repo({
            "mod_a.py": "def foo(x):\n    return x + 1\n",
            "mod_b.py": "def foo(x):\n    return x * 2\n",
            "test_mod.py": ("import unittest\nfrom mod_a import *\nfrom mod_b import *\n\nclass T(unittest.TestCase):\n"
                            "    def test_foo(self):\n        self.assertEqual(foo(3), 999)\n"),
        })
        self.addCleanup(temp.cleanup)
        files, functions, info = native_planner._scan(str(repo))
        ctx = {
            "frames": [],
            "target_candidates": [],
            "target_frame": None,
            "deepest_target_frame": None,
            "assertion_calls": [{"function": "foo", "module_path": None}],
            "method_calls": [],
            "failing_assertion": "assert foo(3) == 999",
            "test_id": "test_mod.T.test_foo",
        }
        name, reason, target = native_planner._find_target_from_failure(
            functions, ctx, work=str(repo)
        )
        self.assertIsNone(name)
        self.assertIsNone(target)
        self.assertIn("wildcard", reason)

    def test_two_way_match_refuses(self):
        repo, temp = _make_repo({
            "mod_a.py": "def foo(x):\n    return x + 1\n",
            "mod_b.py": "def foo(x):\n    return x * 2\n",
            "test_mod.py": ("import unittest\nimport mod_a\nimport mod_b\n\nclass T(unittest.TestCase):\n"
                            "    def test_foo(self):\n        self.assertEqual(mod_a.foo(3), 4)\n        self.assertEqual(mod_b.foo(3), 8)\n"),
        })
        self.addCleanup(temp.cleanup)
        files, functions, info = native_planner._scan(str(repo))
        ctx = {
            "frames": [],
            "target_candidates": [],
            "target_frame": None,
            "deepest_target_frame": None,
            "assertion_calls": [{"function": "foo", "module_path": None}],
            "method_calls": [],
            "failing_assertion": "assert mod_a.foo(3) == 4",
            "test_id": "test_mod.T.test_foo",
        }
        name, reason, target = native_planner._find_target_from_failure(
            functions, ctx, work=str(repo)
        )
        self.assertIsNone(name)
        self.assertIsNone(target)
        self.assertIn("matched imports", reason)


if __name__ == "__main__":
    unittest.main()
