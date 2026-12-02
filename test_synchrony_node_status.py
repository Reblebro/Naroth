import subprocess
import tempfile
import unittest
from pathlib import Path
from perpetuity import verify as v
from perpetuity import synchrony_node_status as n


class NodeStatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.key=self.root/"status-private.pem"
        subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(self.key)],check=True)
        self.pub=subprocess.check_output(["/usr/bin/openssl","pkey","-in",str(self.key),"-pubout"])
        self.node=v.sha(self.pub);self.challenge="a"*64;self.now=1000
        slot="slot-402-"+"b"*64
        self.update=dict(format="naroth-node-update-v1",phase="healthy",checked=999,active=slot,
                         process_live=True,ready=True,model_sha256="secret-model",private_path="/secret")
        self.dev=dict(format="naroth-node-development-v1",phase="candidate_ready",checked=999,
                      active=slot,runtime_live=True,candidate="c"*64,task="private-task",
                      reason="/private/owner/path",worker_pid=9999)
    def project(self,update=None,dev=None,**kw):
        args=dict(node=self.node,challenge=self.challenge,now=self.now)
        return n.project(self.update if update is None else update,self.dev if dev is None else dev,**(args|kw))
    def verify(self,raw,sig,**kw):
        args=dict(expected_node=self.node,expected_challenge=self.challenge,now=self.now)
        return n.verify(raw,sig,self.pub,**(args|kw))
    def test_signed_read_only_status(self):
        record=self.project()
        raw,sig=n.sign(record,self.key,self.pub,self.now)
        self.assertEqual(self.verify(raw,sig),record)
        self.assertEqual(record["active_sequence"],402)
        self.assertTrue(record["candidate_pending"])
        self.assertFalse(record["production_authorized"])
        for secret in (b"secret",b"private-task",b"owner/path",b"9999",b"slot-402",b"c"*64):
            self.assertNotIn(secret,raw)
    def test_stale_and_mismatched_local_state(self):
        for changes in ({"checked":0},{"active":"not a slot"},{"ready":False},{"process_live":False}):
            with self.subTest(changes=changes):
                record=self.project(update=self.update|changes)
                self.assertFalse(record["candidate_pending"])
        record=self.project(dev=self.dev|{"active":"slot-401-"+"d"*64})
        self.assertEqual(record["development_phase"],"stale")
        self.assertFalse(record["candidate_pending"])
        self.assertEqual(self.project(update=self.update|{"phase":"/sensitive/path"})["update_phase"],"unknown")
    def test_wrong_nonce_time_key_and_tamper(self):
        raw,sig=n.sign(self.project(),self.key,self.pub,self.now)
        for kw in ({"expected_challenge":"d"*64},{"expected_node":"d"*64},
                   {"now":self.now-1},{"now":self.now+30}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.verify(raw,sig,**kw)
        for data,signature in ((raw+b" ",sig),(raw,b"\0"*64),
                 (v.canon(self.project()|{"active_sequence":403}),sig)):
            with self.subTest(data=data),self.assertRaises(ValueError):self.verify(data,signature)
    def test_authority_and_schema_refused(self):
        for change in ({"production_authorized":True},{"read_only":False},{"command":"activate"},
                       {"runtime_live":False},{"candidate_pending":True,"ready":False},
                       {"update_phase":"/private"}, {"active_sequence":True}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                n.sign(self.project()|change,self.key,self.pub,self.now)
    def test_private_key_mismatch(self):
        another=self.root/"another.pem"
        subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(another)],check=True)
        with self.assertRaises(ValueError):
            n.sign(self.project(),another,self.pub,self.now)

if __name__=="__main__":unittest.main()
