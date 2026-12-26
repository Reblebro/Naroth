import unittest
from filters.pos import positives

class TestPos(unittest.TestCase):
    def test_positives(self):
        self.assertEqual(positives([-1, 0, 1, 2]), [1, 2])

if __name__ == "__main__":
    unittest.main()
