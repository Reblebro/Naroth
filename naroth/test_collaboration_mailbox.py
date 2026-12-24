import base64
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import collaboration_mailbox as m


class MailboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dest = Path(self.tmp.name)

    def request(self, *requests):
        return json.dumps({'format': 'seth-inbox-v1', 'requests': requests}).encode()

    def test_canonical_repository(self):
        self.assertEqual(m.ENDPOINT, 'repos/Reblebro/Naroth/contents/collaboration/inbox-v51.json?ref=main')
        content = self.request({'id': 'one', 'action': 'ping'})
        response = json.dumps({'encoding': 'base64', 'type': 'file',
                               'content': base64.b64encode(content).decode()}).encode()
        with patch.object(m.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, stdout=response)) as run:
            self.assertEqual(m.fetch(), content)
        self.assertIn(m.ENDPOINT, run.call_args.args[0])

    def test_ping(self):
        r = m.respond(self.request({'id': 'first', 'action': 'ping'}), self.dest)
        self.assertEqual(r['replies'][0]['status'], 'ok')

    def test_report_status(self):
        (self.dest / 'scale.json').write_bytes(b'{}')
        r = m.respond(self.request({'id': 'one', 'action': 'report_status', 'report': 'scale'}), self.dest)
        self.assertEqual(r['replies'][0]['bytes'], 2)
        self.assertEqual(r['replies'][0]['sha256'], m.hashlib.sha256(b'{}').hexdigest())

    def test_missing(self):
        r = m.respond(self.request({'id': 'one', 'action': 'report_status', 'report': 'scale'}), self.dest)
        self.assertEqual(r['replies'][0]['status'], 'missing')

    def test_symlink(self):
        (self.dest / 'secret').write_text('private')
        (self.dest / 'scale.json').symlink_to(self.dest / 'secret')
        r = m.respond(self.request({'id': 'one', 'action': 'report_status', 'report': 'scale'}), self.dest)
        self.assertEqual(r['replies'][0]['status'], 'unavailable')
        self.assertNotIn('sha256', r['replies'][0])

    def test_reject(self):
        for r in [{'id': 'one', 'action': 'shell'}, {'id': 'one', 'action': 'report_status', 'report': '../secret'}, {'id': 'one', 'action': 'ping', 'command': 'anything'}, {'id': '../x', 'action': 'ping'}]:
            with self.subTest(r=r), self.assertRaises(ValueError):
                m.respond(self.request(r), self.dest)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            m.respond(self.request(*[{'id': 'one', 'action': 'ping'}] * 2), self.dest)
        with self.assertRaises(ValueError):
            m.parse(b'{"a":1,"a":2}')

    def test_bounds(self):
        with self.assertRaises(ValueError):
            m.parse(b' ' * (m.LIMIT + 1))
        with self.assertRaises(ValueError):
            m.respond(self.request(), self.dest)

    def test_repeat(self):
        r = m.respond(self.request({'id': 'one', 'action': 'ping'}), self.dest)
        self.assertTrue(m.publish(self.dest, r))
        self.assertFalse(m.publish(self.dest, r))
        self.assertEqual(json.loads((self.dest / 'mailbox-receipt.json').read_bytes()), r)


if __name__ == '__main__':
    unittest.main()
