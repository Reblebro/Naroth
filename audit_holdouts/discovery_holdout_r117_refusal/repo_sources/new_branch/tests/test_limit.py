import unittest

from guard.limit import load_limit


class LimitTests(unittest.TestCase):
    def test_non_positive_rejected(self):
        with self.assertRaises(ValueError):
            load_limit("0")

    def test_valid_limit(self):
        self.assertEqual(load_limit("5"), 5)


if __name__ == "__main__":
    unittest.main()
