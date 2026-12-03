"""Bounded Praxis worker. Same sampling streams, no evaluator access."""
import argparse,random,shutil,time
from pathlib import Path
import torch
import native,multiplicity99 as m,multiplicity_worker99 as mw,cognition_train97 as prev
import praxis100 as p

def main():
    a=argparse.ArgumentParser()
    for k in ("parent","manifest","out"):a.add_argument("--"+k,type=Path,required=True)
    for k in ("arm","commit","run"):a.add_argument("--"+k,required=True)
    a.add_argument("--resume",action="store_true");q=a.parse_args();run(q)
def run(q):
    start=time.monotonic();cpu=time.process_time();cfg=p.plan();contract=p.check_manifest(q.manifest,q.arm,q.commit,q.run);mh=m.objhash(contract)
    torch.set_num_threads(cfg["threads"]);torch.manual_seed(cfg["seed"]);rng=random.Random(cfg["seed"])
    parent,ck=p.load_model(q.parent,cfg["parent_sha256"],"byte");p.require(ck["step"]==13050,"parent step")
    tr,dv=p.datasets();choices,_,cd,_=m.datasets();replay,rv=prev.replay_rows(p.ROOT/"retrieval-train.jsonl")
    base=p.development(parent,dv,cd,rv)
    if q.arm=="copy":net,error=p.expand(parent)
    else:net,error=parent,0.
    arch="copy" if q.arm=="copy" else "byte";opt=torch.optim.AdamW(net.parameters(),lr=.00035)
    tokens=targets=positions=0;history=[];best=base;selected=0;begin=0
    if q.resume:
        saved,c=p.load_model(q.out/"resume.pt",architecture=arch)
        p.require(c["manifest_sha256"]==mh and c["parent_sha256"]==cfg["parent_sha256"] and c["updates"] in (300,600,900),"resume provenance")
        p.require(m.digest(q.out/"candidate.pt")==c["selected_sha256"],"resume candidate mismatch")
        net=saved;opt=torch.optim.AdamW(net.parameters());opt.load_state_dict(c["optimizer"])
        rng.setstate(c["rng"]);torch.set_rng_state(c["torch_rng"]);begin=c["updates"];history=c["history"];selected=c["selected_step"];best=c["selected_metric"]
        tokens,targets,positions=c["tokens"],c["targets"],c["positions"]
    else:
        q.out.mkdir();shutil.copyfile(q.parent,q.out/"candidate.pt")
    def checkpoint(step,metric):
        native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+step,architecture=arch,
           parent_sha256=cfg["parent_sha256"],manifest_sha256=mh,validation_loss=metric["replay_loss"]),q.out/"candidate.pt")
    for i in range(begin+1,cfg["steps"]+1):
        p.require(time.monotonic()-start<cfg["wall_seconds"] and m.memory_mib()<cfg["ram_mib"],"resource budget")
        net.train();opt.zero_grad(set_to_none=True)
        batch=p.packed(rng.sample(tr,12),net.config["context"])
        loss,supervised=p.target_loss(net,batch,q.arm=="contrast")
        tokens+=int((batch[0]!=native.PAD).sum());targets+=int((batch[1]!=-100).sum());positions+=batch[0].numel()
        z,t,pad=mw.pair_batch(net,rng.sample(choices,8),rng);loss=loss+.5*z;tokens+=t;positions+=pad
        x,y=native.batch(replay,rng,8,net.config["context"]);loss=loss+.8*native.loss(net,x,y);tokens+=int((x!=native.PAD).sum());positions+=x.numel()
        p.require(torch.isfinite(loss).item(),"nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.);opt.step()
        if i%300==0:
            score=p.development(net,dv,cd,rv);take=p.eligible(score,base) and (selected==0 or p.rank(score,m.count(net),q.arm)<p.rank(best,m.count(net),q.arm))
            if take:best=score;selected=i;checkpoint(i,score)
            history.append(dict(step=i,metric=score,selected=take,supervised_loss=float(supervised.detach())))
            native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+i,architecture=arch,parent_sha256=cfg["parent_sha256"],manifest_sha256=mh,
              updates=i,optimizer=opt.state_dict(),rng=rng.getstate(),torch_rng=torch.get_rng_state(),history=history,selected_step=selected,selected_metric=best,selected_sha256=m.digest(q.out/"candidate.pt"),tokens=tokens,targets=targets,positions=positions),q.out/"resume.pt")
            print("PRAXIS_STEP",m.canonical(dict(arm=q.arm,step=i,correct=score["correct"],groups=score["groups"],paired=score["paired"],changed=score["changed"],choice=score["choice"],selected=take,loss=float(supervised.detach()))),flush=True)
    file=q.out/"candidate.pt";resume=q.out/"resume.pt"
    r=dict(format="naroth-praxis-receipt-v1",status="complete",backend="native-neural",arm=q.arm,run=q.run,commit=q.commit,manifest_sha256=mh,parent_sha256=cfg["parent_sha256"],
      candidate_sha256=m.digest(file),resume_sha256=m.digest(resume),candidate_bytes=file.stat().st_size,selected_step=selected,updates=cfg["steps"],resumed_from=begin,
      architecture=arch if selected else "byte",parameters=m.count(net),selected_parameters=m.count(net) if selected else m.count(parent),initial_logit_error=error,
      base=base,selected=best,history=history,tokens=tokens,target_tokens=targets,padded_positions=positions,seconds=time.monotonic()-start,cpu_seconds=time.process_time()-cpu,peak_mib=m.memory_mib())
    p.require(r["seconds"]<=cfg["wall_seconds"] and r["peak_mib"]<=cfg["ram_mib"] and file.stat().st_size<=cfg["checkpoint_limit"] and resume.stat().st_size<=32*1024*1024,"final bounds")
    m.save(q.out/"receipt.json",r)
    print("PRAXIS_WORKER",m.canonical({k:v for k,v in r.items() if k not in ("base","selected","history")}|{"correct":best["correct"],"groups":best["groups"],"choice":best["choice"],"paired":best["paired"],"base_correct":base["correct"]}),flush=True)
if __name__=="__main__":main()
