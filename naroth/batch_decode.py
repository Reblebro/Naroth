"""Bounded, greedy multi-prompt generation using right-padded causal batches.

This is a throughput path, not a latency guarantee for individual prompts.
No model output is executed. Independent generation budgets and result order
are retained; the ordinary single-request decoder is unchanged.
"""
import argparse,json
from pathlib import Path
import torch
import native

@torch.inference_mode()
def generate_many(model, requests, batch_size=16):
    if type(batch_size) is not int or not 1<=batch_size<=32:
        raise ValueError('batch_size must be 1–32')
    if len(requests)>2048:raise ValueError('At most 2048 requests')
    for p,n in requests:
        if not isinstance(p,str) or type(n) is not int or not 0<=n<=512 or len(p.encode('utf-8'))>65536:
            raise ValueError('Expected text up to 64 KiB and 0–512 output bytes')
    model.eval();ctx=model.config['context'];device=model.emb.weight.device
    windows=[([native.BOS]+list(p.encode('utf-8')[-ctx:]))[-ctx:] for p,n in requests]
    output=[[] for _ in requests]
    # Bucket initial lengths, keeping result indices stable. Padding is to the
    # right, so causal attention cannot see the padded bytes from valid tokens.
    order=sorted(range(len(requests)),key=lambda i:min(ctx,len(windows[i])))
    for offset in range(0,len(order),batch_size):
        active=[i for i in order[offset:offset+batch_size] if requests[i][1]>0]
        while active:
            ids=[windows[i][-ctx:] for i in active];lengths=[len(x) for x in ids];width=max(lengths)
            x=torch.tensor([v+[native.PAD]*(width-len(v)) for v in ids],device=device)
            h=model.blocks(model.emb(x)+model.pos(torch.arange(width,device=device)))
            logits=model.head(model.norm(h[torch.arange(len(active),device=device),torch.tensor(lengths,device=device)-1]))
            logits[:,native.PAD]=logits[:,native.BOS]=-float('inf')
            tokens=logits.argmax(dim=1).tolist();next_active=[]
            for i,t in zip(active,tokens):
                if t==native.EOS:continue
                output[i].append(t);windows[i].append(t)
                if len(windows[i])>ctx:del windows[i][0]
                if len(output[i])<requests[i][1]:next_active.append(i)
            active=next_active
    return [native.decode(t) for t in output]

def main():
    import runtime_profile
    p=argparse.ArgumentParser();p.add_argument('requests',type=Path);p.add_argument('--batch-size',type=int,default=16);p.add_argument('--model',type=Path,default=native.HOME/'development-v49'/'best.pt');a=p.parse_args()
    if a.requests.stat().st_size>4*1024*1024: p.error('Input JSON is limited to 4 MiB')
    rows=json.loads(a.requests.read_text());requests=[(r['prompt'],r.get('tokens',48)) for r in rows];m,_=runtime_profile.load_for_inference(a.model)
    results=generate_many(m,requests,a.batch_size)
    print(json.dumps([dict(prompt=p,completion=r) for (p,n),r in zip(requests,results)],ensure_ascii=False,indent=2))
if __name__=='__main__':main()
