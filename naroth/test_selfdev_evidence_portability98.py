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

if __name__=="__main__":unittest.main()
