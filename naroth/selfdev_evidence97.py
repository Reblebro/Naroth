#!/usr/bin/env python3
"""Portable, append-only self-development evidence bundles and read-only chain verification.

No networking, deployment, activation, or source mutation occurs here.
"""
import argparse,json,re,time
from pathlib import Path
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

def bundle_sha256(bundle):
    if type(bundle) is not dict:raise ValueError("malformed evidence bundle")
    body={k:v for k,v in bundle.items() if k!="bundle_sha256"}
    return d.digest(d.canonical(body).encode("utf-8"))

def clip(value,limit=400):
    text=value if isinstance(value,str) else str(value)
    return text if len(text)<=limit else text[:limit]+"...[clipped]"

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

def _review(report,folder):
    meta=report.get("promotion_review")
    meta=meta if isinstance(meta,dict) else {}
    raw=None;receipt=None
    if folder is not None:
        rel=meta.get("receipt","review-receipt.json")
        if type(rel) is str and rel and Path(rel).name==rel:
            path=Path(folder)/rel
            if path.is_file() and not path.is_symlink():
                try:raw=path.read_bytes()
                except OSError:raw=None
        if raw is not None:
            try:receipt=json.loads(raw)
            except (ValueError,UnicodeDecodeError):receipt=None
    if raw is not None:
        receipt_digest=d.digest(raw)
        expected=meta.get("receipt_sha256")
        if expected is not None and expected!=receipt_digest:
            raise ValueError("promotion receipt digest mismatch")
        if isinstance(receipt,dict):
            verdict=receipt.get("verdict") if isinstance(receipt.get("verdict"),str) else "malformed"
            reason=receipt.get("reason") if isinstance(receipt.get("reason"),str) else "malformed review receipt"
        else:
            verdict="malformed";reason="malformed review receipt"
        return verdict,reason,receipt_digest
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

def build_bundle(report,folder=None,previous=None,now=None):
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
    verdict,reason,receipt_digest=_review(report,folder)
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
    body=dict(format=FORMAT,session_id=ident,created_at=created,base_commit=base,
              candidate_commit=candidate,status=status,test_commands=[r["command"] for r in rows],
              test_results=rows,review_verdict=verdict,review_reason=reason,
              receipt_digest=receipt_digest,rollback_result=_rollback_result(report),
              previous_session_id=previous["session_id"] if previous else None,
              previous_bundle_sha256=previous["bundle_sha256"] if previous else None,
              chain_index=previous["chain_index"]+1 if previous else 0,
              production_activated=False)
    body["bundle_sha256"]=bundle_sha256(body)
    return body

def _previous_ref(evidence_dir):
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
        path=evidence_dir/(head["session_id"]+".json")
        if path.is_symlink() or not path.is_file():raise ValueError("existing evidence chain invalid: head bundle missing")
        try:bundle=_load(path)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        if bundle.get("session_id")!=head["session_id"] or bundle.get("bundle_sha256")!=head["bundle_sha256"]:
            raise ValueError("existing evidence chain invalid: head mismatch")
        try:_validate(bundle)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        result=verify_bundle(path)
        if not result["valid"]:
            raise ValueError("existing evidence chain invalid: "+str(result.get("error")))
        return dict(session_id=head["session_id"],bundle_sha256=head["bundle_sha256"],
                    chain_index=head["chain_index"])
    candidates=[]
    for path in sorted(evidence_dir.iterdir()):
        if path.name==HEAD_NAME:continue
        if path.is_symlink() or not path.is_file():continue
        if not SESSION_RE.fullmatch(path.stem):continue
        try:bundle=_load(path)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        try:_validate(bundle)
        except ValueError as exc:raise ValueError("existing evidence chain invalid: "+str(exc)) from exc
        candidates.append(bundle)
    if not candidates:return None
    latest=max(candidates,key=lambda b:b["chain_index"])
    result=verify_bundle(evidence_dir/(latest["session_id"]+".json"))
    if not result["valid"] or result["head"] is not None and result["head"].get("chain_index",latest["chain_index"])>latest["chain_index"]:
        raise ValueError("existing evidence chain invalid: "+str(result.get("error") or "ambiguous head"))
    return dict(session_id=latest["session_id"],bundle_sha256=latest["bundle_sha256"],
                chain_index=latest["chain_index"])

def write_bundle(state,report,folder=None):
    state,evidence_dir=_stream(state,create=True)
    ident=report.get("id") if isinstance(report,dict) else None
    if type(ident) is not str or not SESSION_RE.fullmatch(ident):raise ValueError("invalid session id")
    target=evidence_dir/(ident+".json")
    if target.exists() or target.is_symlink():raise ValueError("evidence bundle already exists")
    previous=_previous_ref(evidence_dir)
    bundle=build_bundle(report,folder,previous)
    d.atomic(target,bundle)
    head=dict(format=HEAD_FORMAT,session_id=ident,bundle_sha256=bundle["bundle_sha256"],
              chain_index=bundle["chain_index"],updated_at=int(time.time()))
    d.atomic(evidence_dir/HEAD_NAME,head)
    return dict(file=target.name,bundle_sha256=bundle["bundle_sha256"],
                chain_index=bundle["chain_index"],previous_session_id=bundle["previous_session_id"])

def _validate(bundle):
    declared=bundle.get("bundle_sha256")
    if type(declared) is not str or not SHA_RE.fullmatch(declared):
        raise ValueError("malformed bundle digest")
    try:actual=bundle_sha256(bundle)
    except (ValueError,TypeError) as exc:raise ValueError("malformed evidence bundle") from exc
    if actual!=declared:raise ValueError("bundle digest mismatch")
    if bundle.get("format")!=FORMAT:raise ValueError("unsupported evidence format")
    if type(bundle.get("session_id")) is not str or not SESSION_RE.fullmatch(bundle["session_id"]):
        raise ValueError("malformed session id")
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
    if bundle.get("production_activated") is not False:
        raise ValueError("evidence must be review-only")
    return True

def _verify_result(target,chain):
    return dict(format=VERIFY_FORMAT,valid=True,status="valid",bundle_status="valid",
                chain_status="valid",error=None,session_id=target["session_id"],
                bundle_sha256=target["bundle_sha256"],chain_index=target["chain_index"],
                chain_length=len(chain),chain=chain,
                previous_session_id=target["previous_session_id"],
                previous_bundle_sha256=target["previous_bundle_sha256"],
                production_activated=False,read_only=True)

def verify_bundle(path):
    path=Path(path)
    try:bundle=_load(path)
    except ValueError as exc:
        return dict(format=VERIFY_FORMAT,valid=False,status="invalid",bundle_status="invalid",
                    chain_status="invalid",error=str(exc),session_id=None,bundle_sha256=None,
                    chain_length=0,chain=[],production_activated=False,read_only=True)
    try:_validate(bundle)
    except ValueError as exc:
        return dict(format=VERIFY_FORMAT,valid=False,status="invalid",bundle_status="invalid",
                    chain_status="invalid",error=str(exc),
                    session_id=bundle.get("session_id") if isinstance(bundle.get("session_id"),str) else None,
                    bundle_sha256=bundle.get("bundle_sha256") if isinstance(bundle.get("bundle_sha256"),str) else None,
                    chain_length=0,chain=[],production_activated=False,read_only=True)
    target=bundle;current=bundle;chain=[];seen=set();base_dir=path.parent
    def broken(reason):
        out=dict(format=VERIFY_FORMAT,valid=False,status="invalid",bundle_status="valid",
                 chain_status="broken",error=reason,session_id=target["session_id"],
                 bundle_sha256=target["bundle_sha256"],chain_index=target["chain_index"],
                 chain_length=len(chain),chain=chain,
                 previous_session_id=target["previous_session_id"],
                 previous_bundle_sha256=target["previous_bundle_sha256"],
                 production_activated=False,read_only=True)
        return out
    while True:
        sid=current["session_id"]
        if sid in seen:return broken("broken chain link: cycle detected")
        seen.add(sid)
        chain.append(dict(session_id=sid,chain_index=current["chain_index"],
                          bundle_sha256=current["bundle_sha256"]))
        if len(chain)>MAX_CHAIN:return broken("broken chain link: chain too long")
        prev_id=current["previous_session_id"];prev_hash=current["previous_bundle_sha256"]
        if prev_id is None:
            if prev_hash is not None:return broken("broken chain link: unexpected previous digest")
            if current["chain_index"]!=0:
                return broken("broken chain link: non-zero chain index without previous bundle")
            break
        if prev_hash is None:return broken("broken chain link: previous bundle digest missing")
        if current["chain_index"]<=0:return broken("broken chain link: invalid chain index")
        prev_path=base_dir/(prev_id+".json")
        if prev_path.is_symlink() or not prev_path.is_file():
            return broken("broken chain link: previous bundle missing")
        try:previous=_load(prev_path)
        except ValueError as exc:
            return broken("broken chain link: previous bundle "+str(exc))
        try:_validate(previous)
        except ValueError as exc:
            return broken("broken chain link: previous bundle invalid: "+str(exc))
        if previous["session_id"]!=prev_id:
            return broken("broken chain link: previous session id mismatch")
        if previous["bundle_sha256"]!=prev_hash:
            return broken("broken chain link: previous bundle digest mismatch")
        if previous["chain_index"]!=current["chain_index"]-1:
            return broken("broken chain link: chain index mismatch")
        current=previous
    result=_verify_result(target,chain)
    head_path=base_dir/HEAD_NAME
    head=None
    if head_path.is_file() and not head_path.is_symlink():
        try:
            value=_load(head_path,64*1024)
            if value.get("format")==HEAD_FORMAT and isinstance(value.get("session_id"),str):
                head=dict(session_id=value.get("session_id"),bundle_sha256=value.get("bundle_sha256"),
                          chain_index=value.get("chain_index"))
        except ValueError:head=None
    result["head"]=head
    result["is_head"]=bool(head and head.get("session_id")==target["session_id"]
                          and head.get("bundle_sha256")==target["bundle_sha256"])
    return result

def resolve_bundle(args):
    bundle=getattr(args,"bundle",None)
    if bundle is not None:return Path(bundle)
    state=getattr(args,"state",None);session=getattr(args,"session",None)
    if state is None or session is None:
        raise ValueError("--bundle or both --state and --session are required")
    return bundle_path(state,session)

def run_cli(args):
    try:path=resolve_bundle(args)
    except ValueError as exc:
        result=dict(format=VERIFY_FORMAT,valid=False,status="invalid",bundle_status="invalid",
                    chain_status="invalid",error=str(exc),session_id=None,bundle_sha256=None,
                    chain_length=0,chain=[],production_activated=False,read_only=True)
    else:result=verify_bundle(path)
    print("EVIDENCE97",d.canonical(result),flush=True)
    return 0 if result["valid"] else 2

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    verify=sub.add_parser("verify",help="Read-only verify one evidence bundle and report chain state")
    verify.add_argument("--bundle",type=Path)
    verify.add_argument("--state",type=Path)
    verify.add_argument("--session")
    args=parser.parse_args(argv)
    return run_cli(args)

if __name__=="__main__":raise SystemExit(main())
