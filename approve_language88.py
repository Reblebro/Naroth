"""Independently re-evaluate a native language candidate before packaging.

Never activates or replaces a local model. Only writes a new output directory
after reproducing the strict language gate with the current evaluator.
"""
import argparse,hashlib,io,json
from pathlib import Path
import torch
from dialogue84 import groups
from language87 import Tokenizer,Brain,evaluate,conditional
from dialogue85 import passes
from language_runtime88 import bounded,MAX_CHECKPOINT,gate

def validate_checkpoint(raw):
    ck=torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True)
    merges=ck["merges"]
    if not isinstance(merges,list) or len(merges)>192 or ck["dim"]!=96:
        raise ValueError("invalid checkpoint configuration")
    for i,pair in enumerate(merges):
        if len(pair)!=2 or any(type(v)!=int or not 3<=v<259+i for v in pair):
            raise ValueError("invalid tokenizer")
    tok=Tokenizer(merges)
    m=Brain(len(tok.bytes),ck["dim"])
    m.load_state_dict(ck["weights"],strict=True)
    if any(not torch.isfinite(p).all() for p in m.parameters()):
        raise ValueError("nonfinite model weights")
    m.eval()
    return m,tok

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():p.error("output directory already exists")
    torch.set_num_threads(4)
    raw=bounded(a.candidate,MAX_CHECKPOINT)
    m,tok=validate_checkpoint(raw)
    _,dev,old,history,fresh,blind=groups()
    results={k:evaluate(m,tok,v) for k,v in dict(dev=dev,old=old,history=history,fresh=fresh,blind=blind).items()}
    c=conditional(m,tok,blind)
    report=dict(checkpoint_sha256=hashlib.sha256(raw).hexdigest(),results=results,conditional=c,
                research_gate=passes(results,c),scope="Narrow native dialogue evaluation, not unrestricted conversation")
    print("APPROVAL",json.dumps(dict(report,results={k:{x:y for x,y in v.items() if x!="details"} for k,v in results.items()})),flush=True)
    if not gate(report):raise SystemExit("Language gate failed; no deployable package produced.")
    a.out.mkdir(parents=True)
    (a.out/"candidate.pt").write_bytes(raw)
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    (a.out/"SHA256.txt").write_text(report["checkpoint_sha256"]+"\n")
if __name__=="__main__":main()
