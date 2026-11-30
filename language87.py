"""v87: original randomly initialized encoder-decoder with learned byte-pair tokens.
Separate encoding and cross-attention make the question available at every output
step. No external tokenizer, pretrained weights, or answer lookup at inference.
"""
import argparse,collections,json,random,re,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from dialogue84 import groups
from dialogue85 import answer,canonical,rank,passes,compact,ABSTAIN
from dialogue82 import UNKNOWN

PAD,BOS,EOS=0,1,2
BASE=3
LIMIT=160

class Tokenizer:
    def __init__(self,merges=()):
        self.merges=[tuple(x) for x in merges]
        self.bytes=[b"",b"",b""]+[bytes([i]) for i in range(256)]
        for a,b in self.merges:self.bytes.append(self.bytes[a]+self.bytes[b])
        self.index={p:BASE+256+i for i,p in enumerate(self.merges)}
    @staticmethod
    def merge(ids,pair,new):
        out=[];i=0
        while i<len(ids):
            if i+1<len(ids) and (ids[i],ids[i+1])==pair:out.append(new);i+=2
            else:out.append(ids[i]);i+=1
        return out
    @classmethod
    def train(cls,texts,n=192):
        rows=[list(b+BASE for b in s.encode("utf-8")) for s in texts]
        merges=[]
        for _ in range(n):
            counts=collections.Counter(p for r in rows for p in zip(r,r[1:]))
            if not counts:break
            pair,count=min(counts.items(),key=lambda z:(-z[1],z[0]))
            if count<2:break
            new=BASE+256+len(merges);merges.append(pair)
            rows=[cls.merge(r,pair,new) for r in rows]
        return cls(merges)
    def encode(self,s):
        ids=[b+BASE for b in s.encode("utf-8")]
        for i,p in enumerate(self.merges):ids=self.merge(ids,p,BASE+256+i)
        if len(ids)+2>LIMIT:raise ValueError("input exceeds token budget")
        return [BOS]+ids+[EOS]
    def decode(self,ids):
        return b"".join(self.bytes[i] for i in ids if i>=BASE).decode("utf-8",errors="replace")

def pad(rows):
    x=torch.full((len(rows),max(map(len,rows))),PAD,dtype=torch.long)
    for i,r in enumerate(rows):x[i,:len(r)]=torch.tensor(r)
    return x

class Brain(nn.Module):
    def __init__(self,vocab,dim=96):
        super().__init__()
        self.emb=nn.Embedding(vocab,dim,padding_idx=PAD)
        self.pos=nn.Embedding(LIMIT,dim)
        self.enc=nn.TransformerEncoder(nn.TransformerEncoderLayer(dim,4,dim*3,.1,batch_first=True,norm_first=True),2,enable_nested_tensor=False)
        self.dec=nn.TransformerDecoder(nn.TransformerDecoderLayer(dim,4,dim*3,.1,batch_first=True,norm_first=True),2)
        self.norm=nn.LayerNorm(dim)
        self.head=nn.Linear(dim,vocab,bias=False);self.head.weight=self.emb.weight
        self.dim=dim
    def embed(self,x):
        return self.emb(x)+self.pos(torch.arange(x.shape[1],device=x.device))
    def encode(self,x):
        mask=x==PAD
        return self.enc(self.embed(x),src_key_padding_mask=mask),mask
    def decode(self,y,h,mask):
        causal=torch.ones(y.shape[1],y.shape[1],dtype=torch.bool,device=y.device).triu(1)
        return self.head(self.norm(self.dec(self.embed(y),h,tgt_mask=causal,memory_key_padding_mask=mask)))
    def forward(self,x,y):
        h,mask=self.encode(x)
        return self.decode(y,h,mask)

@torch.inference_mode()
def generate(m,tok,prompts,limit=80):
    m.eval();out=[]
    for start in range(0,len(prompts),16):
        x=pad([tok.encode(p) for p in prompts[start:start+16]])
        h,mask=m.encode(x);n=len(x);y=torch.full((n,1),BOS,dtype=torch.long)
        live=torch.ones(n,dtype=torch.bool);rows=[[] for _ in range(n)]
        for _ in range(limit):
            logits=m.decode(y,h,mask)[:,-1].clone();logits[:,PAD]=logits[:,BOS]=-torch.inf
            z=logits.argmax(-1);z=torch.where(live,z,torch.full_like(z,EOS))
            for i,k in enumerate(z.tolist()):
                if live[i] and k!=EOS:rows[i].append(k)
            live &= z!=EOS
            y=torch.cat([y,z[:,None]],1)
            if not bool(live.any()):break
        out.extend(tok.decode(r).strip() for r in rows)
    return out

def evaluate(m,tok,rows):
    details=[];correct=wrong=unknown=abstained=0
    for (p,i),got in zip(rows,generate(m,tok,[p for p,_ in rows])):
        exact=canonical(got)==canonical(answer(i));refused=canonical(got)==canonical(ABSTAIN)
        correct+=int(i!=UNKNOWN and exact);wrong+=int(not exact and not refused)
        unknown+=int(i==UNKNOWN and refused);abstained+=int(refused)
        details.append(dict(prompt=p,expected=answer(i),answer=got,exact=exact))
    return dict(total=len(rows),supported=sum(i!=UNKNOWN for _,i in rows),unknown=sum(i==UNKNOWN for _,i in rows),
                correct_answers=correct,wrong_answers=wrong,unknown_rejected=unknown,abstained=abstained,details=details)

def losses(m,x,y):
    logits=m(x,y[:,:-1])
    labels=y[:,1:]
    l=F.cross_entropy(logits.transpose(1,2),labels,ignore_index=PAD,reduction="none")
    return l.sum(1)/(labels!=PAD).sum(1)

@torch.inference_mode()
def conditional(m,tok,rows):
    m.eval();rows=[(p,i) for p,i in rows if i!=UNKNOWN];d=[]
    for start in range(0,len(rows),16):
        r=rows[start:start+16];x=pad([tok.encode(p) for p,i in r])
        y=pad([tok.encode(answer(i)) for p,i in r])
        z=pad([tok.encode(answer((i+7)%UNKNOWN)) for p,i in r])
        d.extend((losses(m,x,z)-losses(m,x,y)).tolist())
    return dict(count=len(d),preferred=sum(v>0 for v in d),mean_margin=sum(d)/max(1,len(d)))

def main():
    p=argparse.ArgumentParser();p.add_argument("--steps",type=int,default=2500);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if not 100<=a.steps<=6000 or a.out.exists():p.error("invalid run")
    torch.set_num_threads(4);torch.manual_seed(8701);rng=random.Random(8701);started=time.monotonic()
    train,dev,old,history,fresh,blind=groups()
    # Fit tokenizer exclusively to training utterances and their target responses.
    tok=Tokenizer.train([p for p,i in train]+[answer(i) for i in range(UNKNOWN+1)])
    m=Brain(len(tok.bytes));opt=torch.optim.AdamW(m.parameters(),lr=.0006)
    by=collections.defaultdict(list)
    for p,i in train:by[i].append(tok.encode(p))
    targets={i:tok.encode(answer(i)) for i in range(UNKNOWN+1)}
    a.out.mkdir(parents=True);best=None;key=None;selected=0
    for step in range(1,a.steps+1):
        m.train()
        ids=[UNKNOWN]*8+[rng.randrange(UNKNOWN) for _ in range(24)];rng.shuffle(ids)
        x=pad([rng.choice(by[i]) for i in ids]);y=pad([targets[i] for i in ids])
        # Contrastive conditional loss against a mismatched answer.
        z=pad([targets[rng.choice([j for j in range(UNKNOWN+1) if j!=i])] for i in ids])
        opt.zero_grad(set_to_none=True);pos=losses(m,x,y);neg=losses(m,x,z)
        loss=pos.mean()+.12*F.relu(.4+pos-neg).mean()
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%100==0:print("STEP",step,float(loss.detach()),flush=True)
        if step%250==0 or step==a.steps:
            d=evaluate(m,tok,dev);k=rank(d)
            if key is None or k>key:
                key=k;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}
                torch.save(dict(weights=best,merges=tok.merges,dim=m.dim),a.out/"candidate.pt")
            print("DEV",step,json.dumps(compact(d)),flush=True)
    m.load_state_dict(best);results={k:evaluate(m,tok,v) for k,v in dict(dev=dev,old=old,history=history,fresh=fresh,blind=blind).items()}
    c=conditional(m,tok,blind)
    ck=torch.load(a.out/"candidate.pt",map_location="cpu",weights_only=True)
    t2=Tokenizer(ck["merges"]);m2=Brain(len(t2.bytes),ck["dim"]);m2.load_state_dict(ck["weights"],strict=True)
    if generate(m2,t2,[p for p,i in dev[:4]])!=generate(m,tok,[p for p,i in dev[:4]]):raise ValueError("checkpoint replay mismatch")
    report=dict(selected_step=selected,steps=a.steps,parameters=sum(p.numel() for p in m.parameters()),tokens=len(tok.bytes),
                results=results,conditional=c,research_gate=passes(results,c),seconds=time.monotonic()-started,
                scope="Original encoder-decoder, learned byte-pair tokenizer, autoregressive generation of authored training answers; prior evaluation retest, not unrestricted conversation.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(dict(report,results={k:compact(v) for k,v in results.items()})),flush=True)
if __name__=="__main__":main()
