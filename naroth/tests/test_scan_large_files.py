"""Planner scan tests: large files stay plannable up to the planner's own cap.

Before this change the planner dropped any file that the static inventory
refused for its AST node limit, and any file above the general 256 KiB limit.
Rows that live in large modules could never be planned. The planner only needs
a parsed tree, so it now lists functions from the tree when the inventory
refuses a file for a limit, and it reads files up to PLANNER_MAX_FILE.
"""
from __future__ import annotations

import ast
import subprocess
import tempfile
import unittest
from pathlib import Path

import project_structure

from naroth_cli import native_planner


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=test@example.com", "-c", "user.name=test", *args],
        cwd=root,
        check=True,
        stdout=subprocess.DEVNULL,
    )


class ScanLargeFilesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _git(self.root, "init", "-q")

    def tearDown(self):
        self._tmp.cleanup()

    def _commit(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            (self.root / name).write_text(text, encoding="utf-8")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "fixture")

    def test_file_over_inventory_node_limit_is_still_indexed(self):
        body = []
        for index in range(3000):
            body.append(
                f"def helper_{index}(x):\n"
                f"    y = x + {index}\n"
                f"    return y * 2\n"
            )
        text = "\n".join(body)
        self._commit({"big.py": text})
        self.assertGreater(
            sum(1 for _ in ast.walk(ast.parse(text))),
            project_structure.MAX_NODES,
        )
        self.assertLess(len(text), native_planner.PLANNER_MAX_FILE)

        files, functions, info = native_planner._scan(self.root)

        self.assertIn("big.py", files)
        self.assertIn("helper_0", functions)
        self.assertIn("helper_2999", functions)
        reasons = [row["path"] for row in info["partial_inventory_files"]]
        self.assertEqual(reasons, ["big.py"])
        self.assertEqual(info["skipped_count"], 0)

    def test_file_over_general_size_limit_is_indexed_under_planner_cap(self):
        from naroth_cli import repo

        parts = []
        size = 0
        index = 0
        while size <= repo.MAX_FILE:
            part = f"def wide_{index}(a, b):\n    return a + b + {index}\n"
            parts.append(part)
            size += len(part)
            index += 1
        self._commit({"wide.py": "\n".join(parts)})

        files, functions, _info = native_planner._scan(self.root)

        self.assertIn("wide.py", files)
        self.assertIn("wide_0", functions)

    def test_file_over_planner_cap_is_still_skipped(self):
        pad = "# pad\n" * 400000
        self._commit({"huge.py": "def huge():\n    return 1\n" + pad})

        files, functions, info = native_planner._scan(self.root)

        self.assertNotIn("huge.py", files)
        self.assertNotIn("huge", functions)
        skipped = {row["path"]: row["reason"] for row in info["skipped_files"]}
        self.assertIn("huge.py", skipped)
        self.assertIn("oversized", skipped["huge.py"])


if __name__ == "__main__":
    unittest.main()