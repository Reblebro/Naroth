import unittest

from grades.stats import average_score


class StatsTests(unittest.TestCase):
    def test_average_of_three_scores(self):
        self.assertEqual(average_score([10, 20, 30]), 20)

    def test_average_of_single_score(self):
        self.assertEqual(average_score([5]), 5)

    def test_average_of_no_scores_is_zero(self):
        self.assertEqual(average_score([]), 0)
