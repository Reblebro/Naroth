"""Stateless native context reasoning using an independently checked pointer.
No cross-user memory and no execution of message contents.
"""
import hashlib,io,json,os,re,threading
from pathlib import Path
from language_runtime88 import bounded
import native_reason81

LOCK=threading.Lock()
CACHE=None
def configured():
    return bool(os.getenv("SETH_NATIVE_CONTEXT_DIR"))
def report_passes(r):
    try:
        if r["research_gate"] is not True:return False
        groups=r["results"]
        if set(groups)!={"normal","transfer","long","branch"}:return False
        for g in groups.values():
            if (g["total"],g["correct"],g["wrong"],g["abstained"])!=(128,128,0,0):return False
        for name,n in (("v80_test",48),("v80_transfer",24)):
            groups=r["old_context"][name]
            if set(groups)!={"recall","distractor","update","combine"}:return False
            for g in groups.values():
                if (g["total"],g["correct"],g["wrong"],g["abstained"])!=(n,n,0,0):return False
        return r["stress"]=={"correct":256,"total":256}
    except (KeyError,TypeError):return False

def load():
    global CACHE
    rawdir=os.getenv("SETH_NATIVE_CONTEXT_DIR","")
    digest=os.getenv("SETH_NATIVE_CONTEXT_SHA256","")
    if not rawdir or not re.fullmatch(r"[a-f0-9]{64}",digest):raise ValueError("context checkpoint not configured")
    p=Path(rawdir).expanduser()
    if not p.is_absolute():raise ValueError("absolute context directory required")
    report=json.loads(bounded(p/"report.json",2*1024*1024))
    raw=bounded(p/"pointer.pt",128*1024)
    if hashlib.sha256(raw).hexdigest()!=digest or report.get("pointer_sha256")!=digest or not report_passes(report):
        raise ValueError("context checkpoint approval mismatch")
    # Use the already verified digit model, requiring the same digest as the report.
    t,digit_sha=native_reason81.load_verified()
    if report.get("digit_sha256")!=digit_sha:raise ValueError("digit model differs from context evaluation")
    if CACHE is not None and CACHE[0]==digest:return CACHE[1],t,digest
    import torch
    from binding87 import Pointer,stress
    m=Pointer();m.load_state_dict(torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True),strict=True);m.eval()
    if any(not torch.isfinite(v).all() for v in m.parameters()):raise ValueError("nonfinite pointer")
    if stress(m,32)!={"correct":32,"total":32}:raise ValueError("pointer verification failed")
    CACHE=(digest,m)
    return m,t,digest

def reply(message):
    if not isinstance(message,str) or not message.startswith("User: Remember "):return None
    def result(status,answer,**extra):
        return dict(status=status,answer=answer,verified=False,neural=False,**extra)
    if not configured():return result("unavailable","The native context specialist is not configured.")
    if not LOCK.acquire(blocking=False):return result("busy","Native context reasoning is busy.")
    try:
        from context86 import context_answer
        m,t,sha=load()
        a=context_answer(m,t,message)
        return dict(status="ok",answer=a,verified=True,neural=True,method="native-context89",checkpoint_sha256=sha,
                    scope="Explicit structured context, no persistent conversation memory")
    except Exception:
        return result("abstained","Native context reasoning could not verify this answer.")
    finally:LOCK.release()
