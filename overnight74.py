#!/usr/bin/env python3
"""Resumable CPU training for the native Seth model. Never activates live weights."""
import argparse, fcntl, hashlib, json, os, random, signal, sys, time
from pathlib import Path
import torch
import native
from native_growth73 import grow, check_identity, row, pack, count, metrics
from native_conversation68 import chat_rows, code_rows, code_check, score, HELD_OUT, SMOKE
from settings import HOME

ROOT=Path(__file__).resolve().parent
VERSION=1
STOP=False

def stop(signum,frame):
    global STOP
    STOP=True

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def atomic_json(path,data):
    temp=path.with_suffix(".tmp")
    with temp.open("w") as f:
        json.dump(data,f,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
    os.replace(temp,path)

def temperatures(root=Path("/sys/class/hwmon")):
    readings=[]
    for device in root.glob("hwmon*"):
        try:
            if (device/"name").read_text().strip() not in ("coretemp","k10temp","zenpower","cpu_thermal"):continue
        except OSError:continue
        for p in device.glob("temp*_input"):
            try:
                n=float(p.read_text())/1000
                if 0<n<130:readings.append(n)
            except (OSError,ValueError):pass
    return readings

def sample(rng):
    """Six procedural task types, each with an independent exact answer."""
    a,b,c,d=[rng.randint(1,12) for _ in range(4)]
    kind=rng.randrange(6)
    if kind==0:
        p=f"Start {a}. Add {b}. Add {c}. Subtract {d}. Trace:"
        v=[a+b,a+b+c,a+b+c-d]
    elif kind==1:
        p=f"Start {a}. Add {b}. Multiply by {c}. Add {d}. Trace:"
        v=[a+b,(a+b)*c,(a+b)*c+d]
    elif kind==2:
        p=f"Start {a}. Subtract {b}. Add {c}. Multiply by {d}. Trace:"
        v=[a-b,a-b+c,(a-b+c)*d]
    elif kind==3:
        p=f"Start {a}. Multiply by {b}. Subtract {c}. Add {d}. Trace:"
        v=[a*b,a*b-c,a*b-c+d]
    elif kind==4:
        p=f"Start {a}. Add {b}. Multiply by {c}. Divide by {d} rounding down. Trace:"
        v=[a+b,(a+b)*c,((a+b)*c)//d]
    else:
        p=f"Start {a}. Multiply by {b}. Add {c}. Subtract {d}. Trace:"
        v=[a*b,a*b+c,a*b+c-d]
    return p," "+", ".join(map(str,v))+"."

def evaluation_set(seed,n,excluded=()):
    rng=random.Random(seed);seen=set(excluded);result=[]
    while len(result)<n:
        p,a=sample(rng)
        if p not in seen:
            result.append((p,a));seen.add(p)
    return result

def reasoning_batch(rng,n,ctx,blocked):
    result=[]
    while len(result)<n:
        p,a=sample(rng)
        if p not in blocked:result.append(row(p,a,ctx))
    return result

def evaluate(model,dev):
    r=metrics(model,dev)
    code=code_check(model)
    chat=score(model,HELD_OUT)
    smoke=score(model,SMOKE)
    return {"reasoning":r["correct"],"reasoning_total":r["total"],
            "code":sum(x["behavior"] for x in code),"code_total":len(code),
            "chat":sum(x["pass"] for x in chat),"chat_total":len(chat),
            "smoke":sum(x["pass"] for x in smoke),"syntax":sum(x["syntax"] for x in code)}

def eligible(candidate,baseline):
    return (candidate["code"]>=baseline["code"] and candidate["syntax"]>=baseline["syntax"]
            and candidate["chat"]>=baseline["chat"] and candidate["smoke"]>=baseline["smoke"]
            and candidate["reasoning"]>baseline["reasoning"])

def rank(m):
    return (m["reasoning"],m["chat"],m["smoke"],m["code"])

def run(a):
    global STOP
    STOP=False
    os.umask(0o077)
    a.state.mkdir(parents=True,exist_ok=True)
    with (a.state/"trainer.lock").open("a+") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit("Trainer already running in this directory.")
        return train(a)

def train(a):
    os.chdir(ROOT)
    torch.set_num_threads(a.threads);torch.manual_seed(7401)
    rng=random.Random(7401)
    base=a.base.resolve();base_hash=digest(base)
    latest=a.state/"latest.pt";best=a.state/"best.pt"
    dev=evaluation_set(7402,48)
    test=evaluation_set(7403,96,[p for p,_ in dev])
    blocked={p for p,_ in dev+test}
    if latest.exists():
        m,c=native.load(latest)
        if c.get("trainer_version")!=VERSION or c.get("base_sha256")!=base_hash:
            raise ValueError("Existing training state uses a different trainer or base. Select a new --state directory; nothing overwritten.")
        if c.get("batch")!=a.batch:raise ValueError("Resume requires unchanged batch size.")
        rng.setstate(c["rng"]);torch.set_rng_state(c["torch_rng"])
        opt=torch.optim.AdamW(m.parameters());opt.load_state_dict(c["optimizer"])
        step=c["step"];baseline=c["baseline"];best_metrics=c["best_metrics"]
        print(f"RESUME step={step}",flush=True)
    else:
        old,seed=native.load(base)
        baseline=evaluate(old,dev)
        if seed.get("reasoning_evaluation") or old.config["context"]>=512:
            m=old
        else:
            m=grow(old);check_identity(old,m)
        step=0;best_metrics=None
        opt=torch.optim.AdamW(m.parameters(),lr=.00035)
        print("BASELINE",json.dumps(baseline),"parameters",count(m),flush=True)
    ctx=m.config["context"]
    chat=chat_rows(ctx);code=code_rows(ctx)
    if not chat or not code:raise ValueError("Replay data unavailable")
    # Exclude exact held-out paraphrases; smoke examples are training probes.
    held={p.lower().rstrip("?! .") for p,_ in HELD_OUT}
    chat=[(r,s) for r,s in chat if native.decode(r[1:s+1]).lower().rstrip("?! .") not in held]
    start_step=step;started=time.monotonic();deadline=started+a.hours*3600
    def checkpoint():
        native.save({"trainer_version":VERSION,"base_sha256":base_hash,"config":m.config,
            "model":m.state_dict(),"optimizer":opt.state_dict(),"step":step,
            "rng":rng.getstate(),"torch_rng":torch.get_rng_state(),"batch":a.batch,
            "baseline":baseline,"best_metrics":best_metrics,"validation_loss":None},latest)
    def report():
        nonlocal best_metrics
        observed=evaluate(m,dev)
        if eligible(observed,baseline) and (best_metrics is None or rank(observed)>rank(best_metrics)):
            best_metrics=observed
            native.save({"config":m.config,"model":m.state_dict(),"step":step,"validation_loss":None,
                "reasoning_evaluation":"Overnight trainer development gate; see status.json.",
                "base_sha256":base_hash,"dev_metrics":observed},best)
        status={"step":step,"baseline":baseline,"current":observed,"best":best_metrics,
                "parameters":count(m),"context":ctx,"layers":m.config["layers"],
                "elapsed_seconds":round(time.monotonic()-started,1),
                "base_sha256":base_hash,"live_model_changed":False}
        atomic_json(a.state/"status.json",status)
        print("EVAL",json.dumps(status),flush=True)
    checkpoint()
    if not temperatures():print("CPU temperature sensor unavailable; time/thread limits still enforced.",flush=True)
    last_thermal=0
    while not STOP and time.monotonic()<deadline and (not a.steps or step-start_step<a.steps):
        now=time.monotonic()
        if now-last_thermal>=5:
            last_thermal=now;temps=temperatures()
            if temps and max(temps)>=a.max_temp:
                checkpoint();print(f"THERMAL PAUSE {max(temps):.1f} C",flush=True)
                while not STOP and time.monotonic()<deadline:
                    temps=temperatures()
                    if not temps or max(temps)<=a.max_temp-10:break
                    time.sleep(5)
                if STOP or time.monotonic()>=deadline:break
        # Replay balances new multi-step tasks with previously acquired skills.
        n=max(1,a.batch//2);remaining=a.batch-n
        nc=remaining//2
        batch=reasoning_batch(rng,n,ctx,blocked)+rng.choices(chat,k=remaining-nc)+rng.choices(code,k=nc)
        m.train();opt.zero_grad(set_to_none=True)
        loss=native.loss(m,*pack(batch))
        if not torch.isfinite(loss):raise ValueError("Nonfinite loss; last good checkpoint retained.")
        loss.backward()
        norm=torch.nn.utils.clip_grad_norm_(m.parameters(),1.)
        if not torch.isfinite(norm):raise ValueError("Nonfinite gradient; last good checkpoint retained.")
        opt.step();step+=1
        if step%100==0:print(f"STEP {step} loss={float(loss.detach()):.4f}",flush=True)
        if step%a.evaluate_every==0:report()
        if step%a.checkpoint_every==0:checkpoint()
    checkpoint()
    # Evaluation can take several seconds; do not start a lengthy evaluation
    # after an explicit termination or thermal timeout.
    if not STOP and step>start_step and step%a.evaluate_every!=0 and time.monotonic()<deadline:report();checkpoint()
    print(f"STOP step={step}, session_steps={step-start_step}, candidate={best.exists()}, live model unchanged",flush=True)
    return step

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,default=ROOT/"seed/best.pt")
    p.add_argument("--state",type=Path,default=HOME/"overnight-v74")
    p.add_argument("--hours",type=float,default=8)
    p.add_argument("--threads",type=int,default=min(6,len(os.sched_getaffinity(0))))
    p.add_argument("--batch",type=int,default=8)
    p.add_argument("--checkpoint-every",type=int,default=100)
    p.add_argument("--evaluate-every",type=int,default=800)
    p.add_argument("--max-temp",type=float,default=85)
    p.add_argument("--steps",type=int,default=0,help="Optional additional-step cap (zero uses time limit only)")
    p.add_argument("--evaluate-best",action="store_true")
    a=p.parse_args()
    a.base=a.base.expanduser().resolve();a.state=a.state.expanduser().resolve()
    available=len(os.sched_getaffinity(0))
    if not (0<a.hours<=24 and 1<=a.threads<=min(8,available) and 4<=a.batch<=24 and
            1<=a.checkpoint_every<=1000 and 1<=a.evaluate_every<=10000 and 65<=a.max_temp<=90 and a.steps>=0):
        p.error("Invalid bounded CPU training settings")
    if a.evaluate_best:
        torch.set_num_threads(a.threads)
        m,c=native.load(a.state/"best.pt")
        dev=evaluation_set(7402,48)
        test=evaluation_set(7403,96,[p for p,_ in dev])
        print(json.dumps({"checkpoint_step":c["step"],"held_out":evaluate(m,test),"live_model_changed":False},indent=2))
        return
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    run(a)

if __name__=="__main__":main()
