"""Managed child; diagnostic mode or an explicitly pinned native checkpoint.
No external inference and no model downloads. A bounded completion CLI is
available under the same verified slot; existing desktop adapters are separate.
"""
import contextlib
import argparse,hashlib,io,json,os,re,sqlite3,stat,sys
from pathlib import Path
def load_model(path):
    import torch,native
    c=json.loads(path.read_text())
    if c["architecture"]!="byte" or torch.__version__!=c["torch"]:raise ValueError("dependency/model contract")
    fd=os.open(c["checkpoint"],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or not 0<st.st_size<=128*1024*1024:raise ValueError("checkpoint bounds")
        raw=f.read(128*1024*1024+1)
    if hashlib.sha256(raw).hexdigest()!=c["sha256"]:raise ValueError("checkpoint digest")
    torch.set_num_threads(1)
    net,_=native.load(io.BytesIO(raw));net.eval()
    return net,c
def model_health(net,c):
    if net is None:return dict(backend="diagnostic-only")
    answer=net.generate_baseline("A short test:",8)
    digest=hashlib.sha256(answer.encode()).hexdigest()
    if digest!=c["probe_output_sha256"]:raise ValueError("native probe mismatch")
    return dict(backend="native-neural",model_sha256=c["sha256"],probe_output_sha256=digest)
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);p.add_argument("--identity",required=True);p.add_argument("--preflight",action="store_true");p.add_argument("--model-contract",type=Path);p.add_argument("--prompt");p.add_argument("--tokens",type=int,default=32);a=p.parse_args()
    source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    net,c=load_model(a.model_contract) if a.model_contract else (None,None)
    health=model_health(net,c)
    if a.prompt is not None:
        if net is None or not 1<=a.tokens<=64 or not 0<len(a.prompt.encode())<=4096 or len(a.prompt.encode())+a.tokens+1>net.config["context"]:raise ValueError("completion bounds")
        print(json.dumps(dict(answer=net.generate_baseline(a.prompt,a.tokens),**health)));return
    if a.preflight:
        with contextlib.closing(sqlite3.connect(":memory:")) as db, db:
            db.execute("create table health(value integer)");db.execute("insert into health values(42)");assert db.execute("select value from health").fetchone()[0]==42
        print(json.dumps(dict(protocol=1,source=source,ready=True,**(health if net is not None else {}))));return
    a.state.mkdir(exist_ok=True)
    # Real process responsiveness and transaction health in a dedicated DB.
    with contextlib.closing(sqlite3.connect(a.state/"perpetuity-health.sqlite")) as db, db:
        db.execute("create table if not exists health(id integer primary key, nonce text)");db.commit()
        for line in sys.stdin:
            try:
                q=json.loads(line);assert set(q)=={"nonce"} and isinstance(q["nonce"],str) and len(q["nonce"])==32
                db.execute("insert or replace into health values(1,?)",(q["nonce"],));db.commit()
                assert db.execute("select nonce from health where id=1").fetchone()[0]==q["nonce"]
                print(json.dumps(dict(protocol=1,pid=os.getpid(),identity=a.identity,source=source,nonce=q["nonce"],ready=True,sqlite=True,**model_health(net,c))),flush=True)
            except Exception:raise SystemExit(3)
if __name__=="__main__":main()
