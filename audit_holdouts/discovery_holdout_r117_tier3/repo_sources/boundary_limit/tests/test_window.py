import unittest

from limits.window import describe, is_within


class WindowTests(unittest.TestCase):
    def test_at_limit_allowed(self):
        self.assertEqual(is_within(8, 8), True)

    def test_below_limit_allowed(self):
        self.assertTrue(is_within(7, 8))

    def test_above_limit_blocked(self):
        self.assertFalse(is_within(9, 8))

    def test_default_limit(self):
        self.assertTrue(is_within(7))

    def test_describe(self):
        self.assertEqual(describe(8), "8h")


if __name__ == "__main__":
    unittest.main()
