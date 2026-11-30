"""Native neural training: compare independent curricula without replacing live weights."""
import argparse, hashlib, json, random, time
from pathlib import Path
import torch
import native
from native_growth73 import grow, check_identity, count, row, pack, cases as previous_cases
from native_conversation68 import chat_rows, code_rows, score, code_check, HELD_OUT, SMOKE

MODES=("direct","curriculum","focused")
def problem(rng,level):
    start=rng.randrange(0,20);state=start;values=[]
    prompt=f"Start {start}."
    for _ in range(level):
        operation=rng.choice(("Add","Subtract","Multiply by"))
        operand=rng.randrange(1,10) if operation!="Multiply by" else rng.randrange(2,6)
        prompt+=f" {operation} {operand}."
        if operation=="Add":state+=operand
        elif operation=="Subtract":state-=operand
        else:state*=operand
        values.append(state)
    return prompt+" Trace:"," "+", ".join(map(str,values))+"."

def make_set(seed,n,excluded):
    rng=random.Random(seed);seen=set(excluded);result=[]
    for level in (1,2,3):
        added=0
        while added<n:
            p,a=problem(rng,level)
            if p not in seen:
                result.append((level,p,a));seen.add(p);added+=1
    return result

def split():
    old={p for p,_ in previous_cases("train",1600)}
    dev=make_set(7502,24,old)
    test=make_set(7503,48,old|{p for _,p,_ in dev})
    return dev,test

def batch_reasoning(rng,n,ctx,blocked,mode,step,total):
    result=[]
    if mode=="curriculum":
        fraction=step/total
        weights=(8,2,0) if fraction<.2 else (4,5,1) if fraction<.45 else (2,4,4)
    elif mode=="focused":weights=(3,3,4)
    else:weights=(1,1,1)
    while len(result)<n:
        level=rng.choices((1,2,3),weights=weights,k=1)[0]
        p,a=problem(rng,level)
        if p not in blocked:result.append(row(p,a,ctx))
    return result

@torch.inference_mode()
def evaluate(m,cases):
    m.eval();m.decode_backend="cached"
    levels={str(i):{"correct":0,"total":0,"final_correct":0} for i in (1,2,3)}
    examples=[]
    for level,p,a in cases:
        got=m.generate(p,36).strip();expected=a.strip()
        good=got==expected
        final=got.rstrip(".").split(",")[-1].strip()==expected.rstrip(".").split(",")[-1].strip()
        d=levels[str(level)];d["total"]+=1;d["correct"]+=good;d["final_correct"]+=final
        examples.append({"level":level,"prompt":p,"expected":expected,"answer":got,"pass":good})
    code=code_check(m);chat=score(m,HELD_OUT);smoke=score(m,SMOKE)
    return {"levels":levels,"trace":sum(x["correct"] for x in levels.values()),"total":len(cases),
        "code":sum(x["behavior"] for x in code),"syntax":sum(x["syntax"] for x in code),
        "chat":sum(x["pass"] for x in chat),"smoke":sum(x["pass"] for x in smoke),
        "examples":examples,"code_details":code,"chat_details":chat,"smoke_details":smoke}

def compact(m):
    return {k:m[k] for k in ("levels","trace","total","code","syntax","chat","smoke")}

def ranking(m,base):
    return (m["code"]>=base["code"] and m["syntax"]>=base["syntax"],
            m["trace"],m["levels"]["3"]["correct"],m["chat"],m["smoke"],m["code"])

def passes(result,base):
    return (result["code"]>=base["code"] and result["syntax"]==8 and result["chat"]>=8
        and result["smoke"]==4 and result["trace"]>base["trace"]
        and result["levels"]["1"]["correct"]>=38
        and result["levels"]["2"]["correct"]>=24
        and result["levels"]["3"]["correct"]>=19)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=MODES,required=True)
    p.add_argument("--steps",type=int,default=12000)
    p.add_argument("--threads",type=int,default=4)
    p.add_argument("--warm",type=Path)
    a=p.parse_args()
    if not 100<=a.steps<=20000 or not 1<=a.threads<=8:p.error("invalid training budget")
    torch.set_num_threads(a.threads);torch.manual_seed(7501)
    rng=random.Random({"direct":7501,"curriculum":7511,"focused":7521}[a.mode])
    path=Path("seed/best.pt")
    base_hash=hashlib.sha256(path.read_bytes()).hexdigest()
    old,ck=native.load(path);dev,test=split()
    blocked={p for _,p,_ in dev+test}
    base_dev=evaluate(old,dev);base_test=evaluate(old,test)
    if a.warm:
        m,w=native.load(a.warm)
        if w.get("lineage",{}).get("base_sha256")!=base_hash:raise ValueError("warm checkpoint lineage mismatch")
        if m.config["dim"]!=old.config["dim"] or m.config["layers"]<old.config["layers"]:raise ValueError("unexpected warm architecture")
    else:
        m=grow(old);check_identity(old,m)
    ctx=m.config["context"]
    held={p.lower().rstrip("?! .") for p,_ in HELD_OUT}
    chat=[(r,s) for r,s in chat_rows(ctx) if native.decode(r[1:s+1]).lower().rstrip("?! .") not in held]
    code=code_rows(ctx)
    opt=torch.optim.AdamW(m.parameters(),lr=.0003 if a.warm else .00035)
    out=Path("runs75")/a.mode;out.mkdir(parents=True,exist_ok=True)
    print("BASELINE",a.mode,json.dumps(compact(base_test)),flush=True)
    started=time.monotonic();best=None;best_key=None;best_step=0
    for step in range(1,a.steps+1):
        m.train();opt.zero_grad(set_to_none=True)
        n=12 if a.mode=="focused" else 8
        batch=batch_reasoning(rng,n,ctx,blocked,a.mode,step,a.steps)+rng.choices(chat,k=4)+rng.choices(code,k=4)
        loss=native.loss(m,*pack(batch))
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%500==0 or step==a.steps:
            measured=evaluate(m,dev);key=ranking(measured,base_dev)
            print("STEP",a.mode,step,"loss",float(loss.detach()),json.dumps(compact(measured)),flush=True)
            if best_key is None or key>best_key:
                best_key=key;best_step=step;best={k:v.detach().cpu().clone() for k,v in m.state_dict().items()}
                native.save({"config":m.config,"model":best,"step":ck["step"]+step,"validation_loss":None,
                    "lineage":{"base_sha256":base_hash,"base_step":ck["step"]},"strategy":a.mode},out/"candidate.pt")
            (out/"progress.json").write_text(json.dumps({"mode":a.mode,"step":step,"best_step":best_step,
                "dev":compact(measured),"seconds":time.monotonic()-started},indent=2)+"\n")
    m.load_state_dict(best)
    result=evaluate(m,test)
    report={"mode":a.mode,"parameters":count(m),"config":m.config,"steps":a.steps,"best_step":best_step,
        "base_sha256":base_hash,"warm":bool(a.warm),"baseline":base_test,"test":result,
        "passed":passes(result,base_test),"seconds":time.monotonic()-started,
        "scope":"Generated arithmetic traces with disjoint prompts; code and English replay. Repeated dev checks are not test results."}
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",a.mode,json.dumps(compact(result)),"gate",report["passed"],flush=True)
if __name__=="__main__":main()
