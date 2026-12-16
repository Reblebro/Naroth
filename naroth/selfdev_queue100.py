#!/usr/bin/env python3
"""Persistent work queue for bounded self-development tasks; no deployment.

The queue lives in the state directory as work-queue.json. Ranking picks the
highest-impact open entry whose risk score is at or below the acceptable risk
threshold (default 5), then lower risk, then id. Blocked entries are skipped and
their stored reason is reported. The run command checks supervisor guardrails
before starting a self-development cycle. It records the cycle result and the
evidence-chain reference on the entry, then moves the entry to done or blocked.
The summary command prints the queue and the top three next picks with reasons.
"""
import argparse,copy,fcntl,json,os,re,stat,subprocess,sys,time
from pathlib import Path
import self_develop96 as d
import project_patch71 as patch
import selfdev_supervisor97 as supervisor

QUEUE_NAME="work-queue.json"
QUEUE_LOCK_NAME="work-queue.lock"
RUN_LOG_NAME="work-queue-runs.jsonl"
QUEUE_FORMAT="seth-work-queue-v1"
SUMMARY_FORMAT="seth-work-queue-summary-v1"
RESULT_FORMAT="seth-work-queue-run-v1"
RUN_LOG_FORMAT="seth-work-queue-run-log-v1"
UNATTENDED_FORMAT="seth-work-queue-unattended-v1"
STATES=("open","active","done","blocked")
MAX_ACCEPTABLE_RISK=5
MAX_ENTRIES=200
DEFAULT_UNATTENDED_ENTRIES=3
DEFAULT_UNATTENDED_SECONDS=600
DEFAULT_MAX_BLOCKED=1
MAX_UNATTENDED_ENTRIES=100
MAX_UNATTENDED_SECONDS=86400
MAX_QUEUE_BYTES=4*1024*1024
ID_RE=re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
SUCCESS_STATUSES=frozenset(("done","completed","ok","success","verified_candidate",
                            "awaiting_review","no_reproduced_public_defect",
                            "no_defect_in_approved_probes"))
EVIDENCE_KEYS=("record_id","session_id","bundle_sha256","chain_index",
               "previous_record_id","previous_session_id","bundle_file",
               "signed","signature_algorithm","key_id","chain_status",
               "signature_status","chain_length")

SEED_ENTRIES=(
    dict(id="live-docker-run",
         title="Execute one real Docker container self-development cycle",
         target="selfdev_supervisor97.docker_isolation",
         impact=10,risk=3,
         evidence_needed="Docker host output for one container cycle and the live container cannot-read-outside-mount test",
         state="open"),
    dict(id="old-store-migration",
         title="Migrate old single-file evidence bundle stores to versioned history",
         target="selfdev_evidence_share99.BundleStore",
         impact=9,risk=4,
         evidence_needed="Tests that migrate old single-file <key-id>.bundle history into the versioned store",
         state="open"),
    dict(id="non-loopback-live-tls",
         title="Run a live non-loopback TLS evidence-sharing session",
         target="selfdev_evidence_share99.ShareServer TLS",
         impact=8,risk=4,
         evidence_needed="Owner live non-loopback TLS run output with certificate pin and replay checks",
         state="open"),
    dict(id="single-version-delete",
         title="Add owner delete for a single evidence history version",
         target="selfdev_evidence_share99.BundleStore.delete",
         impact=7,risk=2,
         evidence_needed="Tests that a single version can be deleted while other versions remain",
         state="open"),
    dict(id="history-pruning",
         title="Add bounded evidence history pruning",
         target="selfdev_evidence_share99.BundleStore",
         impact=6,risk=3,
         evidence_needed="Tests for bounded history retention that keep the current version",
         state="open"),
    dict(id="listing-pagination",
         title="Add pagination to evidence history listing",
         target="selfdev_evidence_share99.BundleStore.list",
         impact=5,risk=1,
         evidence_needed="Tests for paginated listing order and stable cursors",
         state="open"),
)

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
    if path.stat().st_size>MAX_QUEUE_BYTES:raise ValueError("work queue too large")
    try:obj=d.load(path)
    except (OSError,ValueError,TypeError) as exc:
        raise ValueError("work queue unreadable or malformed") from exc
    return _validate_queue(obj)

def save_queue(state,queue):
    state_dir=_state_dir(state,create=True)
    normalized=_validate_queue(queue)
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

def _budget_guardrail(state,a,now):
    path=state/"compute-budget.json"
    if not path.exists() and not path.is_symlink():return None
    if path.is_symlink() or not path.is_file():
        return "guardrail: compute budget ledger invalid"
    try:old=d.load(path)
    except (OSError,ValueError,TypeError):
        return "guardrail: compute budget ledger unreadable or malformed"
    if (type(old) is not dict or set(old)!={"date","reserved_seconds","last_start"}
        or type(old.get("date")) is not str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",old["date"])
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
    rc=supervisor.run(Path(context["config_path"]),key_path=context.get("key_path"),
                      local_runner=bool(context.get("local_runner")))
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
    if evidence is None:
        status_record={};last={}
        try:
            status_path=state/"supervisor-status.json"
            if status_path.is_file() and not status_path.is_symlink():status_record=d.load(status_path)
            last_path=state/"last.json"
            if last_path.is_file() and not last_path.is_symlink():last=d.load(last_path)
        except (OSError,ValueError,TypeError):
            status_record={};last={}
        evidence=_evidence_ref_from_state(state,last,status_record)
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

def append_run_log(state,entry_id,entry,outcome,evidence_ref,result_record,reason,at):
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
        rows,skipped=rank_entries(queue["entries"],max_risk=max_risk)
        if not rows:
            detail="; ".join(item["id"]+": "+item["reason"] for item in skipped)
            reason="no eligible open work queue entry"+(("; "+detail) if detail else "")
            return dict(format=RESULT_FORMAT,status="no_work",reason=reason,
                        entry_id=None,skipped=skipped)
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
                selected=item;break
        queue["updated_at"]=now
        save_queue(state_dir,queue)
        context=dict(state=str(state_dir),config_path=str(config_path),
                     key_path=str(key_path) if key_path is not None else None,
                     local_runner=bool(local_runner),queue_file=QUEUE_NAME)
        cycle_runner=runner or _run_supervisor_cycle
        error=None;outcome=None
        try:outcome=cycle_runner(copy.deepcopy(selected),dict(context))
        except Exception as exc:
            error=exc
        if error is not None:
            final_state="blocked";reason="cycle failed: "+_clip(error)
            result_record={};evidence_ref=None
        else:
            final_state,reason,result_record,evidence_ref=_normalize_outcome(outcome,state_dir)
        for item in queue["entries"]:
            if item["id"]==entry_id:
                item["state"]=final_state;item["finished_at"]=now;item["reason"]=reason
                if final_state=="blocked":item["blocked_reason"]=reason
                else:item.pop("blocked_reason",None)
                item["result"]=result_record;item["evidence_ref"]=evidence_ref
                selected=item;break
        run_record=dict(at=now,entry_id=entry_id,state=final_state,reason=reason,
                        result=result_record,evidence_ref=evidence_ref)
        queue["last_run"]=run_record;queue["updated_at"]=now
        save_queue(state_dir,queue)
        log_record=append_run_log(state_dir,entry_id,selected,final_state,evidence_ref,
                                  result_record,reason,now)
        return dict(format=RESULT_FORMAT,status=final_state,entry_id=entry_id,
                    entry=copy.deepcopy(selected),reason=reason,result=result_record,
                    evidence_ref=evidence_ref,skipped=skipped,log_file=RUN_LOG_NAME,
                    log_entry=log_record)

def run_unattended(state,config_path,key_path=None,local_runner=False,runner=None,
                   max_entries=DEFAULT_UNATTENDED_ENTRIES,max_seconds=DEFAULT_UNATTENDED_SECONDS,
                   max_blocked=DEFAULT_MAX_BLOCKED,now=None,clock=None,max_risk=None):
    """Run acceptable open entries in rank order until a limit or empty queue stops the loop."""
    if type(max_entries) is not int or isinstance(max_entries,bool) or not 1<=max_entries<=MAX_UNATTENDED_ENTRIES:
        raise ValueError("invalid unattended maximum entries")
    if isinstance(max_seconds,bool) or not isinstance(max_seconds,(int,float)) or not 0<max_seconds<=MAX_UNATTENDED_SECONDS:
        raise ValueError("invalid unattended maximum seconds")
    if type(max_blocked) is not int or isinstance(max_blocked,bool) or not 0<=max_blocked<=MAX_ENTRIES:
        raise ValueError("invalid unattended blocked entry limit")
    if clock is None:clock=time.monotonic
    if not callable(clock):raise ValueError("invalid unattended clock")
    state_dir=_state_dir(state,create=True)
    fixed_now=int(now) if now is not None else None
    def wall_now():return fixed_now if fixed_now is not None else int(time.time())
    started_wall=wall_now();started_mono=clock()
    attempts=[];done_count=0;blocked_count=0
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
            attempts.append(result)
            stop_reason="guardrail_refusal"
            stop_detail=result.get("reason") or "guardrail refused"
            break
        attempts.append(result)
        if status=="done":
            done_count+=1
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
                           reason=attempt.get("reason"),evidence_ref=attempt.get("evidence_ref")))
    summary=dict(format=UNATTENDED_FORMAT,status=overall,stop_reason=stop_reason,
                 stopped_reason=stop_reason,reason=stop_detail or stop_reason,
                 detail=stop_detail,entries_run=done_count+blocked_count,done=done_count,
                 blocked=blocked_count,max_entries=max_entries,max_seconds=max_seconds,
                 max_blocked=max_blocked,started_at=started_wall,finished_at=finished_wall,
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
        if args.cmd in ("unattended","run-all","drain") or getattr(args,"unattended",False):
            result=run_unattended(args.state,args.config,key_path=args.review_key,
                                  local_runner=args.local_runner,max_entries=args.max_entries,
                                  max_seconds=args.max_seconds,max_blocked=args.max_blocked,
                                  max_risk=args.max_risk)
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
