"""Independent verification cases for Acorn source-call auditing."""
import tempfile
from pathlib import Path
import unittest
import acorn
import topics


class AcornVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "waypoints.sqlite"
        source = (
            "raise RuntimeError('must never execute')\n"
            "def f(a, b, /, c=3, *, flag=False, **extra):\n"
            "    return (a, b, c, flag, extra)\n"
        )
        receipt = acorn.learn_signature(
            self.db, "sample", "f", source, "independent verification fixture"
        )
        self.sha = receipt["source_sha256"]

    def test_source_audit_rejects_wildcard_import_shadowing(self):
        caller = "from other import *\nsample.f(1, 2, flag=True)\n"
        result = acorn.inspect_calls(self.db, "sample", self.sha, caller)
        self.assertEqual(result["status"], "unsupported_source")
        self.assertFalse(result["source_executed"])

    def test_source_audit_rejects_wildcard_import_alias_shadowing(self):
        caller = (
            "import sample as s\n"
            "from other import *\n"
            "s.f(*(1, 2), **{'flag': True})\n"
        )
        result = acorn.inspect_calls(self.db, "sample", self.sha, caller)
        self.assertEqual(result["status"], "unsupported_source")
        self.assertFalse(result["source_executed"])

    def test_source_audit_preserves_budget_and_stale_evidence(self):
        _, sha = self.unpacking_fixture()
        too_many = "sample.f(*(" + ", ".join(["1"] * (acorn.EXPANSION_LIMIT + 1)) + "))\n"
        result = acorn.inspect_calls(self.db, "sample", sha, too_many)
        self.assertEqual(result["status"], "checked")
        self.assertEqual(result["calls"][0]["status"], "unsupported_call")
        self.assertFalse(result["source_executed"])
        stale = acorn.digest("changed")
        result = acorn.inspect_calls(self.db, "sample", stale, "sample.f(1, 2, flag=True)\n")
        self.assertEqual(result["status"], "checked")
        self.assertEqual(result["calls"][0]["status"], "unknown")
        self.assertFalse(result["source_executed"])

    def unpacking_fixture(self):
        source = (
            "raise RuntimeError('must never execute')\n"
            "def f(a, b, /, c=3, *, flag=False, **extra):\n"
            "    return (a, b, c, flag, extra)\n"
        )
        receipt = acorn.learn_signature(
            self.db, "sample", "f", source, "independent verification fixture"
        )
        return source, receipt["source_sha256"]

    def test_source_audit_does_not_execute_source(self):
        caller = (
            "raise RuntimeError('must never execute')\n"
            "import sample as s\n"
            "s.f(*(1, 2), **{'flag': True})\n"
        )
        result = acorn.inspect_calls(self.db, "sample", self.sha, caller)
        self.assertEqual(result["status"], "checked")
        self.assertEqual(result["calls"][0]["status"], "binding_matches_declaration")
        self.assertFalse(result["source_executed"])
        self.assertTrue(topics.verify(self.db)["ok"])


if __name__ == "__main__":
    unittest.main()
