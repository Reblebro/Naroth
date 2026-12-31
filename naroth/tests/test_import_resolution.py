"""Tests for import-to-file resolution in discovery_context."""
import os
import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from naroth_cli import discovery_context as dc


class ImportResolutionTests(unittest.TestCase):
    def _make_repo(self):
        d = tempfile.mkdtemp()
        root = Path(d)
        # src/ layout with a package module defining foo
        (root / "src" / "pkg").mkdir(parents=True)
        (root / "src" / "pkg" / "__init__.py").write_text("")
        (root / "src" / "pkg" / "mod.py").write_text("def foo(x):\n    return x\n")
        # a second file defining the same name foo, to prove the imported one wins
        (root / "other.py").write_text("def foo(x):\n    return -x\n")
        # test file in tests/ importing from the src package
        (root / "tests").mkdir()
        (root / "tests" / "test_x.py").write_text(
            "from pkg.mod import foo\n\nclass T:\n    def test(self):\n        assert foo(1) == 1\n"
        )
        return root

    def test_src_layout_resolves_imported_module(self):
        root = self._make_repo()
        tp = root / "tests" / "test_x.py"
        imp = dc._test_import_map(tp, root)
        self.assertIn("foo", imp)
        self.assertEqual(imp["foo"], "src/pkg/mod.py")

    def test_relative_import_resolves(self):
        root = self._make_repo()
        # add a sibling module and a test using relative import
        (root / "src" / "pkg" / "sibling.py").write_text("def bar(x):\n    return x + 1\n")
        (root / "src" / "pkg" / "test_rel.py").write_text(
            "from .sibling import bar\n\nclass T:\n    def test(self):\n        assert bar(1) == 2\n"
        )
        tp = root / "src" / "pkg" / "test_rel.py"
        imp = dc._test_import_map(tp, root)
        self.assertIn("bar", imp)
        self.assertEqual(imp["bar"], "src/pkg/sibling.py")

    def test_unresolvable_import_returns_none(self):
        root = self._make_repo()
        tp = root / "tests" / "test_x.py"
        # monkey: resolve a bogus module
        self.assertIsNone(dc._resolve_import_module("nope.module", 0, tp, root))


if __name__ == "__main__":
    unittest.main()
