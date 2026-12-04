"""Native transfer curriculum: longer traces and conditional state transitions."""
import argparse,hashlib,json,random,time
from pathlib import Path
import torch,native
from native_growth73 import grow,check_identity,row,pack,count
from native_conversation68 import code_rows,score
from parallel_train75 import split,evaluate,compact,batch_reasoning
from continue78 import language_rows,DEV,FRESH,accuracy

def problem(rng,kind):
    a=rng.randrange(0,20);v=a;parts=[f"Start {a}."];values=[]
    n=kind if kind in (4,5,6) else rng.randrange(2,5)
    for i in range(n):
        b=rng.randrange(1,10)
        op=rng.randrange(3)
        if kind==7 and (i==n-1 or rng.random()<.35):
            threshold=rng.randrange(-5,30);c=rng.randrange(1,10)
            parts.append(f"If value > {threshold}, add {b}; else subtract {c}.")
            v=v+b if v>threshold else v-c
        elif op==0:
            parts.append(f"Add {b}.");v+=b
        elif op==1:
            parts.append(f"Subtract {b}.");v-=b
        else:
            b=rng.randrange(2,5);parts.append(f"Multiply by {b}.");v*=b
        values.append(v)
    return " ".join(parts)+" Trace:"," "+", ".join(map(str,values))+"."

def suite(seed,n,exclude=()):
    rng=random.Random(seed);seen=set(exclude);rows=[]
    for kind in (4,5,6,7):
        found=0
        while found<n:
            p,a=problem(rng,kind)
            if p not in seen:rows.append((kind,p,a));seen.add(p);found+=1
    return rows

def datasets():
    dev=suite(7902,24)
    test=suite(7903,48,[p for _,p,_ in dev])
    return dev,test

def batch_new(rng,n,ctx,blocked,fraction):
    weights=(8,1,0,1) if fraction<.2 else (4,3,1,2) if fraction<.5 else (2,3,3,4)
    rows=[]
    while len(rows)<n:
        k=rng.choices((4,5,6,7),weights=weights,k=1)[0];p,a=problem(rng,k)
        if p not in blocked:rows.append(row(p,a,ctx))
    return rows

@torch.inference_mode()
def assess(m,cases):
    m.eval();m.decode_backend="cached"
    groups={str(k):{"correct":0,"total":0,"final":0} for k in (4,5,6,7)}
    samples=[]
    for k,p,a in cases:
        got=m.generate(p,80).strip();want=a.strip();good=got==want
        g=groups[str(k)];g["total"]+=1;g["correct"]+=good
        g["final"]+=got.rstrip(".").split(",")[-1].strip()==want.rstrip(".").split(",")[-1].strip()
        samples.append({"kind":k,"prompt":p,"expected":want,"answer":got,"pass":good})
    return {"groups":groups,"correct":sum(g["correct"] for g in groups.values()),"total":len(cases),"examples":samples}

def report(m,old,new,chat):
    x=evaluate(m,old);y=assess(m,new)
    return {"old":x,"new":y,"fresh_chat":accuracy(m,chat)}

def short(r):
    return {"old":compact(r["old"]),"new":{k:r["new"][k] for k in ("groups","correct","total")},"fresh_chat":r["fresh_chat"]}

def rank(r,base):
    old=r["old"];b=base["old"]
    return (old["code"]>=b["code"] and old["syntax"]>=b["syntax"] and old["smoke"]>=b["smoke"],
            old["trace"]>=b["trace"]-4,
            r["new"]["correct"],old["trace"],r["fresh_chat"],old["chat"])

def main():
    p=argparse.ArgumentParser();p.add_argument("--warm",type=Path,required=True);p.add_argument("--mode",choices=("retain","deeper"),required=True);p.add_argument("--steps",type=int,default=8000);a=p.parse_args()
    if not 100<=a.steps<=12000:p.error("bounded training budget")
    torch.set_num_threads(4);torch.manual_seed(7901)
    rng=random.Random(7901)
    base_hash=hashlib.sha256(Path("seed/best.pt").read_bytes()).hexdigest()
    warm,ck=native.load(a.warm)
    if ck.get("lineage",{}).get("base_sha256")!=base_hash:raise ValueError("unexpected warm checkpoint")
    od,ot=split();nd,nt=datasets()
    blocked_old={p for _,p,_ in od+ot};blocked_new={p for _,p,_ in nd+nt}
    base_dev=report(warm,od,nd,DEV);base_test=report(warm,ot,nt,FRESH)
    m=warm if a.mode=="retain" else grow(warm,extra_layers=2,context_factor=2)
    if a.mode=="deeper":check_identity(warm,m)
    ctx=m.config["context"];chat=language_rows(ctx);code=code_rows(ctx)
    opt=torch.optim.AdamW(m.parameters(),lr=.00018)
    out=Path("runs79")/a.mode;out.mkdir(parents=True,exist_ok=False)
    best={k:v.detach().clone() for k,v in m.state_dict().items()};best_key=rank(base_dev,base_dev);selected=0;started=time.monotonic()
    print("BASELINE",a.mode,json.dumps(short(base_test)),flush=True)
    print("ARCHITECTURE",json.dumps({"config":m.config,"parameters":count(m),"prior":count(warm)}),flush=True)
    def save():
        native.save({"config":m.config,"model":best,"step":ck["step"]+selected,"validation_loss":None,
                     "lineage":ck["lineage"],"warm_sha256":hashlib.sha256(a.warm.read_bytes()).hexdigest(),
                     "strategy":a.mode},out/"candidate.pt")
    save()
    for step in range(1,a.steps+1):
        m.train();opt.zero_grad(set_to_none=True)
        batch=batch_new(rng,6,ctx,blocked_new,step/a.steps)+batch_reasoning(rng,6,ctx,blocked_old,"direct",step,a.steps)+rng.choices(chat,k=4)+rng.choices(code,k=4)
        loss=native.loss(m,*pack(batch))
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%500==0 or step==a.steps:
            obs=report(m,od,nd,DEV);k=rank(obs,base_dev)
            if k>best_key:
                best_key=k;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save()
            print("STEP",a.mode,step,"loss",float(loss.detach()),json.dumps(short(obs)),flush=True)
            (out/"progress.json").write_text(json.dumps({"step":step,"selected":selected,"dev":short(obs)},indent=2)+"\n")
    m.load_state_dict(best);result=report(m,ot,nt,FRESH)
    gate=(result["old"]["trace"]>=base_test["old"]["trace"] and result["old"]["code"]>=base_test["old"]["code"]
          and result["old"]["syntax"]==8 and result["old"]["smoke"]==4
          and result["new"]["correct"]>base_test["new"]["correct"] and result["new"]["correct"]>=96
          and result["new"]["groups"]["7"]["correct"]>=24)
    data={"mode":a.mode,"steps":a.steps,"selected_step":selected,"config":m.config,"parameters":count(m),"baseline":base_test,"test":result,"research_gate":gate,"seconds":time.monotonic()-started,
          "scope":"Four-to-six operation traces and conditional arithmetic branches; prior benchmark retained. Research gate is not authorization to deploy as general chat."}
    (out/"report.json").write_text(json.dumps(data,indent=2)+"\n")
    print("RESULT",a.mode,json.dumps(short(result)),"research_gate",gate,flush=True)
if __name__=="__main__":main()
