import unittest

from validation.checks import require_positive


class CheckTests(unittest.TestCase):
    def test_negative_is_rejected(self):
        with self.assertRaises(ValueError):
            require_positive(-1)

    def test_positive_is_returned(self):
        self.assertEqual(require_positive(3), 3)
