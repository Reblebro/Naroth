import json
import tempfile
import unittest
import subprocess
from pathlib import Path
import project_patch71 as p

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
