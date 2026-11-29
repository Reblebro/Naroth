"""Response-focused training on existing synthetic code data."""
import argparse,json,random,time,hashlib,fcntl,signal,contextlib
from pathlib import Path
import torch
import native,focus
from torch.nn import functional as F
ROOT=Path(__file__).parent

def masked_records(path):
    out=[]
    for line in Path(path).read_text().splitlines():
        s=json.loads(line)['text']; idx=s.rfind('\n    return ')
        if idx<0: continue
        prefix=len(native.encode(s[:idx+len('\n    return ')]))
        ids=[native.BOS]+native.encode(s)+[native.EOS]; y=ids[1:]
        out.append((ids[:-1],[-100]*prefix+y[prefix:]))
    return out

def selective_loss(m,x,y):
    h=m.norm(m.blocks(m.emb(x)+m.pos(torch.arange(x.shape[1],device=x.device))))
    mask=y!=-100
    return F.cross_entropy(m.head(h[mask]),y[mask])

def fingerprint():
    h=hashlib.sha256()
    for name in ('retrieval-train.jsonl','retrieval-validation.jsonl','copy-validation.jsonl'):
        h.update(name.encode());h.update((ROOT/name).read_bytes())
    return h.hexdigest()

def train(a):
    a.output.mkdir(parents=True,exist_ok=True)
    with (a.output/'.balanced.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        _train(a)

def _train(a):
    torch.set_num_threads(a.threads);torch.manual_seed(2010);rng=random.Random(2010)
    digest=fingerprint(); latest=a.output/'latest.pt'
    if a.resume:
        m,c=native.load(latest)
        if c.get('objective')!='balanced-v1' or c.get('corpus_sha256')!=digest or c.get('batch')!=a.batch:raise ValueError('Resume requires matching balanced curriculum and batch')
        opt=torch.optim.AdamW(m.parameters());opt.load_state_dict(c['optimizer']);rng.setstate(c['rng']);torch.set_rng_state(c['torch_rng']);lineage=c['lineage']
    else:
        if latest.exists():raise FileExistsError('Use --resume or choose a different output directory')
        m,c=native.load(a.model);opt=torch.optim.AdamW(m.parameters(),lr=a.lr);lineage={'sha256':hashlib.sha256(a.model.read_bytes()).hexdigest(),'step':c['step']}
    rows=masked_records(ROOT/'retrieval-train.jsonl');paired=[r for r in rows if native.decode(r[0]).count('\ndef ')==1];plain=[r for r in rows if native.decode(r[0]).count('\ndef ')==0]
    val1=masked_records(ROOT/'retrieval-validation.jsonl');val2=masked_records(ROOT/'copy-validation.jsonl')
    def evaluate(rows):
        m.eval()
        with torch.no_grad():
            return sum(float(selective_loss(m,*focus.batch(rows,random.Random(i+401),a.batch,m.config['context']))) for i in range(8))/8
    def save(step):
        r=dict(step=step,paired_loss=evaluate(val1),plain_loss=evaluate(val2)); print(json.dumps(r),flush=True)
        obj=dict(config=m.config,model=m.state_dict(),optimizer=opt.state_dict(),step=step,validation_loss=(r['paired_loss']+r['plain_loss'])/2,objective='balanced-v1',lineage=lineage,corpus_sha256=digest,batch=a.batch,rng=rng.getstate(),torch_rng=torch.get_rng_state())
        native.save(obj,a.output/f'step-{step}.pt');native.save(obj,latest)
        for path in sorted(a.output.glob('step-*.pt'),key=lambda p:int(p.stem.split('-')[1]))[:-4]:path.unlink()
        with (a.output/'metrics.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
    stopped=False
    def stop(*_):
        nonlocal stopped;stopped=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    if not a.resume:save(c['step'])
    start=time.monotonic()
    for i in range(1,a.steps+1):
        m.train();opt.zero_grad(set_to_none=True)
        pool=rng.sample(paired,a.batch)+rng.sample(plain,a.batch)
        x,y=focus.batch(pool,rng,a.batch,m.config['context']);l=selective_loss(m,x,y);l.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1);opt.step()
        if i%a.every==0 or i==a.steps or stopped:save(c['step']+i)
        if stopped:break
    print('seconds',time.monotonic()-start,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,default=native.HOME/'development-v49'/'best.pt');p.add_argument('--output',type=Path,default=native.HOME/'development-v49');p.add_argument('--resume',action='store_true');p.add_argument('--steps',type=int,default=600);p.add_argument('--every',type=int,default=150);p.add_argument('--threads',type=int,default=2);p.add_argument('--batch',type=int,default=24);p.add_argument('--lr',type=float,default=.0002);a=p.parse_args()
    if min(a.steps,a.every,a.threads,a.batch)<1 or a.lr<=0:p.error('Positive configuration required')
    train(a)
