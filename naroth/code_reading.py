"""Detached native code-reading classifier for educational examples; never executes input code."""
import argparse, hashlib, json, random
from pathlib import Path
import torch
import native
from torch.nn import functional as F
LABELS='ABCD'
IDS=list(map(ord,LABELS))
ROOT=Path(__file__).resolve().parent

def examples(count,seed,split):
    rng=random.Random(seed); pool=list({'train':'abcdefghijklm','dev':'nopqrs','test':'tuvwxyz'}[split]); rows=[]
    for i in range(count):
        a,b,c,d,x,y=rng.sample(pool,6); target=rng.choice([x,y]); kind=i%3
        if kind==0:
            names={'+':'add','-':'subtract','*':'multiply','//':'floor divide'}; op,other=rng.choices(list(names),k=2)
            body=f'def f({a},{b}):\n {x}={a}{op}{b}\n {y}={b}{other}{a}\n return {target}'; question='Returned operation?'; expected=names[op if target==x else other]; choices=list(names.values())
        elif kind==1:
            choices=[a,b,c,d]; src,other=rng.choices(choices,k=2)
            body=f'def f({a},{b},{c},{d}):\n {x}={src}\n {y}={other}\n return {target}'; question='Which input is returned?'; expected=src if target==x else other
        else:
            choices=[a,b,c,d]; src,other=rng.choices(choices,k=2)
            body=f'def f(data):\n {x}={src}(data)\n {y}={other}(data)\n return {target}'; question='Which helper produces return?'; expected=src if target==x else other
        rng.shuffle(choices); prompt=body+'\n'+question+'\n'+' '.join(f'{k}:{v}' for k,v in zip(LABELS,choices))+'\nAnswer:'
        rows.append((prompt,LABELS[choices.index(expected)],('operation','input','helper')[kind]))
    rng.shuffle(rows); return rows

def tensorize(rows,context):
    enc=[[native.BOS]+native.encode(p) for p,_,_ in rows]
    if any(len(r)>context for r in enc): raise ValueError('Prompt exceeds model context')
    n=max(map(len,enc)); ends=torch.tensor([len(r)-1 for r in enc]); x=torch.tensor([r+[native.PAD]*(n-len(r)) for r in enc]); y=torch.tensor([LABELS.index(a) for _,a,_ in rows]); return x,ends,y

def logits(model,x,ends):
    h=model.norm(model.blocks(model.emb(x)+model.pos(torch.arange(x.shape[1],device=x.device))))
    return model.head(h[torch.arange(len(x)),ends])[:,IDS]

@torch.inference_mode()
def evaluate(model,rows):
    model.eval(); by={k:dict(correct=0,total=0) for k in ('operation','input','helper')}; details=[]
    for i in range(0,len(rows),32):
        group=rows[i:i+32]; x,ends,y=tensorize(group,model.config['context']); pred=logits(model,x,ends).argmax(-1).tolist()
        for (p,e,k),a in zip(group,pred):
            actual=LABELS[a]; good=actual==e; by[k]['total']+=1; by[k]['correct']+=good; details.append(dict(prompt=p,expected=e,actual=actual,family=k,correct=good))
    return dict(correct=sum(r['correct'] for r in by.values()),total=len(rows),families=by,details=details)

def train(base,output,report,steps):
    torch.set_num_threads(2); torch.manual_seed(3801); rng=random.Random(3801)
    if output.exists(): raise FileExistsError(output)
    model,_=native.load(base); rows=examples(4800,3801,'train'); dev=examples(240,3802,'dev'); test=examples(360,3803,'test')
    before=evaluate(model,test); print('before',before['correct'],flush=True); opt=torch.optim.AdamW(model.parameters(),lr=.0004); history=[]; best=-1
    for step in range(1,steps+1):
        model.train(); x,ends,y=tensorize(rng.sample(rows,16),model.config['context']); opt.zero_grad(set_to_none=True); loss=F.cross_entropy(logits(model,x,ends),y); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(),1); opt.step()
        if step%100==0 or step==steps:
            score=evaluate(model,dev)['correct']; history.append(dict(step=step,dev_correct=score,dev_total=len(dev))); print(step,score,flush=True)
            if score>best:
                best=score; native.save(dict(config=model.config,model=model.state_dict(),step=step,objective='educational-code-reading-v1',base_sha256=hashlib.sha256(base.read_bytes()).hexdigest()),output)
    model,selected=native.load(output); after=evaluate(model,test)
    result=dict(scope='Targeted synthetic four-choice reading; shared templates, disjoint identifier pools and seeds; not overall intelligence',train_examples=len(rows),dev_examples=len(dev),training_updates=steps,selected_step=selected['step'],before=before,after=after,history=history,parameters=sum(p.numel() for p in model.parameters()),base_sha256=selected['base_sha256'],checkpoint_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
    report.write_text(json.dumps(result,indent=2)); print('after',after['correct'],flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__); s=p.add_subparsers(dest='cmd',required=True)
    t=s.add_parser('train'); t.add_argument('--base',type=Path,required=True); t.add_argument('--output',type=Path,required=True); t.add_argument('--report',type=Path,required=True); t.add_argument('--steps',type=int,default=400)
    q=s.add_parser('predict'); q.add_argument('prompt'); q.add_argument('--model',type=Path,default=ROOT/'seed'/'reading.pt'); a=p.parse_args()
    if a.cmd=='train':
        if not 1<=a.steps<=2000:p.error('Expected 1–2000 updates')
        train(a.base,a.output,a.report,a.steps)
    else:
        torch.set_num_threads(2); m,c=native.load(a.model)
        if c.get('objective')!='educational-code-reading-v1':p.error('Expected reading checkpoint')
        m.eval()
        with torch.inference_mode():
            x,ends,_=tensorize([(a.prompt,'A','input')],m.config['context']); scores=logits(m,x,ends).softmax(-1)[0].tolist()
        print(json.dumps(dict(prediction=LABELS[max(range(4),key=scores.__getitem__)],scores=dict(zip(LABELS,scores)),verified=False)))
if __name__=='__main__': main()
