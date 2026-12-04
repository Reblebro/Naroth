"""Actual native training worker, isolated per strategy."""
import argparse,math,random,time,os,shutil
from pathlib import Path
import torch
from torch.nn import functional as F
import native,cognition_train97 as previous,naroth_train98 as old
import multiplicity99 as m

def packed(rows,ctx):
    x=[];y=[]
    for r in rows:
        prefix=[native.BOS]+native.encode(r["prompt"])
        tokens=prefix+native.encode(r["answer"])+[native.EOS]
        m.require(len(tokens)-1<=ctx,"free training context")
        x.append(tokens[:-1]);y.append([-100]*(len(prefix)-1)+tokens[len(prefix):])
    n=max(map(len,x))
    return torch.tensor([r+[native.PAD]*(n-len(r)) for r in x]),torch.tensor([r+[-100]*(n-len(r)) for r in y])
def pair_batch(net,rows,rng):
    pairs=[old.permute(r,rng) for r in rows]
    batch=previous.choice_batch(rows+[p[0] for p in pairs],net.config["context"])
    z,y=previous.logits(net,batch);a,b=z.chunk(2)
    b=b.gather(1,torch.tensor([v[1] for v in pairs]))
    pa=a.log_softmax(-1);pb=b.log_softmax(-1)
    kl=.5*(F.kl_div(pa,pb.exp().detach(),reduction="batchmean")+F.kl_div(pb,pa.exp().detach(),reduction="batchmean"))
    return F.cross_entropy(z,y)+.5*kl,int((batch[0]!=native.PAD).sum()),batch[0].numel()

def run(a):
    start=time.monotonic();cpu=time.process_time();plan=m.plan()
    contract=m.check_manifest(m.load(a.manifest),a.arm,a.commit,a.run,time.time())
    torch.set_num_threads(contract["threads"]);torch.manual_seed(contract["seed"]);rng=random.Random(contract["seed"])
    parent,ck=m.model(a.parent,contract["parent_sha256"],2);m.require(ck["step"]==plan["parent_step"],"parent step")
    tr,tf,dv,df=m.datasets();replay,rv=previous.replay_rows(m.ROOT/"retrieval-train.jsonl")
    base=m.dev_metrics(parent,dv,df,rv)
    if a.arm=="depth":net,identity=m.grow(parent)
    else:net,identity=parent,0.
    ctx=net.config["context"];opt=torch.optim.AdamW(net.parameters(),lr=.00025)
    tokens=padded=updates=0;history=[];best=m.composite(base);selected=0;chosen=base
    a.out.mkdir()
    shutil.copyfile(a.parent,a.out/"candidate.pt")
    def save(step,metric):
        native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+step,validation_loss=metric["replay_loss"],
          objective="naroth-multiplicity-"+a.arm,parent_sha256=contract["parent_sha256"],manifest_sha256=m.objhash(contract)),a.out/"candidate.pt")
    for i in range(1,contract["steps"]+1):
        m.require(time.monotonic()-start<contract["wall_seconds"] and m.memory_mib()<contract["ram_mib"],"worker resource budget")
        net.train();opt.zero_grad(set_to_none=True)
        loss,t,p=pair_batch(net,rng.sample(tr,16),rng);tokens+=t;padded+=p
        x,y=native.batch(replay,rng,8,ctx);loss=loss+1.5*native.loss(net,x,y);tokens+=int((x!=native.PAD).sum());padded+=x.numel()
        if a.arm=="compose":
            x,y=packed(rng.sample(tf,8),ctx);loss=loss+native.loss(net,x,y);tokens+=int((x!=native.PAD).sum());padded+=x.numel()
        m.require(bool(torch.isfinite(loss)),"nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.);opt.step();updates=i
        if i%100==0 or i==contract["steps"]:
            metric=m.dev_metrics(net,dv,df,rv)
            take=m.eligible(metric,base) and m.composite(metric)>best
            if take:best=m.composite(metric);selected=i;chosen=metric;save(i,metric)
            # Last training state is separate from selected artifact. It is
            # not executable or accepted for inference; weights-only load.
            native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+i,optimizer=opt.state_dict(),
              rng=rng.getstate(),torch_rng=torch.get_rng_state(),manifest_sha256=m.objhash(contract),updates=i),a.out/"resume.pt")
            history.append(dict(step=i,metric=metric,selected=take,loss=float(loss.detach())))
            print("WORKER_STEP",m.canonical(dict(arm=a.arm,step=i,paired=metric["choice"]["correct_both"],free=metric["free"]["correct"],selected=take)),flush=True)
    candidate=a.out/"candidate.pt";resume=a.out/"resume.pt"
    m.require(candidate.stat().st_size<=contract["checkpoint_limit"] and resume.stat().st_size<=32*1024*1024,"artifact budget")
    receipt=dict(format="naroth-worker-receipt-v1",id=contract["id"],strategy=a.arm,commit=a.commit,run=a.run,manifest_sha256=m.objhash(contract),
       parent_sha256=contract["parent_sha256"],candidate_sha256=m.digest(candidate),resume_sha256=m.digest(resume),candidate_bytes=candidate.stat().st_size,
       selected_step=selected,updates=updates,parameters=m.count(net),selected_parameters=m.count(net) if selected else m.count(parent),
       growth_identity_max_error=identity,base=base,selected=chosen,history=history,tokens=tokens,padded_positions=padded,
       wall_seconds=time.monotonic()-start,cpu_seconds=time.process_time()-cpu,peak_rss_mib=m.memory_mib(),status="complete",backend="native-neural")
    m.require(receipt["wall_seconds"]<=contract["wall_seconds"] and receipt["peak_rss_mib"]<=contract["ram_mib"],"resource budget exceeded")
    m.save(a.out/"receipt.json",receipt)
    print("WORKER",m.canonical({k:v for k,v in receipt.items() if k not in ("base","selected","history")}|{"base_score":m.composite(base),"selected_score":m.composite(chosen),"paired":chosen["choice"]["correct_both"],"free":chosen["free"]["correct"]}),flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ("parent","manifest","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("arm","commit","run"):p.add_argument("--"+k,required=True)
    run(p.parse_args())
if __name__=="__main__":main()
