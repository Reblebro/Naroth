"""Train native Seth to use facts supplied in a conversation prefix.
This is context retrieval, not persistent memory across unrelated chats.
"""
import argparse,hashlib,json,random,time
from pathlib import Path
import torch,native
from native_growth73 import row,pack,count
from native_conversation68 import code_rows
from parallel_train75 import split,evaluate,compact,batch_reasoning
from continue78 import language_rows,DEV,FRESH,accuracy

KEYS=("amber","cedar","delta","fern","jade","moss","onyx","pine","ruby","sage","silver","violet")
KINDS=("recall","distractor","update","combine")

def problem(rng,kind,lo=0,hi=99):
    k,j,h=rng.sample(KEYS,3)
    a,b,c=rng.sample(range(lo,hi+1),3)
    messages=[f"User: Remember {k} = {a}.", "Seth: Noted."]
    if kind=="recall":
        question=f"What is {k}?"
        answer=str(a)
    elif kind=="distractor":
        messages.extend([f"User: Remember {j} = {b}.", "Seth: Noted.",
                         f"User: Remember {h} = {c}.", "Seth: Noted."])
        question=f"What is {k}?"
        answer=str(a)
    elif kind=="update":
        messages.extend([f"User: Remember {j} = {b}.", "Seth: Noted.",
                         f"User: Change {k} to {c}.", "Seth: Updated."])
        question=f"What is {k} now?"
        answer=str(c)
    elif kind=="combine":
        messages.extend([f"User: Remember {j} = {b}.", "Seth: Noted."])
        question=f"What is {k} plus {j}?"
        answer=str(a+b)
    else:raise ValueError("unknown task")
    return "\n".join(messages+[f"User: {question}","Seth:"]), " "+answer+"."

def suite(seed,n,blocked=(),lo=0,hi=99):
    rng=random.Random(seed);seen=set(blocked);result=[]
    for k in KINDS:
        found=0
        while found<n:
            p,a=problem(rng,k,lo,hi)
            if p not in seen:
                result.append((k,p,a));seen.add(p);found+=1
    return result

def datasets():
    dev=suite(8002,24)
    test=suite(8003,48,[p for _,p,_ in dev])
    transfer=suite(8004,24,lo=100,hi=199)
    return dev,test,transfer

def context_batch(rng,n,ctx,blocked,fraction):
    weights=(8,3,1,0) if fraction<.15 else (3,5,4,1) if fraction<.4 else (2,3,4,4)
    result=[]
    while len(result)<n:
        k=rng.choices(KINDS,weights=weights,k=1)[0]
        p,a=problem(rng,k)
        if p not in blocked:result.append(row(p,a,ctx))
    return result

@torch.inference_mode()
def context_score(m,cases):
    m.eval();m.decode_backend="cached"
    groups={k:{"correct":0,"total":0} for k in KINDS}
    details=[]
    for k,p,a in cases:
        got=m.generate(p,16).strip();expected=a.strip();ok=got==expected
        groups[k]["correct"]+=ok;groups[k]["total"]+=1
        details.append({"kind":k,"prompt":p,"expected":expected,"answer":got,"pass":ok})
    return {"groups":groups,"correct":sum(x["correct"] for x in groups.values()),"total":len(cases),"examples":details}

def evaluate_all(m,old,mem,chat):
    return {"old":evaluate(m,old),"context":context_score(m,mem),"fresh_chat":accuracy(m,chat)}

def short(r):
    return {"old":compact(r["old"]),"context":{k:r["context"][k] for k in ("groups","correct","total")},"fresh_chat":r["fresh_chat"]}

def rank(r,base):
    o=r["old"];b=base["old"]
    return (o["code"]>=b["code"] and o["syntax"]>=b["syntax"] and o["smoke"]>=b["smoke"],
            o["trace"]>=b["trace"]-5,r["context"]["correct"],o["trace"],r["fresh_chat"])

def main():
    p=argparse.ArgumentParser();p.add_argument("--warm",type=Path,required=True);p.add_argument("--steps",type=int,default=10000)
    p.add_argument("--threads",type=int,default=4);a=p.parse_args()
    if not 100<=a.steps<=16000 or not 1<=a.threads<=8:p.error("bounded training budget required")
    torch.set_num_threads(a.threads);torch.manual_seed(8001);rng=random.Random(8001)
    m,ck=native.load(a.warm)
    digest=hashlib.sha256(Path("seed/best.pt").read_bytes()).hexdigest()
    if ck.get("lineage",{}).get("base_sha256")!=digest:raise ValueError("warm lineage mismatch")
    od,ot=split();dev,test,transfer=datasets()
    blocked={p for _,p,_ in dev+test+transfer};old_blocked={p for _,p,_ in od+ot}
    bd=evaluate_all(m,od,dev,DEV);bt=evaluate_all(m,ot,test,FRESH)
    baseline_transfer=context_score(m,transfer)
    print("BASELINE",json.dumps(short(bt)),flush=True)
    ctx=m.config["context"];chat=language_rows(ctx);code=code_rows(ctx)
    opt=torch.optim.AdamW(m.parameters(),lr=.0002)
    out=Path("runs80");out.mkdir(exist_ok=False)
    best={k:v.detach().clone() for k,v in m.state_dict().items()};best_key=rank(bd,bd);best_step=0;started=time.monotonic()
    def save():
        native.save({"config":m.config,"model":best,"step":ck["step"]+best_step,"validation_loss":None,
                     "lineage":ck["lineage"],"warm_sha256":hashlib.sha256(a.warm.read_bytes()).hexdigest(),
                     "strategy":"context80"},out/"candidate.pt")
    save()
    for step in range(1,a.steps+1):
        m.train();opt.zero_grad(set_to_none=True)
        batch=context_batch(rng,8,ctx,blocked,step/a.steps)+batch_reasoning(rng,4,ctx,old_blocked,"direct",step,a.steps)+rng.choices(chat,k=4)+rng.choices(code,k=4)
        loss=native.loss(m,*pack(batch))
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%500==0 or step==a.steps:
            obs=evaluate_all(m,od,dev,DEV);k=rank(obs,bd)
            if k>best_key:
                best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save()
            print("STEP",step,"loss",float(loss.detach()),json.dumps(short(obs)),flush=True)
            (out/"progress.json").write_text(json.dumps({"step":step,"selected":best_step,"dev":short(obs)},indent=2)+"\n")
    m.load_state_dict(best);result=evaluate_all(m,ot,test,FRESH);extension=context_score(m,transfer)
    gate=(result["old"]["trace"]>=bt["old"]["trace"]-5 and result["old"]["code"]>=bt["old"]["code"]
          and result["old"]["syntax"]==8 and result["context"]["correct"]>bt["context"]["correct"]
          and result["context"]["correct"]>=144 and result["context"]["groups"]["update"]["correct"]>=36)
    report={"steps":a.steps,"selected_step":best_step,"parameters":count(m),"baseline":bt,"test":result,
            "baseline_transfer":baseline_transfer,"transfer":extension,"research_gate":gate,"seconds":time.monotonic()-started,
            "scope":"Synthetic conversational-prefix fact recall, distractors, updated values and addition. Independent prompts; extra test uses values outside the memory-training range. Not general dialogue or persistent memory. No live activation."}
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(short(result)),"transfer",extension["correct"],"/",extension["total"],"research_gate",gate,flush=True)
if __name__=="__main__":main()
