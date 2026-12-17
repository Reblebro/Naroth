import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import self_review as sr
import topics, waypoints, wiki

LONG = 'def calc(x):\n' + ''.join(f'    if x == {i}:\n        return {i}\n' for i in range(9)) + '    return -1\n'

class SelfReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.root=self.base/'app';self.root.mkdir()
        self.db=self.base/'memory.sqlite';self.file=self.root/'native.py';self.file.write_text(LONG)
    def audit(self):return sr.audit(self.db,self.root)
    def test_exact_revision(self):
        a=self.audit();f=a['snapshot']['files']['native.py'];self.assertEqual(waypoints.revision(self.db,f['revision'])['body'],LONG)
        self.assertEqual(topics.read_knowledge(self.db,a['knowledge'])['evidence'],[f['revision']]);self.assertIn(f['revision'],topics.read_checkpoint(self.db,a['checkpoint'])['files']);self.assertTrue(topics.verify(self.db)['ok'])
    def test_reuse_no_duplicate_audit(self):
        a=self.audit();b=self.audit();self.assertEqual(a['id'],b['id']);self.assertEqual(b['status'],'unchanged');self.assertEqual(b['cache_hits'],1);self.assertEqual(b['cache_misses'],0);self.assertEqual(len(sr.history(self.db)),1)
    def test_content_shared_between_modules(self):
        (self.root/'balanced.py').write_text(LONG);r=self.audit();self.assertEqual(r['cache_hits'],1);self.assertEqual(r['cache_misses'],1);self.assertEqual(r['snapshot']['files']['native.py']['sha256'],r['snapshot']['files']['balanced.py']['sha256'])
    def test_change_and_revert(self):
        a=self.audit();self.file.write_text('def calc(x):\n    return x\n');b=self.audit();c=sr.compare(self.db,a['id'],b['id']);self.assertEqual(c['changed'][0]['path'],'native.py');self.assertEqual(c['changed'][0]['function_delta'],0);self.assertLess(c['changed'][0]['line_delta'],0);self.file.write_text(LONG);d=self.audit();self.assertEqual(d['cache_hits'],1);self.assertEqual(d['snapshot']['files']['native.py']['revision'],a['snapshot']['files']['native.py']['revision']);self.assertNotEqual(d['id'],a['id']);self.assertFalse(sr.compare(self.db,a['id'],d['id'])['changed'])
    def test_missing_and_invalid(self):
        a=self.audit();self.file.unlink();b=self.audit();self.assertEqual(sr.compare(self.db,a['id'],b['id'])['no_longer_available'],['native.py']);self.file.write_text('def bad(:');c=self.audit();self.assertTrue(c['snapshot']['files']['native.py']['analysis']['parse_error']);self.assertEqual(sr.compare(self.db,a['id'],c['id'])['changed'][0]['function_delta'],None)
    def test_compare_rejects_different_engine(self):
        a=self.audit()
        b=sr.audit(self.db,self.root,modules=('native.py',),engine='other-engine')
        with self.assertRaises(ValueError):
            sr.compare(self.db,a['id'],b['id'])
    def test_symlink_and_scope(self):
        (self.root/'other.py').write_text(LONG);(self.root/'hardware.py').symlink_to(self.file);a=self.audit();self.assertEqual(list(a['snapshot']['files']),['native.py']);self.assertIn('hardware.py',a['snapshot']['unavailable'])
    def test_fifo_nonblocking(self):
        os.mkfifo(self.root/'hardware.py');self.assertIn('hardware.py',self.audit()['snapshot']['unavailable'])
    def test_no_source_execution(self):
        marker=self.base/'BAD';self.file.write_text(f'from pathlib import Path\nPath({str(marker)!r}).touch()\n'+LONG);before=self.file.read_bytes();self.audit();self.assertFalse(marker.exists());self.assertEqual(before,self.file.read_bytes())
    def test_branch_counts_nested(self):
        report=sr.analyze('def outer(x):\n    if x: pass\n    def inner(y):\n        if y: pass\n');self.assertEqual([(f['name'],f['branch_nodes']) for f in report['functions']],[('outer',1),('outer.inner',1)])
    def test_audit_transaction_rolls_back(self):
        a=self.audit();self.file.write_text(LONG+'\n# change\n');with_exception=patch.object(topics,'checkpoint_in_transaction',side_effect=KeyboardInterrupt)
        with with_exception:
            with self.assertRaises(KeyboardInterrupt):self.audit()
        self.assertEqual(len(sr.history(self.db)),1);self.assertEqual(self.audit()['cache_misses'],1);self.assertTrue(topics.verify(self.db)['ok'])
    def test_review_evidence_and_dedup(self):
        a=self.audit();r=sr.record_review(self.db,a['id'],'native.py',1,'investigate','Measure representative workload');b=sr.record_review(self.db,a['id'],'native.py',1,'investigate','Measure representative workload');self.assertEqual(r['id'],b['id']);self.assertEqual(len(sr.reviews(self.db,a['id'])),1);self.assertTrue(sr.reviews(self.db,a['id'])[0]['evidence_in_latest_audit']);self.assertEqual(topics.read_knowledge(self.db,r['knowledge'])['evidence'],[r['revision']]);self.assertTrue(topics.verify(self.db)['ok']);self.assertIn('Computational review decision',wiki.render(self.db,'topic',{'name':[sr.TOPIC]},'/token'))
    def test_review_staleness_and_history(self):
        a=self.audit();sr.record_review(self.db,a['id'],'native.py',1,'investigate','First');sr.record_review(self.db,a['id'],'native.py',1,'defer','Second');self.file.write_text(LONG+'\n# change\n');self.audit();r=sr.reviews(self.db,a['id']);self.assertEqual([x['decision'] for x in r],['investigate','defer']);self.assertFalse(r[0]['evidence_in_latest_audit']);self.assertFalse(r[1]['evidence_in_latest_audit'])
    def test_invalid_reviews(self):
        a=self.audit()
        for args in [('native.py',1,'deploy','x'),('native.py',2,'closed','x'),('other.py',1,'closed','x'),('native.py',1,'closed','')]:
            with self.assertRaises(ValueError):sr.record_review(self.db,a['id'],*args)
        self.assertFalse(sr.reviews(self.db,a['id']))
    def test_unsafe_db_location(self):
        with self.assertRaises(ValueError):sr.audit(self.root/'inside.db',self.root)
    def test_old_topic_compatible(self):
        topics.create(self.db,'!Scale');cp=topics.checkpoint(self.db,'!Scale','Before','Continue');self.audit();self.assertEqual(topics.read_checkpoint(self.db,cp)['topic'],'!Scale');self.assertTrue(topics.verify(self.db)['ok'])

    def test_main_self_audit_and_history_cli(self):
        stdout=io.StringIO()
        with patch.object(sys,'argv',['self_review.py','--db',str(self.db),'self-audit']),redirect_stdout(stdout):
            sr.main()
        result=json.loads(stdout.getvalue())
        self.assertEqual(result['status'],'recorded')
        self.assertEqual(result['root'],str(sr.ROOT.resolve()))
        self.assertEqual(set(result['snapshot']['files']),set(sr.MODULES))
        self.assertEqual(result['snapshot']['unavailable'],{})
        self.assertEqual(result['cache_hits'],0)
        self.assertEqual(result['cache_misses'],len(sr.MODULES))
        self.assertTrue(topics.verify(self.db)['ok'])
        stdout=io.StringIO()
        with patch.object(sys,'argv',['self_review.py','--db',str(self.db),'self-history']),redirect_stdout(stdout):
            sr.main()
        history=json.loads(stdout.getvalue())
        self.assertEqual([row['id'] for row in history],[result['id']])
if __name__=='__main__':unittest.main()
