import unittest

from scheduler.delay import describe, wait_seconds


class DelayTests(unittest.TestCase):
    def test_default_base(self):
        self.assertEqual(wait_seconds(2), 20)

    def test_custom_base(self):
        self.assertEqual(wait_seconds(2, 3), 12)

    def test_first_attempt_custom(self):
        self.assertEqual(wait_seconds(0, 4), 4)

    def test_describe(self):
        self.assertEqual(describe(2), "attempt 2")


if __name__ == "__main__":
    unittest.main()
