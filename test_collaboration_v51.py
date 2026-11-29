import json
import tempfile
import unittest
from pathlib import Path
import collaboration_mailbox as m


class Protocol51Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def request(self, action, **fields):
        return json.dumps({'format': 'seth-inbox-v1', 'requests': [
            {'id': 'v51-test', 'action': action, **fields}]}).encode()

    def test_note(self):
        r = m.respond(self.request('note', text='Review the latest report.'), self.root)
        self.assertEqual(r['replies'][0]['status'], 'received_not_interpreted')

    def test_note_bounds(self):
        with self.assertRaises(ValueError):
            m.respond(self.request('note', text='x' * 1001), self.root)

    def test_summary_allowlist(self):
        report = {'format': 'seth-report-bridge-v1', 'project': 'anubis',
                  'diagnostics': {'lines': 12, 'matched_lines': 3, 'raw': 'private',
                                  'kinds': {'error': 3, 'secret': 5}}}
        (self.root / 'anubis.json').write_text(json.dumps(report))
        r = m.respond(self.request('report_summary', report='anubis'), self.root)
        self.assertEqual(r['replies'][0]['summary'],
                         {'lines': 12, 'matched_lines': 3, 'kinds': {'error': 3}})

    def test_wrong_project(self):
        (self.root / 'scale.json').write_text('{"format":"seth-report-bridge-v1","project":"anubis"}')
        r = m.respond(self.request('report_summary', report='scale'), self.root)
        self.assertEqual(r['replies'][0]['status'], 'unavailable')
        self.assertNotIn('summary', r['replies'][0])

    def test_summary_missing(self):
        r = m.respond(self.request('report_summary', report='scale-build'), self.root)
        self.assertEqual(r['replies'][0]['status'], 'missing')

    def test_build_summary(self):
        d = {'format': 'seth-build-report-v1', 'project': 'scale-build',
             'reported_exit_code': 1, 'repository': {'head': 'a'*40},
             'diagnostics': {'recognized_lines': 3, 'kinds': {'error': 3}, 'events': []}}
        self.assertEqual(m.report_summary(json.dumps(d).encode(), 'scale-build'),
                         {'head': 'a'*40, 'recognized_lines': 3, 'kinds': {'error': 3},
                          'reported_exit_code': 1})


if __name__ == '__main__':
    unittest.main()
