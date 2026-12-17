import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import self_dossier as sd
import self_review as sr
import topics
import atlas

LONG='def compute(x):\n'+''.join(f'    if x == {i}: return {i}\n' for i in range(9))+'    return -1\n'

class DossierTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name)
        self.root=self.base/'app';self.root.mkdir();self.db=self.base/'memory.sqlite'
        self.write('native.py',LONG)
    def write(self,name,text): (self.root/name).write_text(text)
    def audit(self): return sd.full_audit(self.db,self.root)
    def test_scope_legacy_compatible(self):
        self.write('synthesis.py','def f(): return 1\n')
        a=sr.audit(self.db,self.root);b=self.audit();self.assertNotEqual(a['engine'],b['engine']);self.assertEqual(b['cache_hits'],1)
        self.assertEqual(set(b['snapshot']['files']),{'native.py','synthesis.py'});self.assertEqual(sr.audit(self.db,self.root)['id'],a['id'])
    def test_all_categories_covered(self):
        for n in sd.MODULES:self.write(n,'def f(): return 1\n')
        a=self.audit();d=sd.dossier(self.db,a['id']);self.assertEqual(sum(c['archived_modules'] for c in d['categories']),len(sd.MODULES));self.assertEqual(sum(c['functions'] for c in d['categories']),len(sd.MODULES));self.assertEqual(len(d['categories']),5)
    def test_idempotent(self):
        a=self.audit();b=self.audit();self.assertEqual(a['id'],b['id']);self.assertEqual(b['cache_hits'],1);self.assertEqual(b['status'],'unchanged')
    def test_dependency_static(self):
        self.write('synthesis.py','import native as n\nfrom native import compute\nimport sys\nfrom . import native\n');a=self.audit();d=sd.dossier(self.db,a['id']);self.assertEqual(d['dependencies'],[{'source':'synthesis.py','target':'native.py','target_in_snapshot':True}]);self.assertEqual(d['review_hints'][0]['direct_importers'],1)
    def test_missing_dependency(self):
        self.write('native.py','import hardware\n');a=self.audit();self.assertFalse(sd.dossier(self.db,a['id'])['dependencies'][0]['target_in_snapshot'])
    def test_no_execution(self):
        marker=self.base/'marker';self.write('synthesis.py',f'from pathlib import Path\nPath({str(marker)!r}).touch()\n');a=self.audit();sd.dossier(self.db,a['id']);self.assertFalse(marker.exists())
    def test_historical_snapshot_and_review(self):
        a=self.audit();sr.record_review(self.db,a['id'],'native.py',1,'defer','Needs workload data');self.write('native.py',LONG+'\n# comment\n');b=self.audit()
        self.assertEqual(sd.dossier(self.db,a['id'])['review_hints'][0]['review_status'],'defer');self.assertEqual(sd.dossier(self.db,b['id'])['review_hints'][0]['review_status'],'unreviewed')
    def test_legacy_review_reused(self):
        a=sr.audit(self.db,self.root);sr.record_review(self.db,a['id'],'native.py',1,'investigate','Measure first');b=self.audit();self.assertEqual(sd.dossier(self.db,b['id'])['review_hints'][0]['review_status'],'investigate')
    def test_different_root_review_isolated(self):
        a=self.audit();sr.record_review(self.db,a['id'],'native.py',1,'closed','Reviewed');root=self.base/'other';root.mkdir();(root/'native.py').write_text(LONG);b=sd.full_audit(self.db,root);self.assertEqual(sd.dossier(self.db,b['id'])['review_hints'][0]['review_status'],'unreviewed')
    def test_comment_delta(self):
        a=self.audit();self.write('native.py','# comment\n'+LONG);b=self.audit();d=sd.delta(self.db,a['id'],b['id']);self.assertEqual(d['modules'][0]['status'],'same_module_ast');self.assertEqual(d['modules'][0]['functions'][0]['status'],'unchanged_ast')
    def test_changed_functions(self):
        self.write('native.py','def a(): return 1\ndef b(): return 2\ndef c(): return 3\n');a=self.audit();self.write('native.py','def a(): return 2\ndef b(): return 2\ndef d(): return 4\n');b=self.audit();d=sd.delta(self.db,a['id'],b['id']);self.assertEqual({f['function']:f['status'] for f in d['modules'][0]['functions']},{'a':'changed_ast','b':'unchanged_ast','c':'removed','d':'added'})
    def test_ambiguous(self):
        self.write('native.py','def a(): return 1\ndef a(): return 2\n');a=self.audit();self.write('native.py','def a(): return 3\n');b=self.audit();self.assertEqual(sd.delta(self.db,a['id'],b['id'])['modules'][0]['functions'][0]['status'],'ambiguous_name')
    def test_invalid_source(self):
        a=self.audit();self.write('native.py','def bad(:');b=self.audit();self.assertEqual(sd.delta(self.db,a['id'],b['id'])['modules'][0]['status'],'uncomparable_parse_error');self.assertFalse(sd.dossier(self.db,b['id'])['modules'][0]['parse_ok'])
    def test_removed_and_new_modules(self):
        a=self.audit();(self.root/'native.py').unlink();self.write('hardware.py','def f(): return 2\n');b=self.audit();d=sd.delta(self.db,a['id'],b['id']);self.assertEqual(d['only_before'],['native.py']);self.assertEqual(d['only_after'],['hardware.py'])
    def test_read_only_reports(self):
        a=self.audit();before=self.db.read_bytes();sd.dossier(self.db,a['id']);sd.delta(self.db,a['id'],a['id']);self.assertEqual(before,self.db.read_bytes())
    def test_corrupted_archive_rejected(self):
        a=self.audit();digest=a['snapshot']['files']['native.py']['sha256']
        with topics.dbopen(self.db,True) as db:db.execute('UPDATE blobs SET body=? WHERE digest=?',('def wrong(): pass',digest))
        with self.assertRaises(ValueError):sd.dossier(self.db,a['id'])
    def test_audit_integrity_and_atlas(self):
        a=self.audit();self.assertTrue(topics.verify(self.db)['ok']);r=atlas.topic_report(self.db,sr.TOPIC);self.assertEqual(r['self_audits'][0]['id'],a['id'])
    def test_invalid_scope(self):
        for names in [(),('../native.py',),('native.py','native.py'),('native.py','a.txt')]:
            with self.assertRaises(ValueError):sr.audit(self.db,self.root,modules=names,engine='test')
    def test_static_delta_import_changes(self):
        a=self.audit();self.write('native.py','import hardware\n'+LONG);b=self.audit();d=sd.delta(self.db,a['id'],b['id']);self.assertEqual(d['modules'][0]['imports_added'],['hardware.py'])

    def cli(self,*args):
        old=sys.argv;sys.argv=['self_dossier.py',*map(str,args)]
        buf=io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):sd.main()
        finally:sys.argv=old
        return json.loads(buf.getvalue())
    def test_main_audit_dossier_and_delta(self):
        a=self.cli('--db',self.db,'self-audit-full')
        self.assertEqual(Path(a['root']),sr.ROOT.resolve())
        d=self.cli('--db',self.db,'self-dossier',a['id'])
        self.assertEqual(len(d['categories']),5)
        self.assertEqual(sum(c['archived_modules'] for c in d['categories']),len(sd.MODULES))
        z=self.cli('--db',self.db,'self-delta',a['id'],a['id'])
        self.assertTrue(z['modules'])
        self.assertTrue(all(m['status']=='identical_source' for m in z['modules']))

if __name__=='__main__':unittest.main()
