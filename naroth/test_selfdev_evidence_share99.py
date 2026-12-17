import contextlib,hashlib,http.client,io,ipaddress,json,os,socket,ssl,subprocess,tempfile,threading,time,unittest,zipfile
from pathlib import Path
import ed25519_98 as ed25519
import self_develop96 as d
import selfdev_evidence97 as e
import selfdev_evidence_portability98 as p
import project_patch71 as patch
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

    def make_bundle(self,state_name,session_id,receipt_id,key_name):
        state,_,_=self.make_chain(state_name,session_id,receipt_id,key_name)
        return share.export_local_bundle(state,self.private[key_name])["bundle"]

    def stored_versions(self,key_id,server=None):
        server=server or self.server
        index=server.bundle_dir/key_id/share.INDEX_NAME
        if not index.is_file():
            return []
        return json.loads(index.read_text(encoding="utf-8"))["versions"]

    def make_cert(self,name="server"):
        cert=self.root/(name+".crt");key=self.root/(name+".key")
        result=subprocess.run(
            ["openssl","req","-x509","-newkey","ec","-pkeyopt",
             "ec_paramgen_curve:prime256v1","-keyout",str(key),"-out",str(cert),
             "-days","1","-nodes","-subj","/CN=127.0.0.1"],
            capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        os.chmod(key,0o600)
        fingerprint=share.certificate_public_key_fingerprint(cert.read_bytes())
        pin_file=self.root/(name+"-pin.json")
        pin_file.write_text(json.dumps(dict(format=share.PIN_FORMAT,
                                           server_public_key_sha256=fingerprint)),encoding="utf-8")
        return cert,key,fingerprint,pin_file

    def extra_server(self,data_dir=None,tls_cert=None,tls_key=None,now=None):
        server=share.ShareServer(
            host="127.0.0.1",port=0,
            allowed_public_keys=[self.public["alice"],self.public["bob"]],
            data_dir=data_dir or self.root/"extra-data",timestamp_window=60,
            tls_cert=tls_cert,tls_key=tls_key,now=now)
        server.start()
        self.addCleanup(server.stop)
        return server

    def raw_request(self,method,path,body=b"",headers=None):
        return self.request_with_headers(method,path,body,headers)

    def request_with_headers(self,method,path,body=b"",headers=None):
        connection=http.client.HTTPConnection("127.0.0.1",self.server.port,timeout=5)
        try:
            connection.request(method,path,body=body if body else None,headers=headers or {})
            response=connection.getresponse()
            data=response.read()
            return response.status,data
        finally:
            connection.close()

    def audit_entries_at(self,path,event=None,decision=None,key_id=None,reason=None):
        entries=share.read_audit_entries(path)
        result=[]
        for entry in entries:
            if event is not None and entry.get("event")!=event:continue
            if decision is not None and entry.get("decision")!=decision:continue
            if key_id is not None and entry.get("key_id")!=key_id:continue
            if reason is not None and entry.get("reason")!=reason:continue
            result.append(entry)
        return result

    def audit_entries(self,event=None,decision=None,key_id=None,reason=None):
        return self.audit_entries_at(self.server.audit_path,event,decision,key_id,reason)

    def test_signed_publish_and_fetch_and_client_verifies_peer_chain(self):
        state_a,_,_=self.make_chain("state-a","1"*32,"3"*32,"alice")
        state_b,_,_=self.make_chain("state-b","2"*32,"4"*32,"bob")
        bob_bundle=share.export_local_bundle(state_b,self.private["bob"])
        published_b=share.publish_bundle(self.url,self.private["bob"],bob_bundle["bundle"])
        self.assertTrue(published_b["ok"])
        self.assertEqual(published_b["key_id"],self.key_id["bob"])
        self.assertEqual(published_b["version"],1)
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
        self.assertEqual(result["peer_version"],1)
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
        for entry in share.read_audit_entries(self.server.audit_path):
            self.assertIs(entry.get("tls"),False)
            self.assertEqual(entry.get("tls_pin"),"not_applicable")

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
        self.assertEqual(self.stored_versions(self.key_id["alice"]),[])

    def test_replayed_nonce_is_refused_and_audited(self):
        nonce="0123456789abcdef0123456789abcdef"
        timestamp=int(time.time())
        bundle=self.make_bundle("replay-state","1"*32,"2"*32,"alice")
        first=share.publish_bundle(self.url,self.private["alice"],bundle,
                                   nonce=nonce,timestamp=timestamp)
        self.assertEqual(first["status"],"accepted")
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(self.url,self.private["alice"],bundle,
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
        self.assertEqual(self.stored_versions(self.key_id["alice"]),[])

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
        self.assertEqual(self.stored_versions(charlie_id),[])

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
        self.assertEqual(self.stored_versions(self.key_id["alice"]),[])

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
        tls_refused_dir=self.root/"refused-tls-data"
        with self.assertRaisesRegex(ValueError,"TLS"):
            share.ShareServer(host="0.0.0.0",port=0,
                              allowed_public_keys=[self.public["alice"]],
                              data_dir=tls_refused_dir,allow_non_loopback=True)
        self.assertFalse(tls_refused_dir.exists())
        odd_tls_dir=self.root/"odd-tls-data"
        with self.assertRaisesRegex(ValueError,"both certificate and key"):
            share.ShareServer(host="127.0.0.1",port=0,
                              allowed_public_keys=[self.public["alice"]],
                              data_dir=odd_tls_dir,tls_cert=self.root/"missing.crt")
        self.assertFalse(odd_tls_dir.exists())

    def test_tls_publish_and_fetch_pass_with_pinned_fingerprint(self):
        cert,key,fingerprint,pin_file=self.make_cert()
        server=self.extra_server(data_dir=self.root/"tls-data",tls_cert=cert,tls_key=key)
        self.assertTrue(server.tls_active)
        self.assertEqual(server.url,"https://127.0.0.1:"+str(server.port))
        info=share._server_info(server)
        self.assertTrue(info["tls"])
        self.assertEqual(info["server_public_key_sha256"],fingerprint)
        state_a,_,_=self.make_chain("tls-state-a","5"*32,"6"*32,"alice")
        state_b,_,_=self.make_chain("tls-state-b","7"*32,"8"*32,"bob")
        alice_bundle=share.export_local_bundle(state_a,self.private["alice"])["bundle"]
        bob_bundle=share.export_local_bundle(state_b,self.private["bob"])
        published=share.publish_bundle(server.url,self.private["alice"],alice_bundle,
                                       pin_file=pin_file)
        self.assertEqual(published["status"],"accepted")
        self.assertEqual(published["version"],1)
        fetched=share.fetch_bundle(server.url,self.private["bob"],self.key_id["alice"],
                                   pin_file=pin_file)
        self.assertEqual(fetched,alice_bundle)
        share.publish_bundle(server.url,self.private["bob"],bob_bundle["bundle"],pin_file=pin_file)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["client","--state",str(state_a),"--key",str(self.private["alice"]),
                           "--peer-url",server.url,"--peer-key-id",self.key_id["bob"],
                           "--peer-public-key",str(self.public["bob"]),
                           "--pin-file",str(pin_file)])
        self.assertEqual(rc,0,out.getvalue())
        result=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertTrue(result["peer_verified"])
        self.assertEqual(result["peer_version"],1)
        self.assertEqual(result["peer_chain_status"],"valid")
        entries=share.read_audit_entries(server.audit_path)
        accepted=[entry for entry in entries if entry["decision"]=="accepted"]
        self.assertGreaterEqual(len(accepted),4)
        self.assertTrue(all(entry["tls"] is True and entry["tls_pin"]=="matched"
                            for entry in accepted))
        connection=http.client.HTTPSConnection(
            "127.0.0.1",server.port,timeout=5,context=ssl._create_unverified_context())
        try:
            connection.request("GET","/bundle/"+self.key_id["alice"])
            response=connection.getresponse();data=response.read();status=response.status
        finally:
            connection.close()
        self.assertEqual(status,401)
        self.assertEqual(json.loads(data)["reason"],"unsigned_request")
        refused=share.read_audit_entries(server.audit_path)[-1]
        self.assertEqual(refused["decision"],"refused")
        self.assertEqual(refused["reason"],"unsigned_request")
        self.assertIs(refused["tls"],True)
        self.assertEqual(refused["tls_pin"],"unreported")

    def test_tls_new_routes_use_pinned_signing(self):
        cert,key,fingerprint,pin_file=self.make_cert("route-tls")
        other_cert,other_key,other_fingerprint,other_pin=self.make_cert("route-other")
        server=self.extra_server(data_dir=self.root/"route-tls-data",tls_cert=cert,tls_key=key)
        alice=self.key_id["alice"];bob=self.key_id["bob"]
        bundles=[self.make_bundle(f"tls-route-{index}",f"{0x100+index:032x}",
                                  f"{0x200+index:032x}","alice") for index in (1,2,3)]
        for bundle in bundles:
            share.publish_bundle(server.url,self.private["alice"],bundle,pin_file=pin_file)
        listed=share.list_bundles(server.url,self.private["bob"],page_size=1,pin_file=pin_file)
        self.assertEqual(listed["route"],"list")
        self.assertEqual(listed["count"],1)
        self.assertTrue(listed["has_more"])
        deleted=share.delete_bundle_version(server.url,self.private["alice"],alice,1,
                                            pin_file=pin_file)
        self.assertEqual(deleted["route"],"delete_version")
        self.assertEqual(deleted["deleted_version"],1)
        pruned=share.prune_bundles(server.url,self.private["alice"],key_id=alice,keep=1,
                                   now=1000,pin_file=pin_file)
        self.assertEqual(pruned["route"],"prune")
        self.assertEqual(pruned["removed_versions"],[2])
        self.assertEqual(pruned["kept_versions"],[3])
        bob_bundle=self.make_bundle("tls-route-bob",f"{0x301:032x}",f"{0x401:032x}","bob")
        legacy=server.bundle_dir/(bob+".bundle")
        legacy.write_bytes(bob_bundle);os.chmod(legacy,0o600)
        migrated=share.migrate_bundles(server.url,self.private["alice"],pin_file=pin_file)
        self.assertEqual(migrated["route"],"migrate")
        self.assertEqual(migrated["keys"],[bob])
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(server.url,self.private["bob"],page_size=1,pin_file=other_pin)
        self.assertEqual(caught.exception.reason,"tls_pin_mismatch")
        entries=share.read_audit_entries(server.audit_path)
        for event in ("list","delete_version","prune","migrate"):
            accepted=[entry for entry in entries
                      if entry.get("event")==event and entry.get("decision")=="accepted"]
            self.assertTrue(accepted,event)
            self.assertTrue(all(entry["tls"] is True and entry["tls_pin"]=="matched"
                                for entry in accepted),event)

    def test_tls_pin_mismatch_is_refused_before_request(self):
        cert,key,fingerprint,pin_file=self.make_cert("server")
        other_cert,other_key,other_fingerprint,other_pin=self.make_cert("other")
        self.assertNotEqual(fingerprint,other_fingerprint)
        server=self.extra_server(data_dir=self.root/"tls-mismatch-data",tls_cert=cert,tls_key=key)
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(server.url,self.private["alice"],b"must-not-arrive",
                                 pin_file=other_pin)
        self.assertEqual(caught.exception.reason,"tls_pin_mismatch")
        with self.assertRaises(share.ShareClientError) as caught_fetch:
            share.fetch_bundle(server.url,self.private["alice"],self.key_id["bob"],
                               pin_file=other_pin)
        self.assertEqual(caught_fetch.exception.reason,"tls_pin_mismatch")
        self.assertEqual(share.read_audit_entries(server.audit_path),[])
        self.assertEqual(self.stored_versions(self.key_id["alice"],server),[])
        alice_bundle=self.make_bundle("tls-pin-state","9"*32,"a"*32,"alice")
        published=share.publish_bundle(server.url,self.private["alice"],alice_bundle,
                                       pin_file=pin_file)
        self.assertEqual(published["status"],"accepted")
        accepted=share.read_audit_entries(server.audit_path)[-1]
        self.assertIs(accepted["tls"],True)
        self.assertEqual(accepted["tls_pin"],"matched")
        with self.assertRaisesRegex(ValueError,"pin config"):
            share.publish_bundle(server.url,self.private["alice"],b"no-pin")

    def test_replay_store_survives_restart(self):
        fixed=int(time.time());data_dir=self.root/"restart-data"
        nonce="restartnonce0123456789"
        bundle=self.make_bundle("restart-state","1"*32,"2"*32,"alice")
        server1=share.ShareServer(
            host="127.0.0.1",port=0,
            allowed_public_keys=[self.public["alice"],self.public["bob"]],
            data_dir=data_dir,timestamp_window=60,now=lambda:fixed)
        server1.start()
        try:
            first=share.publish_bundle(server1.url,self.private["alice"],bundle,
                                       nonce=nonce,timestamp=fixed)
            self.assertEqual(first["status"],"accepted")
        finally:
            server1.stop()
        stored=json.loads((data_dir/share.REPLAY_NAME).read_text(encoding="utf-8"))
        token=self.key_id["alice"]+":"+nonce
        self.assertIn(token,stored["entries"])
        self.assertEqual(stored["entries"][token]["timestamp"],fixed)
        server2=share.ShareServer(
            host="127.0.0.1",port=0,
            allowed_public_keys=[self.public["alice"],self.public["bob"]],
            data_dir=data_dir,timestamp_window=60,now=lambda:fixed)
        server2.start();self.addCleanup(server2.stop)
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(server2.url,self.private["alice"],bundle,
                                 nonce=nonce,timestamp=fixed)
        error=caught.exception
        self.assertEqual(error.status,409)
        self.assertEqual(error.reason,"replayed_nonce")
        refused=self.audit_entries_at(server2.audit_path,event="publish",decision="refused",
                                      key_id=self.key_id["alice"],reason="replayed_nonce")
        self.assertTrue(refused)
        self.assertIs(refused[-1]["tls"],False)
        self.assertEqual(refused[-1]["tls_pin"],"not_applicable")
        fetched=share.fetch_bundle(server2.url,self.private["bob"],self.key_id["alice"],timestamp=fixed)
        self.assertEqual(fetched,bundle)

    def test_two_servers_sharing_state_refuse_same_nonce(self):
        fixed=int(time.time());data_dir=self.root/"shared-lock-data"
        nonce="sharednonce0123456789"
        bundle=self.make_bundle("shared-lock-state","3"*32,"4"*32,"alice")
        first=self.extra_server(data_dir=data_dir,now=lambda:fixed)
        second=self.extra_server(data_dir=data_dir,now=lambda:fixed)
        published=share.publish_bundle(first.url,self.private["alice"],bundle,
                                       nonce=nonce,timestamp=fixed)
        self.assertEqual(published["status"],"accepted")
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(second.url,self.private["alice"],bundle,
                                 nonce=nonce,timestamp=fixed)
        error=caught.exception
        self.assertEqual(error.status,409)
        self.assertEqual(error.reason,"replayed_nonce")
        refused=self.audit_entries_at(second.audit_path,decision="refused",reason="replayed_nonce")
        self.assertTrue(refused)
        fetched=share.fetch_bundle(first.url,self.private["bob"],self.key_id["alice"],timestamp=fixed)
        self.assertEqual(fetched,bundle)

    def test_replay_store_prunes_expired_entries_on_start(self):
        fixed=int(time.time());data_dir=self.root/"prune-data"
        nonce="prunenonce0123456789"
        bundle=self.make_bundle("prune-state","5"*32,"6"*32,"alice")
        server1=share.ShareServer(
            host="127.0.0.1",port=0,
            allowed_public_keys=[self.public["alice"],self.public["bob"]],
            data_dir=data_dir,timestamp_window=60,now=lambda:fixed)
        server1.start()
        try:
            share.publish_bundle(server1.url,self.private["alice"],bundle,
                                 nonce=nonce,timestamp=fixed)
        finally:
            server1.stop()
        stored=json.loads((data_dir/share.REPLAY_NAME).read_text(encoding="utf-8"))
        self.assertIn(self.key_id["alice"]+":"+nonce,stored["entries"])
        later=fixed+3600
        self.extra_server(data_dir=data_dir,now=lambda:later)
        stored=json.loads((data_dir/share.REPLAY_NAME).read_text(encoding="utf-8"))
        self.assertEqual(stored["entries"],{})

    def test_client_retry_succeeds_once_peer_publishes(self):
        state_a,_,_=self.make_chain("retry-a","9"*32,"a"*32,"alice")
        state_b,_,_=self.make_chain("retry-b","b"*32,"c"*32,"bob")
        bob_bundle=share.export_local_bundle(state_b,self.private["bob"])
        alice_dir=self.server.bundle_dir/self.key_id["alice"]
        errors=[]
        def publish_peer():
            try:
                deadline=time.monotonic()+3
                while not (alice_dir.is_dir() and any(alice_dir.glob("v*.bundle"))) and time.monotonic()<deadline:
                    time.sleep(0.01)
                time.sleep(0.15)
                share.publish_bundle(self.url,self.private["bob"],bob_bundle["bundle"])
            except Exception as exc:
                errors.append(exc)
        worker=threading.Thread(target=publish_peer,daemon=True)
        worker.start()
        out=io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                rc=share.main(["client","--state",str(state_a),"--key",str(self.private["alice"]),
                               "--peer-url",self.url,"--peer-key-id",self.key_id["bob"],
                               "--peer-public-key",str(self.public["bob"]),
                               "--retry-attempts","10","--retry-delay","0.05",
                               "--retry-timeout","2"])
        finally:
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors,[])
        self.assertEqual(rc,0,out.getvalue())
        result=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertTrue(result["peer_verified"])
        self.assertEqual(result["peer_version"],1)
        self.assertEqual(result["peer_chain_status"],"valid")
        self.assertGreater(result["fetch_attempts"],1)

    def test_client_retry_fails_clearly_when_peer_never_publishes(self):
        state_a,_,_=self.make_chain("retry-fail","d"*32,"e"*32,"alice")
        with self.assertRaises(share.ShareClientError) as caught:
            share.exchange_with_peer(state_a,self.private["alice"],self.url,
                                     self.key_id["bob"],self.public["bob"],
                                     retry_attempts=3,retry_delay=0.02,retry_timeout=0.05)
        error=caught.exception
        self.assertEqual(error.status,404)
        self.assertIn("peer bundle not published after",error.reason)
        self.assertIn("bundle_not_found",error.reason)

    def test_publish_refuses_bad_chain_and_audits(self):
        bad_bundle=self.make_bundle("bad-chain-bob","1"*32,"2"*32,"bob")
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(self.url,self.private["alice"],bad_bundle)
        error=caught.exception
        self.assertEqual(error.status,422)
        self.assertEqual(error.reason,"invalid_evidence_chain")
        self.assertIsInstance(error.response,dict)
        self.assertIn("signature mismatch",error.response.get("detail",""))
        refused=self.audit_entries(event="publish",decision="refused",
                                   key_id=self.key_id["alice"],reason="invalid_evidence_chain")
        self.assertTrue(refused)
        self.assertIn("signature mismatch",refused[-1].get("detail",""))
        self.assertEqual(self.stored_versions(self.key_id["alice"]),[])
        with self.assertRaises(share.ShareClientError) as caught_raw:
            share.publish_bundle(self.url,self.private["alice"],b"not-an-evidence-chain")
        self.assertEqual(caught_raw.exception.status,422)
        self.assertEqual(caught_raw.exception.reason,"invalid_evidence_chain")
        self.assertEqual(len(self.audit_entries(event="publish",decision="refused",
                                                key_id=self.key_id["alice"],
                                                reason="invalid_evidence_chain")),2)

    def test_two_publishes_create_two_versions(self):
        bundle1=self.make_bundle("versions-1","1"*32,"2"*32,"alice")
        bundle2=self.make_bundle("versions-2","3"*32,"4"*32,"alice")
        first=share.publish_bundle(self.url,self.private["alice"],bundle1)
        second=share.publish_bundle(self.url,self.private["alice"],bundle2)
        self.assertEqual(first["version"],1)
        self.assertEqual(second["version"],2)
        self.assertEqual(second["bundle_sha256"],share.sha256_hex(bundle2))
        self.assertEqual(second["bundle_size"],len(bundle2))
        self.assertEqual(second["signature_algorithm"],"ed25519")
        self.assertIsInstance(second["published_at"],int)
        versions=self.stored_versions(self.key_id["alice"])
        self.assertEqual([item["version"] for item in versions],[1,2])
        self.assertEqual(versions[0]["bundle_sha256"],share.sha256_hex(bundle1))
        self.assertEqual(versions[1]["bundle_sha256"],share.sha256_hex(bundle2))
        key_dir=self.server.bundle_dir/self.key_id["alice"]
        self.assertEqual((key_dir/"v000001.bundle").read_bytes(),bundle1)
        self.assertEqual((key_dir/"v000002.bundle").read_bytes(),bundle2)
        self.assertTrue((key_dir/share.INDEX_NAME).is_file())

    def test_fetch_older_version_and_default_newest(self):
        bundle1=self.make_bundle("fetch-old-1","1"*32,"2"*32,"alice")
        bundle2=self.make_bundle("fetch-old-2","3"*32,"4"*32,"alice")
        share.publish_bundle(self.url,self.private["alice"],bundle1)
        share.publish_bundle(self.url,self.private["alice"],bundle2)
        alice=self.key_id["alice"]
        self.assertEqual(share.fetch_bundle(self.url,self.private["bob"],alice),bundle2)
        self.assertEqual(share.fetch_bundle(self.url,self.private["bob"],alice,version=1),bundle1)
        self.assertEqual(share.fetch_bundle(self.url,self.private["bob"],alice,version=2),bundle2)
        record=share.fetch_bundle_record(self.url,self.private["bob"],alice,version=1)
        self.assertEqual(record["version"],1)
        self.assertEqual(record["bundle"],bundle1)
        self.assertEqual(record["key_id"],alice)
        self.assertEqual(record["bundle_sha256"],share.sha256_hex(bundle1))
        with self.assertRaises(share.ShareClientError) as caught:
            share.fetch_bundle(self.url,self.private["bob"],alice,version=99)
        self.assertEqual(caught.exception.status,404)
        self.assertEqual(caught.exception.reason,"version_not_found")

    def test_listing_requires_signature_and_shows_both_versions(self):
        alice=self.key_id["alice"]
        bundle1=self.make_bundle("list-1","1"*32,"2"*32,"alice")
        bundle2=self.make_bundle("list-2","3"*32,"4"*32,"alice")
        share.publish_bundle(self.url,self.private["alice"],bundle1)
        share.publish_bundle(self.url,self.private["alice"],bundle2)
        listed=share.list_bundles(self.url,self.private["bob"])
        self.assertTrue(listed["ok"])
        self.assertEqual(listed["status"],"listed")
        self.assertEqual(listed["count"],2)
        entries=listed["entries"]
        self.assertEqual([entry["version"] for entry in entries],[1,2])
        for entry,bundle in zip(entries,(bundle1,bundle2)):
            self.assertEqual(set(entry.keys()),{"key_id","version","bundle_sha256",
                                                 "signature_algorithm","size","published_at"})
            self.assertEqual(entry["key_id"],alice)
            self.assertEqual(entry["bundle_sha256"],share.sha256_hex(bundle))
            self.assertEqual(entry["signature_algorithm"],"ed25519")
            self.assertEqual(entry["size"],len(bundle))
            self.assertIsInstance(entry["published_at"],int)
        accepted=self.audit_entries(event="list",decision="accepted",
                                    key_id=self.key_id["bob"],reason="accepted_list")
        self.assertTrue(accepted)
        status,data=self.raw_request("GET","/list")
        self.assertEqual(status,401)
        self.assertEqual(json.loads(data)["reason"],"unsigned_request")
        refused=self.audit_entries(event="list",decision="refused",reason="unsigned_request")
        self.assertTrue(refused)

    def test_delete_by_owner_key_id_removes_history(self):
        alice=self.key_id["alice"]
        bundle1=self.make_bundle("delete-owner-1","1"*32,"2"*32,"alice")
        bundle2=self.make_bundle("delete-owner-2","3"*32,"4"*32,"alice")
        share.publish_bundle(self.url,self.private["alice"],bundle1)
        share.publish_bundle(self.url,self.private["alice"],bundle2)
        bob_bundle=self.make_bundle("delete-owner-bob","5"*32,"6"*32,"bob")
        share.publish_bundle(self.url,self.private["bob"],bob_bundle)
        deleted=share.delete_bundle(self.url,self.private["alice"],alice)
        self.assertTrue(deleted["ok"])
        self.assertEqual(deleted["status"],"deleted")
        self.assertEqual(deleted["deleted_versions"],2)
        self.assertEqual(self.stored_versions(alice),[])
        key_dir=self.server.bundle_dir/alice
        self.assertFalse((key_dir/"v000001.bundle").exists())
        self.assertFalse((key_dir/"v000002.bundle").exists())
        listed=share.list_bundles(self.url,self.private["alice"])
        self.assertEqual([entry["key_id"] for entry in listed["entries"]],[self.key_id["bob"]])
        with self.assertRaises(share.ShareClientError) as caught:
            share.fetch_bundle(self.url,self.private["bob"],alice)
        self.assertEqual(caught.exception.status,404)
        self.assertEqual(caught.exception.reason,"bundle_not_found")
        accepted=self.audit_entries(event="delete",decision="accepted",
                                    key_id=alice,reason="accepted_delete")
        self.assertTrue(accepted)
        self.assertEqual(accepted[-1]["target_key_id"],alice)
        republished=share.publish_bundle(self.url,self.private["alice"],bundle1)
        self.assertEqual(republished["version"],3)

    def test_delete_by_another_key_is_refused(self):
        alice=self.key_id["alice"]
        bundle=self.make_bundle("delete-other","7"*32,"8"*32,"alice")
        share.publish_bundle(self.url,self.private["alice"],bundle)
        with self.assertRaises(share.ShareClientError) as caught:
            share.delete_bundle(self.url,self.private["bob"],alice)
        error=caught.exception
        self.assertEqual(error.status,403)
        self.assertEqual(error.reason,"delete_forbidden")
        refused=self.audit_entries(event="delete",decision="refused",
                                   key_id=self.key_id["bob"],reason="delete_forbidden")
        self.assertTrue(refused)
        self.assertEqual(refused[-1]["target_key_id"],alice)
        self.assertEqual(len(self.stored_versions(alice)),1)
        self.assertEqual(share.fetch_bundle(self.url,self.private["bob"],alice),bundle)

    def test_client_reports_fetched_version_and_chain_status(self):
        state_a,_,_=self.make_chain("client-version-a","9"*32,"a"*32,"alice")
        bob_bundle1=self.make_bundle("client-version-b1","b"*32,"c"*32,"bob")
        bob_bundle2=self.make_bundle("client-version-b2","d"*32,"e"*32,"bob")
        share.publish_bundle(self.url,self.private["bob"],bob_bundle1)
        second=share.publish_bundle(self.url,self.private["bob"],bob_bundle2)
        self.assertEqual(second["version"],2)
        result=share.exchange_with_peer(state_a,self.private["alice"],self.url,
                                        self.key_id["bob"],self.public["bob"])
        self.assertTrue(result["peer_verified"])
        self.assertEqual(result["peer_version"],2)
        self.assertEqual(result["peer_chain_status"],"valid")
        self.assertEqual(result["peer_bundle_sha256"],share.sha256_hex(bob_bundle2))

    def test_route_single_version_delete_keeps_other_versions(self):
        alice=self.key_id["alice"]
        bundles=[self.make_bundle(f"route-delete-{index}",f"{index:032x}",f"{index+10:032x}","alice")
                 for index in (1,2,3)]
        for bundle in bundles:
            share.publish_bundle(self.url,self.private["alice"],bundle)
        deleted=share.delete_bundle_version(self.url,self.private["alice"],alice,2)
        self.assertEqual(deleted["status"],"deleted")
        self.assertEqual(deleted["route"],"delete_version")
        self.assertEqual(deleted["deleted_versions"],1)
        self.assertEqual(deleted["deleted_version"],2)
        self.assertEqual(deleted["evidence"],
                         dict(operation="delete_version",key_id=alice,version=2,deleted_versions=1))
        self.assertEqual([entry["version"] for entry in self.stored_versions(alice)],[1,3])
        self.assertEqual(share.fetch_bundle(self.url,self.private["bob"],alice,version=1),bundles[0])
        self.assertEqual(share.fetch_bundle(self.url,self.private["bob"],alice,version=3),bundles[2])
        with self.assertRaises(share.ShareClientError) as caught:
            share.fetch_bundle(self.url,self.private["bob"],alice,version=2)
        self.assertEqual(caught.exception.status,404)
        self.assertEqual(caught.exception.reason,"version_not_found")
        accepted=self.audit_entries(event="delete_version",decision="accepted",
                                    key_id=alice,reason="accepted_delete_version")
        self.assertTrue(accepted)
        self.assertEqual(accepted[-1]["version"],2)
        self.assertEqual(accepted[-1]["evidence"]["operation"],"delete_version")
        self.assertEqual(accepted[-1]["evidence"]["version"],2)
        with self.assertRaises(share.ShareClientError) as forbidden:
            share.delete_bundle_version(self.url,self.private["bob"],alice,1)
        self.assertEqual(forbidden.exception.status,403)
        self.assertEqual(forbidden.exception.reason,"delete_forbidden")
        self.assertEqual([entry["version"] for entry in self.stored_versions(alice)],[1,3])

    def test_route_prune_keeps_newest_and_refuses_referenced(self):
        alice=self.key_id["alice"]
        bundles=[self.make_bundle(f"route-prune-{index}",f"{index+20:032x}",
                                  f"{index+30:032x}","alice") for index in (1,2,3)]
        for bundle in bundles:
            share.publish_bundle(self.url,self.private["alice"],bundle)
        pruned=share.prune_bundles(self.url,self.private["alice"],key_id=alice,keep=1,now=1000)
        self.assertEqual(pruned["status"],"pruned")
        self.assertEqual(pruned["route"],"prune")
        self.assertEqual(pruned["removed_versions"],[1,2])
        self.assertEqual(pruned["kept_versions"],[3])
        self.assertEqual(pruned["removed_count"],2)
        self.assertEqual(pruned["kept_count"],1)
        self.assertEqual(pruned["evidence"]["operation"],"prune")
        self.assertEqual(pruned["evidence"]["removed_versions"],[1,2])
        self.assertEqual([entry["version"] for entry in self.stored_versions(alice)],[3])
        self.assertEqual(share.fetch_bundle(self.url,self.private["bob"],alice),bundles[2])
        accepted=self.audit_entries(event="prune",decision="accepted",
                                    key_id=alice,reason="accepted_prune")
        self.assertTrue(accepted)
        self.assertEqual(accepted[-1]["evidence"]["removed_versions"],[1,2])
        bundle4=self.make_bundle("route-prune-4",f"{24:032x}",f"{34:032x}","alice")
        share.publish_bundle(self.url,self.private["alice"],bundle4)
        with self.assertRaises(share.ShareClientError) as caught:
            share.prune_bundles(self.url,self.private["alice"],key_id=alice,keep=1,
                                referenced=[3],now=2000)
        error=caught.exception
        self.assertEqual(error.status,409)
        self.assertEqual(error.reason,"prune_referenced_version")
        self.assertIn("referenced",error.response.get("detail",""))
        self.assertEqual([entry["version"] for entry in self.stored_versions(alice)],[3,4])
        refused=self.audit_entries(event="prune",decision="refused",
                                   key_id=alice,reason="prune_referenced_version")
        self.assertTrue(refused)
        self.assertIn("referenced",refused[-1].get("detail",""))
        self.assertEqual(refused[-1]["evidence"]["operation"],"prune")
        self.assertEqual(refused[-1]["evidence"]["reason"],"prune_referenced_version")

    def test_route_prune_refuses_half_migrated_store(self):
        half_key="f"*64
        key_dir=self.server.bundle_dir/half_key
        key_dir.mkdir(mode=0o700)
        partial=key_dir/"v000001.bundle"
        partial.write_bytes(b"partial-version-without-index")
        with self.assertRaises(share.ShareClientError) as caught:
            share.prune_bundles(self.url,self.private["alice"],key_id=half_key,keep=1)
        error=caught.exception
        self.assertEqual(error.status,409)
        self.assertEqual(error.reason,"half_migrated_store")
        self.assertIn("half-migrated",error.response.get("detail",""))
        self.assertEqual(partial.read_bytes(),b"partial-version-without-index")
        self.assertFalse((key_dir/share.INDEX_NAME).exists())
        refused=self.audit_entries(event="prune",decision="refused",
                                   key_id=self.key_id["alice"],reason="half_migrated_store")
        self.assertTrue(refused)
        self.assertIn("half-migrated",refused[-1].get("detail",""))

    def test_route_migrate_keeps_bytes_and_refuses_half_done(self):
        alice=self.key_id["alice"]
        bundle=self.make_bundle("route-migrate",f"{41:032x}",f"{42:032x}","alice")
        legacy=self.server.bundle_dir/(alice+".bundle")
        legacy.write_bytes(bundle);os.chmod(legacy,0o600)
        migrated=share.migrate_bundles(self.url,self.private["bob"])
        self.assertEqual(migrated["status"],"migrated")
        self.assertEqual(migrated["route"],"migrate")
        self.assertEqual(migrated["migrated_count"],1)
        self.assertEqual(migrated["keys"],[alice])
        self.assertEqual(migrated["legacy_remaining"],[])
        self.assertEqual(migrated["evidence"]["operation"],"migrate")
        self.assertEqual(migrated["evidence"]["migrated"][0]["bundle_sha256"],share.sha256_hex(bundle))
        self.assertFalse(legacy.exists())
        fetched=share.fetch_bundle(self.url,self.private["bob"],alice)
        self.assertEqual(fetched,bundle)
        checked=share.verify_bundle_for_key(fetched,alice,ed25519.public_from_seed(b"A"*32))
        self.assertEqual(checked["verified"]["signature_status"],"valid")
        self.assertEqual(checked["verified"]["signature_algorithm"],"ed25519")
        accepted=self.audit_entries(event="migrate",decision="accepted",
                                    key_id=self.key_id["bob"],reason="accepted_migrate")
        self.assertTrue(accepted)
        self.assertEqual(accepted[-1]["evidence"]["keys"],[alice])
        legacy.write_bytes(bundle);os.chmod(legacy,0o600)
        with self.assertRaises(share.ShareClientError) as caught:
            share.migrate_bundles(self.url,self.private["alice"])
        error=caught.exception
        self.assertEqual(error.status,409)
        self.assertEqual(error.reason,"half_migrated_store")
        self.assertIn("half-migrated",error.response.get("detail",""))
        self.assertEqual(legacy.read_bytes(),bundle)
        self.assertEqual([entry["version"] for entry in self.stored_versions(alice)],[1])
        refused=self.audit_entries(event="migrate",decision="refused",
                                   key_id=alice,reason="half_migrated_store")
        self.assertTrue(refused)
        self.assertIn("half-migrated",refused[-1].get("detail",""))

    def test_route_list_paginates_and_refuses_wrong_cursor(self):
        alice=self.key_id["alice"]
        bundles=[self.make_bundle(f"route-list-{index}",f"{index+50:032x}",
                                  f"{index+60:032x}","alice") for index in (1,2,3)]
        for bundle in bundles:
            share.publish_bundle(self.url,self.private["alice"],bundle)
        first=share.list_bundles(self.url,self.private["bob"],page_size=2)
        self.assertEqual(first["status"],"listed")
        self.assertEqual(first["page_size"],2)
        self.assertEqual(first["count"],2)
        self.assertTrue(first["has_more"])
        self.assertIsInstance(first["next_cursor"],str)
        self.assertEqual([entry["version"] for entry in first["entries"]],[1,2])
        bundle4=self.make_bundle("route-list-4",f"{54:032x}",f"{64:032x}","alice")
        share.publish_bundle(self.url,self.private["alice"],bundle4)
        second=share.list_bundles(self.url,self.private["bob"],
                                  page_size=2,cursor=first["next_cursor"])
        self.assertEqual([entry["version"] for entry in second["entries"]],[3])
        self.assertEqual(second["count"],1)
        self.assertFalse(second["has_more"])
        self.assertIsNone(second["next_cursor"])
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(self.url,self.private["bob"],cursor="not-a-cursor")
        error=caught.exception
        self.assertEqual(error.status,400)
        self.assertEqual(error.reason,"invalid_cursor")
        self.assertIn("cursor",error.response.get("detail",""))
        refused=self.audit_entries(event="list",decision="refused",
                                   key_id=self.key_id["bob"],reason="invalid_cursor")
        self.assertTrue(refused)

    def test_every_route_refuses_unsigned_and_replayed_request(self):
        alice=self.key_id["alice"]
        for index in (1,2):
            bundle=self.make_bundle(f"route-replay-{index}",f"{index+70:032x}",
                                    f"{index+80:032x}","alice")
            share.publish_bundle(self.url,self.private["alice"],bundle)
        material=share.load_signing_material(self.private["alice"])
        routes=[
            ("DELETE","/bundle/"+alice+"?version=1",b"","delete_version"),
            ("POST","/prune",share.canonical({"format":share.PRUNE_REQUEST_FORMAT,
                                                 "key_id":alice,"keep":1}).encode("utf-8"),"prune"),
            ("GET","/list?page_size=1",b"","list"),
            ("POST","/migrate",share.canonical({"format":share.MIGRATE_REQUEST_FORMAT}).encode("utf-8"),"migrate"),
        ]
        timestamp=int(time.time())
        for index,(method,path,body,event) in enumerate(routes):
            status,data=self.raw_request(method,path,body=body)
            self.assertEqual(status,401,(event,status,data))
            self.assertEqual(json.loads(data)["reason"],"unsigned_request")
            headers=share.signed_request_headers(material,method,path,body,
                                                 nonce=f"route-replay-{event}-{index:04d}",
                                                 timestamp=timestamp)
            first_status,first_data=self.request_with_headers(method,path,body,headers)
            self.assertEqual(first_status,200,(event,first_status,first_data))
            replay_status,replay_data=self.request_with_headers(method,path,body,headers)
            self.assertEqual(replay_status,409,(event,replay_status,replay_data))
            self.assertEqual(json.loads(replay_data)["reason"],"replayed_nonce")
            unsigned_audit=self.audit_entries(event=event,decision="refused",reason="unsigned_request")
            replay_audit=self.audit_entries(event=event,decision="refused",reason="replayed_nonce")
            self.assertTrue(unsigned_audit,event)
            self.assertTrue(replay_audit,event)
            self.assertEqual(replay_audit[-1]["nonce"],f"route-replay-{event}-{index:04d}")

class BundleStoreCapabilityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.bundles=self.root/"bundles";self.bundles.mkdir(mode=0o700)
        self.store=share.BundleStore(self.bundles)
        self.key="a"*64

    def publish(self,key,payload,published_at=1):
        return self.store.publish(key,payload,"ed25519",published_at)

    def make_signed_bundle(self):
        seed=b"A"*32
        private=self.root/"alice.key"
        ed25519.write_private_key(private,seed)
        public=ed25519.public_from_seed(seed)
        ed25519.write_public_key_beside(private,public)
        key_id=hashlib.sha256(public).hexdigest()
        state=self.root/"evidence-state";state.mkdir(mode=0o700)
        report=dict(id="1"*32,baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=2_000_000_000)
        e.write_bundle(state,report,key_path=private,require_signed=True)
        bundle=share.export_local_bundle(state,private)["bundle"]
        return key_id,public,bundle

    def test_delete_one_version_keeps_rest(self):
        for version,payload in enumerate((b"one",b"two",b"three"),1):
            self.publish(self.key,payload,version)
        deleted=self.store.delete(self.key,version=2)
        self.assertEqual(deleted,1)
        self.assertEqual([item["version"] for item in self.store.list_entries()],[1,3])
        self.assertEqual(self.store.load(self.key,1)[0],b"one")
        self.assertEqual(self.store.load(self.key,3)[0],b"three")
        self.assertEqual(self.store.load(self.key)[0],b"three")
        with self.assertRaises(share._Refused) as caught:
            self.store.load(self.key,2)
        self.assertEqual(caught.exception.reason,"version_not_found")
        self.assertEqual(self.publish(self.key,b"four",4)["version"],4)
        self.assertFalse((self.bundles/self.key/"v000002.bundle").exists())
        self.assertTrue((self.bundles/self.key/"v000001.bundle").is_file())
        self.assertTrue((self.bundles/self.key/"v000003.bundle").is_file())

    def test_prune_keeps_newest(self):
        for version,payload in enumerate((b"one",b"two",b"three"),1):
            self.publish(self.key,payload,version)
        result=self.store.prune(self.key,keep=1,now=1000)
        self.assertEqual(result["removed_versions"],[1,2])
        self.assertEqual(result["kept_versions"],[3])
        self.assertEqual([item["version"] for item in self.store.list_entries()],[3])
        self.assertEqual(self.store.load(self.key)[0],b"three")
        with self.assertRaises(share._Refused) as caught:
            self.store.load(self.key,1)
        self.assertEqual(caught.exception.reason,"version_not_found")
        age_key="b"*64
        for version,stamp in enumerate((1,50,100),1):
            self.publish(age_key,f"age-{version}".encode(),stamp)
        aged=self.store.prune(age_key,older_than=20,now=110)
        self.assertEqual(aged["removed_versions"],[1,2])
        self.assertEqual(aged["kept_versions"],[3])
        newest_key="c"*64
        self.publish(newest_key,b"old-newest-1",1)
        self.publish(newest_key,b"old-newest-2",2)
        kept=self.store.prune(newest_key,keep=1,older_than=0,now=100000)
        self.assertEqual(kept["removed_versions"],[1])
        self.assertEqual(kept["kept_versions"],[2])
        self.assertEqual(self.store.load(newest_key)[0],b"old-newest-2")

    def test_prune_refuses_referenced_version(self):
        for version,payload in enumerate((b"one",b"two",b"three"),1):
            self.publish(self.key,payload,version)
        with self.assertRaisesRegex(ValueError,"referenced"):
            self.store.prune(self.key,keep=1,referenced={2},now=1000)
        self.assertEqual([item["version"] for item in self.store.list_entries()],[1,2,3])
        self.assertTrue((self.bundles/self.key/"v000002.bundle").is_file())
        auto_key="d"*64
        first=b"first-bundle"
        self.publish(auto_key,first,1)
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as archive:
            archive.writestr("manifest.json",json.dumps({
                "previous_bundle_sha256":share.sha256_hex(first)}))
        self.publish(auto_key,buffer.getvalue(),2)
        self.publish(auto_key,b"third-bundle",3)
        with self.assertRaisesRegex(ValueError,"referenced"):
            self.store.prune(auto_key,keep=2,now=1000)
        self.assertEqual([item["version"] for item in self.store.list_entries()
                          if item["key_id"]==auto_key],[1,2,3])

    def test_paging_walk_visits_once(self):
        key_a="a"*64;key_b="b"*64
        for version in (1,2,3):
            self.publish(key_a,f"a-{version}".encode(),version)
        for version in (1,2):
            self.publish(key_b,f"b-{version}".encode(),version)
        cursor=None;visited=[];pages=[]
        while True:
            page=self.store.list(page_size=2,cursor=cursor)
            pages.append([(item["key_id"],item["version"]) for item in page["entries"]])
            visited.extend(pages[-1])
            cursor=page["next_cursor"]
            if cursor is None:break
        expected=[(key_a,1),(key_a,2),(key_a,3),(key_b,1),(key_b,2)]
        self.assertEqual(pages,[[(key_a,1),(key_a,2)],[(key_a,3),(key_b,1)],[(key_b,2)]])
        self.assertEqual(visited,expected)
        self.assertEqual(len(visited),len(set(visited)))
        self.assertEqual(len(visited),len(expected))
        cursor=None;filtered=[]
        while True:
            page=self.store.list(key_id=key_b,page_size=1,cursor=cursor)
            filtered.extend(item["version"] for item in page["entries"])
            cursor=page["next_cursor"]
            if cursor is None:break
        self.assertEqual(filtered,[1,2])

    def test_paging_change_between_pages_no_repeat_or_drop(self):
        key="a"*64
        for version in range(1,6):
            self.publish(key,f"item-{version}".encode(),version)
        first=self.store.list(page_size=2)
        visited=[(item["key_id"],item["version"]) for item in first["entries"]]
        cursor=first["next_cursor"]
        self.assertEqual(visited,[(key,1),(key,2)])
        self.publish(key,b"item-6-added",6)
        self.publish("0"*64,b"new-key-added",1)
        self.store.delete(key,version=1)
        while cursor is not None:
            page=self.store.list(page_size=2,cursor=cursor)
            visited.extend((item["key_id"],item["version"]) for item in page["entries"])
            cursor=page["next_cursor"]
        self.assertEqual(visited,[(key,1),(key,2),(key,3),(key,4),(key,5)])
        self.assertEqual(len(visited),len(set(visited)))

    def test_migration_refuses_half_done_state(self):
        both_key="a"*64
        legacy=self.bundles/(both_key+".bundle")
        legacy.write_bytes(b"legacy-bytes")
        self.publish(both_key,b"versioned-bytes",1)
        with self.assertRaisesRegex(ValueError,"half-migrated"):
            self.store.migrate_legacy()
        self.assertEqual(legacy.read_bytes(),b"legacy-bytes")
        self.assertEqual(self.store.load(both_key)[0],b"versioned-bytes")
        half_dir=self.root/"half-bundles";half_dir.mkdir(mode=0o700)
        half_key="b"*64
        half_legacy=half_dir/(half_key+".bundle")
        half_legacy.write_bytes(b"legacy-bytes-2")
        key_dir=half_dir/half_key;key_dir.mkdir(mode=0o700)
        (key_dir/"v000001.bundle").write_bytes(b"partial-version")
        half_store=share.BundleStore(half_dir)
        with self.assertRaisesRegex(ValueError,"half-migrated"):
            half_store.migrate_legacy()
        self.assertEqual(half_legacy.read_bytes(),b"legacy-bytes-2")
        self.assertEqual((key_dir/"v000001.bundle").read_bytes(),b"partial-version")
        self.assertFalse((key_dir/share.INDEX_NAME).exists())

    def test_migration_keeps_bytes_and_signatures_valid(self):
        key_id,public,bundle=self.make_signed_bundle()
        legacy=self.bundles/(key_id+".bundle")
        legacy.write_bytes(bundle);os.chmod(legacy,0o600)
        result=self.store.migrate_legacy()
        self.assertEqual(result["migrated_count"],1)
        self.assertEqual(result["keys"],[key_id])
        self.assertEqual(result["migrated"][0]["version"],1)
        self.assertEqual(result["migrated"][0]["bundle_sha256"],share.sha256_hex(bundle))
        self.assertFalse(legacy.exists())
        loaded,meta=self.store.load(key_id)
        self.assertEqual(loaded,bundle)
        self.assertEqual(meta["version"],1)
        self.assertEqual(meta["key_id"],key_id)
        self.assertEqual(meta["signature_algorithm"],"ed25519")
        checked=share.verify_bundle_for_key(loaded,key_id,public)
        self.assertEqual(checked["verified"]["signature_status"],"valid")
        self.assertEqual(checked["verified"]["signature_algorithm"],"ed25519")
        self.assertEqual(checked["verified"]["key_id"],key_id)
        self.assertEqual(self.publish(key_id,b"next-bundle",10)["version"],2)
        self.assertEqual(self.store.migrate_legacy()["migrated_count"],0)

class BundleStoreRouteCapabilityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.server_state=self.root/"server-state";self.server_state.mkdir(mode=0o700)
        self.client_state=self.root/"client-state";self.client_state.mkdir(mode=0o700)
        self.policy_root=self.root/"strict-repo";self.policy_root.mkdir(mode=0o700)
        patch.policy_path(self.policy_root).write_text(
            json.dumps({"format":patch.POLICY_FORMAT,"require_signed":True},sort_keys=True)+"\n")
        self.assertTrue(patch.resolve_signing_policy(self.policy_root).get("require_signed"))
        self.private=self.root/"review.key"
        seed=b"A"*32
        ed25519.write_private_key(self.private,seed)
        os.chmod(self.private,0o600)
        public=ed25519.public_from_seed(seed)
        self.public=ed25519.write_public_key_beside(self.private,public)
        self.key_id=hashlib.sha256(public).hexdigest()
        self.server=share.ShareServer(host="127.0.0.1",port=0,
                                      allowed_public_keys=[self.public],
                                      data_dir=self.server_state,timestamp_window=60)
        self.server.start();self.addCleanup(self.server.stop)
        self.url=self.server.url

    def make_bundle(self,label):
        digest=hashlib.sha256(label.encode()).hexdigest()
        state=self.client_state/label;state.mkdir(mode=0o700)
        report=dict(id=digest[:32],baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=2_000_000_000)
        e.write_bundle(state,report,key_path=self.private,require_signed=True)
        return share.export_local_bundle(state,self.private)["bundle"]

    def test_network_delete_one_version_keeps_rest(self):
        bundles=[self.make_bundle(f"net-delete-{index}") for index in (1,2,3)]
        for bundle in bundles:
            share.publish_bundle(self.url,self.private,bundle)
        deleted=share.delete_bundle_version(self.url,self.private,self.key_id,2)
        self.assertEqual(deleted["status"],"deleted")
        self.assertEqual(deleted["route"],"delete_version")
        self.assertEqual(deleted["deleted_version"],2)
        self.assertEqual(deleted["evidence"]["operation"],"delete_version")
        listed=share.list_bundles(self.url,self.private)
        self.assertEqual([entry["version"] for entry in listed["entries"]],[1,3])
        self.assertEqual(share.fetch_bundle(self.url,self.private,self.key_id,version=1),bundles[0])
        self.assertEqual(share.fetch_bundle(self.url,self.private,self.key_id,version=3),bundles[2])
        with self.assertRaises(share.ShareClientError) as caught:
            share.fetch_bundle(self.url,self.private,self.key_id,version=2)
        self.assertEqual(caught.exception.status,404)
        self.assertEqual(caught.exception.reason,"version_not_found")
        accepted=[entry for entry in share.read_audit_entries(self.server.audit_path)
                  if entry.get("event")=="delete_version" and entry.get("decision")=="accepted"]
        self.assertTrue(accepted)
        self.assertEqual(accepted[-1]["evidence"]["version"],2)

    def test_network_prune_keeps_newest_and_refuses_referenced(self):
        bundles=[self.make_bundle(f"net-prune-{index}") for index in (1,2,3)]
        for bundle in bundles:
            share.publish_bundle(self.url,self.private,bundle)
        pruned=share.prune_bundles(self.url,self.private,key_id=self.key_id,keep=1,now=1000)
        self.assertEqual(pruned["status"],"pruned")
        self.assertEqual(pruned["removed_versions"],[1,2])
        self.assertEqual(pruned["kept_versions"],[3])
        self.assertEqual(pruned["evidence"]["operation"],"prune")
        self.assertEqual(share.fetch_bundle(self.url,self.private,self.key_id),bundles[2])
        share.publish_bundle(self.url,self.private,self.make_bundle("net-prune-4"))
        with self.assertRaises(share.ShareClientError) as caught:
            share.prune_bundles(self.url,self.private,key_id=self.key_id,keep=1,
                                referenced=[3],now=2000)
        self.assertEqual(caught.exception.status,409)
        self.assertEqual(caught.exception.reason,"prune_referenced_version")
        self.assertIn("referenced",caught.exception.response.get("detail",""))
        listed=share.list_bundles(self.url,self.private)
        self.assertEqual([entry["version"] for entry in listed["entries"]],[3,4])
        refused=[entry for entry in share.read_audit_entries(self.server.audit_path)
                 if entry.get("event")=="prune" and entry.get("decision")=="refused"]
        self.assertTrue(refused)
        self.assertEqual(refused[-1]["reason"],"prune_referenced_version")

    def test_network_paging_cursor_and_walk(self):
        bundles=[self.make_bundle(f"net-list-{index}") for index in (1,2,3)]
        for bundle in bundles:
            share.publish_bundle(self.url,self.private,bundle)
        first=share.list_bundles(self.url,self.private,page_size=2)
        self.assertEqual([entry["version"] for entry in first["entries"]],[1,2])
        self.assertTrue(first["has_more"])
        self.assertIsInstance(first["next_cursor"],str)
        share.publish_bundle(self.url,self.private,self.make_bundle("net-list-4"))
        second=share.list_bundles(self.url,self.private,page_size=2,cursor=first["next_cursor"])
        self.assertEqual([entry["version"] for entry in second["entries"]],[3])
        self.assertFalse(second["has_more"])
        self.assertIsNone(second["next_cursor"])
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(self.url,self.private,cursor="wrong-cursor")
        self.assertEqual(caught.exception.status,400)
        self.assertEqual(caught.exception.reason,"invalid_cursor")
        refused=[entry for entry in share.read_audit_entries(self.server.audit_path)
                 if entry.get("event")=="list" and entry.get("reason")=="invalid_cursor"]
        self.assertTrue(refused)

    def test_network_migrate_keeps_bytes_and_refuses_half_done(self):
        bundle=self.make_bundle("net-migrate")
        legacy=self.server.bundle_dir/(self.key_id+".bundle")
        legacy.write_bytes(bundle);os.chmod(legacy,0o600)
        migrated=share.migrate_bundles(self.url,self.private)
        self.assertEqual(migrated["status"],"migrated")
        self.assertEqual(migrated["migrated_count"],1)
        self.assertEqual(migrated["keys"],[self.key_id])
        self.assertEqual(migrated["evidence"]["operation"],"migrate")
        self.assertFalse(legacy.exists())
        fetched=share.fetch_bundle(self.url,self.private,self.key_id)
        self.assertEqual(fetched,bundle)
        checked=share.verify_bundle_for_key(fetched,self.key_id,ed25519.public_from_seed(b"A"*32))
        self.assertEqual(checked["verified"]["signature_status"],"valid")
        legacy.write_bytes(bundle);os.chmod(legacy,0o600)
        with self.assertRaises(share.ShareClientError) as caught:
            share.migrate_bundles(self.url,self.private)
        self.assertEqual(caught.exception.status,409)
        self.assertEqual(caught.exception.reason,"half_migrated_store")
        self.assertIn("half-migrated",caught.exception.response.get("detail",""))
        self.assertEqual(legacy.read_bytes(),bundle)
        refused=[entry for entry in share.read_audit_entries(self.server.audit_path)
                 if entry.get("event")=="migrate" and entry.get("decision")=="refused"]
        self.assertTrue(refused)
        self.assertEqual(refused[-1]["reason"],"half_migrated_store")

class NodeShareTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.node_a=self.root/"node-a"
        self.node_b=self.root/"node-b"
        self.setup_a=share.setup_node(self.node_a,node_id="server-a",chain_id="shared-chain",now=2_000_000_000)
        self.setup_b=share.setup_node(self.node_b,node_id="thinkpad-b",chain_id="shared-chain",now=2_000_000_001)
        self.server_a=self.make_server(self.node_a)
        self.server_b=self.make_server(self.node_b)

    def make_server(self,state):
        server=share.ShareServer(host="127.0.0.1",port=0,
                                 allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                 data_dir=state,timestamp_window=60)
        server.start();self.addCleanup(server.stop)
        return server

    def write_record(self,state,session_id,finished_at=2_000_000_000):
        report=dict(id=session_id,baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=finished_at)
        return e.write_bundle(state,report,key_path=state/share.NODE_KEY_NAME,require_signed=True)

    def test_node_setup_creates_files_with_right_modes(self):
        self.assertEqual(self.node_a.stat().st_mode & 0o777,0o700)
        self.assertEqual((self.node_a/"evidence").stat().st_mode & 0o777,0o700)
        for name in ("node.json","config.json","join.json","node.key","node.pub",
                     share.NODE_POLICY_NAME,share.NODE_EVENTS_NAME):
            path=self.node_a/name
            self.assertTrue(path.is_file(),name)
            self.assertEqual(path.stat().st_mode & 0o777,0o600,name)
        node=json.loads((self.node_a/"node.json").read_text(encoding="utf-8"))
        config=json.loads((self.node_a/"config.json").read_text(encoding="utf-8"))
        join=json.loads((self.node_a/"join.json").read_text(encoding="utf-8"))
        policy=json.loads((self.node_a/share.NODE_POLICY_NAME).read_text(encoding="utf-8"))
        self.assertEqual(node["format"],share.NODE_FORMAT)
        self.assertEqual(node["node_id"],"server-a")
        self.assertEqual(node["chain_id"],"shared-chain")
        self.assertEqual(node["key_algorithm"],"ed25519")
        self.assertEqual(node["signing_policy"],"strict")
        self.assertRegex(node["key_id"],r"^[0-9a-f]{64}$")
        self.assertEqual(config["format"],share.NODE_CONFIG_FORMAT)
        self.assertEqual(config["signing_policy"],"strict")
        self.assertIs(config["require_signed"],True)
        self.assertIs(config["require_peer_signature"],True)
        self.assertEqual(config["key_mode"],"0600")
        self.assertEqual(join["format"],share.NODE_JOIN_FORMAT)
        self.assertEqual(join["existing_chain"],"shared-chain")
        self.assertEqual(join["continues_chain"],"shared-chain")
        self.assertIs(join["joins_existing_chain"],True)
        self.assertIs(policy["require_signed"],True)
        self.assertEqual(policy["format"],patch.POLICY_FORMAT)
        material=share.load_signing_material(self.node_a/"node.key")
        public=share.load_public_material(self.node_a/"node.pub")
        self.assertEqual(material["key_id"],node["key_id"])
        self.assertEqual(public["key_id"],node["key_id"])
        self.assertEqual(self.setup_a["format"],share.NODE_SETUP_FORMAT)
        self.assertEqual(self.setup_a["status"],"ready")
        self.assertEqual(self.setup_a["files"]["node.key"]["mode"],"0600")
        self.assertEqual(self.setup_a["files"]["node.pub"]["mode"],"0600")
        self.assertEqual(self.setup_a["join"]["continues_chain"],"shared-chain")
        events=share.read_node_events(self.node_a)
        self.assertEqual(events[0]["event"],"setup")
        self.assertEqual(events[0]["decision"],"accepted")
        with self.assertRaises(share.NodeError) as caught:
            share.setup_node(self.node_a,node_id="again",chain_id="shared-chain")
        self.assertEqual(caught.exception.reason,"node_state_exists")

    def test_pull_lands_valid_bundle_and_shared_chain_extends(self):
        first=self.write_record(self.node_a,"1"*32)
        pulled=share.node_pull(self.node_b,self.server_a.url,self.node_a/"node.pub")
        self.assertTrue(pulled["ok"])
        self.assertEqual(pulled["status"],"accepted")
        self.assertEqual(pulled["records_landed"],1)
        self.assertEqual(pulled["chain_index"],0)
        self.assertEqual(pulled["head_record_id"],first["record_id"])
        self.assertTrue(pulled["peer_verified"])
        self.assertTrue(pulled["re_attested"])
        self.assertEqual(pulled["peer_key_id"],self.setup_a["key_id"])
        self.assertEqual(pulled["local_key_id"],self.setup_b["key_id"])
        record_path=self.node_b/"evidence"/(first["record_id"]+".json")
        verified=e.verify_bundle(record_path,public_key_path=self.node_b/"node.pub",require_signed=True)
        self.assertTrue(verified["valid"])
        self.assertEqual(verified["signature_status"],"valid")
        self.assertEqual(verified["key_id"],self.setup_b["key_id"])
        self.assertEqual(verified["chain_length"],1)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_b,self.server_a.url,self.node_a/"node.pub")
        self.assertEqual(caught.exception.reason,"duplicate_bundle")
        second=self.write_record(self.node_b,"2"*32,2_000_000_001)
        self.assertEqual(second["chain_index"],1)
        pushed=share.node_push(self.node_b,self.server_a.url)
        self.assertTrue(pushed["ok"])
        self.assertEqual(pushed["status"],"accepted")
        self.assertEqual(pushed["head_record_id"],second["record_id"])
        self.assertEqual(pushed["peer_version"],1)
        landed=share.node_pull(self.node_a,self.server_a.url,self.node_b/"node.pub")
        self.assertTrue(landed["ok"])
        self.assertEqual(landed["records_landed"],1)
        self.assertEqual(landed["chain_index"],1)
        self.assertEqual(landed["previous_chain_index"],0)
        self.assertEqual(landed["head_record_id"],second["record_id"])
        records_a=share._local_chain(share._load_node_state(self.node_a))
        records_b=share._local_chain(share._load_node_state(self.node_b))
        self.assertEqual(len(records_a),2)
        self.assertEqual(len(records_b),2)
        self.assertEqual([(record["record_id"],record["bundle_sha256"],record["chain_index"]) for record in records_a],
                         [(record["record_id"],record["bundle_sha256"],record["chain_index"]) for record in records_b])
        for state,key_id in ((self.node_a,self.setup_a["key_id"]),(self.node_b,self.setup_b["key_id"])):
            chain=share._local_chain(share._load_node_state(state))
            self.assertTrue(all(record["key_id"]==key_id for record in chain))
            head_path=state/"evidence"/(chain[-1]["record_id"]+".json")
            result=e.verify_bundle(head_path,public_key_path=state/"node.pub",require_signed=True)
            self.assertTrue(result["valid"])
            self.assertEqual(result["chain_length"],2)
            self.assertEqual(result["key_id"],key_id)
        events_b=share.read_node_events(self.node_b)
        self.assertTrue(any(item["event"]=="pull" and item["decision"]=="accepted" for item in events_b))
        self.assertTrue(any(item["event"]=="push" and item["decision"]=="accepted" for item in events_b))
        events_a=share.read_node_events(self.node_a)
        self.assertTrue(any(item["event"]=="pull" and item["decision"]=="accepted" for item in events_a))

    def test_pull_refuses_tampered_bundle_and_records_evidence(self):
        self.write_record(self.node_a,"3"*32)
        bundle=share.export_local_bundle(self.node_a,self.node_a/"node.key")["bundle"]
        tampered=bytearray(bundle);tampered[len(tampered)//2]^=0xFF;tampered=bytes(tampered)
        entry=self.server_a.bundle_store.publish(self.setup_a["key_id"],tampered,"ed25519",2_000_000_000)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_b,self.server_a.url,self.node_a/"node.pub",version=entry["version"])
        self.assertEqual(caught.exception.reason,"invalid_bundle")
        self.assertFalse((self.node_b/"evidence"/"head.json").exists())
        self.assertEqual(list((self.node_b/"evidence").glob("*.json")),[])
        refused=[item for item in share.read_node_events(self.node_b)
                 if item["event"]=="pull" and item["decision"]=="refused"]
        self.assertTrue(refused)
        last=refused[-1]
        self.assertEqual(last["code"],"invalid_bundle")
        self.assertEqual(last["bundle_sha256"],share.sha256_hex(tampered))
        self.assertEqual(last["evidence"]["operation"],"pull")
        self.assertEqual(last["evidence"]["code"],"invalid_bundle")
        self.assertIs(last["evidence"]["verified"],False)

    def test_chain_gap_is_refused_and_recorded(self):
        local=self.write_record(self.node_b,"4"*32)
        self.write_record(self.node_a,"5"*32)
        self.write_record(self.node_a,"6"*32,2_000_000_001)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_b,self.server_a.url,self.node_a/"node.pub")
        self.assertEqual(caught.exception.reason,"chain_gap")
        self.assertIn("diverges",caught.exception.detail)
        chain_b=share._local_chain(share._load_node_state(self.node_b))
        self.assertEqual([record["record_id"] for record in chain_b],[local["record_id"]])
        refused=[item for item in share.read_node_events(self.node_b)
                 if item["event"]=="pull" and item["decision"]=="refused"]
        self.assertTrue(refused)
        last=refused[-1]
        self.assertEqual(last["code"],"chain_gap")
        self.assertEqual(last["chain_index"],0)
        self.assertEqual(last["head_record_id"],local["record_id"])
        self.assertEqual(last["evidence"]["local"]["head_record_id"],local["record_id"])
        self.assertEqual(last["evidence"]["peer"]["chain_index"],1)

    def test_push_refuses_duplicate_and_invalid_bundle(self):
        first=self.write_record(self.node_a,"7"*32)
        pushed=share.node_push(self.node_a,self.server_b.url)
        self.assertTrue(pushed["ok"])
        self.assertEqual(pushed["status"],"accepted")
        self.assertEqual(pushed["head_record_id"],first["record_id"])
        self.assertEqual(pushed["peer_version"],1)
        versions_before=[item for item in self.server_b.bundle_store.list_entries()
                         if item["key_id"]==self.setup_a["key_id"]]
        self.assertEqual(len(versions_before),1)
        with self.assertRaises(share.NodeError) as caught:
            share.node_push(self.node_a,self.server_b.url)
        self.assertEqual(caught.exception.reason,"duplicate_bundle")
        self.assertIn("already holds",caught.exception.detail)
        versions_after=[item for item in self.server_b.bundle_store.list_entries()
                        if item["key_id"]==self.setup_a["key_id"]]
        self.assertEqual(versions_after,versions_before)
        refused=[item for item in share.read_node_events(self.node_a)
                 if item["event"]=="push" and item["decision"]=="refused"]
        self.assertTrue(refused)
        last=refused[-1]
        self.assertEqual(last["code"],"duplicate_bundle")
        self.assertEqual(last["head_record_id"],first["record_id"])
        self.assertIn(last["evidence"]["duplicate_reason"],("digest","chain_head"))
        bundle=share.export_local_bundle(self.node_a,self.node_a/"node.key")["bundle"]
        tampered=bytearray(bundle);tampered[len(tampered)//2]^=0xFF
        tampered_path=self.root/"tampered-push.zip"
        tampered_path.write_bytes(bytes(tampered));os.chmod(tampered_path,0o600)
        with self.assertRaises(share.NodeError) as caught_bad:
            share.node_push(self.node_a,self.server_b.url,bundle_path=tampered_path)
        self.assertEqual(caught_bad.exception.reason,"invalid_bundle")
        versions_final=[item for item in self.server_b.bundle_store.list_entries()
                        if item["key_id"]==self.setup_a["key_id"]]
        self.assertEqual(versions_final,versions_before)
        refused_invalid=[item for item in share.read_node_events(self.node_a)
                         if item["event"]=="push" and item["decision"]=="refused"
                         and item["code"]=="invalid_bundle"]
        self.assertTrue(refused_invalid)
        self.assertEqual(refused_invalid[-1]["bundle_sha256"],share.sha256_hex(bytes(tampered)))
        self.assertIs(refused_invalid[-1]["evidence"]["verified"],False)

    def test_node_cli_setup_pull_and_refused_output(self):
        cli_state=self.root/"cli-node"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["node-setup","--state",str(cli_state),"--node-id","thinkpad-cli",
                           "--chain-id","shared-chain"])
        self.assertEqual(rc,0,out.getvalue())
        self.assertTrue(out.getvalue().startswith("NODE_SETUP "))
        setup=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertEqual(setup["format"],share.NODE_SETUP_FORMAT)
        self.assertEqual(setup["node_id"],"thinkpad-cli")
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["node-setup","--state",str(cli_state),"--chain-id","shared-chain"])
        self.assertEqual(rc,2)
        refused=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertEqual(refused["format"],share.NODE_REFUSED_FORMAT)
        self.assertEqual(refused["status"],"refused")
        self.assertEqual(refused["command"],"node-setup")
        self.assertEqual(refused["code"],"node_state_exists")
        self.assertIs(refused["ok"],False)
        first=self.write_record(self.node_a,"8"*32)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["node-pull","--state",str(self.node_b),"--peer-url",self.server_a.url,
                           "--peer-public-key",str(self.node_a/"node.pub")])
        self.assertEqual(rc,0,out.getvalue())
        self.assertTrue(out.getvalue().startswith("NODE_PULL "))
        pulled=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertEqual(pulled["format"],share.NODE_PULL_FORMAT)
        self.assertEqual(pulled["code"],"accepted")
        self.assertEqual(pulled["head_record_id"],first["record_id"])
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["pull","--state",str(self.node_b),"--peer-url",self.server_a.url,
                           "--peer-public-key",str(self.node_a/"node.pub")])
        self.assertEqual(rc,2)
        self.assertTrue(out.getvalue().startswith("NODE_REFUSED "))
        refused=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertEqual(refused["format"],share.NODE_REFUSED_FORMAT)
        self.assertEqual(refused["command"],"node-pull")
        self.assertEqual(refused["code"],"duplicate_bundle")
        self.assertEqual(refused["reason"],"duplicate_bundle")

class NodeRevocationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.node_a=self.root/"node-a"
        self.node_b=self.root/"node-b"
        self.setup_a=share.setup_node(self.node_a,node_id="server-a",chain_id="shared-chain",now=2_000_000_000)
        self.setup_b=share.setup_node(self.node_b,node_id="thinkpad-b",chain_id="shared-chain",now=2_000_000_001)
        self.server_a=self.make_server(self.node_a)
        self.server_b=self.make_server(self.node_b)

    def make_server(self,state,host="127.0.0.1"):
        server=share.ShareServer(host=host,port=0,
                                 allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                 data_dir=state,timestamp_window=60)
        server.start();self.addCleanup(server.stop)
        return server

    def write_record(self,state,session_id,finished_at=2_000_000_000):
        report=dict(id=session_id,baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=finished_at)
        return e.write_bundle(state,report,key_path=state/share.NODE_KEY_NAME,require_signed=True)

    def prepare_shared_chain_with_known_b(self):
        first=self.write_record(self.node_a,"1"*32,2_000_000_000)
        pulled_b=share.node_pull(self.node_b,self.server_a.url,self.node_a/"node.pub")
        self.assertEqual(pulled_b["records_landed"],1)
        second=self.write_record(self.node_b,"2"*32,2_000_000_002)
        landed_a=share.node_pull(self.node_a,self.server_b.url,self.node_b/"node.pub")
        self.assertEqual(landed_a["record_ids"],[second["record_id"]])
        known=json.loads((self.node_a/share.NODE_KNOWN_KEYS_NAME).read_text(encoding="utf-8"))
        self.assertIn(self.setup_b["key_id"],known["keys"])
        return first,second

    def revoke_b_at_a(self,reason="left group",now=2_000_000_010):
        return share.node_revoke(self.node_a,self.setup_b["key_id"],reason=reason,now=now)

    def test_revocation_record_is_signed_and_appended(self):
        first,second=self.prepare_shared_chain_with_known_b()
        revoked=self.revoke_b_at_a(reason="left group",now=2_000_000_010)
        self.assertEqual(revoked["format"],share.NODE_REVOKE_FORMAT)
        self.assertTrue(revoked["ok"])
        self.assertEqual(revoked["status"],"revoked")
        self.assertEqual(revoked["code"],"accepted")
        self.assertEqual(revoked["node_id"],"server-a")
        self.assertEqual(revoked["key_id"],self.setup_a["key_id"])
        self.assertEqual(revoked["revoked_key_id"],self.setup_b["key_id"])
        self.assertEqual(revoked["signed_by_node_id"],"server-a")
        self.assertEqual(revoked["signed_by_key_id"],self.setup_a["key_id"])
        self.assertEqual(revoked["revoked_at"],2_000_000_010)
        self.assertEqual(revoked["reason"],"left group")
        self.assertEqual(revoked["chain_index"],2)
        self.assertEqual(revoked["chain_length"],3)
        self.assertEqual(revoked["previous_record_id"],second["record_id"])
        record=revoked["record"]
        self.assertEqual(record["format"],e.FORMAT)
        self.assertEqual(record["record_type"],share.NODE_REVOCATION_RECORD_TYPE)
        self.assertEqual(record["record_id"],revoked["record_id"])
        self.assertEqual(record["session_id"],record["record_id"])
        self.assertEqual(record["session_sequence"],0)
        self.assertEqual(record["key_id"],self.setup_a["key_id"])
        self.assertEqual(record["revoked_key_id"],self.setup_b["key_id"])
        self.assertEqual(record["signed_by_node_id"],"server-a")
        self.assertEqual(record["revoked_at"],2_000_000_010)
        self.assertEqual(record["reason"],"left group")
        self.assertEqual(record["previous_record_id"],second["record_id"])
        self.assertEqual(record["previous_bundle_sha256"],second["bundle_sha256"])
        self.assertEqual(record["signature_algorithm"],patch.SIGNATURE_ALGORITHM_ED25519)
        self.assertRegex(record["signature"],r"^[0-9a-f]{128}$")
        record_path=self.node_a/"evidence"/(record["record_id"]+".json")
        on_disk=json.loads(record_path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk,record)
        verified=e.verify_bundle(record_path,public_key_path=self.node_a/"node.pub",require_signed=True)
        self.assertTrue(verified["valid"],verified.get("error"))
        self.assertEqual(verified["signature_status"],"valid")
        self.assertEqual(verified["key_id"],self.setup_a["key_id"])
        self.assertEqual(verified["record_type"],"revocation")
        self.assertEqual(verified["chain_length"],3)
        self.assertEqual([item["record_type"] for item in verified["chain"]],
                         ["revocation","session","session"])
        head=json.loads((self.node_a/"evidence"/e.HEAD_NAME).read_text(encoding="utf-8"))
        self.assertEqual(head["record_id"],record["record_id"])
        self.assertEqual(head["chain_index"],2)
        self.assertIn(self.setup_b["key_id"],share.read_node_revocations(self.node_a))
        node_state=share._load_node_state(self.node_a)
        self.assertIn(self.setup_b["key_id"],node_state["known_keys"])
        entry=node_state["revocations"][self.setup_b["key_id"]]
        self.assertEqual(entry["record_id"],record["record_id"])
        self.assertEqual(entry["bundle_sha256"],record["bundle_sha256"])
        self.assertEqual(entry["signed_by_node_id"],"server-a")
        self.assertEqual(entry["revoked_at"],2_000_000_010)
        self.assertEqual(entry["reason"],"left group")
        self.assertEqual(entry["chain_index"],2)
        self.assertEqual((self.node_a/share.NODE_REVOCATIONS_NAME).stat().st_mode & 0o777,0o600)
        events=share.read_node_events(self.node_a)
        self.assertEqual(events[-1]["event"],"revoke")
        self.assertEqual(events[-1]["decision"],"accepted")
        self.assertEqual(events[-1]["revoked_key_id"],self.setup_b["key_id"])

    def test_revocation_of_unknown_key_is_refused(self):
        before=sorted(path.name for path in (self.node_a/"evidence").iterdir())
        bogus="f"*64
        with self.assertRaises(share.NodeError) as caught:
            share.node_revoke(self.node_a,bogus,reason="unknown",now=2_000_000_010)
        self.assertEqual(caught.exception.reason,"unknown_key")
        self.assertEqual(caught.exception.evidence["event"],"revoke")
        self.assertEqual(caught.exception.evidence["decision"],"refused")
        self.assertEqual(caught.exception.evidence["code"],"unknown_key")
        self.assertEqual(caught.exception.evidence["revoked_key_id"],bogus)
        self.assertEqual(sorted(path.name for path in (self.node_a/"evidence").iterdir()),before)
        self.assertNotIn(bogus,share.read_node_revocations(self.node_a))
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["node-revoke","--state",str(self.node_a),"--key-id",bogus,
                           "--reason","unknown"])
        self.assertEqual(rc,2,out.getvalue())
        self.assertTrue(out.getvalue().startswith("NODE_REFUSED "),out.getvalue())
        payload=json.loads(out.getvalue().split(" ",1)[1])
        self.assertEqual(payload["format"],share.NODE_REFUSED_FORMAT)
        self.assertEqual(payload["command"],"node-revoke")
        self.assertEqual(payload["code"],"unknown_key")
        self.assertNotIn(bogus,share.read_node_revocations(self.node_a))

    def test_pull_of_revoked_key_bundle_is_refused(self):
        self.prepare_shared_chain_with_known_b()
        self.revoke_b_at_a()
        before=share._local_chain(share._load_node_state(self.node_a))
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,self.server_b.url,self.node_b/"node.pub")
        self.assertEqual(caught.exception.reason,"revoked_key")
        self.assertEqual(caught.exception.evidence["event"],"pull")
        self.assertEqual(caught.exception.evidence["decision"],"refused")
        self.assertEqual(caught.exception.evidence["code"],"revoked_key")
        self.assertEqual(caught.exception.evidence["revoked_key_id"],self.setup_b["key_id"])
        after=share._local_chain(share._load_node_state(self.node_a))
        self.assertEqual([record["record_id"] for record in after],
                         [record["record_id"] for record in before])
        self.assertEqual(len(after),3)
        self.assertEqual(after[-1]["record_type"],"revocation")
        # A valid bundle whose chain contains a revocation for its own signing key
        # is refused even on a node with no local revocation entry.
        node_c=self.root/"node-c"
        setup_c=share.setup_node(node_c,node_id="node-c",chain_id="shared-chain",now=2_000_000_003)
        self.write_record(node_c,"3"*32,2_000_000_004)
        share.node_revoke(node_c,setup_c["key_id"],reason="leaving",now=2_000_000_011)
        exported_c=share.export_local_bundle(node_c,node_c/share.NODE_KEY_NAME)
        node_d=self.root/"node-d"
        share.setup_node(node_d,node_id="node-d",chain_id="shared-chain",now=2_000_000_005)
        plain_dir=self.root/"plain-store"
        plain=share.ShareServer(host="127.0.0.1",port=0,
                                allowed_public_keys=[self.node_a/"node.pub",node_c/"node.pub",
                                                     node_d/"node.pub"],
                                data_dir=plain_dir,timestamp_window=60)
        plain.start();self.addCleanup(plain.stop)
        published=share.publish_bundle(plain.url,node_c/share.NODE_KEY_NAME,exported_c["bundle"])
        self.assertTrue(published["ok"])
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(node_d,plain.url,node_c/"node.pub",now=2_000_000_012)
        self.assertEqual(caught.exception.reason,"revoked_key")
        self.assertIn("chain contains a revocation for the peer key",caught.exception.detail)
        self.assertEqual(caught.exception.evidence["code"],"revoked_key")
        self.assertEqual(caught.exception.evidence["revoked_key_id"],setup_c["key_id"])
        self.assertEqual(caught.exception.evidence["evidence"]["revoked_record"]["revoked_key_id"],
                         setup_c["key_id"])
        self.assertEqual(share._local_chain(share._load_node_state(node_d)),[])
        self.assertIn(setup_c["key_id"],share.read_node_revocations(node_d))

    def test_push_from_revoked_key_is_refused(self):
        self.prepare_shared_chain_with_known_b()
        self.revoke_b_at_a()
        b_key=self.node_b/share.NODE_KEY_NAME
        exported_b=share.export_local_bundle(self.node_b,b_key)
        with self.assertRaises(share.ShareClientError) as caught:
            share.publish_bundle(self.server_a.url,b_key,exported_b["bundle"])
        self.assertEqual(caught.exception.status,403)
        self.assertEqual(caught.exception.reason,"revoked_key")
        with self.assertRaises(share.NodeError) as caught:
            share.node_push(self.node_b,self.server_a.url)
        self.assertEqual(caught.exception.reason,"revoked_key")
        self.assertEqual(caught.exception.evidence["event"],"push")
        self.assertEqual(caught.exception.evidence["decision"],"refused")
        self.assertEqual(caught.exception.evidence["code"],"revoked_key")
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["node-push","--state",str(self.node_b),"--peer-url",self.server_a.url])
        self.assertEqual(rc,2,out.getvalue())
        self.assertTrue(out.getvalue().startswith("NODE_REFUSED "),out.getvalue())
        payload=json.loads(out.getvalue().split(" ",1)[1])
        self.assertEqual(payload["code"],"revoked_key")
        refused=[entry for entry in share.read_audit_entries(self.server_a.audit_path)
                 if entry.get("decision")=="refused" and entry.get("reason")=="revoked_key"]
        self.assertTrue(refused)
        self.assertTrue(all(entry.get("key_id")==self.setup_b["key_id"] for entry in refused))

    def test_revoked_node_stops_after_pull_chain_has_own_revocation(self):
        self.prepare_shared_chain_with_known_b()
        self.revoke_b_at_a()
        exported_a=share.export_local_bundle(self.node_a,self.node_a/share.NODE_KEY_NAME)
        plain_dir=self.root/"plain-a-store"
        plain=share.ShareServer(host="127.0.0.1",port=0,
                                allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                data_dir=plain_dir,timestamp_window=60)
        plain.start();self.addCleanup(plain.stop)
        published=share.publish_bundle(plain.url,self.node_a/share.NODE_KEY_NAME,exported_a["bundle"])
        self.assertTrue(published["ok"])
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_b,plain.url,self.node_a/"node.pub")
        self.assertEqual(caught.exception.reason,"revoked_key")
        self.assertIn("chain contains a revocation for the local node key",caught.exception.detail)
        self.assertEqual(caught.exception.evidence["revoked_key_id"],self.setup_b["key_id"])
        self.assertIn(self.setup_b["key_id"],share.read_node_revocations(self.node_b))
        chain_b=share._local_chain(share._load_node_state(self.node_b))
        self.assertEqual(len(chain_b),2)
        self.assertNotIn("revocation",[record.get("record_type") for record in chain_b])
        with self.assertRaises(share.NodeError) as caught:
            share.node_push(self.node_b,plain.url)
        self.assertEqual(caught.exception.reason,"revoked_key")
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_b,plain.url,self.node_a/"node.pub")
        self.assertEqual(caught.exception.reason,"revoked_key")

    def test_revocation_survives_restart_and_blocks_every_signed_route(self):
        self.prepare_shared_chain_with_known_b()
        self.revoke_b_at_a(reason="left group",now=2_000_000_010)
        revocations_before=share.read_node_revocations(self.node_a)
        self.assertIn(self.setup_b["key_id"],revocations_before)
        self.server_a.stop()
        restarted=share.ShareServer(host="127.0.0.1",port=0,
                                    allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                    data_dir=self.node_a,timestamp_window=60)
        restarted.start();self.addCleanup(restarted.stop)
        self.assertEqual(restarted.revoked_key_ids(),{self.setup_b["key_id"]})
        self.assertEqual(share.read_node_revocations(self.node_a),revocations_before)
        b_key=self.node_b/share.NODE_KEY_NAME
        a_key=self.node_a/share.NODE_KEY_NAME
        exported_b=share.export_local_bundle(self.node_b,b_key)
        calls=(
            ("list",lambda:share.list_bundles(restarted.url,b_key)),
            ("publish",lambda:share.publish_bundle(restarted.url,b_key,exported_b["bundle"])),
            ("fetch",lambda:share.fetch_bundle(restarted.url,b_key,self.setup_a["key_id"])),
            ("delete",lambda:share.delete_bundle(restarted.url,b_key,self.setup_b["key_id"])),
            ("delete_version",lambda:share.delete_bundle_version(restarted.url,b_key,
                                                                 self.setup_b["key_id"],1)),
            ("prune",lambda:share.prune_bundles(restarted.url,b_key,keep=1)),
            ("migrate",lambda:share.migrate_bundles(restarted.url,b_key)),
        )
        for route,fn in calls:
            with self.subTest(route=route):
                with self.assertRaises(share.ShareClientError) as caught:
                    fn()
                self.assertEqual(caught.exception.status,403)
                self.assertEqual(caught.exception.reason,"revoked_key")
        entries=share.read_audit_entries(restarted.audit_path)
        refused={entry.get("event") for entry in entries
                 if entry.get("decision")=="refused" and entry.get("reason")=="revoked_key"}
        self.assertEqual(refused,{"list","publish","fetch","delete","delete_version","prune","migrate"})
        listed=share.list_bundles(restarted.url,a_key)
        self.assertEqual(listed["status"],"listed")
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,restarted.url,self.node_a/"node.pub")
        self.assertIn(caught.exception.reason,("duplicate_bundle","chain_gap"))

class NodeKeyDiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.node_a=self.root/"node-a"
        self.node_b=self.root/"node-b"
        self.setup_a=share.setup_node(self.node_a,node_id="server-a",chain_id="shared-chain",now=2_000_000_000)
        self.setup_b=share.setup_node(self.node_b,node_id="thinkpad-b",chain_id="shared-chain",now=2_000_000_001)
        self.assertEqual(share.read_node_known_keys(self.node_a),{})
        self.assertEqual(share.read_node_known_keys(self.node_b),{})
        self.server_a=self.make_server(self.node_a)
        self.server_b=self.make_server(self.node_b)

    def make_server(self,state):
        server=share.ShareServer(host="127.0.0.1",port=0,
                                 allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                 data_dir=state,timestamp_window=60)
        server.start();self.addCleanup(server.stop)
        return server

    def public_hex(self,state):
        return share.load_public_material(state/"node.pub")["public"].hex()

    def write_record(self,state,session_id,finished_at=2_000_000_000):
        report=dict(id=session_id,baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=finished_at)
        return e.write_bundle(state,report,key_path=state/share.NODE_KEY_NAME,require_signed=True)

    def tamper_bundle_signature(self,bundle_bytes):
        with zipfile.ZipFile(io.BytesIO(bundle_bytes),"r") as archive:
            items={name:archive.read(name) for name in archive.namelist()}
        manifest=json.loads(items[share.p.MANIFEST_NAME].decode("utf-8"))
        record_id=manifest["record_order"][0]["record_id"]
        record_name=share.p.RECORDS_DIR+"/"+record_id+".json"
        record=json.loads(items[record_name].decode("utf-8"))
        record["signature"]="0"*128
        items[record_name]=d.canonical(record).encode("utf-8")
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as target:
            for name,data in items.items():
                target.writestr(name,data)
        return out.getvalue()

    def test_key_is_discovered_from_verified_pull(self):
        first=self.write_record(self.node_a,"1"*32,2_000_000_000)
        a_record=json.loads((self.node_a/"evidence"/(first["record_id"]+".json")).read_text(encoding="utf-8"))
        self.assertEqual(a_record["signing_node_id"],"server-a")
        self.assertEqual(a_record["signing_public_key"],self.public_hex(self.node_a))
        self.assertEqual(a_record["key_id"],self.setup_a["key_id"])
        pulled=share.node_pull(self.node_b,self.server_a.url,now=2_000_000_010)
        self.assertEqual(pulled["status"],"accepted")
        self.assertEqual(pulled["code"],"accepted")
        self.assertTrue(pulled["peer_discovered"])
        self.assertEqual(pulled["peer_key_id"],self.setup_a["key_id"])
        self.assertEqual(pulled["records_landed"],1)
        self.assertEqual(pulled["head_record_id"],first["record_id"])
        known=share.read_node_known_keys(self.node_b)
        self.assertEqual(set(known),{self.setup_a["key_id"]})
        entry=known[self.setup_a["key_id"]]
        self.assertEqual(entry["key_id"],self.setup_a["key_id"])
        self.assertEqual(entry["public_key"],self.public_hex(self.node_a))
        self.assertEqual(entry["node_id"],"server-a")
        self.assertEqual(entry["record_id"],first["record_id"])
        self.assertEqual(entry["chain_index"],0)
        self.assertEqual(entry["source"],"pull")
        self.assertEqual(entry["time"],2_000_000_010)
        self.assertEqual(entry["first_seen"],2_000_000_010)
        self.assertEqual((self.node_b/share.NODE_KNOWN_KEYS_NAME).stat().st_mode & 0o777,0o600)
        chain_b=share._local_chain(share._load_node_state(self.node_b))
        self.assertEqual(len(chain_b),1)
        self.assertEqual(chain_b[0]["signing_node_id"],"thinkpad-b")
        self.assertEqual(chain_b[0]["signing_public_key"],self.public_hex(self.node_b))
        self.assertEqual(chain_b[0]["key_id"],self.setup_b["key_id"])
        events=share.read_node_events(self.node_b)
        last=events[-1]
        self.assertEqual(last["event"],"pull")
        self.assertEqual(last["decision"],"accepted")
        self.assertEqual(last["evidence"]["known_key"],entry)
        self.assertIs(last["evidence"]["known_key_added"],True)
        self.assertIs(last["evidence"]["peer_discovered"],True)
        # The key was discovered with no peer public key file or key id argument.
        self.assertEqual(share.read_node_known_keys(self.node_a),{})

    def test_key_is_not_added_from_unverified_bundle(self):
        self.write_record(self.node_b,"2"*32,2_000_000_000)
        exported=share.export_local_bundle(self.node_b,self.node_b/share.NODE_KEY_NAME)
        tampered=self.tamper_bundle_signature(exported["bundle"])
        plain_dir=self.root/"plain-unverified"
        plain=share.ShareServer(host="127.0.0.1",port=0,
                                allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                data_dir=plain_dir,timestamp_window=60)
        plain.start();self.addCleanup(plain.stop)
        plain.store_bundle_version(self.setup_b["key_id"],tampered,
                                   patch.SIGNATURE_ALGORITHM_ED25519,2_000_000_001)
        self.assertEqual(share.read_node_known_keys(self.node_a),{})
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,plain.url,now=2_000_000_010)
        self.assertEqual(caught.exception.reason,"invalid_bundle")
        self.assertEqual(caught.exception.evidence["event"],"pull")
        self.assertEqual(caught.exception.evidence["decision"],"refused")
        self.assertEqual(caught.exception.evidence["code"],"invalid_bundle")
        self.assertIs(caught.exception.evidence["evidence"]["verified"],False)
        self.assertIs(caught.exception.evidence["evidence"]["discovered_key_not_added"],True)
        self.assertEqual(share.read_node_known_keys(self.node_a),{})
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,plain.url,self.node_b/"node.pub",version=1,now=2_000_000_011)
        self.assertEqual(caught.exception.reason,"invalid_bundle")
        self.assertEqual(share.read_node_known_keys(self.node_a),{})
        self.assertFalse((self.node_a/"evidence"/"head.json").exists())
        self.assertEqual(list((self.node_a/"evidence").glob("*.json")),[])

    def test_conflicting_key_for_same_node_id_is_refused(self):
        b_record=self.write_record(self.node_b,"2"*32,2_000_000_000)
        pulled=share.node_pull(self.node_a,self.server_b.url,self.node_b/"node.pub",now=2_000_000_010)
        self.assertEqual(pulled["status"],"accepted")
        known_before=share.read_node_known_keys(self.node_a)
        self.assertIn(self.setup_b["key_id"],known_before)
        self.assertEqual(known_before[self.setup_b["key_id"]]["node_id"],"thinkpad-b")
        chain_before=share._local_chain(share._load_node_state(self.node_a))
        node_c=self.root/"node-c"
        setup_c=share.setup_node(node_c,node_id="thinkpad-b",chain_id="shared-chain",now=2_000_000_002)
        self.assertNotEqual(setup_c["key_id"],self.setup_b["key_id"])
        self.write_record(node_c,"3"*32,2_000_000_003)
        exported_c=share.export_local_bundle(node_c,node_c/share.NODE_KEY_NAME)
        plain_dir=self.root/"plain-conflict"
        plain=share.ShareServer(host="127.0.0.1",port=0,
                                allowed_public_keys=[self.node_a/"node.pub",node_c/"node.pub"],
                                data_dir=plain_dir,timestamp_window=60)
        plain.start();self.addCleanup(plain.stop)
        published=share.publish_bundle(plain.url,node_c/share.NODE_KEY_NAME,exported_c["bundle"])
        self.assertTrue(published["ok"])
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,plain.url,node_c/"node.pub",now=2_000_000_011)
        self.assertEqual(caught.exception.reason,"conflicting_node_key")
        self.assertEqual(caught.exception.evidence["event"],"pull")
        self.assertEqual(caught.exception.evidence["decision"],"refused")
        self.assertEqual(caught.exception.evidence["code"],"conflicting_node_key")
        self.assertIn("already known",caught.exception.detail)
        self.assertIn("node id thinkpad-b",caught.exception.detail)
        self.assertEqual(caught.exception.evidence["evidence"]["proposed_key_id"],setup_c["key_id"])
        self.assertEqual(caught.exception.evidence["evidence"]["proposed_node_id"],"thinkpad-b")
        self.assertEqual(share.read_node_known_keys(self.node_a),known_before)
        chain_after=share._local_chain(share._load_node_state(self.node_a))
        self.assertEqual([record["record_id"] for record in chain_after],
                         [record["record_id"] for record in chain_before])
        self.assertEqual([record["record_id"] for record in chain_before],[b_record["record_id"]])

    def test_discovered_key_can_be_revoked_and_later_records_refused(self):
        first=self.write_record(self.node_a,"1"*32,2_000_000_000)
        pulled_b=share.node_pull(self.node_b,self.server_a.url,now=2_000_000_010)
        self.assertEqual(pulled_b["status"],"accepted")
        second=self.write_record(self.node_b,"2"*32,2_000_000_011)
        pulled_a=share.node_pull(self.node_a,self.server_b.url,now=2_000_000_012)
        self.assertEqual(pulled_a["status"],"accepted")
        self.assertTrue(pulled_a["peer_discovered"])
        known_a=share.read_node_known_keys(self.node_a)
        self.assertIn(self.setup_b["key_id"],known_a)
        discovered=known_a[self.setup_b["key_id"]]
        self.assertEqual(discovered["public_key"],self.public_hex(self.node_b))
        self.assertEqual(discovered["node_id"],"thinkpad-b")
        self.assertEqual(discovered["record_id"],second["record_id"])
        self.assertEqual(discovered["time"],2_000_000_012)
        revoked=share.node_revoke(self.node_a,self.setup_b["key_id"],
                                  reason="discovered key left",now=2_000_000_013)
        self.assertEqual(revoked["status"],"revoked")
        self.assertEqual(revoked["revoked_key_id"],self.setup_b["key_id"])
        self.assertEqual(revoked["chain_index"],2)
        third=self.write_record(self.node_b,"3"*32,2_000_000_014)
        self.assertEqual(third["chain_index"],2)
        chain_before=share._local_chain(share._load_node_state(self.node_a))
        self.assertEqual(len(chain_before),3)
        self.assertEqual(chain_before[-1]["record_type"],"revocation")
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,self.server_b.url,now=2_000_000_015)
        self.assertEqual(caught.exception.reason,"revoked_key")
        self.assertEqual(caught.exception.evidence["event"],"pull")
        self.assertEqual(caught.exception.evidence["decision"],"refused")
        self.assertEqual(caught.exception.evidence["code"],"revoked_key")
        self.assertEqual(caught.exception.evidence["revoked_key_id"],self.setup_b["key_id"])
        chain_after=share._local_chain(share._load_node_state(self.node_a))
        self.assertEqual([record["record_id"] for record in chain_after],
                         [record["record_id"] for record in chain_before])
        self.assertNotIn(third["record_id"],[record["record_id"] for record in chain_after])
        with self.assertRaises(share.NodeError) as caught:
            share.node_push(self.node_b,self.server_a.url,now=2_000_000_016)
        self.assertEqual(caught.exception.reason,"revoked_key")
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(self.server_a.url,self.node_b/share.NODE_KEY_NAME)
        self.assertEqual(caught.exception.status,403)
        self.assertEqual(caught.exception.reason,"revoked_key")

class NodeKeyRotationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.node_a=self.root/"node-a"
        self.node_b=self.root/"node-b"
        self.setup_a=share.setup_node(self.node_a,node_id="server-a",chain_id="shared-chain",now=2_000_000_000)
        self.setup_b=share.setup_node(self.node_b,node_id="thinkpad-b",chain_id="shared-chain",now=2_000_000_001)
        self.server_a=self.make_server(self.node_a)
        self.server_b=self.make_server(self.node_b)

    def make_server(self,state):
        server=share.ShareServer(host="127.0.0.1",port=0,
                                 allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                 data_dir=state,timestamp_window=60)
        server.start();self.addCleanup(server.stop)
        return server

    def write_record(self,state,session_id,finished_at=2_000_000_000):
        report=dict(id=session_id,baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=finished_at)
        return e.write_bundle(state,report,key_path=state/share.NODE_KEY_NAME,require_signed=True)

    def backup_b_keys(self):
        old_key=self.root/"old-b.key";old_key.write_bytes((self.node_b/"node.key").read_bytes());old_key.chmod(0o600)
        old_pub=self.root/"old-b.pub";old_pub.write_bytes((self.node_b/"node.pub").read_bytes());old_pub.chmod(0o600)
        return old_key,old_pub

    def prepare_chain_known_b(self):
        first=self.write_record(self.node_a,"1"*32,2_000_000_000)
        pulled_b=share.node_pull(self.node_b,self.server_a.url,now=2_000_000_002)
        self.assertEqual(pulled_b["status"],"accepted")
        second=self.write_record(self.node_b,"2"*32,2_000_000_002)
        pulled_a=share.node_pull(self.node_a,self.server_b.url,now=2_000_000_003)
        self.assertEqual(pulled_a["status"],"accepted")
        self.assertEqual(set(share.read_node_known_keys(self.node_a)),{self.setup_b["key_id"]})
        return first,second

    def repackage(self,records,key_id):
        entries=[];raws={}
        for index,record in enumerate(records):
            raw=(d.canonical(record)+"\n").encode("utf-8")
            entries.append(p._manifest_entry(record,raw,index))
            raws[record["record_id"]]=raw
        last=records[-1]
        head=dict(format=e.HEAD_FORMAT,record_id=last["record_id"],session_id=last["session_id"],
                  bundle_sha256=last["bundle_sha256"],chain_index=last["chain_index"],
                  updated_at=2_000_000_000)
        manifest=dict(format=p.FORMAT,created_at=2_000_000_000,record_count=len(entries),
                      record_order=entries,head=head,
                      signed_count=sum(1 for row in entries if row["signed"]),
                      signature_algorithm=patch.SIGNATURE_ALGORITHM_ED25519,key_id=key_id)
        manifest["top_level_digest"]=p._manifest_digest(manifest)
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(p.MANIFEST_NAME,(d.canonical(manifest)+"\n").encode("utf-8"))
            for row in entries:
                archive.writestr(row["file"],raws[row["record_id"]])
        return buffer.getvalue()

    def forged_record(self,previous,session_id,signing_material,node_id):
        body=dict(format=e.FORMAT,record_id=session_id,record_type="session",session_id=session_id,
                  session_sequence=0,chain_index=previous["chain_index"]+1,created_at=2_000_000_005,
                  base_commit=previous.get("base_commit","0"*40),candidate_commit="b"*40,
                  status="verified_candidate",test_commands=[],test_results=[],
                  review_verdict="accepted",review_reason="forged record",receipt_digest=None,
                  rollback_result=dict(status="not_run",performed=False,rollback_commit=None),
                  isolation="docker",production_activated=False,
                  previous_session_id=previous["session_id"],
                  previous_bundle_sha256=previous["bundle_sha256"],
                  previous_record_id=e._record_id(previous),
                  previous_record_sha256=previous["bundle_sha256"],
                  session_previous_record_id=None,session_previous_record_sha256=None)
        body["bundle_sha256"]=e.bundle_sha256(body)
        e.sign_record(body,signing_material,node_id=node_id)
        return body

    def forged_rotation(self,previous,record_id,old_key_id,new_key_id,new_public_key,
                        rotated_at,signing_material,reason="forged rotation"):
        body=dict(format=e.FORMAT,record_id=record_id,record_type="rotation",session_id=record_id,
                  session_sequence=0,chain_index=previous["chain_index"]+1,created_at=rotated_at,
                  base_commit=previous.get("base_commit","0"*40),candidate_commit=None,
                  status="rotation",test_commands=[],test_results=[],
                  review_verdict="rotation",review_reason=reason,receipt_digest=None,
                  rollback_result=dict(status="not_run",performed=False,rollback_commit=None),
                  isolation="docker",production_activated=False,
                  previous_session_id=previous["session_id"],
                  previous_bundle_sha256=previous["bundle_sha256"],
                  previous_record_id=e._record_id(previous),
                  previous_record_sha256=previous["bundle_sha256"],
                  session_previous_record_id=None,session_previous_record_sha256=None,
                  node_id="thinkpad-b",signed_by_node_id="thinkpad-b",old_key_id=old_key_id,
                  new_key_id=new_key_id,new_public_key=new_public_key,rotated_at=rotated_at,
                  reason=reason)
        body["bundle_sha256"]=e.bundle_sha256(body)
        e.sign_record(body,signing_material,node_id="thinkpad-b")
        return body

    def test_rotation_record_is_signed_and_appended(self):
        old_key,old_pub=self.backup_b_keys()
        first=self.write_record(self.node_b,"2"*32,2_000_000_000)
        old_public_hex=self.public_hex(self.node_b)
        rotated=share.node_rotate(self.node_b,reason="rotate B",now=2_000_000_010)
        self.assertEqual(rotated["format"],share.NODE_ROTATE_FORMAT)
        self.assertTrue(rotated["ok"])
        self.assertEqual(rotated["status"],"rotated")
        self.assertEqual(rotated["code"],"accepted")
        self.assertEqual(rotated["node_id"],"thinkpad-b")
        self.assertEqual(rotated["old_key_id"],self.setup_b["key_id"])
        self.assertEqual(rotated["old_public_key"],old_public_hex)
        self.assertNotEqual(rotated["new_key_id"],self.setup_b["key_id"])
        self.assertEqual(rotated["rotated_at"],2_000_000_010)
        self.assertEqual(rotated["reason"],"rotate B")
        self.assertEqual(rotated["signed_by_node_id"],"thinkpad-b")
        self.assertEqual(rotated["signed_by_key_id"],self.setup_b["key_id"])
        self.assertEqual(rotated["chain_index"],first["chain_index"]+1)
        self.assertEqual(rotated["chain_length"],2)
        self.assertTrue(rotated["node_key_changed"])
        record=rotated["record"]
        self.assertEqual(record["format"],e.FORMAT)
        self.assertEqual(record["record_type"],share.NODE_ROTATION_RECORD_TYPE)
        self.assertEqual(record["record_id"],rotated["record_id"])
        self.assertEqual(record["session_id"],record["record_id"])
        self.assertEqual(record["session_sequence"],0)
        self.assertEqual(record["node_id"],"thinkpad-b")
        self.assertEqual(record["signed_by_node_id"],"thinkpad-b")
        self.assertEqual(record["old_key_id"],self.setup_b["key_id"])
        self.assertEqual(record["new_key_id"],rotated["new_key_id"])
        self.assertEqual(record["new_public_key"],rotated["new_public_key"])
        self.assertEqual(share.sha256_hex(bytes.fromhex(record["new_public_key"])),record["new_key_id"])
        self.assertEqual(record["rotated_at"],2_000_000_010)
        self.assertEqual(record["reason"],"rotate B")
        self.assertEqual(record["signing_node_id"],"thinkpad-b")
        self.assertEqual(record["signing_public_key"],old_public_hex)
        self.assertEqual(record["key_id"],self.setup_b["key_id"])
        self.assertEqual(record["signature_algorithm"],patch.SIGNATURE_ALGORITHM_ED25519)
        self.assertRegex(record["signature"],r"^[0-9a-f]{128}$")
        self.assertEqual(record["previous_record_id"],first["record_id"])
        self.assertEqual(record["previous_bundle_sha256"],first["bundle_sha256"])
        record_path=self.node_b/"evidence"/(record["record_id"]+".json")
        on_disk=json.loads(record_path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk,record)
        verified_new=e.verify_bundle(record_path,public_key_path=self.node_b/"node.pub",require_signed=True)
        self.assertTrue(verified_new["valid"],verified_new.get("error"))
        self.assertEqual(verified_new["signature_status"],"valid")
        self.assertEqual(verified_new["record_type"],"rotation")
        self.assertEqual(verified_new["key_id"],rotated["new_key_id"])
        self.assertEqual(verified_new["chain_length"],2)
        verified_old=e.verify_bundle(record_path,public_key_path=old_pub,require_signed=True)
        self.assertTrue(verified_old["valid"],verified_old.get("error"))
        self.assertEqual(verified_old["key_id"],self.setup_b["key_id"])
        node_json=json.loads((self.node_b/"node.json").read_text(encoding="utf-8"))
        join_json=json.loads((self.node_b/"join.json").read_text(encoding="utf-8"))
        self.assertEqual(node_json["key_id"],rotated["new_key_id"])
        self.assertEqual(join_json["key_id"],rotated["new_key_id"])
        new_material=share.load_signing_material(self.node_b/"node.key")
        self.assertEqual(new_material["key_id"],rotated["new_key_id"])
        self.assertNotEqual(new_material["key_id"],self.setup_b["key_id"])
        self.assertEqual((self.node_b/"node.key").stat().st_mode & 0o777,0o600)
        second=self.write_record(self.node_b,"3"*32,2_000_000_011)
        self.assertEqual(second["chain_index"],2)
        chain=share._local_chain(share._load_node_state(self.node_b))
        self.assertEqual([r["key_id"] for r in chain],
                         [self.setup_b["key_id"],self.setup_b["key_id"],rotated["new_key_id"]])
        self.assertEqual([r.get("record_type","session") for r in chain],
                         ["session","rotation","session"])
        head_result=e.verify_bundle(self.node_b/"evidence"/(second["record_id"]+".json"),
                                    public_key_path=self.node_b/"node.pub",require_signed=True)
        self.assertTrue(head_result["valid"],head_result.get("error"))
        self.assertEqual(head_result["key_id"],rotated["new_key_id"])
        self.assertEqual(head_result["chain_length"],3)
        events=share.read_node_events(self.node_b)
        self.assertEqual(events[-1]["event"],"rotate")
        self.assertEqual(events[-1]["decision"],"accepted")
        node_c=self.root/"node-c"
        share.setup_node(node_c,node_id="node-c",chain_id="shared-chain",now=2_000_000_000)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["node-rotate","--state",str(node_c),"--reason","cli rotate"])
        self.assertEqual(rc,0,out.getvalue())
        self.assertTrue(out.getvalue().startswith("NODE_ROTATE "),out.getvalue())
        payload=json.loads(out.getvalue().split(" ",1)[1])
        self.assertEqual(payload["status"],"rotated")
        self.assertEqual(payload["old_key_id"],payload["record"]["old_key_id"])
        self.assertEqual(payload["new_key_id"],payload["record"]["new_key_id"])

    def public_hex(self,state):
        return share.load_public_material(state/"node.pub")["public"].hex()

    def test_rotation_record_alone_learns_new_key(self):
        first,second=self.prepare_chain_known_b()
        rotated=share.node_rotate(self.node_b,reason="rotate B",now=2_000_000_010)
        pulled=share.node_pull(self.node_a,self.server_b.url,now=2_000_000_012)
        self.assertEqual(pulled["status"],"accepted")
        self.assertTrue(pulled["peer_discovered"])
        self.assertEqual(pulled["records_landed"],1)
        self.assertEqual(pulled["record_ids"],[rotated["record_id"]])
        self.assertTrue(pulled["key_rotated"])
        self.assertEqual(pulled["known_key"]["key_id"],rotated["new_key_id"])
        self.assertEqual(pulled["known_key"]["source"],"rotation")
        self.assertEqual(set(share.read_node_known_keys(self.node_a)),
                         {self.setup_b["key_id"],rotated["new_key_id"]})
        chain_a=share._local_chain(share._load_node_state(self.node_a))
        self.assertEqual(len(chain_a),3)
        self.assertEqual(chain_a[-1]["record_type"],"rotation")
        self.assertEqual(chain_a[-1]["record_id"],rotated["record_id"])
        verified=e.verify_bundle(self.node_a/"evidence"/(rotated["record_id"]+".json"),
                                 public_key_path=self.node_a/"node.pub",require_signed=True)
        self.assertTrue(verified["valid"],verified.get("error"))
        self.assertEqual(verified["chain_length"],3)

    def test_peer_learns_new_key_and_new_records_are_accepted(self):
        first,second=self.prepare_chain_known_b()
        old_public=self.public_hex(self.node_b)
        rotated=share.node_rotate(self.node_b,reason="rotate B",now=2_000_000_010)
        third=self.write_record(self.node_b,"3"*32,2_000_000_011)
        pulled=share.node_pull(self.node_a,self.server_b.url,now=2_000_000_012)
        self.assertEqual(pulled["status"],"accepted")
        self.assertTrue(pulled["peer_discovered"])
        self.assertEqual(pulled["records_landed"],2)
        self.assertEqual(pulled["record_ids"],[rotated["record_id"],third["record_id"]])
        self.assertTrue(pulled["key_rotated"])
        self.assertEqual(len(pulled["rotations"]),1)
        shows_rotation=pulled["rotations"][0]
        self.assertEqual(shows_rotation["record_id"],rotated["record_id"])
        self.assertEqual(shows_rotation["node_id"],"thinkpad-b")
        self.assertEqual(shows_rotation["old_key_id"],self.setup_b["key_id"])
        self.assertEqual(shows_rotation["new_key_id"],rotated["new_key_id"])
        self.assertEqual(shows_rotation["new_public_key"],rotated["new_public_key"])
        self.assertTrue(shows_rotation["known_key_added"])
        self.assertEqual(pulled["known_key"]["key_id"],rotated["new_key_id"])
        self.assertEqual(pulled["known_key"]["source"],"rotation")
        self.assertEqual(pulled["known_key"]["record_id"],rotated["record_id"])
        known=share.read_node_known_keys(self.node_a)
        self.assertEqual(set(known),{self.setup_b["key_id"],rotated["new_key_id"]})
        old_entry=known[self.setup_b["key_id"]]
        new_entry=known[rotated["new_key_id"]]
        self.assertEqual(old_entry["node_id"],"thinkpad-b")
        self.assertEqual(old_entry["public_key"],old_public)
        self.assertEqual(old_entry["rotated_to"],rotated["new_key_id"])
        self.assertEqual(old_entry["rotated_at_chain_index"],rotated["chain_index"])
        self.assertEqual(old_entry["rotated_at"],rotated["rotated_at"])
        self.assertEqual(new_entry["node_id"],"thinkpad-b")
        self.assertEqual(new_entry["public_key"],rotated["new_public_key"])
        self.assertEqual(new_entry["predecessor_key_id"],self.setup_b["key_id"])
        self.assertEqual(new_entry["valid_from_chain_index"],rotated["chain_index"])
        self.assertEqual(new_entry["source"],"rotation")
        self.assertEqual(new_entry["time"],2_000_000_012)
        chain_a=share._local_chain(share._load_node_state(self.node_a))
        self.assertEqual(len(chain_a),4)
        landed_rotation=chain_a[2]
        self.assertEqual(landed_rotation["record_type"],"rotation")
        self.assertEqual(landed_rotation["node_id"],"thinkpad-b")
        self.assertEqual(landed_rotation["old_key_id"],self.setup_b["key_id"])
        self.assertEqual(landed_rotation["new_key_id"],rotated["new_key_id"])
        self.assertEqual(landed_rotation["signing_node_id"],"server-a")
        self.assertEqual(landed_rotation["key_id"],self.setup_a["key_id"])
        self.assertEqual(chain_a[-1]["record_id"],third["record_id"])
        self.assertEqual(chain_a[-1]["key_id"],self.setup_a["key_id"])
        verified=e.verify_bundle(self.node_a/"evidence"/(third["record_id"]+".json"),
                                 public_key_path=self.node_a/"node.pub",require_signed=True)
        self.assertTrue(verified["valid"],verified.get("error"))
        self.assertEqual(verified["chain_length"],4)
        pushed=share.node_push(self.node_b,self.server_a.url)
        self.assertEqual(pushed["status"],"accepted")
        self.assertEqual(pushed["peer_version"],1)
        fourth=self.write_record(self.node_b,"4"*32,2_000_000_014)
        pulled_again=share.node_pull(self.node_a,self.server_b.url,self.node_b/"node.pub",now=2_000_000_015)
        self.assertEqual(pulled_again["status"],"accepted")
        self.assertEqual(pulled_again["records_landed"],1)
        self.assertEqual(pulled_again["head_record_id"],fourth["record_id"])
        self.assertFalse(pulled_again["key_rotated"])
        self.assertEqual(set(share.read_node_known_keys(self.node_a)),
                         {self.setup_b["key_id"],rotated["new_key_id"]})
        listed=share.list_bundles(self.server_a.url,self.node_b/"node.key")
        self.assertEqual(listed["status"],"listed")

    def test_old_key_records_after_rotation_are_refused(self):
        first,second=self.prepare_chain_known_b()
        old_key,old_pub=self.backup_b_keys()
        rotated=share.node_rotate(self.node_b,reason="rotate B",now=2_000_000_010)
        third=self.write_record(self.node_b,"3"*32,2_000_000_011)
        share.node_pull(self.node_a,self.server_b.url,self.node_b/"node.pub",now=2_000_000_012)
        chain_before=share._local_chain(share._load_node_state(self.node_a))
        known_before=share.read_node_known_keys(self.node_a)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,self.server_b.url,old_pub,now=2_000_000_013)
        self.assertEqual(caught.exception.reason,"rotated_key")
        self.assertEqual(caught.exception.evidence["code"],"rotated_key")
        self.assertIn("peer key has been rotated",caught.exception.detail)
        self.assertEqual([r["record_id"] for r in share._local_chain(share._load_node_state(self.node_a))],
                         [r["record_id"] for r in chain_before])
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(self.server_a.url,old_key)
        self.assertEqual(caught.exception.status,403)
        self.assertEqual(caught.exception.reason,"rotated_key")
        self.assertEqual(caught.exception.response.get("detail"),"request signed by a rotated node key")
        with self.assertRaises(share.ShareClientError) as caught:
            share.fetch_bundle(self.server_b.url,self.node_a/"node.key",self.setup_b["key_id"])
        self.assertEqual(caught.exception.status,403)
        self.assertEqual(caught.exception.reason,"rotated_key")
        self.assertEqual(caught.exception.response.get("detail"),"target bundle key is rotated")
        records=[json.loads(d.canonical(r)) for r in share._local_chain(share._load_node_state(self.node_b))]
        forged=self.forged_record(records[-1],"9"*32,share.load_signing_material(old_key),"thinkpad-b")
        bundle=self.repackage(records+[forged],rotated["new_key_id"])
        plain_dir=self.root/"plain-old-after-rotation"
        plain=share.ShareServer(host="127.0.0.1",port=0,
                                allowed_public_keys=[self.node_a/"node.pub",self.node_b/"node.pub"],
                                data_dir=plain_dir,timestamp_window=60)
        plain.start();self.addCleanup(plain.stop)
        plain.store_bundle_version(rotated["new_key_id"],bundle,patch.SIGNATURE_ALGORITHM_ED25519,2_000_000_012)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,plain.url,self.node_b/"node.pub",now=2_000_000_014)
        self.assertEqual(caught.exception.reason,"rotated_key")
        self.assertEqual(caught.exception.evidence["code"],"rotated_key")
        self.assertEqual([r["record_id"] for r in share._local_chain(share._load_node_state(self.node_a))],
                         [r["record_id"] for r in chain_before])
        self.assertEqual(share.read_node_known_keys(self.node_a),known_before)

    def test_unsigned_key_change_is_refused(self):
        first,second=self.prepare_chain_known_b()
        records=[json.loads(d.canonical(r)) for r in share._local_chain(share._load_node_state(self.node_b))]
        new_seed=b"N"*32
        new_pub=ed25519.public_from_seed(new_seed)
        new_key=self.root/"forged-new.key";new_key.write_bytes(ed25519.encode_private(new_seed));new_key.chmod(0o600)
        new_pub_path=self.root/"forged-new.pub";new_pub_path.write_bytes(ed25519.encode_public(new_pub));new_pub_path.chmod(0o600)
        new_key_id=share.sha256_hex(new_pub)
        forged=self.forged_record(records[-1],"7"*32,share.load_signing_material(new_key),"thinkpad-b")
        bundle=self.repackage(records+[forged],new_key_id)
        plain_dir=self.root/"plain-unsigned-key-change"
        plain=share.ShareServer(host="127.0.0.1",port=0,
                                allowed_public_keys=[self.node_a/"node.pub",new_pub_path],
                                data_dir=plain_dir,timestamp_window=60)
        plain.start();self.addCleanup(plain.stop)
        plain.store_bundle_version(new_key_id,bundle,patch.SIGNATURE_ALGORITHM_ED25519,2_000_000_006)
        chain_before=share._local_chain(share._load_node_state(self.node_a))
        known_before=share.read_node_known_keys(self.node_a)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,plain.url,new_pub_path,now=2_000_000_010)
        self.assertEqual(caught.exception.reason,"unproven_key_rotation")
        self.assertEqual(caught.exception.evidence["event"],"pull")
        self.assertEqual(caught.exception.evidence["decision"],"refused")
        self.assertEqual(caught.exception.evidence["code"],"unproven_key_rotation")
        self.assertEqual([r["record_id"] for r in share._local_chain(share._load_node_state(self.node_a))],
                         [r["record_id"] for r in chain_before])
        self.assertEqual(share.read_node_known_keys(self.node_a),known_before)
        self.assertNotIn(new_key_id,share.read_node_known_keys(self.node_a))

    def test_rotation_after_revocation_is_refused(self):
        first,second=self.prepare_chain_known_b()
        revoked=share.node_revoke(self.node_a,self.setup_b["key_id"],reason="revoke B",now=2_000_000_010)
        rotated=share.node_rotate(self.node_b,reason="late rotation",now=2_000_000_011)
        third=self.write_record(self.node_b,"3"*32,2_000_000_012)
        chain_before=share._local_chain(share._load_node_state(self.node_a))
        known_before=share.read_node_known_keys(self.node_a)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,self.server_b.url,self.node_b/"node.pub",now=2_000_000_013)
        self.assertEqual(caught.exception.reason,"revoked_key")
        self.assertIn("rotation record arrives after a revocation",caught.exception.detail)
        self.assertEqual(caught.exception.evidence["code"],"revoked_key")
        chain_after=share._local_chain(share._load_node_state(self.node_a))
        self.assertEqual([r["record_id"] for r in chain_after],[r["record_id"] for r in chain_before])
        self.assertEqual(chain_after[-1]["record_type"],"revocation")
        self.assertEqual(share.read_node_known_keys(self.node_a),known_before)
        self.assertNotIn(rotated["new_key_id"],share.read_node_known_keys(self.node_a))
        self.assertNotIn(third["record_id"],[r["record_id"] for r in chain_after])

    def test_rotation_signature_and_new_key_conflict_are_refused(self):
        first,second=self.prepare_chain_known_b()
        old_key,old_pub=self.backup_b_keys()
        records=[json.loads(d.canonical(r)) for r in share._local_chain(share._load_node_state(self.node_b))]
        wrong_seed=b"W"*32
        wrong_pub=ed25519.public_from_seed(wrong_seed)
        wrong_key=self.root/"wrong.key";wrong_key.write_bytes(ed25519.encode_private(wrong_seed));wrong_key.chmod(0o600)
        wrong_pub_path=self.root/"wrong.pub";wrong_pub_path.write_bytes(ed25519.encode_public(wrong_pub));wrong_pub_path.chmod(0o600)
        wrong_id=share.sha256_hex(wrong_pub)
        bad_rotation=self.forged_rotation(records[-1],"8"*32,self.setup_b["key_id"],
                                          wrong_id,wrong_pub.hex(),2_000_000_010,
                                          share.load_signing_material(wrong_key))
        bad_bundle=self.repackage(records+[bad_rotation],wrong_id)
        plain_wrong_dir=self.root/"plain-wrong-rotation"
        plain_wrong=share.ShareServer(host="127.0.0.1",port=0,
                                      allowed_public_keys=[self.node_a/"node.pub",wrong_pub_path],
                                      data_dir=plain_wrong_dir,timestamp_window=60)
        plain_wrong.start();self.addCleanup(plain_wrong.stop)
        plain_wrong.store_bundle_version(wrong_id,bad_bundle,patch.SIGNATURE_ALGORITHM_ED25519,2_000_000_011)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,plain_wrong.url,wrong_pub_path,now=2_000_000_012)
        self.assertEqual(caught.exception.reason,"invalid_rotation_signature")
        self.assertEqual(caught.exception.evidence["code"],"invalid_rotation_signature")
        self.assertIn("not signed by the trusted old key",caught.exception.detail)
        conflict_rotation=self.forged_rotation(records[-1],"6"*32,self.setup_b["key_id"],
                                               self.setup_a["key_id"],self.public_hex(self.node_a),
                                               2_000_000_013,share.load_signing_material(old_key))
        conflict_bundle=self.repackage(records+[conflict_rotation],self.setup_a["key_id"])
        plain_conflict_dir=self.root/"plain-conflict-rotation"
        plain_conflict=share.ShareServer(host="127.0.0.1",port=0,
                                         allowed_public_keys=[self.node_a/"node.pub"],
                                         data_dir=plain_conflict_dir,timestamp_window=60)
        plain_conflict.start();self.addCleanup(plain_conflict.stop)
        plain_conflict.store_bundle_version(self.setup_a["key_id"],conflict_bundle,
                                            patch.SIGNATURE_ALGORITHM_ED25519,2_000_000_014)
        with self.assertRaises(share.NodeError) as caught:
            share.node_pull(self.node_a,plain_conflict.url,self.node_a/"node.pub",now=2_000_000_015)
        self.assertEqual(caught.exception.reason,"conflicting_node_key")
        self.assertEqual(caught.exception.evidence["code"],"conflicting_node_key")
        self.assertIn("public key is already known for node id server-a",caught.exception.detail)
        self.assertEqual(set(share.read_node_known_keys(self.node_a)),{self.setup_b["key_id"]})


def _local_non_loopback_ipv4():
    candidates=[]
    try:candidates.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:pass
    try:
        probe=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1",9));candidates.append(probe.getsockname()[0])
        finally:probe.close()
    except OSError:pass
    for value in candidates:
        try:address=ipaddress.ip_address(value)
        except ValueError:continue
        if address.version==4 and not address.is_loopback:return value
    return None

class LiveNonLoopbackTLSTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.address=_local_non_loopback_ipv4()
        if not self.address:
            self.skipTest("no non-loopback IPv4 address on this machine")
        self.private=self.root/"client.key"
        seed=b"L"*32
        ed25519.write_private_key(self.private,seed)
        public=ed25519.public_from_seed(seed)
        self.public=ed25519.write_public_key_beside(self.private,public)
        self.key_id=hashlib.sha256(public).hexdigest()
        self.cert,self.key,self.fingerprint,self.pin_file=self.make_cert("server")
        self.wrong_cert,self.wrong_key,self.wrong_fingerprint,self.wrong_pin=self.make_cert("wrong")
        self.server_dir=self.root/"live-server-data"
        self.server=share.ShareServer(host=self.address,port=0,
                                      allowed_public_keys=[self.public],data_dir=self.server_dir,
                                      timestamp_window=60,allow_non_loopback=True,
                                      tls_cert=self.cert,tls_key=self.key)
        self.server.start();self.addCleanup(self.server.stop)
        self.url=self.server.url

    def make_cert(self,name):
        cert=self.root/(name+".crt");key=self.root/(name+".key")
        result=subprocess.run(
            ["openssl","req","-x509","-newkey","ec","-pkeyopt",
             "ec_paramgen_curve:prime256v1","-keyout",str(key),"-out",str(cert),
             "-days","1","-nodes","-subj","/CN="+self.address,
             "-addext","subjectAltName=IP:"+self.address],
            capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        os.chmod(key,0o600)
        fingerprint=share.certificate_public_key_fingerprint(cert.read_bytes())
        pin_file=self.root/(name+"-pin.json")
        pin_file.write_text(json.dumps(dict(format=share.PIN_FORMAT,
                                           server_public_key_sha256=fingerprint)),encoding="utf-8")
        os.chmod(pin_file,0o600)
        return cert,key,fingerprint,pin_file

    def test_non_loopback_tls_wrong_pin_is_refused_before_request(self):
        self.assertEqual(self.server.host,self.address)
        self.assertFalse(self.server.loopback)
        self.assertTrue(self.server.tls_active)
        self.assertEqual(self.url,"https://"+self.address+":"+str(self.server.port))
        self.assertNotEqual(self.fingerprint,self.wrong_fingerprint)
        accepted=share.list_bundles(self.url,self.private,pin_file=self.pin_file)
        self.assertEqual(accepted["status"],"listed")
        entries=share.read_audit_entries(self.server.audit_path)
        self.assertTrue(entries)
        self.assertIs(entries[-1]["tls"],True)
        self.assertEqual(entries[-1]["tls_pin"],"matched")
        before=len(entries)
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(self.url,self.private,pin_file=self.wrong_pin)
        self.assertEqual(caught.exception.reason,"tls_pin_mismatch")
        self.assertIsNone(caught.exception.status)
        self.assertEqual(len(share.read_audit_entries(self.server.audit_path)),before)

    def test_non_loopback_missing_certificate_refuses_to_start(self):
        refused_dir=self.root/"missing-cert-data"
        with self.assertRaisesRegex(ValueError,"TLS"):
            share.ShareServer(host=self.address,port=0,allowed_public_keys=[self.public],
                              data_dir=refused_dir,allow_non_loopback=True)
        self.assertFalse(refused_dir.exists())
        with self.assertRaisesRegex(ValueError,"both certificate and key"):
            share.ShareServer(host=self.address,port=0,allowed_public_keys=[self.public],
                              data_dir=refused_dir,allow_non_loopback=True,
                              tls_cert=self.root/"missing.crt")
        self.assertFalse(refused_dir.exists())
        with self.assertRaisesRegex(ValueError,"TLS certificate unreadable"):
            share.ShareServer(host=self.address,port=0,allowed_public_keys=[self.public],
                              data_dir=refused_dir,allow_non_loopback=True,
                              tls_cert=self.root/"missing.crt",tls_key=self.key)
        self.assertFalse(refused_dir.exists())
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=share.main(["serve","--host",self.address,"--port","0","--allow-non-loopback",
                           "--allowed-public-key",str(self.public),"--data-dir",str(refused_dir),
                           "--tls-cert",str(self.root/"missing.crt"),"--tls-key",str(self.key)])
        self.assertEqual(rc,2,out.getvalue())
        self.assertIn("EVIDENCE_SHARE_SERVER refused",out.getvalue())
        self.assertIn("TLS certificate unreadable",out.getvalue())
        self.assertFalse(refused_dir.exists())


class ShareAuditRegressionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.private=self.root/"alice.key";ed25519.write_private_key(self.private,b"A"*32)
        self.public=ed25519.write_public_key_beside(self.private,ed25519.public_from_seed(b"A"*32))
        self.alice_id=hashlib.sha256(ed25519.public_from_seed(b"A"*32)).hexdigest()
        self.bob_private=self.root/"bob.key";ed25519.write_private_key(self.bob_private,b"B"*32)
        self.bob_public=ed25519.write_public_key_beside(self.bob_private,ed25519.public_from_seed(b"B"*32))
        self.bob_id=hashlib.sha256(ed25519.public_from_seed(b"B"*32)).hexdigest()

    def start_server(self,allowed=None,data_dir=None,now=None):
        server=share.ShareServer(host="127.0.0.1",port=0,
                                 allowed_public_keys=allowed or [self.public,self.bob_public],
                                 data_dir=data_dir or self.root/"server",
                                 timestamp_window=60,now=now)
        server.start();self.addCleanup(server.stop)
        return server

    def test_cross_key_prune_refused_and_versions_remain(self):
        server=self.start_server()
        for version in (1,2,3):
            server.bundle_store.publish(self.alice_id,b"version-%d"%version,"ed25519",version)
        with self.assertRaises(share.ShareClientError) as caught:
            share.prune_bundles(server.url,self.bob_private,key_id=self.alice_id,keep=1,now=1000)
        self.assertEqual(caught.exception.status,403)
        self.assertEqual(caught.exception.reason,"delete_forbidden")
        versions=[row["version"] for row in server.bundle_store.list_entries()
                  if row["key_id"]==self.alice_id]
        self.assertEqual(versions,[1,2,3])

    def test_prune_refuses_cross_key_reference(self):
        server=self.start_server()
        server.bundle_store.publish(self.alice_id,b"first-bundle","ed25519",1)
        server.bundle_store.publish(self.alice_id,b"second-bundle","ed25519",2)
        digest=share.sha256_hex(b"first-bundle")
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as archive:
            archive.writestr("manifest.json",json.dumps({"previous_bundle_sha256":digest}))
        server.bundle_store.publish(self.bob_id,buffer.getvalue(),"ed25519",1)
        with self.assertRaises(share.ShareClientError) as caught:
            share.prune_bundles(server.url,self.private,key_id=self.alice_id,keep=1,now=1000)
        self.assertEqual(caught.exception.status,409)
        self.assertEqual(caught.exception.reason,"prune_referenced_version")
        rows=server.bundle_store.list_entries()
        self.assertEqual([r["version"] for r in rows if r["key_id"]==self.alice_id],[1,2])
        self.assertEqual([r["version"] for r in rows if r["key_id"]==self.bob_id],[1])

    def test_replay_cache_does_not_evict_valid_nonce(self):
        data=self.root/"replay";data.mkdir(mode=0o700)
        store=share.ReplayStore(data,60,lambda:1000,max_entries=2)
        self.assertTrue(store.use_nonce("a"*64,"nonce-0001",1000,1000))
        self.assertTrue(store.use_nonce("a"*64,"nonce-0002",1000,1000))
        self.assertFalse(store.use_nonce("a"*64,"nonce-0003",1000,1000))
        self.assertFalse(store.use_nonce("a"*64,"nonce-0001",1000,1000))

    def test_rotated_and_revoked_keys_fail_closed_when_node_state_corrupt(self):
        node=self.root/"node-rot"
        setup=share.setup_node(node,node_id="audit-rot",chain_id="audit-chain",now=2_000_000_000)
        old_key=self.root/"old.key";old_key.write_bytes((node/"node.key").read_bytes());old_key.chmod(0o600)
        old_public=self.root/"old.pub";old_public.write_bytes((node/"node.pub").read_bytes());old_public.chmod(0o600)
        share.node_rotate(node,reason="audit rotation",now=2_000_000_010)
        server=share.ShareServer(host="127.0.0.1",port=0,allowed_public_keys=[old_public],
                                 data_dir=node,timestamp_window=60,now=lambda:2_000_000_020)
        server.start();self.addCleanup(server.stop)
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(server.url,old_key,timestamp=2_000_000_020,timeout=5)
        self.assertEqual(caught.exception.status,403);self.assertEqual(caught.exception.reason,"rotated_key")
        marker=node/share.NODE_NAME
        marker.write_text("{broken",encoding="utf-8");marker.chmod(0o600)
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(server.url,old_key,timestamp=2_000_000_020,timeout=5)
        self.assertEqual(caught.exception.status,500);self.assertEqual(caught.exception.reason,"invalid_node_state")
        self.assertTrue(server.retired_key_ids())

    def test_revocation_crash_window_rejects_key_from_chain(self):
        node=self.root/"node-rev"
        setup=share.setup_node(node,node_id="audit-rev",chain_id="audit-chain",now=2_000_000_000)
        report=dict(id="1"*32,baseline="a"*40,candidate_commit="b"*40,
                    status="verified_candidate",finished_at=2_000_000_000)
        e.write_bundle(node,report,key_path=node/"node.key",require_signed=True)
        original=share._store_revocation_entry
        def crash(node_obj,entry,now=None):raise RuntimeError("crash before store")
        share._store_revocation_entry=crash
        try:
            with self.assertRaises(RuntimeError):
                share.node_revoke(node,setup["key_id"],reason="audit crash",now=2_000_000_010)
        finally:
            share._store_revocation_entry=original
        self.assertEqual(share.read_node_revocations(node),{})
        server=share.ShareServer(host="127.0.0.1",port=0,
                                 allowed_public_keys=[node/"node.pub"],data_dir=node,
                                 timestamp_window=60,now=lambda:2_000_000_020)
        self.assertIn(setup["key_id"],server.revoked_key_ids())
        server.start();self.addCleanup(server.stop)
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(server.url,node/"node.key",timestamp=2_000_000_020,timeout=5)
        self.assertEqual(caught.exception.status,403);self.assertEqual(caught.exception.reason,"revoked_key")

    def test_share_refuses_permissive_existing_state_modes(self):
        node=self.root/"mode-node"
        share.setup_node(node,node_id="audit-modes",chain_id="audit-chain",now=2_000_000_000)
        data=self.root/"share-data";data.mkdir(mode=0o700);os.chmod(data,0o777)
        bundles=data/share.BUNDLE_DIR;bundles.mkdir(mode=0o700);os.chmod(bundles,0o777)
        audit=data/share.AUDIT_NAME;audit.write_text("",encoding="utf-8");os.chmod(audit,0o666)
        replay=data/share.REPLAY_NAME
        replay.write_text(json.dumps({"format":share.REPLAY_FORMAT,"entries":{}}),encoding="utf-8")
        os.chmod(replay,0o644)
        with self.assertRaisesRegex(ValueError,"owner-only"):
            share.ShareServer(host="127.0.0.1",port=0,
                              allowed_public_keys=[node/share.NODE_PUBLIC_NAME],
                              data_dir=data,timestamp_window=60)

    def test_corrupt_index_is_server_error_and_missing_version_404(self):
        server=self.start_server()
        server.bundle_store.publish(self.alice_id,b"stored-bundle","ed25519",1)
        index=server.bundle_dir/self.alice_id/share.INDEX_NAME
        original=index.read_bytes()
        index.write_text("{broken",encoding="utf-8")
        with self.assertRaises(share.ShareClientError) as caught:
            share.delete_bundle_version(server.url,self.private,self.alice_id,1)
        self.assertEqual(caught.exception.status,500)
        self.assertNotEqual(caught.exception.reason,"malformed_version")
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(server.url,self.private,page_size=1)
        self.assertEqual(caught.exception.status,500)
        self.assertNotEqual(caught.exception.reason,"malformed_list_query")
        index.write_bytes(original)
        with self.assertRaises(share.ShareClientError) as caught:
            share.delete_bundle_version(server.url,self.private,self.alice_id,99)
        self.assertEqual(caught.exception.status,404)
        self.assertEqual(caught.exception.reason,"version_not_found")

    def test_old_rotated_key_rejected_by_publish(self):
        node=self.root/"publish-rot"
        setup=share.setup_node(node,node_id="audit-pub",chain_id="audit-chain",now=2_000_000_000)
        old_key=self.root/"pub-old.key";old_key.write_bytes((node/"node.key").read_bytes());old_key.chmod(0o600)
        old_pub=self.root/"pub-old.pub";old_pub.write_bytes((node/"node.pub").read_bytes());old_pub.chmod(0o600)
        first=dict(id="1"*32,baseline="a"*40,candidate_commit="b"*40,
                   status="verified_candidate",finished_at=2_000_000_000)
        e.write_bundle(node,first,key_path=node/"node.key",require_signed=True)
        rotated=share.node_rotate(node,reason="audit rotation",now=2_000_000_010)
        previous=rotated["record"]
        body=dict(format=e.FORMAT,record_id="4"*32,record_type="session",session_id="4"*32,
                  session_sequence=0,chain_index=previous["chain_index"]+1,created_at=2_000_000_012,
                  base_commit=previous.get("base_commit","0"*40),candidate_commit="b"*40,
                  status="verified_candidate",test_commands=[],test_results=[],
                  review_verdict="accepted",review_reason="forged after rotation",receipt_digest=None,
                  rollback_result=dict(status="not_run",performed=False,rollback_commit=None),
                  isolation="docker",production_activated=False,
                  previous_session_id=previous["session_id"],
                  previous_bundle_sha256=previous["bundle_sha256"],
                  previous_record_id=e._record_id(previous),
                  previous_record_sha256=previous["bundle_sha256"],
                  session_previous_record_id=None,session_previous_record_sha256=None)
        body["bundle_sha256"]=e.bundle_sha256(body)
        e.sign_record(body,patch.read_key_material(key_path=old_key,for_signing=True),node_id="audit-pub")
        d.atomic(node/e.DIRNAME/(body["record_id"]+".json"),body)
        d.atomic(node/e.DIRNAME/e.HEAD_NAME,dict(format=e.HEAD_FORMAT,record_id=body["record_id"],
            session_id=body["session_id"],bundle_sha256=body["bundle_sha256"],
            chain_index=body["chain_index"],updated_at=2_000_000_012))
        records=[]
        for path in sorted((node/e.DIRNAME).glob("*.json")):
            if path.name==e.HEAD_NAME:continue
            raw=path.read_bytes();obj=json.loads(raw.decode("utf-8"))
            records.append((obj["chain_index"],obj,raw))
        records.sort(key=lambda item:item[0])
        entries=[];raws={}
        for order,(_,obj,raw) in enumerate(records):
            entry=p._manifest_entry(obj,raw,order)
            entries.append(entry);raws[entry["file"]]=raw
        latest=records[-1][1]
        manifest=dict(format=p.FORMAT,created_at=2_000_000_012,record_count=len(entries),
                      record_order=entries,
                      head=dict(format=e.HEAD_FORMAT,record_id=latest["record_id"],
                                session_id=latest["session_id"],bundle_sha256=latest["bundle_sha256"],
                                chain_index=latest["chain_index"],updated_at=2_000_000_012),
                      signed_count=len(entries),signature_algorithm="ed25519",key_id=setup["key_id"])
        manifest["top_level_digest"]=p._manifest_digest(manifest)
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as archive:
            archive.writestr(p.MANIFEST_NAME,(d.canonical(manifest)+"\n").encode("utf-8"))
            for name,raw in raws.items():archive.writestr(name,raw)
        bundle=buffer.getvalue()
        server=self.start_server(allowed=[old_pub],data_dir=self.root/"server-pub")
        with self.assertRaises((share.ShareClientError,ValueError)):
            share.publish_bundle(server.url,old_key,bundle,timeout=5)
        self.assertEqual(server.bundle_store.list_entries(),[])

    def test_retired_key_known_keys_corrupt_and_revoked_missing_marker_refused(self):
        node=self.root/"retired-corrupt"
        share.setup_node(node,node_id="audit-ret",chain_id="audit-chain",now=2_000_000_000)
        old_key=self.root/"ret-old.key";old_key.write_bytes((node/"node.key").read_bytes());old_key.chmod(0o600)
        old_pub=self.root/"ret-old.pub";old_pub.write_bytes((node/"node.pub").read_bytes());old_pub.chmod(0o600)
        share.node_rotate(node,reason="audit rotation",now=2_000_000_010)
        server=share.ShareServer(host="127.0.0.1",port=0,allowed_public_keys=[old_pub],
                                 data_dir=node,timestamp_window=60,now=lambda:2_000_000_020)
        server.start();self.addCleanup(server.stop)
        known=node/share.NODE_KNOWN_KEYS_NAME
        known.write_text("{broken",encoding="utf-8");known.chmod(0o600)
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(server.url,old_key,timestamp=2_000_000_020,timeout=5)
        self.assertEqual(caught.exception.status,500);self.assertEqual(caught.exception.reason,"invalid_node_state")
        self.assertTrue(server.retired_key_ids())
        rev=self.root/"revoked-missing"
        setup=share.setup_node(rev,node_id="audit-revm",chain_id="audit-chain",now=2_000_000_000)
        share.node_revoke(rev,setup["key_id"],reason="audit revoke",now=2_000_000_005)
        rev_server=share.ShareServer(host="127.0.0.1",port=0,
                                     allowed_public_keys=[rev/share.NODE_PUBLIC_NAME],
                                     data_dir=rev,timestamp_window=60,now=lambda:2_000_000_020)
        rev_server.start();self.addCleanup(rev_server.stop)
        (rev/share.NODE_NAME).unlink()
        with self.assertRaises(share.ShareClientError) as caught:
            share.list_bundles(rev_server.url,rev/share.NODE_KEY_NAME,timestamp=2_000_000_020,timeout=5)
        self.assertEqual(caught.exception.status,500);self.assertEqual(caught.exception.reason,"invalid_node_state")
        self.assertTrue(rev_server.revoked_key_ids())

    def test_numeric_overflow_returns_client_refusal(self):
        server=self.start_server()
        def raw(method,path,headers=None,extra=None):
            conn=http.client.HTTPConnection("127.0.0.1",server.port,timeout=5)
            try:
                conn.putrequest(method,path,skip_host=True,skip_accept_encoding=True)
                conn.putheader("Host","127.0.0.1")
                for key,value in (headers or {}).items():conn.putheader(key,value)
                for key,value in (extra or []):conn.putheader(key,value)
                conn.endheaders(None)
                response=conn.getresponse();data=response.read(65536)
                try:payload=json.loads(data)
                except Exception:payload={}
                return response.status,payload.get("reason")
            finally:conn.close()
        huge="9"*5000;stamp=str(int(time.time()))
        cases={
            "page_size":raw("GET","/list?page_size="+huge),
            "version":raw("GET","/bundle/"+self.alice_id+"?version="+huge),
            "timestamp":raw("GET","/list",headers={share.HEADER_KEY_ID:self.alice_id,
                share.HEADER_NONCE:"nonce-0001",share.HEADER_TIMESTAMP:huge,
                share.HEADER_SIGNATURE:"0"*128}),
            "content_length":raw("POST","/prune",headers={share.HEADER_KEY_ID:self.alice_id,
                share.HEADER_NONCE:"nonce-0002",share.HEADER_TIMESTAMP:stamp,
                share.HEADER_SIGNATURE:"0"*128},extra=[("Content-Length",huge)])}
        for key,(status,reason) in cases.items():
            self.assertNotEqual(status,500,(key,status,reason))
            self.assertNotEqual(reason,"server_error",(key,status,reason))
        self.assertEqual(cases["content_length"][0],413)
        self.assertEqual(cases["page_size"][0],400)
        self.assertEqual(cases["version"][0],400)
        self.assertEqual(cases["timestamp"][0],400)

if __name__=="__main__":unittest.main()
