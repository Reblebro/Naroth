import ast
import unittest
from naroth_cli import native_planner


def _files(mapping):
    return {p: {"text": t} for p, t in mapping.items()}


class TestDeleteFileGate(unittest.TestCase):
    def test_fix_task_on_function_never_selects_delete_file(self):
        files = _files({
            "a.py": "def f():\n    return 1\n",
        })
        functions = {"a.f": [{"path": "a.py", "node": None, "data": {}}]}
        edits, info = native_planner._try_delete_file(
            files, "Fix a.py f: make it return 2", named_paths=["a.py"], functions=functions,
        )
        self.assertIsNone(edits)

    def test_explicit_delete_unimported_selects(self):
        files = _files({
            "a.py": "def f():\n    return 1\n",
        })
        edits, info = native_planner._try_delete_file(
            files, "delete a.py", named_paths=["a.py"], functions={},
        )
        self.assertIsNotNone(edits)
        self.assertTrue(edits[0].get("delete"))

    def test_delete_imported_refused(self):
        files = _files({
            "a.py": "def f():\n    return 1\n",
            "b.py": "import a\n",
        })
        edits, info = native_planner._try_delete_file(
            files, "delete a.py", named_paths=["a.py"], functions={},
        )
        self.assertIsNone(edits)
        self.assertIn("imported", info.get("reason", ""))


if __name__ == "__main__":
    unittest.main()
