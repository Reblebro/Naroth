"""Read-only, bounded research observation for Naroth node consumers.
No inference, command execution, networking, credential access, or activation.
A recent observation is not evidence that the model is currently running.
"""
import argparse,hashlib,json,os,re,stat,time
from pathlib import Path

def require(v,message):
    if not v:raise ValueError(message)
def read(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno());require(stat.S_ISREG(s.st_mode) and s.st_size<=limit,"file bounds")
        data=f.read(limit+1);require(len(data)<=limit,"file limit");return data
def sha(raw):return hashlib.sha256(raw).hexdigest()
def parse(raw):
    def pairs(items):
        out={}
        for k,v in items:
            require(k not in out,"duplicate JSON field");out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("invalid number")))
def check(status,evaluation,now,max_age=3600):
    r=parse(status);e=parse(evaluation)
    require(type(r) is dict and type(e) is dict,"object required")
    version=r.get("format")
    common={"format","run","phase","active","parent_sha256","preferred","benchmark","before","after","total","free_before","free_after","evaluation_sha256","waypoint_checkpoint","observed_at","production_activated"}
    if version=="naroth-research-observation-v1":
        require(set(r)==common|{"candidate_sha256","winner"} and r["benchmark"]=="naroth-multiplicity-reserve-v3","v1 schema")
        selected=r["winner"];candidate=r["candidate_sha256"];free_total=48
        require(selected in ("parent","control","depth","compose"),"v1 strategy")
    elif version=="naroth-research-observation-v2":
        require(set(r)==common|{"backend","checkpoint_sha256","selected","scope","free_total"} and r["benchmark"]=="naroth-praxis-reserve-v4","v2 schema")
        selected=r["selected"];candidate=r["checkpoint_sha256"];free_total=r["free_total"]
        require(selected in ("parent","generative","copy","contrast") and r["backend"]=="native-neural" and r["scope"]==e.get("scope") and free_total==48,"v2 identity")
    else:raise ValueError("unsupported observation version")
    require(r["phase"]=="review_only" and r["active"] is False and r["production_activated"] is False and e.get("production_authorized") is False and e.get("installed") is False,"activation claim")
    require(r["preferred"] in ("parent",selected) and re.fullmatch(r"[0-9]{1,24}",r["run"]),"review identity")
    for h in (candidate,r["parent_sha256"],r["evaluation_sha256"]):require(type(h) is str and re.fullmatch(r"[a-f0-9]{64}",h),"digest")
    require(sha(evaluation)==r["evaluation_sha256"],"evaluation digest")
    require(e["benchmark"]==r["benchmark"] and e["candidate_sha256"]==candidate and e["parent_sha256"]==r["parent_sha256"] and e["selection" if version=="naroth-research-observation-v1" else "selected"]==selected and e["preferred"]==r["preferred"],"evidence identity")
    require(type(r["total"]) is int and r["total"]==240 and type(free_total) is int,"denominator")
    for k,field,limit in (("before","before",240),("after","after",240),("free_before","free_before",free_total),("free_after","free_after",free_total)):
        require(type(r[k]) is int and 0<=r[k]<=limit and e[field]["correct"]==r[k] and e[field]["total"]==limit,"score mismatch")
    require(type(now) is int and type(max_age) is int and 1<=max_age<=86400 and type(r["observed_at"]) is int and 0<r["observed_at"]<=now and type(r["waypoint_checkpoint"]) is int and r["waypoint_checkpoint"]>0,"time/waypoint bounds")
    age=now-r["observed_at"]
    return dict(format="naroth-node-observation-v1",origin="native-neural",run=r["run"],benchmark=r["benchmark"],scope="forced-choice proxy; constructive supplement",phase="review_only",live_inference=False,production_activated=False,selected=selected,preferred=r["preferred"],parent_sha256=r["parent_sha256"],candidate_sha256=candidate,evaluation_sha256=r["evaluation_sha256"],before=r["before"],after=r["after"],total=240,free_before=r["free_before"],free_after=r["free_after"],free_total=free_total,observed_at=r["observed_at"],age_seconds=age,recent_observation=age<=max_age,waypoint_checkpoint=r["waypoint_checkpoint"])
def main():
    p=argparse.ArgumentParser();p.add_argument("--status",type=Path,required=True);p.add_argument("--evaluation",type=Path,required=True);p.add_argument("--max-age",type=int,default=3600);a=p.parse_args()
    print(json.dumps(check(read(a.status,16384),read(a.evaluation,2*1024*1024),int(time.time()),a.max_age),sort_keys=True))
if __name__=="__main__":main()
