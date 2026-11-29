"""Exact causal KV reuse for the native model; rebuild on positional rollover."""
import torch
from torch.nn import functional as F

class Decoder:
    def __init__(self, model):
        self.model=model; self.cache=[]; self.length=0
    @torch.inference_mode()
    def logits(self, ids):
        # Input is either the whole window (reset) or the next single byte.
        m=self.model; device=m.emb.weight.device
        x=m.emb(torch.tensor([ids],device=device))+m.pos(torch.arange(self.length,self.length+len(ids),device=device))
        if self.length and len(ids)!=1:raise ValueError('Incremental input must have length one')
        if self.length+len(ids)>m.config['context']:raise ValueError('Context overflow')
        new=[]
        for i,b in enumerate(m.blocks):
            n,t,d=x.shape
            q,k,v=b.qkv(b.n1(x)).reshape(n,t,3,b.h,d//b.h).permute(2,0,3,1,4).unbind(0)
            if self.length:
                oldk,oldv=self.cache[i]; k=torch.cat((oldk,k),dim=2);v=torch.cat((oldv,v),dim=2)
            # One new query may attend to the whole cached prefix. For a full
            # prompt, apply the ordinary causal mask.
            att=F.scaled_dot_product_attention(q,k,v,is_causal=not self.length)
            x=x+b.out(att.transpose(1,2).reshape(n,t,d));x=x+b.ff(b.n2(x));new.append((k,v))
        self.cache=new;self.length+=len(ids)
        return m.head(m.norm(x))[0,-1]
    def reset(self):
        self.cache=[];self.length=0

@torch.inference_mode()
def generate(model,prompt,n=100,temp=0.):
    from native import BOS,EOS,PAD,encode,decode
    model.eval();ids=[BOS]+encode(prompt);new=[];ctx=model.config['context'];d=Decoder(model)
    for _ in range(n):
        if not d.length or d.length>=ctx:
            d.reset();z=d.logits(ids[-ctx:]).clone()
        else:z=d.logits(ids[-1:]).clone()
        z[PAD]=z[BOS]=-float('inf')
        if temp<=0:a=int(z.argmax())
        else:
            v,i=z.topk(20);a=int(i[torch.multinomial((v/temp).softmax(0),1)])
        if a==EOS:break
        ids.append(a);new.append(a)
    return decode(new)
