import unittest

from reports.summary import summary_line


class SummaryTests(unittest.TestCase):
    def test_summary_with_counts(self):
        self.assertEqual(
            summary_line({"passed": 3, "failed": 1, "skipped": 0}),
            "3 passed, 1 failed, 0 skipped (4 total)",
        )

    def test_summary_without_passed_key(self):
        self.assertEqual(
            summary_line({"failed": 2, "skipped": 1}),
            "0 passed, 2 failed, 1 skipped (3 total)",
        )

    def test_summary_with_explicit_total(self):
        self.assertEqual(
            summary_line({"failed": 0, "skipped": 0, "total": 7}),
            "0 passed, 0 failed, 0 skipped (7 total)",
        )


if __name__ == "__main__":
    unittest.main()
