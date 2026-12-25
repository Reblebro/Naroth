import unittest

from paging.pages import page_items


class PageTests(unittest.TestCase):
    def test_first_page_has_requested_size(self):
        self.assertEqual(page_items([1, 2, 3, 4], 2), [1, 2])

    def test_empty_items_stays_empty(self):
        self.assertEqual(page_items([], 3), [])

    def test_full_page_fits_when_size_matches(self):
        self.assertEqual(page_items([1, 2], 2), [1, 2])
