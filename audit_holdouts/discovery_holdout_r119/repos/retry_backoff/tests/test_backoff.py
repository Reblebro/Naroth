import unittest
from retry2.backoff import backoff_seconds

class TestBackoff(unittest.TestCase):
    def test_backoff_seconds(self):
        self.assertEqual(backoff_seconds(2), 16)


if __name__ == "__main__":
    unittest.main()
