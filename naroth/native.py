#!/usr/bin/env python3
"""An original, small byte-level language model. No pretrained weights or API."""
import contextlib, argparse, hashlib, json, os, random, sqlite3, stat, tempfile
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
ROOT=Path(__file__).resolve().parent
from settings import HOME
PAD,BOS,EOS=256,257,258
VOCAB=259

def encode(s): return list(s.encode('utf-8'))
def decode(ids): return bytes(i for i in ids if 0<=i<256).decode('utf-8',errors='replace')

class Block(nn.Module):
    def __init__(self,d,h):
        super().__init__(); self.h=h; self.n1=nn.LayerNorm(d); self.qkv=nn.Linear(d,3*d,bias=False); self.out=nn.Linear(d,d,bias=False); self.n2=nn.LayerNorm(d); self.ff=nn.Sequential(nn.Linear(d,4*d),nn.GELU(),nn.Linear(4*d,d))
    def forward(self,x):
        b,t,d=x.shape
        q,k,v=self.qkv(self.n1(x)).reshape(b,t,3,self.h,d//self.h).permute(2,0,3,1,4).unbind(0)
        x=x+self.out(F.scaled_dot_product_attention(q,k,v,is_causal=True).transpose(1,2).reshape(b,t,d))
        return x+self.ff(self.n2(x))
class Seth(nn.Module):
    def __init__(self,context=96,dim=96,heads=4,layers=2):
        super().__init__(); self.config=dict(context=context,dim=dim,heads=heads,layers=layers)
        self.emb=nn.Embedding(VOCAB,dim); self.pos=nn.Embedding(context,dim); self.blocks=nn.Sequential(*(Block(dim,heads) for _ in range(layers))); self.norm=nn.LayerNorm(dim); self.head=nn.Linear(dim,VOCAB,bias=False); self.head.weight=self.emb.weight
        for m in self.modules():
            if isinstance(m,(nn.Linear,nn.Embedding)): nn.init.normal_(m.weight,std=.02)
            if isinstance(m,nn.Linear) and m.bias is not None: nn.init.zeros_(m.bias)
    def forward(self,x): return self.head(self.norm(self.blocks(self.emb(x)+self.pos(torch.arange(x.shape[1],device=x.device)))))
    def last_logits(self,x):
        h=self.blocks(self.emb(x)+self.pos(torch.arange(x.shape[1],device=x.device)))
        return self.head(self.norm(h[:,-1]))
    @torch.inference_mode()
    def generate(self,prompt,n=100,temp=0.):
        if getattr(self,"decode_backend","baseline")=="cached" and temp<=0:
            from fast_decode import generate
            return generate(self,prompt,n,temp)
        return self.generate_baseline(prompt,n,temp)
    @torch.inference_mode()
    def generate_baseline(self,prompt,n=100,temp=0.):
        self.eval(); ids=[BOS]+encode(prompt); new=[]
        for _ in range(n):
            z=self(torch.tensor([ids[-self.config['context']:]]))[0,-1].clone(); z[PAD]=z[BOS]=-float('inf')
            if temp<=0: a=int(z.argmax())
            else:
                v,i=z.topk(20); a=int(i[torch.multinomial((v/temp).softmax(0),1)])
            if a==EOS: break
            ids.append(a); new.append(a)
        return decode(new)
def save(obj,path):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.checkpoint-'); os.close(fd)
    try:
        with open(tmp,"wb") as f: torch.save(obj,f)
        with open(tmp,'rb') as f: os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def load(path):
    c=torch.load(path,map_location='cpu',weights_only=True); m=Seth(**c['config']); m.load_state_dict(c['model']); return m,c
def corpus(path):
    raw=Path(path).read_bytes(); rows=[[BOS]+encode(json.loads(s)['text'])+[EOS] for s in raw.decode().splitlines() if s.strip()]
    if len(rows)<10: raise ValueError('At least 10 records required')
    random.Random(7331).shuffle(rows); k=max(1,len(rows)//10); return rows[k:],rows[:k],hashlib.sha256(raw).hexdigest()
def batch(rows,rng,n,ctx):
    xs=[]; ys=[]
    for _ in range(n):
        r=rng.choice(rows); start=rng.randrange(max(1,len(r)-ctx)); r=r[start:start+ctx+1]; x=r[:-1]; y=r[1:]; p=ctx-len(x); xs.append(x+[PAD]*p); ys.append(y+[-100]*p)
    return torch.tensor(xs),torch.tensor(ys)
def loss(m,x,y): return F.cross_entropy(m(x).flatten(0,1),y.flatten(),ignore_index=-100)
@torch.no_grad()
def evaluate(m,rows):
    m.eval(); rng=random.Random(191); return sum(float(loss(m,*batch(rows,rng,12,m.config['context']))) for _ in range(6))/6
def train(a):
    torch.set_num_threads(a.threads); torch.manual_seed(42); rng=random.Random(42); tr,va,digest=corpus(a.corpus)
    if a.resume:
        m,c=load(a.output); start=c['step']; rng.setstate(c['rng']); torch.set_rng_state(c['torch_rng']); opt=torch.optim.AdamW(m.parameters()); opt.load_state_dict(c['optimizer'])
        if c['corpus_sha256']!=digest or c['batch']!=a.batch: raise ValueError('Resume requires unchanged corpus and batch size')
    else:
        if a.output.exists(): raise FileExistsError('Use --resume or a new output path')
        m=Seth(a.context,a.dim,a.heads,a.layers); start=0; opt=torch.optim.AdamW(m.parameters(),lr=.001)
    def checkpoint(step,metric): save(dict(config=m.config,model=m.state_dict(),optimizer=opt.state_dict(),step=step,rng=rng.getstate(),torch_rng=torch.get_rng_state(),corpus_sha256=digest,batch=a.batch,validation_loss=metric),a.output)
    metric=evaluate(m,va); print(f'Parameters: {sum(p.numel() for p in m.parameters()):,}; train records: {len(tr)}; validation records: {len(va)}; start step {start}: validation {metric:.4f}',flush=True)
    if not a.resume: checkpoint(0,metric)
    try:
        for step in range(start+1,start+a.steps+1):
            m.train(); opt.zero_grad(set_to_none=True); l=loss(m,*batch(tr,rng,a.batch,m.config['context'])); l.backward(); nn.utils.clip_grad_norm_(m.parameters(),1.); opt.step()
            if step%a.every==0 or step==start+a.steps:
                metric=evaluate(m,va); checkpoint(step,metric); print(f'Step {step}: train {float(l.detach()):.4f}; validation {metric:.4f}',flush=True)
    except KeyboardInterrupt: print('Stopped. Last periodic checkpoint remains available.')
def db_open(path):
    path=Path(path)
    if path.is_symlink(): raise ValueError('unexpected symlink database')
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if path.exists():
        info=path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise ValueError('database must be owner-only')
    else:
        fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600);os.close(fd)
    db=sqlite3.connect(path); os.chmod(path,0o600); db.execute('CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, topic TEXT, body TEXT, evidence TEXT, digest TEXT UNIQUE, created TEXT DEFAULT CURRENT_TIMESTAMP)'); return db
def remember(path,topic,body,evidence):
    digest=hashlib.sha256(json.dumps([topic,body,evidence]).encode()).hexdigest()
    with contextlib.closing(db_open(path)) as db, db:
        db.execute('INSERT OR IGNORE INTO notes(topic,body,evidence,digest) VALUES(?,?,?,?)',(topic,body,evidence,digest)); return db.execute('SELECT id FROM notes WHERE digest=?',(digest,)).fetchone()[0]
def recall(path,q):
    with contextlib.closing(db_open(path)) as db, db: return db.execute("SELECT id,topic,body,evidence FROM notes WHERE instr(lower(topic||' '||body||' '||evidence),lower(?))>0 ORDER BY id DESC LIMIT 20",(q,)).fetchall()
def main():
    p=argparse.ArgumentParser(); s=p.add_subparsers(dest='cmd',required=True); t=s.add_parser('train'); t.add_argument('--corpus',type=Path,default=ROOT/'corpus.jsonl'); t.add_argument('--output',type=Path,default=HOME/'development-v49'/'best.pt'); t.add_argument('--resume',action='store_true')
    for k,v in [('steps',400),('every',100),('batch',12),('context',96),('dim',96),('heads',4),('layers',2),('threads',4)]: t.add_argument('--'+k,type=int,default=v)
    g=s.add_parser('complete'); g.add_argument('prompt'); g.add_argument('--tokens',type=int,default=100); g.add_argument('--temperature',type=float,default=0.); g.add_argument('--model',type=Path,default=HOME/'development-v49'/'best.pt'); i=s.add_parser('info'); i.add_argument('--model',type=Path,default=HOME/'development-v49'/'best.pt'); r=s.add_parser('remember'); r.add_argument('topic'); r.add_argument('body'); r.add_argument('--evidence',default='manual'); f=s.add_parser('recall'); f.add_argument('query'); a=p.parse_args()
    if a.cmd=='train':
        if min(a.steps,a.every,a.batch,a.context,a.dim,a.heads,a.layers,a.threads)<1 or a.dim%a.heads: p.error('Invalid model or training dimensions')
        train(a)
    elif a.cmd=='complete':
        from runtime_profile import load_for_inference
        m,_=load_for_inference(a.model); print(m.generate(a.prompt,a.tokens,a.temperature))
    elif a.cmd=='info':
        m,c=load(a.model); print(json.dumps(dict(parameters=sum(p.numel() for p in m.parameters()),config=m.config,step=c['step'],validation_loss=c['validation_loss']),indent=2))
    elif a.cmd=='remember': print(remember(HOME/'waypoints.sqlite',a.topic,a.body,a.evidence))
    elif a.cmd=='recall': print(json.dumps(recall(HOME/'waypoints.sqlite',a.query),indent=2))
if __name__=='__main__': main()
