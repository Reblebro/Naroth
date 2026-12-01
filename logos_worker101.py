"""Real Logos worker; resumable from verified mid-run state."""
import argparse,random,shutil,time,hashlib,os
from pathlib import Path
import torch,native
import logos101 as l,praxis100 as p,multiplicity99 as m,multiplicity_worker99 as mw,cognition_train97 as prev
def run(q):
    start=time.monotonic();cpu=time.process_time();cfg=l.plan();con=m.load(q.manifest);l.require(con==l.manifest(q.arm,q.commit,q.run),"manifest");mh=m.objhash(con)
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.backends.mkldnn.enabled=False;torch.manual_seed(cfg["seed"]);rng=random.Random(cfg["seed"])
    parent,pc=l.load(q.parent,cfg["parent"]);net,error=l.expand(parent,q.arm);tr,dv=l.datasets();ct,_,cd,_=m.datasets();replay,rv=prev.replay_rows(l.ROOT/"retrieval-train.jsonl")
    base=l.development(parent,dv,cd,rv);opt=torch.optim.AdamW(net.parameters(),lr=.00035)
    begin=0;selected=0;best=base;history=[];tokens=targets=positions=0;trace=bytes(32)
    if q.resume:
        net,c=l.load(q.out/"resume.pt");l.require(c["manifest"]==mh and c["parent_sha256"]==cfg["parent"] and c["arm"]==q.arm and c["updates"] in (300,600) and m.digest(q.out/"candidate.pt")==c["candidate_sha256"],"resume lineage")
        opt=torch.optim.AdamW(net.parameters());opt.load_state_dict(c["optimizer"]);rng.setstate(c["rng"]);torch.set_rng_state(c["torch_rng"])
        trace=bytes.fromhex(c["trace"]);begin=c["updates"];selected=c["selected"];best=c["best"];history=c["history"];tokens,targets,positions=c["tokens"],c["targets"],c["positions"]
    else:q.out.mkdir();shutil.copyfile(q.parent,q.out/"candidate.pt")
    end=q.stop_after or cfg["steps"];l.require(begin<end<=cfg["steps"] and end%300==0,"budget")
    for i in range(begin+1,end+1):
        l.require(time.monotonic()-start<cfg["wall_seconds"] and m.memory_mib()<cfg["ram_mib"],"resource limit")
        net.train();opt.zero_grad(set_to_none=True)
        sample=rng.sample(tr,12);trace=hashlib.sha256(trace+m.canonical([[r["id"] for r in pair] for pair in sample]).encode()).digest();batch=p.packed(sample,192);loss,_=p.target_loss(net,batch,True)
        tokens+=int((batch[0]!=native.PAD).sum());targets+=int((batch[1]!=-100).sum());positions+=batch[0].numel()
        z,t,pad=mw.pair_batch(net,rng.sample(ct,8),rng);loss=loss+.7*z;tokens+=t;positions+=pad
        x,y=native.batch(replay,rng,8,192);loss=loss+native.loss(net,x,y);tokens+=int((x!=native.PAD).sum());positions+=x.numel()
        l.require(torch.isfinite(loss).item(),"loss");loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.);opt.step()
        if i%300==0:
            score=l.development(net,dv,cd,rv);take=l.eligible(score,base) and (not selected or l.rank(score,q.arm)<l.rank(best,q.arm))
            data=dict(config=net.config,model=net.state_dict(),architecture="logos",arm=q.arm,step=pc["step"]+i,parent_sha256=cfg["parent"],manifest=mh)
            if take:
                best=score;selected=i;native.save(data,q.out/"candidate.pt")
            history.append(dict(step=i,score=score,selected=take))
            native.save(dict(data,updates=i,optimizer=opt.state_dict(),rng=rng.getstate(),torch_rng=torch.get_rng_state(),selected=selected,best=best,history=history,candidate_sha256=m.digest(q.out/"candidate.pt"),tokens=tokens,targets=targets,positions=positions,trace=trace.hex()),q.out/"resume.pt")
            if i==300 and not q.resume:shutil.copyfile(q.out/"resume.pt",q.out/"mid.pt");shutil.copyfile(q.out/"candidate.pt",q.out/"mid-candidate.pt")
            print("LOGOS_STEP",m.canonical(dict(arm=q.arm,step=i,correct=score["correct"],groups=score["groups"],paired=score["paired"],choice=score["choice"],selected=take)),flush=True)
    r=dict(format="logos-receipt-v1",status="complete" if end==cfg["steps"] else "interrupted",arm=q.arm,run=q.run,commit=q.commit,parent=cfg["parent"],manifest=mh,selected=selected,updates=end,begin=begin,base=base,metric=best,history=history,params=m.count(net),candidate_sha256=m.digest(q.out/"candidate.pt"),resume_sha256=m.digest(q.out/"resume.pt"),tokens=tokens,target_tokens=targets,padded_positions=positions,seconds=time.monotonic()-start,cpu=time.process_time()-cpu,peak_mib=m.memory_mib(),bytes=(q.out/"candidate.pt").stat().st_size,initial_error=error)
    l.require(r["seconds"]<=cfg["wall_seconds"] and r["peak_mib"]<=cfg["ram_mib"] and r["bytes"]<=8*1024*1024 and (q.out/"resume.pt").stat().st_size<=32*1024*1024,"artifact bounds")
    m.save(q.out/"receipt.json",r);print("LOGOS_WORKER",m.canonical({k:v for k,v in r.items() if k not in ("base","metric","history")}|{"correct":best["correct"],"groups":best["groups"],"choice":best["choice"],"paired":best["paired"]}),flush=True)
def main():
    a=argparse.ArgumentParser()
    for k in ("parent","manifest","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("arm","commit","run"):a.add_argument("--"+k,required=True)
    a.add_argument("--resume",action="store_true");a.add_argument("--stop-after",type=int);run(a.parse_args())
if __name__=="__main__":main()
