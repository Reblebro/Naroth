import unittest
from orders2.cost import line_cost

class TestCost(unittest.TestCase):
    def test_line_cost(self):
        self.assertEqual(line_cost({"price": 5, "quantity": 3}), 15)


if __name__ == "__main__":
    unittest.main()
