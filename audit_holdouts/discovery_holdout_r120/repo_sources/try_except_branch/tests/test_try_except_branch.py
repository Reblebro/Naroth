import unittest
from safe.parse import read_number

class TestParse(unittest.TestCase):
    def test_read_number(self):
        self.assertEqual(read_number("42"), 42)
        self.assertEqual(read_number("x"), -1)

if __name__ == "__main__":
    unittest.main()
