import contextlib,hashlib,http.client,io,json,tempfile,time,unittest
from pathlib import Path
import ed25519_98 as ed25519
import self_develop96 as d
import selfdev_evidence97 as e
import selfdev_evidence_share99 as share

class EvidenceShareTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.private={};self.public={};self.key_id={}
        self.make_key("alice",b"A"*32)
        self.make_key("bob",b"B"*32)
        self.server_dir=self.root/"server-data"
        self.server=share.ShareServer(host="127.0.0.1",port=0,
                                      allowed_public_keys=[self.public["alice"],self.public["bob"]],
                                      data_dir=self.server_dir,timestamp_window=60)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.url=self.server.url

    def make_key(self,name,seed):
        priv=self.root/(name+".key")
        ed25519.write_private_key(priv,seed)
        public=ed25519.public_from_seed(seed)
        pub=ed25519.write_public_key_beside(priv,public)
        key_id=hashlib.sha256(public).hexdigest()
        self.private[name]=priv;self.public[name]=pub;self.key_id[name]=key_id
        return priv,pub,key_id

    def make_chain(self,state_name,session_id,receipt_id,key_name):
        state=self.root/state_name;state.mkdir(mode=0o700)
        report=dict(id=session_id,baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=2_000_000_000)
        first=e.write_bundle(state,report,key_path=self.private[key_name],require_signed=True)
        receipt=dict(id=receipt_id,baseline="a"*40,next_baseline="a"*40,
                     status="experimental_rollback",finished_at=2_000_000_001,
                     reverted_experiment=session_id,waypoint_checkpoint=1)
        second=e.write_rollback_record(state,report,receipt,"a"*40,
                                       key_path=self.private[key_name],require_signed=True)
        return state,first,second

    def raw_request(self,method,path,body=b"",headers=None):
        connection=http.client.HTTPConnection("127.0.0.1",self.server.port,timeout=5)
        try:
            connection.request(method,path,body=body if body else None,headers=headers or {})
            response=connection.getresponse()
            data=response.read()
            return response.status,data
        finally:
            connection.close()

    def audit_entries(self,event=None,decision=None,key_id=None,reason=None):
        entries=share.read_audit_entries(self.server.audit_path)
        result=[]
        for entry in entries:
            if event is not None and entry.get("event")!=event:continue
            if decision is not None and entry.get("decision")!=decision:continue
            if key_id is not None and entry.get("key_id")!=key_id:continue
            if reason is not None and entry.get("reason")!=reason:continue
            result.append(entry)
        return result

    def test_signed_publish_and_fetch_and_client_verifies_peer_chain(self):
        state_a,_,_=self.make_chain("state-a","1"*32,"3"*32,"alice")
        state_b,_,_=self.make_chain("state-b","2"*32,"4"*32,"bob")
        bob_bundle=share.export_local_bundle(state_b,self.private["bob"])
        published_b=share.publish_bundle(self.url,self.private["bob"],bob_bundle["bundle"])
        self.assertTrue(published_b["ok"])
        self.assertEqual(published_b["key_id"],self.key_id["bob"])
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["client","--state",str(state_a),"--key",str(self.private["alice"]),
                           "--peer-url",self.url,"--peer-key-id",self.key_id["bob"],
                           "--peer-public-key",str(self.public["bob"])])
        self.assertEqual(rc,0,out.getvalue())
        self.assertIn("EVIDENCE_SHARE ",out.getvalue())
        result=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"],"verified")
        self.assertEqual(result["key_id"],self.key_id["alice"])
        self.assertEqual(result["peer_key_id"],self.key_id["bob"])
        self.assertTrue(result["peer_verified"])
        self.assertEqual(result["peer_chain_status"],"valid")
        self.assertEqual(result["peer_chain_length"],2)
        self.assertEqual(result["peer_record_count"],2)
        self.assertEqual(result["peer_signature_algorithm"],"ed25519")
        self.assertEqual(result["peer_signature_key_id"],self.key_id["bob"])
        self.assertEqual(result["peer_bundle_sha256"],share.sha256_hex(bob_bundle["bundle"]))
        fetched=share.fetch_bundle(self.url,self.private["alice"],self.key_id["bob"])
        self.assertEqual(fetched,bob_bundle["bundle"])
        alice_fetched=share.fetch_bundle(self.url,self.private["bob"],self.key_id["alice"])
        self.assertTrue(alice_fetched.startswith(b"PK"))
        accepted_publish_a=self.audit_entries(event="publish",decision="accepted",
                                              key_id=self.key_id["alice"],reason="accepted_publish")
        accepted_publish_b=self.audit_entries(event="publish",decision="accepted",
                                              key_id=self.key_id["bob"],reason="accepted_publish")
        self.assertTrue(accepted_publish_a)
        self.assertTrue(accepted_publish_b)
        accepted_fetch=self.audit_entries(event="fetch",decision="accepted",
                                          key_id=self.key_id["alice"],reason="accepted_fetch")
        self.assertTrue(any(x.get("target_key_id")==self.key_id["bob"] for x in accepted_fetch))

    def test_unsigned_request_is_refused_and_audited(self):
        status,data=self.raw_request("POST","/publish",b"unsigned-bundle")
        self.assertEqual(status,401)
        payload=json.loads(data)
        self.assertEqual(payload["reason"],"unsigned_request")
        status,data=self.raw_request("GET","/bundle/"+self.key_id["bob"])
        self.assertEqual(status,401)
        self.assertEqual(json.loads(data)["reason"],"unsigned_request")
        refused=self.audit_entries(decision="refused",reason="unsigned_request")
        self.assertGreaterEqual(len(refused),2)
        self.assertTrue(all("key_id" in entry for entry in refused))
        self.assertFalse((self.server.bundle_dir/(self.key_id["alice"]+".bundle")).exists())

    def test_replayed_nonce_is_refused_and_audited(self):
        nonce="0123456789abcdef0123456789abcdef"
        timestamp=int(time.time())
        first=share.publish_bundle(self.url,self.private["alice"],b"replay-bundle",
                                   nonce=nonce,timestamp=timestamp)
        self.assertEqual(first["status"],"accepted")
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(self.url,self.private["alice"],b"replay-bundle",
                                 nonce=nonce,timestamp=timestamp)
        error=caught.exception
        self.assertEqual(error.status,409)
        self.assertEqual(error.reason,"replayed_nonce")
        refused=self.audit_entries(event="publish",decision="refused",
                                   key_id=self.key_id["alice"],reason="replayed_nonce")
        self.assertTrue(refused)
        self.assertEqual(refused[-1].get("nonce"),nonce)

    def test_old_timestamp_is_refused_and_audited(self):
        old_timestamp=int(time.time())-3600
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(self.url,self.private["alice"],b"old-bundle",
                                 timestamp=old_timestamp)
        error=caught.exception
        self.assertEqual(error.status,401)
        self.assertEqual(error.reason,"stale_timestamp")
        refused=self.audit_entries(event="publish",decision="refused",
                                   key_id=self.key_id["alice"],reason="stale_timestamp")
        self.assertTrue(refused)
        self.assertFalse((self.server.bundle_dir/(self.key_id["alice"]+".bundle")).exists())

    def test_unknown_public_key_is_refused_and_audited(self):
        charlie_private,charlie_public,charlie_id=self.make_key("charlie",b"C"*32)
        self.assertNotIn(charlie_id,self.server.allowed_key_ids)
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(self.url,charlie_private,b"unknown-key-bundle")
        error=caught.exception
        self.assertEqual(error.status,403)
        self.assertEqual(error.reason,"unknown_public_key")
        refused=self.audit_entries(event="publish",decision="refused",
                                   key_id=charlie_id,reason="unknown_public_key")
        self.assertTrue(refused)
        self.assertFalse((self.server.bundle_dir/(charlie_id+".bundle")).exists())

    def test_invalid_signature_is_refused_and_audited(self):
        material=share.load_signing_material(self.private["alice"])
        headers=share.signed_request_headers(material,"POST","/publish",b"bad-signature")
        headers[share.HEADER_SIGNATURE]="0"*128
        status,data=self.raw_request("POST","/publish",b"bad-signature",headers=headers)
        self.assertEqual(status,401)
        self.assertEqual(json.loads(data)["reason"],"invalid_signature")
        refused=self.audit_entries(event="publish",decision="refused",
                                   key_id=self.key_id["alice"],reason="invalid_signature")
        self.assertTrue(refused)
        self.assertFalse((self.server.bundle_dir/(self.key_id["alice"]+".bundle")).exists())

    def test_default_host_is_loopback_and_non_loopback_needs_explicit_flag(self):
        import inspect
        default=inspect.signature(share.ShareServer.__init__).parameters["host"].default
        self.assertEqual(default,"127.0.0.1")
        info=share._server_info(self.server)
        self.assertTrue(info["loopback"])
        self.assertEqual(info["host"],"127.0.0.1")
        refused_dir=self.root/"refused-data"
        with self.assertRaisesRegex(ValueError,"loopback"):
            share.ShareServer(host="0.0.0.0",port=0,
                              allowed_public_keys=[self.public["alice"]],
                              data_dir=refused_dir,allow_non_loopback=False)
        self.assertFalse(refused_dir.exists())

if __name__=="__main__":unittest.main()
