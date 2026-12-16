import unittest
import json
import tempfile
from pathlib import Path
from project_review import assess
from unittest.mock import patch
import activity_monitor as activity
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
    def test_receipt_journal_collects_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); folder=base/'mailbox'; folder.mkdir(); db=base/'state'/'room.sqlite'
            conn=room.connect(db); self.assertEqual(conn.execute('SELECT COUNT(*) FROM room').fetchone()[0],0); conn.close()
            raw1=json.dumps({'format':'seth-inbox-v1','requests':[{'id':'one','action':'ping'}]}).encode()
            mailbox.publish(folder,mailbox.respond(raw1,folder))
            self.assertEqual(room.collect(folder,db,now=1800),'Receipt readable; unchanged receipts do not establish live connectivity')
            self.assertEqual(room.collect(folder,db,now=1860),'Receipt readable; unchanged receipts do not establish live connectivity')
            rows=room.history(db); self.assertEqual(len(rows),1); self.assertEqual(rows[0]['observed'],1800); self.assertEqual(rows[0]['messages'],[['Seth mailbox','Handshake: ok']])
            raw2=json.dumps({'format':'seth-inbox-v1','requests':[{'id':'two','action':'note','text':'hello'}]}).encode()
            mailbox.publish(folder,mailbox.respond(raw2,folder))
            room.collect(folder,db,now=3600)
            rows=room.history(db); self.assertEqual(len(rows),2); self.assertEqual(rows[0]['observed'],3600); self.assertEqual(rows[0]['messages'][0],['GitHub inbox note','hello']); self.assertEqual(rows[1]['observed'],1800)
    def test_collect_does_not_create_state_for_missing_or_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); folder=base/'empty'; folder.mkdir(); db=base/'state'/'room.sqlite'
            self.assertEqual(room.collect(folder,db),'Waiting for a receipt')
            self.assertFalse(db.exists())
            (folder/'mailbox-receipt.json').write_text('not json')
            self.assertEqual(room.collect(folder,db),'Receipt unavailable or invalid')
            self.assertFalse(db.exists())
    def test_receipt_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); real=base/'real'; real.mkdir(); folder=base/'folder'; folder.mkdir()
            raw=json.dumps({'format':'seth-inbox-v1','requests':[{'id':'one','action':'ping'}]}).encode()
            receipt=mailbox.respond(raw, real); mailbox.publish(real, receipt)
            (folder/'mailbox-receipt.json').symlink_to(real/'mailbox-receipt.json')
            with self.assertRaises(OSError):
                room.load_receipt(folder)
    def test_activity_rows_reads_local_history_without_creating(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)/'home';home.mkdir()
            state=home/'.local/state/seth-activity';state.mkdir(parents=True)
            db=state/'history.sqlite';folder=Path(tmp)/'reports';folder.mkdir()
            with patch.dict('os.environ',{'HOME':str(home)}):
                self.assertEqual(room.activity_rows(),[])
                self.assertFalse(db.exists())
                activity.collect(folder,db,1800)
                rows=room.activity_rows()
                self.assertEqual(len(rows),1)
                self.assertIn('Report evidence only.',rows[0])
    def test_html_and_pause(self):
        rows = [{'observed': 1, 'messages': [['Seth / diagnostic review', '<script>bad</script>']]}]*2
        out = room.render(rows,'ok',live=False).decode()
        self.assertNotIn('<script>',out)
        self.assertNotIn('http-equiv="refresh"',out)
        self.assertIn('Earlier exchange',out)
        self.assertIn('http-equiv="refresh"', room.render(rows,'ok').decode())

if __name__ == '__main__': unittest.main()
