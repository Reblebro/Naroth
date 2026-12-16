import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
import unittest
from unittest.mock import patch
import crash_frames as cf
import project_logs as pl

class CrashFramesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
    def write(self,name,text):
        p=self.root/name
        p.write_text(text)
        return p
    def test_native_parser(self):
        self.assertEqual(cf.frame('#00 pc 00001ABC /lib/libunity.so (Start+4) (BuildId: AABBCCDD)'),dict(index=0,relative_pc='0x1abc',module='/lib/libunity.so',build_id='aabbccdd'))
    def test_no_absolute_addresses(self):
        self.assertIsNone(cf.frame('#00 0x00001abc /lib/libunity.so'))
    def test_invalid_build_id(self):
        self.assertIsNone(cf.frame('#00 pc 00001abc /lib/libunity.so (BuildId: nope)'))
    def test_multiple_build_ids(self):
        self.assertIsNone(cf.frame('#00 pc 00001abc /lib/libunity.so (BuildId: aabbccdd) (BuildId: 11223344)'))
    def test_counts_first_last_and_top(self):
        p=self.write('a','11-28 18:00:00.123 11 22 F DEBUG: #00 pc 00001abc /lib/libunity.so\nnoise\n#03 pc 00001ABC /lib/libunity.so\n')
        r=cf.read(p)['native_frames']; x=r['frames'][0]
        self.assertEqual((x['count'],x['top_frame_count'],x['first_line'],x['last_line']),(2,1,1,3))
        self.assertEqual(r['modules'],[dict(module='/lib/libunity.so',count=2)])
    def test_changed_frame_same_headline(self):
        a=self.write('a','Fatal signal 11\n#00 pc 00001abc /lib/libunity.so\n')
        b=self.write('b','Fatal signal 11\n#00 pc 00002abc /lib/libunity.so\n')
        r=cf.report(b,a)
        self.assertEqual(r['comparison']['changes'][0]['status'],'unchanged')
        self.assertEqual({x['status'] for x in r['frame_changes']},{'new_in_log','absent_in_log'})
    def test_distinct_module_and_build(self):
        p=self.write('a','#00 pc 00001abc /lib/a.so (BuildId: aabbccdd)\n#00 pc 00001abc /lib/a.so (BuildId: 11223344)\n#00 pc 00001abc /lib/b.so (BuildId: aabbccdd)\n#00 pc 00001abc /lib/a.so\n')
        self.assertEqual(cf.read(p)['native_frames']['unique_frame_signatures'],4)
    def test_unparsed_reconciles(self):
        p=self.write('a','#00 pc 00001abc /lib/a.so\n#00 00001abc /lib/a.so\nat foo()\n')
        r=cf.read(p); n=r['native_frames']
        self.assertEqual(n['parsed_native_frames'],1)
        self.assertEqual(n['unparsed_frame_lines'],2)
        self.assertEqual(r['stack_frame_lines'],n['parsed_native_frames']+n['unparsed_frame_lines'])
    def test_frame_counts_not_limited_by_samples(self):
        p=self.write('a','#00 pc 00001abc /lib/a.so\n'*80)
        r=cf.read(p)
        self.assertEqual(r['native_frames']['frames'][0]['count'],80)
        self.assertEqual(len(r['stack_frame_samples']),32)
    def test_signature_limit(self):
        p=self.write('a','#00 pc 00001abc /lib/a.so\n#00 pc 00002abc /lib/a.so\n')
        with patch.object(cf,'MAX_SIGNATURES',1),self.assertRaises(ValueError):cf.read(p)
    def test_no_regression_base_report(self):
        p=self.write('a','Fatal signal 11\n#00 pc 00001abc /lib/a.so\n')
        r=cf.read(p);r.pop('native_frames')
        self.assertEqual(r,pl.read_log(p))
    def test_expand_user(self):
        self.write('a','error: one\n')
        with patch.dict('os.environ',{'HOME':str(self.root)}):
            self.assertEqual(cf.read('~/a')['matched_lines'],1)
    def test_empty(self):
        p=self.write('a','ready\n');r=cf.report(p,p)
        self.assertEqual(r['frame_changes'],[])
        self.assertEqual(r['current']['native_frames']['parsed_native_frames'],0)
    def test_only_frame_zero_counts_as_top(self):
        p=self.write('top','#00 pc 00001abc /lib/libunity.so\n#01 pc 00001abc /lib/libunity.so\n')
        x=cf.read(p)['native_frames']['frames'][0]
        self.assertEqual((x['count'],x['top_frame_count']),(2,1))
    def test_cli_report_and_input_error(self):
        p=self.write('cli.log','Fatal signal 11\n#00 pc 00001abc /lib/libunity.so\n#01 pc 00002222 /lib/libunity.so\n')
        out=io.StringIO()
        with patch.object(sys,'argv',['crash_frames.py',str(p)]),redirect_stdout(out):
            rc=cf.main()
        self.assertEqual(rc,0)
        result=json.loads(out.getvalue())
        self.assertEqual(result['format'],cf.FORMAT)
        self.assertEqual(result['current']['native_frames']['parsed_native_frames'],2)
        out=io.StringIO()
        with patch.object(sys,'argv',['crash_frames.py',str(self.root/'missing.log')]),redirect_stdout(out):
            rc=cf.main()
        self.assertEqual(rc,2)
        self.assertEqual(json.loads(out.getvalue())['status'],'input_error')
