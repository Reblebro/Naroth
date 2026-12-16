import http.client
import io
import json
import socket
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
import collaboration_dashboard as d
import project_structure as p

class StructureTests(unittest.TestCase):
    def test_owner_and_nested(self):
        r=p.inventory(b'class A:\n def f(self):\n  def inner():\n   return helper()\n  return inner()\n','x.py')
        self.assertEqual([x['name'] for x in r['definitions']],['A','A.f','A.f.inner'])
        self.assertEqual([(x['owner'],x['callee']) for x in r['calls']],[('A.f.inner','helper'),('A.f','inner')])
    def test_header_scope(self):
        r=p.inventory(b'@decorate()\ndef f(x=default()):\n return work(x)\n','x.py')
        self.assertEqual({x['callee']:x['owner'] for x in r['calls']},{'decorate':'<module>','default':'<module>','work':'f'})
    def test_plain_imports_recorded(self):
        r=p.inventory(b'import os\nimport sys as system\nfrom pathlib import Path\n','x.py')
        self.assertEqual(r['status'],'ok')
        self.assertEqual(r['imports'],[
            dict(owner='<module>',module='os',member=None,alias=None,line=1,relative_level=0),
            dict(owner='<module>',module='sys',member=None,alias='system',line=2,relative_level=0),
            dict(owner='<module>',module='pathlib',member='Path',alias=None,line=3,relative_level=0)])
    def test_syntax(self):
        self.assertEqual(p.inventory(b'return 1','x.py')['status'],'syntax_error')
    def test_dynamic_call(self):
        r=p.inventory(b'def f(x):\n return x[0]()\n','x.py')
        self.assertIsNone(r['calls'][0]['callee'])
    def test_no_execution(self):
        r=p.inventory(b'raise RuntimeError("must not run")','x.py')
        self.assertEqual(r['status'],'ok')
    def test_cross_file(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a.py',Path(t)/'b.py'
            a.write_text('from b import helper\nfrom .b import other\ndef f():\n return helper()\n')
            b.write_text('def helper():\n return 1\n')
            r=p.report([a,b]); self.assertEqual(r['totals']['definitions'],2)
            self.assertEqual(r['possible_same_name_import_links'],[dict(source='a.py',possible_target='b.py',line=1,module='b')])
            self.assertNotIn(t,json.dumps(r))
    def test_reject_symlink_and_large(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a.py',Path(t)/'b.py'; a.write_bytes(b'#'* (p.MAX_BYTES+1)); b.symlink_to(a)
            with self.assertRaises(ValueError): p.report([a])
            with self.assertRaises(OSError): p.report([b])
    def test_empty_and_duplicates(self):
        for paths in ([],['a.py','other/a.py']):
            with self.assertRaises(ValueError): p.report(paths)
    def test_cli_reports_files_and_input_errors(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a.py',Path(t)/'b.py'
            a.write_text('import b\n');b.write_text('def f(): return 1\n')
            out=io.StringIO()
            with patch.object(sys,'argv',['project_structure.py',str(a),str(b)]),redirect_stdout(out):
                rc=p.main()
            self.assertEqual(rc,0)
            result=json.loads(out.getvalue())
            self.assertEqual(result['totals'],{'files':2,'parsed':2,'definitions':1,'imports':1,'call_sites':0})
            out=io.StringIO()
            with patch.object(sys,'argv',['project_structure.py',str(a),str(Path(t)/'missing.py')]),redirect_stdout(out):
                rc=p.main()
            self.assertEqual(rc,2)
            self.assertEqual(json.loads(out.getvalue())['status'],'input_error')

class DashboardTests(unittest.TestCase):
    def test_bundle_both(self):
        with tempfile.TemporaryDirectory() as t:
            f,l=Path(t)/'a.py',Path(t)/'a.log'; f.write_text('def f(): return 1'); l.write_text('E/Unity(42): NullReferenceException\n#00 pc 00001234 /libunity.so\n')
            r=d.bundle(l,sources=[f]); self.assertEqual(r['diagnostics']['current']['native_frames']['parsed_native_frames'],1)
            self.assertEqual(r['programming']['totals']['definitions'],1)
    def test_input_requirements(self):
        for args in ({},{'previous':'x'}):
            with self.assertRaises(ValueError): d.bundle(**args)
    def test_html_escape(self):
        raw=b'{"value":"</textarea><script>alert(1)</script>"}'
        r=d.page({},raw).decode(); self.assertIn('&lt;/textarea&gt;',r); self.assertNotIn('<script>',r)
    def test_http_read_only(self):
        data={'scope':'test'}
        with d.server(data,0) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
            try:
                self.assertEqual(server.server_address[0],'127.0.0.1')
                def request(method,path,headers=None):
                    conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                    try:
                        conn.request(method,path,headers=headers or {}); response=conn.getresponse(); return response.status,response.read(),dict(response.getheaders())
                    finally: conn.close()
                self.assertEqual(request('GET','/')[0],200)
                status,body,headers=request('GET','/report.json'); self.assertEqual(status,200); self.assertEqual(json.loads(body),data); self.assertEqual(headers['Cache-Control'],'no-store')
                self.assertEqual(request('GET','/report.json',{'Host':'example.org'})[0],403)
                self.assertEqual(request('GET','/../../etc/passwd')[0],404)
                self.assertEqual(request('POST','/report.json')[0],501)
            finally: server.shutdown(); thread.join(5)
    def test_main_json_and_loopback_server(self):
        with tempfile.TemporaryDirectory() as t:
            log=Path(t)/'a.log';log.write_text('E/Unity(42): NullReferenceException: Object reference not set\n')
            out=io.StringIO()
            with patch.object(sys,'argv',['collaboration_dashboard.py','--log',str(log),'--json']),redirect_stdout(out):
                rc=d.main()
            self.assertEqual(rc,0)
            data=json.loads(out.getvalue())
            self.assertEqual(data['format'],'seth-collaboration-snapshot-v1')
            self.assertGreaterEqual(data['diagnostics']['current']['matched_lines'],1)
            holder={};results=[]
            original=d.server
            def capture(payload,port=8765):
                srv=original(payload,port);holder['server']=srv;return srv
            with socket.socket() as s:
                s.bind(('127.0.0.1',0));port=s.getsockname()[1]
            out=io.StringIO()
            def run():
                try:
                    with redirect_stdout(out):results.append(d.main())
                except BaseException as e:results.append(e)
            with patch.object(d,'server',capture),patch.object(sys,'argv',['collaboration_dashboard.py','--log',str(log),'--port',str(port)]):
                thread=threading.Thread(target=run,daemon=True);thread.start()
                deadline=time.time()+3
                while 'server' not in holder and time.time()<deadline:time.sleep(.01)
                self.assertIn('server',holder)
                try:
                    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
                    try:
                        conn.request('GET','/report.json');response=conn.getresponse();body=response.read()
                    finally:conn.close()
                    self.assertEqual(response.status,200)
                    self.assertEqual(json.loads(body),data)
                    self.assertIn(f'Open http://127.0.0.1:{port}/',out.getvalue())
                finally:
                    holder['server'].shutdown();thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(results,[None])
            out=io.StringIO()
            with patch.object(sys,'argv',['collaboration_dashboard.py','--log',str(log),'--port','80']),redirect_stdout(out):
                self.assertEqual(d.main(),2)
            self.assertIn('Input error: port must be between 1024 and 65535',out.getvalue())

class RunTests(unittest.TestCase):
    def test_order_change(self):
        import crash_frames as c
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a',Path(t)/'b'
            a.write_text('#00 pc 00001111 /lib/a.so\n#01 pc 00002222 /lib/a.so\n#02 pc 00003333 /lib/a.so\n')
            b.write_text('#00 pc 00001111 /lib/a.so\n#01 pc 00003333 /lib/a.so\n#02 pc 00002222 /lib/a.so\n')
            r=c.report(b,a)
            self.assertTrue(all(x['status']=='unchanged' for x in r['frame_changes']))
            self.assertEqual({x['status'] for x in r['run_changes']},{'new_in_log','absent_in_log'})
    def test_run_boundary(self):
        import crash_frames as c
        with tempfile.TemporaryDirectory() as t:
            a=Path(t)/'a';a.write_text('#00 pc 00001111 /lib/a.so\n#01 pc 00002222 /lib/a.so\nnoise\n#02 pc 00003333 /lib/a.so\n#00 pc 00001111 /lib/a.so\n')
            r=c.read(a)['native_frames'];self.assertEqual(r['total_frame_runs'],3)
            self.assertEqual(sum(x['count']*len(x['frame_ids']) for x in r['contiguous_frame_runs']),r['parsed_native_frames'])
    def test_run_repeat(self):
        import crash_frames as c
        with tempfile.TemporaryDirectory() as t:
            a=Path(t)/'a';a.write_text(('#00 pc 00001111 /lib/a.so\n#01 pc 00002222 /lib/a.so\n')*4)
            r=c.read(a)['native_frames'];self.assertEqual(r['total_frame_runs'],4);self.assertEqual(len(r['contiguous_frame_runs']),1)
