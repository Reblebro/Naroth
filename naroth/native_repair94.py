"""Seth v94: million-presentation native multi-edit training experiment.
One million state presentations, not one million distinct problems or updates.
No pretrained model, external inference, or generated-code execution.
"""
import argparse,hashlib,json,random,time
from pathlib import Path
import torch
import native
import native_repair93 as r
import native_repair92 as r92
import code_gate69 as gate

BATCH=32
STEPS=31250
SHARDS=20
SHARD_FIXTURES=192
# All shapes have <= 6 operator sites. Held-out structures are not used in
# training or model selection. Parentheses make topology explicit.
LAYOUTS=(
    "(({a} {o0} {b}) {o1} 3) {o2} {a}",
    "({a} {o0} 2) {o1} ({b} {o2} 5)",
    "({a} {o0} ({b} {o1} 3)) {o2} 7",
    "(({a} {o0} 3) {o1} ({b} {o2} 2)) {o3} 5",
    "(({a} {o0} 2) {o1} ({b} {o2} 3)) {o3} ({a} {o4} 4)",
    "({a} {o0} ({b} {o1} 3)) {o2} (({a} {o3} 2) {o4} 5)",
    "(({a} {o0} 5) {o1} ({b} {o2} 3)) {o3} (({a} {o4} 2) {o5} 7)",
    "({b} {o0} (({a} {o1} 3) {o2} 2)) {o3} ({a} {o4} ({b} {o5} 4))",
)
SITES=(3,3,3,4,5,5,6,6)

def fixture(rng,split,depth,shape):
    name,a,b={"train":("f","a","b"),"dev":("calculate","left","right"),"test":("score","first","second")}[split]
    lo,hi={"train":(1,14),"dev":(15,25),"test":(26,40)}[split]
    for _ in range(100):
        k=SITES[shape]
        symbols={f"o{i}":rng.choice(("+","-","*")) for i in range(k)}
        expr=LAYOUTS[shape].format(a=a,b=b,**symbols)
        source=f"def {name}({a}, {b}):\n    return {expr}\n"
        target,_,_=r92.parse(source);broken=target
        if len(r.sites(target))!=k:raise ValueError("unexpected expression topology")
        for i in rng.sample(range(k),depth):
            old=r.signature(broken)[i]
            broken=r.edit(broken,i,rng.choice([j for j in range(len(r.OPS)) if j!=old]))
        rows=[];seen=set()
        try:
            while len(rows)<32:
                xy=tuple(rng.choice((-1,1))*rng.randint(lo,hi) for _ in range(2))
                if xy in seen:continue
                seen.add(xy)
                value=gate.evaluate(target.body[0].body[0].value,{a:xy[0],b:xy[1]},[gate.MAX_FUEL])
                rows.append((xy,value))
        except (ValueError,ArithmeticError):continue
        # Exclude behaviorally unchanged corruptions; report only actual faults.
        if r.behavior(broken,rows)[0]==1:continue
        return broken,target,rows[:8],rows[8:16],rows[16:]
    raise ValueError("fixture generation exhausted")

def fixtures(split,seed,n,depths,shapes):
    rng=random.Random(seed)
    return [fixture(rng,split,depths[i%len(depths)],rng.choice(shapes)) for i in range(n)]

def batches(steps,shards):
    return [steps//shards+(i<steps%shards) for i in range(shards)]

def clone(m):
    return {k:v.detach().cpu().clone() for k,v in m.state_dict().items()}

def key(d):return (d["correct"],-d["wrong"],-d["evaluated"])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,default=STEPS)
    p.add_argument("--shards",type=int,default=SHARDS)
    p.add_argument("--fixtures-per-shard",type=int,default=SHARD_FIXTURES)
    a=p.parse_args()
    if not 400<=a.steps<=STEPS or not 1<=a.shards<=min(40,a.steps//400) or not 16<=a.fixtures_per_shard<=512 or a.out.exists():p.error("invalid run budget")
    torch.set_num_threads(2);torch.manual_seed(94);rng=torch.Generator().manual_seed(9401)
    start=time.monotonic();m=r.Brain();opt=torch.optim.AdamW(m.parameters(),lr=.0015)
    dev=fixtures("dev",9410,96,(1,2,3),(0,1,2,3,4,5))
    a.out.mkdir(parents=True);step=0;states=0;best=None;bestkey=None;selected=0;short=None;shortdev=None
    def evaluate_dev():
        nonlocal best,bestkey,selected
        d=r.measure(m,dev);k=key(d)
        if bestkey is None or k>bestkey:
            bestkey=k;best=clone(m);selected=step
            native.save(dict(architecture="repair94",weights=best,step=step),a.out/"candidate.pt")
        print("DEV",step,json.dumps(d),flush=True)
        return d
    for shard,nsteps in enumerate(batches(a.steps,a.shards)):
        rows=fixtures("train",9500+shard,a.fixtures_per_shard,(1,2,3),(0,1,2,3,4,5))
        x,y,mask=r.training_data(rows);states+=len(x)
        for _ in range(nsteps):
            i=torch.randint(len(x),(BATCH,),generator=rng)
            m.train();opt.zero_grad(set_to_none=True)
            z=m(x[i]).masked_fill(~mask[i],-torch.inf)
            loss=-(torch.logsumexp(z.masked_fill(y[i]==0,-torch.inf),-1)-torch.logsumexp(z,-1)).mean()
            if not torch.isfinite(loss):raise ValueError("nonfinite loss")
            loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
            step+=1
            if step==400:
                short=clone(m);shortdev=evaluate_dev()
                native.save(dict(architecture="repair94",weights=short,step=step),a.out/"short400.pt")
        d=evaluate_dev()
        native.save(dict(architecture="repair94",weights=clone(m),optimizer=opt.state_dict(),step=step,rng=rng.get_state()),a.out/"latest.pt")
        progress=dict(steps=step,presentations=step*BATCH,target=a.steps*BATCH,shards=shard+1,generated_fixtures=(shard+1)*a.fixtures_per_shard,oracle_states=states,best_step=selected,dev=d,seconds=time.monotonic()-start)
        (a.out/"progress.json").write_text(json.dumps(progress,indent=2)+"\n")
        print("PROGRESS",json.dumps(progress),flush=True)
    assert step==a.steps
    final=clone(m)
    # Test sets constructed only after model selection; no tuning on these results.
    tests={
        "one":fixtures("test",9421,64,(1,),(0,1,2,3,4,5)),
        "two":fixtures("test",9422,64,(2,),(0,1,2,3,4,5)),
        "three":fixtures("test",9423,64,(3,),(0,1,2,3,4,5)),
        "unseen_six_sites":fixtures("test",9424,96,(2,3),(6,7)),
    }
    heuristic={k:r.measure(m,v,True) for k,v in tests.items()}
    m.load_state_dict(short);shorttest={k:r.measure(m,v) for k,v in tests.items()}
    m.load_state_dict(final);last={k:r.measure(m,v) for k,v in tests.items()}
    m.load_state_dict(best);result={k:r.measure(m,v) for k,v in tests.items()}
    total=lambda groups:sum(x["correct"] for x in groups.values())
    passed=(all(x["wrong"]==0 for x in result.values()) and total(result)>=total(shorttest)
            and total(result)>total(heuristic) and result["unseen_six_sites"]["correct"]>=48)
    report=dict(architecture="repair94",steps=step,presentations=step*BATCH,generated_fixtures=a.shards*a.fixtures_per_shard,
                oracle_states=states,selected_step=selected,selected_checkpoint_presentations=selected*BATCH,parameters=sum(p.numel() for p in m.parameters()),
                short400=shorttest,heuristic=heuristic,final=last,results=result,short_dev=shortdev,
                improvement_over_short=total(result)-total(shorttest),improvement_over_heuristic=total(result)-total(heuristic),
                research_gate=passed,checkpoint_sha256=hashlib.sha256((a.out/"candidate.pt").read_bytes()).hexdigest(),seconds=time.monotonic()-start,
                scope="Synthetic multi-operator repairs; finite blind checks. Presentation count includes repeated sampled states, not unique examples. No general coding or deployment claim.")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps(report),flush=True)
    return 0 if passed else 1
if __name__=="__main__":raise SystemExit(main())
