import tempfile
import unittest
from pathlib import Path
import praxis_eval100 as pe
import topics


class PraxisEvalTests(unittest.TestCase):
    def test_paired_free_counts_wins_losses_and_checks_identity(self):
        a = {"correct": 2, "total": 3,
             "details": [{"id": "a", "correct": True}, {"id": "b", "correct": False}, {"id": "c", "correct": True}]}
        b = {"correct": 2, "total": 3,
             "details": [{"id": "a", "correct": False}, {"id": "b", "correct": True}, {"id": "c", "correct": True}]}
        result = pe.paired_free(a, b)
        self.assertEqual(result, dict(before=2, after=2, total=3, wins=1, losses=1))
        with self.assertRaisesRegex(ValueError, "free identity"):
            pe.paired_free(a, dict(b, details=[dict(x, id="other") for x in b["details"]]))

    def test_record_archives_arms_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "waypoints.sqlite"
            decision = {"run": "run-7", "commit": "a" * 40, "parent_sha256": "b" * 64, "winner": "copy",
                        "arms": {"generative": {"status": "verified", "candidate_sha256": "c" * 64,
                                                "receipt_sha256": "d" * 64, "summary": {"correct": 5}},
                                 "copy": {"status": "verified", "candidate_sha256": "e" * 64,
                                          "receipt_sha256": "f" * 64, "summary": {"correct": 8}},
                                 "contrast": {"status": "unavailable", "reason": "worker missing"}}}
            report = {"preferred": "copy", "parent_sha256": "b" * 64, "candidate_sha256": "e" * 64,
                      "comparison": {"delta_pp": 2.0}, "constructive_comparison": {"wins": 3, "losses": 1}}
            checkpoint = pe.record(db, decision, report, "1" * 64)
            self.assertIsInstance(checkpoint, int)
            with topics.dbopen(db) as conn:
                titles = sorted(r[0] for r in conn.execute("SELECT title FROM knowledge"))
            self.assertEqual(titles, ["Praxis run-7", "Praxis run-7 contrast",
                                      "Praxis run-7 copy", "Praxis run-7 generative"])
            self.assertTrue(topics.verify(db)["ok"])


if __name__ == '__main__':
    unittest.main()
