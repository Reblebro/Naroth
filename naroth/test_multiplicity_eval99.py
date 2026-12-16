import tempfile
import unittest
from pathlib import Path
import multiplicity_eval99 as ev
import multiplicity99 as m
import topics


class MultiplicityEvalTests(unittest.TestCase):
    def test_validate_real_reserve_and_rejects_bad_id(self):
        data = m.load(m.ROOT / "multiplicity/reserve-v3.json")
        rows, free = ev.validate(data)
        self.assertEqual((len(rows), len(free)), (240, 48))
        with self.assertRaisesRegex(ValueError, "reserve ID"):
            ev.validate(dict(data, id="wrong"))

    def test_compare_paired_groups(self):
        rows_a = [{"id": str(i), "domain": "d1" if i < 4 else "d2", "family": i % 2, "correct": i < 2} for i in range(8)]
        rows_b = [{"id": r["id"], "domain": r["domain"], "family": r["family"], "correct": i < 3} for i, r in enumerate(rows_a)]
        a = {"correct": 2, "rows": rows_a}
        b = {"correct": 3, "rows": rows_b}
        result = ev.compare(a, b)
        self.assertEqual((result["before"], result["after"], result["total"]), (2, 3, 8))
        self.assertEqual((result["wins"], result["losses"]), (1, 0))
        self.assertEqual(result["delta_pp"], 12.5)
        self.assertEqual(result["families"], 4)
        self.assertIsInstance(result["gain_established"], bool)
        with self.assertRaisesRegex(ValueError, "task identity"):
            ev.compare(a, dict(b, rows=rows_b[::-1]))

    def test_record_archives_decision_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "waypoints.sqlite"
            decision = {"run": "run-9", "commit": "a" * 40, "parent_sha256": "b" * 64,
                        "winner": "depth", "winner_sha256": "c" * 64,
                        "arms": {"control": {"status": "verified", "candidate_sha256": "d" * 64,
                                             "receipt_sha256": "e" * 64, "summary": {"composite": 0.8}},
                                 "depth": {"status": "verified", "candidate_sha256": "f" * 64,
                                           "receipt_sha256": "1" * 64, "summary": {"composite": 1.0}},
                                 "compose": {"status": "unavailable", "reason": "timeout"}}}
            report = {"comparison": {"delta_pp": 3.0}, "preferred": "depth"}
            checkpoint = ev.record(db, decision, report, "2" * 64)
            self.assertIsInstance(checkpoint, int)
            with topics.dbopen(db) as conn:
                titles = sorted(r[0] for r in conn.execute("SELECT title FROM knowledge"))
            self.assertEqual(titles, ["Multiplicity run-9", "Multiplicity run-9 compose",
                                      "Multiplicity run-9 control", "Multiplicity run-9 depth"])
            self.assertTrue(topics.verify(db)["ok"])


if __name__ == '__main__':
    unittest.main()
