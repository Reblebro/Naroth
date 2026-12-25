import unittest

from ranking.formatting import rank_label
from ranking.order import rank_rows


class RankTests(unittest.TestCase):
    def test_rank_labels_order(self):
        records = [
            {"name": "Zoe", "score": 5},
            {"name": "Ada", "score": 9},
            {"name": "Mia", "score": 5},
        ]
        self.assertEqual(rank_rows(records), ["1. Ada", "2. Zoe", "3. Mia"])

    def test_rank_label_helper(self):
        self.assertEqual(rank_label(2, " Bo "), "2. Bo")

    def test_empty_rank_rows(self):
        self.assertEqual(rank_rows([]), [])


if __name__ == "__main__":
    unittest.main()
