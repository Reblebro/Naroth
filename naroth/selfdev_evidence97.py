#!/usr/bin/env python3
"""Portable, append-only self-development evidence records and read-only chain verification.

No networking, deployment, activation, or source mutation occurs here.
"""
import argparse,hashlib,hmac,json,re,time,uuid
from pathlib import Path
import project_patch71 as patch
import self_develop96 as d

FORMAT="seth-development-evidence-v1"
HEAD_FORMAT="seth-development-evidence-head-v1"
VERIFY_FORMAT="seth-development-evidence-verification-v1"
DIRNAME="evidence"
HEAD_NAME="head.json"
MAX_BUNDLE=1024*1024
MAX_CHAIN=512
SESSION_RE=re.compile(r"[a-f0-9]{32}")
OID_RE=re.compile(r"[0-9a-f]{40,64}")
SHA_RE=re.compile(r"[0-9a-f]{64}")
RECORD_TYPES=("session","rollback","revocation","rotation")
SIGNATURE_ALGORITHM="hmac-sha256"
ED25519_ALGORITHM="ed25519"
UNKEYED_NOTICE="evidence chain is unkeyed (no review key supplied)"

def bundle_sha256(bundle):
    if type(bundle) is not dict:raise ValueError("malformed evidence bundle")
    body={k:v for k,v in bundle.items() if k not in ("bundle_sha256","signature_algorithm","signature","key_id","signing_node_id","signing_public_key")}
    return d.digest(d.canonical(body).encode("utf-8"))

def _read_key(key_path):
    if key_path is None:return None
    result=patch._read_key_result(key_path)
    if not result["ok"]:raise ValueError(result["reason"])
    return result["key"]

def _material_from_key(key,for_signing=False):
    if isinstance(key,dict):
        if key.get("ok") is False:raise ValueError(key.get("reason") or "signing key unreadable")
        if key.get("algorithm") not in patch.SIGNATURE_ALGORITHMS:
            raise ValueError("signing key unreadable")
        return key
    if isinstance(key,(bytes,bytearray)):
        raw=bytes(key)
        if not raw:raise ValueError("signing key unreadable")
        return dict(ok=True,status="ok",algorithm=patch.SIGNATURE_ALGORITHM_HMAC,
                    key_id=patch.key_id_for(patch.SIGNATURE_ALGORITHM_HMAC,raw),kind="hmac",
                    public=None,seed=None,key=raw,permission_status=None,
                    permission_reason=None,source=None)
    if isinstance(key,(str,Path)):
        loaded=patch.read_key_material(key_path=key,for_signing=for_signing)
        if not loaded["ok"]:raise ValueError(loaded["reason"])
        return loaded
    raise ValueError("signing key unreadable")

def signature_payload(bundle):
    body={k:v for k,v in bundle.items() if k not in ("signature_algorithm","signature")}
    previous={k:body.get(k) for k in ("previous_session_id","previous_bundle_sha256",
                                      "previous_record_id","previous_record_sha256",
                                      "session_previous_record_id","session_previous_record_sha256")}
    content=d.canonical(body)
    return ("seth-development-evidence-signature-v1\0"+content+"\0"+d.canonical(previous)).encode("utf-8")

def sign_record(bundle,key,node_id=None):
    material=_material_from_key(key,for_signing=True)
    if not material.get("key") and not material.get("seed"):
        raise ValueError("signing key unreadable")
    algorithm=material["algorithm"]
    if algorithm==ED25519_ALGORITHM and material.get("seed") is None:
        raise ValueError("signing requires a private key")
    key_id=material.get("key_id") or patch.key_id_for(
        algorithm,material.get("public") if algorithm==ED25519_ALGORITHM else material.get("key"))
    if algorithm==ED25519_ALGORITHM:
        public=material.get("public")
        if type(public) is not bytes or len(public)!=32:
            raise ValueError("signing key unreadable")
        bundle["signing_public_key"]=public.hex()
        if type(node_id) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",node_id):
            existing=bundle.get("signing_node_id")
            if (type(existing) is str and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",existing)
                and bundle.get("key_id")==key_id):
                node_id=existing
            else:
                node_id="node-"+key_id[:12]
        bundle["signing_node_id"]=node_id
    else:
        bundle.pop("signing_public_key",None)
        bundle.pop("signing_node_id",None)
    bundle.pop("signature",None)
    bundle["signature_algorithm"]=algorithm
    bundle["key_id"]=key_id
    bundle["signature"]=patch.sign_payload(material,signature_payload(bundle))
    return bundle

def verify_record_signature(bundle,key):
    if "signature_algorithm" not in bundle and "signature" not in bundle:
        return "evidence record signature missing"
    if "signature_algorithm" not in bundle or "signature" not in bundle:
        return "evidence record signature malformed"
    algorithm=bundle.get("signature_algorithm")
    if (type(algorithm) is not str or algorithm not in patch.SIGNATURE_ALGORITHMS
        or type(bundle.get("signature")) is not str
        or not re.fullmatch(r"[0-9a-f]{%d}"%patch.SIGNATURE_HEX_LENGTH[algorithm],bundle["signature"])):
        return "evidence record signature malformed"
    if "key_id" in bundle:
        key_id=bundle.get("key_id")
        if type(key_id) is not str or not SHA_RE.fullmatch(key_id):
            return "evidence record signature malformed"
    elif algorithm==ED25519_ALGORITHM:
        return "evidence record signature malformed"
    try:material=_material_from_key(key,for_signing=False)
    except ValueError:
        return "evidence record signature mismatch"
    check=patch.verify_payload(material,algorithm,bundle.get("key_id"),bundle["signature"],
                               signature_payload(bundle))
    if check is None:return None
    if check in ("mismatch","key_mismatch","algorithm_mismatch","key_required"):
        return "evidence record signature mismatch"
    return "evidence record signature malformed"

def public_material_from_hex(public_hex,key_id=None):
    if type(public_hex) is not str or not SHA_RE.fullmatch(public_hex):
        raise ValueError("malformed signing public key")
    try:public=bytes.fromhex(public_hex)
    except ValueError as exc:raise ValueError("malformed signing public key") from exc
    if len(public)!=32:
        raise ValueError("malformed signing public key")
    derived=hashlib.sha256(public).hexdigest()
    if key_id is not None and key_id!=derived:
        raise ValueError("signing public key does not match key id")
    return dict(ok=True,status="ok",algorithm=ED25519_ALGORITHM,key_id=derived,
                public=public,kind="ed25519",seed=None,key=None,source=None,
                permission_status=None,permission_reason=None)

def _verify_record_with_expected(record,expected,has_newer=False):
    if expected is None:return None,None
    if (record.get("record_type")=="rotation"
        and record.get("signing_node_id")==record.get("node_id")):
        expected_id=expected.get("key_id");expected_pub=bytes(expected.get("public") or b"").hex()
        new_id=record.get("new_key_id");new_pub=record.get("new_public_key")
        key_id=record.get("key_id");signing_pub=record.get("signing_public_key")
        if key_id==expected_id and signing_pub==expected_pub and new_id==expected_id and new_pub==expected_pub:
            return "rotation record not signed by old key",expected
        if new_id==expected_id and new_pub==expected_pub and key_id!=expected_id:
            try:old_material=public_material_from_hex(signing_pub,key_id)
            except ValueError:return "malformed evidence signing public key",expected
            if key_id!=record.get("old_key_id"):
                return "rotation record signature key mismatch",expected
            error=verify_record_signature(record,old_material)
            if error:return error,expected
            return None,old_material
        if key_id==expected_id and signing_pub==expected_pub:
            error=verify_record_signature(record,expected)
            if error:return error,expected
            if has_newer:
                return "record after rotation signed by retired key",expected
            return None,expected
        error=verify_record_signature(record,expected)
        if error:return error,expected
        return "rotation record does not match trusted key",expected
    error=verify_record_signature(record,expected)
    if error:return error,expected
    return None,expected

def verify_record_chain(records,material):
    expected=material
    for index,record in enumerate(reversed(records)):
        error,expected=_verify_record_with_expected(record,expected,has_newer=index>0)
        if error:return error
    return None

def clip(value,limit=400):
    text=value if isinstance(value,str) else str(value)
    return text if len(text)<=limit else text[:limit]+"...[clipped]"

def _state_node_id(state,material):
    if material.get("algorithm")!=ED25519_ALGORITHM or type(material.get("public")) is not bytes:
        return None
    node_path=Path(state)/"node.json"
    try:
        if node_path.is_symlink() or not node_path.is_file():return None
        raw=node_path.read_bytes()
        if len(raw)>65536:return None
        data=json.loads(raw.decode("utf-8"))
    except (OSError,ValueError,UnicodeDecodeError):return None
    if (type(data) is not dict or data.get("format")!="seth-node-v1"
        or data.get("key_id")!=material.get("key_id")
        or type(data.get("node_id")) is not str
        or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",data["node_id"])):
        return None
    return data["node_id"]

def _stream(state,create=False):
    state=Path(state)
    if state.is_symlink() or (state.exists() and not state.is_dir()):
        raise ValueError("invalid evidence state directory")
    if create:state.mkdir(mode=0o700,parents=True,exist_ok=True)
    elif not state.is_dir():raise ValueError("evidence state directory missing")
    folder=state/DIRNAME
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise ValueError("invalid evidence directory")
    if create:folder.mkdir(mode=0o700,exist_ok=True)
    return state,folder

def bundle_path(state,session_id):
    if type(session_id) is not str or not SESSION_RE.fullmatch(session_id):
        raise ValueError("invalid evidence session id")
    return Path(state)/DIRNAME/(session_id+".json")

def record_path(state,record_id):
    if type(record_id) is not str or not SESSION_RE.fullmatch(record_id):
        raise ValueError("invalid evidence record id")
    return Path(state)/DIRNAME/(record_id+".json")

def _load(path,limit=MAX_BUNDLE):
    path=Path(path)
    if path.is_symlink() or not path.is_file():raise ValueError("evidence bundle missing")
    try:raw=path.read_bytes()
    except OSError:raise ValueError("evidence bundle unreadable")
    if len(raw)>limit:raise ValueError("evidence bundle too large")
    try:obj=json.loads(raw)
    except (ValueError,UnicodeDecodeError):raise ValueError("malformed evidence bundle")
    if type(obj) is not dict:raise ValueError("malformed evidence bundle")
    return obj

def _record_id(bundle):
    value=bundle.get("record_id",bundle.get("session_id"))
    return value

def _previous_id(bundle):
    return bundle.get("previous_record_id",bundle.get("previous_session_id"))

def _previous_sha(bundle):
    return bundle.get("previous_record_sha256",bundle.get("previous_bundle_sha256"))

def _test_row(command,result):
    if not isinstance(result,dict):return {"command":command,"status":str(result)}
    row={"command":command}
    for key in ("status","exit_code","checked_cases","failed_cases","probe","partition",
                "cases_sha256","harness_sha256","image"):
        if key in result:row[key]=result[key]
    if isinstance(result.get("output"),str):row["output"]=clip(result["output"],400)
    return row

def test_results(report):
    rows=[]
    def add(command,result):
        if isinstance(result,dict):rows.append(_test_row(command,result))
    def add_observation(prefix,obs):
        if not isinstance(obs,dict):return
        if isinstance(obs.get("regression"),dict):
            add((prefix+":" if prefix else "")+"regression",obs["regression"])
        for part in ("public","heldout"):
            values=obs.get(part)
            if not isinstance(values,dict):continue
            for probe_id in sorted(values):
                if isinstance(values[probe_id],dict):
                    add((prefix+":" if prefix else "")+"probe:"+probe_id+":"+part,values[probe_id])
    add_observation("",report.get("observation"))
    candidates=report.get("candidates")
    if isinstance(candidates,list):
        for candidate in candidates:
            if not isinstance(candidate,dict):continue
            prefix="candidate:"+str(candidate.get("index","?"))
            if isinstance(candidate.get("public"),dict):
                add(prefix+":public",candidate["public"])
            add_observation(prefix,candidate.get("evaluation"))
    for key,prefix in (("baseline_tests","baseline"),("candidate_tests","candidate")):
        tests=report.get(key)
        if isinstance(tests,dict):
            for suite in sorted(tests):
                if isinstance(tests[suite],dict):
                    add(prefix+":suite:"+str(suite),tests[suite])
    if not rows and isinstance(report.get("test_results"),list):
        for row in report["test_results"]:
            if isinstance(row,dict):rows.append(dict(row))
    return rows

def _review(report,folder,key_path=None,public_key_path=None,require_signed=False):
    meta=report.get("promotion_review")
    meta=meta if isinstance(meta,dict) else {}
    raw=None;receipt=None;receipt_path=None
    if folder is not None:
        rel=meta.get("receipt","review-receipt.json")
        if type(rel) is str and rel and Path(rel).name==rel:
            path=Path(folder)/rel
            if path.is_file() and not path.is_symlink():
                receipt_path=path
                try:raw=path.read_bytes()
                except OSError:raw=None
    if raw is not None:
        receipt_digest=d.digest(raw)
        expected=meta.get("receipt_sha256")
        if expected is not None and expected!=receipt_digest:
            raise ValueError("promotion receipt digest mismatch")
        receipt=patch.load_review_receipt(receipt_path,key_path=key_path,
                                         require_signed=require_signed,
                                         public_key_path=public_key_path)
        declared=report.get("patch_sha256")
        if declared is None:declared=meta.get("patch_sha256")
        if declared is not None:
            if type(declared) is not str or not SHA_RE.fullmatch(declared):
                raise ValueError("malformed promotion patch digest")
            if receipt.get("patch_sha256")!=declared:
                raise ValueError("promotion receipt patch digest mismatch")
        return receipt["verdict"],receipt["reason"],receipt_digest
    verdict=report.get("review_verdict")
    if not isinstance(verdict,str) or not verdict:verdict="not_reviewed"
    reason=report.get("review_reason")
    if not isinstance(reason,str) or not reason:
        error=report.get("error")
        reason=error if isinstance(error,str) and error else "no promotion review receipt"
    digest=meta.get("receipt_sha256")
    return verdict,reason,digest if isinstance(digest,str) else None

def _rollback_result(report):
    explicit=report.get("rollback_result")
    if isinstance(explicit,dict):return dict(explicit)
    if isinstance(explicit,str):return {"status":explicit}
    if report.get("status")=="experimental_rollback" or report.get("reverted_experiment"):
        return dict(status="rolled_back",performed=True,
                    reverted_experiment=report.get("reverted_experiment"),
                    base_commit=report.get("baseline"),next_baseline=report.get("next_baseline"))
    return dict(status="not_run",performed=False,rollback_commit=report.get("rollback_commit"))

def build_bundle(report,folder=None,previous=None,now=None,key_path=None,public_key_path=None,require_signed=False):
    if type(report) is not dict:raise ValueError("invalid session report")
    ident=report.get("id")
    if type(ident) is not str or not SESSION_RE.fullmatch(ident):
        raise ValueError("invalid session id")
    base=report.get("baseline") or report.get("base")
    if type(base) is not str or not OID_RE.fullmatch(base):
        raise ValueError("invalid base commit")
    candidate=report.get("candidate_commit")
    if candidate is not None and (type(candidate) is not str or not OID_RE.fullmatch(candidate)):
        raise ValueError("invalid candidate commit")
    status=report.get("status")
    if type(status) is not str or not status:raise ValueError("invalid session status")
    rows=test_results(report)
    verdict,reason,receipt_digest=_review(report,folder,key_path=key_path,
                                           public_key_path=public_key_path,
                                           require_signed=require_signed)
    if receipt_digest is not None and (type(receipt_digest) is not str or not SHA_RE.fullmatch(receipt_digest)):
        raise ValueError("invalid receipt digest")
    created=report.get("finished_at")
    if type(created) is not int:
        created=int(now if now is not None else time.time())
    if previous is not None:
        if (type(previous) is not dict or not isinstance(previous.get("session_id"),str)
            or not SESSION_RE.fullmatch(previous["session_id"])
            or not isinstance(previous.get("bundle_sha256"),str)
            or not SHA_RE.fullmatch(previous["bundle_sha256"])
            or type(previous.get("chain_index")) is not int or previous["chain_index"]<0):
            raise ValueError("invalid previous evidence link")
        prev_id=previous.get("record_id",previous["session_id"])
        if type(prev_id) is not str or not SESSION_RE.fullmatch(prev_id):
            raise ValueError("invalid previous record link")
    else:
        prev_id=None
    isolation=report.get("isolation","docker")
    if isolation not in ("docker","local_subprocess"):raise ValueError("invalid isolation mode")
    isolation_notice=d.LOCAL_ISOLATION_NOTICE if isolation=="local_subprocess" else None
    body=dict(format=FORMAT,record_id=ident,record_type="session",session_id=ident,session_sequence=0,
              created_at=created,base_commit=base,candidate_commit=candidate,status=status,
              isolation=isolation,isolation_notice=isolation_notice,
              test_commands=[r["command"] for r in rows],test_results=rows,
              review_verdict=verdict,review_reason=reason,receipt_digest=receipt_digest,
              rollback_result=_rollback_result(report),
              previous_session_id=previous["session_id"] if previous else None,
              previous_bundle_sha256=previous["bundle_sha256"] if previous else None,
              previous_record_id=prev_id,
              previous_record_sha256=previous["bundle_sha256"] if previous else None,
              session_previous_record_id=None,session_previous_record_sha256=None,
              chain_index=previous["chain_index"]+1 if previous else 0,
              production_activated=False)
    body["bundle_sha256"]=bundle_sha256(body)
    return body

def _validated_ref(bundle):
    return dict(record_id=_record_id(bundle),session_id=bundle["session_id"],
                bundle_sha256=bundle["bundle_sha256"],chain_index=bundle["chain_index"],
                signed="signature" in bundle)

def _previous_ref(evidence_dir,key_path=None,public_key_path=None):
    evidence_dir=Path(evidence_dir)
    head_path=evidence_dir/HEAD_NAME
    if head_path.exists() or head_path.is_symlink():
        if head_path.is_symlink() or not head_path.is_file():raise ValueError("invalid evidence head")
        head=_load(head_path,64*1024)
        if (head.get("format")!=HEAD_FORMAT or type(head.get("session_id")) is not str
            or not SESSION_RE.fullmatch(head["session_id"])
            or type(head.get("bundle_sha256")) is not str or not SHA_RE.fullmatch(head["bundle_sha256"])
            or type(head.get("chain_index")) is not int or head["chain_index"]<0):
            raise ValueError("malformed evidence head")
        record_id=head.get("record_id",head["session_id"])
        if type(record_id) is not str or not SESSION_RE.fullmatch(record_id):
            raise ValueError("malformed evidence head record id")
        path=evidence_dir/(record_id+".json")
        if path.is_symlink() or not path.is_file():raise ValueError("existing evidence chain invalid: head bundle missing")
        try:bundle=_load(path)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        if (_record_id(bundle)!=record_id or bundle.get("session_id")!=head["session_id"]
            or bundle.get("bundle_sha256")!=head["bundle_sha256"]):
            raise ValueError("existing evidence chain invalid: head mismatch")
        try:_validate(bundle)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        result=verify_bundle(path,key_path=key_path,public_key_path=public_key_path)
        if not result["valid"]:
            raise ValueError("existing evidence chain invalid: "+str(result.get("error")))
        return _validated_ref(bundle)
    candidates=[]
    for path in sorted(evidence_dir.iterdir()):
        if path.name==HEAD_NAME:continue
        if path.is_symlink() or not path.is_file():continue
        if path.suffix!=".json" or not SESSION_RE.fullmatch(path.stem):continue
        try:bundle=_load(path)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        try:_validate(bundle)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        candidates.append(bundle)
    if not candidates:return None
    latest=max(candidates,key=lambda b:b["chain_index"])
    result=verify_bundle(evidence_dir/(_record_id(latest)+".json"),key_path=key_path,public_key_path=public_key_path)
    if not result["valid"]:
        raise ValueError("existing evidence chain invalid: "+str(result.get("error")))
    return _validated_ref(latest)

def write_bundle(state,report,folder=None,key_path=None,require_signed=False):
    state,evidence_dir=_stream(state,create=True)
    if not require_signed and state_policy_requires_signed(state):require_signed=True
    if require_signed and key_path is None:
        raise ValueError("evidence signing policy requires signed records but no review key was provided")
    material=None
    if key_path is not None:
        material=patch.read_key_material(key_path=key_path,for_signing=True)
        if not material["ok"]:raise ValueError(material["reason"])
        if material["algorithm"]==ED25519_ALGORITHM and material.get("seed") is None:
            raise ValueError("signing requires a private key")
    ident=report.get("id") if isinstance(report,dict) else None
    if type(ident) is not str or not SESSION_RE.fullmatch(ident):raise ValueError("invalid session id")
    target=evidence_dir/(ident+".json")
    if target.exists() or target.is_symlink():raise ValueError("evidence bundle already exists")
    previous=_previous_ref(evidence_dir,key_path=key_path)
    if material is None and previous and previous.get("signed"):
        raise ValueError("existing evidence chain is signed; review key required")
    bundle=build_bundle(report,folder,previous,key_path=key_path,require_signed=require_signed)
    if material is not None:sign_record(bundle,material,node_id=_state_node_id(state,material))
    d.atomic(target,bundle)
    head=dict(format=HEAD_FORMAT,record_id=ident,session_id=ident,
              bundle_sha256=bundle["bundle_sha256"],chain_index=bundle["chain_index"],
              updated_at=int(time.time()))
    d.atomic(evidence_dir/HEAD_NAME,head)
    return dict(file=target.name,record_id=ident,bundle_sha256=bundle["bundle_sha256"],
                chain_index=bundle["chain_index"],previous_session_id=bundle["previous_session_id"],
                previous_record_id=bundle["previous_record_id"],signed=material is not None,
                signature_algorithm=bundle.get("signature_algorithm"),key_id=bundle.get("key_id"))

def require_session_record(state,session_id,key_path=None,require_signed=False,public_key_path=None):
    state,evidence_dir=_stream(state,create=False)
    if not require_signed and state_policy_requires_signed(state):require_signed=True
    if require_signed and key_path is None and public_key_path is None:
        raise ValueError("evidence signing policy requires signed records but no review key was provided")
    if type(session_id) is not str or not SESSION_RE.fullmatch(session_id):
        raise ValueError("invalid session id")
    path=evidence_dir/(session_id+".json")
    if path.is_symlink() or not path.is_file():
        raise ValueError("earlier session bundle missing")
    try:bundle=_load(path)
    except ValueError as exc:raise ValueError("earlier session bundle invalid: "+str(exc)) from exc
    try:_validate(bundle)
    except ValueError as exc:raise ValueError("earlier session bundle invalid: "+str(exc)) from exc
    if bundle.get("session_id")!=session_id or bundle.get("record_type","session")!="session":
        raise ValueError("earlier session bundle does not match the session")
    if key_path is not None or public_key_path is not None:
        result=verify_bundle(path,key_path=key_path,require_signed=True,public_key_path=public_key_path)
        if not result["valid"]:
            raise ValueError("earlier session evidence invalid: "+str(result.get("error")))
    return bundle

def _scan_session_records(evidence_dir,session_id,strict=False):
    evidence_dir=Path(evidence_dir);records=[];errors=[]
    for path in sorted(evidence_dir.iterdir()):
        if path.name==HEAD_NAME:continue
        if path.is_symlink() or not path.is_file() or path.suffix!=".json":continue
        try:bundle=_load(path)
        except ValueError as exc:
            if strict:errors.append((path.name,str(exc)))
            continue
        if type(bundle) is not dict or bundle.get("format")!=FORMAT or bundle.get("session_id")!=session_id:
            continue
        record_id=_record_id(bundle)
        if not isinstance(record_id,str) or not SESSION_RE.fullmatch(record_id):
            errors.append((path.name,"malformed evidence record id"));continue
        try:_validate(bundle)
        except ValueError as exc:
            errors.append((record_id,str(exc)));continue
        records.append((path,bundle))
    records.sort(key=lambda item:(item[1].get("session_sequence",0),item[1]["chain_index"],item[1].get("created_at",0), _record_id(item[1])))
    if strict and errors:
        raise ValueError("earlier session evidence invalid: "+errors[0][1])
    return records,errors

def write_rollback_record(state,report,receipt,final_commit,key_path=None,require_signed=False):
    state,evidence_dir=_stream(state,create=True)
    if not require_signed and state_policy_requires_signed(state):require_signed=True
    if require_signed and key_path is None:
        raise ValueError("evidence signing policy requires signed records but no review key was provided")
    material=None
    if key_path is not None:
        material=patch.read_key_material(key_path=key_path,for_signing=True)
        if not material["ok"]:raise ValueError(material["reason"])
        if material["algorithm"]==ED25519_ALGORITHM and material.get("seed") is None:
            raise ValueError("signing requires a private key")
    ident=report.get("id") if isinstance(report,dict) else None
    if type(ident) is not str or not SESSION_RE.fullmatch(ident):
        raise ValueError("invalid session id")
    initial=require_session_record(state,ident,key_path=key_path,require_signed=require_signed)
    if type(final_commit) is not str or not OID_RE.fullmatch(final_commit):
        raise ValueError("invalid final commit")
    if type(receipt) is not dict:raise ValueError("invalid rollback receipt")
    records,errors=_scan_session_records(evidence_dir,ident,strict=True)
    if any(b.get("record_type","session")=="rollback" for _,b in records):
        raise ValueError("rollback evidence already exists for session")
    session_previous=records[-1][1] if records else initial
    previous=_previous_ref(evidence_dir,key_path=key_path)
    if previous is None:raise ValueError("earlier session bundle missing")
    if material is None and (previous.get("signed") or "signature" in initial):
        raise ValueError("existing evidence chain is signed; review key required")
    next_baseline=receipt.get("next_baseline")
    if next_baseline is not None and next_baseline!=final_commit:
        raise ValueError("rollback final commit mismatch")
    status=receipt.get("status")
    if not isinstance(status,str) or not status:status="experimental_rollback"
    rollback_result=dict(status=status,performed=True,
                         base_commit=receipt.get("baseline"),
                         next_baseline=next_baseline if isinstance(next_baseline,str) else final_commit,
                         reverted_experiment=receipt.get("reverted_experiment") if isinstance(receipt.get("reverted_experiment"),str) else ident,
                         rollback_receipt_id=receipt.get("id") if isinstance(receipt.get("id"),str) else None,
                         waypoint_checkpoint=receipt.get("waypoint_checkpoint") if type(receipt.get("waypoint_checkpoint")) is int else None)
    final_commits=dict(base_commit=initial["base_commit"],candidate_commit=initial.get("candidate_commit"),
                       head_commit=final_commit,restored_commit=final_commit)
    record_id=uuid.uuid4().hex
    body=dict(format=FORMAT,record_id=record_id,record_type="rollback",session_id=ident,
              session_sequence=session_previous.get("session_sequence",0)+1,
              created_at=int(receipt.get("finished_at") if type(receipt.get("finished_at")) is int else time.time()),
              base_commit=initial["base_commit"],candidate_commit=initial.get("candidate_commit"),
              status=status,test_commands=initial["test_commands"],test_results=initial["test_results"],
              review_verdict=initial["review_verdict"],review_reason=initial["review_reason"],
              receipt_digest=initial.get("receipt_digest"),rollback_result=rollback_result,
              final_commits=final_commits,
              previous_session_id=previous["session_id"],previous_bundle_sha256=previous["bundle_sha256"],
              previous_record_id=previous["record_id"],previous_record_sha256=previous["bundle_sha256"],
              session_previous_record_id=_record_id(session_previous),
              session_previous_record_sha256=session_previous["bundle_sha256"],
              isolation=initial.get("isolation","docker"),isolation_notice=initial.get("isolation_notice"),
              chain_index=previous["chain_index"]+1,production_activated=False)
    body["bundle_sha256"]=bundle_sha256(body)
    if material is not None:sign_record(body,material,node_id=_state_node_id(state,material))
    target=evidence_dir/(record_id+".json")
    d.atomic(target,body)
    head=dict(format=HEAD_FORMAT,record_id=record_id,session_id=ident,
              bundle_sha256=body["bundle_sha256"],chain_index=body["chain_index"],
              updated_at=int(time.time()))
    d.atomic(evidence_dir/HEAD_NAME,head)
    return dict(file=target.name,record_id=record_id,session_id=ident,
                bundle_sha256=body["bundle_sha256"],chain_index=body["chain_index"],
                previous_record_id=body["previous_record_id"],
                session_previous_record_id=body["session_previous_record_id"],
                signed=material is not None,
                signature_algorithm=body.get("signature_algorithm"),key_id=body.get("key_id"))

def _validate(bundle):
    declared=bundle.get("bundle_sha256")
    if type(declared) is not str or not SHA_RE.fullmatch(declared):
        raise ValueError("malformed bundle digest")
    try:actual=bundle_sha256(bundle)
    except (ValueError,TypeError) as exc:raise ValueError("malformed evidence bundle") from exc
    if actual!=declared:raise ValueError("bundle digest mismatch")
    if bundle.get("format")!=FORMAT:raise ValueError("unsupported evidence format")
    session_id=bundle.get("session_id")
    if type(session_id) is not str or not SESSION_RE.fullmatch(session_id):
        raise ValueError("malformed session id")
    record_id=_record_id(bundle)
    if type(record_id) is not str or not SESSION_RE.fullmatch(record_id):
        raise ValueError("malformed evidence record id")
    record_type=bundle.get("record_type","session")
    if record_type not in RECORD_TYPES:raise ValueError("malformed evidence record type")
    sequence=bundle.get("session_sequence",0)
    if type(sequence) is not int or sequence<0:raise ValueError("malformed session record sequence")
    if record_type=="session" and sequence!=0:raise ValueError("malformed session record sequence")
    if type(bundle.get("created_at")) is not int or bundle["created_at"]<0:
        raise ValueError("malformed created timestamp")
    if type(bundle.get("base_commit")) is not str or not OID_RE.fullmatch(bundle["base_commit"]):
        raise ValueError("malformed base commit")
    candidate=bundle.get("candidate_commit")
    if candidate is not None and (type(candidate) is not str or not OID_RE.fullmatch(candidate)):
        raise ValueError("malformed candidate commit")
    if type(bundle.get("status")) is not str or not bundle["status"]:
        raise ValueError("malformed session status")
    commands=bundle.get("test_commands");results=bundle.get("test_results")
    if (type(commands) is not list or type(results) is not list
        or any(type(x) is not str for x in commands) or len(commands)!=len(results)
        or any(type(x) is not dict for x in results)):
        raise ValueError("malformed test evidence")
    if type(bundle.get("review_verdict")) is not str or not bundle["review_verdict"]:
        raise ValueError("malformed review verdict")
    if type(bundle.get("review_reason")) is not str or not bundle["review_reason"]:
        raise ValueError("malformed review reason")
    digest=bundle.get("receipt_digest")
    if digest is not None and (type(digest) is not str or not SHA_RE.fullmatch(digest)):
        raise ValueError("malformed receipt digest")
    if type(bundle.get("rollback_result")) is not dict:
        raise ValueError("malformed rollback result")
    if type(bundle.get("chain_index")) is not int or bundle["chain_index"]<0:
        raise ValueError("malformed chain index")
    prev_id=bundle.get("previous_session_id");prev_hash=bundle.get("previous_bundle_sha256")
    if prev_id is not None and (type(prev_id) is not str or not SESSION_RE.fullmatch(prev_id)):
        raise ValueError("malformed previous session id")
    if prev_hash is not None and (type(prev_hash) is not str or not SHA_RE.fullmatch(prev_hash)):
        raise ValueError("malformed previous bundle digest")
    prev_record=_previous_id(bundle);prev_record_hash=_previous_sha(bundle)
    if prev_record is not None and (type(prev_record) is not str or not SESSION_RE.fullmatch(prev_record)):
        raise ValueError("malformed previous record id")
    if prev_record_hash is not None and (type(prev_record_hash) is not str or not SHA_RE.fullmatch(prev_record_hash)):
        raise ValueError("malformed previous record digest")
    if bundle.get("production_activated") is not False:
        raise ValueError("evidence must be review-only")
    isolation=bundle.get("isolation","docker")
    if isolation not in ("docker","local_subprocess"):
        raise ValueError("malformed isolation mode")
    notice=bundle.get("isolation_notice")
    if isolation=="local_subprocess":
        if type(notice) is not str or "local_subprocess" not in notice or "weaker than a container" not in notice:
            raise ValueError("local_subprocess evidence missing weaker isolation notice")
    elif notice is not None and type(notice) is not str:
        raise ValueError("malformed isolation notice")
    has_alg="signature_algorithm" in bundle;has_sig="signature" in bundle
    has_key_id="key_id" in bundle
    has_signing_pub="signing_public_key" in bundle;has_signing_node="signing_node_id" in bundle
    if has_alg!=has_sig:raise ValueError("malformed evidence signature")
    if has_key_id and not has_sig:raise ValueError("malformed evidence signature")
    if (has_signing_pub or has_signing_node) and not has_sig:
        raise ValueError("malformed evidence signature")
    if has_sig:
        algorithm=bundle.get("signature_algorithm")
        signature=bundle.get("signature")
        if (type(algorithm) is not str or algorithm not in patch.SIGNATURE_ALGORITHMS
            or type(signature) is not str
            or not re.fullmatch(r"[0-9a-f]{%d}"%patch.SIGNATURE_HEX_LENGTH[algorithm],signature)):
            raise ValueError("malformed evidence signature")
        if algorithm==ED25519_ALGORITHM and not has_key_id:
            raise ValueError("malformed evidence signature")
        if has_key_id:
            key_id=bundle.get("key_id")
            if type(key_id) is not str or not SHA_RE.fullmatch(key_id):
                raise ValueError("malformed evidence signature")
        if algorithm==ED25519_ALGORITHM:
            signing_pub=bundle.get("signing_public_key")
            signing_node=bundle.get("signing_node_id")
            if (type(signing_pub) is not str or not SHA_RE.fullmatch(signing_pub)
                or type(signing_node) is not str
                or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",signing_node)):
                raise ValueError("malformed evidence signing identity")
            try:public_bytes=bytes.fromhex(signing_pub)
            except ValueError as exc:raise ValueError("malformed evidence signing public key") from exc
            if len(public_bytes)!=32 or hashlib.sha256(public_bytes).hexdigest()!=bundle.get("key_id"):
                raise ValueError("malformed evidence signing public key")
    if record_type=="revocation":
        if sequence!=0:raise ValueError("malformed revocation record sequence")
        revoked_key_id=bundle.get("revoked_key_id")
        if type(revoked_key_id) is not str or not SHA_RE.fullmatch(revoked_key_id):
            raise ValueError("malformed revocation key id")
        signed_by=bundle.get("signed_by_node_id")
        if type(signed_by) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",signed_by):
            raise ValueError("malformed revocation signer node id")
        revoked_at=bundle.get("revoked_at")
        if type(revoked_at) is not int or revoked_at<0:
            raise ValueError("malformed revocation timestamp")
        reason=bundle.get("reason")
        if type(reason) is not str or not reason.strip() or len(reason)>1000:
            raise ValueError("malformed revocation reason")
    if record_type=="rotation":
        if sequence!=0:raise ValueError("malformed rotation record sequence")
        node_id=bundle.get("node_id");signed_by=bundle.get("signed_by_node_id")
        if type(node_id) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",node_id):
            raise ValueError("malformed rotation node id")
        if (type(signed_by) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",signed_by)
            or signed_by!=node_id):
            raise ValueError("malformed rotation signer node id")
        old_key_id=bundle.get("old_key_id");new_key_id=bundle.get("new_key_id")
        new_public_key=bundle.get("new_public_key")
        if (type(old_key_id) is not str or not SHA_RE.fullmatch(old_key_id)
            or type(new_key_id) is not str or not SHA_RE.fullmatch(new_key_id)
            or type(new_public_key) is not str or not SHA_RE.fullmatch(new_public_key)):
            raise ValueError("malformed rotation key id or public key")
        if old_key_id==new_key_id:
            raise ValueError("malformed rotation key change")
        try:new_public_bytes=bytes.fromhex(new_public_key)
        except ValueError as exc:raise ValueError("malformed rotation public key") from exc
        if len(new_public_bytes)!=32 or hashlib.sha256(new_public_bytes).hexdigest()!=new_key_id:
            raise ValueError("malformed rotation public key")
        rotated_at=bundle.get("rotated_at")
        if type(rotated_at) is not int or rotated_at<0:
            raise ValueError("malformed rotation timestamp")
        reason=bundle.get("reason")
        if reason is not None and (type(reason) is not str or len(reason)>1000):
            raise ValueError("malformed rotation reason")
    if record_type=="rollback":
        if sequence<1:raise ValueError("malformed rollback record sequence")
        prev_session_id=bundle.get("session_previous_record_id")
        prev_session_sha=bundle.get("session_previous_record_sha256")
        if type(prev_session_id) is not str or not SESSION_RE.fullmatch(prev_session_id):
            raise ValueError("rollback record missing earlier session link")
        if type(prev_session_sha) is not str or not SHA_RE.fullmatch(prev_session_sha):
            raise ValueError("rollback record missing earlier session link")
        final=bundle.get("final_commits")
        if type(final) is not dict:
            raise ValueError("malformed rollback final commits")
        for key in ("base_commit","head_commit","restored_commit"):
            if type(final.get(key)) is not str or not OID_RE.fullmatch(final[key]):
                raise ValueError("malformed rollback final commits")
    return True

def _walk_chain(start,base_dir,key=None):
    current=start;chain=[];seen=set()
    while True:
        if key is not None:
            sig_error,key=_verify_record_with_expected(current,key,has_newer=bool(chain))
            if sig_error:return False,sig_error,chain
        record_id=_record_id(current)
        if record_id in seen:
            return False,"broken chain link: cycle detected",chain
        seen.add(record_id)
        chain.append(dict(record_id=record_id,session_id=current["session_id"],
                          record_type=current.get("record_type","session"),
                          session_sequence=current.get("session_sequence",0),
                          chain_index=current["chain_index"],bundle_sha256=current["bundle_sha256"],
                          signature_algorithm=current.get("signature_algorithm"),
                          key_id=current.get("key_id")))
        if len(chain)>MAX_CHAIN:return False,"broken chain link: chain too long",chain
        prev_id=_previous_id(current);prev_hash=_previous_sha(current)
        legacy_hash=current.get("previous_bundle_sha256",prev_hash)
        if legacy_hash!=prev_hash:return False,"broken chain link: previous bundle digest mismatch",chain
        if prev_id is None:
            if prev_hash is not None:return False,"broken chain link: unexpected previous digest",chain
            if current["chain_index"]!=0:
                return False,"broken chain link: non-zero chain index without previous bundle",chain
            break
        if prev_hash is None:return False,"broken chain link: previous bundle digest missing",chain
        if not SESSION_RE.fullmatch(prev_id):return False,"broken chain link: malformed previous pointer",chain
        if current["chain_index"]<=0:return False,"broken chain link: invalid chain index",chain
        prev_path=base_dir/(prev_id+".json")
        if prev_path.is_symlink() or not prev_path.is_file():
            return False,"broken chain link: previous bundle missing",chain
        try:previous=_load(prev_path)
        except ValueError as exc:
            return False,"broken chain link: previous bundle "+str(exc),chain
        try:_validate(previous)
        except ValueError as exc:
            return False,"broken chain link: previous bundle invalid: "+str(exc),chain
        if _record_id(previous)!=prev_id:
            return False,"broken chain link: previous record id mismatch",chain
        if previous["bundle_sha256"]!=prev_hash:
            return False,"broken chain link: previous bundle digest mismatch",chain
        if previous["chain_index"]!=current["chain_index"]-1:
            return False,"broken chain link: chain index mismatch",chain
        current=previous
    return True,None,chain

def _record_summary(bundle):
    final=bundle.get("final_commits")
    final_commit=final.get("head_commit") if isinstance(final,dict) else None
    if final_commit is None:
        final_commit=bundle.get("candidate_commit") or bundle.get("base_commit")
    rollback=bundle.get("rollback_result")
    return dict(record_id=_record_id(bundle),record_type=bundle.get("record_type","session"),
                session_sequence=bundle.get("session_sequence",0),chain_index=bundle["chain_index"],
                created_at=bundle.get("created_at"),bundle_sha256=bundle["bundle_sha256"],
                status=bundle.get("status"),base_commit=bundle.get("base_commit"),
                candidate_commit=bundle.get("candidate_commit"),final_commit=final_commit,
                rollback_status=rollback.get("status") if isinstance(rollback,dict) else None,
                rollback_result=rollback,final_commits=bundle.get("final_commits"),
                signature_algorithm=bundle.get("signature_algorithm"),key_id=bundle.get("key_id"),
                isolation=bundle.get("isolation","docker"),isolation_notice=bundle.get("isolation_notice"))

def _final_state(bundle):
    summary=_record_summary(bundle)
    return dict(session_id=bundle["session_id"],record_id=summary["record_id"],
                record_type=summary["record_type"],session_sequence=summary["session_sequence"],
                status=summary["status"],base_commit=summary["base_commit"],
                candidate_commit=summary["candidate_commit"],final_commit=summary["final_commit"],
                rollback_result=summary["rollback_result"],final_commits=summary["final_commits"],
                bundle_sha256=summary["bundle_sha256"],chain_index=summary["chain_index"],
                signature_algorithm=summary.get("signature_algorithm"),key_id=summary.get("key_id"),
                isolation=summary.get("isolation"),isolation_notice=summary.get("isolation_notice"))

def verify_bundle(path,key_path=None,require_signed=False,public_key_path=None):
    path=Path(path)
    material=None;keyed=False;key_error=None;key_error_status=None
    def failure(error,bundle_status="invalid",chain_status="invalid",bundle=None,target=None,chain=None,
                keyed=False,unkeyed=True,signature_status="unkeyed",notice=UNKEYED_NOTICE):
        algorithm=target.get("signature_algorithm") if isinstance(target,dict) else None
        key_id=target.get("key_id") if isinstance(target,dict) else None
        if keyed and material is not None:
            if algorithm is None:algorithm=material.get("algorithm")
            if key_id is None:key_id=material.get("key_id")
        out=dict(format=VERIFY_FORMAT,valid=False,status="invalid",bundle_status=bundle_status,
                 chain_status=chain_status,error=error,session_id=target.get("session_id") if isinstance(target,dict) else None,
                 bundle_sha256=target.get("bundle_sha256") if isinstance(target,dict) else None,
                 record_id=_record_id(target) if isinstance(target,dict) else None,
                 record_type=target.get("record_type","session") if isinstance(target,dict) else None,
                 chain_length=len(chain) if chain else 0,chain=chain or [],
                 records=[],record_count=0,final_state=None,
                 signature_status=signature_status,keyed=keyed,unkeyed=unkeyed,
                 signature_algorithm=algorithm,key_id=key_id,
                 notice=notice,signatures_checked=0,
                 production_activated=False,read_only=True)
        if isinstance(target,dict):
            out["previous_session_id"]=target.get("previous_session_id")
            out["previous_bundle_sha256"]=target.get("previous_bundle_sha256")
        return out
    def sig_status(error,default="invalid"):
        if "signature missing" in error or "missing signature" in error:return "missing"
        if "signature malformed" in error or "malformed evidence signature" in error:return "malformed"
        if "signature mismatch" in error:return "mismatch"
        return default
    try:bundle=_load(path)
    except ValueError as exc:return failure(str(exc))
    if key_path is not None or public_key_path is not None:
        material=patch.read_key_material(key_path=key_path,public_key_path=public_key_path,for_signing=False)
        if not material["ok"]:
            key_error=material["reason"];key_error_status=material.get("status")
            material=None;keyed=False
        else:
            keyed=material.get("algorithm") is not None
    try:_validate(bundle)
    except ValueError as exc:
        err=str(exc)
        if keyed:
            return failure(err,bundle=bundle,target=bundle,
                           signature_status=sig_status(err) if "signature" in err else "invalid",
                           keyed=True,unkeyed=False,notice=None)
        return failure(err,bundle=bundle,target=bundle,
                       signature_status=sig_status(err) if "signature" in err else "unkeyed",
                       keyed=False,unkeyed="signature" not in err,
                       notice=None if "signature" in err else UNKEYED_NOTICE)
    if not require_signed and path.parent.name=="evidence":
        if state_policy_requires_signed(path.parent.parent):require_signed=True
    if require_signed and key_path is None and public_key_path is None:
        err="evidence signing policy requires signed records but no review key was provided"
        return failure(err,bundle_status="valid",chain_status="invalid",bundle=bundle,target=bundle,
                       keyed=False,unkeyed=True,signature_status="key_required",notice=err)
    if key_error is not None:
        return failure(key_error,bundle_status="valid",chain_status="invalid",bundle=bundle,target=bundle,
                       keyed=False,unkeyed=True,
                       signature_status="key_permissions" if key_error_status=="key_permissions" else "key_unreadable",
                       notice=key_error)
    if keyed:
        if (bundle.get("record_type")=="rotation"
            and bundle.get("signing_node_id")==bundle.get("node_id")
            and bundle.get("new_key_id")==material.get("key_id")
            and bundle.get("new_public_key")==bytes(material.get("public") or b"").hex()):
            sig_error=None
        else:
            sig_error=verify_record_signature(bundle,material)
        if sig_error:
            return failure(sig_error,bundle_status="invalid",chain_status="invalid",
                           bundle=bundle,target=bundle,keyed=True,unkeyed=False,
                           signature_status=sig_status(sig_error),notice=None)
    chain_key=material if keyed else None
    ok,error,chain=_walk_chain(bundle,path.parent,key=chain_key)
    if not ok:
        status=sig_status(error,"valid") if keyed else "unkeyed"
        return failure(error,bundle_status="valid",chain_status="broken",bundle=bundle,
                       target=bundle,chain=chain,keyed=keyed,unkeyed=not keyed,
                       signature_status=status,notice=None if keyed else UNKEYED_NOTICE)
    session_records,errors=_scan_session_records(path.parent,bundle["session_id"],strict=False)
    if errors:
        err="session record invalid: "+errors[0][1]
        if keyed and "signature" in err:
            return failure(err,bundle_status="valid",chain_status="broken",bundle=bundle,
                           target=bundle,chain=chain,keyed=True,unkeyed=False,
                           signature_status=sig_status(err),notice=None)
        return failure(err,bundle_status="valid",chain_status="broken",bundle=bundle,
                       target=bundle,chain=chain,keyed=keyed,unkeyed=not keyed,
                       signature_status="valid" if keyed else "unkeyed",
                       notice=None if keyed else UNKEYED_NOTICE)
    ordered=[];chain_ok=True;chain_error=None
    for rec_path,rec in session_records:
        rec_ok,rec_error,rec_chain=_walk_chain(rec,path.parent,key=chain_key)
        if not rec_ok:
            chain_ok=False;chain_error=rec_error;break
    if chain_ok:
        if not session_records or session_records[0][1].get("record_type","session") not in ("session","revocation","rotation"):
            chain_ok=False;chain_error="rollback record missing earlier session link"
        elif session_records[0][1].get("record_type","session") in ("revocation","rotation"):
            record_type=session_records[0][1].get("record_type","session")
            if len(session_records)!=1:
                chain_ok=False;chain_error="malformed "+record_type+" record sequence"
            elif session_records[0][1].get("session_sequence",0)!=0:
                chain_ok=False;chain_error="malformed initial session record"
            else:
                ordered.append(_record_summary(session_records[0][1]))
        else:
            for index,(rec_path,rec) in enumerate(session_records):
                if index==0:
                    if rec.get("record_type","session")!="session" or rec.get("session_sequence",0)!=0:
                        chain_ok=False;chain_error="malformed initial session record";break
                else:
                    previous=ordered[-1]
                    if rec.get("record_type","session")!="rollback":
                        chain_ok=False;chain_error="malformed later session record";break
                    if rec.get("session_sequence",0)!=index:
                        chain_ok=False;chain_error="broken chain link: session record order mismatch";break
                    if (rec.get("session_previous_record_id")!=previous["record_id"]
                        or rec.get("session_previous_record_sha256")!=previous["bundle_sha256"]):
                        chain_ok=False;chain_error="rollback record missing earlier session link";break
                ordered.append(_record_summary(rec))
    if not chain_ok:
        err=chain_error or "broken chain link: session evidence invalid"
        if keyed and "signature" in err:
            return failure(err,bundle_status="valid",chain_status="broken",bundle=bundle,
                           target=bundle,chain=chain,keyed=True,unkeyed=False,
                           signature_status=sig_status(err),notice=None)
        return failure(err,bundle_status="valid",chain_status="broken",bundle=bundle,
                       target=bundle,chain=chain,keyed=keyed,unkeyed=not keyed,
                       signature_status="valid" if keyed else "unkeyed",
                       notice=None if keyed else UNKEYED_NOTICE)
    # Ensure the target record is one of the verified session records.
    target_id=_record_id(bundle)
    if not any(row["record_id"]==target_id for row in ordered):
        return failure("target record missing from session evidence",bundle_status="valid",
                       chain_status="broken",bundle=bundle,target=bundle,chain=chain,
                       keyed=keyed,unkeyed=not keyed,
                       signature_status="valid" if keyed else "unkeyed",
                       notice=None if keyed else UNKEYED_NOTICE)
    final_bundle=session_records[-1][1]
    checked_ids=set(row["record_id"] for row in chain)|set(row["record_id"] for row in ordered)
    result=dict(format=VERIFY_FORMAT,valid=True,status="valid",bundle_status="valid",
                chain_status="valid",error=None,session_id=bundle["session_id"],
                bundle_sha256=bundle["bundle_sha256"],record_id=_record_id(bundle),
                record_type=bundle.get("record_type","session"),session_sequence=bundle.get("session_sequence",0),
                chain_index=bundle["chain_index"],chain_length=len(chain),chain=chain,
                records=ordered,record_count=len(ordered),final_state=_final_state(final_bundle),
                previous_session_id=bundle.get("previous_session_id"),
                previous_bundle_sha256=bundle.get("previous_bundle_sha256"),
                signature_status="valid" if keyed else "unkeyed",keyed=keyed,unkeyed=not keyed,
                notice=None if keyed else UNKEYED_NOTICE,
                signature_algorithm=(material.get("algorithm") if keyed and material is not None
                                     else bundle.get("signature_algorithm")),
                key_id=((material.get("key_id") if keyed and material is not None else None)
                        or bundle.get("key_id")),
                signatures_checked=len(checked_ids) if keyed else 0,
                isolation=final_bundle.get("isolation","docker"),
                isolation_notice=final_bundle.get("isolation_notice"),
                production_activated=False,read_only=True)
    head_path=path.parent/HEAD_NAME
    head=None
    if head_path.is_file() and not head_path.is_symlink():
        try:
            value=_load(head_path,64*1024)
            if value.get("format")==HEAD_FORMAT and isinstance(value.get("session_id"),str):
                head=dict(record_id=value.get("record_id",value.get("session_id")),
                          session_id=value.get("session_id"),
                          bundle_sha256=value.get("bundle_sha256"),chain_index=value.get("chain_index"))
        except ValueError:head=None
    result["head"]=head
    result["is_head"]=bool(head and head.get("record_id")==_record_id(bundle)
                          and head.get("bundle_sha256")==bundle["bundle_sha256"])
    return result

def state_policy_requires_signed(state):
    if state is None:return False
    try:
        base=Path(state)/"experimental-repo"
        if base.is_dir() and not base.is_symlink():
            return bool(patch.resolve_signing_policy(base).get("require_signed"))
    except (OSError,ValueError,TypeError):
        return True
    return False

def resolve_bundle(args):
    bundle=getattr(args,"bundle",None)
    if bundle is not None:return Path(bundle)
    state=getattr(args,"state",None);session=getattr(args,"session",None);record=getattr(args,"record",None)
    if record is not None and state is not None:return record_path(state,record)
    if state is None or session is None:
        raise ValueError("--bundle, --state with --record, or --state with --session are required")
    return bundle_path(state,session)

def run_cli(args):
    try:path=resolve_bundle(args)
    except ValueError as exc:
        result=dict(format=VERIFY_FORMAT,valid=False,status="invalid",bundle_status="invalid",
                    chain_status="invalid",error=str(exc),session_id=None,bundle_sha256=None,
                    record_id=None,record_type=None,chain_length=0,chain=[],records=[],
                    record_count=0,final_state=None,signature_status="unkeyed",keyed=False,
                    unkeyed=True,notice=UNKEYED_NOTICE,signature_algorithm=None,key_id=None,
                    signatures_checked=0,production_activated=False,read_only=True)
    else:
        require_signed=bool(getattr(args,"require_signed",False))
        if state_policy_requires_signed(getattr(args,"state",None)):require_signed=True
        result=verify_bundle(path,key_path=getattr(args,"review_key",None),require_signed=require_signed,
                             public_key_path=getattr(args,"public_key",None))
    print("EVIDENCE97",d.canonical(result),flush=True)
    return 0 if result["valid"] else 2

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    verify=sub.add_parser("verify",help="Read-only verify one evidence record and report session chain state")
    verify.add_argument("--bundle",type=Path)
    verify.add_argument("--state",type=Path)
    verify.add_argument("--session")
    verify.add_argument("--record")
    verify.add_argument("--review-key")
    verify.add_argument("--public-key")
    verify.add_argument("--require-signed",action="store_true")
    args=parser.parse_args(argv)
    return run_cli(args)

if __name__=="__main__":raise SystemExit(main())
