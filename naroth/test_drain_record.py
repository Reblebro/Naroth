import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


def _load_support():
    path = Path(__file__).resolve().parent.parent / "drain-record" / "rebuild_support.py"
    spec = importlib.util.spec_from_file_location("rebuild_support", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RebuildSupportTests(unittest.TestCase):
    def setUp(self):
        self.support = _load_support()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_stage_slices_partition_entries_once_and_are_balanced(self):
        entries = [{"id": f"entry-{i:02d}", "value": i} for i in range(17)]
        seen = []
        for index in range(1, 5):
            part = self.support.stage_slice(entries, index, 4)
            self.assertIn(len(part), (4, 5))
            seen.extend(item["id"] for item in part)
        self.assertEqual(sorted(seen), sorted(item["id"] for item in entries))
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(self.support.stage_slice(entries, 2, 4),
                         self.support.stage_slice(list(reversed(entries)), 2, 4))

    def test_slice_queue_preserves_seen_and_rejects_invalid_stage(self):
        path = self.root / "work-queue.json"
        queue = {"format": "seth-work-queue-v1", "updated_at": 1,
                 "discovery_seen": ["a", "b", "c"],
                 "entries": [{"id": "c"}, {"id": "a"}, {"id": "b"}]}
        path.write_text(json.dumps(queue), encoding="utf-8")
        ids = self.support.slice_queue(path, 2, 2)
        updated = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(ids, ["b"])
        self.assertEqual([entry["id"] for entry in updated["entries"]], ["b"])
        self.assertEqual(updated["discovery_seen"], ["a", "b", "c"])
        self.assertEqual(updated["format"], "seth-work-queue-v1")
        before = path.read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            self.support.slice_queue(path, 3, 2)
        with self.assertRaises(ValueError):
            self.support.slice_queue(path, 0, 2)
        with self.assertRaises(ValueError):
            self.support.slice_queue(path, 1, 0)
        self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_queue_count_and_missing_or_symlink_refused(self):
        path = self.root / "work-queue.json"
        path.write_text(json.dumps({"entries": [{"id": "a"}, {"id": "b"}]}), encoding="utf-8")
        self.assertEqual(self.support.queue_count(path), 2)
        link = self.root / "link.json"
        link.symlink_to(path)
        with self.assertRaises(ValueError):
            self.support.queue_count(link)
        with self.assertRaises(ValueError):
            self.support.slice_queue(self.root / "missing.json", 1, 1)


if __name__ == "__main__":
    unittest.main()
