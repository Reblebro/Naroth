"""Native neural digit-transition specialist. Controller composes learned predictions."""
import argparse,json,random,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
class Brain(nn.Module):
 def __init__(self):
  super().__init__();self.net=nn.Sequential(nn.Linear(33,128),nn.GELU(),nn.Linear(128,128),nn.GELU(),nn.Linear(128,100))
 def forward(self,x):return self.net(torch.cat([F.one_hot(x[:,i],n) for i,n in enumerate((3,10,10,10))],1).float())
def facts():
 x=[];y=[]
 for op in range(3):
  for a in range(10):
   for b in range(10):
    for c in range(10 if op==2 else 2):
     v=a+b+c if op==0 else a-b-c if op==1 else a*b+c
     x.append([op,a,b,c]);y.append(10*(int(v<0) if op==1 else v//10)+v%10)
 return torch.tensor(x),torch.tensor(y)
@torch.inference_mode()
def table(m):
 x,y=facts();z=m(x).argmax(1);return {tuple(a):divmod(b,10) for a,b in zip(x.tolist(),z.tolist())},int((z==y).sum()),len(y)
class Compose:
 def __init__(self,t):self.t=t;self.calls=0
 def digit(self,op,a,b,c):self.calls+=1;return self.t[op,a,b,c]
 def magnitude(self,a,b,op):
  x=list(map(int,reversed(str(a))));y=list(map(int,reversed(str(b))));out=[];carry=0
  for i in range(max(len(x),len(y))):
   carry,d=self.digit(op,x[i] if i<len(x) else 0,y[i] if i<len(y) else 0,carry);out.append(str(d))
  if op==0 and carry:out.append(str(carry))
  if op==1 and carry:raise ValueError('unexpected final borrow')
  return int(''.join(reversed(out)))
 def add(self,a,b):
  if (a<0)==(b<0):
   v=self.magnitude(abs(a),abs(b),0);return -v if a<0 else v
  if abs(a)>=abs(b):
   v=self.magnitude(abs(a),abs(b),1);return -v if a<0 else v
  v=self.magnitude(abs(b),abs(a),1);return -v if b<0 else v
 def mul(self,a,b):
  x=list(map(int,reversed(str(abs(a)))));total=0
  for j,k in enumerate(reversed(str(abs(b)))):
   carry=0;out=[]
   for d in x:
    carry,r=self.digit(2,d,int(k),carry);out.append(str(r))
   if carry:out.append(str(carry))
   total=self.add(total,int(''.join(reversed(out))+'0'*j))
  return -total if (a<0)!=(b<0) else total
 def execute(self,a,ops):
  if type(a)!=int or abs(a)>10**12 or len(ops)>32 or any(type(op)!=int or op not in (0,1,2) or type(b)!=int or abs(b)>10**12 for op,b in ops):
   raise ValueError("bounded integer operation sequence required")
  values=[]
  for op,b in ops:
   a=self.add(a,b) if op==0 else self.add(a,-b) if op==1 else self.mul(a,b);values.append(a)
  return values
def evaluate(t,seed=7602,n=200):
 rng=random.Random(seed);c=Compose(t);scores={}
 for length in (1,3,5,10):
  good=final=0
  for _ in range(n):
   a=rng.randint(-99999,99999);ops=[(rng.randrange(3),rng.randint(-99,99)) for _ in range(length)];v=a;expected=[]
   for op,b in ops:
    v=v+b if op==0 else v-b if op==1 else v*b;expected.append(v)
   try:got=c.execute(a,ops)
   except (ValueError,KeyError):continue
   good+=got==expected;final+=got[-1]==expected[-1]
  scores[str(length)]={'exact_trace':good,'final':final,'total':n}
 return {'scores':scores,'neural_transitions':c.calls}
def main():
 p=argparse.ArgumentParser();p.add_argument('--steps',type=int,default=2500);p.add_argument('--threads',type=int,default=4);p.add_argument('--out',type=Path,default=Path('neural76-output'));a=p.parse_args()
 if not 1<=a.steps<=10000 or not 1<=a.threads<=8 or a.out.exists():p.error("invalid training budget or existing output")
 torch.set_num_threads(a.threads);torch.manual_seed(76);m=Brain();x,y=facts();opt=torch.optim.AdamW(m.parameters(),lr=.003);rng=torch.Generator().manual_seed(7601);started=time.monotonic();t,initial,total=table(m);baseline=evaluate(t)
 for step in range(1,a.steps+1):
  ids=torch.randint(len(x),(256,),generator=rng);opt.zero_grad(set_to_none=True);loss=F.cross_entropy(m(x[ids]),y[ids]);loss.backward();opt.step()
  if step%100==0 or step==a.steps:
   t,correct,total=table(m);print('STEP',step,correct,total,flush=True)
   if correct==total:break
 t,correct,total=table(m);r={'parameters':sum(p.numel() for p in m.parameters()),'steps':step,'primitive_initial':initial,'primitive_correct':correct,'primitive_total':total,'baseline':baseline,'evaluation':evaluate(t),'seconds':time.monotonic()-started,'scope':'All elementary digit facts trained; unseen signed multi-digit compositions tested. Deterministic controller plus learned transitions, not free-form language-model reasoning.'}
 a.out.mkdir(parents=True,exist_ok=True);torch.save(m.state_dict(),a.out/'digit-brain.pt');(a.out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print('RESULT',json.dumps(r),flush=True)
 restored=Brain();restored.load_state_dict(torch.load(a.out/'digit-brain.pt',weights_only=True));rt,rc,rtotal=table(restored)
 if rt!=t or rc!=rtotal or any(v['exact_trace']!=v['total'] for v in r['evaluation']['scores'].values()):raise SystemExit('specialist verification gate failed')
if __name__=='__main__':main()
