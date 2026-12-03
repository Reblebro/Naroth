"""Continue native model training with fixed validation and versioned checkpoints."""
import argparse,hashlib,json,random,signal
from pathlib import Path
import torch
import native as n
ROOT=Path(__file__).resolve().parent

def records(path):
    return [[n.BOS]+n.encode(json.loads(x)['text'])+[n.EOS] for x in Path(path).read_text().splitlines() if x.strip()]
def fingerprint(*paths):
    return hashlib.sha256(b''.join(hashlib.sha256(Path(p).read_bytes()).digest() for p in paths)).hexdigest()
def batches(rows,rng,b,ctx):
    seq=[]
    for _ in range(b):
        r=rng.choice(rows); start=rng.randrange(max(1,len(r)-ctx)); seq.append(r[start:start+ctx+1])
    length=max(len(r)-1 for r in seq)
    return torch.tensor([r[:-1]+[n.PAD]*(length-len(r)+1) for r in seq]),torch.tensor([r[1:]+[-100]*(length-len(r)+1) for r in seq])
@torch.no_grad()
def validate(m,rows):
    m.eval(); total=count=0
    for r in rows:
        r=r[:m.config['context']+1]; x=torch.tensor([r[:-1]]); y=torch.tensor([r[1:]])
        total+=float(torch.nn.functional.cross_entropy(m(x).flatten(0,1),y.flatten(),reduction='sum')); count+=y.numel()
    return total/count

def expand(path,context):
    old,c=n.load(path); cfg=dict(old.config); cfg['context']=context; m=n.Seth(**cfg); state=old.state_dict(); pos=state.pop('pos.weight'); m.load_state_dict(state,strict=False)
    with torch.no_grad(): m.pos.weight[:min(len(pos),context)].copy_(pos[:context])
    return m,c

def train(a):
    torch.set_num_threads(a.threads); torch.manual_seed(2026); rng=random.Random(2026)
    tr,va=records(a.corpus),records(a.validation); digest=fingerprint(a.corpus,a.validation); a.output.mkdir(parents=True,exist_ok=True); latest=a.output/'latest.pt'; best=a.output/'best.pt'
    if a.resume:
        m,c=n.load(latest)
        if c['corpus_sha256']!=digest or c['batch']!=a.batch: raise ValueError('Corpus or batch changed; create a new run directory')
        start=c['step']; rng.setstate(c['rng']); torch.set_rng_state(c['torch_rng']); opt=torch.optim.AdamW(m.parameters()); opt.load_state_dict(c['optimizer']); best_loss=c['best_loss']; lineage=c['lineage']
    else:
        if latest.exists() or best.exists(): raise FileExistsError('Run directory contains checkpoints; use --resume')
        m,c=expand(a.genesis,a.context); start=c['step']; lineage={'genesis_sha256':hashlib.sha256(a.genesis.read_bytes()).hexdigest(),'genesis_step':start}; opt=torch.optim.AdamW(m.parameters(),lr=a.lr); best_loss=float('inf')
    def checkpoint(step):
        nonlocal best_loss
        metric=validate(m,va); improve=metric<best_loss; best_loss=min(best_loss,metric)
        obj=dict(config=m.config,model=m.state_dict(),optimizer=opt.state_dict(),step=step,rng=rng.getstate(),torch_rng=torch.get_rng_state(),corpus_sha256=digest,batch=a.batch,validation_loss=metric,best_loss=best_loss,lineage=lineage)
        if improve:n.save(obj,best)
        n.save(obj,latest)
        if a.archive_every and step%a.archive_every==0:
            n.save(obj,a.output/f'step-{step}.pt')
            for p in sorted(a.output.glob('step-*.pt'),key=lambda p:int(p.stem.split('-')[1]))[:-3]:p.unlink()
        with (a.output/'metrics.jsonl').open('a') as f:f.write(json.dumps({'step':step,'validation_loss':metric,'best_loss':best_loss})+'\n')
        print(f'Step {step}: validation={metric:.4f}; best={best_loss:.4f}',flush=True)
    print(f'{sum(p.numel() for p in m.parameters()):,} parameters; context {m.config["context"]}; {len(tr)} training, {len(va)} validation records',flush=True)
    if not a.resume: checkpoint(start)
    stopped=False
    def stop(*_):
        nonlocal stopped; stopped=True
    signal.signal(signal.SIGTERM,stop); signal.signal(signal.SIGINT,stop)
    for step in range(start+1,start+a.steps+1):
        m.train(); opt.zero_grad(set_to_none=True); l=n.loss(m,*batches(tr,rng,a.batch,m.config['context'])); l.backward(); torch.nn.utils.clip_grad_norm_(m.parameters(),1.); opt.step()
        if step%a.every==0 or step==start+a.steps or stopped:checkpoint(step)
        if stopped:break

def main():
    p=argparse.ArgumentParser();p.add_argument('--genesis',type=Path,default=ROOT/'genesis.pt');p.add_argument('--corpus',type=Path,default=ROOT/'corpus.jsonl');p.add_argument('--validation',type=Path,default=ROOT/'validation.jsonl');p.add_argument('--output',type=Path,default=n.HOME/'development');p.add_argument('--resume',action='store_true')
    for k,v in [('steps',1000),('every',250),('archive-every',500),('batch',16),('context',192),('threads',4)]:p.add_argument('--'+k,type=int,default=v)
    p.add_argument('--lr',type=float,default=.0006);a=p.parse_args()
    if min(a.steps,a.every,a.batch,a.context,a.threads)<1 or a.archive_every<0 or a.lr<=0:p.error('Invalid training configuration')
    train(a)
if __name__=='__main__':main()
