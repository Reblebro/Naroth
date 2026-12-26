import unittest

from labels.items import item_code, item_label


class ItemTests(unittest.TestCase):
    def test_two_labels(self):
        self.assertEqual(
            [item_label(3, "item"), item_label(1, "item")],
            ["3 items", "1 item"],
        )

    def test_item_code(self):
        self.assertEqual(item_code("widget"), "WID")

    def test_single_label_shape(self):
        self.assertEqual(item_label(1, "item").split()[0], "1")


if __name__ == "__main__":
    unittest.main()
