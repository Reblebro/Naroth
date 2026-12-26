import unittest
from ranges2.between import between

class TestBetween(unittest.TestCase):
    def test_between(self):
        self.assertTrue(between(5, 5, 5))
        self.assertFalse(between(4, 5, 10))

if __name__ == "__main__":
    unittest.main()
