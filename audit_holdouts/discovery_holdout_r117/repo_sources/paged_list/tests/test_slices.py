import unittest

from paging.slices import page_count, page_slice


class SliceTests(unittest.TestCase):
    def test_page_count(self):
        self.assertEqual(page_count(7, 3), 3)

    def test_page_slice(self):
        self.assertEqual(page_slice(["red", "green", "blue"], 1, 2), ["red", "green"])

    def test_empty_page(self):
        self.assertEqual(page_slice([], 1, 3), [])


if __name__ == "__main__":
    unittest.main()
