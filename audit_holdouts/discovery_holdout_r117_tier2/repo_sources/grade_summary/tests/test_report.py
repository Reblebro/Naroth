import unittest

from grades.report import pass_count, summarize


class ReportTests(unittest.TestCase):
    def test_summary_count_with_boundary(self):
        self.assertEqual(summarize([59, 60, 61, 90])["passed"], 3)

    def test_all_failed_counts(self):
        self.assertEqual(pass_count([0, 10, 59]), 0)

    def test_summary_total(self):
        self.assertEqual(summarize([75, 80])["total"], 2)


if __name__ == "__main__":
    unittest.main()
