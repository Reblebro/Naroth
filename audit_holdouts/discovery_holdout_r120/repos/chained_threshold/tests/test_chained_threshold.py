import unittest
from ranges.range import in_range

class TestRange(unittest.TestCase):
    def test_in_range(self):
        self.assertTrue(in_range(5, 5, 5))
        self.assertFalse(in_range(4, 5, 10))
        self.assertFalse(in_range(11, 5, 10))

if __name__ == "__main__":
    unittest.main()
