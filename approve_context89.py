"""Re-evaluate the passing binding candidate and package exact bytes."""
import argparse,hashlib,io,json
from pathlib import Path
import torch
from binding87 import Pointer,stress
from context86 import evaluate,old_context
from neural76 import Brain,table
from context_runtime89 import report_passes
from language_runtime88 import bounded

def main():
    p=argparse.ArgumentParser();p.add_argument("--pointer",type=Path,required=True);p.add_argument("--digits",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if a.out.exists():p.error("output exists")
    torch.set_num_threads(2)
    raw=bounded(a.pointer,128*1024);digits=bounded(a.digits,2*1024*1024)
    m=Pointer();m.load_state_dict(torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True),strict=True);m.eval()
    d=Brain();d.load_state_dict(torch.load(io.BytesIO(digits),map_location="cpu",weights_only=True),strict=True);d.eval()
    if any(not torch.isfinite(v).all() for v in m.parameters()):raise ValueError("invalid weights")
    t,c,n=table(d)
    if c!=1400 or n!=1400:raise ValueError("digit verification failed")
    report=dict(results=evaluate(m,t),old_context=old_context(m,t),stress=stress(m),
                pointer_sha256=hashlib.sha256(raw).hexdigest(),digit_sha256=hashlib.sha256(digits).hexdigest(),research_gate=True)
    report["research_gate"]=report_passes(report)
    print("APPROVAL",json.dumps(report),flush=True)
    if not report["research_gate"]:raise SystemExit("context approval failed")
    a.out.mkdir(parents=True)
    (a.out/"pointer.pt").write_bytes(raw);(a.out/"digit-brain.pt").write_bytes(digits)
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
if __name__=="__main__":main()
