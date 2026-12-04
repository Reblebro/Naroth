"""Opt-in native reasoning route. Neural transitions provide answers; an independent
integer check validates them. No shell, tool execution, or external model."""
import hashlib
import os
from pathlib import Path
import re
import threading
import pickle

START=re.compile(r"Start (-?[0-9]{1,12})\.",re.ASCII|re.I)
OP=re.compile(r"(Add|Subtract|Multiply by) (-?[0-9]{1,12})\.",re.ASCII|re.I)
COND=re.compile(r"If value > (-?[0-9]{1,12}), add (-?[0-9]{1,12}); else subtract (-?[0-9]{1,12})\.",re.ASCII|re.I)
MAX_OPS=32
MAX_VALUE=10**100
LOCK=threading.Lock()
CACHE=None

def parse(message):
    if not isinstance(message,str) or len(message)>4096 or not message.isascii():return None
    s=message.strip()
    if s.lower().startswith("calculate:"):s=s[10:].strip()
    m=START.match(s)
    if not m:return None
    initial=int(m[1]);s=s[m.end():].lstrip();steps=[]
    while s:
        if s.lower()=="trace:":s="";break
        m=OP.match(s)
        if m:
            steps.append(("op",{"add":0,"subtract":1,"multiply by":2}[m[1].lower()],int(m[2])))
        else:
            m=COND.match(s)
            if not m:raise ValueError("unsupported arithmetic clause")
            steps.append(("if",int(m[1]),int(m[2]),int(m[3])))
        if len(steps)>MAX_OPS:raise ValueError("too many operations")
        s=s[m.end():].lstrip()
    if not steps:raise ValueError("no arithmetic operations")
    return initial,steps

def config():
    raw=os.getenv("SETH_NEURAL_DIGIT_MODEL","")
    sha=os.getenv("SETH_NEURAL_DIGIT_SHA256","")
    if not raw:return None
    p=Path(raw).expanduser()
    if not p.is_absolute() or not re.fullmatch(r"[a-f0-9]{64}",sha):raise ValueError("configure absolute path and expected model SHA256")
    return p,sha

def load_verified():
    global CACHE
    c=config()
    if c is None:raise ValueError("arithmetic specialist not configured")
    p,sha=c
    with LOCK:
        # Read once, hash exact bytes loaded; avoid path replacement races.
        with p.open("rb") as f:raw=f.read(2*1024*1024+1)
        if len(raw)>2*1024*1024 or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("model identity mismatch")
        if CACHE is not None and CACHE[0]==sha:return CACHE[1],sha
        import io,torch
        from neural76 import Brain,table
        m=Brain()
        m.load_state_dict(torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True),strict=True)
        m.eval()
        transitions,correct,total=table(m)
        if total!=1400 or correct!=total:raise ValueError("specialist digit verification failed")
        CACHE=(sha,transitions)
        return transitions,sha

def solve(initial,steps,transitions):
    from neural76 import Compose
    c=Compose(transitions);v=initial;trace=[]
    for step in steps:
        if step[0]=="if":
            _,threshold,b,d=step
            op,n=(0,b) if v>threshold else (1,d)
        else:_,op,n=step
        expected=v+n if op==0 else v-n if op==1 else v*n
        if abs(expected)>MAX_VALUE:raise ValueError("intermediate result exceeds bound")
        got=c.add(v,n) if op==0 else c.add(v,-n) if op==1 else c.mul(v,n)
        if got!=expected:raise ValueError("neural prediction disagrees with independent arithmetic check")
        v=got;trace.append(v)
    return trace,c.calls

def reply(message):
    # None means this is not the structured arithmetic route.
    try:parsed=parse(message)
    except ValueError:return {"status":"unsupported","answer":"This arithmetic request contains an unsupported clause or exceeds the supported bounds.","verified":False,"neural":False}
    if parsed is None:return None
    try:
        if config() is None:return {"status":"unavailable","answer":"The native arithmetic specialist is not configured.","verified":False,"neural":False}
        table,sha=load_verified()
        trace,calls=solve(*parsed,table)
        return {"status":"ok","answer":", ".join(map(str,trace))+".","trace":trace,"verified":True,
                "method":"neural-digit-composition81","neural":True,"neural_transitions":calls,
                "checkpoint_sha256":sha,"scope":"Structured integer arithmetic; deterministic parsing and independent arithmetic verification."}
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,ImportError,EOFError,pickle.UnpicklingError):
        return {"status":"abstained","answer":"Native arithmetic could not be verified. No alternative answer was substituted.","verified":False,"neural":False}
