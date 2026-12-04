"""Native completion-focused training with masked reference text and replay."""
import argparse, hashlib, json, random, signal, fcntl
from pathlib import Path
import torch
import native as n
import develop, hardware
ROOT=Path(__file__).resolve().parent

def records(path):
    result=[]
    for line in Path(path).read_text().splitlines():
        s=json.loads(line)['text']; idx=s.rfind('\n    return ')
        # Only paired examples are masked; ordinary code is replayed as before.
        paired=s.startswith(('def learn_','def valid_')) and s.count('\ndef ')==1 and idx>=0
        prefix=s[:idx+len('\n    return ')] if paired else ''
        ids=[n.BOS]+n.encode(s)+[n.EOS]; y=ids[1:]; mask=len(n.encode(prefix)); y=[-100]*mask+y[mask:]
        result.append((ids[:-1],y))
    if not result:raise ValueError('Empty dataset')
    return result

def batch(rows,rng,count,ctx):
    selected=[]
    for _ in range(count):
        x,y=rng.choice(rows);x=x[-ctx:];y=y[-ctx:];selected.append((x,y))
    length=max(len(x) for x,_ in selected)
    return torch.tensor([x+[n.PAD]*(length-len(x)) for x,y in selected]),torch.tensor([y+[-100]*(length-len(y)) for x,y in selected])

@torch.no_grad()
def evaluate(m,rows):
    m.eval(); total=0.; count=0
    for x,y in rows:
        x,y=x[-m.config['context']:],y[-m.config['context']:]; x=torch.tensor([x]);y=torch.tensor([y]);
        total+=float(torch.nn.functional.cross_entropy(m(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='sum'));count+=int((y!=-100).sum())
    return total/count

def train(a):
    a.output.mkdir(parents=True,exist_ok=True)
    with (a.output/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);_train(a)

def _train(a):
    torch.set_num_threads(a.threads);torch.manual_seed(382);rng=random.Random(382)
    tr,va=records(a.corpus),records(a.validation);digest=develop.fingerprint(a.corpus,a.validation)
    latest=a.output/'latest.pt';best=a.output/'best.pt'
    if a.resume:
        m,c=n.load(latest)
        if c['corpus_sha256']!=digest or c['batch']!=a.batch or c.get('objective')!='completion-v1':raise ValueError('Resume requires same dataset, objective and batch')
        start=c['step'];rng.setstate(c['rng']);torch.set_rng_state(c['torch_rng']);opt=torch.optim.AdamW(m.parameters());opt.load_state_dict(c['optimizer']);best_loss=c['best_loss'];lineage=c['lineage']
    else:
        if latest.exists() or best.exists():raise FileExistsError('Use --resume or new run directory')
        m,c=n.load(a.genesis);start=c['step'];opt=torch.optim.AdamW(m.parameters(),lr=a.lr);best_loss=float('inf');lineage={'genesis_sha256':hashlib.sha256(a.genesis.read_bytes()).hexdigest(),'genesis_step':start}
    def save(step):
        nonlocal best_loss
        v=evaluate(m,va);improved=v<best_loss;best_loss=min(v,best_loss)
        obj=dict(config=m.config,model=m.state_dict(),optimizer=opt.state_dict(),step=step,rng=rng.getstate(),torch_rng=torch.get_rng_state(),corpus_sha256=digest,batch=a.batch,validation_loss=v,best_loss=best_loss,lineage=lineage,objective='completion-v1')
        if improved:n.save(obj,best)
        n.save(obj,latest)
        if step%a.archive_every==0:
            n.save(obj,a.output/f'step-{step}.pt')
            for p in sorted(a.output.glob('step-*.pt'),key=lambda p:int(p.stem.split('-')[1]))[:-3]:p.unlink()
        with (a.output/'metrics.jsonl').open('a') as f:f.write(json.dumps({'step':step,'completion_validation_loss':v,'best_loss':best_loss})+'\n')
        print(f'Step {step}: completion validation={v:.4f}; best={best_loss:.4f}',flush=True)
    stopped=False
    def stop(*_):
        nonlocal stopped;stopped=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    if not a.resume:save(start)
    for step in range(start+1,start+a.steps+1):
        m.train();opt.zero_grad(set_to_none=True);l=n.loss(m,*batch(tr,rng,a.batch,m.config['context']));l.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1);opt.step()
        if stopped or step%a.every==0 or step==start+a.steps:save(step)
        if stopped:break

def main():
    p=argparse.ArgumentParser();p.add_argument('--genesis',type=Path,default=ROOT/'seed'/'latest.pt');p.add_argument('--corpus',type=Path,default=ROOT/'retrieval-train.jsonl');p.add_argument('--validation',type=Path,default=ROOT/'retrieval-validation.jsonl');p.add_argument('--output',type=Path,default=n.HOME/'development-v49');p.add_argument('--resume',action='store_true')
    for k,v in [('steps',1000),('every',250),('archive-every',500),('batch',24),('threads',min(4,hardware.inventory(n.HOME)['cpu_budget']))]:p.add_argument('--'+k,type=int,default=v)
    p.add_argument('--lr',type=float,default=.0005);a=p.parse_args()
    if min(a.steps,a.every,a.archive_every,a.batch,a.threads)<1 or a.lr<=0:p.error('Invalid training configuration')
    train(a)
if __name__=='__main__':main()
