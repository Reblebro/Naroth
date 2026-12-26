import unittest
from seq.count import countdown

class TestCount(unittest.TestCase):
    def test_countdown(self):
        self.assertEqual(countdown(4), [4, 3, 2, 1])
        self.assertEqual(countdown(0), [])

if __name__ == "__main__":
    unittest.main()
