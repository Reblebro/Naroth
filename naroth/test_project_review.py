import hashlib
import http.client
import io
import json
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from project_review import assess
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
    def test_compatibility_only(self):
        r = assess('anubis', 'ok', {'kinds': {'missing_dependency': 2, 'unimplemented': 0, 'exception': 0}})
        self.assertEqual(r['engine'], 'project-review-v1')
        self.assertEqual(r['priority'], 'investigate')
        self.assertEqual(r['finding'], 'The compatibility layer reports unresolved dependencies or APIs. Their runtime impact is not yet established.')
        self.assertEqual(r['evidence'], '0 low-address faults; 2 missing dependencies; 0 unimplemented methods; 0 exceptions.')
        self.assertEqual(r['evidence_needed'], 'Method or class identifiers and a matching source revision.')
    def test_missing(self):
        self.assertEqual(assess('scale-build', 'missing')['priority'], 'blocked')
    def test_revision_mismatch(self):
        r = assess('scale-build', 'ok', {'reported_exit_code': 0, 'head': 'a'*40}, 'b'*40)
        self.assertIn('differ', r['evidence'])
        self.assertEqual(r['finding'], 'A successful exit was reported, but gameplay and compiled source identity are not established.')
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

    def test_local_health_reports_local_service_states(self):
        status = room.local_health()
        self.assertEqual(set(status), {'Website','Mailbox timer','Activity timer','Anubis bridge','Last GitHub mailbox attempt','Dropbox'})
        for key in ('Website','Mailbox timer','Activity timer','Anubis bridge'):
            self.assertIsInstance(status[key],str)
            self.assertTrue(status[key])
        self.assertIsInstance(status['Last GitHub mailbox attempt'],str)
        self.assertIn(status['Dropbox'],{'Up to date (local client)','Syncing (local client)','Not running','Local status unconfirmed','Local status unavailable'})
    def test_serve_loopback_routes_and_read_only_mailbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);folder=base/'mailbox';folder.mkdir();db=base/'state'/'room.sqlite'
            raw=json.dumps({'format':'seth-inbox-v1','requests':[{'id':'one','action':'ping'}]}).encode()
            mailbox.publish(folder,mailbox.respond(raw,folder))
            before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
            holder={};stop={};out=io.StringIO();errors=[]
            class StopServe(Exception): pass
            original=room.HTTPServer
            class Capture(original):
                def __init__(self,addr,handler):
                    super().__init__(addr,handler);holder['server']=self
                def handle_request(self):
                    if stop.get('value'):raise StopServe
                    self.timeout=.05
                    return super().handle_request()
            def request(method,path,headers=None):
                conn=http.client.HTTPConnection('127.0.0.1',holder['server'].server_port,timeout=5)
                try:
                    conn.request(method,path,headers=headers or {});resp=conn.getresponse()
                    return resp.status,resp.read(),dict(resp.getheaders())
                finally:conn.close()
            def run():
                try:
                    with redirect_stdout(out):room.serve(folder,db,0)
                except StopServe:pass
                except BaseException as e:errors.append(e)
            with patch.object(room,'HTTPServer',Capture):
                thread=threading.Thread(target=run,daemon=True);thread.start()
                deadline=time.time()+3
                while 'server' not in holder and time.time()<deadline:time.sleep(.01)
                self.assertIn('server',holder)
                try:
                    status,body,headers=request('GET','/')
                    self.assertEqual(status,200)
                    page=body.decode()
                    self.assertIn('SETH / Waypoint workspace',page)
                    self.assertIn('Handshake: ok',page)
                    self.assertIn('http-equiv="refresh"',page)
                    self.assertEqual(headers['Content-Type'],'text/html; charset=utf-8')
                    self.assertEqual(headers['Cache-Control'],'no-store')
                    self.assertIn("default-src 'none'",headers['Content-Security-Policy'])
                    status,body,_=request('GET','/?history=1')
                    self.assertEqual(status,200)
                    self.assertNotIn('http-equiv="refresh"',body.decode())
                    status,body,_=request('GET','/history.json')
                    self.assertEqual(status,200)
                    data=json.loads(body)
                    self.assertEqual(len(data['history']),1)
                    self.assertEqual(data['history'][0]['messages'],[['Seth mailbox','Handshake: ok']])
                    self.assertTrue(data['status'].startswith('Receipt readable'))
                    self.assertIn('Website',data['health'])
                    status,body,_=request('GET','/status.json')
                    self.assertEqual(status,200)
                    status_data=json.loads(body)
                    self.assertNotIn('history',status_data)
                    self.assertEqual(status_data['status'],data['status'])
                    self.assertEqual(request('GET','/unknown')[0],404)
                    self.assertEqual(request('GET','/',{'Host':'example.org'})[0],403)
                    self.assertEqual(request('POST','/history.json')[0],501)
                    after={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
                    self.assertEqual(before,after)
                    with sqlite3.connect(db) as conn:
                        self.assertEqual(conn.execute('SELECT COUNT(*) FROM room').fetchone()[0],1)
                    self.assertIn(f'Collaboration room: http://127.0.0.1:{holder["server"].server_port}/',out.getvalue())
                finally:
                    stop['value']=True;thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors,[])
    def test_main_loopback_server_and_port_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);folder=base/'mailbox';folder.mkdir();db=base/'state'/'room.sqlite'
            holder={};stop={};out=io.StringIO();errors=[]
            class StopServe(Exception): pass
            original=room.HTTPServer
            class Capture(original):
                def __init__(self,addr,handler):
                    super().__init__(addr,handler);holder['server']=self
                def handle_request(self):
                    if stop.get('value'):raise StopServe
                    self.timeout=.05
                    return super().handle_request()
            with socket.socket() as s:
                s.bind(('127.0.0.1',0));port=s.getsockname()[1]
            argv=['collaboration_room.py','--folder',str(folder),'--db',str(db),'--port',str(port)]
            def run():
                try:
                    with redirect_stdout(out):room.main()
                except StopServe:pass
                except BaseException as e:errors.append(e)
            with patch.object(room,'HTTPServer',Capture),patch.object(sys,'argv',argv):
                thread=threading.Thread(target=run,daemon=True);thread.start()
                deadline=time.time()+3
                while 'server' not in holder and time.time()<deadline:time.sleep(.01)
                self.assertIn('server',holder)
                try:
                    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
                    try:
                        conn.request('GET','/status.json');resp=conn.getresponse();body=resp.read()
                    finally:conn.close()
                    self.assertEqual(resp.status,200)
                    data=json.loads(body)
                    self.assertEqual(data['status'],'Waiting for a receipt')
                    self.assertIn('health',data)
                    self.assertIn(f'http://127.0.0.1:{port}/',out.getvalue())
                finally:
                    stop['value']=True;thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors,[])
            err=io.StringIO()
            with patch.object(sys,'argv',['collaboration_room.py','--folder',str(folder),'--db',str(db),'--port','80']),patch.object(sys,'stderr',err):
                with self.assertRaises(SystemExit) as raised:room.main()
            self.assertEqual(raised.exception.code,2)
            self.assertIn('port must be between 1024 and 65535',err.getvalue())

if __name__ == '__main__': unittest.main()
