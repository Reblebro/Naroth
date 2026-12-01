"""Redacted read-only node observation. Local process check, not remote proof."""
import argparse,os,re,time
from pathlib import Path
import verify as v
def observe(root,now=None,max_age=900):
    now=int(time.time()) if now is None else now
    s=v.get(root/"status.json",{});p=s.get("process");current=v.pointer(root,"current")
    fresh=type(s.get("checked")) is int and 0<=now-s["checked"]<=max_age
    live=False
    if fresh and isinstance(p,dict) and type(p.get("pid")) is int and p["pid"]>1 and p.get("slot")==current and current:
        try:
            slot,m=v.installed(root,current,root/"control/owner.pub")
            cmd=(Path("/proc")/str(p["pid"])/"cmdline").read_bytes().split(b"\0")
            live=os.fsencode(slot/"runtime.py") in cmd and os.fsencode(current) in cmd and p.get("source")==m["files"]["runtime.py"]["sha256"] and p.get("ready") is True
        except (OSError,ValueError,KeyError):pass
    return dict(format="naroth-node-update-v1",phase=s.get("phase","unknown") if fresh else "stale",active=current,previous=v.pointer(root,"previous"),checked=s.get("checked"),last_contact=s.get("last_contact"),process_live=live,ready=live and fresh,backend=p.get("backend") if live else None,model_sha256=p.get("model_sha256") if live else None,scope="local observation; no remote authority")
def development(root,state,now=None):
    now=int(time.time()) if now is None else now
    r=v.get(state/"continuance/status.json",{});s=observe(root,now)
    fresh=type(r.get("checked")) is int and 0<=now-r["checked"]<=900
    allowed={"phase","checked","authority","source","slot","candidate","task","reserved_seconds","reason","worker_pid"}
    result={k:x for k,x in r.items() if k in allowed and type(x) in (str,int,type(None))} if fresh else {"phase":"stale"}
    result.update(format="naroth-node-development-v1",runtime_live=s["process_live"],active=s["active"])
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--development-state",type=Path);a=p.parse_args();print(v.canon(development(a.root,a.development_state) if a.development_state else observe(a.root)).decode(),end="")
if __name__=="__main__":main()
