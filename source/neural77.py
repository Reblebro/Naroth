"""Learn operation selection from controlled English; keep execution separate."""
import argparse, json, random, re, time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
# Templates are divided by wording, not randomly split copies of one phrase.
TRAIN=(
 ('add {n}','add {n} to the current value','increase by {n}','plus {n}','raise the total by {n}','sum with {n}','add in {n}','increase the number by {n}'),
 ('subtract {n}','subtract {n} from the current value','decrease by {n}','minus {n}','reduce the total by {n}','deduct {n}','take away {n}','lower by {n}'),
 ('multiply by {n}','multiply the current value by {n}','times {n}','scale by {n}','take the product with {n}','multiply the number by {n}','scale the total by {n}','times the number by {n}'),
 ('divide by {n}','divide the current value by {n}','split into {n} equal parts','divide the number by {n}','find the quotient with {n}','share among {n} groups','divide the total by {n}','divide into {n} pieces'),
 ('describe {n}','print {n}','compare to {n}','remember {n}','replace with {n}','look up {n}','write {n}','ignore {n}','do not add {n}','do not subtract {n}','do not multiply by {n}','do not divide by {n}'))
DEV=(('add another {n}','increase the result by {n}'),('subtract another {n}','decrease the result by {n}'),('multiply the result by {n}','scale the result by {n}'),('divide the result by {n}','split into {n} groups'),('do not increase by {n}','show {n}'))
TEST=(('please add {n} to the running total','increase the running value by {n}','add {n} to the result'),('please subtract {n} from the running total','decrease the running value by {n}','deduct {n} from the result'),('please multiply the running total by {n}','scale the running value by {n}','multiply the result by {n} times'),('please divide the running total by {n}','divide the running value by {n}','split the result into {n} equal parts'),('please do not add {n}','do not scale by {n}','display the value {n}'))
NAMES=('add','subtract','multiply','divide','unsupported')
VOCAB=128; LENGTH=96

def normalize(s):
 return re.sub(r'\s+',' ',re.sub(r'[-+]?\d+','0',s.lower().strip()))
def encode(s):
 s=normalize(s)
 if not s.isascii() or len(s)>LENGTH: raise ValueError('unsupported input length or encoding')
 return [ord(c) for c in s]+[0]*(LENGTH-len(s))
class Router(nn.Module):
 def __init__(self):
  super().__init__();self.emb=nn.Embedding(VOCAB,24,padding_idx=0)
  self.conv=nn.ModuleList([nn.Conv1d(24,48,k) for k in (3,5,7)])
  self.out=nn.Sequential(nn.Linear(144,64),nn.GELU(),nn.Linear(64,5))
 def forward(self,x):
  z=self.emb(x).transpose(1,2)
  return self.out(torch.cat([F.gelu(c(z)).amax(dim=2) for c in self.conv],1))
def dataset(templates):
 texts=[];labels=[]
 for label,phrases in enumerate(templates):
  for phrase in phrases:
   texts.append(phrase.format(n=17));labels.append(label)
 return texts,torch.tensor([encode(p) for p in texts]),torch.tensor(labels)
@torch.inference_mode()
def evaluate(m,templates):
 texts,x,y=dataset(templates);prob=m(x).softmax(-1);conf,pred=prob.max(-1)
 return {'correct':int((pred==y).sum()),'total':len(y),'examples':[{'text':s,'expected':NAMES[t],'prediction':NAMES[p],'confidence':float(c)} for s,t,p,c in zip(texts,y,pred,conf)]}
def train(steps,out):
 torch.set_num_threads(2);torch.manual_seed(77);rng=random.Random(7701);m=Router();opt=torch.optim.AdamW(m.parameters(),lr=.002)
 base=evaluate(m,TEST);_,x,y=dataset(TRAIN);best=None;key=(-1,);started=time.monotonic()
 for step in range(1,steps+1):
  ids=[rng.randrange(len(x)) for _ in range(32)];opt.zero_grad(set_to_none=True);loss=F.cross_entropy(m(x[ids]),y[ids]);loss.backward();opt.step()
  if step%50==0 or step==steps:
   dev=evaluate(m,DEV);tr=evaluate(m,TRAIN);score=(dev['correct'],tr['correct'],-float(loss.detach()))
   if score>key:key=score;best={k:v.detach().clone() for k,v in m.state_dict().items()};selected=step
   if step%200==0 or step==steps:print('STEP',step,'train',tr['correct'],'/',tr['total'],'dev',dev['correct'],'/',dev['total'],flush=True)
 m.load_state_dict(best);test=evaluate(m,TEST);train=evaluate(m,TRAIN);dev=evaluate(m,DEV)
 report={'parameters':sum(p.numel() for p in m.parameters()),'steps':steps,'selected_step':selected,'baseline':base,'train':train,'dev':dev,'test':test,'seconds':time.monotonic()-started,'scope':'Controlled single-operation English template classification. Number extraction and arithmetic execution are not learned by this classifier. Held-out wording, not unrestricted English.'}
 out.mkdir(parents=True,exist_ok=False);torch.save(m.state_dict(),out/'router.pt');(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('RESULT',json.dumps({k:report[k] for k in ('parameters','steps','selected_step','seconds')}), 'train',train['correct'],'/',train['total'],'dev',dev['correct'],'/',dev['total'],'test',test['correct'],'/',test['total'],flush=True)
 for r in test['examples']:
  if r['expected']!=r['prediction']:print('MISS',r,flush=True)
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--steps',type=int,default=1000);p.add_argument('--out',type=Path,default=Path('neural77-output'));a=p.parse_args()
 if not 50<=a.steps<=5000:p.error('invalid steps')
 train(a.steps,a.out)
