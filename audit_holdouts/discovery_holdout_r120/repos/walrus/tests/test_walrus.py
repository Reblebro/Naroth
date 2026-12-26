import unittest
from find.first import first_positive

class TestFirst(unittest.TestCase):
    def test_first_positive(self):
        self.assertEqual(first_positive([-1, 0, 2]), 2)

if __name__ == "__main__":
    unittest.main()
