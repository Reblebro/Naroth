"""Managed Naroth service protocol; runs as the selected slot's child.
A diagnostic runtime, not a replacement for existing chat/inference services.
"""
import argparse,hashlib,json,os,sqlite3,sys
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);p.add_argument("--identity",required=True);p.add_argument("--preflight",action="store_true");a=p.parse_args()
    source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if a.preflight:
        with sqlite3.connect(":memory:") as db:
            db.execute("create table health(value integer)");db.execute("insert into health values(42)");assert db.execute("select value from health").fetchone()[0]==42
        print(json.dumps(dict(protocol=1,source=source,ready=True)));return
    a.state.mkdir(exist_ok=True)
    # Real process responsiveness and transaction health in a dedicated DB.
    with sqlite3.connect(a.state/"perpetuity-health.sqlite") as db:
        db.execute("create table if not exists health(id integer primary key, nonce text)");db.commit()
        for line in sys.stdin:
            try:
                q=json.loads(line);assert set(q)=={"nonce"} and isinstance(q["nonce"],str) and len(q["nonce"])==32
                db.execute("insert or replace into health values(1,?)",(q["nonce"],));db.commit()
                assert db.execute("select nonce from health where id=1").fetchone()[0]==q["nonce"]
                print(json.dumps(dict(protocol=1,pid=os.getpid(),identity=a.identity,source=source,nonce=q["nonce"],ready=True,sqlite=True,backend="diagnostic-only")),flush=True)
            except Exception:raise SystemExit(3)
if __name__=="__main__":main()
