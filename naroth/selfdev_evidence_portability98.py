#!/usr/bin/env python3
"""Portable file-based export and import for self-development evidence chains.

The archive is a local ZIP file. No networking, deployment, activation, or source
mutation occurs here. Import verifies the complete archive before writing to the
target state directory and refuses to replace an existing target without
--confirm-overwrite. Signed transfers with --review-key --require-signed are the
recommended default. Records use HMAC-SHA256 or Ed25519. HMAC verification
requires the shared review signing key; Ed25519 verification needs only the
public key file (--public-key), so a machine that does not sign can still check
evidence. Import without a review or public key prints a warning that signatures
were not checked and marks the result unkeyed_unverified.
"""
import argparse,hashlib,hmac,io,json,os,shutil,tempfile,time,zipfile,zlib
from pathlib import Path
import self_develop96 as d
import selfdev_evidence97 as e

FORMAT="seth-development-evidence-archive-v1"
MANIFEST_NAME="manifest.json"
RECORDS_DIR="records"
MAX_MANIFEST=64*1024
MAX_ARCHIVE=64*1024*1024
MAX_CHAIN=e.MAX_CHAIN
EXPORT_FORMAT="seth-development-evidence-export-v1"
IMPORT_FORMAT="seth-development-evidence-import-v1"
UNKEYED_WARNING=("WARNING: signatures were not checked because import ran without a review key; "
                 "signature_status=unkeyed_unverified")

class ArchiveError(ValueError):
    """A refused export or import with a clear reason."""

def _digest_bytes(raw):
    return hashlib.sha256(raw).hexdigest()

def _manifest_digest(manifest):
    body={k:v for k,v in manifest.items() if k!="top_level_digest"}
    return _digest_bytes(d.canonical(body).encode("utf-8"))

def _write_bytes(path,raw):
    path=Path(path)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".evidence-portability-")
    try:
        with os.fdopen(fd,"wb") as handle:
            handle.write(raw);handle.flush();os.fsync(handle.fileno())
        os.chmod(name,0o600)
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)

def _read_limited(path,limit):
    path=Path(path)
    if path.is_symlink():raise ArchiveError("archive path is a symlink")
    if not path.is_file():raise ArchiveError("archive file missing")
    try:
        size=path.stat().st_size
    except OSError as exc:
        raise ArchiveError("archive file unreadable") from exc
    if size>limit:raise ArchiveError("archive file too large")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ArchiveError("archive file unreadable") from exc

def _validate_head(head,last):
    if type(head) is not dict:raise ArchiveError("malformed archive manifest head")
    if head.get("format")!=e.HEAD_FORMAT:raise ArchiveError("malformed archive manifest head format")
    for key in ("record_id","session_id"):
        if type(head.get(key)) is not str or not e.SESSION_RE.fullmatch(head[key]):
            raise ArchiveError("malformed archive manifest head "+key)
    if type(head.get("bundle_sha256")) is not str or not e.SHA_RE.fullmatch(head["bundle_sha256"]):
        raise ArchiveError("malformed archive manifest head digest")
    if type(head.get("chain_index")) is not int or head["chain_index"]<0:
        raise ArchiveError("malformed archive manifest head chain index")
    if type(head.get("updated_at")) is not int or head["updated_at"]<0:
        raise ArchiveError("malformed archive manifest head timestamp")
    if (head["record_id"]!=last["record_id"] or head["session_id"]!=last["session_id"]
        or head["bundle_sha256"]!=last["bundle_sha256"]
        or head["chain_index"]!=last["chain_index"]):
        raise ArchiveError("archive manifest head does not match the last record")

def _manifest_entry(bundle,raw,order):
    record_id=e._record_id(bundle)
    return dict(order=order,record_id=record_id,
                record_type=bundle.get("record_type","session"),
                session_id=bundle["session_id"],
                session_sequence=bundle.get("session_sequence",0),
                chain_index=bundle["chain_index"],
                file=RECORDS_DIR+"/"+record_id+".json",
                sha256=_digest_bytes(raw),bundle_sha256=bundle["bundle_sha256"],
                signed="signature" in bundle,
                signature_algorithm=bundle.get("signature_algorithm"),key_id=bundle.get("key_id"))

def _source_head(state,evidence_dir,latest,result):
    head_path=evidence_dir/e.HEAD_NAME
    if head_path.exists() or head_path.is_symlink():
        if head_path.is_symlink() or not head_path.is_file():
            raise ArchiveError("invalid evidence head")
        try:head=e._load(head_path,MAX_MANIFEST)
        except ValueError as exc:
            raise ArchiveError("invalid evidence head: "+str(exc)) from exc
        if not result.get("is_head") or result.get("head",{}).get("record_id")!=e._record_id(latest):
            raise ArchiveError("evidence head does not match the chain head")
        _validate_head(head,dict(record_id=e._record_id(latest),session_id=latest["session_id"],
                                 bundle_sha256=latest["bundle_sha256"],
                                 chain_index=latest["chain_index"]))
        return dict(format=e.HEAD_FORMAT,record_id=head["record_id"],session_id=head["session_id"],
                    bundle_sha256=head["bundle_sha256"],chain_index=head["chain_index"],
                    updated_at=head["updated_at"])
    return dict(format=e.HEAD_FORMAT,record_id=e._record_id(latest),session_id=latest["session_id"],
                bundle_sha256=latest["bundle_sha256"],chain_index=latest["chain_index"],
                updated_at=latest["created_at"])

def export_chain(state,output,key_path=None,require_signed=False,confirm_overwrite=False,public_key_path=None):
    """Pack a state directory's complete valid evidence chain into one ZIP archive."""
    state=Path(state);output=Path(output)
    try:
        state,evidence_dir=e._stream(state,create=False)
    except ValueError as exc:
        raise ArchiveError("invalid evidence state: "+str(exc)) from exc
    if e.state_policy_requires_signed(state):require_signed=True
    if require_signed and key_path is None and public_key_path is None:
        raise ArchiveError("evidence signing policy requires signed records but no review key was provided")
    material=None
    if key_path is not None or public_key_path is not None:
        material=e.patch.read_key_material(key_path=key_path,public_key_path=public_key_path,for_signing=False)
        if not material["ok"]:
            raise ArchiveError(material["reason"])
    try:ref=e._previous_ref(evidence_dir,key_path=key_path,public_key_path=public_key_path)
    except ValueError as exc:
        raise ArchiveError("existing evidence chain invalid: "+str(exc)) from exc
    if ref is None:raise ArchiveError("evidence chain missing")
    latest_path=evidence_dir/(ref["record_id"]+".json")
    result=e.verify_bundle(latest_path,key_path=key_path,require_signed=require_signed,
                           public_key_path=public_key_path)
    if not result.get("valid"):
        raise ArchiveError("existing evidence chain invalid: "+str(result.get("error")))
    chain=list(reversed(result.get("chain",[])))
    if not chain or len(chain)>MAX_CHAIN:
        raise ArchiveError("evidence chain length is invalid")
    entries=[];raws={};bundle_by_id={}
    for order,item in enumerate(chain):
        record_id=item["record_id"]
        path=evidence_dir/(record_id+".json")
        if path.is_symlink() or not path.is_file():
            raise ArchiveError("evidence record file missing: "+record_id)
        try:raw=path.read_bytes()
        except OSError as exc:
            raise ArchiveError("evidence record unreadable: "+record_id) from exc
        if len(raw)>e.MAX_BUNDLE:raise ArchiveError("evidence record too large: "+record_id)
        try:bundle=json.loads(raw)
        except (ValueError,UnicodeDecodeError) as exc:
            raise ArchiveError("malformed evidence record: "+record_id) from exc
        if type(bundle) is not dict or e._record_id(bundle)!=record_id:
            raise ArchiveError("evidence record id mismatch: "+record_id)
        if bundle.get("bundle_sha256")!=item["bundle_sha256"]:
            raise ArchiveError("evidence record digest mismatch: "+record_id)
        if type(bundle.get("chain_index")) is not int or bundle["chain_index"]!=order:
            raise ArchiveError("evidence chain index mismatch: "+record_id)
        entries.append(_manifest_entry(bundle,raw,order))
        raws[record_id]=raw;bundle_by_id[record_id]=bundle
    latest=bundle_by_id[entries[-1]["record_id"]]
    head=_source_head(state,evidence_dir,latest,result)
    manifest=dict(format=FORMAT,created_at=int(time.time()),record_count=len(entries),
                  record_order=entries,head=head,
                  signed_count=sum(1 for row in entries if row["signed"]),
                  signature_algorithm=result.get("signature_algorithm"),key_id=result.get("key_id"))
    manifest["top_level_digest"]=_manifest_digest(manifest)
    manifest_raw=(d.canonical(manifest)+"\n").encode("utf-8")
    if sum(len(raws[row["record_id"]]) for row in entries)+len(manifest_raw)>MAX_ARCHIVE:
        raise ArchiveError("evidence chain too large for one archive")
    buffer=io.BytesIO()
    try:
        with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(MANIFEST_NAME,manifest_raw)
            for row in entries:
                archive.writestr(row["file"],raws[row["record_id"]])
    except (OSError,ValueError,zipfile.BadZipFile) as exc:
        raise ArchiveError("cannot create archive: "+str(exc)) from exc
    archive_bytes=buffer.getvalue()
    if len(archive_bytes)>MAX_ARCHIVE:raise ArchiveError("archive file too large")
    if output.is_symlink():raise ArchiveError("archive output path is a symlink")
    if output.exists():
        if not output.is_file():raise ArchiveError("archive output path is not a file")
        if not confirm_overwrite:
            raise ArchiveError("archive output already exists; pass --confirm-overwrite to replace it")
    if not output.parent.exists():
        try:output.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        except OSError as exc:
            raise ArchiveError("archive output directory cannot be created") from exc
    elif not output.parent.is_dir():
        raise ArchiveError("archive output directory is invalid")
    _write_bytes(output,archive_bytes)
    return dict(format=EXPORT_FORMAT,ok=True,status="exported",archive=str(output.resolve()),
                state=str(state.resolve()),archive_sha256=_digest_bytes(archive_bytes),
                record_count=len(entries),record_order=[row["record_id"] for row in entries],
                signed_count=manifest["signed_count"],
                signature_algorithm=result.get("signature_algorithm"),key_id=result.get("key_id"),
                keyed=material is not None,unkeyed=material is None,
                top_level_digest=manifest["top_level_digest"],written_at=int(time.time()))

class _BoundedArchiveEntries(dict):
    over_limit=False

def _read_archive_entries(archive):
    archive=Path(archive)
    raw=_read_limited(archive,MAX_ARCHIVE)
    try:zf=zipfile.ZipFile(io.BytesIO(raw),"r")
    except (OSError,ValueError,zipfile.BadZipFile) as exc:
        raise ArchiveError("invalid archive: cannot read zip file") from exc
    raw_files=_BoundedArchiveEntries();infos={};declared_total=0;actual_total=0
    try:
        for info in zf.infolist():
            name=info.filename
            if info.is_dir():raise ArchiveError("invalid archive entry: directory "+name)
            if info.flag_bits&0x1:raise ArchiveError("invalid archive: encrypted entry "+name)
            if name in infos:raise ArchiveError("invalid archive: duplicate entry "+name)
            if name!=MANIFEST_NAME:
                if not name.startswith(RECORDS_DIR+"/") or name.count("/")!=1:
                    raise ArchiveError("invalid archive entry: "+name)
                if not e.SESSION_RE.fullmatch(name.split("/",1)[1][:-5] if name.endswith(".json") else ""):
                    raise ArchiveError("invalid archive entry: "+name)
            limit=MAX_MANIFEST if name==MANIFEST_NAME else e.MAX_BUNDLE
            if info.file_size>limit:raise ArchiveError("archive entry too large: "+name)
            if info.file_size<0:raise ArchiveError("invalid archive entry: "+name)
            if declared_total+info.file_size>MAX_ARCHIVE:
                raw_files.over_limit=True
                break
            declared_total+=info.file_size
            infos[name]=info
        if not raw_files.over_limit:
            if MANIFEST_NAME not in infos:
                raise ArchiveError("incomplete archive: manifest.json missing")
            if len(infos)>MAX_CHAIN+1:
                raise ArchiveError("invalid archive: too many entries")
            for name,info in infos.items():
                limit=MAX_MANIFEST if name==MANIFEST_NAME else e.MAX_BUNDLE
                try:raw_data=zf.read(info)
                except (OSError,ValueError,RuntimeError,zipfile.BadZipFile,zlib.error) as exc:
                    raise ArchiveError("invalid archive entry: "+name) from exc
                if len(raw_data)>limit:raise ArchiveError("archive entry too large: "+name)
                if actual_total+len(raw_data)>MAX_ARCHIVE:
                    raw_files.over_limit=True
                    break
                actual_total+=len(raw_data)
                raw_files[name]=raw_data
    finally:
        zf.close()
    return raw_files

def _parse_manifest(raw):
    try:
        manifest=json.loads(raw)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ArchiveError("malformed archive manifest") from exc
    if type(manifest) is not dict:raise ArchiveError("malformed archive manifest")
    if manifest.get("format")!=FORMAT:raise ArchiveError("unsupported archive format")
    if type(manifest.get("created_at")) is not int or manifest["created_at"]<0:
        raise ArchiveError("malformed archive manifest timestamp")
    if type(manifest.get("record_count")) is not int or manifest["record_count"]<1:
        raise ArchiveError("malformed archive manifest record count")
    if manifest["record_count"]>MAX_CHAIN:
        raise ArchiveError("archive manifest has too many records")
    orders=manifest.get("record_order")
    if type(orders) is not list or len(orders)!=manifest["record_count"]:
        raise ArchiveError("malformed archive manifest record order")
    declared=manifest.get("top_level_digest")
    if type(declared) is not str or not e.SHA_RE.fullmatch(declared):
        raise ArchiveError("malformed archive top-level digest")
    try:actual=_manifest_digest(manifest)
    except (TypeError,ValueError) as exc:
        raise ArchiveError("malformed archive manifest") from exc
    if not hmac.compare_digest(actual,declared):
        raise ArchiveError("archive manifest top-level digest mismatch")
    seen_ids=set();seen_files=set()
    for index,row in enumerate(orders):
        if type(row) is not dict:raise ArchiveError("malformed archive manifest record entry")
        if type(row.get("order")) is not int or row["order"]!=index:
            raise ArchiveError("malformed archive manifest record order")
        if type(row.get("chain_index")) is not int or row["chain_index"]!=index:
            raise ArchiveError("incomplete archive: record chain must start at index 0 and be contiguous")
        record_id=row.get("record_id")
        if type(record_id) is not str or not e.SESSION_RE.fullmatch(record_id):
            raise ArchiveError("malformed archive manifest record id")
        if record_id in seen_ids:raise ArchiveError("invalid archive: duplicate record "+record_id)
        seen_ids.add(record_id)
        if row.get("record_type") not in e.RECORD_TYPES:
            raise ArchiveError("malformed archive manifest record type")
        if type(row.get("session_id")) is not str or not e.SESSION_RE.fullmatch(row["session_id"]):
            raise ArchiveError("malformed archive manifest session id")
        if type(row.get("session_sequence")) is not int or row["session_sequence"]<0:
            raise ArchiveError("malformed archive manifest session sequence")
        if type(row.get("sha256")) is not str or not e.SHA_RE.fullmatch(row["sha256"]):
            raise ArchiveError("malformed archive record digest")
        if type(row.get("bundle_sha256")) is not str or not e.SHA_RE.fullmatch(row["bundle_sha256"]):
            raise ArchiveError("malformed archive record bundle digest")
        if type(row.get("signed")) is not bool:
            raise ArchiveError("malformed archive manifest signature flag")
        if "signature_algorithm" in row and row["signature_algorithm"] is not None:
            if row["signature_algorithm"] not in e.patch.SIGNATURE_ALGORITHMS:
                raise ArchiveError("malformed archive manifest signature algorithm")
        if "key_id" in row and row["key_id"] is not None:
            if type(row["key_id"]) is not str or not e.SHA_RE.fullmatch(row["key_id"]):
                raise ArchiveError("malformed archive manifest key id")
        expected_file=RECORDS_DIR+"/"+record_id+".json"
        if row.get("file")!=expected_file:
            raise ArchiveError("malformed archive manifest record file")
        if expected_file in seen_files:
            raise ArchiveError("invalid archive: duplicate record file")
        seen_files.add(expected_file)
    if type(manifest.get("signed_count")) is not int or manifest["signed_count"]<0:
        raise ArchiveError("malformed archive manifest signed count")
    if manifest["signed_count"]!=sum(1 for row in orders if row["signed"]):
        raise ArchiveError("archive manifest signed count mismatch")
    if "signature_algorithm" in manifest and manifest["signature_algorithm"] is not None:
        if manifest["signature_algorithm"] not in e.patch.SIGNATURE_ALGORITHMS:
            raise ArchiveError("malformed archive manifest signature algorithm")
    if "key_id" in manifest and manifest["key_id"] is not None:
        if type(manifest["key_id"]) is not str or not e.SHA_RE.fullmatch(manifest["key_id"]):
            raise ArchiveError("malformed archive manifest key id")
    _validate_head(manifest.get("head"),orders[-1])
    return manifest

def _verify_ordered_chain(ordered):
    if not ordered:raise ArchiveError("incomplete archive: no records")
    first_entry,first=ordered[0]
    if first_entry["chain_index"]!=0:raise ArchiveError("incomplete archive: chain does not start at index 0")
    if e._previous_id(first) is not None or e._previous_sha(first) is not None:
        raise ArchiveError("broken chain link: first record has a previous pointer")
    if first.get("chain_index")!=0:
        raise ArchiveError("broken chain link: invalid chain index")
    ordered_ids=[]
    for index,(entry,bundle) in enumerate(ordered):
        record_id=e._record_id(bundle)
        if record_id in ordered_ids:raise ArchiveError("broken chain link: cycle detected")
        ordered_ids.append(record_id)
        if entry["record_type"]!=bundle.get("record_type","session"):
            raise ArchiveError("archive manifest record type mismatch: "+record_id)
        if entry["session_id"]!=bundle.get("session_id"):
            raise ArchiveError("archive manifest session id mismatch: "+record_id)
        if entry["session_sequence"]!=bundle.get("session_sequence",0):
            raise ArchiveError("archive manifest session sequence mismatch: "+record_id)
        if type(bundle.get("chain_index")) is not int or bundle["chain_index"]!=index:
            raise ArchiveError("archive manifest chain index mismatch: "+record_id)
        if entry["bundle_sha256"]!=bundle.get("bundle_sha256"):
            raise ArchiveError("archive manifest bundle digest mismatch: "+record_id)
        if entry["signed"]!=("signature" in bundle):
            raise ArchiveError("archive manifest signature flag mismatch: "+record_id)
        if "signature_algorithm" in entry and entry["signature_algorithm"]!=bundle.get("signature_algorithm"):
            raise ArchiveError("archive manifest signature algorithm mismatch: "+record_id)
        if "key_id" in entry and entry["key_id"]!=bundle.get("key_id"):
            raise ArchiveError("archive manifest key id mismatch: "+record_id)
        if index==0:continue
        previous=ordered[index-1][1]
        if e._previous_id(bundle)!=e._record_id(previous):
            raise ArchiveError("broken chain link: previous record id mismatch at "+record_id)
        if e._previous_sha(bundle)!=previous["bundle_sha256"]:
            raise ArchiveError("broken chain link: previous bundle digest mismatch at "+record_id)
        prev_hash=e._previous_sha(bundle)
        if bundle.get("previous_bundle_sha256",prev_hash)!=prev_hash:
            raise ArchiveError("broken chain link: previous bundle digest mismatch at "+record_id)
    by_session={}
    for entry,bundle in ordered:
        by_session.setdefault(bundle["session_id"],[]).append(bundle)
    for session_id,records in by_session.items():
        if records and records[0].get("record_type","session") in ("revocation","rotation"):
            record_type=records[0].get("record_type","session")
            if len(records)!=1 or records[0].get("session_sequence",0)!=0:
                raise ArchiveError("malformed "+record_type+" record sequence")
            continue
        for index,bundle in enumerate(records):
            if index==0:
                if bundle.get("record_type","session")!="session" or bundle.get("session_sequence",0)!=0:
                    raise ArchiveError("malformed initial session record")
            else:
                previous=records[index-1]
                if bundle.get("record_type","session")!="rollback":
                    raise ArchiveError("malformed later session record")
                if bundle.get("session_sequence",0)!=index:
                    raise ArchiveError("broken chain link: session record order mismatch")
                if (bundle.get("session_previous_record_id")!=e._record_id(previous)
                    or bundle.get("session_previous_record_sha256")!=previous["bundle_sha256"]):
                    raise ArchiveError("rollback record missing earlier session link")

def _verify_records(raw_files,manifest,material):
    orders=manifest["record_order"];ordered=[];raw_by_id={}
    expected_names={MANIFEST_NAME}
    for row in orders:expected_names.add(row["file"])
    extras=set(raw_files)-expected_names
    if extras:
        raise ArchiveError("invalid archive: unexpected entry "+sorted(extras)[0])
    for row in orders:
        name=row["file"];record_id=row["record_id"]
        if name not in raw_files:
            raise ArchiveError("incomplete archive: missing earlier record "+record_id+" ("+name+")")
        raw=raw_files[name]
        if _digest_bytes(raw)!=row["sha256"]:
            raise ArchiveError("archive record digest mismatch: "+record_id)
        try:bundle=json.loads(raw)
        except (ValueError,UnicodeDecodeError) as exc:
            raise ArchiveError("invalid record "+record_id+": malformed JSON") from exc
        if type(bundle) is not dict:
            raise ArchiveError("invalid record "+record_id+": malformed bundle")
        try:e._validate(bundle)
        except ValueError as exc:
            raise ArchiveError("invalid record "+record_id+": "+str(exc)) from exc
        if e._record_id(bundle)!=record_id:
            raise ArchiveError("archive record id mismatch: "+record_id)
        if (bundle.get("session_id")!=row["session_id"]
            or bundle.get("record_type","session")!=row["record_type"]
            or bundle.get("session_sequence",0)!=row["session_sequence"]
            or type(bundle.get("chain_index")) is not int or bundle["chain_index"]!=row["chain_index"]
            or bundle.get("bundle_sha256")!=row["bundle_sha256"]):
            raise ArchiveError("archive manifest record mismatch: "+record_id)
        ordered.append((row,bundle));raw_by_id[record_id]=raw
    _verify_ordered_chain(ordered)
    if material is not None:
        if not any(bundle.get("record_type")=="rotation" for _,bundle in ordered):
            for row,bundle in ordered:
                error=e.verify_record_signature(bundle,material)
                if error:raise ArchiveError("invalid record "+row["record_id"]+": "+error)
        else:
            expected=material
            for index,(row,bundle) in enumerate(reversed(ordered)):
                error,expected=e._verify_record_with_expected(bundle,expected,has_newer=index>0)
                if error:raise ArchiveError("invalid record "+row["record_id"]+": "+error)
    return ordered,raw_by_id

def import_archive(archive,target,key_path=None,require_signed=False,confirm_overwrite=False,public_key_path=None):
    """Verify an archive completely, then write its chain into target/evidence."""
    archive=Path(archive);target=Path(target)
    material=None
    if key_path is not None or public_key_path is not None:
        material=e.patch.read_key_material(key_path=key_path,public_key_path=public_key_path,for_signing=False)
        if not material["ok"]:
            raise ArchiveError(material["reason"])
    policy_required=bool(require_signed or e.state_policy_requires_signed(target))
    if policy_required and key_path is None and public_key_path is None:
        raise ArchiveError("local signing policy requires signed receipts; unkeyed import is refused without a review key")
    raw_files=_read_archive_entries(archive)
    if getattr(raw_files,"over_limit",False):
        raise ArchiveError("archive expanded size too large")
    manifest=_parse_manifest(raw_files[MANIFEST_NAME])
    if policy_required and manifest["signed_count"]!=manifest["record_count"]:
        if manifest["signed_count"]==0:
            raise ArchiveError("local signing policy requires signed receipts; unkeyed archive refused")
        raise ArchiveError("local signing policy requires signed receipts; archive contains unsigned records")
    ordered,raw_by_id=_verify_records(raw_files,manifest,material)
    signatures_checked=len(ordered) if material is not None else 0
    if target.is_symlink():raise ArchiveError("import target is a symlink")
    if target.exists() and not target.is_dir():
        raise ArchiveError("import target is not a directory")
    if target.exists():
        evidence_dir=target/e.DIRNAME
        if evidence_dir.is_symlink() or (evidence_dir.exists() and not evidence_dir.is_dir()):
            raise ArchiveError("invalid import target evidence directory")
        existing=evidence_dir.is_dir() and any(evidence_dir.iterdir())
        if existing and not confirm_overwrite:
            raise ArchiveError("import target already contains an existing bundle; pass --confirm-overwrite to overwrite it")
    if not target.exists():
        try:target.mkdir(mode=0o700,parents=True,exist_ok=True)
        except OSError as exc:
            raise ArchiveError("import target directory cannot be created") from exc
    stage=Path(tempfile.mkdtemp(dir=target,prefix=".evidence-import-"))
    try:
        staged=stage/e.DIRNAME;staged.mkdir(mode=0o700)
        for row in manifest["record_order"]:
            _write_bytes(staged/(row["record_id"]+".json"),raw_by_id[row["record_id"]])
        head=dict(format=e.HEAD_FORMAT,record_id=manifest["head"]["record_id"],
                  session_id=manifest["head"]["session_id"],
                  bundle_sha256=manifest["head"]["bundle_sha256"],
                  chain_index=manifest["head"]["chain_index"],
                  updated_at=manifest["head"]["updated_at"])
        _write_bytes(staged/e.HEAD_NAME,(d.canonical(head)+"\n").encode("utf-8"))
        destination=target/e.DIRNAME
        backup=None
        if destination.exists():
            backup=target/(".evidence-backup-"+os.urandom(8).hex())
            os.replace(destination,backup)
        try:
            os.replace(staged,destination)
        except OSError:
            if backup is not None:os.replace(backup,destination)
            raise
        if backup is not None:shutil.rmtree(backup,ignore_errors=True)
    except OSError as exc:
        raise ArchiveError("import write failed") from exc
    finally:
        shutil.rmtree(stage,ignore_errors=True)
    return dict(format=IMPORT_FORMAT,ok=True,status="imported",archive=str(archive.resolve()),
                target=str(target.resolve()),record_count=len(ordered),
                record_order=[row["record_id"] for row in manifest["record_order"]],
                signed_count=manifest["signed_count"],signatures_checked=signatures_checked,
                signature_status="valid" if material is not None else "unkeyed_unverified",
                signature_algorithm=(material.get("algorithm") if material is not None else None),
                key_id=((material.get("key_id") or ordered[-1][1].get("key_id"))
                        if material is not None and ordered else None),
                keyed=material is not None,unkeyed=material is None,
                notice=None if material is not None else UNKEYED_WARNING,
                warning=None if material is not None else UNKEYED_WARNING,
                head_record_id=manifest["head"]["record_id"],
                top_level_digest=manifest["top_level_digest"],
                verified_before_write=True,written_at=int(time.time()))

def _result(command,result=None,error=None):
    if error is not None:
        return dict(format=EXPORT_FORMAT if command=="export" else IMPORT_FORMAT,
                    ok=False,status="refused",reason=error,error=error)
    return result

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,
        epilog="Signed transfers with --review-key --require-signed are the recommended default.")
    sub=parser.add_subparsers(dest="cmd",required=True)
    export=sub.add_parser("export",help="Pack a state directory's evidence chain into one archive; signed transfers with --review-key --require-signed are the recommended default")
    export.add_argument("--state",type=Path,required=True)
    export.add_argument("--output",type=Path,required=True)
    export.add_argument("--review-key")
    export.add_argument("--public-key")
    export.add_argument("--require-signed",action="store_true")
    export.add_argument("--confirm-overwrite",action="store_true")
    imp=sub.add_parser("import",help="Verify and import an evidence archive; signed transfers with --review-key --require-signed are the recommended default")
    imp.add_argument("--archive",type=Path,required=True)
    imp.add_argument("--target",type=Path,required=True)
    imp.add_argument("--review-key")
    imp.add_argument("--public-key")
    imp.add_argument("--require-signed",action="store_true")
    imp.add_argument("--confirm-overwrite",action="store_true")
    args=parser.parse_args(argv)
    try:
        if args.cmd=="export":
            result=export_chain(args.state,args.output,key_path=args.review_key,
                                require_signed=args.require_signed,
                                confirm_overwrite=args.confirm_overwrite,
                                public_key_path=args.public_key)
        else:
            result=import_archive(args.archive,args.target,key_path=args.review_key,
                                  require_signed=args.require_signed,
                                  confirm_overwrite=args.confirm_overwrite,
                                  public_key_path=args.public_key)
    except (ArchiveError,ValueError,OSError) as exc:
        print("EVIDENCE_PORTABILITY",d.canonical(_result(args.cmd,error=str(exc))),flush=True)
        return 2
    if result.get("warning"):
        print(result["warning"],flush=True)
    print("EVIDENCE_PORTABILITY",d.canonical(result),flush=True)
    return 0

if __name__=="__main__":raise SystemExit(main())
