import unittest

from queuekit.ordering import count_high_priority, sort_tasks


class OrderingTests(unittest.TestCase):
    def test_sort_tasks(self):
        tasks = [
            {"name": "backup", "priority": 2},
            {"name": "alert", "priority": 3},
            {"name": "cleanup", "priority": 2},
        ]
        self.assertEqual(
            [item["name"] for item in sort_tasks(tasks)],
            ["alert", "backup", "cleanup"],
        )

    def test_sort_empty(self):
        self.assertEqual(sort_tasks([]), [])

    def test_count_high_priority(self):
        tasks = [
            {"name": "backup", "priority": 6},
            {"name": "cleanup", "priority": 4},
            {"name": "alert", "priority": 5},
        ]
        self.assertEqual(count_high_priority(tasks), 2)


if __name__ == "__main__":
    unittest.main()
