import unittest

from tagging.limits import MAX_TAGS, normalize_tag, trim_tags


class LimitsTests(unittest.TestCase):
    def test_normalize_tag(self):
        self.assertEqual(normalize_tag("  Sale "), "sale")

    def test_trim_tags_short(self):
        self.assertEqual(trim_tags(["a", "b"]), ["a", "b"])

    def test_trim_tags_limit(self):
        tags = [f"tag{i}" for i in range(12)]
        self.assertEqual(trim_tags(tags), tags[:MAX_TAGS])


if __name__ == "__main__":
    unittest.main()
