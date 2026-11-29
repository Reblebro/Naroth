"""Function-preserving native Seth growth and multi-step curriculum v73.
No pretrained weights, external model, or generated-code execution.
"""
import argparse, hashlib, json, random, time
from pathlib import Path
import torch
import native
from native_conversation68 import chat_rows, code_rows, score, code_check, HELD_OUT, SMOKE

def grow(old, extra_layers=2, context_factor=2):
    cfg=dict(old.config)
    if not 1<=extra_layers<=4 or not 1<=context_factor<=2:
        raise ValueError("bounded growth")
    cfg["layers"]+=extra_layers
    cfg["context"]=min(512,cfg["context"]*context_factor)
    if cfg["context"]<old.config["context"]:
        raise ValueError("context cannot shrink")
    new=native.Seth(**cfg)
    state=old.state_dict()
    with torch.no_grad():
        target=new.state_dict()
        for key,val in state.items():
            if key=="pos.weight":
                target[key][:val.shape[0]].copy_(val)
                # Extended positions inherit existing positional scale.
                for i in range(val.shape[0],target[key].shape[0]):
                    target[key][i].copy_(val[i%val.shape[0]])
            else:
                target[key].copy_(val)
        # Residual branches begin as identity; their internal projections
        # remain trainable. No existing learned weights are discarded.
        for block in new.blocks[len(old.blocks):]:
            block.out.weight.zero_()
            block.ff[-1].weight.zero_()
            block.ff[-1].bias.zero_()
    return new

def count(model):
    return sum(p.numel() for p in model.parameters())

def problem(rng, split, index):
    # The target exposes intermediate values, not only the final answer.
    # Each split owns a disjoint operand residue for the starting value.
    a=3*rng.randrange(0,6)+{"train":0,"dev":1,"test":2}[split]
    b,c,d=(rng.randrange(1,7) for _ in range(3))
    kind=index%4
    if kind==0:
        prompt=f"Start {a}. Add {b}. Add {c}. Subtract {d}. Trace:"
        values=[a+b,a+b+c,a+b+c-d]
    elif kind==1:
        prompt=f"Start {a}. Add {b}. Multiply by {c}. Add {d}. Trace:"
        values=[a+b,(a+b)*c,(a+b)*c+d]
    elif kind==2:
        prompt=f"Start {a}. Subtract {b}. Add {c}. Multiply by {d}. Trace:"
        values=[a-b,a-b+c,(a-b+c)*d]
    else:
        prompt=f"Start {a}. Multiply by {b}. Subtract {c}. Add {d}. Trace:"
        values=[a*b,a*b-c,a*b-c+d]
    return prompt," "+", ".join(map(str,values))+"."

def cases(split,n):
    rng=random.Random({"train":7301,"dev":7302,"test":7303}[split])
    out=[]; seen=set(); i=0
    while len(out)<n:
        p,a=problem(rng,split,i);i+=1
        if p not in seen:
            seen.add(p);out.append((p,a))
    return out

def row(p,a,ctx):
    prefix=[native.BOS]+native.encode(p)
    tokens=prefix+native.encode(a)+[native.EOS]
    if len(tokens)-1>ctx:raise ValueError("reasoning example exceeds context")
    return tokens,len(prefix)-1

def pack(rows):
    length=max(len(r)-1 for r,_ in rows)
    x=[r[:-1]+[native.PAD]*(length-len(r)+1) for r,_ in rows]
    y=[[-100]*start+r[start+1:]+[-100]*(length-len(r)+1) for r,start in rows]
    return torch.tensor(x),torch.tensor(y)

@torch.inference_mode()
def metrics(model,examples):
    model.eval()
    outputs=[]
    model.decode_backend="cached"
    for prompt,answer in examples:
        got=model.generate(prompt,42).strip()
        outputs.append({"prompt":prompt,"expected":answer.strip(),"answer":got,"pass":got==answer.strip()})
    return {"correct":sum(x["pass"] for x in outputs),"total":len(outputs),"examples":outputs}

@torch.inference_mode()
def check_identity(old,new):
    rng=torch.Generator().manual_seed(73)
    old.eval();new.eval()
    errors=[]
    for n in [1,8,min(64,old.config["context"]),old.config["context"]]:
        x=torch.randint(0,native.VOCAB,(2,n),generator=rng)
        errors.append(float((old(x)-new(x)).abs().max()))
    if max(errors)>1e-6:raise ValueError(f"growth changed old logits: {errors}")
    return max(errors)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",type=Path,default=Path("seed/best.pt"))
    p.add_argument("--out",type=Path,default=Path("reasoning-candidate.pt"))
    p.add_argument("--steps",type=int,default=3200)
    a=p.parse_args()
    if not 200<=a.steps<=5000 or a.out.exists() or a.out.resolve()==a.base.resolve():raise ValueError("invalid candidate")
    torch.set_num_threads(4);torch.manual_seed(73);rng=random.Random(73)
    old,ck=native.load(a.base)
    model=grow(old)
    identity=check_identity(old,model)
    print("GROWTH",json.dumps({"old_config":old.config,"new_config":model.config,"old_parameters":count(old),"new_parameters":count(model),"max_logit_error":identity}),flush=True)
    train,dev,test=cases("train",1600),cases("dev",48),cases("test",96)
    assert not ({p for p,_ in train}&{p for p,_ in dev+test})
    assert not ({p for p,_ in dev}&{p for p,_ in test})
    ctx=model.config["context"]
    reasoning=[row(p,a,ctx) for p,a in train]
    chat=chat_rows(ctx)
    # Exclude exact evaluation prompts, including punctuation/case variants.
    blocked={p.lower().rstrip("?! .") for p,_ in HELD_OUT+SMOKE}
    chat=[(r,s) for r,s in chat if native.decode(r[1:s+1]).lower().rstrip("?! .") not in blocked]
    # Smoke prompts are training probes in v69. Keep only held-out exclusion;
    # the smoke set is not treated as independent generalization evidence.
    blocked={p.lower().rstrip("?! .") for p,_ in HELD_OUT}
    chat=[(r,s) for r,s in chat_rows(ctx) if native.decode(r[1:s+1]).lower().rstrip("?! .") not in blocked]
    code=code_rows(ctx)
    baseline=metrics(old,test)
    oldcode=code_check(old)
    oldchat=score(old,HELD_OUT)
    print("BASELINE",json.dumps({"reasoning":baseline["correct"],"total":baseline["total"],"code":sum(x["behavior"] for x in oldcode),"chat":sum(x["pass"] for x in oldchat)}),flush=True)
    opt=torch.optim.AdamW(model.parameters(),lr=.0004)
    best=None;best_key=(-1,-1,-1)
    start=time.monotonic()
    for step in range(1,a.steps+1):
        model.train();opt.zero_grad(set_to_none=True)
        # Interleave arithmetic, English and code replay. The original code
        # checkpoint is never replaced by a model that regresses its gate.
        batch=rng.choices(reasoning,k=8)+rng.choices(chat,k=6)+rng.choices(code,k=6)
        loss=native.loss(model,*pack(batch))
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        if step%400==0 or step==a.steps:
            dm=metrics(model,dev)
            cc=code_check(model);sm=score(model,SMOKE)
            key=(sum(x["behavior"] for x in cc)>=sum(x["behavior"] for x in oldcode),dm["correct"],sum(x["pass"] for x in sm))
            if key>best_key:
                best_key=key;best={k:v.detach().cpu().clone() for k,v in model.state_dict().items()};best_step=step
            print("STEP",step,"loss",float(loss.detach()),"dev",dm["correct"],"code",sum(x["behavior"] for x in cc),"smoke",sum(x["pass"] for x in sm),flush=True)
    model.load_state_dict(best)
    final=metrics(model,test);code_final=code_check(model);chat_final=score(model,HELD_OUT);smoke=score(model,SMOKE)
    cb=sum(x["behavior"] for x in code_final);ob=sum(x["behavior"] for x in oldcode)
    # A research checkpoint can demonstrate reasoning growth without being
    # suitable for live chat. Publishing has a stricter multi-capability gate.
    reasoning_pass=final["correct"]>=48 and final["correct"]>baseline["correct"] and cb>=ob
    publish=reasoning_pass and all(x["syntax"] for x in code_final) and all(x["pass"] for x in smoke) and sum(x["pass"] for x in chat_final)>=8
    report={"version":"v0.73","passed":publish,"reasoning_passed":reasoning_pass,"base_sha256":hashlib.sha256(a.base.read_bytes()).hexdigest(),
            "old_config":old.config,"new_config":model.config,"old_parameters":count(old),"new_parameters":count(model),
            "max_logit_error":identity,"selected_step":best_step,"seconds":time.monotonic()-start,
            "train_examples":len(train),"dev_examples":len(dev),"test":final,"baseline":baseline,
            "code":code_final,"baseline_code":oldcode,"chat":chat_final,"baseline_chat":oldchat,"smoke":smoke,
            "scope":"Native autoregressive byte-model; four three-operation arithmetic trace templates; held-out starting-operand residue. Does not establish general reasoning or conversation."}
    Path("reasoning-evaluation73.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps({k:report[k] for k in ("passed","reasoning_passed","old_parameters","new_parameters","selected_step","seconds")}),"trace",final["correct"],"/",final["total"],"code",cb,"chat",sum(x["pass"] for x in chat_final),flush=True)
    # Preserve experimental weights separately even if the live gate fails.
    native.save({"config":model.config,"model":model.state_dict(),"step":ck["step"]+best_step,
                 "validation_loss":None,"lineage":{"base_sha256":report["base_sha256"],"base_step":ck["step"]},
                 "reasoning_evaluation":report["scope"]},a.out)
    restored,_=native.load(a.out)
    if metrics(restored,test[:8])["examples"]!=final["examples"][:8]:raise ValueError("saved model changed outputs")
    if not publish:print("Candidate kept separate; live checkpoint unchanged.",flush=True)

if __name__=="__main__":main()
