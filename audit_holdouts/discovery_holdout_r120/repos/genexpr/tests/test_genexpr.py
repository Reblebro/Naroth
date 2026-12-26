import unittest
from lens.total import total_length

class TestTotal(unittest.TestCase):
    def test_total_length(self):
        self.assertEqual(total_length(["ab", "c"]), 3)

if __name__ == "__main__":
    unittest.main()
