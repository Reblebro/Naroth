#!/usr/bin/env python3
"""Persistent work queue for bounded self-development tasks; no deployment.

The queue lives in the state directory as work-queue.json. Ranking picks the
highest-impact open entry whose risk score is at or below the acceptable risk
threshold (default 5), then lower risk, then id. Blocked entries are skipped and
their stored reason is reported. The run command checks supervisor guardrails
before starting a self-development cycle. It records the cycle result and the
evidence-chain reference on the entry. A completed cycle is only done when the
entry capability check passes; otherwise it is attempted with the check output.
The summary command prints the queue and the top three next picks with reasons.
"""
import argparse,copy,datetime,fcntl,ipaddress,json,os,re,shlex,signal,stat,subprocess,sys,time
from pathlib import Path
import self_develop96 as d
import project_patch71 as patch
import selfdev_evidence97 as evidence
import selfdev_supervisor97 as supervisor
import selfdev_finder101 as finder

QUEUE_NAME="work-queue.json"
QUEUE_LOCK_NAME="work-queue.lock"
RUN_LOG_NAME="work-queue-runs.jsonl"
QUEUE_FORMAT="seth-work-queue-v1"
SUMMARY_FORMAT="seth-work-queue-summary-v1"
RESULT_FORMAT="seth-work-queue-run-v1"
RUN_LOG_FORMAT="seth-work-queue-run-log-v1"
UNATTENDED_FORMAT="seth-work-queue-unattended-v1"
REOPEN_FORMAT="seth-work-queue-reopen-v1"
RECOVERY_FORMAT="seth-work-queue-recovery-v1"
SERVICE_FORMAT="seth-work-queue-service-v1"
SERVICE_HEARTBEAT_FORMAT="seth-work-queue-service-heartbeat-v1"
SERVICE_SELF_CHECK_FORMAT="seth-work-queue-service-self-check-v1"
DISCOVERY_FORMAT="seth-work-queue-discovery-v1"
DEFAULT_DISCOVERY_LIMIT=64
MAX_DISCOVERY_LIMIT=200
SERVICE_HEARTBEAT_NAME="service-heartbeat.json"
HEARTBEAT_NAME=SERVICE_HEARTBEAT_NAME
SERVICE_STOP_NAME="service.stop"
STOP_NAME=SERVICE_STOP_NAME
DEFAULT_SERVICE_MAX_RUNS=20
MAX_SERVICE_MAX_RUNS=1000
DEFAULT_SERVICE_DAILY_LIMIT=24
MAX_SERVICE_DAILY_LIMIT=1000
DEFAULT_SERVICE_COOLDOWN=60.0
DEFAULT_SERVICE_REFUSAL_WAIT=60.0
MAX_SERVICE_WAIT=86400.0
STATES=("open","active","attempted","done","blocked")
NO_CHANGE_STATUSES=frozenset(("no_reproduced_public_defect","no_defect_in_approved_probes"))
DEFAULT_CAPABILITY_TIMEOUT=30
MAX_CAPABILITY_TIMEOUT=300
MAX_CAPABILITY_OUTPUT=4000
MAX_ACCEPTABLE_RISK=5
MAX_ENTRIES=200
DEFAULT_UNATTENDED_ENTRIES=3
DEFAULT_UNATTENDED_SECONDS=600
DEFAULT_MAX_BLOCKED=1
MAX_UNATTENDED_ENTRIES=100
MAX_UNATTENDED_SECONDS=86400
MAX_QUEUE_BYTES=4*1024*1024
TEMP_RECEIPT_GRACE_SECONDS=300
ID_RE=re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
SUCCESS_STATUSES=frozenset(("done","completed","ok","success","verified_candidate",
                            "awaiting_review","no_reproduced_public_defect",
                            "no_defect_in_approved_probes"))
EVIDENCE_KEYS=("record_id","session_id","bundle_sha256","chain_index",
               "previous_record_id","previous_session_id","bundle_file",
               "signed","signature_algorithm","key_id","chain_status",
               "signature_status","chain_length")

def _repo_python(code,timeout=15):
    preamble=("import pathlib,sys; "
              "p=pathlib.Path('naroth'); "
              "sys.path.insert(0,str(p if p.is_dir() else pathlib.Path('.'))); ")
    return {"command":[sys.executable,"-B","-c",preamble+code],"timeout":timeout}

def _behavior_check(*methods,route=None):
    names=["test_selfdev_evidence_share99.BundleStoreCapabilityTests."+method for method in methods]
    if route:
        route_methods=[route] if type(route) is str else list(route)
        names.extend("test_selfdev_evidence_share99.BundleStoreRouteCapabilityTests."+method
                     for method in route_methods)
    return {"command":[sys.executable,"-B","-m","unittest","-v",*names],
            "cwd":"source","timeout":60}

LIVE_TLS_EVIDENCE_FORMAT="seth-live-tls-evidence-v1"
LIVE_TLS_REQUIRED_ROUTES=("list","delete_version","prune","migrate","node_pull","node_push")

def validate_live_tls_evidence(data):
    """Validate the recorded live non-loopback TLS proof; return (ok, reason)."""
    if type(data) is not dict:
        return False,"evidence must be a JSON object"
    if data.get("format")!=LIVE_TLS_EVIDENCE_FORMAT:
        return False,"missing or unsupported format"
    if data.get("verified") is not True:
        return False,"verified must be true"
    if data.get("loopback") is not False:
        return False,"loopback must be false"
    address=data.get("address")
    if type(address) is not str or not address.strip():
        return False,"missing address"
    try:
        parsed=ipaddress.ip_address(address)
    except ValueError:
        return False,"address must be an IP address"
    if parsed.is_loopback:
        return False,"address must not be loopback"
    if parsed.is_unspecified:
        return False,"address must be a concrete reachable address"
    port=data.get("port")
    if type(port) is not int or isinstance(port,bool) or not 1<=port<=65535:
        return False,"missing or invalid port"
    fingerprint=data.get("certificate_fingerprint")
    if type(fingerprint) is not str or not re.fullmatch(r"[0-9a-f]{64}",fingerprint):
        return False,"missing or invalid certificate_fingerprint"
    stamp=data.get("time")
    if isinstance(stamp,bool) or not isinstance(stamp,(int,str)):
        return False,"missing time"
    if isinstance(stamp,int):
        if stamp<=0:
            return False,"invalid time"
    elif not stamp.strip():
        return False,"missing time"
    routes=data.get("routes_proved")
    if type(routes) is not list or any(type(item) is not str for item in routes):
        return False,"missing routes_proved"
    missing=[route for route in LIVE_TLS_REQUIRED_ROUTES if route not in routes]
    if missing:
        return False,"routes_proved missing required routes: "+",".join(missing)
    return True,"verified"

def validate_live_tls_evidence_file(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file():
        return False,"evidence file missing or invalid"
    try:
        data=json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError,UnicodeDecodeError):
        return False,"evidence file malformed"
    return validate_live_tls_evidence(data)

SEED_ENTRIES=(
    dict(id="live-docker-run",
         title="Execute one real Docker container self-development cycle",
         target="selfdev_supervisor97.docker_isolation",
         impact=10,risk=3,
         evidence_needed="Docker host output for one container cycle and the live container cannot-read-outside-mount test",
         capability_check={
             "command":["docker","run","--rm","--pull","never","--network","none",
                        "--read-only","--tmpfs","/tmp:rw,noexec,nosuid,size=16m",
                        "--user","65534:65534","--cap-drop","ALL","--security-opt",
                        "no-new-privileges","python:3.12-slim","python3","-c",
                        "print('live-docker-capability-ok')"],
             "timeout":30},
         state="open"),
    dict(id="old-store-migration",
         title="Migrate old single-file evidence bundle stores to versioned history",
         target="selfdev_evidence_share99.BundleStore.migrate_legacy",
         impact=9,risk=4,
         evidence_needed="Tests that migrate old single-file <key-id>.bundle history into the versioned store",
         capability_check=_behavior_check("test_migration_refuses_half_done_state",
                                         "test_migration_keeps_bytes_and_signatures_valid",
                                         route="test_network_migrate_keeps_bytes_and_refuses_half_done"),
         state="open"),
    dict(id="non-loopback-live-tls",
         title="Run a live non-loopback TLS evidence-sharing session",
         target="selfdev_evidence_share99.ShareServer TLS",
         impact=8,risk=4,
         evidence_needed="Owner live non-loopback TLS run output with certificate pin and replay checks",
         capability_check=_repo_python(
             "import selfdev_queue100 as q; path=pathlib.Path('naroth/docs/live-non-loopback-tls-evidence.json'); "
             "ok,reason=q.validate_live_tls_evidence_file(path)\n"
             "print('non-loopback-live-tls capability verified' if ok else "
             "'non-loopback-live-tls evidence invalid: '+str(reason)+': '+str(path))\n"
             "raise SystemExit(0 if ok else 1)"),
         state="open"),
    dict(id="single-version-delete",
         title="Add owner delete for a single evidence history version",
         target="selfdev_evidence_share99.BundleStore.delete",
         impact=7,risk=2,
         evidence_needed="Tests that a single version can be deleted while other versions remain",
         capability_check=_behavior_check("test_delete_one_version_keeps_rest",
                                         route="test_network_delete_one_version_keeps_rest"),
         state="open"),
    dict(id="history-pruning",
         title="Add bounded evidence history pruning",
         target="selfdev_evidence_share99.BundleStore.prune",
         impact=6,risk=3,
         evidence_needed="Tests for bounded history retention that keep the current version",
         capability_check=_behavior_check("test_prune_keeps_newest",
                                         "test_prune_refuses_referenced_version",
                                         route="test_network_prune_keeps_newest_and_refuses_referenced"),
         state="open"),
    dict(id="listing-pagination",
         title="Add pagination to evidence history listing",
         target="selfdev_evidence_share99.BundleStore.list",
         impact=5,risk=1,
         evidence_needed="Tests for paginated listing order and stable cursors",
         capability_check=_behavior_check("test_paging_walk_visits_once",
                                         "test_paging_change_between_pages_no_repeat_or_drop",
                                         route="test_network_paging_cursor_and_walk"),
         state="open"),
)
SEED_BY_ID={entry["id"]:entry for entry in SEED_ENTRIES}

def _field_text(value,name,limit=600):
    if type(value) is not str or not value.strip() or len(value)>limit:
        raise ValueError("invalid work queue entry "+name)
    return value

def _evidence_value(entry):
    if "evidence_needed" in entry:value=entry["evidence_needed"]
    elif "evidence" in entry:value=entry["evidence"]
    else:raise ValueError("invalid work queue entry evidence_needed")
    if type(value) is str:
        if not value.strip() or len(value)>1200:
            raise ValueError("invalid work queue entry evidence_needed")
        return value
    if type(value) is list:
        if not value or len(value)>32 or any(type(item) is not str or not item.strip() or len(item)>400 for item in value):
            raise ValueError("invalid work queue entry evidence_needed")
        return list(value)
    raise ValueError("invalid work queue entry evidence_needed")

def _score(entry,primary,alias):
    value=entry[primary] if primary in entry else entry.get(alias)
    if type(value) is not int or isinstance(value,bool) or not 0<=value<=100:
        raise ValueError("invalid work queue entry "+primary)
    return value

def _capability_spec(value):
    if value is None:return None
    if type(value) is str:
        if not value.strip() or len(value)>4000:
            raise ValueError("invalid work queue entry capability_check")
        return value
    if type(value) is list:
        if (not value or len(value)>64
            or any(type(item) is not str or not item or len(item)>2000 for item in value)):
            raise ValueError("invalid work queue entry capability_check")
        return list(value)
    if type(value) is not dict:
        raise ValueError("invalid work queue entry capability_check")
    raw=value.get("command",value.get("argv",value.get("test")))
    if type(raw) is str:
        if not raw.strip() or len(raw)>4000:
            raise ValueError("invalid work queue entry capability_check")
    elif type(raw) is list:
        if (not raw or len(raw)>64
            or any(type(item) is not str or not item or len(item)>2000 for item in raw)):
            raise ValueError("invalid work queue entry capability_check")
    else:
        raise ValueError("invalid work queue entry capability_check")
    timeout=value.get("timeout",DEFAULT_CAPABILITY_TIMEOUT)
    if (isinstance(timeout,bool) or not isinstance(timeout,(int,float))
        or not 0<timeout<=MAX_CAPABILITY_TIMEOUT):
        raise ValueError("invalid work queue entry capability_check timeout")
    expect=value.get("expect_exit",0)
    if type(expect) is not int or isinstance(expect,bool) or not 0<=expect<=255:
        raise ValueError("invalid work queue entry capability_check expect_exit")
    cwd=value.get("cwd","repo")
    if cwd not in ("repo","source","state","candidate"):
        raise ValueError("invalid work queue entry capability_check cwd")
    out=dict(value);out["command"]=raw;out["timeout"]=timeout;out["expect_exit"]=expect;out["cwd"]=cwd
    out.pop("argv",None);out.pop("test",None)
    return out

def _normalize_entry(raw):
    if type(raw) is not dict:
        raise ValueError("invalid work queue entry")
    ident=raw.get("id")
    if type(ident) is not str or not ID_RE.fullmatch(ident):
        raise ValueError("invalid work queue entry id")
    title=_field_text(raw.get("title"),"title",300)
    target=_field_text(raw.get("target"),"target",200)
    evidence=_evidence_value(raw)
    impact=_score(raw,"impact","impact_score")
    risk=_score(raw,"risk","risk_score")
    state=raw.get("state")
    if state not in STATES:
        raise ValueError("invalid work queue entry state")
    entry=dict(raw)
    entry.update(id=ident,title=title,target=target,evidence_needed=evidence,
                 impact=impact,risk=risk,state=state)
    raw_check=entry.get("capability_check")
    if raw_check is None and ident in SEED_BY_ID:
        raw_check=copy.deepcopy(SEED_BY_ID[ident].get("capability_check"))
    if raw_check is not None:
        entry["capability_check"]=_capability_spec(raw_check)
    else:
        entry.pop("capability_check",None)
    entry.pop("impact_score",None);entry.pop("risk_score",None);entry.pop("evidence",None)
    return entry

def _validate_queue(obj):
    if type(obj) is not dict or obj.get("format")!=QUEUE_FORMAT:
        raise ValueError("invalid work queue format")
    entries=obj.get("entries")
    if type(entries) is not list or len(entries)>MAX_ENTRIES:
        raise ValueError("invalid work queue entries")
    normalized=[];seen=set()
    for raw in entries:
        entry=_normalize_entry(raw)
        if entry["id"] in seen:raise ValueError("duplicate work queue entry id")
        seen.add(entry["id"]);normalized.append(entry)
    out=dict(obj);out["entries"]=normalized
    return out

def default_queue(now=None):
    return dict(format=QUEUE_FORMAT,entries=[copy.deepcopy(entry) for entry in SEED_ENTRIES],
                updated_at=int(time.time() if now is None else now))

def _state_dir(state,create=False):
    state=Path(state)
    if state.is_symlink() or (state.exists() and not state.is_dir()):
        raise ValueError("invalid work queue state directory")
    if create:state.mkdir(mode=0o700,parents=True,exist_ok=True)
    elif not state.is_dir():raise ValueError("work queue state directory missing")
    return state.resolve()

def queue_path(state):
    return _state_dir(state)/QUEUE_NAME

def load_queue(state,seed_if_missing=False):
    state_dir=_state_dir(state,create=bool(seed_if_missing))
    path=state_dir/QUEUE_NAME
    if path.is_symlink():raise ValueError("work queue file is a symlink")
    if not path.exists():
        if seed_if_missing:return seed_queue(state_dir)
        raise ValueError("work queue missing")
    if not path.is_file():raise ValueError("invalid work queue file")
    try:
        with path.open("rb") as handle:
            raw=handle.read(MAX_QUEUE_BYTES+1)
    except OSError as exc:
        raise ValueError("work queue unreadable or malformed") from exc
    if len(raw)>MAX_QUEUE_BYTES:raise ValueError("work queue too large")
    try:obj=json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError,ValueError) as exc:
        raise ValueError("work queue unreadable or malformed") from exc
    return _validate_queue(obj)

def save_queue(state,queue):
    state_dir=_state_dir(state,create=True)
    normalized=_validate_queue(queue)
    encoded=(d.canonical(normalized)+"\n").encode("utf-8")
    if len(encoded)>MAX_QUEUE_BYTES:raise ValueError("work queue too large")
    path=state_dir/QUEUE_NAME
    if path.is_symlink():raise ValueError("work queue file is a symlink")
    if path.exists() and not path.is_file():raise ValueError("invalid work queue file")
    d.atomic(path,normalized)
    return normalized

def seed_queue(state,force=False,now=None):
    state_dir=_state_dir(state,create=True)
    path=state_dir/QUEUE_NAME
    if path.is_symlink():raise ValueError("work queue file is a symlink")
    if path.exists() and not force:raise ValueError("work queue already exists")
    queue=default_queue(now=now)
    return save_queue(state_dir,queue)

def _blocked_reason(entry):
    for key in ("blocked_reason","reason"):
        value=entry.get(key)
        if type(value) is str and value.strip():return value.strip()
    result=entry.get("result")
    if isinstance(result,dict):
        for key in ("blocked_reason","reason","error"):
            value=result.get(key)
            if type(value) is str and value.strip():return value.strip()
    return "blocked without a recorded reason"

def _why_ranked(entry,rank,max_risk):
    base=f"impact {entry['impact']}, risk {entry['risk']} <= acceptable risk {max_risk}"
    if rank==1:
        return base+"; top pick: highest impact with acceptable risk (tie-break lower risk, then id)"
    return base+f"; rank {rank}: next highest impact with acceptable risk (tie-break lower risk, then id)"

def rank_entries(entries,max_risk=None):
    """Return (ranked_rows, skipped_rows) using the deterministic queue rule."""
    threshold=MAX_ACCEPTABLE_RISK if max_risk is None else max_risk
    if type(threshold) is not int or isinstance(threshold,bool) or not 0<=threshold<=100:
        raise ValueError("invalid acceptable risk threshold")
    ranked=[];skipped=[]
    for raw in entries:
        entry=_normalize_entry(raw)
        if entry["state"]=="blocked":
            detail=_blocked_reason(entry)
            skipped.append(dict(id=entry["id"],state="blocked",reason="blocked: "+detail,
                                blocked_reason=detail))
        elif entry["state"]=="attempted":
            skipped.append(dict(id=entry["id"],state="attempted",
                                reason="attempted: cycle completed but the capability check did not pass"))
        elif entry["state"]!="open":
            skipped.append(dict(id=entry["id"],state=entry["state"],
                                reason=entry["state"]+": not open for selection"))
        elif entry["risk"]>threshold:
            skipped.append(dict(id=entry["id"],state="open",risk=entry["risk"],
                                reason=f"risk score {entry['risk']} exceeds acceptable threshold {threshold}"))
        else:
            ranked.append(entry)
    ranked.sort(key=lambda row:(-row["impact"],row["risk"],row["id"]))
    rows=[]
    for rank,entry in enumerate(ranked,1):
        row=dict(entry);row["rank"]=rank;row["why"]=_why_ranked(entry,rank,threshold)
        rows.append(row)
    return rows,skipped

def top_entry(queue,max_risk=None):
    rows,skipped=rank_entries(queue["entries"],max_risk=max_risk)
    return (rows[0] if rows else None),skipped,rows

def summarize_queue(queue,max_risk=None):
    threshold=MAX_ACCEPTABLE_RISK if max_risk is None else max_risk
    rows,skipped=rank_entries(queue["entries"],max_risk=threshold)
    top_three=rows[:3]
    return dict(format=SUMMARY_FORMAT,queue_file=QUEUE_NAME,risk_threshold=threshold,
                entries=[dict(entry) for entry in queue["entries"]],
                top_three=top_three,top_picks=top_three,next_picks=top_three,
                skipped=skipped,last_refusal=queue.get("last_refusal"),
                last_run=queue.get("last_run"))

def summarize(state,max_risk=None):
    queue=load_queue(state,seed_if_missing=True)
    return summarize_queue(queue,max_risk=max_risk)

def _clip(value,limit=400):
    text=value if isinstance(value,str) else str(value)
    return text if len(text)<=limit else text[:limit]+"...[clipped]"

def _valid_ledger_date(value):
    if type(value) is not str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True

def _budget_guardrail(state,a,now):
    path=state/"compute-budget.json"
    if not path.exists() and not path.is_symlink():return None
    if path.is_symlink() or not path.is_file():
        return "guardrail: compute budget ledger invalid"
    try:old=d.load(path)
    except (OSError,ValueError,TypeError):
        return "guardrail: compute budget ledger unreadable or malformed"
    if (type(old) is not dict or set(old)!={"date","reserved_seconds","last_start"}
        or not _valid_ledger_date(old.get("date"))
        or type(old.get("reserved_seconds")) is not int or not 0<=old["reserved_seconds"]<=18000
        or type(old.get("last_start")) is not int or old["last_start"]<0
        or old["date"]>supervisor.day(now)):
        return "guardrail: compute budget ledger malformed"
    if old["date"]!=supervisor.day(now):return None
    if now-old["last_start"]<60:return "guardrail: compute cooldown active"
    if old["reserved_seconds"]+a["session_seconds"]>a["daily_seconds"]:
        return "guardrail: daily compute budget exhausted"
    return None

def _guardrail_reason(state,config_path,key_path,local_runner=False,now=None):
    now=int(time.time() if now is None else now)
    try:a=supervisor.config(config_path)
    except (OSError,ValueError,TypeError):
        return "guardrail: supervisor configuration invalid or unreadable"
    if not a["enabled"]:return "guardrail: supervisor is disabled"
    try:
        source,resolved=d.safe_state(Path(a["repo"]),Path(a["state"]))
    except (OSError,ValueError,TypeError):
        return "guardrail: repository or state path invalid"
    if resolved!=state:
        return "guardrail: queue state does not match supervisor configuration state"
    if (state/"pause").exists():
        return "guardrail: pause marker present"
    try:
        if supervisor.usage(state)>supervisor.MAX_STATE:
            return "guardrail: storage budget exceeded"
    except (OSError,ValueError,stat.error):
        return "guardrail: supervisor state unreadable"
    try:strict=supervisor.policy_requires_signed(source,state)
    except (OSError,ValueError,TypeError):
        return "guardrail: signing policy unreadable"
    material=None
    if key_path is not None:
        material,key_error=supervisor.review_key_material(key_path)
        if key_error:return "guardrail: "+key_error
    if strict:
        if key_path is None:
            return "guardrail: "+supervisor.STRICT_KEY_REQUIRED
        if not (isinstance(material,dict)
                and material.get("algorithm")==patch.SIGNATURE_ALGORITHM_ED25519
                and material.get("kind")=="ed25519_private"
                and material.get("seed") is not None):
            reason=(supervisor.STRICT_SHARED_KEY_REFUSED
                    if isinstance(material,dict)
                    and material.get("algorithm")==patch.SIGNATURE_ALGORITHM_HMAC
                    else supervisor.STRICT_PRIVATE_KEY_REQUIRED)
            return "guardrail: "+reason
    base=state/"experimental-repo"
    if base.exists() or base.is_symlink():
        if base.is_symlink() or not base.is_dir():
            return "guardrail: invalid experimental repository"
        try:
            if patch.recovery_status(base).get("recovery_needed"):
                return "guardrail: recovery needed before starting cycle"
        except (OSError,ValueError,TypeError,subprocess.SubprocessError):
            return "guardrail: recovery status unavailable"
    if (state/"pending-promotion.json").exists():
        return "guardrail: pending promotion exists"
    return _budget_guardrail(state,a,now)

def _normalize_evidence_ref(value):
    if isinstance(value,dict):
        ref={}
        for key,item in value.items():
            if type(key) is not str or len(key)>64:continue
            if type(item) is bool or type(item) is int:
                ref[key]=item
            elif type(item) is str and item and len(item)<=256:
                ref[key]=item
        return ref or None
    if type(value) is str and value.strip():
        return {"reference":value.strip()[:512]}
    return None

def _verify_evidence_ref(state,value,key_path=None):
    ref=_normalize_evidence_ref(value)
    if not ref:return None
    status=ref.get("signature_status")
    if status not in (None,"","unavailable","pending","valid"):
        return ref
    if not (ref.get("signed") is True or ref.get("signature_algorithm") or ref.get("bundle_file")):
        return ref
    state=Path(state);path=None
    bundle_file=ref.get("bundle_file")
    if type(bundle_file) is str and bundle_file:
        name=Path(bundle_file).name
        if name==bundle_file.split("/")[-1] and name.endswith(".json"):
            candidate=state/"evidence"/name
            if candidate.is_file() and not candidate.is_symlink():path=candidate
    if path is None:
        ident=ref.get("record_id") or ref.get("session_id")
        if type(ident) is str and re.fullmatch(r"[0-9a-f]{32}",ident):
            candidate=state/"evidence"/(ident+".json")
            if candidate.is_file() and not candidate.is_symlink():path=candidate
    if path is None:
        ref["signature_status"]="pending";ref["verification"]="pending"
        ref["verification_reason"]="evidence bundle not available for verification"
        return _normalize_evidence_ref(ref)
    try:
        require_signed=bool(ref.get("signed")) or evidence.state_policy_requires_signed(state)
        result=evidence.verify_bundle(path,key_path=key_path,require_signed=require_signed)
    except Exception as exc:
        ref["signature_status"]="pending";ref["verification"]="pending"
        ref["verification_reason"]=_clip(exc,200)
        return _normalize_evidence_ref(ref)
    if isinstance(result,dict) and result.get("valid") is True:
        ref["signature_status"]=result.get("signature_status") or "valid"
        ref["chain_status"]=result.get("chain_status") or "valid"
        ref["chain_length"]=result.get("chain_length",0)
        ref["verification"]="verified"
        if result.get("keyed") is True:ref["keyed"]=True
        if result.get("unkeyed") is True:ref["unkeyed"]=True
        if not ref.get("signature_algorithm") and result.get("signature_algorithm"):
            ref["signature_algorithm"]=result["signature_algorithm"]
        if not ref.get("key_id") and result.get("key_id"):
            ref["key_id"]=result["key_id"]
        ref.pop("verification_reason",None)
    else:
        result=result if isinstance(result,dict) else {}
        sig=result.get("signature_status")
        error=result.get("error") or result.get("reason") or sig or "verification pending"
        if sig in ("mismatch","invalid","malformed","missing") or result.get("chain_status")=="broken":
            ref["signature_status"]=sig if sig in ("mismatch","invalid","malformed","missing") else "invalid"
            ref["verification"]="failed"
        else:
            ref["signature_status"]="pending";ref["verification"]="pending"
        ref["verification_reason"]=_clip(error,200)
    return _normalize_evidence_ref(ref)

def _capability_cwd(context,spec,state):
    where=spec.get("cwd","repo") if isinstance(spec,dict) else "repo"
    if where=="state":return str(state)
    if where=="candidate":
        candidate=Path(state)/"experimental-repo"
        if candidate.is_dir() and not candidate.is_symlink():return str(candidate)
        return str(Path(state)/"__missing_candidate_repository__")
    try:
        a=supervisor.config(context["config_path"])
        repo=Path(a["repo"])
        if repo.is_dir() and not repo.is_symlink():
            if where=="source" and (repo/"naroth").is_dir() and not (repo/"naroth").is_symlink():
                return str(repo/"naroth")
            return str(repo)
    except (OSError,ValueError,TypeError):pass
    return str(state)

def run_capability_check(entry,context,now=None):
    """Run the entry capability check command; exit 0 (or expect_exit) means passed."""
    now=int(time.time() if now is None else now)
    try:spec=_capability_spec(entry.get("capability_check"))
    except ValueError as exc:
        return dict(passed=False,status="invalid",exit_code=None,output=str(exc),
                    command=None,checked_at=now,timeout_seconds=DEFAULT_CAPABILITY_TIMEOUT)
    if spec is None:
        return dict(passed=False,status="missing",exit_code=None,
                    output="capability check not configured",command=None,
                    checked_at=now,timeout_seconds=DEFAULT_CAPABILITY_TIMEOUT)
    if isinstance(spec,dict):
        raw=spec["command"];timeout=spec["timeout"];expect=spec["expect_exit"]
    else:
        raw=spec;timeout=DEFAULT_CAPABILITY_TIMEOUT;expect=0
    argv=shlex.split(raw) if isinstance(raw,str) else list(raw)
    state=Path(context["state"])
    cwd=_capability_cwd(context,spec,state)
    env={"PATH":os.environ.get("PATH",os.defpath),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8",
         "PYTHONDONTWRITEBYTECODE":"1","HOME":str(state),
         "NAROTH_QUEUE_STATE":str(state),"NAROTH_QUEUE_ENTRY_ID":str(entry.get("id",""))}
    result=dict(passed=False,status="failed",exit_code=None,output="",command=argv,
                checked_at=now,timeout_seconds=timeout)
    proc=None
    try:
        proc=subprocess.Popen(argv,shell=False,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,cwd=cwd,env=env,text=True,
                              encoding="utf-8",errors="replace",start_new_session=True)
        try:
            stdout,_=proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except (ProcessLookupError,OSError):pass
            try:stdout,_=proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                try:proc.kill()
                except OSError:pass
                try:stdout,_=proc.communicate(timeout=5)
                except (subprocess.TimeoutExpired,OSError):stdout=""
            output=((stdout or "")+" capability check timed out after "+str(timeout)+" seconds").strip()
            result.update(status="timeout",output=_clip(output,MAX_CAPABILITY_OUTPUT))
        else:
            output=_clip(stdout or "",MAX_CAPABILITY_OUTPUT)
            passed=proc.returncode==expect
            if passed:
                try:parsed=json.loads((stdout or "").strip())
                except (ValueError,TypeError):parsed=None
                if isinstance(parsed,dict) and parsed.get("passed") is False:
                    passed=False
            result.update(passed=passed,exit_code=proc.returncode,output=output,
                          status="passed" if passed else "failed")
    except FileNotFoundError as exc:
        result.update(status="error",output=_clip("capability check command not found: "+str(exc),MAX_CAPABILITY_OUTPUT))
    except OSError as exc:
        result.update(status="error",output=_clip("capability check could not run: "+str(exc),MAX_CAPABILITY_OUTPUT))
    if not result["output"]:result["output"]=result["status"]
    return result

def _evidence_ref_from_state(state,last,status_record):
    ref={}
    if isinstance(last,dict):
        bundle=last.get("evidence_bundle")
        if isinstance(bundle,dict):
            for key in EVIDENCE_KEYS:
                if key in bundle and bundle.get(key) is not None:
                    ref[key]=bundle[key]
            if isinstance(bundle.get("file"),str) and bundle["file"]:
                ref["bundle_file"]="evidence/"+Path(bundle["file"]).name
        ident=last.get("id")
        if type(ident) is str and re.fullmatch(r"[0-9a-f]{32}",ident):
            ref.setdefault("session_id",ident);ref.setdefault("record_id",ident)
            if (state/"evidence"/(ident+".json")).is_file():
                ref.setdefault("bundle_file","evidence/"+ident+".json")
    if isinstance(status_record,dict):
        chain=status_record.get("evidence_chain")
        if isinstance(chain,dict):
            for key in EVIDENCE_KEYS:
                if chain.get(key) is not None and key not in ref:
                    ref[key]=chain[key]
        for key in ("signature_status","signature_algorithm","key_id","chain_length"):
            if status_record.get(key) is not None and key not in ref:
                ref[key]=status_record[key]
    return _normalize_evidence_ref(ref)

def _run_supervisor_cycle(entry,context):
    state=Path(context["state"])
    target=entry.get("target") if isinstance(entry,dict) else None
    discovery_target=target if isinstance(target,str) and target.startswith("discovery:") else None
    kwargs=dict(key_path=context.get("key_path"),local_runner=bool(context.get("local_runner")))
    if discovery_target is not None:kwargs["discovery_target"]=discovery_target
    rc=supervisor.run(Path(context["config_path"]),**kwargs)
    if rc==3:
        return dict(status="blocked",reason="guardrail: supervisor lock busy",
                    result={"return_code":3,"target":entry.get("target")},evidence_ref=None)
    status_record={}
    status_path=state/"supervisor-status.json"
    if status_path.is_file() and not status_path.is_symlink():
        try:status_record=d.load(status_path)
        except (OSError,ValueError,TypeError):status_record={}
    last={}
    last_path=state/"last.json"
    if last_path.is_file() and not last_path.is_symlink():
        try:last=d.load(last_path)
        except (OSError,ValueError,TypeError):last={}
    phase=status_record.get("phase") if isinstance(status_record,dict) else None
    evidence_ref=_evidence_ref_from_state(state,last,status_record)
    snapshot=dict(target=entry.get("target"),return_code=rc)
    if isinstance(status_record,dict):
        for key in ("phase","reason","exit_code","audit_passed","summary_historical",
                    "signature_status","signature_algorithm","key_id","isolation",
                    "isolation_notice","isolation_fallback_reason","last_verified_candidate"):
            if key in status_record:snapshot[key]=status_record[key]
    if isinstance(last,dict):
        for key in ("id","status","baseline","candidate_commit","finished_at",
                    "target","signature_algorithm","key_id"):
            if key in last and key not in snapshot:snapshot[key]=last[key]
        if isinstance(last.get("repair_refusal"),str):snapshot["repair_refusal"]=last["repair_refusal"]
        if last.get("status")=="planner_refused" and isinstance(last.get("reason"),str):
            snapshot["cycle_reason"]=last["reason"]
    if phase in ("completed","awaiting_review"):
        return dict(status="done",reason="supervisor phase "+str(phase),
                    result=snapshot,evidence_ref=evidence_ref)
    reason=(status_record.get("reason") if isinstance(status_record,dict) else None)
    if not isinstance(reason,str) or not reason:
        reason="supervisor phase "+str(phase) if phase else "supervisor returned "+str(rc)
    return dict(status="blocked",reason=reason,result=snapshot,evidence_ref=evidence_ref)

def _normalize_outcome(outcome,state):
    if not isinstance(outcome,dict):
        return "blocked","cycle returned invalid result",{"raw":_clip(outcome)},None
    explicit=outcome.get("queue_state")
    status=outcome.get("status")
    reason=outcome.get("reason") if isinstance(outcome.get("reason"),str) and outcome.get("reason").strip() else None
    evidence=outcome.get("evidence_ref")
    if evidence is None:evidence=outcome.get("evidence")
    if evidence is None and isinstance(outcome.get("report"),dict):
        evidence=outcome["report"].get("evidence_bundle")
    if evidence is None and isinstance(outcome.get("evidence_bundle"),dict):
        evidence=outcome["evidence_bundle"]
    raw_result=outcome.get("result")
    if isinstance(raw_result,dict):
        result=copy.deepcopy(raw_result)
    else:
        result={key:outcome[key] for key in ("status","phase","return_code","reason","target","session_id")
                if key in outcome and (type(outcome[key]) in (str,int,bool) or outcome[key] is None)}
    evidence_ref=_normalize_evidence_ref(evidence)
    if explicit=="blocked":
        done=False
    elif explicit in ("done","blocked"):
        done=explicit=="done"
    else:
        done=(status in SUCCESS_STATUSES or outcome.get("ok") is True)
    if not done:
        why=reason or (f"cycle reported {status}" if status not in (None,"blocked") else "cycle blocked")
        if status is not None:result.setdefault("status",status)
        return "blocked",why,result,evidence_ref
    if status is not None:result.setdefault("status",status)
    return "done",reason or "self-development cycle completed",result,evidence_ref

def append_run_log(state,entry_id,entry,outcome,evidence_ref,result_record,reason,at,capability_check_result=None):
    """Append one completed cycle record to the state run log."""
    state_dir=_state_dir(state,create=True)
    path=state_dir/RUN_LOG_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid work queue run log")
    timestamp=int(at)
    record=dict(format=RUN_LOG_FORMAT,at=timestamp,time=timestamp,entry_id=entry_id,
                title=entry.get("title") if isinstance(entry,dict) else None,
                target=entry.get("target") if isinstance(entry,dict) else None,
                entry=copy.deepcopy(entry),outcome=outcome,state=outcome,
                reason=reason,evidence_ref=copy.deepcopy(evidence_ref),
                capability_check_result=copy.deepcopy(capability_check_result),
                result=copy.deepcopy(result_record))
    line=(d.canonical(record)+"\n").encode("utf-8")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
    try:
        view=memoryview(line)
        while view:
            written=os.write(fd,view);view=view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)
    return record

def load_run_log(state):
    state_dir=_state_dir(state)
    path=state_dir/RUN_LOG_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid work queue run log")
    if not path.exists():return []
    records=[]
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():continue
        try:obj=json.loads(line)
        except (ValueError,UnicodeDecodeError) as exc:
            raise ValueError("malformed work queue run log") from exc
        if type(obj) is not dict or obj.get("format")!=RUN_LOG_FORMAT:
            raise ValueError("malformed work queue run log")
        records.append(obj)
    return records

def _heartbeat_alive(state_dir):
    try:heartbeat=load_service_heartbeat(state_dir)
    except (OSError,ValueError,TypeError):return False
    if not isinstance(heartbeat,dict) or heartbeat.get("alive") is not True:return False
    if heartbeat.get("status") not in ("starting","running","waiting"):return False
    pid=heartbeat.get("pid")
    if type(pid) is not int or isinstance(pid,bool) or pid<=0:return False
    try:os.kill(pid,0)
    except PermissionError:return True
    except OSError:return False
    return True

def _clean_temp_receipts(state_dir,now):
    """Remove stale regular .receipt-* temp files under state without following links."""
    cleaned=[]
    now=int(now)
    if not state_dir.exists() or state_dir.is_symlink():return cleaned
    for base,dirs,files in os.walk(state_dir,followlinks=False):
        base_path=Path(base)
        kept=[]
        for name in dirs:
            child=base_path/name
            if name in ("experimental-repo",".git") or child.is_symlink():continue
            kept.append(name)
        dirs[:]=kept
        for name in files:
            if not name.startswith(".receipt-"):continue
            path=base_path/name
            try:
                st=path.lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():continue
                if st.st_mtime>now or now-st.st_mtime<TEMP_RECEIPT_GRACE_SECONDS:continue
                path.unlink()
                cleaned.append(str(path.relative_to(state_dir)))
            except OSError:
                continue
    return sorted(cleaned)

def _recover_active_locked(state_dir,queue,now,run_rows=None):
    cleaned=_clean_temp_receipts(state_dir,now)
    if _heartbeat_alive(state_dir):
        recovery=dict(format=RECOVERY_FORMAT,at=now,recovered=0,finalized=0,reopened=0,
                      entries=[],cleaned_temp_receipts=cleaned)
        if cleaned:
            queue["updated_at"]=now;queue["last_recovery"]=recovery
            save_queue(state_dir,queue)
        return recovery
    rows=load_run_log(state_dir) if run_rows is None else run_rows
    entries=queue.get("entries") if isinstance(queue.get("entries"),list) else []
    changed=False
    entries_recovered=[]
    for item in entries:
        if not isinstance(item,dict) or item.get("state")!="active":continue
        changed=True
        entry_id=item.get("id")
        started=item.get("started_at")
        matching=None
        for row in rows:
            if not isinstance(row,dict) or row.get("entry_id")!=entry_id:continue
            at=row.get("at")
            if not isinstance(at,(int,float)):continue
            row_entry=row.get("entry")
            row_started=row_entry.get("started_at") if isinstance(row_entry,dict) else None
            if isinstance(started,(int,float)):
                if isinstance(row_started,(int,float)):
                    if row_started!=started:continue
                elif at<=started:continue
            matching=row
        if matching is not None:
            outcome=matching.get("outcome") if matching.get("outcome") in ("done","blocked","attempted") else "blocked"
            reason=matching.get("reason") or ("recovered from recorded run-log completion" if outcome!="blocked" else "recovered blocked run-log completion")
            item["state"]=outcome
            item["finished_at"]=matching.get("at") or now
            item["reason"]=reason
            if outcome=="blocked":item["blocked_reason"]=reason
            else:item.pop("blocked_reason",None)
            item["result"]=copy.deepcopy(matching.get("result") if isinstance(matching.get("result"),dict) else {})
            item["evidence_ref"]=copy.deepcopy(matching.get("evidence_ref"))
            cap=matching.get("capability_check_result")
            if isinstance(cap,dict):
                item["capability_check_result"]=copy.deepcopy(cap)
                item["capability_output"]=cap.get("output")
                item["capability_passed"]=bool(cap.get("passed"))
            item["recovered_at"]=now
            item["recovery_reason"]="recovered completed run-log row after interrupted active cycle"
            entries_recovered.append(dict(entry_id=entry_id,action="finalized_from_log",state=outcome,reason=reason))
            continue
        prior=item.get("prior_attempts") if isinstance(item.get("prior_attempts"),list) else []
        snapshot={key:copy.deepcopy(item[key]) for key in ("state","started_at","evidence_ref","result","reason") if key in item and item[key] not in (None,{},"")}
        snapshot["recovered_at"]=now
        prior.append(snapshot)
        item["prior_attempts"]=prior[-8:]
        item["state"]="open"
        item["reason"]="recovered stale active entry after interrupted active cycle"
        item["recovered_at"]=now
        item["recovery_reason"]="recovered stale active entry after interrupted active cycle"
        for key in ("blocked_reason","finished_at","last_refusal","capability_check_result","capability_output","capability_passed","result"):
            item.pop(key,None)
        entries_recovered.append(dict(entry_id=entry_id,action="reopened",state="open",reason=item["reason"]))
    recovery=dict(format=RECOVERY_FORMAT,at=now,recovered=len(entries_recovered),
                  finalized=sum(1 for x in entries_recovered if x["action"]=="finalized_from_log"),
                  reopened=sum(1 for x in entries_recovered if x["action"]=="reopened"),
                  entries=entries_recovered,cleaned_temp_receipts=cleaned)
    if changed or cleaned:
        queue["updated_at"]=now
        queue["last_recovery"]=recovery
        save_queue(state_dir,queue)
    return recovery

def recover_stale_active(state,now=None):
    """Recover active entries left by a dead service/runner and clean temp receipts."""
    now=int(time.time() if now is None else now)
    state_dir=_state_dir(state,create=True)
    lock_path=state_dir/QUEUE_LOCK_NAME
    if lock_path.is_symlink():raise ValueError("invalid work queue lock path")
    with lock_path.open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX)
        except OSError as exc:raise ValueError("work queue lock failed") from exc
        path=state_dir/QUEUE_NAME
        if path.is_symlink():raise ValueError("work queue file is a symlink")
        if not path.exists():
            cleaned=_clean_temp_receipts(state_dir,now)
            return dict(format=RECOVERY_FORMAT,at=now,recovered=0,finalized=0,reopened=0,entries=[],cleaned_temp_receipts=cleaned)
        queue=load_queue(state_dir)
        return _recover_active_locked(state_dir,queue,now)

def empty_queue(now=None):
    return dict(format=QUEUE_FORMAT,entries=[],updated_at=int(time.time() if now is None else now),discovery_seen=[])

def discover_queue(state,config_path,local_runner=False,include_probes=True,
                   include_tests=False,test_modules=None,limit=DEFAULT_DISCOVERY_LIMIT,now=None):
    """Scan the configured repository and append new evidenced queue candidates."""
    if type(limit) is not int or isinstance(limit,bool) or not 1<=limit<=MAX_DISCOVERY_LIMIT:
        raise ValueError("invalid discovery limit")
    now=int(time.time() if now is None else now)
    a=supervisor.config(Path(config_path))
    repo=Path(a["repo"])
    if repo.is_symlink() or not repo.is_dir():raise ValueError("discovery repository invalid")
    state_dir=_state_dir(state,create=True)
    lock_path=state_dir/QUEUE_LOCK_NAME
    if lock_path.is_symlink():raise ValueError("invalid work queue lock path")
    with lock_path.open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX)
        except OSError as exc:raise ValueError("work queue discovery lock failed") from exc
        path=state_dir/QUEUE_NAME
        if path.is_symlink():raise ValueError("work queue file is a symlink")
        if path.exists():
            queue=load_queue(state_dir)
        else:
            queue=empty_queue(now)
        entries=queue["entries"]
        seen=set()
        for item in entries:
            meta=item.get("discovery") if isinstance(item.get("discovery"),dict) else {}
            fp=meta.get("fingerprint") or item.get("fingerprint")
            if isinstance(fp,str) and fp:seen.add(fp)
        for fp in queue.get("discovery_seen",[]):
            if isinstance(fp,str):seen.add(fp)
        findings=finder.discover(repo,include_probes=include_probes,local_runner=local_runner,
                                 include_tests=include_tests,test_modules=test_modules,
                                 limit=max(limit,MAX_DISCOVERY_LIMIT),now=now)
        source_scan=finder.scan_source_tree(repo)[1]
        test_scan=finder.scan_test_tree(repo)[1]
        added=[];duplicates=0;skipped_unverified=0;capacity=MAX_ENTRIES-len(entries)
        for finding in findings:
            fp=finding["fingerprint"]
            if fp in seen:
                duplicates+=1;continue
            if finding.get("capability_before",{}).get("passed") is not False:
                skipped_unverified+=1;continue
            if len(added)>=limit or len(added)>=capacity:break
            item=_normalize_entry(finder.entry_for(finding))
            entries.append(item);added.append(item);seen.add(fp)
        queue["entries"]=entries
        queue["discovery_seen"]=sorted(seen)
        queue["updated_at"]=now
        counts={}
        for finding in findings:
            counts[finding["signal"]]=counts.get(finding["signal"],0)+1
        summary=dict(format=DISCOVERY_FORMAT,status="discovered" if added else "no_new_candidates",
                     repo=str(repo),scanned_at=now,findings=len(findings),signals=counts,
                     added=len(added),added_ids=[item["id"] for item in added],
                     duplicates_skipped=duplicates,unverified_skipped=skipped_unverified,
                     queue_entries=len(entries),
                     source_scan=source_scan,test_scan=test_scan,
                     evidence=[finding["evidence"] for finding in findings[:8]],
                     capability_before_failed=sum(
                         1 for finding in findings
                         if finding.get("capability_before",{}).get("passed") is False))
        queue["last_discovery"]=summary
        save_queue(state_dir,queue)
    return summary

def run_next(state,config_path,key_path=None,local_runner=False,runner=None,now=None,max_risk=None):
    state_dir=_state_dir(state,create=True)
    now=int(time.time() if now is None else now)
    lock_path=state_dir/QUEUE_LOCK_NAME
    if lock_path.is_symlink():
        return dict(format=RESULT_FORMAT,status="refused",
                    reason="guardrail: work queue lock path is a symlink",entry_id=None)
    with lock_path.open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return dict(format=RESULT_FORMAT,status="refused",
                        reason="guardrail: work queue lock busy",entry_id=None)
        queue=load_queue(state_dir,seed_if_missing=True)
        recovery=_recover_active_locked(state_dir,queue,now)
        rows,skipped=rank_entries(queue["entries"],max_risk=max_risk)
        if not rows:
            detail="; ".join(item["id"]+": "+item["reason"] for item in skipped)
            reason="no eligible open work queue entry"+("; "+detail if detail else "")
            return dict(format=RESULT_FORMAT,status="no_work",reason=reason,
                        entry_id=None,skipped=skipped,recovery=recovery)
        candidate=rows[0];entry_id=candidate["id"]
        refusal=_guardrail_reason(state_dir,Path(config_path),key_path,local_runner,now)
        if refusal:
            record=dict(at=now,entry_id=entry_id,reason=refusal)
            queue["last_refusal"]=record;queue["updated_at"]=now
            selected=None
            for item in queue["entries"]:
                if item["id"]==entry_id:
                    item["last_refusal"]=record;selected=item;break
            save_queue(state_dir,queue)
            return dict(format=RESULT_FORMAT,status="refused",reason=refusal,entry_id=entry_id,
                        entry=copy.deepcopy(selected),skipped=skipped)
        selected=None
        for item in queue["entries"]:
            if item["id"]==entry_id:
                item["state"]="active";item["started_at"]=now
                item.pop("last_refusal",None);item.pop("blocked_reason",None)
                for key in ("capability_check_result","capability_output","capability_passed"):
                    item.pop(key,None)
                selected=item;break
        queue["updated_at"]=now
        save_queue(state_dir,queue)
        context=dict(state=str(state_dir),config_path=str(config_path),
                     key_path=str(key_path) if key_path is not None else None,
                     local_runner=bool(local_runner),queue_file=QUEUE_NAME)
        cycle_runner=runner or _run_supervisor_cycle
        error=None;outcome=None;capability_result=None
        try:outcome=cycle_runner(copy.deepcopy(selected),dict(context))
        except Exception as exc:
            error=exc
        if error is not None:
            final_state="blocked";reason="cycle failed: "+_clip(error)
            result_record={};evidence_ref=None
        else:
            final_state,reason,result_record,evidence_ref=_normalize_outcome(outcome,state_dir)
            evidence_ref=_verify_evidence_ref(state_dir,evidence_ref,key_path=key_path)
            if final_state=="done" and isinstance(evidence_ref,dict):
                sig=evidence_ref.get("signature_status")
                bad_evidence=(evidence_ref.get("verification")=="failed"
                              or sig in ("invalid","mismatch","malformed","missing")
                              or evidence_ref.get("chain_status")=="broken")
                if bad_evidence:
                    final_state="blocked"
                    why=evidence_ref.get("verification_reason") or sig or "verification failed"
                    reason="evidence verification failed: "+_clip(str(why),200)
            if final_state=="done":
                cycle_status=result_record.get("status")
                cycle_no_change=cycle_status in NO_CHANGE_STATUSES
                capability_result=run_capability_check(selected,dict(context),now=now)
                check_passed=bool(capability_result.get("passed"))
                detail=_clip(capability_result.get("output") or capability_result.get("status") or "no output",200)
                if check_passed:
                    final_state="done";reason="capability check passed"
                elif cycle_status in ("planner_refused","no_candidate","rejected") and selected.get("discovery"):
                    final_state="blocked"
                    why=(result_record.get("cycle_reason") or result_record.get("repair_refusal")
                         or (result_record.get("reason") if cycle_status=="planner_refused" else None)
                         or "no real repair plan produced")
                    reason="repair planner refused: "+_clip(str(why),300)
                else:
                    final_state="attempted"
                    if cycle_no_change:
                        reason="cycle returned "+str(cycle_status)+"; capability check failed: "+detail
                    else:
                        reason="capability check failed: "+detail
        for item in queue["entries"]:
            if item["id"]==entry_id:
                item["state"]=final_state;item["finished_at"]=now;item["reason"]=reason
                if final_state=="blocked":item["blocked_reason"]=reason
                else:item.pop("blocked_reason",None)
                item["result"]=result_record;item["evidence_ref"]=evidence_ref
                if capability_result is not None:
                    item["capability_check_result"]=capability_result
                    item["capability_output"]=capability_result["output"]
                    item["capability_passed"]=bool(capability_result["passed"])
                selected=item;break
        run_record=dict(at=now,entry_id=entry_id,state=final_state,reason=reason,
                        result=result_record,evidence_ref=evidence_ref,
                        capability_check_result=capability_result)
        queue["last_run"]=run_record;queue["updated_at"]=now
        save_queue(state_dir,queue)
        log_record=append_run_log(state_dir,entry_id,selected,final_state,evidence_ref,
                                  result_record,reason,now,capability_check_result=capability_result)
        return dict(format=RESULT_FORMAT,status=final_state,entry_id=entry_id,
                    entry=copy.deepcopy(selected),reason=reason,result=result_record,
                    evidence_ref=evidence_ref,capability_check_result=capability_result,
                    skipped=skipped,log_file=RUN_LOG_NAME,log_entry=log_record,recovery=recovery)

def reopen_entry(state,entry_id,reason=None,now=None,review_key=None):
    """Move an entry back to open and keep its prior evidence as a prior attempt."""
    state_dir=_state_dir(state,create=True)
    now=int(time.time() if now is None else now)
    if type(entry_id) is not str or not ID_RE.fullmatch(entry_id):
        raise ValueError("invalid work queue entry id")
    reopen_reason=reason.strip() if isinstance(reason,str) and reason.strip() else "reopened by owner"
    lock_path=state_dir/QUEUE_LOCK_NAME
    if lock_path.is_symlink():raise ValueError("work queue lock path is a symlink")
    with lock_path.open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        queue=load_queue(state_dir,seed_if_missing=False)
        target=None
        for item in queue["entries"]:
            if item["id"]==entry_id:target=item;break
        if target is None:raise ValueError("work queue entry not found: "+entry_id)
        if target.get("evidence_ref"):
            target["evidence_ref"]=_verify_evidence_ref(state_dir,target.get("evidence_ref"),key_path=review_key)
        snapshot={}
        for key in ("state","evidence_ref","result","reason","finished_at",
                    "capability_check_result","capability_output","capability_passed"):
            if key in target and target[key] not in (None,{},[]):
                snapshot[key]=copy.deepcopy(target[key])
        attempts=target.get("prior_attempts")
        if not isinstance(attempts,list):attempts=[]
        if snapshot and snapshot.get("state")!="open":
            snapshot["reopened_at"]=now
            duplicate=(attempts and attempts[-1].get("evidence_ref")==snapshot.get("evidence_ref")
                       and attempts[-1].get("reason")==snapshot.get("reason"))
            if not duplicate:attempts.append(snapshot)
        if attempts:target["prior_attempts"]=attempts
        target["state"]="open";target["reopened_at"]=now;target["reopen_reason"]=reopen_reason
        target["reason"]=reopen_reason
        target.pop("blocked_reason",None);target.pop("finished_at",None);target.pop("last_refusal",None)
        for key in ("capability_check_result","capability_output","capability_passed","result"):
            target.pop(key,None)
        queue["updated_at"]=now
        queue["last_reopen"]=dict(at=now,entry_id=entry_id,reason=reopen_reason)
        normalized=save_queue(state_dir,queue)
        updated=next(item for item in normalized["entries"] if item["id"]==entry_id)
        return dict(format=REOPEN_FORMAT,entry_id=entry_id,state=updated["state"],
                    reason=reopen_reason,entry=copy.deepcopy(updated),
                    prior_attempts=copy.deepcopy(updated.get("prior_attempts",[])))

def _cooldown_wait_seconds(state_dir,now):
    path=state_dir/"compute-budget.json"
    try:
        old=d.load(path)
        if (isinstance(old,dict) and old.get("date")==supervisor.day(now)
            and type(old.get("last_start")) is int):
            return max(1,61-(now-old["last_start"]))
    except (OSError,ValueError,TypeError):pass
    return 60

def _budget_ledger_problem(state,a,now):
    path=Path(state)/"compute-budget.json"
    if not path.exists() and not path.is_symlink():return None
    if path.is_symlink() or not path.is_file():
        return "compute budget ledger invalid"
    try:old=d.load(path)
    except (OSError,ValueError,TypeError):
        return "compute budget ledger unreadable or malformed"
    if (type(old) is not dict or set(old)!={"date","reserved_seconds","last_start"}
        or not _valid_ledger_date(old.get("date"))
        or type(old.get("reserved_seconds")) is not int or not 0<=old["reserved_seconds"]<=18000
        or type(old.get("last_start")) is not int or old["last_start"]<0
        or old["date"]>supervisor.day(now)):
        return "compute budget ledger malformed"
    return None

def service_self_check(state,config_path,key_path=None,local_runner=False,now=None,
                       allow_missing_queue=False):
    """Check config, key, state, queue file and budget without changing state."""
    now=int(time.time() if now is None else now)
    state_path=Path(state)
    checks={"config":dict(ok=False,reason=None),"key":dict(ok=False,reason=None),
            "state":dict(ok=False,reason=None),"queue":dict(ok=False,reason=None),
            "budget":dict(ok=False,reason=None)}
    a=None;source=None;resolved_state=None;config_error=None
    try:a=supervisor.config(config_path)
    except (OSError,ValueError,TypeError):
        config_error="supervisor configuration invalid or unreadable"
    else:
        if a["enabled"] is not True:config_error="supervisor is disabled"
        else:checks["config"].update(ok=True,reason="ok")
    if config_error:checks["config"].update(ok=False,reason=config_error)
    if a is not None:
        try:
            repo_path=Path(a["repo"]);config_state=Path(a["state"])
            if repo_path.is_symlink() or not repo_path.is_dir():
                raise ValueError("repository or state path invalid")
            source=repo_path.resolve(strict=True)
            if config_state.is_symlink():
                raise ValueError("symlink experiment state")
            if not config_state.exists():
                raise ValueError("work queue state directory missing")
            if not config_state.is_dir():
                raise ValueError("invalid state directory")
            resolved_state=config_state.resolve(strict=True)
            if (resolved_state==source or resolved_state.is_relative_to(source)
                or source.is_relative_to(resolved_state)):
                raise ValueError("repository or state path invalid")
        except (OSError,ValueError,TypeError) as exc:
            source=None;resolved_state=None
            checks["state"].update(ok=False,reason=str(exc) or "repository or state path invalid")
    strict=False
    if source is not None and resolved_state is not None:
        try:strict=bool(supervisor.policy_requires_signed(source,resolved_state))
        except (OSError,ValueError,TypeError):
            checks["key"].update(ok=False,reason="signing policy unreadable")
            key_policy_error=True
        else:key_policy_error=False
    else:key_policy_error=False
    if not checks["key"]["reason"]:
        if key_path is not None:
            material,key_error=supervisor.review_key_material(key_path)
            if key_error:checks["key"].update(ok=False,reason=key_error)
            elif strict and not (isinstance(material,dict)
                                 and material.get("algorithm")==patch.SIGNATURE_ALGORITHM_ED25519
                                 and material.get("kind")=="ed25519_private"
                                 and material.get("seed") is not None):
                reason=(supervisor.STRICT_SHARED_KEY_REFUSED if isinstance(material,dict)
                        and material.get("algorithm")==patch.SIGNATURE_ALGORITHM_HMAC
                        else supervisor.STRICT_PRIVATE_KEY_REQUIRED)
                checks["key"].update(ok=False,reason=reason)
            else:checks["key"].update(ok=True,reason="ok")
        elif strict:
            checks["key"].update(ok=False,reason=supervisor.STRICT_KEY_REQUIRED)
        else:checks["key"].update(ok=True,reason="ok")
    if not checks["state"]["reason"]:
        try:state_dir=_state_dir(state_path)
        except (OSError,ValueError,TypeError) as exc:
            state_dir=None
            checks["state"].update(ok=False,reason=str(exc) or "invalid work queue state directory")
        else:
            if resolved_state is not None and state_dir!=resolved_state:
                checks["state"].update(ok=False,reason="queue state does not match supervisor configuration state")
            elif not os.access(state_dir,os.W_OK|os.X_OK):
                checks["state"].update(ok=False,reason="state directory not writable")
            else:
                try:
                    if supervisor.usage(state_dir)>supervisor.MAX_STATE:
                        checks["state"].update(ok=False,reason="storage budget exceeded")
                    else:
                        load_run_log(state_dir)
                        checks["state"].update(ok=True,reason="ok")
                except (OSError,ValueError,stat.error) as exc:
                    checks["state"].update(ok=False,reason=_clip(exc,200))
    try:
        queue=load_queue(state_path,seed_if_missing=False)
    except (OSError,ValueError,TypeError) as exc:
        missing=False
        try:
            path=queue_path(state_path)
            missing=allow_missing_queue and not path.exists() and not path.is_symlink()
        except (OSError,ValueError,TypeError):
            missing=False
        if missing:
            checks["queue"].update(ok=True,reason="queue will be discovered",entries=0)
        else:
            checks["queue"].update(ok=False,reason=str(exc) or "work queue invalid")
    else:
        checks["queue"].update(ok=True,reason="ok",entries=len(queue["entries"]))
    budget_state=resolved_state if resolved_state is not None else (state_path.resolve() if state_path.is_dir() else None)
    if a is None:
        checks["budget"].update(ok=False,reason="supervisor configuration unavailable")
    elif budget_state is None:
        checks["budget"].update(ok=False,reason="state unavailable")
    else:
        problem=_budget_ledger_problem(budget_state,a,now)
        if problem:checks["budget"].update(ok=False,reason=problem)
        else:checks["budget"].update(ok=True,reason="ok")
    first=None
    for name in ("config","key","state","queue","budget"):
        if not checks[name]["ok"]:
            first=name;break
    ok=first is None
    reason="ok" if ok else first+": "+str(checks[first]["reason"])
    detail="all service checks passed" if ok else reason
    return dict(format=SERVICE_SELF_CHECK_FORMAT,ok=ok,status="ok" if ok else "refused",
                code="ok" if ok else "service_self_check_failed",check=first,
                reason=reason,detail=detail,checks=checks,checked_at=now)

def write_service_heartbeat(state,heartbeat):
    state_dir=_state_dir(state,create=True)
    path=state_dir/SERVICE_HEARTBEAT_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid service heartbeat file")
    record=copy.deepcopy(heartbeat)
    d.atomic(path,record)
    return record

def load_service_heartbeat(state):
    state_dir=_state_dir(state)
    path=state_dir/SERVICE_HEARTBEAT_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid service heartbeat file")
    if not path.exists():return None
    try:record=d.load(path)
    except (OSError,ValueError,TypeError) as exc:
        raise ValueError("service heartbeat unreadable or malformed") from exc
    if type(record) is not dict or record.get("format")!=SERVICE_HEARTBEAT_FORMAT:
        raise ValueError("invalid service heartbeat format")
    return record

read_service_heartbeat=load_service_heartbeat

def _service_stop_state(path):
    path=Path(path)
    if not path.exists() and not path.is_symlink():return None
    if path.is_dir():return "stop file path is a directory"
    text=""
    try:
        if path.is_file() and not path.is_symlink():
            raw=path.read_text(encoding="utf-8",errors="replace").strip()
            if raw:text=raw[:200]
    except OSError:pass
    return text or "stop file present"

def _daily_run_count(state,now):
    today=supervisor.day(int(now))
    count=0
    for record in load_run_log(state):
        at=record.get("at")
        if type(at) is int and supervisor.day(at)==today:count+=1
    return count

def _service_cooldown_wait_seconds(state_dir,now,cooldown_seconds):
    path=Path(state_dir)/"compute-budget.json"
    try:
        old=d.load(path)
        if (isinstance(old,dict) and old.get("date")==supervisor.day(now)
            and type(old.get("last_start")) is int and old["last_start"]>0):
            return float(max(0,61-(now-old["last_start"])))
    except (OSError,ValueError,TypeError):pass
    return float(cooldown_seconds)

def run_service(state,config_path,key_path=None,local_runner=False,runner=None,
                max_runs=DEFAULT_SERVICE_MAX_RUNS,daily_limit=DEFAULT_SERVICE_DAILY_LIMIT,
                stop_file=None,now=None,clock=None,sleep=None,max_risk=None,
                cooldown_seconds=DEFAULT_SERVICE_COOLDOWN,refusal_wait=DEFAULT_SERVICE_REFUSAL_WAIT,
                discover=False,discover_limit=DEFAULT_DISCOVERY_LIMIT,
                discover_tests=False,discover_test_modules=None):
    """Run the work queue continuously until stop file, limits or no eligible work."""
    if type(max_runs) is not int or isinstance(max_runs,bool) or not 1<=max_runs<=MAX_SERVICE_MAX_RUNS:
        raise ValueError("invalid service maximum runs")
    if type(daily_limit) is not int or isinstance(daily_limit,bool) or not 1<=daily_limit<=MAX_SERVICE_DAILY_LIMIT:
        raise ValueError("invalid service daily limit")
    if (isinstance(cooldown_seconds,bool) or not isinstance(cooldown_seconds,(int,float))
        or not 0<=cooldown_seconds<=MAX_SERVICE_WAIT):
        raise ValueError("invalid service cooldown seconds")
    if (isinstance(refusal_wait,bool) or not isinstance(refusal_wait,(int,float))
        or not 0<=refusal_wait<=MAX_SERVICE_WAIT):
        raise ValueError("invalid service refusal wait")
    if clock is None:clock=time.monotonic
    if not callable(clock):raise ValueError("invalid service clock")
    if sleep is None:sleep=time.sleep
    if not callable(sleep):raise ValueError("invalid service sleep function")
    state_path=Path(state)
    check_now=int(time.time() if now is None else now)
    check=service_self_check(state_path,config_path,key_path=key_path,local_runner=local_runner,
                             now=check_now,allow_missing_queue=bool(discover))
    if not check["ok"]:
        return dict(format=SERVICE_FORMAT,status="refused",code=check["code"],check=check["check"],
                    reason=check["reason"],detail=check["detail"],stop_reason="self_check_failed",
                    exit_reason="self_check_failed",stopped_reason="self_check_failed",
                    entries_run=0,runs_this_start=0,self_check=check,
                    heartbeat_file=SERVICE_HEARTBEAT_NAME)
    state_dir=_state_dir(state_path)
    discovery_summary=None
    if discover:
        try:
            discovery_summary=discover_queue(state_dir,config_path,local_runner=local_runner,
                                             include_probes=True,include_tests=discover_tests,
                                             test_modules=discover_test_modules,limit=discover_limit,now=check_now)
        except (OSError,ValueError,TypeError) as exc:
            reason="discovery failed: "+_clip(exc,200)
            return dict(format=SERVICE_FORMAT,status="refused",code="discovery_failed",
                        check="discovery",reason=reason,detail=reason,
                        stop_reason="discovery_failed",exit_reason="discovery_failed",
                        stopped_reason="discovery_failed",entries_run=0,runs_this_start=0,
                        self_check=check,discovery=None,
                        heartbeat_file=SERVICE_HEARTBEAT_NAME)
    try:
        recovery_summary=recover_stale_active(state_dir,now=check_now)
    except (OSError,ValueError,TypeError) as exc:
        reason="active cycle recovery failed: "+_clip(exc,200)
        return dict(format=SERVICE_FORMAT,status="refused",code="recovery_failed",
                    check="recovery",reason=reason,detail=reason,
                    stop_reason="recovery_failed",exit_reason="recovery_failed",
                    stopped_reason="recovery_failed",entries_run=0,runs_this_start=0,
                    self_check=check,discovery=discovery_summary,
                    heartbeat_file=SERVICE_HEARTBEAT_NAME)
    stop_path=Path(stop_file) if stop_file is not None else state_dir/SERVICE_STOP_NAME
    fixed_now=int(now) if now is not None else None
    wall_offset=0
    def wall_now():
        base=fixed_now if fixed_now is not None else int(time.time())
        return base+wall_offset
    started_wall=wall_now();started_mono=clock()
    previous=None
    try:previous=load_service_heartbeat(state_dir)
    except (OSError,ValueError,TypeError):previous=None
    run_log=load_run_log(state_dir)
    last_log=run_log[-1] if run_log else None
    if last_log is not None:
        last_entry_id=last_log.get("entry_id");last_outcome=last_log.get("outcome")
        last_reason=last_log.get("reason");last_work_at=last_log.get("at")
        last_outcome_at=last_log.get("at")
    elif previous is not None:
        last_entry_id=previous.get("last_entry_id");last_outcome=previous.get("last_outcome")
        last_reason=previous.get("last_reason");last_work_at=previous.get("last_work_at")
        last_outcome_at=previous.get("last_outcome_at")
    else:
        last_entry_id=None;last_outcome=None;last_reason=None
        last_work_at=None;last_outcome_at=None
    def lookup_next(queue_obj):
        rows,_=rank_entries(queue_obj["entries"],max_risk=max_risk)
        return rows[0]["id"] if rows else None
    initial_queue=load_queue(state_dir)
    next_entry_id=lookup_next(initial_queue)
    runs_today=_daily_run_count(state_dir,started_wall)
    runs_this_start=0;done_count=0;attempted_count=0;blocked_count=0
    refusals_total=0;refusal_waits=0;cooldown_waits=0
    wait_seconds_waited=0.0;refusals=[];results=[];heartbeat_write_error=None
    def resume_point():
        try:queue_obj=load_queue(state_dir)
        except (OSError,ValueError,TypeError):
            return dict(entry_id=None,resume_entry_id=None,previous_entry_id=last_entry_id,
                        last_work_at=last_work_at,last_outcome=last_outcome,
                        queue_file=QUEUE_NAME)
        current_next=lookup_next(queue_obj)
        return dict(entry_id=current_next,resume_entry_id=current_next,
                    previous_entry_id=last_entry_id,last_work_at=last_work_at,
                    last_outcome=last_outcome,queue_file=QUEUE_NAME,
                    queue_updated_at=queue_obj.get("updated_at"),
                    done_entries=[item["id"] for item in queue_obj["entries"] if item["state"]=="done"],
                    open_entries=[item["id"] for item in queue_obj["entries"] if item["state"]=="open"])
    heartbeat=dict(format=SERVICE_HEARTBEAT_FORMAT,alive=True,status="starting",pid=os.getpid(),
                   started_at=started_wall,stopped_at=None,finished_at=None,
                   stop_reason=None,exit_reason=None,stopped_reason=None,stop_detail=None,
                   current_entry=next_entry_id,last_entry_id=last_entry_id,
                   last_outcome=last_outcome,last_reason=last_reason,
                   last_work_at=last_work_at,last_outcome_at=last_outcome_at,
                   last_refusal=None,next_planned_run=started_wall,
                   max_runs=max_runs,daily_limit=daily_limit,
                   runs_this_start=0,entries_run=0,runs_today=runs_today,
                   daily_date=supervisor.day(started_wall),refusals_total=0,
                   refusal_waits=0,cooldown_waits=0,wait_seconds_waited=0.0,
                   stop_file=str(stop_path),heartbeat_file=SERVICE_HEARTBEAT_NAME,
                   resume_entry_id=next_entry_id,resume_point=resume_point(),
                   resumed_from_entry_id=previous.get("last_entry_id") if isinstance(previous,dict) else None,
                   previous_session_stop_reason=previous.get("stop_reason") if isinstance(previous,dict) else None,
                   last_recovery=recovery_summary)
    def publish(**updates):
        nonlocal heartbeat_write_error
        if updates:heartbeat.update(updates)
        current=wall_now()
        heartbeat["time"]=current;heartbeat["updated_at"]=current;heartbeat["heartbeat_at"]=current
        heartbeat["daily_date"]=supervisor.day(current)
        heartbeat["current_entry_id"]=heartbeat.get("current_entry")
        heartbeat["entry_id"]=heartbeat.get("current_entry")
        planned=heartbeat.get("next_planned_run")
        heartbeat["next_run_at"]=planned;heartbeat["next_planned_run_at"]=planned
        point=heartbeat.get("resume_point")
        if isinstance(point,dict):heartbeat["resume_entry_id"]=point.get("entry_id")
        try:write_service_heartbeat(state_dir,heartbeat)
        except (OSError,ValueError,TypeError) as exc:heartbeat_write_error=_clip(exc,200)
        return heartbeat
    def do_wait(seconds):
        nonlocal wall_offset,wait_seconds_waited
        remaining=max(0.0,float(seconds))
        if remaining<=0:
            return bool(_service_stop_state(stop_path))
        waited=0.0
        if sleep is time.sleep:
            while remaining>0:
                if _service_stop_state(stop_path):return True
                chunk=1.0 if remaining>1.0 else remaining
                sleep(chunk);waited+=chunk;remaining-=chunk
                wait_seconds_waited+=chunk
                if _service_stop_state(stop_path):return True
                publish()
            return False
        if _service_stop_state(stop_path):return True
        sleep(remaining);waited=remaining;wait_seconds_waited+=waited
        wall_offset+=int(remaining)+1
        return bool(_service_stop_state(stop_path))
    stop_reason=None;stop_detail=None
    publish(status="running",current_entry=next_entry_id,next_planned_run=started_wall,
            last_outcome=last_outcome,last_reason=last_reason,last_work_at=last_work_at,
            resume_point=resume_point())
    while True:
        stop_text=_service_stop_state(stop_path)
        if stop_text is not None:
            stop_reason="stop_file";stop_detail="stop file: "+str(stop_path)+": "+stop_text
            break
        queue_obj=load_queue(state_dir)
        next_entry_id=lookup_next(queue_obj)
        if next_entry_id is None:
            stop_reason="no_acceptable_entry";stop_detail="no eligible open work queue entry"
            break
        if runs_this_start>=max_runs:
            stop_reason="run_limit";stop_detail=f"maximum runs reached ({max_runs})"
            break
        current_today=_daily_run_count(state_dir,wall_now());runs_today=current_today
        if current_today>=daily_limit:
            stop_reason="daily_limit";stop_detail=f"daily entry limit reached ({daily_limit})"
            break
        publish(status="running",current_entry=next_entry_id,next_planned_run=wall_now(),
                runs_today=current_today,resume_point=resume_point())
        result=run_next(state_dir,config_path,key_path=key_path,local_runner=local_runner,
                        runner=runner,now=wall_now(),max_risk=max_risk)
        status=result.get("status")
        if status=="no_work":
            stop_reason="no_acceptable_entry";stop_detail=result.get("reason") or "no eligible open work queue entry"
            break
        if status=="refused":
            reason=result.get("reason") or "guardrail refused"
            entry_id=result.get("entry_id") or next_entry_id
            is_cooldown=reason=="guardrail: compute cooldown active"
            wait_seconds=(float(_cooldown_wait_seconds(state_dir,wall_now())) if is_cooldown
                          else float(refusal_wait))
            wait_seconds=max(0.0,wait_seconds)
            wait_int=int(wait_seconds)+(1 if wait_seconds>int(wait_seconds) else 0)
            next_at=wall_now()+wait_int
            refusal_record=dict(at=wall_now(),entry_id=entry_id,reason=reason,
                                wait_seconds=round(wait_seconds,3),next_run_at=next_at)
            refusals_total+=1
            if is_cooldown:cooldown_waits+=1
            else:refusal_waits+=1
            refusals.append(refusal_record)
            last_outcome="guardrail_refusal";last_reason=reason;last_outcome_at=wall_now()
            publish(status="waiting",current_entry=entry_id,last_outcome=last_outcome,
                    last_reason=last_reason,last_outcome_at=last_outcome_at,
                    last_refusal=refusal_record,next_planned_run=next_at,
                    refusals_total=refusals_total,refusal_waits=refusal_waits,
                    cooldown_waits=cooldown_waits,resume_point=resume_point())
            if do_wait(wait_seconds):
                stop_text=_service_stop_state(stop_path)
                stop_reason="stop_file";stop_detail="stop file: "+str(stop_path)+": "+str(stop_text)
                break
            continue
        results.append(result)
        runs_this_start+=1
        if status=="done":done_count+=1
        elif status=="attempted":attempted_count+=1
        elif status=="blocked":blocked_count+=1
        last_entry_id=result.get("entry_id") or next_entry_id
        last_outcome=status;last_reason=result.get("reason");last_work_at=wall_now()
        last_outcome_at=last_work_at
        runs_today=_daily_run_count(state_dir,wall_now())
        next_queue=load_queue(state_dir);next_entry_id=lookup_next(next_queue)
        point=resume_point()
        publish(status="running",current_entry=next_entry_id,last_entry_id=last_entry_id,
                last_outcome=last_outcome,last_reason=last_reason,last_work_at=last_work_at,
                last_outcome_at=last_outcome_at,runs_this_start=runs_this_start,
                entries_run=runs_this_start,runs_today=runs_today,resume_point=point)
        if next_entry_id is None:
            stop_reason="no_acceptable_entry";stop_detail="no eligible open work queue entry"
            break
        if runs_today>=daily_limit:
            stop_reason="daily_limit";stop_detail=f"daily entry limit reached ({daily_limit})"
            break
        if runs_this_start>=max_runs:
            stop_reason="run_limit";stop_detail=f"maximum runs reached ({max_runs})"
            break
        stop_text=_service_stop_state(stop_path)
        if stop_text is not None:
            stop_reason="stop_file";stop_detail="stop file: "+str(stop_path)+": "+stop_text
            break
        remaining=_service_cooldown_wait_seconds(state_dir,wall_now(),cooldown_seconds)
        wait_int=int(remaining)+(1 if remaining>int(remaining) else 0)
        next_at=wall_now()+wait_int
        publish(status="waiting",current_entry=next_entry_id,next_planned_run=next_at,
                resume_point=point)
        if do_wait(remaining):
            stop_text=_service_stop_state(stop_path)
            stop_reason="stop_file";stop_detail="stop file: "+str(stop_path)+": "+str(stop_text)
            break
    finished_wall=wall_now();elapsed=max(0.0,float(clock()-started_mono))
    final_runs_today=_daily_run_count(state_dir,finished_wall)
    final_point=resume_point()
    heartbeat.update(alive=False,status="stopped",stopped_at=finished_wall,finished_at=finished_wall,
                     stop_reason=stop_reason,exit_reason=stop_reason,stopped_reason=stop_reason,
                     stop_detail=stop_detail,current_entry=None,
                     last_entry_id=last_entry_id,last_outcome=last_outcome,last_reason=last_reason,
                     last_work_at=last_work_at,last_outcome_at=last_outcome_at,
                     next_planned_run=None,runs_this_start=runs_this_start,entries_run=runs_this_start,
                     runs_today=final_runs_today,refusals_total=refusals_total,
                     refusal_waits=refusal_waits,cooldown_waits=cooldown_waits,
                     wait_seconds_waited=round(wait_seconds_waited,3),resume_point=final_point,
                     heartbeat_error=heartbeat_write_error)
    publish()
    summary=dict(format=SERVICE_FORMAT,status="stopped",code="stopped",
                 stop_reason=stop_reason,exit_reason=stop_reason,stopped_reason=stop_reason,
                 reason=stop_detail or stop_reason,detail=stop_detail or stop_reason,
                 started_at=started_wall,finished_at=finished_wall,
                 elapsed_seconds=round(elapsed,3),runs_this_start=runs_this_start,
                 entries_run=runs_this_start,done=done_count,attempted=attempted_count,
                 blocked=blocked_count,refusals_total=refusals_total,
                 refusal_waits=refusal_waits,cooldown_waits=cooldown_waits,
                 wait_seconds_waited=round(wait_seconds_waited,3),max_runs=max_runs,
                 daily_limit=daily_limit,runs_today=final_runs_today,
                 daily_date=supervisor.day(finished_wall),stop_file=str(stop_path),
                 heartbeat_file=SERVICE_HEARTBEAT_NAME,resume_point=final_point,
                 resume_entry_id=final_point.get("entry_id"),last_entry_id=last_entry_id,
                 last_outcome=last_outcome,last_work_at=last_work_at,
                 resumed_from_entry_id=heartbeat.get("resumed_from_entry_id"),
                 results=results,refusals=refusals,heartbeat=copy.deepcopy(heartbeat),
                 self_check=check,discovery=discovery_summary,
                 crash_recovery=recovery_summary,
                 heartbeat_error=heartbeat_write_error)
    return summary

def run_unattended(state,config_path,key_path=None,local_runner=False,runner=None,
                   max_entries=DEFAULT_UNATTENDED_ENTRIES,max_seconds=DEFAULT_UNATTENDED_SECONDS,
                   max_blocked=DEFAULT_MAX_BLOCKED,now=None,clock=None,max_risk=None,
                   wait_cooldown=False,sleep=None):
    """Run acceptable open entries in rank order until a limit or empty queue stops the loop."""
    if type(max_entries) is not int or isinstance(max_entries,bool) or not 1<=max_entries<=MAX_UNATTENDED_ENTRIES:
        raise ValueError("invalid unattended maximum entries")
    if isinstance(max_seconds,bool) or not isinstance(max_seconds,(int,float)) or not 0<max_seconds<=MAX_UNATTENDED_SECONDS:
        raise ValueError("invalid unattended maximum seconds")
    if type(max_blocked) is not int or isinstance(max_blocked,bool) or not 0<=max_blocked<=MAX_ENTRIES:
        raise ValueError("invalid unattended blocked entry limit")
    if clock is None:clock=time.monotonic
    if not callable(clock):raise ValueError("invalid unattended clock")
    if sleep is None:sleep=time.sleep
    if not callable(sleep):raise ValueError("invalid unattended sleep function")
    state_dir=_state_dir(state,create=True)
    fixed_now=int(now) if now is not None else None
    wall_offset=0
    def wall_now():
        return (fixed_now+wall_offset) if fixed_now is not None else int(time.time())
    started_wall=wall_now();started_mono=clock()
    attempts=[];done_count=0;attempted_count=0;blocked_count=0
    cooldown_waits=0;cooldown_seconds_waited=0.0
    stop_reason=None;stop_detail=None
    while True:
        if len(attempts)>=max_entries:
            stop_reason="entry_limit"
            stop_detail=f"maximum entries reached ({max_entries})"
            break
        elapsed=max(0.0,float(clock()-started_mono))
        if elapsed>=max_seconds:
            stop_reason="time_limit"
            stop_detail=f"time limit reached ({max_seconds} seconds)"
            break
        result=run_next(state_dir,config_path,key_path=key_path,local_runner=local_runner,
                        runner=runner,now=wall_now(),max_risk=max_risk)
        status=result.get("status")
        if status=="no_work":
            stop_reason="no_acceptable_entry"
            stop_detail=result.get("reason") or "no acceptable open work queue entry"
            break
        if status=="refused":
            if wait_cooldown and result.get("reason")=="guardrail: compute cooldown active":
                remaining=float(_cooldown_wait_seconds(state_dir,wall_now()))
                if elapsed+remaining<=max_seconds:
                    sleep(remaining)
                    if fixed_now is not None:wall_offset+=int(remaining)+1
                    cooldown_waits+=1;cooldown_seconds_waited+=remaining
                    continue
                stop_reason="time_limit"
                stop_detail=(f"time limit reached ({max_seconds} seconds) before cooldown wait "
                              f"of {remaining:g} seconds could finish")
                break
            attempts.append(result)
            stop_reason="guardrail_refusal"
            stop_detail=result.get("reason") or "guardrail refused"
            break
        attempts.append(result)
        if status=="done":
            done_count+=1
        elif status=="attempted":
            attempted_count+=1
        elif status=="blocked":
            blocked_count+=1
            if blocked_count>=max_blocked:
                stop_reason="blocked_limit"
                stop_detail=f"blocked entry limit reached ({max_blocked}): {result.get('reason')}"
                break
        else:
            stop_reason="unknown_status"
            stop_detail="unexpected cycle status: "+str(status)
            break
    finished_wall=wall_now()
    elapsed_total=max(0.0,float(clock()-started_mono))
    if stop_reason=="guardrail_refusal":overall="refused"
    elif stop_reason=="no_acceptable_entry":overall="completed"
    else:overall="stopped"
    cycles=[]
    for attempt in attempts:
        if not attempt.get("entry_id"):continue
        cycles.append(dict(entry_id=attempt.get("entry_id"),outcome=attempt.get("status"),
                           reason=attempt.get("reason"),evidence_ref=attempt.get("evidence_ref"),
                           capability_check_result=attempt.get("capability_check_result")))
    summary=dict(format=UNATTENDED_FORMAT,status=overall,stop_reason=stop_reason,
                 stopped_reason=stop_reason,reason=stop_detail or stop_reason,
                 detail=stop_detail,entries_run=done_count+attempted_count+blocked_count,
                 done=done_count,attempted=attempted_count,blocked=blocked_count,
                 max_entries=max_entries,max_seconds=max_seconds,
                 max_blocked=max_blocked,cooldown_waits=cooldown_waits,
                 cooldown_seconds_waited=round(cooldown_seconds_waited,3),
                 wait_cooldown=bool(wait_cooldown),
                 started_at=started_wall,finished_at=finished_wall,
                 elapsed_seconds=round(elapsed_total,3),log_file=RUN_LOG_NAME,
                 cycles=cycles,results=attempts)
    try:
        lock_path=state_dir/QUEUE_LOCK_NAME
        if not lock_path.is_symlink():
            with lock_path.open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                queue=load_queue(state_dir,seed_if_missing=True)
                queue["last_unattended"]=summary
                queue["updated_at"]=finished_wall
                save_queue(state_dir,queue)
    except (OSError,ValueError,TypeError) as exc:
        summary["queue_record_error"]=_clip(exc)
    return summary

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    init=sub.add_parser("init",aliases=["seed"],help="Create the seeded work queue in the state directory")
    init.add_argument("--state",type=Path,required=True)
    init.add_argument("--force",action="store_true",help="Replace an existing work queue")
    summary=sub.add_parser("summary",help="Print the queue with the top three next picks and reasons")
    summary.add_argument("--state",type=Path,required=True)
    summary.add_argument("--max-risk",type=int,default=MAX_ACCEPTABLE_RISK)
    run=sub.add_parser("run",help="Take the top queue entry and run the self-development cycle on it")
    run.add_argument("--state",type=Path,required=True)
    run.add_argument("--config",type=Path,required=True)
    run.add_argument("--review-key",help="Ed25519 private signing key file for strict review policy")
    run.add_argument("--local-runner",action="store_true",
                     help="Explicitly allow weaker local_subprocess isolation without Docker")
    run.add_argument("--max-risk",type=int,default=MAX_ACCEPTABLE_RISK)
    run.add_argument("--unattended",action="store_true",
                     help="Run acceptable open entries in order until a limit or empty queue stops the loop")
    run.add_argument("--max-entries",type=int,default=DEFAULT_UNATTENDED_ENTRIES)
    run.add_argument("--max-seconds",type=float,default=DEFAULT_UNATTENDED_SECONDS)
    run.add_argument("--max-blocked",type=int,default=DEFAULT_MAX_BLOCKED)
    run.add_argument("--wait-cooldown",action="store_true",
                     help="Wait for a compute cooldown instead of stopping on that one guardrail")
    unattended=sub.add_parser("unattended",aliases=["run-all","drain"],
                              help="Run acceptable open entries in order until a limit or empty queue stops the loop")
    unattended.add_argument("--state",type=Path,required=True)
    unattended.add_argument("--config",type=Path,required=True)
    unattended.add_argument("--review-key",help="Ed25519 private signing key file for strict review policy")
    unattended.add_argument("--local-runner",action="store_true",
                            help="Explicitly allow weaker local_subprocess isolation without Docker")
    unattended.add_argument("--max-risk",type=int,default=MAX_ACCEPTABLE_RISK)
    unattended.add_argument("--max-entries",type=int,default=DEFAULT_UNATTENDED_ENTRIES)
    unattended.add_argument("--max-seconds",type=float,default=DEFAULT_UNATTENDED_SECONDS)
    unattended.add_argument("--max-blocked",type=int,default=DEFAULT_MAX_BLOCKED)
    unattended.add_argument("--wait-cooldown",action="store_true",
                            help="Wait for a compute cooldown instead of stopping on that one guardrail")
    discover_parser=sub.add_parser("discover",
                                   help="Scan the configured repository and append new evidenced queue candidates")
    discover_parser.add_argument("--state",type=Path,required=True)
    discover_parser.add_argument("--config",type=Path,required=True)
    discover_parser.add_argument("--local-runner",action="store_true",
                                help="Explicitly allow the local runner for policy probe signals")
    discover_parser.add_argument("--limit",type=int,default=DEFAULT_DISCOVERY_LIMIT)
    discover_parser.add_argument("--probes",action=argparse.BooleanOptionalAction,default=True)
    discover_parser.add_argument("--tests",action="store_true")
    discover_parser.add_argument("--test-module",action="append",default=None)
    reopen=sub.add_parser("reopen",help="Move a queue entry back to open and keep prior evidence as a prior attempt")
    service=sub.add_parser("service",aliases=["run-service"],
                           help="Run the work queue continuously with a heartbeat, self-check, limits and stop file")
    service.add_argument("--state",type=Path,required=True)
    service.add_argument("--config",type=Path,required=True)
    service.add_argument("--review-key",help="Ed25519 private signing key file for strict review policy")
    service.add_argument("--local-runner",action="store_true",
                         help="Explicitly allow weaker local_subprocess isolation without Docker")
    service.add_argument("--max-risk",type=int,default=MAX_ACCEPTABLE_RISK)
    service.add_argument("--max-runs",type=int,default=DEFAULT_SERVICE_MAX_RUNS)
    service.add_argument("--daily-limit",type=int,default=DEFAULT_SERVICE_DAILY_LIMIT)
    service.add_argument("--stop-file",type=Path,default=None,
                         help="Stop file path (default: <state>/service.stop)")
    service.add_argument("--cooldown-seconds",type=float,default=DEFAULT_SERVICE_COOLDOWN)
    service.add_argument("--refusal-wait",type=float,default=DEFAULT_SERVICE_REFUSAL_WAIT)
    service.add_argument("--discover-tests",action="store_true",
                         help="Include deterministic failing test modules in --discover scans")
    service.add_argument("--discover-test-module",action="append",default=None,
                         help="Test module name to include in --discover scans")
    service.add_argument("--discover",action="store_true",
                         help="Run automatic deficiency discovery before the service loop")
    service.add_argument("--discover-limit",type=int,default=DEFAULT_DISCOVERY_LIMIT)
    reopen.add_argument("--state",type=Path,required=True)
    reopen.add_argument("--entry","--id",dest="entry_id",required=True)
    reopen.add_argument("--reason")
    reopen.add_argument("--review-key",help="Ed25519 key file to verify kept prior evidence")
    args=parser.parse_args(argv)
    try:
        if args.cmd in ("init","seed"):
            queue=seed_queue(args.state,force=args.force)
            payload=dict(format=QUEUE_FORMAT,file=QUEUE_NAME,entries=len(queue["entries"]),
                         seeded=[entry["id"] for entry in queue["entries"]])
            print("WORK_QUEUE_INIT "+d.canonical(payload),flush=True)
            return 0
        if args.cmd=="summary":
            result=summarize(args.state,max_risk=args.max_risk)
            print("WORK_QUEUE_SUMMARY "+d.canonical(result),flush=True)
            return 0
        if args.cmd=="discover":
            result=discover_queue(args.state,args.config,local_runner=args.local_runner,
                                  include_probes=args.probes,include_tests=args.tests,
                                  test_modules=args.test_module,limit=args.limit)
            print("WORK_QUEUE_DISCOVERY "+d.canonical(result),flush=True)
            return 0
        if args.cmd=="reopen":
            result=reopen_entry(args.state,args.entry_id,reason=args.reason,
                                review_key=args.review_key)
            print("WORK_QUEUE_REOPENED "+d.canonical(result),flush=True)
            return 0
        if args.cmd in ("service","run-service"):
            result=run_service(args.state,args.config,key_path=args.review_key,
                               local_runner=args.local_runner,max_runs=args.max_runs,
                               daily_limit=args.daily_limit,stop_file=args.stop_file,
                               max_risk=args.max_risk,cooldown_seconds=args.cooldown_seconds,
                               refusal_wait=args.refusal_wait,discover=args.discover,
                               discover_limit=args.discover_limit,discover_tests=args.discover_tests,
                               discover_test_modules=args.discover_test_module)
            token="WORK_QUEUE_SERVICE_REFUSED" if result.get("status")=="refused" else "WORK_QUEUE_SERVICE"
            print(token+" "+d.canonical(result),flush=True)
            return 2 if result.get("status")=="refused" else 0
        if args.cmd in ("unattended","run-all","drain") or getattr(args,"unattended",False):
            result=run_unattended(args.state,args.config,key_path=args.review_key,
                                  local_runner=args.local_runner,max_entries=args.max_entries,
                                  max_seconds=args.max_seconds,max_blocked=args.max_blocked,
                                  max_risk=args.max_risk,wait_cooldown=bool(getattr(args,"wait_cooldown",False)))
            print("WORK_QUEUE_UNATTENDED "+d.canonical(result),flush=True)
            return 2 if result.get("status")=="refused" else 0
        result=run_next(args.state,args.config,key_path=args.review_key,
                        local_runner=args.local_runner,max_risk=args.max_risk)
        token="WORK_QUEUE_REFUSED" if result.get("status")=="refused" else "WORK_QUEUE_RESULT"
        print(token+" "+d.canonical(result),flush=True)
        return 0 if result.get("status") in ("done","no_work") else 2
    except (OSError,ValueError,TypeError) as exc:
        payload=dict(format=RESULT_FORMAT,status="refused",reason=str(exc))
        print("WORK_QUEUE_REFUSED "+d.canonical(payload),flush=True)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
