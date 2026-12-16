import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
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

    def test_main_collect_records_snapshot(self):
        self.report(17)
        with patch.object(sys,'argv',['activity_monitor.py','collect','--folder',str(self.root),'--db',str(self.db)]),redirect_stdout(io.StringIO()):
            m.main()
        rows=m.history(self.db)
        self.assertEqual(len(rows),1)
        self.assertEqual(json.loads(rows[0][3])['anubis.json']['diagnostics'],17)
    def test_describe_uses_snapshot_only(self):
        p = self.root / 'anubis.json'
        p.write_text(json.dumps({'format': 'seth-report-bridge-v1', 'project': 'anubis',
                                 'raw': 'secret', 'diagnostics': {'matched_lines': 17}}))
        m.collect(self.root, self.db, 1800)
        text = m.describe(m.history(self.db)[0])
        self.assertIn('Observed samples: 1', text)
        self.assertIn('anubis: present | 17 diagnostic lines', text)
        self.assertIn('Report evidence only. Not a measure of work time or completed upgrades.', text)
        self.assertNotIn('secret', text)
    def test_older_sample_does_not_overwrite(self):
        self.report(17)
        m.collect(self.root, self.db, 1860)
        m.collect(self.root, self.db, 1800)
        row = m.history(self.db)[0]
        self.assertEqual(row[1], 1)
        self.assertEqual(row[4], 1860)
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
        self.assertNotIn('secret', json.dumps(m.snapshot(self.root)))

    def test_retention(self):
        m.collect(self.root, self.db, 1800)
        m.collect(self.root, self.db, 1800 * (m.KEEP + 1))
        self.assertEqual(len(m.history(self.db)), 1)


if __name__ == '__main__':
    unittest.main()
