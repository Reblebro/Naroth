"""Independent real native-health witness using an unchanged archived model.
Never downloads a model and never modifies the configured checkpoint.
"""
import argparse,hashlib,json,os,sys
from pathlib import Path
import torch
import native
PROMPT="A short test:"
def main():
    a=argparse.ArgumentParser();a.add_argument("--model",type=Path,required=True);a.add_argument("--sha256",required=True);q=a.parse_args()
    torch.set_num_threads(1)
    if q.model.is_symlink() or q.model.stat().st_size>8*1024*1024:raise ValueError("model bounds")
    before=hashlib.sha256(q.model.read_bytes()).hexdigest()
    if before!=q.sha256:raise ValueError("model identity")
    net,c=native.load(q.model);net.eval()
    with torch.inference_mode():
        ids=torch.tensor([[native.BOS]+native.encode(PROMPT)])
        logits=net.last_logits(ids)
        if not torch.isfinite(logits).all():raise ValueError("nonfinite inference")
        answer=net.generate_baseline(PROMPT,8)
    if before!=hashlib.sha256(q.model.read_bytes()).hexdigest():raise ValueError("model mutated")
    print(json.dumps(dict(backend="native-neural",model_sha256=before,parameters=sum(p.numel() for p in net.parameters()),step=c["step"],prompt_sha256=hashlib.sha256(PROMPT.encode()).hexdigest(),output_sha256=hashlib.sha256(answer.encode()).hexdigest(),finite=True),sort_keys=True))
if __name__=="__main__":main()
