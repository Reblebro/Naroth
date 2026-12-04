"""Native dialogue runtime: authored knowledge and verified neural generation.

No external LLM or network. Authored exact-match answers are labeled separately.
A trained generator can be enabled only with a local approved checkpoint and
matching evaluation manifest; model responses are not fact-verified.
"""
import hashlib,io,json,os,re,threading
from pathlib import Path

ROOT=Path(__file__).resolve().parent
LOCK=threading.Lock()
MODEL_CACHE=None
CATALOG_CACHE=None
MAX_CHECKPOINT=32*1024*1024
MAX_REPORT=2*1024*1024

def normalize(s):
    return re.sub(r"\s+"," ",s.lower().strip().rstrip("?! ."))

def catalog():
    global CATALOG_CACHE
    if CATALOG_CACHE is None:
        d=json.loads((ROOT/"dialogue-knowledge88.json").read_text())
        if d["version"]!=88 or len(d["answers"])!=30:raise ValueError("invalid knowledge catalog")
        CATALOG_CACHE=d
    return CATALOG_CACHE

def lookup(message):
    if not isinstance(message,str) or not message.isascii() or len(message)>512:return None
    d=catalog();i=d["prompts"].get(normalize(message))
    if i is None:return None
    return d["answers"][i]

def configured():
    return bool(os.environ.get("SETH_NATIVE_LANGUAGE_DIR"))

def bounded(path,limit):
    with path.open("rb") as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError("file exceeds size limit")
    return raw

def gate(report):
    minimum={"old":8,"history":8,"fresh":8,"blind":20}
    return (report.get("research_gate") is True
            and all(report["results"][k]["correct_answers"]>=v
                    and report["results"][k]["wrong_answers"]==0
                    and report["results"][k]["unknown_rejected"]==report["results"][k]["unknown"]
                    for k,v in minimum.items())
            and report["conditional"]["preferred"]>=24)

def load():
    global MODEL_CACHE
    rawpath=os.environ.get("SETH_NATIVE_LANGUAGE_DIR")
    expected=os.environ.get("SETH_NATIVE_LANGUAGE_SHA256","")
    if not rawpath or not re.fullmatch("[a-f0-9]{64}",expected):raise ValueError("language checkpoint not configured")
    p=Path(rawpath).expanduser()
    if not p.is_absolute():raise ValueError("absolute language directory required")
    report=json.loads(bounded(p/"report.json",MAX_REPORT))
    if not gate(report):raise ValueError("candidate failed language gate")
    if report.get("checkpoint_sha256")!=expected:raise ValueError("report/checkpoint identity mismatch")
    raw=bounded(p/"candidate.pt",MAX_CHECKPOINT)
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("checkpoint identity mismatch")
    if MODEL_CACHE is not None and MODEL_CACHE[0]==expected:return MODEL_CACHE[1:]
    import torch
    from language87 import Tokenizer,Brain
    c=torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True)
    merges=c["merges"]
    if not isinstance(merges,list) or len(merges)>192 or c["dim"]!=96:raise ValueError("unexpected model shape")
    for i,pair in enumerate(merges):
        if len(pair)!=2 or any(type(v)!=int or not 3<=v<259+i for v in pair):raise ValueError("invalid tokenizer merge")
    tok=Tokenizer(merges);m=Brain(len(tok.bytes),c["dim"])
    m.load_state_dict(c["weights"],strict=True);m.eval()
    MODEL_CACHE=(expected,m,tok)
    return m,tok

def reply(message):
    if not isinstance(message,str) or not message.isascii() or len(message)>512:return None
    if configured():
        if not LOCK.acquire(blocking=False):
            return dict(status="busy",answer="Native Seth is processing another language request.",neural=False)
        try:
            m,tok=load()
            from language87 import generate
            text=generate(m,tok,[message],limit=80)[0]
            if text and "\ufffd" not in text and len(text)<=1024 and text!="I'm not sure how to answer that.":
                return dict(status="answer",answer=text,method="native-language87",neural=True,
                            fact_verified=False,scope="Narrow native dialogue model")
        except Exception:
            # A misconfigured candidate must never masquerade as neural inference.
            pass
        finally:LOCK.release()
    try:a=lookup(message)
    except (OSError,ValueError,KeyError,TypeError):return None
    if a is not None:
        return dict(status="answer",answer=a,method="authored-knowledge88",neural=False,
                    fact_verified=False,scope="Exact authored prompt recognition")
    return None
