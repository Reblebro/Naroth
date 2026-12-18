import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import self_dossier as sd
import self_plan as sp
import self_feedback as f
import topics

class FeedbackTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)/'project';self.root.mkdir();self.db=self.root.parent/'db.sqlite'
        for name in sd.MODULES+sp.TESTS+sp.HELPERS:(self.root/name).write_text('# stub\n')
        (self.root/'hardware.py').write_text('def budget(x):\n    return x+1\n')
        (self.root/'test_runtime.py').write_text('import hardware\ndef test_a():\n    assert hardware.budget(2)==3\n')
        self.k=sp.plan(self.db,sd.full_audit(self.db,self.root)['id'],'hardware.py')['knowledge']
        self.ticket=f.ticket(self.db,self.k,'budget');a=self.ticket['handoff']['target']
        self.reply=dict(kind='maintenance-review-notes-v1',ticket=self.ticket['fingerprint'],notes=[dict(file=a['file'],symbol=a['symbol'],excerpt_sha256=a['excerpt_sha256'],first_line=2,last_line=2,category='question',text='What is the valid input domain?')])
    def test_valid_readonly(self):
        before=self.db.read_bytes();r=f.check(self.db,self.ticket,self.reply)
        self.assertEqual(r['status'],'anchors_matched');self.assertFalse(r['claims_verified']);self.assertEqual(r['tests_executed'],0);self.assertEqual(before,self.db.read_bytes())
        two = copy.deepcopy(self.reply)
        two['notes'].append(dict(two['notes'][0], category='recommendation', text='Add a regression case.'))
        r2 = f.check(self.db, self.ticket, two)
        self.assertEqual(r2['status'], 'anchors_matched')
        self.assertEqual([(n['category'], n['text']) for n in r2['notes']],
                         [('question', 'What is the valid input domain?'),
                          ('recommendation', 'Add a regression case.')])
        self.assertEqual([n['file'] for n in r2['notes']], ['hardware.py', 'hardware.py'])
    def test_archive_idempotent(self):
        a=f.archive(self.db,self.ticket,self.reply);b=f.archive(self.db,self.ticket,self.reply)
        self.assertTrue(a['created']);self.assertFalse(b['created']);self.assertEqual(a['knowledge'],b['knowledge'])
        with topics.dbopen(self.db) as db:
            self.assertEqual(db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(a['knowledge'],)).fetchall(),[(a['notes'][0]['revision'],)])
    def test_historical(self):
        (self.root/'hardware.py').write_text('def budget(x):\n    return x+2\n')
        self.assertEqual(f.check(self.db,self.ticket,self.reply)['live_edits'],0)
    def test_changed_ticket_rehash(self):
        self.ticket['handoff']['target']['source']='made up';self.ticket['fingerprint']=f.fingerprint({k:v for k,v in self.ticket.items() if k!='fingerprint'});self.reply['ticket']=self.ticket['fingerprint']
        with self.assertRaises(ValueError):f.check(self.db,self.ticket,self.reply)
    def test_invalid_notes(self):
        for key,value in [('file','../hardware.py'),('symbol','unknown'),('excerpt_sha256','0'*64),('first_line',0),('last_line',99),('first_line',True),('category','approved'),('text',' '),('text','x'*2049),('text','\x00')]:
            with self.subTest(key=key,value=str(value)[:30]):
                r=copy.deepcopy(self.reply);r['notes'][0][key]=value
                with self.assertRaises(ValueError):f.check(self.db,self.ticket,r)
    def test_wrong_ticket(self):
        self.reply['ticket']='x'
        with self.assertRaises(ValueError):f.check(self.db,self.ticket,self.reply)
    def test_duplicate(self):
        self.reply['notes']*=2
        with self.assertRaises(ValueError):f.check(self.db,self.ticket,self.reply)
    def test_extra_fields(self):
        self.reply['execute']=True
        with self.assertRaises(ValueError):f.check(self.db,self.ticket,self.reply)
    def test_test_anchor(self):
        a=self.ticket['handoff']['test_excerpts'][0];n=self.reply['notes'][0];n.update({k:a[k] for k in ('file','symbol','excerpt_sha256','first_line','last_line')})
        self.assertEqual(f.check(self.db,self.ticket,self.reply)['notes'][0]['revision'],a['revision'])
    def test_corrupt_archive(self):
        a=self.ticket['handoff']['target']
        with topics.dbopen(self.db,True) as db:db.execute('UPDATE blobs SET body=? WHERE digest=?',('bad',a['file_sha256']))
        with self.assertRaises(ValueError):f.check(self.db,self.ticket,self.reply)
    def test_load_limits(self):
        p=self.root/'reply.json';p.write_text('{"a":1,"a":2}')
        with self.assertRaises(ValueError):f.load(p)
        p.write_text(' '* (f.MAX_JSON+1))
        with self.assertRaises(ValueError):f.load(p)
    def cli(self,*args):
        old=sys.argv;sys.argv=['self_feedback.py','--db',str(self.db),*map(str,args)]
        buf=io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):f.main()
        finally:sys.argv=old
        return json.loads(buf.getvalue())
    def test_main_ticket_check_and_archive(self):
        issued=self.cli('self-feedback-ticket',self.k,'budget')
        self.assertEqual(issued['kind'],'maintenance-review-ticket-v1')
        self.assertEqual(issued['handoff']['target']['symbol'],'budget')
        tf=self.root.parent/'ticket.json';tf.write_text(json.dumps(issued))
        a=issued['handoff']['target']
        reply=dict(kind='maintenance-review-notes-v1',ticket=issued['fingerprint'],notes=[dict(file=a['file'],symbol=a['symbol'],excerpt_sha256=a['excerpt_sha256'],first_line=2,last_line=2,category='question',text='What is the valid input domain?')])
        rf=self.root.parent/'reply.json';rf.write_text(json.dumps(reply))
        checked=self.cli('self-feedback-check',tf,rf)
        self.assertEqual(checked['status'],'anchors_matched')
        self.assertFalse(checked['claims_verified']);self.assertEqual(checked['tests_executed'],0)
        first=self.cli('self-feedback-archive',tf,rf)
        second=self.cli('self-feedback-archive',tf,rf)
        self.assertTrue(first['created']);self.assertFalse(second['created'])
        self.assertEqual(first['knowledge'],second['knowledge'])

    def test_ticket_and_check_shape_guards(self):
        for plan,symbol in [(0,'budget'),(True,'budget'),(self.k,''),(self.k,123)]:
            with self.assertRaisesRegex(ValueError, 'Invalid plan or symbol'):
                f.ticket(self.db, plan, symbol)
        with self.assertRaisesRegex(ValueError, 'Invalid review ticket'):
            f.check(self.db, [], self.reply)
        issued = dict(self.ticket)
        issued['handoff'] = {}
        with self.assertRaisesRegex(ValueError, 'Invalid ticket handoff'):
            f.check(self.db, issued, self.reply)
        bad = copy.deepcopy(self.reply)
        bad['notes'] = []
        with self.assertRaisesRegex(ValueError, 'Expected 1–32 notes'):
            f.check(self.db, self.ticket, bad)
        bad = copy.deepcopy(self.reply)
        bad['notes'][0].pop('category')
        with self.assertRaisesRegex(ValueError, 'Invalid note fields'):
            f.check(self.db, self.ticket, bad)
        bad = copy.deepcopy(self.reply)
        bad['notes'][0]['file'] = 1
        with self.assertRaisesRegex(ValueError, 'Expected text fields'):
            f.check(self.db, self.ticket, bad)
