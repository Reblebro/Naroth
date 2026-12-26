import unittest
from geom.area import area

class TestArea(unittest.TestCase):
    def test_area(self):
        self.assertEqual(area({"width": 6, "height": 4}), 24)


if __name__ == "__main__":
    unittest.main()
