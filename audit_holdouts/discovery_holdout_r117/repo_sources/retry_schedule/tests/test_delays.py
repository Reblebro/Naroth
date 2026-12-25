import unittest

from retry.delays import format_duration, retry_delays


class DelayTests(unittest.TestCase):
    def test_default_schedule(self):
        self.assertEqual(retry_delays(3), [5, 10, 20])

    def test_custom_schedule(self):
        self.assertEqual(retry_delays(2, base_seconds=2), [2, 4])

    def test_format_duration(self):
        self.assertEqual(format_duration(75), "1m 15s")


if __name__ == "__main__":
    unittest.main()
