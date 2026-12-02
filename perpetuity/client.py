"""Offline native completion from the currently selected verified slot.
Cooperatively blocks activation while running. No arbitrary command execution.
"""
import argparse,fcntl,sys
from pathlib import Path
import bootstrap as b,verify as v
def complete(root,state,prompt,tokens):
    # The exclusive compute lease spans the actual completion subprocess.
    with (state/"compute.lock").open("a") as compute,(state/"work.lock").open("a") as lock:
        fcntl.flock(compute,fcntl.LOCK_EX)
        fcntl.flock(lock,fcntl.LOCK_SH)
        v.require(not (root/"pending.json").exists() and not v.ledger(root)["halted"],"activation recovery pending")
        name=v.pointer(root,"current");slot,m=v.installed(root,name,root/"control/owner.pub")
        c=v.model_contract(root);v.require(c and {"native.py","settings.py"}<=set(m["files"]),"native configuration unavailable")
        r=b.run_json([sys.executable,"-B",str(slot/"runtime.py"),"--state",str(state),"--identity",name,"--model-contract",str(root/"control/model.json"),"--prompt",prompt,"--tokens",str(tokens)],timeout=60,compute_fd=compute.fileno())
        v.require(set(r)=={"answer","backend","model_sha256","probe_output_sha256"} and r["backend"]=="native-neural" and r["model_sha256"]==c["sha256"] and r["probe_output_sha256"]==c["probe_output_sha256"] and type(r["answer"]) is str,"completion receipt")
        return r
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--state",type=Path,required=True);p.add_argument("--prompt",required=True);p.add_argument("--tokens",type=int,default=32);a=p.parse_args()
    print(v.canon(complete(a.root,a.state,a.prompt,a.tokens)).decode(),end="")
if __name__=="__main__":main()
