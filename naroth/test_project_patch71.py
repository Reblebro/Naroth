import io
import json
import sys
import tempfile
import unittest
import subprocess
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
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
    def test_duplicate_basename_rejected(self):
        self.put('a/util.py','def f(): return 1\n')
        self.put('b/util.py','def f(): return 2\n')
        with self.assertRaises(ValueError):
            p.scoped_paths(self.root,['a/util.py','b/util.py'])
    def test_git_apply_fixture(self):
        files,spec=self.setup();r=p.plan(self.root,files,spec)
        subprocess.run(['git','init','-q'],cwd=self.root,check=True)
        subprocess.run(['git','apply','--check','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        subprocess.run(['git','apply','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        self.assertEqual(p.sha((self.root/files[0]).read_bytes()),r['files'][0]['candidate_sha256'])
        self.assertFalse(p.current(self.root,r))
    def test_no_final_newline(self):
        self.put('a.py','def total(values):\n    return sum(valus)')
        r=p.plan(self.root,['a.py'],{'a.py:total':self.cases()})
        subprocess.run(['git','init','-q'],cwd=self.root,check=True)
        subprocess.run(['git','apply','--check','-'],cwd=self.root,input=r['patch'].encode(),check=True)
        self.assertIn('No newline at end of file',r['patch'])
    def test_cli_plan_and_check_bundle(self):
        files,spec=self.setup()
        spec_path=self.root/'spec.json';spec_path.write_text(json.dumps(spec))
        out=io.StringIO()
        with patch.object(sys,'argv',['project_patch71.py','plan',str(self.root),str(spec_path),files[0],files[1]]),redirect_stdout(out):
            rc=p.main()
        self.assertEqual(rc,0)
        bundle=json.loads(out.getvalue())
        self.assertEqual(bundle['format'],'seth-patch-bundle-v1')
        self.assertIn('+    return sum(values)',bundle['patch'])
        bundle_path=self.root/'bundle.json';bundle_path.write_text(out.getvalue())
        out=io.StringIO()
        with patch.object(sys,'argv',['project_patch71.py','check',str(self.root),str(bundle_path)]),redirect_stdout(out):
            rc=p.main()
        self.assertEqual(rc,0)
        self.assertEqual(json.loads(out.getvalue())['current'],True)
