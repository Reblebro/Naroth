import json
import tempfile
import unittest
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
import project_patch71 as p

class Crash(BaseException):
    pass

class PatchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def put(self,name,text):
        f=self.root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text);return f
    def cases(self):
        return {'search':[{'args':[[1,2]],'expected':3},{'args':[[]],'expected':0}],
                'validation':[{'args':[[5,-2]],'expected':3},{'args':[[0,-3]],'expected':-3}]}
    def two_file_fixture(self,root):
        root=Path(root);root.mkdir(parents=True,exist_ok=True)
        for n in ('a.py','b.py'):
            (root/n).write_text('def total(values):\n    return sum(valus)\n')
        r=p.plan(root,['a.py','b.py'],{'a.py:total':self.cases(),'b.py:total':self.cases()})
        receipt=root/'receipt.json';p.save_review_receipt(root,r,receipt)
        return root,r,receipt
    def make_legacy_receipt(self,path):
        record=json.loads(Path(path).read_text())
        record.pop('authorized_actions',None);record.pop('receipt_sha256',None)
        Path(path).write_text(json.dumps(record))
        return record
    def make_key(self,name='signing.key',data=b'naroth-test-signing-key-material'):
        path=self.root/name;path.write_bytes(data);path.chmod(0o600);return path,data
    def write_policy(self,require_signed,root=None):
        root=self.root if root is None else root
        path=p.policy_path(root)
        path.write_text(json.dumps({'format':p.POLICY_FORMAT,'require_signed':require_signed}))
        return path
    def setup(self):
        self.put('src/mathlib.py','def total(values):\n    return sum(valus)\n')
        self.put('app.py','from mathlib import total\n')
        return ['src/mathlib.py','app.py'],{'mathlib.py:total':self.cases()}
    def test_patch(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        self.assertEqual(r['files'][0]['path'],'src/mathlib.py')
        self.assertEqual(r['files'][0]['affected_files'],['app.py'])
        self.assertIn('+    return sum(values)',r['patch'])
        self.assertTrue(p.current(self.root,r))
        self.assertIn('valus',(self.root/files[0]).read_text())
    def test_two_repairs_one_file(self):
        self.put('a.py','def total(values):\n    return sum(valus)\n\ndef other(values):\n    return sum(vaues)\n')
        r=p.plan(self.root,['a.py'],{'a.py:total':self.cases(),'a.py:other':self.cases()})
        self.assertEqual(r['files'][0]['edits'],2)
        self.assertEqual(r['patch'].count('+    return sum(values)'),2)
    def test_two_files(self):
        for n in ('a.py','b.py'):self.put(n,'def total(values):\n    return sum(valus)\n')
        r=p.plan(self.root,['a.py','b.py'],{n+':total':self.cases() for n in ('a.py','b.py')})
        self.assertEqual(len(r['files']),2)
    def test_stale_dependency(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        self.put('app.py','pass\n')
        self.assertFalse(p.current(self.root,r))
    def test_stale_target(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        self.put(files[0],'pass\n')
        self.assertFalse(p.current(self.root,r))
    def test_patch_tampered(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec);r['patch']+='bad'
        self.assertFalse(p.current(self.root,r))
    def test_file_metadata_mismatch_rejected(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        for key,value in [('path','src/other.py'),('base_sha256','0'*64),('candidate_sha256','0'*64)]:
            bad={**r,'files':[{**r['files'][0],key:value}]}
            self.assertFalse(p.current(self.root,bad),key)
            self.assertEqual(p.review(self.root,bad)['status'],'invalid',key)
        self.assertFalse(p.current(self.root,{**r,'files':[]}))
        self.assertEqual(p.review(self.root,{**r,'files':[]})['status'],'invalid')
    def test_missing_or_extra_patch_target_rejected(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bad={**r,'revisions':{'app.py':r['revisions']['app.py']}}
        self.assertFalse(p.current(self.root,bad))
        self.put('a.py','def total(values):\n    return sum(valus)\n')
        self.put('b.py','def total(values):\n    return sum(valus)\n')
        both=p.plan(self.root,['a.py','b.py'],{'a.py:total':self.cases(),'b.py:total':self.cases()})
        self.assertFalse(p.current(self.root,{**both,'files':both['files'][:1]}))
    def test_patch_must_match_declared_candidate(self):
        self.put('a.py','def total(values):\n    return sum(valus)\n')
        r=p.plan(self.root,['a.py'],{'a.py:total':self.cases()})
        patch=r['patch'].replace('return sum(values)','return sum(other)')
        bad={**r,'patch':patch,'patch_sha256':p.sha(patch.encode())}
        self.assertFalse(p.current(self.root,bad))
    def test_no_spec(self):
        files,_=self.setup();r=p.plan(self.root,files,{})
        self.assertEqual(r['patch'],'')
        self.assertEqual(r['skipped'][0]['reason'],'unverified_hint')
    def test_bad_validation(self):
        files,spec=self.setup();spec['mathlib.py:total']['validation'][0]['expected']=99
        self.assertEqual(p.plan(self.root,files,spec)['patch'],'')
    def test_shadowed_builtin(self):
        self.put('a.py','sum=lambda x: 0\ndef total(values):\n    return sum(valus)\n')
        r=p.plan(self.root,['a.py'],{'a.py:total':self.cases()})
        self.assertEqual(r['skipped'][0]['reason'],'module binding ambiguity')
    def test_star_import(self):
        self.put('a.py','from other import *\ndef total(values):\n    return sum(valus)\n')
        r=p.plan(self.root,['a.py'],{'a.py:total':self.cases()})
        self.assertEqual(r['patch'],'')
    def test_overlap(self):
        with self.assertRaises(ValueError):p.patched(b'values',[dict(start=0,end=6,old='values',new='other'),dict(start=0,end=6,old='values',new='again')])
    def test_stale_edit(self):
        with self.assertRaises(ValueError):p.patched(b'values',[dict(start=0,end=6,old='valuse',new='other')])
    def test_traversal(self):
        with self.assertRaises(ValueError):p.plan(self.root,['../a.py'],{})
    def test_symlink_parent(self):
        self.put('real/a.py','pass\n');(self.root/'link').symlink_to(self.root/'real',target_is_directory=True)
        with self.assertRaises(ValueError):p.plan(self.root,['link/a.py'],{})
    def test_review_states_and_rollback(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        before={f:(self.root/f).read_bytes() for f in files}
        first=p.review(self.root,r)
        self.assertEqual((first['status'],first['state'],first['live_edits']),('apply_ready','base',0))
        self.assertEqual(before,{f:(self.root/f).read_bytes() for f in files})
        subprocess.run(['git','init','-q'],cwd=self.root,check=True)
        subprocess.run(['git','apply','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        candidate={f:(self.root/f).read_bytes() for f in files}
        second=p.review(self.root,r)
        self.assertEqual((second['status'],second['state'],second['live_edits']),('rollback_ready','candidate',0))
        changed=candidate[files[0]]+b'# edited after apply\n'
        (self.root/files[0]).write_bytes(changed)
        self.assertEqual(p.review(self.root,r)['status'],'stale')
        (self.root/files[0]).write_bytes(candidate[files[0]])
        subprocess.run(['git','apply','-R','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
        (self.root/'app.py').write_text('pass\n')
        self.assertEqual(p.review(self.root,r)['status'],'stale')
    def test_external_apply_guard_refuses_unless_apply_ready(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        calls=[]
        def apply(patch): calls.append(patch); return 'applied'
        subprocess.run(['git','init','-q'],cwd=self.root,check=True)
        subprocess.run(['git','apply','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        with self.assertRaises(ValueError): p.apply_reviewed(self.root,r,apply)
        invalid={**r,'patch_sha256':'0'*64}
        with self.assertRaises(ValueError): p.apply_reviewed(self.root,invalid,apply)
        subprocess.run(['git','apply','-R','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        (self.root/'app.py').write_text('pass\n')
        with self.assertRaises(ValueError): p.apply_reviewed(self.root,r,apply)
        self.assertEqual(calls,[])
    def test_external_apply_guard_allows_apply_ready(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        calls=[]
        def apply(patch):
            calls.append(patch)
            subprocess.run(['git','init','-q'],cwd=self.root,check=True)
            subprocess.run(['git','apply','-'],cwd=self.root,input=patch.encode(),check=True)
            return 'applied'
        self.assertEqual(p.apply_reviewed(self.root,r,apply),'applied')
        self.assertEqual(calls,[r['patch']])
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
    def test_review_receipt_and_apply(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        receipt=p.save_review_receipt(self.root,r,receipt_path)
        self.assertEqual(receipt['format'],p.RECEIPT_FORMAT)
        self.assertEqual(receipt['patch_sha256'],r['patch_sha256'])
        self.assertEqual(receipt['reviewed_files'],{f:p.sha((self.root/f).read_bytes()) for f in files})
        self.assertEqual(receipt['verdict'],'apply_ready')
        self.assertTrue(receipt['reason'])
        self.assertEqual(p.load_review_receipt(receipt_path),receipt)
        calls=[]
        def apply(patch):
            calls.append(patch)
            subprocess.run(['git','init','-q'],cwd=self.root,check=True)
            subprocess.run(['git','apply','-'],cwd=self.root,input=patch.encode(),check=True)
            return 'applied'
        self.assertEqual(p.apply_with_receipt(self.root,r,receipt_path,apply),'applied')
        self.assertEqual(calls,[r['patch']])
        self.assertEqual(p.sha((self.root/files[0]).read_bytes()),r['files'][0]['candidate_sha256'])
    def test_review_receipt_refuses_changed_patch(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        before={f:(self.root/f).read_bytes() for f in files};calls=[]
        changed=r['patch'].replace('return sum(values)','return sum(other)')
        bad={**r,'patch':changed,'patch_sha256':p.sha(changed.encode())}
        with self.assertRaisesRegex(ValueError,'stale receipt patch digest'):
            p.apply_with_receipt(self.root,bad,receipt_path,lambda patch:calls.append(patch))
        self.assertEqual(calls,[])
        self.assertEqual(before,{f:(self.root/f).read_bytes() for f in files})
    def test_review_receipt_refuses_changed_source_file(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        (self.root/'app.py').write_text('pass\n')
        before={f:(self.root/f).read_bytes() for f in files};calls=[]
        with self.assertRaisesRegex(ValueError,'stale receipt file hashes'):
            p.apply_with_receipt(self.root,r,receipt_path,lambda patch:calls.append(patch))
        self.assertEqual(calls,[])
        self.assertEqual(before,{f:(self.root/f).read_bytes() for f in files})
    def test_review_receipt_missing_or_malformed_refused(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        before={f:(self.root/f).read_bytes() for f in files};calls=[]
        with self.assertRaisesRegex(ValueError,'missing'):
            p.apply_with_receipt(self.root,r,self.root/'missing.json',lambda patch:calls.append(patch))
        bad=self.root/'bad-receipt.json'
        bad.write_text('{bad')
        with self.assertRaisesRegex(ValueError,'malformed'):
            p.apply_with_receipt(self.root,r,bad,lambda patch:calls.append(patch))
        bad.write_text(json.dumps({'format':p.RECEIPT_FORMAT}))
        with self.assertRaisesRegex(ValueError,'malformed'):
            p.apply_with_receipt(self.root,r,bad,lambda patch:calls.append(patch))
        self.assertEqual(calls,[])
        self.assertEqual(before,{f:(self.root/f).read_bytes() for f in files})
    def test_receipt_status_valid(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        saved=p.save_review_receipt(self.root,r,receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertTrue(status['exists'])
        self.assertTrue(status['well_formed'])
        self.assertEqual(status['verdict'],'apply_ready')
        self.assertEqual(status['authorized_action'],'apply_ready')
        self.assertEqual(status['authorized_actions'],['apply_ready','rollback_ready'])
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        self.assertEqual(status['receipt_reason'],saved['reason'])
        self.assertEqual(status['patch_sha256'],r['patch_sha256'])
        self.assertEqual(status['current_patch_sha256'],r['patch_sha256'])
        self.assertTrue(status['patch_matches'])
        self.assertTrue(status['source_matches'])
        self.assertEqual(status['reviewed_files'],saved['reviewed_files'])
        for rel,digest in saved['reviewed_files'].items():
            self.assertEqual(status['file_matches'][rel]['reviewed_sha256'],digest)
            self.assertEqual(status['file_matches'][rel]['current_sha256'],digest)
            self.assertTrue(status['file_matches'][rel]['matches'])
        self.assertIsNone(status['reason'])
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
        cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(cli.returncode,0,cli.stdout+cli.stderr)
        self.assertEqual(json.loads(cli.stdout)['status'],'valid')
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_receipt_status_valid_rollback(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path)
        p.apply_receipt_transaction(self.root,r,receipt_path)
        saved=p.save_review_receipt(self.root,r,receipt_path)
        self.assertEqual(saved['verdict'],'rollback_ready')
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertTrue(status['exists'])
        self.assertTrue(status['well_formed'])
        self.assertEqual(status['verdict'],'rollback_ready')
        self.assertEqual(status['authorized_action'],'rollback_ready')
        self.assertEqual(status['authorized_actions'],['apply_ready','rollback_ready'])
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        self.assertEqual(status['receipt_reason'],saved['reason'])
        self.assertEqual(status['patch_sha256'],r['patch_sha256'])
        self.assertEqual(status['current_patch_sha256'],r['patch_sha256'])
        self.assertTrue(status['patch_matches'])
        self.assertTrue(status['source_matches'])
        self.assertEqual(status['reviewed_files'],saved['reviewed_files'])
        for rel,digest in saved['reviewed_files'].items():
            self.assertEqual(status['file_matches'][rel]['reviewed_sha256'],digest)
            self.assertEqual(status['file_matches'][rel]['current_sha256'],digest)
            self.assertTrue(status['file_matches'][rel]['matches'])
        self.assertIsNone(status['reason'])
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
        cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(cli.returncode,0,cli.stdout+cli.stderr)
        out=json.loads(cli.stdout)
        self.assertEqual(out['status'],'valid')
        self.assertEqual(out['authorized_action'],'rollback_ready')
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_receipt_status_changed_patch(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        changed=r['patch'].replace('return sum(values)','return sum(other)')
        bad={**r,'patch':changed,'patch_sha256':p.sha(changed.encode())}
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,bad,receipt_path)
        self.assertEqual(status['status'],'stale')
        self.assertTrue(status['exists'])
        self.assertTrue(status['well_formed'])
        self.assertEqual(status['verdict'],'apply_ready')
        self.assertEqual(status['patch_sha256'],r['patch_sha256'])
        self.assertEqual(status['current_patch_sha256'],bad['patch_sha256'])
        self.assertFalse(status['patch_matches'])
        self.assertTrue(status['source_matches'])
        self.assertEqual(status['reason'],'refusing external apply: stale receipt patch digest')
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_receipt_status_changed_source_file(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        saved=p.save_review_receipt(self.root,r,receipt_path)
        (self.root/'app.py').write_text('pass\n')
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'stale')
        self.assertTrue(status['exists'])
        self.assertTrue(status['well_formed'])
        self.assertEqual(status['verdict'],'apply_ready')
        self.assertTrue(status['patch_matches'])
        self.assertFalse(status['source_matches'])
        self.assertFalse(status['file_matches']['app.py']['matches'])
        self.assertEqual(status['file_matches']['app.py']['reviewed_sha256'],saved['reviewed_files']['app.py'])
        self.assertEqual(status['file_matches']['app.py']['current_sha256'],p.sha(b'pass\n'))
        self.assertEqual(status['reason'],'refusing external apply: stale receipt file hashes')
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_receipt_status_malformed(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';receipt_path.write_text('{bad')
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'malformed')
        self.assertTrue(status['exists'])
        self.assertFalse(status['well_formed'])
        self.assertIsNone(status['verdict'])
        self.assertIsNone(status['receipt_reason'])
        self.assertIsNone(status['patch_sha256'])
        self.assertFalse(status['patch_matches'])
        self.assertFalse(status['source_matches'])
        self.assertEqual(status['reviewed_files'],{})
        self.assertEqual(status['file_matches'],{})
        self.assertEqual(status['reason'],'malformed review receipt')
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(cli.returncode,1)
        self.assertEqual(json.loads(cli.stdout)['status'],'malformed')
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_receipt_status_missing(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'missing-receipt.json'
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'missing')
        self.assertFalse(status['exists'])
        self.assertFalse(status['well_formed'])
        self.assertIsNone(status['verdict'])
        self.assertIsNone(status['receipt_reason'])
        self.assertIsNone(status['patch_sha256'])
        self.assertFalse(status['patch_matches'])
        self.assertFalse(status['source_matches'])
        self.assertEqual(status['reviewed_files'],{})
        self.assertEqual(status['file_matches'],{})
        self.assertEqual(status['reason'],'review receipt missing')
        self.assertEqual(status['live_edits'],0)
        self.assertFalse(receipt_path.exists())
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_review_summary_valid_apply(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        self.make_legacy_receipt(receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertTrue(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertFalse(summary['recovery_needed'])
        self.assertFalse(summary['recovery_possible'])
        self.assertIsNone(summary['blocking_reason'])
        self.assertIsNone(summary['apply_blocking_reason'])
        self.assertEqual(summary['rollback_blocking_reason'],
                         'receipt authorizes apply_ready, not rollback_ready')
        self.assertEqual(summary['receipt']['status'],'valid')
        self.assertEqual(summary['receipt']['authorized_action'],'apply_ready')
        self.assertEqual(summary['journal']['status'],'clean')
        self.assertEqual(summary['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
        cli=self.cli('review-summary',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(cli.returncode,0,cli.stdout+cli.stderr)
        out=json.loads(cli.stdout)
        self.assertTrue(out['apply_allowed'])
        self.assertFalse(out['rollback_allowed'])
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_review_summary_valid_rollback(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path)
        p.apply_receipt_transaction(self.root,r,receipt_path)
        p.save_review_receipt(self.root,r,receipt_path)
        self.make_legacy_receipt(receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertFalse(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        self.assertFalse(summary['recovery_needed'])
        self.assertFalse(summary['recovery_possible'])
        self.assertIsNone(summary['blocking_reason'])
        self.assertIsNone(summary['rollback_blocking_reason'])
        self.assertEqual(summary['apply_blocking_reason'],
                         'receipt authorizes rollback_ready, not apply_ready')
        self.assertEqual(summary['receipt']['status'],'valid')
        self.assertEqual(summary['receipt']['authorized_action'],'rollback_ready')
        self.assertEqual(summary['journal']['status'],'clean')
        self.assertEqual(summary['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
        cli=self.cli('review-summary',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(cli.returncode,0,cli.stdout+cli.stderr)
        out=json.loads(cli.stdout)
        self.assertFalse(out['apply_allowed'])
        self.assertTrue(out['rollback_allowed'])
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_review_summary_receipt_and_journal_present(self):
        root=Path(tempfile.mkdtemp(dir=self.root))
        root,r,receipt=self.two_file_fixture(root)
        real=p._replace_file; calls=[]
        def crash_after(path,data):
            calls.append(path)
            if len(calls)==2: raise Crash('crash')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=crash_after):
            with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
        before=self.snapshot_tree(root)
        summary=p.review_summary(root,r,receipt)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertTrue(summary['recovery_needed'])
        self.assertTrue(summary['recovery_possible'])
        self.assertEqual(summary['blocking_reason'],
                         'recovery needed before apply or rollback: pending transaction journal')
        self.assertEqual(summary['apply_blocking_reason'],summary['blocking_reason'])
        self.assertEqual(summary['rollback_blocking_reason'],summary['blocking_reason'])
        self.assertEqual(summary['receipt']['status'],'stale')
        self.assertEqual(summary['receipt']['reason'],'refusing external apply: stale receipt file hashes')
        self.assertEqual(summary['journal']['status'],'pending')
        self.assertEqual(summary['journal']['direction'],'apply')
        self.assertEqual(summary['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(root))
    def test_review_summary_stale_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        (self.root/'app.py').write_text('pass\n')
        before=self.snapshot_tree(self.root)
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertFalse(summary['recovery_needed'])
        self.assertEqual(summary['blocking_reason'],'refusing external apply: stale receipt file hashes')
        self.assertEqual(summary['apply_blocking_reason'],summary['blocking_reason'])
        self.assertEqual(summary['rollback_blocking_reason'],summary['blocking_reason'])
        self.assertEqual(summary['receipt']['status'],'stale')
        self.assertEqual(summary['receipt']['authorized_action'],None)
        self.assertEqual(summary['journal']['status'],'clean')
        self.assertEqual(summary['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_review_summary_pending_journal_blocks_apply(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        real=p._replace_file
        def crash_before(path,data):
            raise Crash('crash')
        with patch.object(p,'_replace_file',side_effect=crash_before):
            with self.assertRaises(Crash): p.apply_receipt_transaction(self.root,r,receipt_path)
        before=self.snapshot_tree(self.root)
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertTrue(summary['recovery_needed'])
        self.assertTrue(summary['recovery_possible'])
        self.assertEqual(summary['blocking_reason'],
                         'recovery needed before apply or rollback: pending transaction journal')
        self.assertEqual(summary['apply_blocking_reason'],summary['blocking_reason'])
        self.assertEqual(summary['rollback_blocking_reason'],summary['blocking_reason'])
        self.assertEqual(summary['receipt']['status'],'valid')
        self.assertEqual(summary['receipt']['authorized_action'],'apply_ready')
        self.assertEqual(summary['journal']['status'],'pending')
        self.assertEqual(summary['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(self.root))
        cli=self.cli('review-summary',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(cli.returncode,1)
        out=json.loads(cli.stdout)
        self.assertFalse(out['apply_allowed'])
        self.assertTrue(out['recovery_needed'])
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_receipt_authorizes_both_actions(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        saved=p.save_review_receipt(self.root,r,receipt_path)
        self.assertEqual(saved['authorized_actions'],['apply_ready','rollback_ready'])
        self.assertEqual(p.load_review_receipt(receipt_path),saved)
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['authorized_actions'],['apply_ready','rollback_ready'])
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        self.assertFalse(summary['recovery_needed'])
        self.assertIsNone(summary['blocking_reason'])
        self.assertEqual(before,self.snapshot_tree(self.root))
        p.apply_receipt_transaction(self.root,r,receipt_path)
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertTrue(status['source_matches'])
        self.assertTrue(status['patch_matches'])
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertTrue(summary['rollback_allowed'])
        self.assertIsNone(summary['rollback_blocking_reason'])
        p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual(before,self.snapshot_tree(self.root))
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def test_old_apply_only_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path)
        legacy=self.make_legacy_receipt(receipt_path)
        self.assertNotIn('authorized_actions',legacy)
        self.assertEqual(legacy['verdict'],'apply_ready')
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['authorized_actions'],['apply_ready'])
        self.assertEqual(status['authorized_action'],'apply_ready')
        self.assertTrue(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertTrue(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertEqual(summary['rollback_blocking_reason'],
                         'receipt authorizes apply_ready, not rollback_ready')
        self.assertIsNone(summary['blocking_reason'])
        p.apply_receipt_transaction(self.root,r,receipt_path)
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
    def test_old_rollback_only_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path)
        p.apply_receipt_transaction(self.root,r,receipt_path)
        p.save_review_receipt(self.root,r,receipt_path)
        legacy=self.make_legacy_receipt(receipt_path)
        self.assertNotIn('authorized_actions',legacy)
        self.assertEqual(legacy['verdict'],'rollback_ready')
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['authorized_actions'],['rollback_ready'])
        self.assertEqual(status['authorized_action'],'rollback_ready')
        self.assertFalse(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertFalse(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        self.assertEqual(summary['apply_blocking_reason'],
                         'receipt authorizes rollback_ready, not apply_ready')
        self.assertIsNone(summary['blocking_reason'])
        p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def test_receipt_tampered_authorized_actions(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        record=json.loads(receipt_path.read_text())
        record['authorized_actions']=['rollback_ready']
        receipt_path.write_text(json.dumps(record))
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'malformed')
        self.assertTrue(status['exists'])
        self.assertFalse(status['well_formed'])
        self.assertEqual(status['authorized_actions'],[])
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        self.assertEqual(status['reason'],'malformed review receipt')
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertEqual(summary['blocking_reason'],'malformed review receipt')
        with self.assertRaisesRegex(ValueError,'malformed review receipt'):
            p.apply_receipt_transaction(self.root,r,receipt_path)
        with self.assertRaisesRegex(ValueError,'malformed review receipt'):
            p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual(before,self.snapshot_tree(self.root))
        cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(cli.returncode,1)
        self.assertEqual(json.loads(cli.stdout)['status'],'malformed')
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_legacy_receipt_injected_actions_rejected(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'review-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        record=self.make_legacy_receipt(receipt_path)
        record['authorized_actions']=['apply_ready','rollback_ready']
        receipt_path.write_text(json.dumps(record))
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'malformed')
        self.assertEqual(status['reason'],'malformed review receipt')
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_signed_receipt_accepted_with_correct_key(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,key_data=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        saved=p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        self.assertEqual(saved['signature_algorithm'],'hmac-sha256')
        self.assertEqual(len(saved['signature']),64)
        self.assertEqual(p.load_review_receipt(receipt_path,key_path=key),saved)
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path,key_path=key)
        self.assertEqual(status['status'],'valid')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'valid')
        self.assertIsNone(status['signature_reason'])
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,key_path=key)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        self.assertFalse(summary['recovery_needed'])
        self.assertIsNone(summary['blocking_reason'])
        cli_status=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(cli_status.returncode,0,cli_status.stdout+cli_status.stderr)
        cli_out=json.loads(cli_status.stdout)
        self.assertEqual((cli_out['status'],cli_out['signature_status']),('valid','valid'))
        self.assertEqual(before,self.snapshot_tree(self.root))
        applied=self.cli('apply',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(applied.returncode,0,applied.stdout+applied.stderr)
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
        status=p.receipt_status(self.root,r,receipt_path,key_path=key)
        self.assertEqual(status['status'],'valid')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'valid')
        self.assertTrue(status['rollback_allowed'])
        rolled=self.cli('rollback',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(rolled.returncode,0,rolled.stdout+rolled.stderr)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_signed_receipt_bad_signature_refused(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,_=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        record=json.loads(receipt_path.read_text());record['signature']='0'*64
        receipt_path.write_text(json.dumps(record))
        before=self.snapshot_tree(self.root)
        with self.assertRaisesRegex(ValueError,'receipt signature invalid'):
            p.load_review_receipt(receipt_path,key_path=key)
        status=p.receipt_status(self.root,r,receipt_path,key_path=key)
        self.assertEqual(status['status'],'refused')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'invalid')
        self.assertEqual(status['signature_reason'],'receipt signature invalid')
        self.assertEqual(status['reason'],'receipt signature invalid')
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,key_path=key)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertEqual(summary['blocking_reason'],'receipt signature invalid')
        with self.assertRaisesRegex(ValueError,'receipt signature invalid'):
            p.apply_receipt_transaction(self.root,r,receipt_path,key_path=key)
        with self.assertRaisesRegex(ValueError,'receipt signature invalid'):
            p.rollback_transaction(self.root,r,receipt_path,key_path=key)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
            self.assertEqual(refused.returncode,1)
            self.assertIn('receipt signature invalid',json.loads(refused.stdout)['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
    def test_signed_receipt_refused_without_key(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,_=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'refused')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'unverified')
        self.assertEqual(status['reason'],'signed receipt requires signing key')
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertEqual(summary['blocking_reason'],'signed receipt requires signing key')
        with self.assertRaisesRegex(ValueError,'signed receipt requires signing key'):
            p.apply_receipt_transaction(self.root,r,receipt_path)
        with self.assertRaisesRegex(ValueError,'signed receipt requires signing key'):
            p.rollback_transaction(self.root,r,receipt_path)
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle_path),str(receipt_path))
            self.assertEqual(refused.returncode,1)
            self.assertIn('signed receipt requires signing key',json.loads(refused.stdout)['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
    def test_signing_key_missing_or_unreadable(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,_=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        missing=self.root/'missing.key'
        status=p.receipt_status(self.root,r,receipt_path,key_path=missing)
        self.assertEqual(status['status'],'refused')
        self.assertEqual(status['signature_status'],'key_unreadable')
        self.assertEqual(status['reason'],'signing key unreadable')
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,key_path=missing)
        self.assertEqual(summary['blocking_reason'],'signing key unreadable')
        with self.assertRaisesRegex(ValueError,'signing key unreadable'):
            p.apply_receipt_transaction(self.root,r,receipt_path,key_path=missing)
        with self.assertRaisesRegex(ValueError,'signing key unreadable'):
            p.rollback_transaction(self.root,r,receipt_path,key_path=missing)
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle_path),str(receipt_path),'--key',str(missing))
            self.assertEqual(refused.returncode,1)
            self.assertIn('signing key unreadable',json.loads(refused.stdout)['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
        unreadable=self.root/'key-directory';unreadable.mkdir()
        status=p.receipt_status(self.root,r,receipt_path,key_path=unreadable)
        self.assertEqual(status['status'],'refused')
        self.assertEqual(status['signature_status'],'key_unreadable')
        self.assertEqual(status['reason'],'signing key unreadable')
        with self.assertRaisesRegex(ValueError,'signing key unreadable'):
            p.apply_receipt_transaction(self.root,r,receipt_path,key_path=unreadable)
        self.assertEqual(before,self.snapshot_tree(self.root))
        no_receipt=self.root/'not-written.json'
        made=self.cli('receipt',str(self.root),str(bundle_path),str(no_receipt),'--key',str(missing))
        self.assertEqual(made.returncode,1)
        self.assertEqual(json.loads(made.stdout)['status'],'refused')
        self.assertFalse(no_receipt.exists())
    def test_unsigned_receipt_refused_with_key(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,_=self.make_key()
        receipt_path=self.root/'unsigned-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path)
        before=self.snapshot_tree(self.root)
        status=p.receipt_status(self.root,r,receipt_path,key_path=key)
        self.assertEqual(status['status'],'refused')
        self.assertFalse(status['signed'])
        self.assertEqual(status['signature_status'],'unsigned')
        self.assertEqual(status['reason'],'receipt unsigned while signing key was given')
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        with self.assertRaisesRegex(ValueError,'receipt unsigned while signing key was given'):
            p.apply_receipt_transaction(self.root,r,receipt_path,key_path=key)
        with self.assertRaisesRegex(ValueError,'receipt unsigned while signing key was given'):
            p.rollback_transaction(self.root,r,receipt_path,key_path=key)
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_no_key_material_in_receipt_or_output(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key_text='UNIQUE-NAROTH-TEST-KEY-MATERIAL-8f3a9c2d'
        key,key_data=self.make_key(data=key_text.encode())
        receipt_path=self.root/'receipt.json'
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        made=self.cli('receipt',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(made.returncode,0,made.stdout+made.stderr)
        outputs=[made.stdout,made.stderr]
        receipt_text=receipt_path.read_text()
        self.assertNotIn(key_text,receipt_text)
        self.assertNotIn(key_data.hex(),receipt_text)
        self.assertEqual(json.loads(receipt_text)['signature_algorithm'],'hmac-sha256')
        status_cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(status_cli.returncode,0,status_cli.stdout+status_cli.stderr)
        outputs.extend([status_cli.stdout,status_cli.stderr])
        summary_cli=self.cli('review-summary',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(summary_cli.returncode,0,summary_cli.stdout+summary_cli.stderr)
        outputs.extend([summary_cli.stdout,summary_cli.stderr])
        applied=self.cli('apply',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(applied.returncode,0,applied.stdout+applied.stderr)
        outputs.extend([applied.stdout,applied.stderr])
        rolled=self.cli('rollback',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(rolled.returncode,0,rolled.stdout+rolled.stderr)
        outputs.extend([rolled.stdout,rolled.stderr])
        for out in outputs:
            self.assertNotIn(key_text,out)
            self.assertNotIn(key_data.hex(),out)
        for path in self.root.rglob('*'):
            if path.is_file() and path!=key:
                data=path.read_bytes()
                self.assertNotIn(key_data,data)
                self.assertNotIn(key_data.hex().encode(),data)
        unsigned_path=self.root/'unsigned.json'
        p.save_review_receipt(self.root,r,unsigned_path)
        unsigned=json.loads(unsigned_path.read_text())
        self.assertNotIn('signature',unsigned)
        self.assertNotIn('signature_algorithm',unsigned)
        status=p.receipt_status(self.root,r,unsigned_path)
        self.assertEqual(status['status'],'valid')
        self.assertFalse(status['signed'])
        self.assertEqual(status['signature_status'],'unsigned')
        self.assertIsNone(status['signature_reason'])
        unsigned_cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(unsigned_path))
        self.assertEqual(unsigned_cli.returncode,0,unsigned_cli.stdout+unsigned_cli.stderr)
        unsigned_out=json.loads(unsigned_cli.stdout)
        self.assertFalse(unsigned_out['signed'])
        self.assertEqual(unsigned_out['signature_status'],'unsigned')
    def test_strict_signing_policy_refuses_unsigned_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'unsigned-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        before=self.snapshot_tree(self.root)
        policy_reason='unsigned receipt refused: signing policy requires signed receipt'
        status=p.receipt_status(self.root,r,receipt_path,require_signed=True)
        self.assertEqual(status['status'],'refused')
        self.assertFalse(status['signed'])
        self.assertEqual(status['signature_status'],'unsigned')
        self.assertEqual(status['signing_policy'],'required')
        self.assertEqual(status['reason'],policy_reason)
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,require_signed=True)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertEqual(summary['blocking_reason'],policy_reason)
        with self.assertRaisesRegex(ValueError,policy_reason):
            p.apply_receipt_transaction(self.root,r,receipt_path,require_signed=True)
        with self.assertRaisesRegex(ValueError,policy_reason):
            p.rollback_transaction(self.root,r,receipt_path,require_signed=True)
        self.assertEqual(before,self.snapshot_tree(self.root))
        status_cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path),'--require-signed')
        self.assertEqual(status_cli.returncode,1)
        self.assertEqual(json.loads(status_cli.stdout)['reason'],policy_reason)
        summary_cli=self.cli('review-summary',str(self.root),str(bundle_path),str(receipt_path),'--require-signed')
        self.assertEqual(summary_cli.returncode,1)
        summary_out=json.loads(summary_cli.stdout)
        self.assertFalse(summary_out['apply_allowed'])
        self.assertEqual(summary_out['blocking_reason'],policy_reason)
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle_path),str(receipt_path),'--require-signed')
            self.assertEqual(refused.returncode,1)
            self.assertIn(policy_reason,json.loads(refused.stdout)['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
    def test_strict_signing_policy_allows_signed_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,_=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        status=p.receipt_status(self.root,r,receipt_path,key_path=key,require_signed=True)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['signing_policy'],'required')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'valid')
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,key_path=key,require_signed=True)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        self.assertIsNone(summary['blocking_reason'])
        applied=self.cli('apply',str(self.root),str(bundle_path),str(receipt_path),
                         '--key',str(key),'--require-signed')
        self.assertEqual(applied.returncode,0,applied.stdout+applied.stderr)
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
        rolled=self.cli('rollback',str(self.root),str(bundle_path),str(receipt_path),
                        '--key',str(key),'--require-signed')
        self.assertEqual(rolled.returncode,0,rolled.stdout+rolled.stderr)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def test_strict_signing_policy_off_keeps_unsigned_behavior(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'unsigned-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        status=p.receipt_status(self.root,r,receipt_path,require_signed=False)
        self.assertEqual(status['status'],'valid')
        self.assertFalse(status['signed'])
        self.assertEqual(status['signature_status'],'unsigned')
        self.assertEqual(status['signing_policy'],'optional')
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,require_signed=False)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        applied=self.cli('apply',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(applied.returncode,0,applied.stdout+applied.stderr)
        rolled=self.cli('rollback',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(rolled.returncode,0,rolled.stdout+rolled.stderr)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def test_key_file_safe_permissions_allowed(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,key_data=self.make_key()
        self.assertEqual(key.stat().st_mode & 0o777,0o600)
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        status=p.receipt_status(self.root,r,receipt_path,key_path=key)
        self.assertEqual(status['status'],'valid')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'valid')
        self.assertEqual(status['key_permission_status'],'safe')
        self.assertIsNone(status['key_permission_reason'])
        summary=p.review_summary(self.root,r,receipt_path,key_path=key)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        p.apply_receipt_transaction(self.root,r,receipt_path,key_path=key)
        p.rollback_transaction(self.root,r,receipt_path,key_path=key)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
        self.assertEqual(key.read_bytes(),key_data)
    def test_key_file_loose_permissions_refused(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,key_data=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        other_reason='signing key permissions too open: other users can read or write the key file'
        group_reason='signing key permissions too open: group can read or write the key file'
        for mode,reason in ((0o644,other_reason),(0o602,other_reason),
                            (0o640,group_reason),(0o620,group_reason),(0o660,group_reason)):
            with self.subTest(mode=oct(mode)):
                key.chmod(mode)
                before=self.snapshot_tree(self.root)
                status=p.receipt_status(self.root,r,receipt_path,key_path=key)
                self.assertEqual(status['status'],'refused')
                self.assertEqual(status['signature_status'],'key_permissions')
                self.assertEqual(status['key_permission_status'],'too_open')
                self.assertEqual(status['key_permission_reason'],reason)
                self.assertEqual(status['reason'],reason)
                self.assertFalse(status['apply_allowed'])
                self.assertFalse(status['rollback_allowed'])
                summary=p.review_summary(self.root,r,receipt_path,key_path=key)
                self.assertFalse(summary['apply_allowed'])
                self.assertFalse(summary['rollback_allowed'])
                self.assertEqual(summary['blocking_reason'],reason)
                with self.assertRaisesRegex(ValueError,reason):
                    p.apply_receipt_transaction(self.root,r,receipt_path,key_path=key)
                with self.assertRaisesRegex(ValueError,reason):
                    p.rollback_transaction(self.root,r,receipt_path,key_path=key)
                cli_status=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
                self.assertEqual(cli_status.returncode,1)
                self.assertEqual(json.loads(cli_status.stdout)['reason'],reason)
                for command in ('apply','rollback'):
                    refused=self.cli(command,str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
                    self.assertEqual(refused.returncode,1)
                    self.assertIn(reason,json.loads(refused.stdout)['error'])
                self.assertEqual(before,self.snapshot_tree(self.root))
                self.assertEqual(key.stat().st_mode & 0o777,mode)
                self.assertEqual(key.read_bytes(),key_data)
        key.chmod(0o644)
        reason=other_reason
        bad_receipt=self.root/'loose-key-receipt.json'
        with self.assertRaisesRegex(ValueError,reason):
            p.save_review_receipt(self.root,r,bad_receipt,key_path=key)
        self.assertFalse(bad_receipt.exists())
        made=self.cli('receipt',str(self.root),str(bundle_path),str(bad_receipt),'--key',str(key))
        self.assertEqual(made.returncode,1)
        self.assertIn(reason,json.loads(made.stdout)['error'])
        self.assertFalse(bad_receipt.exists())
    def test_key_permission_check_not_applicable_reported(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,key_data=self.make_key()
        key.chmod(0o644)
        receipt_path=self.root/'signed-receipt.json'
        with patch.object(p,'_permission_check_applies',return_value=False):
            p.save_review_receipt(self.root,r,receipt_path,key_path=key)
            status=p.receipt_status(self.root,r,receipt_path,key_path=key)
        self.assertEqual(status['status'],'valid')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'valid')
        self.assertEqual(status['key_permission_status'],'not_applicable')
        self.assertEqual(status['key_permission_reason'],
                         'key permission check does not apply on this platform')
        self.assertEqual(key.read_bytes(),key_data)
    def test_policy_config_requires_signed_refuses_unsigned(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'unsigned-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        self.write_policy(True)
        before=self.snapshot_tree(self.root)
        reason='unsigned receipt refused: signing policy requires signed receipt'
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'refused')
        self.assertEqual(status['signing_policy'],'required')
        self.assertEqual(status['policy_source'],'config')
        self.assertEqual(status['policy_config_status'],'valid')
        self.assertIs(status['policy_config_require_signed'],True)
        self.assertIsNone(status['policy_reason'])
        self.assertFalse(status['signed'])
        self.assertEqual(status['signature_status'],'unsigned')
        self.assertEqual(status['reason'],reason)
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertEqual(summary['blocking_reason'],reason)
        self.assertEqual(summary['signing_policy'],'required')
        self.assertEqual(summary['policy_source'],'config')
        with self.assertRaisesRegex(ValueError,reason):
            p.apply_receipt_transaction(self.root,r,receipt_path)
        with self.assertRaisesRegex(ValueError,reason):
            p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual(before,self.snapshot_tree(self.root))
        status_cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(status_cli.returncode,1)
        self.assertEqual(json.loads(status_cli.stdout)['reason'],reason)
        self.assertEqual(json.loads(status_cli.stdout)['policy_source'],'config')
        summary_cli=self.cli('review-summary',str(self.root),str(bundle_path),str(receipt_path))
        self.assertEqual(summary_cli.returncode,1)
        self.assertEqual(json.loads(summary_cli.stdout)['blocking_reason'],reason)
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle_path),str(receipt_path))
            self.assertEqual(refused.returncode,1)
            self.assertIn(reason,json.loads(refused.stdout)['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
    def test_policy_config_requires_signed_accepts_signed(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,_=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        self.write_policy(True)
        status=p.receipt_status(self.root,r,receipt_path,key_path=key)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['signing_policy'],'required')
        self.assertEqual(status['policy_source'],'config')
        self.assertEqual(status['policy_config_status'],'valid')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_status'],'valid')
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,key_path=key)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        self.assertIsNone(summary['blocking_reason'])
        self.assertEqual(summary['policy_source'],'config')
        applied=self.cli('apply',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(applied.returncode,0,applied.stdout+applied.stderr)
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
        rolled=self.cli('rollback',str(self.root),str(bundle_path),str(receipt_path),'--key',str(key))
        self.assertEqual(rolled.returncode,0,rolled.stdout+rolled.stderr)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def test_policy_config_weakening_attempt_refused(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        key,_=self.make_key()
        receipt_path=self.root/'signed-receipt.json'
        p.save_review_receipt(self.root,r,receipt_path,key_path=key)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        self.write_policy(True)
        before=self.snapshot_tree(self.root)
        conflict='cannot weaken signing policy: config requires signed receipts'
        status=p.receipt_status(self.root,r,receipt_path,key_path=key,allow_unsigned=True)
        self.assertEqual(status['status'],'refused')
        self.assertEqual(status['signing_policy'],'required')
        self.assertEqual(status['policy_source'],'config')
        self.assertEqual(status['policy_reason'],conflict)
        self.assertEqual(status['reason'],conflict)
        self.assertFalse(status['apply_allowed'])
        self.assertFalse(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path,key_path=key,allow_unsigned=True)
        self.assertFalse(summary['apply_allowed'])
        self.assertFalse(summary['rollback_allowed'])
        self.assertEqual(summary['blocking_reason'],conflict)
        self.assertEqual(summary['policy_reason'],conflict)
        with self.assertRaisesRegex(ValueError,conflict):
            p.apply_receipt_transaction(self.root,r,receipt_path,key_path=key,allow_unsigned=True)
        with self.assertRaisesRegex(ValueError,conflict):
            p.rollback_transaction(self.root,r,receipt_path,key_path=key,allow_unsigned=True)
        self.assertEqual(before,self.snapshot_tree(self.root))
        status_cli=self.cli('receipt-status',str(self.root),str(bundle_path),str(receipt_path),
                           '--key',str(key),'--allow-unsigned')
        self.assertEqual(status_cli.returncode,1)
        self.assertEqual(json.loads(status_cli.stdout)['reason'],conflict)
        summary_cli=self.cli('review-summary',str(self.root),str(bundle_path),str(receipt_path),
                             '--key',str(key),'--allow-unsigned')
        self.assertEqual(summary_cli.returncode,1)
        self.assertEqual(json.loads(summary_cli.stdout)['blocking_reason'],conflict)
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle_path),str(receipt_path),
                             '--key',str(key),'--allow-unsigned')
            self.assertEqual(refused.returncode,1)
            self.assertIn(conflict,json.loads(refused.stdout)['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
        with self.assertRaisesRegex(ValueError,'conflicting signing policy flags'):
            p.apply_receipt_transaction(self.root,r,receipt_path,key_path=key,
                                        require_signed=True,allow_unsigned=True)
    def test_policy_config_missing_or_malformed_defaults_optional(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'unsigned-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        bundle_path=self.root/'bundle.json';bundle_path.write_text(json.dumps(r))
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['signing_policy'],'optional')
        self.assertEqual(status['policy_source'],'default')
        self.assertEqual(status['policy_config_status'],'missing')
        self.assertIsNone(status['policy_config_require_signed'])
        self.assertEqual(status['policy_reason'],'signing policy config missing; optional signing is active')
        self.assertFalse(status['signed'])
        self.assertEqual(status['signature_status'],'unsigned')
        self.assertTrue(status['apply_allowed'])
        self.assertTrue(status['rollback_allowed'])
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        self.assertEqual(summary['policy_source'],'default')
        config=p.policy_path(self.root)
        config.write_text('{bad')
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['signing_policy'],'optional')
        self.assertEqual(status['policy_source'],'default')
        self.assertEqual(status['policy_config_status'],'malformed')
        self.assertEqual(status['policy_reason'],'signing policy config malformed; optional signing is active')
        summary=p.review_summary(self.root,r,receipt_path)
        self.assertTrue(summary['apply_allowed'])
        self.assertTrue(summary['rollback_allowed'])
        p.apply_receipt_transaction(self.root,r,receipt_path)
        p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
        config.write_text(json.dumps({'format':p.POLICY_FORMAT,'require_signed':True,
                                      'key_path':str(self.root/'forbidden.key')}))
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['signing_policy'],'optional')
        self.assertEqual(status['policy_source'],'default')
        self.assertEqual(status['policy_config_status'],'malformed')
        self.assertIn('must not contain key material or key paths',status['policy_reason'])
        config.unlink();config.mkdir()
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['signing_policy'],'optional')
        self.assertEqual(status['policy_source'],'default')
        self.assertEqual(status['policy_config_status'],'unreadable')
        self.assertEqual(status['policy_reason'],'signing policy config unreadable; optional signing is active')
    def test_status_reports_policy_source(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        receipt_path=self.root/'unsigned-receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual((status['signing_policy'],status['policy_source'],status['policy_config_status']),
                         ('optional','default','missing'))
        status=p.receipt_status(self.root,r,receipt_path,require_signed=True)
        self.assertEqual(status['status'],'refused')
        self.assertEqual((status['signing_policy'],status['policy_source'],status['policy_config_status']),
                         ('required','caller','missing'))
        self.write_policy(False)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'valid')
        self.assertEqual((status['signing_policy'],status['policy_source'],status['policy_config_status']),
                         ('optional','config','valid'))
        self.assertIs(status['policy_config_require_signed'],False)
        status=p.receipt_status(self.root,r,receipt_path,require_signed=True)
        self.assertEqual(status['status'],'refused')
        self.assertEqual((status['signing_policy'],status['policy_source'],status['policy_config_status']),
                         ('required','caller','valid'))
        self.write_policy(True)
        status=p.receipt_status(self.root,r,receipt_path)
        self.assertEqual(status['status'],'refused')
        self.assertEqual((status['signing_policy'],status['policy_source'],status['policy_config_status']),
                         ('required','config','valid'))
        self.assertIs(status['policy_config_require_signed'],True)
    def test_apply_and_rollback_refuse_stale_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bundle=self.root/'bundle.json';bundle.write_text(json.dumps(r))
        receipt=self.root/'receipt.json';p.save_review_receipt(self.root,r,receipt)
        (self.root/'app.py').write_text('pass\n')
        before=self.snapshot_tree(self.root)
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle),str(receipt))
            self.assertEqual(refused.returncode,1)
            out=json.loads(refused.stdout)
            self.assertEqual(out['status'],'refused')
            self.assertIn('stale receipt file hashes',out['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
    def test_apply_and_rollback_refuse_pending_journal(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bundle=self.root/'bundle.json';bundle.write_text(json.dumps(r))
        receipt=self.root/'receipt.json';p.save_review_receipt(self.root,r,receipt)
        def crash_before(path,data):
            raise Crash('crash')
        with patch.object(p,'_replace_file',side_effect=crash_before):
            with self.assertRaises(Crash): p.apply_receipt_transaction(self.root,r,receipt)
        before=self.snapshot_tree(self.root)
        with self.assertRaisesRegex(ValueError,'refusing apply: recovery needed.*run recover'):
            p.apply_receipt_transaction(self.root,r,receipt)
        with self.assertRaisesRegex(ValueError,'refusing rollback: recovery needed.*run recover'):
            p.rollback_transaction(self.root,r,receipt)
        self.assertEqual(before,self.snapshot_tree(self.root))
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle),str(receipt))
            self.assertEqual(refused.returncode,1)
            out=json.loads(refused.stdout)
            self.assertEqual(out['status'],'recovery_needed')
            self.assertIn('recover',json.dumps(out))
            self.assertEqual(before,self.snapshot_tree(self.root))
    def test_apply_and_rollback_refuse_missing_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bundle=self.root/'bundle.json';bundle.write_text(json.dumps(r))
        receipt=self.root/'missing-receipt.json'
        before=self.snapshot_tree(self.root)
        with self.assertRaisesRegex(ValueError,'refusing apply: review receipt missing'):
            p.apply_receipt_transaction(self.root,r,receipt)
        with self.assertRaisesRegex(ValueError,'refusing rollback: review receipt missing'):
            p.rollback_transaction(self.root,r,receipt)
        self.assertFalse(receipt.exists())
        self.assertEqual(before,self.snapshot_tree(self.root))
        for command in ('apply','rollback'):
            refused=self.cli(command,str(self.root),str(bundle),str(receipt))
            self.assertEqual(refused.returncode,1)
            out=json.loads(refused.stdout)
            self.assertEqual(out['status'],'refused')
            self.assertIn('review receipt missing',out['error'])
            self.assertEqual(before,self.snapshot_tree(self.root))
    def cli(self,*args):
        return subprocess.run([sys.executable,'-B',str(Path(p.__file__)),*args],capture_output=True,text=True)
    def test_cli_receipt_and_apply_are_separate(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bundle=self.root/'bundle.json';bundle.write_text(json.dumps(r))
        receipt=self.root/'receipt.json'
        before={f:(self.root/f).read_bytes() for f in files}
        made=self.cli('receipt',str(self.root),str(bundle),str(receipt))
        self.assertEqual(made.returncode,0,made.stdout+made.stderr)
        saved=json.loads(receipt.read_text())
        self.assertEqual(saved['verdict'],'apply_ready')
        self.assertEqual(saved['patch_sha256'],r['patch_sha256'])
        self.assertTrue(saved['reason'])
        self.assertEqual(before,{f:(self.root/f).read_bytes() for f in files})
        applied=self.cli('apply',str(self.root),str(bundle),str(receipt))
        self.assertEqual(applied.returncode,0,applied.stdout+applied.stderr)
        result=json.loads(applied.stdout)
        self.assertEqual((result['status'],result['live_edits']),('applied',1))
        self.assertEqual(p.sha((self.root/files[0]).read_bytes()),r['files'][0]['candidate_sha256'])
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
        self.assertFalse(p.recovery_status(self.root)['recovery_needed'])
    def test_cli_apply_refuses_stale_receipt(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bundle=self.root/'bundle.json';bundle.write_text(json.dumps(r))
        receipt=self.root/'receipt.json'
        self.assertEqual(self.cli('receipt',str(self.root),str(bundle),str(receipt)).returncode,0)
        (self.root/'app.py').write_text('pass\n')
        before={f:(self.root/f).read_bytes() for f in files}
        refused=self.cli('apply',str(self.root),str(bundle),str(receipt))
        self.assertEqual(refused.returncode,1)
        self.assertEqual(json.loads(refused.stdout)['status'],'refused')
        self.assertEqual(before,{f:(self.root/f).read_bytes() for f in files})
    def test_transactional_apply_rolls_back_on_failure(self):
        for n in ('a.py','b.py'):
            self.put(n,'def total(values):\n    return sum(valus)\n')
        r=p.plan(self.root,['a.py','b.py'],{'a.py:total':self.cases(),'b.py:total':self.cases()})
        receipt_path=self.root/'receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        before={f:(self.root/f).read_bytes() for f in ('a.py','b.py')}
        real=p._replace_file; calls=[]
        def fail(path,data):
            calls.append(path)
            if len(calls)==2: raise OSError('simulated write failure')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=fail):
            with self.assertRaises(OSError):
                p.apply_receipt_transaction(self.root,r,receipt_path)
        self.assertEqual(before,{f:(self.root/f).read_bytes() for f in ('a.py','b.py')})
        self.assertTrue(p.current(self.root,r))
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def test_transactional_rollback_restores_base(self):
        for n in ('a.py','b.py'):
            self.put(n,'def total(values):\n    return sum(valus)\n')
        orig={f:(self.root/f).read_bytes() for f in ('a.py','b.py')}
        r=p.plan(self.root,['a.py','b.py'],{'a.py:total':self.cases(),'b.py:total':self.cases()})
        receipt_path=self.root/'receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        with self.assertRaisesRegex(ValueError,'refusing rollback: apply_ready'):
            p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual(orig,{f:(self.root/f).read_bytes() for f in ('a.py','b.py')})
        p.apply_receipt_transaction(self.root,r,receipt_path)
        p.save_review_receipt(self.root,r,receipt_path)
        result=p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual((result['status'],result['live_edits']),('rolled_back',2))
        self.assertEqual(orig,{f:(self.root/f).read_bytes() for f in ('a.py','b.py')})
        self.assertTrue(p.current(self.root,r))
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def test_transactional_rollback_rolls_back_on_failure(self):
        for n in ('a.py','b.py'):
            self.put(n,'def total(values):\n    return sum(valus)\n')
        r=p.plan(self.root,['a.py','b.py'],{'a.py:total':self.cases(),'b.py:total':self.cases()})
        receipt_path=self.root/'receipt.json';p.save_review_receipt(self.root,r,receipt_path)
        p.apply_receipt_transaction(self.root,r,receipt_path)
        p.save_review_receipt(self.root,r,receipt_path)
        candidate={f:(self.root/f).read_bytes() for f in ('a.py','b.py')}
        real=p._replace_file; calls=[]
        def fail(path,data):
            calls.append(path)
            if len(calls)==2: raise OSError('simulated rollback failure')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=fail):
            with self.assertRaises(OSError):
                p.rollback_transaction(self.root,r,receipt_path)
        self.assertEqual(candidate,{f:(self.root/f).read_bytes() for f in ('a.py','b.py')})
        self.assertEqual(p.review(self.root,r)['status'],'rollback_ready')
    def test_cli_rollback_restores_base(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bundle=self.root/'bundle.json';bundle.write_text(json.dumps(r))
        receipt=self.root/'receipt.json'
        orig={f:(self.root/f).read_bytes() for f in files}
        self.assertEqual(self.cli('receipt',str(self.root),str(bundle),str(receipt)).returncode,0)
        self.assertEqual(self.cli('apply',str(self.root),str(bundle),str(receipt)).returncode,0)
        rolled=self.cli('rollback',str(self.root),str(bundle),str(receipt))
        self.assertEqual(rolled.returncode,0,rolled.stdout+rolled.stderr)
        self.assertEqual(json.loads(rolled.stdout)['status'],'rolled_back')
        self.assertEqual(orig,{f:(self.root/f).read_bytes() for f in files})
        self.assertEqual(p.review(self.root,r)['status'],'apply_ready')
    def snapshot_tree(self,root):
        return {str(p.relative_to(root)):p.read_bytes() for p in Path(root).rglob('*') if p.is_file()}
    def test_journal_status_clean(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        before=self.snapshot_tree(self.root)
        status=p.journal_status(self.root)
        self.assertEqual(status['status'],'clean')
        self.assertFalse(status['recovery_needed'])
        self.assertFalse(status['recovery_possible'])
        self.assertIsNone(status['direction'])
        self.assertIsNone(status['patch_sha256'])
        self.assertEqual(status['files'],{})
        self.assertIsNone(status['reason'])
        self.assertEqual(status['live_edits'],0)
        cli=self.cli('journal-status',str(self.root))
        self.assertEqual(cli.returncode,0)
        self.assertEqual(json.loads(cli.stdout)['status'],'clean')
        self.assertEqual(before,self.snapshot_tree(self.root))
    def test_journal_status_pending(self):
        root=Path(tempfile.mkdtemp(dir=self.root))
        root,r,receipt=self.two_file_fixture(root)
        real=p._replace_file; calls=[]
        def crash_after(path,data):
            calls.append(path)
            if len(calls)==2: raise Crash('crash')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=crash_after):
            with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
        before=self.snapshot_tree(root)
        status=p.journal_status(root)
        self.assertEqual(status['status'],'pending')
        self.assertTrue(status['recovery_needed'])
        self.assertTrue(status['recovery_possible'])
        self.assertEqual(status['direction'],'apply')
        self.assertEqual(status['patch_sha256'],r['patch_sha256'])
        self.assertEqual(status['files']['a.py']['state'],'after')
        self.assertEqual(status['files']['b.py']['state'],'before')
        self.assertEqual(status['files']['a.py']['before_sha256'],r['revisions']['a.py'])
        self.assertEqual(status['files']['a.py']['after_sha256'],r['files'][0]['candidate_sha256'])
        self.assertIsNone(status['reason'])
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(root))
        cli=self.cli('journal-status',str(root))
        self.assertEqual(cli.returncode,0)
        self.assertEqual(json.loads(cli.stdout)['status'],'pending')
        self.assertEqual(before,self.snapshot_tree(root))
    def test_journal_status_tampered_journal(self):
        root=Path(tempfile.mkdtemp(dir=self.root))
        root,r,receipt=self.two_file_fixture(root)
        real=p._replace_file; calls=[]
        def crash_after(path,data):
            calls.append(path)
            if len(calls)==2: raise Crash('crash')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=crash_after):
            with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
        record=json.loads(p.journal_path(root).read_text())
        record['files']['a.py']['before_sha256']='0'*64
        p.journal_path(root).write_text(json.dumps(record))
        before=self.snapshot_tree(root)
        status=p.journal_status(root)
        self.assertEqual(status['status'],'refused')
        self.assertTrue(status['recovery_needed'])
        self.assertFalse(status['recovery_possible'])
        self.assertEqual(status['reason'],'invalid transaction journal')
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(root))
        cli=self.cli('journal-status',str(root))
        self.assertEqual(cli.returncode,1)
        self.assertEqual(json.loads(cli.stdout)['reason'],'invalid transaction journal')
        self.assertEqual(before,self.snapshot_tree(root))
    def test_journal_status_unmatched_file(self):
        root=Path(tempfile.mkdtemp(dir=self.root))
        root,r,receipt=self.two_file_fixture(root)
        real=p._replace_file; calls=[]
        def crash_after(path,data):
            calls.append(path)
            if len(calls)==2: raise Crash('crash')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=crash_after):
            with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
        (root/'b.py').write_text('broken\n')
        before=self.snapshot_tree(root)
        status=p.journal_status(root)
        self.assertEqual(status['status'],'refused')
        self.assertTrue(status['recovery_needed'])
        self.assertFalse(status['recovery_possible'])
        self.assertEqual(status['direction'],'apply')
        self.assertEqual(status['patch_sha256'],r['patch_sha256'])
        self.assertEqual(status['files']['a.py']['state'],'after')
        self.assertEqual(status['files']['b.py']['state'],'unmatched')
        self.assertEqual(status['reason'],'refusing recovery: unmatched file b.py')
        self.assertEqual(status['live_edits'],0)
        self.assertEqual(before,self.snapshot_tree(root))
        cli=self.cli('journal-status',str(root))
        self.assertEqual(cli.returncode,1)
        self.assertEqual(json.loads(cli.stdout)['reason'],'refusing recovery: unmatched file b.py')
        self.assertEqual(before,self.snapshot_tree(root))
    def test_recovery_after_apply_crash_stages(self):
        for stage in ('before_first_write','after_first_write','after_all_writes'):
            with self.subTest(stage=stage):
                root=Path(tempfile.mkdtemp(dir=self.root))
                root,r,receipt=self.two_file_fixture(root)
                base={n:(root/n).read_bytes() for n in ('a.py','b.py')}
                real=p._replace_file
                if stage=='after_all_writes':
                    with patch.object(p,'_remove_journal',side_effect=Crash('crash')):
                        with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
                else:
                    calls=[]
                    def crash_after(path,data):
                        calls.append(path)
                        if stage=='before_first_write' or len(calls)==2: raise Crash('crash')
                        return real(path,data)
                    with patch.object(p,'_replace_file',side_effect=crash_after):
                        with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
                self.assertTrue(p.journal_path(root).is_file())
                self.assertEqual(p.recovery_status(root),dict(recovery_needed=True,status='recovery_needed'))
                result=p.recover_transaction(root)
                self.assertEqual((result['status'],result['direction']),('recovered','apply'))
                self.assertEqual(base,{n:(root/n).read_bytes() for n in ('a.py','b.py')})
                self.assertFalse(p.recovery_status(root)['recovery_needed'])
                self.assertTrue(p.current(root,r))
                self.assertEqual(p.review(root,r)['status'],'apply_ready')
    def test_recovery_after_rollback_crash_stages(self):
        for stage in ('before_first_write','after_first_write','after_all_writes'):
            with self.subTest(stage=stage):
                root=Path(tempfile.mkdtemp(dir=self.root))
                root,r,receipt=self.two_file_fixture(root)
                base={n:(root/n).read_bytes() for n in ('a.py','b.py')}
                p.apply_receipt_transaction(root,r,receipt)
                p.save_review_receipt(root,r,receipt)
                candidate={n:(root/n).read_bytes() for n in ('a.py','b.py')}
                real=p._replace_file
                if stage=='after_all_writes':
                    with patch.object(p,'_remove_journal',side_effect=Crash('crash')):
                        with self.assertRaises(Crash): p.rollback_transaction(root,r,receipt)
                else:
                    calls=[]
                    def crash_after(path,data):
                        calls.append(path)
                        if stage=='before_first_write' or len(calls)==2: raise Crash('crash')
                        return real(path,data)
                    with patch.object(p,'_replace_file',side_effect=crash_after):
                        with self.assertRaises(Crash): p.rollback_transaction(root,r,receipt)
                self.assertTrue(p.journal_path(root).is_file())
                result=p.recover_transaction(root)
                self.assertEqual((result['status'],result['direction']),('recovered','rollback'))
                self.assertEqual(candidate,{n:(root/n).read_bytes() for n in ('a.py','b.py')})
                self.assertEqual(p.review(root,r)['status'],'rollback_ready')
                p.rollback_transaction(root,r,receipt)
                self.assertEqual(base,{n:(root/n).read_bytes() for n in ('a.py','b.py')})
    def test_recovery_refuses_unmatched_or_invalid_journal(self):
        root=Path(tempfile.mkdtemp(dir=self.root))
        root,r,receipt=self.two_file_fixture(root)
        real=p._replace_file; calls=[]
        def crash_after(path,data):
            calls.append(path)
            if len(calls)==2: raise Crash('crash')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=crash_after):
            with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
        (root/'b.py').write_text('broken\n')
        snapshot={n:(root/n).read_bytes() for n in ('a.py','b.py')}
        with self.assertRaisesRegex(ValueError,'refusing recovery: unmatched file'):
            p.recover_transaction(root)
        self.assertEqual(snapshot,{n:(root/n).read_bytes() for n in ('a.py','b.py')})
        self.assertTrue(p.journal_path(root).is_file())
        (root/'b.py').write_text('def total(values):\n    return sum(valus)\n')
        record=json.loads(p.journal_path(root).read_text())
        record['files']['a.py']['before_sha256']='0'*64
        p.journal_path(root).write_text(json.dumps(record))
        snapshot={n:(root/n).read_bytes() for n in ('a.py','b.py')}
        with self.assertRaisesRegex(ValueError,'invalid transaction journal'):
            p.recover_transaction(root)
        self.assertEqual(snapshot,{n:(root/n).read_bytes() for n in ('a.py','b.py')})
        self.assertEqual(p.recovery_status(root)['status'],'invalid_journal')
    def test_cli_reports_recovery_and_recovers(self):
        root=Path(tempfile.mkdtemp(dir=self.root))
        root,r,receipt=self.two_file_fixture(root)
        bundle=root/'bundle.json';bundle.write_text(json.dumps(r))
        base={n:(root/n).read_bytes() for n in ('a.py','b.py')}
        real=p._replace_file; calls=[]
        def crash_after(path,data):
            calls.append(path)
            if len(calls)==2: raise Crash('crash')
            return real(path,data)
        with patch.object(p,'_replace_file',side_effect=crash_after):
            with self.assertRaises(Crash): p.apply_receipt_transaction(root,r,receipt)
        mixed={n:(root/n).read_bytes() for n in ('a.py','b.py')}
        for args in (('apply',str(root),str(bundle),str(receipt)),
                     ('review',str(root),str(bundle)),
                     ('rollback',str(root),str(bundle),str(receipt))):
            refused=self.cli(*args)
            self.assertEqual(refused.returncode,1,args)
            self.assertEqual(json.loads(refused.stdout)['status'],'recovery_needed',args)
        self.assertEqual(mixed,{n:(root/n).read_bytes() for n in ('a.py','b.py')})
        recovered=self.cli('recover',str(root))
        self.assertEqual(recovered.returncode,0,recovered.stdout+recovered.stderr)
        self.assertEqual(json.loads(recovered.stdout)['status'],'recovered')
        self.assertEqual(base,{n:(root/n).read_bytes() for n in ('a.py','b.py')})
        applied=self.cli('apply',str(root),str(bundle),str(receipt))
        self.assertEqual(applied.returncode,0,applied.stdout+applied.stderr)
        self.assertEqual(p.review(root,r)['status'],'rollback_ready')
    def test_git_apply_fixture(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        original=(self.root/files[0]).read_bytes()
        subprocess.run(['git','init','-q'],cwd=self.root,check=True)
        subprocess.run(['git','apply','--check','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        subprocess.run(['git','apply','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        self.assertEqual(p.sha((self.root/files[0]).read_bytes()),r['files'][0]['candidate_sha256'])
        self.assertFalse(p.current(self.root,r))
        subprocess.run(['git','apply','-R','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        self.assertEqual((self.root/files[0]).read_bytes(),original)
        self.assertTrue(p.current(self.root,r))
    def test_no_final_newline(self):
        self.put('a.py','def total(values):\n    return sum(valus)')
        r=p.plan(self.root,['a.py'],{'a.py:total':self.cases()})
        self.assertIn('No newline at end of file',r['patch'])
        self.assertTrue(p.current(self.root,r))
        subprocess.run(['git','init','-q'],cwd=self.root,check=True)
        subprocess.run(['git','apply','--check','-'],cwd=self.root,input=r['patch'].encode(),check=True)
    def test_ed25519_receipt_signs_with_private_and_verifies_with_public_key_only(self):
        import ed25519_98 as ed25519
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        bundle=self.root/'bundle.json';bundle.write_text(json.dumps(r))
        receipt=self.root/'receipt.json'
        priv=self.root/'ed-review.key';seed=b'K'*32
        ed25519.write_private_key(priv,seed)
        pub=ed25519.public_key_path(priv)
        self.assertFalse(pub.exists())
        self.assertEqual(priv.stat().st_mode & 0o777,0o600)
        saved=p.save_review_receipt(self.root,r,receipt,key_path=priv)
        self.assertTrue(pub.is_file())
        expected=p.sha(ed25519.public_from_seed(seed))
        self.assertEqual(saved['signature_algorithm'],'ed25519')
        self.assertEqual(saved['key_id'],expected)
        self.assertEqual(len(saved['signature']),128)
        self.assertEqual(priv.stat().st_mode & 0o777,0o600)
        self.assertEqual(p.load_review_receipt(receipt,public_key_path=pub),saved)
        self.assertEqual(p.load_review_receipt(receipt,key_path=pub),saved)
        raw=json.dumps(saved)
        self.assertNotIn(seed.hex(),raw)
        self.assertNotIn(str(priv),raw)
        status=p.receipt_status(self.root,r,receipt,public_key_path=pub,require_signed=True)
        self.assertEqual(status['status'],'valid')
        self.assertEqual(status['signature_status'],'valid')
        self.assertTrue(status['signed'])
        self.assertEqual(status['signature_algorithm'],'ed25519')
        self.assertEqual(status['key_id'],expected)
        self.assertEqual(status['key_permission_status'],'not_applicable')
        made=self.cli('receipt-status',str(self.root),str(bundle),str(receipt),
                      '--public-key',str(pub),'--require-signed')
        self.assertEqual(made.returncode,0,made.stdout+made.stderr)
        out=json.loads(made.stdout)
        self.assertEqual(out['signature_algorithm'],'ed25519')
        self.assertEqual(out['key_id'],expected)
        wrong=ed25519.generate_keypair(self.root/'wrong-ed.key')
        wrong_pub=Path(wrong['public_key'])
        refused=p.receipt_status(self.root,r,receipt,public_key_path=wrong_pub,require_signed=True)
        self.assertEqual(refused['status'],'refused')
        self.assertEqual(refused['signature_status'],'invalid')
        self.assertEqual(refused['signature_reason'],'receipt signature invalid')
        self.assertEqual(refused['signature_algorithm'],'ed25519')
        self.assertEqual(refused['key_id'],expected)
        with self.assertRaisesRegex(ValueError,'receipt signature invalid'):
            p.load_review_receipt(receipt,public_key_path=wrong_pub,require_signed=True)
        for mode,phrase in ((0o640,'group can read or write'),(0o604,'other users can read or write')):
            loose=self.root/f'loose-{mode:o}.key'
            ed25519.write_private_key(loose,seed)
            loose.chmod(mode)
            with self.assertRaisesRegex(ValueError,phrase):
                p.review_receipt(self.root,r,key_path=loose)
            loose_status=p.receipt_status(self.root,r,receipt,key_path=loose,require_signed=True)
            self.assertEqual(loose_status['signature_status'],'key_permissions')
            self.assertIn(phrase,loose_status['signature_reason'])
    def test_ed25519_rejects_small_order_identity_key_and_noncanonical_points(self):
        import ed25519_98 as ed25519
        public=b"\x01"+b"\x00"*31
        signature=ed25519._encode_point(ed25519.B)+(1).to_bytes(32,"little")
        for message in (b"a",b"b",b""):
            self.assertFalse(ed25519.verify(public,message,signature))
        seed=b"S"*32
        real_public=ed25519.public_from_seed(seed)
        self.assertTrue(ed25519.verify(real_public,b"hello",ed25519.sign(seed,b"hello")))
        self.assertFalse(ed25519.verify(real_public,b"wrong",ed25519.sign(seed,b"hello")))
        self.assertFalse(ed25519.verify(real_public,b"hello",ed25519.sign(seed,b"hello")[:-1]+b"\x00"))

    def test_signing_does_not_rewrite_matching_public_sidecar_or_need_writable_key_dir(self):
        import os,ed25519_98 as ed25519
        keydir=self.root/"sidecar-keys";keydir.mkdir(mode=0o700)
        key=keydir/"review.key";seed=b"P"*32
        ed25519.write_private_key(key,seed)
        public=ed25519.public_from_seed(seed)
        pub=ed25519.write_public_key_beside(key,public)
        os.utime(pub,(1000000000,1000000000))
        before=pub.stat().st_mtime_ns
        first=p.read_key_material(key_path=key,for_signing=True)
        self.assertTrue(first.get("ok"),first)
        self.assertEqual(pub.stat().st_mtime_ns,before)
        keydir.chmod(0o500)
        try:
            second=p.read_key_material(key_path=key,for_signing=True)
        finally:
            keydir.chmod(0o700)
        self.assertTrue(second.get("ok"),second)
        self.assertEqual(pub.stat().st_mtime_ns,before)
