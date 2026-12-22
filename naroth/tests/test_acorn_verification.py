"""Independent verification for Worker 1's Acorn 003/004/005 candidates.

This fixture intentionally targets the candidate contract, not only the base
implementation. It covers mixed raw-entry expansion budgets, legacy Acorn 001
evidence with literal binding, scalar-starred syntax, module shadowing, and
top-level module aliases.
"""
import tempfile
import unittest
from pathlib import Path
import acorn
import topics


class AcornLiteralUnpackingVerification(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "waypoints.sqlite"
        self.source = (
            "raise RuntimeError('must never execute')\n"
            "def f(a, b, /, c=3, *, flag=False, **extra):\n"
            "    return (a, b, c, flag, extra)\n"
        )
        receipt = acorn.learn_signature(
            self.db, "sample", "f", self.source, "independent verification fixture"
        )
        self.sha = receipt["source_sha256"]

    def check(self, expression):
        return acorn.inspect_binding(self.db, "sample", self.sha, expression)

    def test_starred_scalar_is_not_an_approved_literal(self):
        self.assertEqual(
            self.check("sample.f(*(1,), 2)")["status"],
            "binding_matches_declaration",
        )
        self.assertEqual(
            self.check("sample.f(*[1], 2)")["status"],
            "binding_matches_declaration",
        )
        # *(1) is a starred scalar expression, not a tuple literal.
        self.assertEqual(
            self.check("sample.f(*(1), 2)")["status"], "unsupported_call"
        )

    def test_mixed_raw_expansion_budget_boundary(self):
        repeated = ["\"flag\": True"] * 63
        at_limit = "sample.f(*(1,), 2, **{" + ", ".join(repeated) + "})"
        over_limit = (
            "sample.f(*(1,), 2, **{" + ", ".join(repeated + ["\"flag\": True"]) + "})"
        )
        accepted = self.check(at_limit)
        self.assertEqual(accepted["status"], "binding_matches_declaration")
        self.assertFalse(accepted["source_executed"])
        rejected = self.check(over_limit)
        self.assertEqual(rejected["status"], "unsupported_call")
        self.assertFalse(rejected["source_executed"])

    def test_legacy_acorn_001_evidence_accepts_literal_binding(self):
        legacy_source = (
            "raise RuntimeError('must never execute')\n"
            "def g(x, y=1):\n"
            "    return x + y\n"
        )
        legacy = acorn.learn(
            self.db, "sample", "g", legacy_source, "independent legacy fixture"
        )
        result = acorn.inspect_binding(
            self.db,
            "sample",
            legacy["source_sha256"],
            'sample.g(*(1,), **{"y": 2})',
        )
        self.assertEqual(result["status"], "binding_matches_declaration")
        self.assertEqual(result["knowledge"], legacy["knowledge"])
        self.assertFalse(result["source_executed"])
        stale = acorn.digest(legacy_source + "\n# stale source\n")
        self.assertEqual(
            acorn.inspect_binding(
                self.db,
                "sample",
                stale,
                'sample.g(*(1,), **{"y": 2})',
            )["status"],
            "unknown",
        )
        self.assertTrue(topics.verify(self.db)["ok"])

    def test_source_audit_checks_top_level_module_alias(self):
        caller = 'import sample as s\ns.f(*(1, 2), **{"flag": True})\n'
        result = acorn.inspect_calls(self.db, "sample", self.sha, caller)
        self.assertEqual(result["status"], "checked")
        self.assertEqual(result["matched_calls"], 1)
        self.assertEqual(
            result["calls"][0]["status"], "binding_matches_declaration"
        )
        self.assertFalse(result["source_executed"])

    def test_source_audit_rejects_wildcard_import_shadowing(self):
        callers = [
            "from other import *\nsample.f(1, 2, flag=True)\n",
            "import sample as s\nfrom other import *\ns.f(1, 2, flag=True)\n",
        ]
        for caller in callers:
            result = acorn.inspect_calls(self.db, "sample", self.sha, caller)
            self.assertEqual(result["status"], "unsupported_source", caller)
            self.assertFalse(result["source_executed"])
            self.assertNotIn("calls", result, caller)


if __name__ == "__main__":
    unittest.main()
