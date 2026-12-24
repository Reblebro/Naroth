import unittest
import json
import tempfile
from pathlib import Path
from project_review import assess
import collaboration_mailbox as mailbox
import collaboration_room as room

class ReviewTests(unittest.TestCase):
    def test_fault(self):
        r = assess('anubis', 'ok', {'low_address_faults': 1, 'native_frame_count': 0, 'kinds': {'missing_dependency': 3, 'unimplemented': 8, 'exception': 1}})
        self.assertEqual(r['priority'], 'investigate')
        self.assertIn('do not establish causation', r['finding'])
        self.assertIn('No native stack frames', r['evidence'])
    def test_no_fault(self):
        self.assertEqual(assess('anubis', 'ok', {})['priority'], 'unverified')
    def test_missing(self):
        self.assertEqual(assess('scale-build', 'missing')['priority'], 'blocked')
    def test_revision_mismatch(self):
        r = assess('scale-build', 'ok', {'reported_exit_code': 0, 'head': 'a'*40}, 'b'*40)
        self.assertIn('differ', r['evidence'])
        self.assertEqual(r['priority'], 'unverified')
    def test_build_failure(self):
        self.assertEqual(assess('scale-build', 'ok', {'reported_exit_code': 1})['priority'], 'investigate')
    def test_receipt_and_room(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            raw = json.dumps({'format':'seth-inbox-v1','requests':[{'id':'review','action':'report_summary','report':'scale-build'}]}).encode()
            receipt = mailbox.respond(raw, folder)
            self.assertEqual(receipt['replies'][0]['assessment']['priority'], 'blocked')
            mailbox.publish(folder, receipt)
            _, messages = room.load_receipt(folder)
            self.assertTrue(any('Evidence needed:' in b for a,b in messages))
    def test_room_database_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'state'
            db = folder / 'history.sqlite'
            room.connect(db).close()
            self.assertEqual(folder.stat().st_mode & 0o077, 0)
            self.assertEqual(db.stat().st_mode & 0o077, 0)
            db.chmod(0o644)
            with self.assertRaises(ValueError):
                room.connect(db)
            link = folder / 'link.sqlite'
            link.symlink_to(db)
            with self.assertRaises(ValueError):
                room.connect(link)
    def test_html_and_pause(self):
        rows = [{'observed': 1, 'messages': [['Seth / diagnostic review', '<script>bad</script>']]}]*2
        out = room.render(rows,'ok',live=False).decode()
        self.assertNotIn('<script>',out)
        self.assertNotIn('http-equiv="refresh"',out)
        self.assertIn('Earlier exchange',out)
        self.assertIn('http-equiv="refresh"', room.render(rows,'ok').decode())

if __name__ == '__main__': unittest.main()
