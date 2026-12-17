import contextlib,hashlib,io,json,tempfile,unittest,zipfile
from pathlib import Path
import project_patch71 as patch
import self_develop96 as d
import selfdev_evidence97 as e
import selfdev_evidence_portability98 as p

class PortabilityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/"state";self.state.mkdir(mode=0o700)
        self.key=self.root/"review.key";self.key.write_bytes(b"P"*32);self.key.chmod(0o600)
        self.report=dict(id="a"*32,baseline="b"*40,candidate_commit="c"*40,
                         status="verified_candidate",finished_at=2_000_000_000)
        first=e.write_bundle(self.state,self.report,key_path=self.key,require_signed=True)
        receipt=dict(id="d"*32,baseline="b"*40,next_baseline="b"*40,
                     status="experimental_rollback",finished_at=2_000_000_001,
                     reverted_experiment=self.report["id"],waypoint_checkpoint=3)
        second=e.write_rollback_record(self.state,self.report,receipt,"b"*40,
                                       key_path=self.key,require_signed=True)
        self.ids=[first["record_id"],second["record_id"]]
        self.archive=self.root/"chain.zip"
        self.export=p.export_chain(self.state,self.archive,key_path=self.key,require_signed=True)

    def entries(self,path):
        with zipfile.ZipFile(path,"r") as archive:
            return [(info.filename,archive.read(info.filename)) for info in archive.infolist()]

    def write_zip(self,path,items):
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as archive:
            for name,raw in items:archive.writestr(name,raw)

    def strict_target(self,name="strict-target"):
        target=self.root/name
        base=target/"experimental-repo";base.mkdir(parents=True)
        patch.policy_path(base).write_text(json.dumps({"format":patch.POLICY_FORMAT,
                                                       "require_signed":True}))
        self.assertTrue(e.state_policy_requires_signed(target))
        return target

    def unsigned_archive(self):
        state=self.root/"unsigned-state";state.mkdir(mode=0o700)
        report=dict(id="e"*32,baseline="b"*40,candidate_commit="c"*40,
                    status="verified_candidate",finished_at=2_000_000_002)
        first=e.write_bundle(state,report)
        receipt=dict(id="f"*32,baseline="b"*40,next_baseline="b"*40,
                     status="experimental_rollback",finished_at=2_000_000_003,
                     reverted_experiment=report["id"],waypoint_checkpoint=3)
        e.write_rollback_record(state,report,receipt,"b"*40)
        archive=self.root/"unsigned-chain.zip"
        result=p.export_chain(state,archive)
        self.assertTrue(result["ok"])
        self.assertEqual(result["record_count"],2)
        self.assertEqual(result["signed_count"],0)
        return archive

    def verify_target(self,target,key=None):
        key=self.key if key is None else Path(key)
        latest=target/e.DIRNAME/(self.ids[1]+".json")
        result=e.verify_bundle(latest,key_path=key,require_signed=True)
        self.assertTrue(result["valid"],result.get("error"))
        self.assertEqual(result["chain_status"],"valid")
        self.assertEqual(result["chain_length"],2)
        self.assertEqual(result["record_count"],2)
        self.assertEqual(result["signatures_checked"],2)
        self.assertEqual(result["signature_status"],"valid")
        self.assertTrue(result["is_head"])
        self.assertEqual([row["record_type"] for row in result["records"]],["session","rollback"])
        self.assertEqual([row["chain_index"] for row in result["records"]],[0,1])
        initial=target/e.DIRNAME/(self.ids[0]+".json")
        early=e.verify_bundle(initial,key_path=key,require_signed=True)
        self.assertTrue(early["valid"],early.get("error"))
        self.assertFalse(early["is_head"])
        self.assertEqual(early["signature_status"],"valid")
        return result

    def test_export_import_valid_chain_stays_valid(self):
        source_before={name:(self.state/e.DIRNAME/name).read_bytes()
                       for name in (self.ids[0]+".json",self.ids[1]+".json",e.HEAD_NAME)}
        items=dict(self.entries(self.archive))
        self.assertEqual(set(items),{p.MANIFEST_NAME}|{
            f"records/{record_id}.json" for record_id in self.ids})
        manifest=json.loads(items[p.MANIFEST_NAME])
        self.assertEqual(manifest["format"],p.FORMAT)
        self.assertEqual(manifest["record_count"],2)
        self.assertEqual([row["record_id"] for row in manifest["record_order"]],self.ids)
        self.assertEqual([row["chain_index"] for row in manifest["record_order"]],[0,1])
        self.assertEqual([row["order"] for row in manifest["record_order"]],[0,1])
        self.assertTrue(all(row["signed"] for row in manifest["record_order"]))
        self.assertEqual(manifest["signed_count"],2)
        self.assertEqual(manifest["head"]["record_id"],self.ids[1])
        self.assertEqual(manifest["head"]["chain_index"],1)
        self.assertEqual(manifest["top_level_digest"],p._manifest_digest(manifest))
        self.assertRegex(manifest["top_level_digest"],r"^[0-9a-f]{64}$")
        for row in manifest["record_order"]:
            raw=items[row["file"]]
            self.assertEqual(row["sha256"],hashlib.sha256(raw).hexdigest())
            bundle=json.loads(raw)
            self.assertEqual(row["bundle_sha256"],bundle["bundle_sha256"])
        self.assertTrue(self.export["ok"])
        self.assertEqual(self.export["record_count"],2)
        self.assertEqual(self.export["record_order"],self.ids)
        self.assertEqual(self.export["signed_count"],2)
        self.assertEqual(self.export["top_level_digest"],manifest["top_level_digest"])
        self.assertEqual(self.archive.stat().st_mode&0o777,0o600)

        target=self.root/"imported"
        result=p.import_archive(self.archive,target,key_path=self.key,require_signed=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["format"],p.IMPORT_FORMAT)
        self.assertEqual(result["status"],"imported")
        self.assertEqual(result["target"],str(target.resolve()))
        self.assertEqual(result["record_count"],2)
        self.assertEqual(result["record_order"],self.ids)
        self.assertEqual(result["signed_count"],2)
        self.assertEqual(result["signatures_checked"],2)
        self.assertEqual(result["signature_status"],"valid")
        self.assertTrue(result["keyed"]);self.assertFalse(result["unkeyed"])
        self.assertIsNone(result["notice"])
        self.assertTrue(result["verified_before_write"])
        self.assertEqual(result["head_record_id"],self.ids[1])
        self.assertEqual(result["top_level_digest"],manifest["top_level_digest"])
        self.verify_target(target)
        for name in (self.ids[0]+".json",self.ids[1]+".json",e.HEAD_NAME):
            self.assertEqual((target/e.DIRNAME/name).read_bytes(),
                             (self.state/e.DIRNAME/name).read_bytes())
        source_after={name:(self.state/e.DIRNAME/name).read_bytes()
                      for name in (self.ids[0]+".json",self.ids[1]+".json",e.HEAD_NAME)}
        self.assertEqual(source_before,source_after)

        cli_target=self.root/"imported-cli"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=p.main(["import","--archive",str(self.archive),"--target",str(cli_target),
                       "--review-key",str(self.key),"--require-signed"])
        self.assertEqual(rc,0,out.getvalue())
        line=out.getvalue().strip()
        self.assertTrue(line.startswith("EVIDENCE_PORTABILITY "))
        payload=json.loads(line.split(" ",1)[1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["status"],"imported")
        self.assertEqual(payload["signatures_checked"],2)
        self.verify_target(cli_target)

        cli_archive=self.root/"chain-cli.zip"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=p.main(["export","--state",str(self.state),"--output",str(cli_archive),
                       "--review-key",str(self.key),"--require-signed"])
        self.assertEqual(rc,0,out.getvalue())
        payload=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["status"],"exported")
        self.assertEqual(payload["record_count"],2)
        self.assertEqual(payload["record_order"],self.ids)
        self.assertTrue(cli_archive.is_file())

    def test_tampered_archive_refused_with_nothing_written(self):
        changed=[]
        for name,raw in self.entries(self.archive):
            if name==f"records/{self.ids[0]}.json":
                obj=json.loads(raw);obj["status"]="tampered_status"
                raw=(d.canonical(obj)+"\n").encode("utf-8")
            changed.append((name,raw))
        record_tampered=self.root/"tampered-record.zip"
        self.write_zip(record_tampered,changed)
        target=self.root/"tampered-target"
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(record_tampered,target,key_path=self.key,require_signed=True)
        self.assertIn("archive record digest mismatch",str(caught.exception))
        self.assertFalse(target.exists())

        changed=[]
        for name,raw in self.entries(self.archive):
            if name==p.MANIFEST_NAME:
                obj=json.loads(raw);obj["created_at"]=obj["created_at"]+1
                raw=(d.canonical(obj)+"\n").encode("utf-8")
            changed.append((name,raw))
        manifest_tampered=self.root/"tampered-manifest.zip"
        self.write_zip(manifest_tampered,changed)
        target2=self.root/"tampered-target-2"
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(manifest_tampered,target2,key_path=self.key,require_signed=True)
        self.assertIn("top-level digest mismatch",str(caught.exception))
        self.assertFalse(target2.exists())

    def test_tampered_signature_refused_without_writing(self):
        items=self.entries(self.archive)
        manifest=json.loads(dict(items)[p.MANIFEST_NAME])
        changed=[]
        for name,raw in items:
            if name==f"records/{self.ids[0]}.json":
                obj=json.loads(raw)
                obj["signature"]="0"*64 if obj["signature"]!="0"*64 else "1"*64
                raw=(d.canonical(obj)+"\n").encode("utf-8")
                manifest["record_order"][0]["sha256"]=hashlib.sha256(raw).hexdigest()
            changed.append((name,raw))
        manifest["top_level_digest"]=p._manifest_digest(manifest)
        changed=[(name,(d.canonical(manifest)+"\n").encode("utf-8") if name==p.MANIFEST_NAME else raw)
                 for name,raw in changed]
        tampered=self.root/"tampered-signature.zip"
        self.write_zip(tampered,changed)
        target=self.root/"signature-target"
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(tampered,target,key_path=self.key,require_signed=True)
        self.assertIn("signature mismatch",str(caught.exception))
        self.assertFalse(target.exists())

    def test_missing_earlier_record_refused(self):
        missing=False;kept=[]
        for name,raw in self.entries(self.archive):
            if name==f"records/{self.ids[0]}.json":
                missing=True;continue
            kept.append((name,raw))
        self.assertTrue(missing)
        incomplete=self.root/"missing-record.zip"
        self.write_zip(incomplete,kept)
        target=self.root/"missing-target"
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(incomplete,target,key_path=self.key,require_signed=True)
        message=str(caught.exception)
        self.assertIn("incomplete archive",message)
        self.assertIn("missing earlier record",message)
        self.assertFalse(target.exists())

    def test_existing_target_bundle_refused_without_confirmation(self):
        target=self.root/"existing-target"
        first=p.import_archive(self.archive,target,key_path=self.key,require_signed=True)
        self.assertTrue(first["ok"])
        before={str(path.relative_to(target)):path.read_bytes()
                for path in target.rglob("*") if path.is_file()}
        self.verify_target(target)
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(self.archive,target,key_path=self.key,require_signed=True)
        message=str(caught.exception)
        self.assertIn("already contains an existing bundle",message)
        self.assertIn("confirm-overwrite",message)
        after={str(path.relative_to(target)):path.read_bytes()
               for path in target.rglob("*") if path.is_file()}
        self.assertEqual(before,after)
        self.verify_target(target)
        confirmed=p.import_archive(self.archive,target,key_path=self.key,
                                   require_signed=True,confirm_overwrite=True)
        self.assertTrue(confirmed["ok"])
        self.assertEqual(confirmed["record_count"],2)
        self.verify_target(target)

    def test_unkeyed_import_warns_and_marks_unverified(self):
        target=self.root/"unkeyed-target"
        result=p.import_archive(self.archive,target)
        self.assertTrue(result["ok"])
        self.assertEqual(result["signature_status"],"unkeyed_unverified")
        self.assertFalse(result["keyed"]);self.assertTrue(result["unkeyed"])
        self.assertEqual(result["signatures_checked"],0)
        self.assertEqual(result["signed_count"],2)
        self.assertIn("signatures were not checked",result["warning"])
        self.assertIn("unkeyed_unverified",result["warning"])
        self.assertEqual(result["notice"],result["warning"])
        self.verify_target(target)

        cli_target=self.root/"unkeyed-cli-target"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=p.main(["import","--archive",str(self.archive),"--target",str(cli_target)])
        self.assertEqual(rc,0,out.getvalue())
        text=out.getvalue()
        lines=text.strip().splitlines()
        self.assertTrue(any(line.startswith("WARNING:") and "signatures were not checked" in line
                            for line in lines),text)
        self.assertEqual(len(lines),2,text)
        self.assertTrue(lines[-1].startswith("EVIDENCE_PORTABILITY "),lines[-1])
        payload=json.loads(lines[-1].split(" ",1)[1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["signature_status"],"unkeyed_unverified")
        self.assertEqual(payload["signatures_checked"],0)
        self.assertIn("signatures were not checked",payload["warning"])
        self.verify_target(cli_target)

    def test_strict_signing_policy_refuses_unkeyed_archive(self):
        target=self.strict_target()
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(self.archive,target)
        message=str(caught.exception)
        self.assertIn("signing policy",message)
        self.assertIn("unkeyed",message)
        self.assertIn("review key",message)
        self.assertFalse((target/e.DIRNAME).exists())

        target_unsigned=self.strict_target("strict-target-unsigned")
        unsigned_archive=self.unsigned_archive()
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(unsigned_archive,target_unsigned,key_path=self.key)
        message=str(caught.exception)
        self.assertIn("signing policy",message)
        self.assertIn("unkeyed archive",message)
        self.assertFalse((target_unsigned/e.DIRNAME).exists())

        target_signed=self.strict_target("strict-target-signed")
        result=p.import_archive(self.archive,target_signed,key_path=self.key,
                                require_signed=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["signature_status"],"valid")
        self.verify_target(target_signed)

    def test_clean_cross_state_round_trip_with_separate_shared_key_file(self):
        machine_b=self.root/"machine-b"
        state_b=machine_b/"state";state_b.mkdir(parents=True,mode=0o700)
        key_b=machine_b/"review.key"
        key_b.write_bytes(self.key.read_bytes());key_b.chmod(0o600)
        self.assertNotEqual(key_b,self.key)
        result=p.import_archive(self.archive,state_b,key_path=key_b,require_signed=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"],"imported")
        self.assertEqual(result["target"],str(state_b.resolve()))
        self.assertEqual(result["signature_status"],"valid")
        self.assertEqual(result["signatures_checked"],2)
        verified=self.verify_target(state_b,key=key_b)
        self.assertEqual(verified["signature_algorithm"],"hmac-sha256")
        self.assertTrue(verified["keyed"])
        self.assertFalse(verified["unkeyed"])
        self.assertTrue(verified["is_head"])
        for name in (self.ids[0]+".json",self.ids[1]+".json",e.HEAD_NAME):
            self.assertEqual((state_b/e.DIRNAME/name).read_bytes(),
                             (self.state/e.DIRNAME/name).read_bytes())
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=e.main(["verify","--state",str(state_b),"--record",self.ids[1],
                       "--review-key",str(key_b),"--require-signed"])
        self.assertEqual(rc,0,out.getvalue())
        line=out.getvalue().strip()
        self.assertTrue(line.startswith("EVIDENCE97 "))
        payload=json.loads(line.split(" ",1)[1])
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["chain_status"],"valid")
        self.assertEqual(payload["signature_status"],"valid")
        self.assertEqual(payload["record_count"],2)
        self.assertEqual(payload["final_state"]["status"],"experimental_rollback")
        self.assertTrue(payload["keyed"]);self.assertFalse(payload["unkeyed"])

    def test_cross_state_different_key_refused_with_signature_mismatch(self):
        machine_b=self.root/"machine-b-different-key"
        state_b=machine_b/"state";state_b.mkdir(parents=True,mode=0o700)
        key_b=machine_b/"review.key"
        key_b.write_bytes(b"D"*32);key_b.chmod(0o600)
        self.assertNotEqual(key_b.read_bytes(),self.key.read_bytes())
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(self.archive,state_b,key_path=key_b,require_signed=True)
        message=str(caught.exception)
        self.assertIn("invalid record "+self.ids[0],message)
        self.assertIn("evidence record signature mismatch",message)
        self.assertFalse((state_b/e.DIRNAME).exists())

    def test_cross_state_tampered_bundle_refused_by_verification(self):
        machine_b=self.root/"machine-b-tampered"
        state_b=machine_b/"state";state_b.mkdir(parents=True,mode=0o700)
        key_b=machine_b/"review.key"
        key_b.write_bytes(self.key.read_bytes());key_b.chmod(0o600)
        result=p.import_archive(self.archive,state_b,key_path=key_b,require_signed=True)
        self.assertTrue(result["ok"])
        record=state_b/e.DIRNAME/(self.ids[1]+".json")
        obj=json.loads(record.read_text())
        obj["status"]="tampered_status"
        record.write_text(d.canonical(obj)+"\n",encoding="utf-8")
        verified=e.verify_bundle(state_b/e.DIRNAME/(self.ids[1]+".json"),
                                 key_path=key_b,require_signed=True)
        self.assertFalse(verified["valid"])
        self.assertEqual(verified["status"],"invalid")
        self.assertEqual(verified["bundle_status"],"invalid")
        self.assertEqual(verified["error"],"bundle digest mismatch")
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=e.main(["verify","--state",str(state_b),"--record",self.ids[1],
                       "--review-key",str(key_b),"--require-signed"])
        self.assertEqual(rc,2,out.getvalue())
        payload=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertFalse(payload["valid"])
        self.assertEqual(payload["error"],"bundle digest mismatch")

    def ed25519_fixture(self):
        import ed25519_98 as ed25519
        machine_a=self.root/"ed-machine-a";machine_a.mkdir()
        priv=machine_a/"review.key"
        seed=b"E"*32
        ed25519.write_private_key(priv,seed)
        pub=ed25519.public_key_path(priv)
        state_a=machine_a/"state";state_a.mkdir(mode=0o700)
        report=dict(id="e"*32,baseline="b"*40,candidate_commit="c"*40,
                    status="verified_candidate",finished_at=2_000_000_000)
        first=e.write_bundle(state_a,report,key_path=priv,require_signed=True)
        self.assertTrue(pub.is_file())
        receipt=dict(id="f"*32,baseline="b"*40,next_baseline="b"*40,
                     status="experimental_rollback",finished_at=2_000_000_001,
                     reverted_experiment=report["id"],waypoint_checkpoint=3)
        second=e.write_rollback_record(state_a,report,receipt,"b"*40,
                                       key_path=priv,require_signed=True)
        archive=machine_a/"ed-chain.zip"
        exported=p.export_chain(state_a,archive,key_path=priv,require_signed=True)
        key_id=hashlib.sha256(ed25519.public_from_seed(seed)).hexdigest()
        return dict(priv=priv,pub=pub,state_a=state_a,archive=archive,report=report,
                    first=first,second=second,exported=exported,key_id=key_id)

    def test_ed25519_round_trip_verifies_with_public_key_only(self):
        f=self.ed25519_fixture()
        self.assertEqual(f["priv"].stat().st_mode & 0o777,0o600)
        self.assertEqual(f["exported"]["signature_algorithm"],"ed25519")
        self.assertEqual(f["exported"]["key_id"],f["key_id"])
        export_pub_only=self.root/"ed-machine-a"/"ed-chain-public-export.zip"
        exported_pub=p.export_chain(f["state_a"],export_pub_only,public_key_path=f["pub"],require_signed=True)
        self.assertEqual(exported_pub["status"],"exported")
        self.assertTrue(exported_pub["keyed"]);self.assertFalse(exported_pub["unkeyed"])
        self.assertEqual(exported_pub["signature_algorithm"],"ed25519")
        self.assertEqual(exported_pub["key_id"],f["key_id"])
        paths=[f["state_a"]/e.DIRNAME/(item["record_id"]+".json")
               for item in (f["first"],f["second"])]
        for path in paths:
            bundle=d.load(path)
            self.assertEqual(bundle["signature_algorithm"],"ed25519")
            self.assertEqual(bundle["key_id"],f["key_id"])
            self.assertEqual(len(bundle["signature"]),128)
        verified=e.verify_bundle(paths[1],public_key_path=f["pub"],require_signed=True)
        self.assertTrue(verified["valid"])
        self.assertEqual(verified["signature_status"],"valid")
        self.assertTrue(verified["keyed"]);self.assertFalse(verified["unkeyed"])
        self.assertIsNone(verified["notice"])
        self.assertEqual(verified["signature_algorithm"],"ed25519")
        self.assertEqual(verified["key_id"],f["key_id"])
        self.assertGreaterEqual(verified["signatures_checked"],2)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=e.main(["verify","--state",str(f["state_a"]),"--record",f["second"]["record_id"],
                       "--public-key",str(f["pub"]),"--require-signed"])
        self.assertEqual(rc,0,out.getvalue())
        payload=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertEqual(payload["signature_algorithm"],"ed25519")
        self.assertEqual(payload["key_id"],f["key_id"])
        self.assertTrue(payload["keyed"]);self.assertFalse(payload["unkeyed"])
        machine_b=self.root/"ed-machine-b";machine_b.mkdir()
        pub_b=machine_b/"review.key.pub";pub_b.write_bytes(f["pub"].read_bytes());pub_b.chmod(0o644)
        archive_b=machine_b/"chain.zip";archive_b.write_bytes(f["archive"].read_bytes())
        state_b=machine_b/"state"
        imported=p.import_archive(archive_b,state_b,public_key_path=pub_b,require_signed=True)
        self.assertTrue(imported["ok"])
        self.assertEqual(imported["signature_status"],"valid")
        self.assertTrue(imported["keyed"]);self.assertFalse(imported["unkeyed"])
        self.assertEqual(imported["signature_algorithm"],"ed25519")
        self.assertEqual(imported["key_id"],f["key_id"])
        self.assertEqual(imported["signatures_checked"],2)
        self.assertFalse((machine_b/"review.key").exists())
        verified_b=e.verify_bundle(state_b/e.DIRNAME/(f["second"]["record_id"]+".json"),
                                   public_key_path=pub_b,require_signed=True)
        self.assertTrue(verified_b["valid"])
        self.assertEqual(verified_b["signature_algorithm"],"ed25519")
        self.assertEqual(verified_b["key_id"],f["key_id"])
        state_cli=machine_b/"state-cli"
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=p.main(["import","--archive",str(archive_b),"--target",str(state_cli),
                       "--public-key",str(pub_b),"--require-signed"])
        self.assertEqual(rc,0,out.getvalue())
        payload=json.loads(out.getvalue().strip().split(" ",1)[1])
        self.assertEqual(payload["signature_status"],"valid")
        self.assertEqual(payload["signature_algorithm"],"ed25519")
        self.assertEqual(payload["key_id"],f["key_id"])

    def test_ed25519_wrong_public_key_refused(self):
        import ed25519_98 as ed25519
        f=self.ed25519_fixture()
        wrong=ed25519.generate_keypair(self.root/"ed-wrong.key")
        wrong_pub=Path(wrong["public_key"])
        latest=f["state_a"]/e.DIRNAME/(f["second"]["record_id"]+".json")
        result=e.verify_bundle(latest,public_key_path=wrong_pub,require_signed=True)
        self.assertFalse(result["valid"])
        self.assertTrue(result["keyed"]);self.assertFalse(result["unkeyed"])
        self.assertEqual(result["signature_status"],"mismatch")
        self.assertIn("evidence record signature mismatch",result["error"])
        self.assertEqual(result["signature_algorithm"],"ed25519")
        self.assertEqual(result["key_id"],f["key_id"])
        target=self.root/"ed-wrong-target"
        with self.assertRaises(p.ArchiveError) as caught:
            p.import_archive(f["archive"],target,public_key_path=wrong_pub,require_signed=True)
        message=str(caught.exception)
        self.assertIn("invalid record",message)
        self.assertIn("evidence record signature mismatch",message)
        self.assertFalse((target/e.DIRNAME).exists())

    def test_ed25519_tampered_bundle_refused_reports_key_metadata(self):
        f=self.ed25519_fixture()
        latest=f["state_a"]/e.DIRNAME/(f["second"]["record_id"]+".json")
        obj=d.load(latest);obj["status"]="tampered_status"
        latest.write_text(d.canonical(obj)+"\n",encoding="utf-8")
        result=e.verify_bundle(latest,public_key_path=f["pub"],require_signed=True)
        self.assertFalse(result["valid"])
        self.assertEqual(result["error"],"bundle digest mismatch")
        self.assertTrue(result["keyed"]);self.assertFalse(result["unkeyed"])
        self.assertIsNone(result["notice"])
        self.assertEqual(result["signature_algorithm"],"ed25519")
        self.assertEqual(result["key_id"],f["key_id"])
        obj["bundle_sha256"]=e.bundle_sha256(obj)
        latest.write_text(d.canonical(obj)+"\n",encoding="utf-8")
        signed=e.verify_bundle(latest,public_key_path=f["pub"],require_signed=True)
        self.assertFalse(signed["valid"])
        self.assertEqual(signed["signature_status"],"mismatch")
        self.assertTrue(signed["keyed"]);self.assertFalse(signed["unkeyed"])
        self.assertIn("signature mismatch",signed["error"])
        self.assertEqual(signed["signature_algorithm"],"ed25519")
        self.assertEqual(signed["key_id"],f["key_id"])

    def test_old_hmac_bundle_without_key_id_still_verifies(self):
        import hmac
        state=self.root/"legacy-hmac";state.mkdir(mode=0o700)
        key=self.root/"legacy.key";raw=b"L"*32
        key.write_bytes(raw);key.chmod(0o600)
        report=dict(id="1"*32,baseline="2"*40,candidate_commit="3"*40,
                    status="verified_candidate",finished_at=2_000_000_000)
        meta=e.write_bundle(state,report,key_path=key,require_signed=True)
        path=state/e.DIRNAME/(meta["record_id"]+".json")
        bundle=d.load(path)
        bundle.pop("key_id",None);bundle.pop("signature",None)
        bundle["signature_algorithm"]="hmac-sha256"
        bundle["signature"]=hmac.new(raw,e.signature_payload(bundle),hashlib.sha256).hexdigest()
        bundle["bundle_sha256"]=e.bundle_sha256(bundle)
        d.atomic(path,bundle)
        self.assertNotIn("key_id",bundle)
        result=e.verify_bundle(path,key_path=key,require_signed=True)
        self.assertTrue(result["valid"])
        self.assertEqual(result["signature_status"],"valid")
        self.assertTrue(result["keyed"]);self.assertFalse(result["unkeyed"])
        self.assertEqual(result["signature_algorithm"],"hmac-sha256")
        self.assertEqual(result["key_id"],patch.key_id_for("hmac-sha256",raw))


class EvidenceAuditRegressionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_fake_review_receipt_with_matching_digest_is_refused(self):
        import ed25519_98 as ed25519
        key=self.root/"review.key";ed25519.write_private_key(key,b"R"*32)
        ed25519.write_public_key_beside(key,ed25519.public_from_seed(b"R"*32));key.chmod(0o600)
        state=self.root/"state";state.mkdir()
        folder=self.root/"folder";folder.mkdir()
        raw=b'{"verdict":"apply_ready","reason":"not a valid receipt"}\n'
        (folder/"review-receipt.json").write_bytes(raw)
        report=dict(id="a"*32,baseline="b"*40,candidate_commit="c"*40,
                    status="completed",finished_at=2_000_000_000,
                    promotion_review=dict(receipt="review-receipt.json",
                                          receipt_sha256=hashlib.sha256(raw).hexdigest()))
        with self.assertRaises(ValueError):
            e.write_bundle(state,report,folder=folder,key_path=key,require_signed=True)
        self.assertEqual(list((state/e.DIRNAME).glob("*.json")) if (state/e.DIRNAME).exists() else [],[])

    def test_old_rotated_key_rejected_by_verify_export_import(self):
        import selfdev_evidence_share99 as share
        node=self.root/"node"
        share.setup_node(node,node_id="audit-node",chain_id="audit-chain",now=2_000_000_000)
        old_key=self.root/"old.key";old_key.write_bytes((node/"node.key").read_bytes());old_key.chmod(0o600)
        old_pub=self.root/"old.pub";old_pub.write_bytes((node/"node.pub").read_bytes());old_pub.chmod(0o600)
        first=dict(id="1"*32,baseline="a"*40,candidate_commit="b"*40,
                   status="verified_candidate",finished_at=2_000_000_000)
        e.write_bundle(node,first,key_path=node/"node.key",require_signed=True)
        rotated=share.node_rotate(node,reason="audit rotation",now=2_000_000_010)
        previous=rotated["record"]
        body=dict(format=e.FORMAT,record_id="3"*32,record_type="session",session_id="3"*32,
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
        old_material=patch.read_key_material(key_path=old_key,for_signing=True)
        e.sign_record(body,old_material,node_id="audit-node")
        d.atomic(node/e.DIRNAME/(body["record_id"]+".json"),body)
        head=dict(format=e.HEAD_FORMAT,record_id=body["record_id"],session_id=body["session_id"],
                  bundle_sha256=body["bundle_sha256"],chain_index=body["chain_index"],
                  updated_at=2_000_000_012)
        d.atomic(node/e.DIRNAME/e.HEAD_NAME,head)
        head_path=node/e.DIRNAME/(body["record_id"]+".json")
        self.assertFalse(e.verify_bundle(head_path,public_key_path=old_pub,require_signed=True)["valid"])
        archive=self.root/"old-export.zip"
        with self.assertRaises(p.ArchiveError):
            p.export_chain(node,archive,key_path=old_key,require_signed=True)
        self.assertFalse(archive.exists())

    def test_archive_expansion_is_bounded_and_import_refused(self):
        archive=self.root/"expanded.zip"
        blob=b"0"*950000
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as zf:
            zf.writestr(p.MANIFEST_NAME,b"{}")
            for index in range(72):zf.writestr("records/%032x.json"%index,blob)
        raw=p._read_archive_entries(archive)
        self.assertTrue(getattr(raw,"over_limit",False))
        self.assertLessEqual(sum(len(value) for value in raw.values()),p.MAX_ARCHIVE)
        self.assertNotEqual(len(raw),73)
        with self.assertRaises(p.ArchiveError):
            p.import_archive(archive,self.root/"imported")

if __name__=="__main__":unittest.main()
