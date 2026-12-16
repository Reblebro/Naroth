import json
import tempfile
import unittest
from pathlib import Path
import activity_monitor as m


class ActivityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / 'state' / 'history.sqlite'

    def report(self, n):
        (self.root / 'anubis.json').write_text(json.dumps({
            'format': 'seth-report-bridge-v1', 'project': 'anubis',
            'diagnostics': {'matched_lines': n}}))

    def test_first_sample_and_no_change(self):
        self.report(17)
        m.collect(self.root, self.db, 1800)
        m.collect(self.root, self.db, 1860)
        row = m.history(self.db)[0]
        self.assertEqual(row[1], 2)
        self.assertEqual(json.loads(row[2]), {})
        self.assertEqual(json.loads(row[3])['anubis.json']['diagnostics'], 17)

    def test_changes_and_interval(self):
        self.report(17)
        m.collect(self.root, self.db, 1800)
        self.report(18)
        m.collect(self.root, self.db, 1860)
        m.collect(self.root, self.db, 3600)
        rows = m.history(self.db)
        self.assertEqual([r[0] for r in rows], [3600, 1800])
        self.assertEqual(json.loads(rows[1][2]), {'anubis.json': 1})
        self.assertEqual(json.loads(rows[0][2]), {})

    def test_gap_not_fabricated(self):
        m.collect(self.root, self.db, 1800)
        m.collect(self.root, self.db, 7200)
        self.assertEqual([r[0] for r in m.history(self.db)], [7200, 1800])

    def test_symlink(self):
        (self.root / 'private').write_text('secret')
        (self.root / 'anubis.json').symlink_to(self.root / 'private')
        self.assertEqual(m.snapshot(self.root)['anubis.json'], {'state': 'unavailable'})

    def test_summary_privacy(self):
        self.report(17)
        p = self.root / 'anubis.json'
        d = json.loads(p.read_text())
        d['raw'] = 'secret'
        p.write_text(json.dumps(d))
        snap = m.snapshot(self.root)
        entry = snap['anubis.json']
        self.assertEqual(entry['state'], 'present')
        self.assertEqual(entry['sha'], m.hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(entry['diagnostics'], 17)
        self.assertNotIn('secret', json.dumps(snap))

    def test_retention(self):
        m.collect(self.root, self.db, 1800)
        m.collect(self.root, self.db, 1800 * (m.KEEP + 1))
        self.assertEqual(len(m.history(self.db)), 1)

    def test_database_permissions_private(self):
        m.collect(self.root, self.db, 1800)
        self.assertEqual(self.db.parent.stat().st_mode & 0o077, 0)
        self.assertEqual(self.db.stat().st_mode & 0o077, 0)
        self.db.chmod(0o644)
        with self.assertRaises(ValueError):
            m.connect(self.db)
        link = self.root / 'state' / 'linked.sqlite'
        link.symlink_to(self.db)
        with self.assertRaises(ValueError):
            m.connect(link)


if __name__ == '__main__':
    unittest.main()
