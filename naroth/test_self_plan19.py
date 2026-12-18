import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import self_plan as sp
import self_dossier as sd
import self_review as sr
import atlas
import topics

class MaintenancePlanTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base=Path(temp.name); self.root=self.base/'app'; self.root.mkdir();self.db=self.base/'db.sqlite'
        for name in sd.MODULES+sp.TESTS+sp.HELPERS:
            self.write(name,'# stub\n')
        self.write('native.py','import hardware\n')
        self.write('hardware.py','def budget(x):\n    return x * 2\n')
        self.write('runtime_profile.py','import native\n')
        self.write('test_runtime.py','import runtime_profile\n')
        self.write('test_hardware_refactor.py','import hardware\n')
        self.write('test_synthesis17.py','from compare17 import sample\n')
        self.write('compare17.py','import native\n')
    def write(self,n,b): (self.root/n).write_text(b)
    def audit(self): return sd.full_audit(self.db,self.root)['id']
    def plan(self,target='hardware.py'): return sp.plan(self.db,self.audit(),target)
    def test_transitive_paths(self):
        p=self.plan(); rows={r['test']:r for r in p['selected_tests']}
        self.assertEqual(rows['test_runtime.py']['path'],['test_runtime.py','runtime_profile.py','native.py','hardware.py'])
        self.assertEqual(rows['test_hardware_refactor.py']['relation'],'direct')
        self.assertEqual(rows['test_synthesis17.py']['path'],['test_synthesis17.py','compare17.py','native.py','hardware.py'])
        self.assertEqual(len(rows),3)
        self.assertEqual(p['scope'], 'Static import-based test selection is a review aid, not coverage measurement or proof of correctness. Dynamic imports, subprocesses, data files and external dependencies are not fully represented. Full regression review is required; no tests executed or source modified by this tool.')
    def test_cycle_shortest_paths(self):
        graph={'a':['b'],'b':['a','c'],'c':['a'],'d':['b','a'],'e':[]}
        self.assertEqual(sp.impact(graph,'a'),{'a':['a'],'b':['b','a'],'c':['c','a'],'d':['d','a']})
    def test_ambiguous_or_external_import_ignored(self):
        self.assertEqual(sp.imports('import native as n, external\nfrom . import hardware\nfrom hardware import f',{'native.py','hardware.py'}),['hardware.py','native.py'])
    def test_stale_source_audit_rejected(self):
        a=self.audit();self.write('hardware.py','x=1\n')
        with self.assertRaisesRegex(ValueError,'Source changed'):sp.plan(self.db,a,'hardware.py')
    def test_live_check_detects_same_size_edit(self):
        p=self.plan();self.write('hardware.py','def budget(x):\n    return x * 3\n')
        self.assertEqual(sp.check(self.db,p['knowledge'])['changed'],['hardware.py'])
        self.assertEqual(sp.check(self.db,p['knowledge'])['status'],'stale')
    def test_test_change_invalidates_plan(self):
        p=self.plan();self.write('test_runtime.py','import hardware\n')
        self.assertEqual(sp.check(self.db,p['knowledge'])['changed'],['test_runtime.py'])
    def test_missing_and_appeared(self):
        (self.root/'test_runtime.py').unlink();p=self.plan();self.assertIn('test_runtime.py',p['unavailable'])
        self.assertEqual(sp.check(self.db,p['knowledge'])['status'],'incomplete_scope')
        self.write('test_runtime.py','import hardware\n');self.assertEqual(sp.check(self.db,p['knowledge'])['appeared'],['test_runtime.py'])
        (self.root/'test_hardware_refactor.py').unlink();self.assertIn('test_hardware_refactor.py',sp.check(self.db,p['knowledge'])['missing'])
    def test_stable_reuse_no_new_checkpoint(self):
        p=self.plan();before=topics.show(self.db,sr.TOPIC);q=self.plan();after=topics.show(self.db,sr.TOPIC)
        self.assertEqual(p['knowledge'],q['knowledge']);self.assertEqual(q['status'],'reused');self.assertEqual(before,after)
    def test_no_source_execution(self):
        marker=self.base/'marker';self.write('test_runtime.py',f'import hardware\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n')
        p=self.plan();sp.check(self.db,p['knowledge']);self.assertFalse(marker.exists());self.assertEqual(p['tests_executed'],0)
    def test_archived_links_integrity(self):
        p=self.plan();record=topics.read_knowledge(self.db,p['knowledge']);self.assertEqual(set(record['evidence']),{x['revision'] for x in p['evidence'].values()});self.assertTrue(topics.verify(self.db)['ok'])
        a=atlas.topic_report(self.db,sr.TOPIC);self.assertIn(p['knowledge'],[k['id'] for k in a['knowledge']])
    def test_check_read_only(self):
        p=self.plan();before=self.db.read_bytes();self.assertEqual(sp.check(self.db,p['knowledge'])['status'],'matches_observed_files');self.assertEqual(before,self.db.read_bytes())
    def test_corruption_detected(self):
        p=self.plan();sha=p['evidence']['test_runtime.py']['sha256']
        with topics.dbopen(self.db,True) as db:db.execute('UPDATE blobs SET body=? WHERE digest=?',('different',sha))
        with self.assertRaisesRegex(ValueError,'evidence mismatch'):sp.check(self.db,p['knowledge'])
    def test_parse_errors(self):
        self.write('test_runtime.py','def invalid(:');p=self.plan();self.assertEqual(p['parse_errors'],['test_runtime.py']);self.assertEqual(sp.check(self.db,p['knowledge'])['status'],'incomplete_scope')
    def test_reject_incomplete_source_scope(self):
        (self.root/'native.py').unlink();a=self.audit()
        with self.assertRaisesRegex(ValueError,'complete current-scope'):sp.plan(self.db,a,'hardware.py')
    def test_reject_legacy_scope(self):
        a=sr.audit(self.db,self.root)['id']
        with self.assertRaises(ValueError):sp.plan(self.db,a,'hardware.py')
    def test_bad_target_rejected(self):
        with self.assertRaises(ValueError):sp.plan(self.db,self.audit(),'../secret.py')
    def test_symlink_not_read(self):
        f=self.root/'test_runtime.py';f.unlink();f.symlink_to(self.root/'native.py');p=self.plan();self.assertIn('test_runtime.py',p['unavailable']);self.assertNotIn('test_runtime.py',p['evidence'])
    def test_review_candidate_delta(self):
        p=self.plan();self.write('hardware.py','def budget(x):\n    return x * 3\n');a=self.audit()
        r=sp.review_delta(self.db,p['knowledge'],a);self.assertTrue(r['target_changed']);self.assertEqual(r['other_changed_modules'],[])
        self.assertEqual(r['changes'][0]['functions'][0]['status'],'changed_ast');self.assertEqual(r['candidate_live_differences']['changed'],[])
        self.assertEqual(r['tests_executed'],0);self.assertTrue(r['full_regression_required'])
    def test_review_reports_extra_changes_and_test_drift(self):
        p=self.plan();self.write('native.py','import hardware\n# extra\n');self.write('test_runtime.py','import hardware\n');a=self.audit()
        r=sp.review_delta(self.db,p['knowledge'],a);self.assertFalse(r['target_changed']);self.assertEqual(r['other_changed_modules'],['native.py']);self.assertEqual(r['test_scope_drift']['changed'],['test_runtime.py'])
    def test_review_stale_candidate_snapshot(self):
        p=self.plan();self.write('hardware.py','x=1\n');a=self.audit();self.write('hardware.py','x=2\n')
        self.assertEqual(sp.review_delta(self.db,p['knowledge'],a)['candidate_live_differences']['changed'],['hardware.py'])
    def test_review_rejects_same_audit(self):
        p=self.plan()
        with self.assertRaises(ValueError):
            sp.review_delta(self.db,p['knowledge'],p['audit'])
    def test_review_rejects_other_root(self):
        p=self.plan();root=self.base/'other';root.mkdir()
        for name in sd.MODULES:(root/name).write_text('# new\n')
        a=sd.full_audit(self.db,root)['id']
        with self.assertRaises(ValueError):sp.review_delta(self.db,p['knowledge'],a)
    def test_full_regression_always_required(self):
        p=self.plan('settings.py');self.assertEqual(p['selected_tests'],[]);self.assertTrue(p['full_regression_required']);self.assertTrue(sp.check(self.db,p['knowledge'])['full_regression_required'])

    def cli(self,*args):
        old=sys.argv;sys.argv=['self_plan.py',*map(str,args)]
        buf=io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):sp.main()
        finally:sys.argv=old
        return json.loads(buf.getvalue())
    def test_main_plan_check_and_review(self):
        a=self.audit()
        p=self.cli('--db',self.db,'self-plan',a,'hardware.py')
        self.assertEqual(p['target'],'hardware.py')
        self.assertNotEqual(p['status'],'reused')
        self.assertEqual(len(p['selected_tests']),3)
        c=self.cli('--db',self.db,'self-plan-check',p['knowledge'])
        self.assertEqual(c['status'],'matches_observed_files')
        self.assertEqual(c['tests_executed'],0)
        self.write('hardware.py','def budget(x):\n    return x * 3\n')
        b=self.audit()
        r=self.cli('--db',self.db,'self-plan-review',p['knowledge'],b)
        self.assertTrue(r['target_changed'])
        self.assertEqual(r['tests_executed'],0)

if __name__=='__main__':unittest.main()
