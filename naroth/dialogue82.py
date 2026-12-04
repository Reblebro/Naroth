"""Train a native dialogue intent specialist with abstention.
Canonical answer selection is explicit; no generated free-form answer is claimed.
"""
import argparse,json,random,re,time
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from native_conversation68 import FAMILIES,HELD_OUT,SMOKE
from continue78 import MORE,DEV,FRESH,key
IDS=(0,1,2,3,4,5,7,9,11,16,20,25)
UNKNOWN=len(FAMILIES)
LENGTH=128
NEG_TRAIN=("open the browser","install the driver","delete a directory","what is the weather","find a hotel","play a song","write a poem","what is the time","calculate 123 times 456","run this program","book a flight","what is my password","tell me today's news","show me a picture","translate this sentence","turn on the lights","restart the computer","download this file","list my documents","search the internet")
NEG_DEV=("open my calendar","book a table","what's the forecast tomorrow","remove a file from my computer","play some music","send a text","make a picture","find my appointment")
NEG_TEST=("show me a map","can you run a terminal command","find a nearby restaurant","launch the game","what is the exchange rate","buy a laptop","turn off my computer","tell me the latest election result","retrieve a saved file","please draw a cat","could you download a movie","could you schedule a meeting")

def normalized(s):return re.sub(r"\s+"," ",key(s))
def encode(s):
    s=normalized(s)
    if not s or not s.isascii() or len(s)>LENGTH:raise ValueError("unsupported dialogue input")
    return [ord(c) for c in s]+[0]*(LENGTH-len(s))

def splits():
    dev=list(zip((p for p,_ in DEV),IDS))+[(p,UNKNOWN) for p in NEG_DEV]
    test=list(zip((p for p,_ in FRESH),IDS))+[(p,UNKNOWN) for p in NEG_TEST]
    historical=list(zip((p for p,_ in HELD_OUT),IDS))
    blocked={normalized(p) for p,_ in dev+test+historical}
    train={}
    def add(p,i):
        p=normalized(p)
        if p in blocked:return
        if p in train and train[p]!=i:raise ValueError("conflicting intent")
        train[p]=i
    for i,(prompts,_) in enumerate(FAMILIES):
        for p in prompts+MORE.get(i,[]):add(p,i)
    for p in NEG_TRAIN:add(p,UNKNOWN)
    return list(train.items()),dev,test,historical

class Dialogue(nn.Module):
    def __init__(self):
        super().__init__()
        self.emb=nn.Embedding(128,32,padding_idx=0)
        self.conv=nn.ModuleList([nn.Conv1d(32,64,k) for k in (3,5,7)])
        self.out=nn.Sequential(nn.Linear(192,128),nn.GELU(),nn.Dropout(.1),nn.Linear(128,UNKNOWN+1))
    def forward(self,x):
        z=self.emb(x).transpose(1,2)
        return self.out(torch.cat([F.gelu(c(z)).amax(dim=2) for c in self.conv],dim=1))

def tensors(rows):return torch.tensor([encode(p) for p,_ in rows]),torch.tensor([i for _,i in rows])

@torch.inference_mode()
def predict(m,rows):
    m.eval();x,y=tensors(rows);v,i=m(x).softmax(-1).topk(2,dim=-1)
    return [{"prompt":p,"expected":label,"predicted":int(pred[0]),"confidence":float(q[0]),"margin":float(q[0]-q[1])}
            for (p,label),pred,q in zip(rows,i,v)]
def accepted(r,threshold,margin):
    return r["predicted"]!=UNKNOWN and r["confidence"]>=threshold and r["margin"]>=margin
def metrics(rows,threshold,margin):
    supported=[r for r in rows if r["expected"]!=UNKNOWN];unknown=[r for r in rows if r["expected"]==UNKNOWN]
    taken=[r for r in rows if accepted(r,threshold,margin)]
    correct=sum(r["predicted"]==r["expected"] for r in taken)
    wrong=len(taken)-correct
    return {"raw_correct":sum(r["predicted"]==r["expected"] for r in rows),"total":len(rows),
            "supported":len(supported),"unknown":len(unknown),"correct_answers":correct,
            "wrong_answers":wrong,"unknown_rejected":sum(not accepted(r,threshold,margin) for r in unknown),
            "accepted":len(taken),"abstained":len(rows)-len(taken)}
def calibrate(rows):
    # Calibrate exclusively on development data. Rejecting everything remains
    # a possible outcome; test coverage is reported, never hidden.
    candidates=[]
    for t in (.45,.55,.65,.75,.85,.9,.95,1.01):
        for margin in (.05,.15,.25,.4):
            m=metrics(rows,t,margin)
            if m["wrong_answers"]==0:candidates.append((m["correct_answers"],-t,-margin,t,margin))
    return max(candidates)[-2:]
def main():
    p=argparse.ArgumentParser();p.add_argument("--steps",type=int,default=2000);p.add_argument("--out",type=Path,default=Path("runs82"));a=p.parse_args()
    if not 100<=a.steps<=5000 or a.out.exists():p.error("invalid training budget")
    torch.set_num_threads(2);torch.manual_seed(82);rng=random.Random(8201)
    train,dev,test,old=splits();m=Dialogue();x,y=tensors(train);opt=torch.optim.AdamW(m.parameters(),lr=.0015)
    base=predict(m,test);best=None;best_key=(-1,-1);started=time.monotonic()
    for step in range(1,a.steps+1):
        m.train();ids=[rng.randrange(len(train)) for _ in range(48)]
        opt.zero_grad(set_to_none=True);loss=F.cross_entropy(m(x[ids]),y[ids])
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%100==0 or step==a.steps:
            rows=predict(m,dev);t,margin=calibrate(rows);d=metrics(rows,t,margin)
            k=(d["correct_answers"],d["raw_correct"])
            if k>best_key:
                best_key=k;best={k:v.detach().clone() for k,v in m.state_dict().items()};selected=step
            print("STEP",step,"dev",json.dumps(d),flush=True)
    m.load_state_dict(best)
    dp=predict(m,dev);threshold,margin=calibrate(dp)
    tp=predict(m,test);op=predict(m,old)
    d=metrics(dp,threshold,margin);t=metrics(tp,threshold,margin);o=metrics(op,threshold,margin)
    passed=t["correct_answers"]>=8 and t["wrong_answers"]==0 and t["unknown_rejected"]==len(NEG_TEST)
    report={"parameters":sum(v.numel() for v in m.parameters()),"steps":a.steps,"selected_step":selected,"training_prompts":len(train),
            "baseline_raw":sum(r["expected"]==r["predicted"] for r in base),"threshold":threshold,"margin":margin,
            "dev":d,"test":t,"historical":o,"test_details":tp,"research_gate":passed,"seconds":time.monotonic()-started,
            "scope":"Native neural intent classifier selects authored answers from 30 known families or abstains. Exact novel wording evaluation; not unrestricted conversational generation."}
    a.out.mkdir();torch.save(m.state_dict(),a.out/"dialogue.pt");(a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps({k:v for k,v in report.items() if k!="test_details"}),flush=True)
if __name__=="__main__":main()
