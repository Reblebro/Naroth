"""Opt-in supervisor for existing bounded v97 sessions. CPU-only by default.
No service installation, model downloads, release promotion or production edits.
"""
import argparse,fcntl,json,os,re,signal,stat,subprocess,sys,time
from pathlib import Path
from datetime import datetime,timezone
import self_develop96 as d
import selfdev_evidence97 as evidence
import project_patch71 as patch

ROOT=Path(__file__).resolve().parent
PROFILES={"laptop":dict(session=180,daily=600,cycles=1),"desktop":dict(session=600,daily=18000,cycles=4)}
FORMAT="seth-development-supervisor-v1"
EVIDENCE_NOT_CHECKED_REASON="evidence chain not checked: handoff blocked earlier"
MAX_STATE=160*1024*1024
STOP=False
STRICT_KEY_REQUIRED="strict signing policy requires an Ed25519 private key; no review key was provided"
STRICT_SHARED_KEY_REFUSED="strict signing policy requires an Ed25519 private key; shared secret review keys are not accepted"
STRICT_PRIVATE_KEY_REQUIRED="strict signing policy requires an Ed25519 private key; signing requires a private key"
VERIFY_ONLY_PUBLIC_REQUIRED="verify-only run requires an Ed25519 public key"
VERIFY_ONLY_NO_SESSION="verify-only run refuses to start a session that needs signing; no completed session evidence to verify"
VERIFY_ONLY_UNREADABLE="verify-only run cannot read existing session evidence"

def config(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_size>8192:raise ValueError("private owner configuration required")
        a=json.loads(f.read(8193))
    if type(a) is not dict or set(a)!={"format","enabled","repo","state","profile","session_seconds","daily_seconds","cycles"} or a["format"]!=FORMAT or type(a["enabled"]) is not bool:raise ValueError("configuration schema")
    if a["profile"] not in PROFILES:raise ValueError("resource profile")
    cap=PROFILES[a["profile"]]
    for key,lo,hi in (("session_seconds",60,cap["session"]),("daily_seconds",60,cap["daily"]),("cycles",1,cap["cycles"])):
        if type(a[key]) is not int or not lo<=a[key]<=hi:raise ValueError("budget "+key)
    if a["session_seconds"]>a["daily_seconds"]:raise ValueError("session exceeds daily budget")
    for key in ("repo","state"):
        if type(a[key]) is not str or not Path(a[key]).is_absolute():raise ValueError("absolute path required")
    return a

def publish(state,phase,**fields):
    # Never publish raw logs, paths, model prompts or credentials. The live
    # child observation is local process evidence only, not evidence of inference.
    if phase=="blocked" and "signature_status" not in fields:
        fields={**evidence_chain_fields(),**fields}
    fields.setdefault("signature_algorithm",None);fields.setdefault("key_id",None)
    record=dict(format=FORMAT,phase=phase,observed_at=int(time.time()),production_activated=False,
                backend="mutation",live_inference=False,**fields)
    d.atomic(state/"supervisor-status.json",record)
    return record

def day(now):return datetime.fromtimestamp(now,timezone.utc).strftime("%Y-%m-%d")
def reserve(state,a,now):
    f=state/"compute-budget.json";today=day(now)
    old=d.load(f) if f.exists() else {"date":today,"reserved_seconds":0,"last_start":0}
    if type(old) is not dict or set(old)!={"date","reserved_seconds","last_start"} or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",old["date"]) or type(old["reserved_seconds"]) is not int or not 0<=old["reserved_seconds"]<=18000 or type(old["last_start"]) is not int or old["last_start"]<0 or old["date"]>today:raise ValueError("corrupted compute ledger")
    if old["date"]!=today:old={"date":today,"reserved_seconds":0,"last_start":0}
    if now-old["last_start"]<60:return None,"cooldown"
    if old["reserved_seconds"]+a["session_seconds"]>a["daily_seconds"]:return None,"daily_budget"
    # Charge the full reservation before launch; crashes cannot refund budget.
    old["reserved_seconds"]+=a["session_seconds"];old["last_start"]=int(now)
    d.atomic(f,old);return old,None

def usage(state):
    # Bounded traversal; do not follow symlinks. Git data is counted too.
    # Atomic writers create and remove .receipt-* files concurrently; skip entries
    # that disappear between directory listing and lstat instead of failing the scan.
    total=0;count=0
    for base,dirs,files in os.walk(state,followlinks=False):
        base_path=Path(base)
        for n in dirs:
            try:info=os.lstat(base_path/n)
            except FileNotFoundError:continue
            if stat.S_ISLNK(info.st_mode):raise ValueError("symlink in supervisor state")
        for n in files:
            try:s=os.lstat(base_path/n)
            except FileNotFoundError:continue
            if stat.S_ISLNK(s.st_mode):raise ValueError("symlink in supervisor state")
            if not stat.S_ISREG(s.st_mode):raise ValueError("nonregular state file")
            count+=1;total+=s.st_size
            if total>MAX_STATE or count>100000:return MAX_STATE+1
    return total

def terminate(proc):
    if proc.poll() is not None:return
    try:os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:return
    try:proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        proc.wait(timeout=5)

def authorized(path,original,state):
    try:return not STOP and not (state/"pause").exists() and config(path)==original
    except (OSError,ValueError,TypeError):return False

def verify_promotion_review(state,last,key_path=None,public_key_path=None):
    ident=last.get("id")
    last_meta=last.get("promotion_review")
    folder_valid=(type(ident) is str and re.fullmatch(r"[a-f0-9]{32}",ident) is not None)
    folder=state/"runs"/ident if folder_valid else None
    folder_ok=bool(folder_valid and not folder.is_symlink() and folder.is_dir())
    report={};report_error=None
    report_path=folder/"report.json" if folder_ok else None
    if report_path is not None and (report_path.exists() or report_path.is_symlink()):
        try:
            if report_path.is_symlink() or not report_path.is_file():raise ValueError("unreadable")
            report=d.load(report_path)
            if type(report) is not dict:raise ValueError("malformed")
        except (OSError,ValueError,TypeError):
            report={};report_error="promotion report malformed"
    files_present=bool(folder_ok and any((folder/n).exists() or (folder/n).is_symlink()
                       for n in ("review-bundle.json","review-receipt.json")))
    new_format=(isinstance(last_meta,dict) or "promotion_review" in last
                or "promotion_review" in report or files_present)
    if not new_format:return None
    if not folder_valid:return "invalid promotion identity"
    if folder.is_symlink() or not folder.is_dir():return "promotion review folder missing"
    if report_error:return report_error
    meta=last_meta
    if not isinstance(meta,dict):meta=report.get("promotion_review")
    if "promotion_review" in last and not isinstance(last_meta,dict):
        return "promotion review metadata malformed"
    if "promotion_review" in report and not isinstance(report.get("promotion_review"),dict):
        return "promotion review metadata malformed"
    if meta is None:meta={}
    if not isinstance(meta,dict):return "promotion review metadata malformed"
    bundle_name=meta.get("bundle","review-bundle.json")
    receipt_name=meta.get("receipt","review-receipt.json")
    if (type(bundle_name) is not str or not bundle_name or Path(bundle_name).name!=bundle_name
        or type(receipt_name) is not str or not receipt_name or Path(receipt_name).name!=receipt_name):
        return "invalid review artifact name"
    bundle_path=folder/bundle_name;receipt_path=folder/receipt_name
    if bundle_path.is_symlink() or not bundle_path.is_file():return "review bundle missing"
    if receipt_path.is_symlink() or not receipt_path.is_file():return "review receipt missing"
    try:
        bundle_raw=bundle_path.read_bytes();receipt_raw=receipt_path.read_bytes()
    except OSError:return "review artifacts unreadable"
    if meta.get("bundle_sha256") is not None:
        if type(meta["bundle_sha256"]) is not str or d.digest(bundle_raw)!=meta["bundle_sha256"]:
            return "stale review bundle digest"
    if meta.get("receipt_sha256") is not None:
        if type(meta["receipt_sha256"]) is not str or d.digest(receipt_raw)!=meta["receipt_sha256"]:
            return "stale review receipt digest"
    try:bundle=d.load(bundle_path)
    except (OSError,ValueError,TypeError):return "malformed review bundle"
    base=state/"experimental-repo"
    if base.is_symlink() or not base.is_dir():return "experimental repository missing"
    new=last.get("candidate_commit") or report.get("candidate_commit")
    old=last.get("baseline") or report.get("baseline") or last.get("rollback_commit")
    if (type(old) is not str or type(new) is not str
        or not re.fullmatch(r"[0-9a-f]{40,64}",old) or not re.fullmatch(r"[0-9a-f]{40,64}",new)):
        return "invalid promotion commit identity"
    if report:
        if report.get("id") not in (None,ident) or report.get("candidate_commit") not in (None,new):
            return "promotion report mismatch"
    try:
        _,_,revisions,_,expected=patch.bundle_parts(base,bundle)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        return "malformed review bundle: "+str(exc)
    try:
        changed=d.git(base,"diff","--name-only",old,new,"--").splitlines()
    except (OSError,ValueError,subprocess.SubprocessError):return "experimental source unavailable"
    if sorted(changed)!=sorted(revisions):return "review bundle files do not match promotion change"
    for rel in sorted(revisions):
        try:
            base_raw=d.code.git(base,"show",old+":"+rel)
            candidate_raw=d.code.git(base,"show",new+":"+rel)
        except (OSError,ValueError,subprocess.SubprocessError):return "review bundle source unavailable"
        if d.digest(base_raw)!=revisions[rel]:return "review bundle does not match base source"
        if rel not in expected:return "malformed review bundle: missing candidate hash"
        if d.digest(candidate_raw)!=expected[rel]:return "review bundle does not match candidate source"
    try:
        if d.oid(base)!=new:return "experimental base head does not match candidate commit"
        if d.git(base,"rev-parse",new+"^")!=old:return "promotion candidate parent mismatch"
    except (OSError,ValueError,subprocess.SubprocessError):return "experimental source unavailable"
    try:
        summary=patch.review_summary(base,bundle,receipt_path,key_path=key_path,public_key_path=public_key_path)
    except (OSError,ValueError,TypeError) as exc:
        return "review summary failed: "+str(exc)
    if summary.get("receipt",{}).get("status")!="valid" or not summary.get("rollback_allowed"):
        return (summary.get("rollback_blocking_reason") or summary.get("blocking_reason")
                or summary.get("receipt",{}).get("reason") or "review summary blocked")
    if not d.promotion_clean(base):return "experimental source is dirty"
    return None

def evidence_chain_fields(result=None,metadata=None):
    result=result if isinstance(result,dict) else {}
    if not result.get("signature_status"):
        meta=metadata if isinstance(metadata,dict) else {}
        result=dict(signature_status="unavailable",keyed=False,unkeyed=False,
                    signature_algorithm=meta.get("signature_algorithm"),key_id=meta.get("key_id"),
                    chain_length=0,final_state=None,reason=EVIDENCE_NOT_CHECKED_REASON)
    notice=result.get("notice") if result.get("valid") is True and result.get("unkeyed") else None
    chain_length=result.get("chain_length")
    if type(chain_length) is not int or chain_length<0:chain_length=0
    final=result.get("final_state") if isinstance(result.get("final_state"),dict) else None
    reason=result.get("reason") if isinstance(result.get("reason"),str) and result.get("reason") else None
    core=dict(signature_status=result.get("signature_status"),
              keyed=bool(result.get("keyed")),unkeyed=bool(result.get("unkeyed")),
              signature_algorithm=result.get("signature_algorithm"),key_id=result.get("key_id"),
              unkeyed_notice=notice,notice=notice,chain_length=chain_length,
              final_state=final,evidence_reason=reason)
    return dict(core,evidence_chain=dict(core,reason=reason))

def _verify_evidence_chain(state,last,key_path=None,public_key_path=None):
    ident=last.get("id")
    if type(ident) is not str or not re.fullmatch(r"[a-f0-9]{32}",ident):
        return "evidence chain missing",evidence_chain_fields()
    folder=state/"evidence"
    if folder.is_symlink() or not folder.is_dir():
        return "evidence chain missing",evidence_chain_fields()
    path=folder/(ident+".json")
    if path.is_symlink() or not path.is_file():
        return "evidence chain missing",evidence_chain_fields()
    require_signed=evidence.state_policy_requires_signed(state)
    result=evidence.verify_bundle(path,key_path=key_path,require_signed=require_signed,
                                  public_key_path=public_key_path)
    fields=evidence_chain_fields(result)
    if result.get("valid") is True:
        if result.get("session_id")!=ident:
            return "evidence chain invalid: session mismatch",fields
        final=result.get("final_state")
        if isinstance(final,dict) and final.get("session_id")!=ident:
            return "evidence chain invalid: session mismatch",fields
        return None,fields
    error=str(result.get("error") or "invalid evidence chain")
    lowered=error.lower()
    if ("signature" in lowered or "signing policy" in lowered or "review key" in lowered):
        return "evidence chain signature verification refused: "+error,fields
    if result.get("bundle_status")=="invalid" or "digest mismatch" in error:
        return "evidence chain tampered or invalid: "+error,fields
    if result.get("chain_status")=="broken":
        return "evidence chain broken: "+error,fields
    return "evidence chain invalid: "+error,fields

def verify_evidence_chain(state,last,key_path=None,public_key_path=None):
    reason,_=_verify_evidence_chain(state,last,key_path=key_path,public_key_path=public_key_path)
    return reason

def session_outcome(state,ledger,rc,reason,key_path=None,public_key_path=None):
    summary={};verified=False;evidence_meta={}
    try:
        prior=d.load(state/"last.json")
        if isinstance(prior,dict) and isinstance(prior.get("evidence_bundle"),dict):
            evidence_meta={k:prior["evidence_bundle"].get(k) for k in ("signature_algorithm","key_id")}
    except (OSError,ValueError,TypeError,KeyError):evidence_meta={}
    try:
        data=d.load(state/"summary.json")
        if data.get("format")=="seth-development-status-v2" and type(data.get("all_probes_passed")) is bool:
            summary={"audit_passed":data["all_probes_passed"],"summary_historical":True}
            if isinstance(data.get("isolation"),str):
                summary.update(isolation=data["isolation"],isolation_notice=data.get("isolation_notice"))
            last=d.load(state/"last.json")
            verified=(last.get("policy")=="selfdev-v2-review-only" and last.get("status")=="verified_candidate"
                      and type(last.get("finished_at")) is int and last["finished_at"]>=ledger["last_start"]
                      and last.get("candidate_commit")==data.get("experimental_head")
                      and type(data.get("verified")) is int and data["verified"]>0)
            if verified:
                try:blocking=verify_promotion_review(state,last,key_path=key_path,public_key_path=public_key_path)
                except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
                    blocking="review verification failed: "+str(exc)
                if not blocking:
                    try:
                        blocking,evidence_fields=_verify_evidence_chain(state,last,key_path=key_path,public_key_path=public_key_path)
                        summary.update(evidence_fields)
                    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
                        blocking="evidence chain verification failed: "+str(exc)
                if blocking:
                    summary["blocking_reason"]=blocking;verified=False
                else:
                    summary.update(last_verified_candidate=last["candidate_commit"],
                                   waypoint_checkpoint=last.get("waypoint_checkpoint"))
            if "signature_status" not in summary:
                summary.update(evidence_chain_fields(metadata=evidence_meta))
    except (OSError,ValueError,TypeError,KeyError):pass
    if "signature_status" not in summary:
        summary.update(evidence_chain_fields(metadata=evidence_meta))
    if reason=="authorization_or_pause":phase="paused"
    elif summary.get("blocking_reason"):phase="blocked"
    elif rc==0 and reason=="child_exit":phase="completed"
    elif rc==2 and reason=="child_exit" and verified:phase="awaiting_review"
    else:phase="blocked"
    return phase,summary

def review_key_material(key_path):
    if key_path is None:return None,None
    try:
        material=patch.read_key_material(key_path=key_path,for_signing=False)
    except (OSError,ValueError,TypeError):return None,"signing key unreadable"
    if not material.get("ok"):
        return None,material.get("reason") or "signing key unreadable"
    if material.get("kind")=="ed25519_public":
        return None,"signing requires a private key"
    return material,None

def review_key_error(key_path):
    if key_path is None:return None
    _,error=review_key_material(key_path)
    return error

def policy_requires_signed(source,state):
    roots=[]
    base=state/"experimental-repo"
    if not base.is_symlink() and base.is_dir():roots.append(base)
    source=Path(source)
    if not source.is_symlink() and source.is_dir():roots.append(source)
    for root in roots:
        if patch.resolve_signing_policy(root).get("require_signed"):return True
    return False

def public_key_error(public_key_path):
    if public_key_path is None:return None
    try:
        material=patch.read_key_material(public_key_path=public_key_path,for_signing=False)
    except (OSError,ValueError,TypeError):return "public key unreadable"
    if not material.get("ok"):return material.get("reason") or "public key unreadable"
    return None

def open_review_key_fd(key_path):
    try:
        fd=os.open(Path(key_path),os.O_RDONLY|getattr(os,"O_NOFOLLOW",0))
    except (OSError,ValueError):
        return None,"signing key unreadable"
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):raise ValueError("signing key unreadable")
        if patch._permission_check_applies():
            group_open=bool(info.st_mode & (stat.S_IRGRP | stat.S_IWGRP))
            other_open=bool(info.st_mode & (stat.S_IROTH | stat.S_IWOTH))
            if group_open or other_open:
                if group_open and not other_open:
                    reason="signing key permissions too open: group can read or write the key file"
                else:
                    reason="signing key permissions too open: other users can read or write the key file"
                raise ValueError(reason)
            if stat.S_IMODE(info.st_mode)!=0o600:
                raise ValueError("signing key permissions must be 0600")
        return fd,None
    except (OSError,ValueError) as exc:
        try:os.close(fd)
        except OSError:pass
        return None,str(exc) or "signing key unreadable"

def run(path,key_path=None,local_runner=False,public_key_path=None,verify_only=False,discovery_target=None):
    a=config(path)
    if not a["enabled"]:return 0
    if discovery_target is not None:
        if (not isinstance(discovery_target,str) or not discovery_target.startswith("discovery:")
                or len(discovery_target)>200 or any(c in discovery_target for c in "\x00\r\n")):
            raise ValueError("invalid discovery target")
    source,state=d.safe_state(Path(a["repo"]),Path(a["state"]))
    isolation_local=bool(local_runner)
    fallback_reason=None
    def pub(phase,**fields):
        merged=dict(d.isolation_fields(isolation_local));merged.update(fields)
        if fallback_reason:
            merged["isolation_fallback"]=True
            merged["isolation_fallback_reason"]=fallback_reason
        return publish(state,phase,**merged)
    verify_run=bool(verify_only or (public_key_path is not None and key_path is None))
    # Separate supervisor lock; v97 retains its own exclusive session lock.
    with (state/"supervisor.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 3
        if not authorized(path,a,state):pub("paused",reason="authorization_or_pause");return 0
        if usage(state)>MAX_STATE:pub("blocked",reason="storage_budget");return 2
        if verify_run:
            # A verify-only run never reserves budget, signs, or starts a child.
            if public_key_path is not None:
                public_error=public_key_error(public_key_path)
                if public_error:
                    pub("blocked",reason=public_error,verify_only=True,signing_refused=True,child_observed=False);return 2
            elif key_path is not None:
                key_error=review_key_error(key_path)
                if key_error:
                    pub("blocked",reason=key_error,verify_only=True,signing_refused=True,child_observed=False);return 2
            else:
                pub("blocked",reason=VERIFY_ONLY_PUBLIC_REQUIRED,verify_only=True,signing_refused=True,child_observed=False);return 2
            last_path=state/"last.json";summary_path=state/"summary.json"
            if last_path.is_symlink() or not last_path.is_file() or summary_path.is_symlink() or not summary_path.is_file():
                pub("blocked",reason=VERIFY_ONLY_NO_SESSION,verify_only=True,signing_refused=True,child_observed=False);return 2
            try:last_state=d.load(last_path)
            except (OSError,ValueError,TypeError):
                pub("blocked",reason=VERIFY_ONLY_UNREADABLE,verify_only=True,signing_refused=True,child_observed=False);return 2
            rc=2 if last_state.get("status")=="verified_candidate" else 0
            verify_key=None if public_key_path is not None else key_path
            phase,summary_outcome=session_outcome(state,{"last_start":0},rc,"child_exit",
                                                  key_path=verify_key,public_key_path=public_key_path)
            blocking=summary_outcome.pop("blocking_reason",None)
            if summary_outcome.get("signature_status") in (None,"unavailable"):
                try:chain_block,fields=_verify_evidence_chain(state,last_state,key_path=verify_key,
                                                               public_key_path=public_key_path)
                except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
                    chain_block="evidence chain verification failed: "+str(exc);fields=evidence_chain_fields()
                summary_outcome.update(fields)
                if chain_block and not blocking:
                    blocking=chain_block;phase="blocked"
            pub(phase,reason=blocking or "verify_only",exit_code=rc,elapsed_seconds=0.0,
                verify_only=True,signing_refused=True,child_observed=False,**summary_outcome)
            return 0 if phase in ("completed","awaiting_review") else 2
        material=None
        if key_path is not None:
            material,key_error=review_key_material(key_path)
            if key_error:pub("blocked",reason=key_error);return 2
        public_error=public_key_error(public_key_path)
        if public_error:pub("blocked",reason=public_error);return 2
        strict_policy=policy_requires_signed(source,state)
        if strict_policy:
            if key_path is None:
                pub("blocked",reason=STRICT_KEY_REQUIRED);return 2
            if not (isinstance(material,dict) and material.get("algorithm")==patch.SIGNATURE_ALGORITHM_ED25519
                    and material.get("kind")=="ed25519_private" and material.get("seed") is not None):
                reason=(STRICT_SHARED_KEY_REFUSED if isinstance(material,dict)
                        and material.get("algorithm")==patch.SIGNATURE_ALGORITHM_HMAC
                        else STRICT_PRIVATE_KEY_REQUIRED)
                pub("blocked",reason=reason);return 2
        if not isolation_local:
            preflight=d.docker_preflight()
            if not preflight.get("available"):
                isolation_local=True
                fallback_reason=preflight.get("reason") or "Docker preflight failed; Docker container isolation unavailable"
                print("SUPERVISOR_ISOLATION_FALLBACK isolation=local_subprocess; "+fallback_reason+"; "+d.LOCAL_ISOLATION_NOTICE,flush=True)
        key_fd=None;fd_error=None
        if key_path is not None:
            key_fd,fd_error=open_review_key_fd(key_path)
            if fd_error:pub("blocked",reason=fd_error);return 2
        try:
            ledger,why=reserve(state,a,int(time.time()))
            if ledger is None:pub("idle",reason=why);return 0
            baseline=d.oid(source)
            cmd=[sys.executable,"-B",str(ROOT/"self_evolve97.py"),"run","--repo",str(source),"--state",str(state),
                 "--engine","mutation","--cycles",str(a["cycles"]),"--session-seconds",str(a["session_seconds"])]
            if discovery_target is not None:cmd += ["--target",discovery_target]
            if isolation_local:cmd += ["--local-runner"]
            else:cmd += ["--isolation",d.ISOLATION_DOCKER]
            # No inherited tokens, user Git config or GPU acceleration. The signing
            # key arrives only through an inherited descriptor; its path is never
            # placed in the child environment or command line. The child still
            # enforces mode 0600 on the descriptor target before using the key.
            env={**d.code.git_env(),"PYTHONDONTWRITEBYTECODE":"1","CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
            if key_fd is not None:
                env[d.REVIEW_KEY_FD_ENV]=str(key_fd)
                if isinstance(material,dict) and material.get("algorithm"):
                    env[d.REVIEW_KEY_ALGORITHM_ENV]=str(material["algorithm"])
            start=time.monotonic();proc=None;reason="child_exit"
            try:
                pub("observing",source_commit=baseline,reserved_seconds=ledger["reserved_seconds"],child_observed=False)
                try:
                    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                          env=env,start_new_session=True,pass_fds=(key_fd,) if key_fd is not None else ())
                finally:
                    if key_fd is not None:
                        os.close(key_fd);key_fd=None
                deadline=start+a["session_seconds"]+10
                while proc.poll() is None:
                    if not authorized(path,a,state):reason="authorization_or_pause";terminate(proc);break
                    if time.monotonic()>=deadline:reason="deadline";terminate(proc);break
                    if usage(state)>MAX_STATE:reason="storage_budget";terminate(proc);break
                    pub("session_running",source_commit=baseline,reserved_seconds=ledger["reserved_seconds"],child_observed=True,
                        elapsed_seconds=int(time.monotonic()-start))
                    time.sleep(2)
                rc=proc.wait(timeout=5)
                phase,summary=session_outcome(state,ledger,rc,reason,key_path=key_path,public_key_path=public_key_path)
                blocking=summary.pop("blocking_reason",None)
                pub(phase,reason=blocking or reason,source_commit=baseline,exit_code=rc,elapsed_seconds=round(time.monotonic()-start,3),child_observed=False,**summary)
                return 0 if phase in ("completed","paused","awaiting_review") else 2
            finally:
                if proc is not None:terminate(proc)
        finally:
            if key_fd is not None:
                try:os.close(key_fd)
                except OSError:pass

def stopped(*_):
    global STOP
    STOP=True
def main(argv=None):
    q=argparse.ArgumentParser(description=__doc__);    q.add_argument("--config",type=Path,required=True)
    q.add_argument("--review-key",help="Ed25519 private signing key file for strict review policy")
    q.add_argument("--public-key",help="Ed25519 public key file for public-key-only verification")
    q.add_argument("--verify-only",action="store_true",
                   help="Verify existing session evidence with the public key alone; never sign or start a child")
    q.add_argument("--local-runner","--local-subprocess","--allow-local-subprocess","--allow-local-runner",dest="local_runner",action="store_true",
                   help="Explicitly allow weaker local_subprocess isolation without Docker")
    a=q.parse_args(argv)
    signal.signal(signal.SIGTERM,stopped);signal.signal(signal.SIGINT,stopped)
    return run(a.config,a.review_key,local_runner=a.local_runner,public_key_path=a.public_key,
               verify_only=a.verify_only)
if __name__=="__main__":raise SystemExit(main())
