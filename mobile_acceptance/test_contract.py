"""Owner-held acceptance harness, outside ios-companion candidate editing scope.

This tests an explicitly approved source tree. Untrusted experimental candidate
code must run only in the configured isolated test environment, never as a
fallback on the owner workstation.
"""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

MOBILE=Path(__file__).resolve().parents[1]/'ios-companion'
sys.path.insert(0,str(MOBILE))
import server
import monitor
import updater

class TrustedContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        host=monitor.Monitor(Path(cls.tmp.name)/'private',lambda _: (None,None,None),lambda:None,lambda:[])
        cls.queue=monitor.MobileDevQueue(host)
        cls.prior=server.DEV_QUEUE
        server.DEV_QUEUE=cls.queue
        cls.web=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.web.auth_token='trusted-test-token-0123456789012345'
        cls.thread=threading.Thread(target=cls.web.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.web.shutdown();cls.web.server_close();cls.thread.join(timeout=3)
        server.DEV_QUEUE=cls.prior;cls.tmp.cleanup()
    def call(self,method,path,data=None,authorized=True):
        conn=http.client.HTTPConnection('127.0.0.1',self.web.server_port,timeout=4)
        headers={'Content-Type':'application/json'}
        if authorized:headers['Authorization']='Bearer '+self.web.auth_token
        conn.request(method,path,json.dumps(data) if data is not None else None,headers)
        r=conn.getresponse();code=r.status;body=json.loads(r.read());conn.close()
        return code,body
    def test_durable_request_id_prevents_reexecution(self):
        rid='1'*32
        self.assertEqual(self.call('POST','/api/dev/task',{'request_id':rid,'kind':'inspect_mobile_source'})[0],202)
        self.assertTrue(self.call('POST','/api/dev/task',{'request_id':rid,'kind':'inspect_mobile_source'})[1]['duplicate'])
        self.assertEqual(len([t for t in self.queue.list_recent(20) if t['request_id']==rid]),1)
        self.assertEqual(self.call('POST','/api/dev/task',{'request_id':rid,'kind':'observe_self_development'})[0],400)
    def test_rejects_sensitive_and_executable_payloads(self):
        examples=[{'request_id':'2'*32,'kind':'shell'},
                  {'request_id':'3'*32,'kind':'inspect_mobile_source','message':'read private conversations'},
                  {'request_id':'4'*32,'kind':'run_selfdev'},
                  {'request_id':'5'*32,'kind':'inspect_mobile_source','path':'/etc/passwd'}]
        for e in examples:
            self.assertEqual(self.call('POST','/api/dev/task',e)[0],400)
    def test_auth_and_readiness_are_not_equated_to_reasoning(self):
        self.assertEqual(self.call('GET','/api/dev/status',authorized=False)[0],401)
        code,doc=self.call('GET','/api/dev/status')
        self.assertEqual(code,200)
        self.assertEqual(doc['connection'],'authenticated_http_not_inference')
        self.assertFalse(doc['capabilities']['automatic_model_generation'])
        self.assertFalse(doc['capabilities']['candidate_execution'])
    def test_integrity_inventory_bound_to_runtime_bytes(self):
        report=updater.inspect_source(MOBILE)
        hashes={e['file']:e['sha256'] for e in report['files']}
        self.assertEqual(hashes,updater.verify_manifest((MOBILE/updater.MANIFEST).read_bytes())['files'])
        self.assertFalse(report['candidate_approved'])
    def test_cancel_only_prior_to_processing(self):
        rid='6'*32
        self.call('POST','/api/dev/task',{'request_id':rid,'kind':'inspect_mobile_source'})
        code,doc=self.call('POST','/api/dev/cancel',{'request_id':rid})
        self.assertEqual(code,200);self.assertEqual(doc['state'],'cancelled')
        self.assertEqual(self.call('GET','/api/dev/task?id='+rid)[1]['state'],'cancelled')

if __name__=='__main__':unittest.main()
