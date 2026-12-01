"""Actual process kills at durable development boundaries, then resume."""
import argparse,os,signal,sqlite3,subprocess,sys,time
from pathlib import Path
import autogenesis_ledger104 as l,self_develop96 as d
def main():
    p=argparse.ArgumentParser()
    for k in ("repo","state","v98","copy","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);a=p.parse_args();a.state.mkdir()
    cmd=[sys.executable,"-B","autogenesis_worker104.py","--repo",str(a.repo),"--state",str(a.state),"--v98",str(a.v98),"--copy",str(a.copy),"--image",a.image,"--seconds","600"]
    stops=[]
    for stage in ("reproduced","proposed","tested"):
        proc=subprocess.Popen(cmd+["--hold-after",stage],start_new_session=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        deadline=time.monotonic()+240;observed=None
        try:
            # Child emits a marker only after durable commit, but verify database too.
            while time.monotonic()<deadline:
                if proc.poll() is not None:raise RuntimeError(proc.stdout.read()[-6000:])
                if (a.state/"tasks.sqlite").exists():
                    with l.connect(a.state/"tasks.sqlite") as c:
                        row=c.execute("SELECT task,chain FROM dev_events WHERE phase=? ORDER BY rowid LIMIT 1",(stage,)).fetchone()
                        if row:
                            spec,phase,events,chain=l.task(c,row[0]);observed=(row[0],row[1],len(events));break
                time.sleep(.1)
            l.require(observed is not None,"stage timeout "+stage)
            os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
            l.require(proc.returncode<0,"actual process interruption")
            stops.append(dict(stage=stage,pid=proc.pid,task=observed[0],chain=observed[1],events=observed[2],returncode=proc.returncode))
            print("AUTOGENESIS_KILL",l.canonical(stops[-1]),flush=True)
        finally:
            if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
            proc.stdout.close()
    subprocess.run(cmd,timeout=360,check=True)
    subprocess.run(cmd+["--report","--out",str(a.out/"development.json")],timeout=30,check=True)
    result=d.load(a.out/"development.json")
    l.require(len(result["tasks"])==3 and all(r["phase"]=="awaiting_review" and len(r["events"])==5 for r in result["tasks"]),"complete DAG")
    with l.connect(a.state/"tasks.sqlite") as c:
        l.require(c.execute("SELECT count(*) FROM dev_events").fetchone()[0]==15 and c.execute("SELECT count(*) FROM dev_attempts WHERE status='committed'").fetchone()[0]==15,"no duplicate committed stages")
        for x in stops:l.require(c.execute("SELECT chain FROM dev_events WHERE task=? AND phase=?",(x["task"],x["stage"])).fetchone()==(x["chain"],),"receipt continuity")
        l.require(c.execute("PRAGMA integrity_check").fetchone()==("ok",),"database integrity")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    d.atomic(a.out/"interruption.json",dict(stops=stops,completed=3,committed_stages=15,source_unchanged=d.clean(a.repo),review_only=True))
    print("AUTOGENESIS_INTERRUPTION",l.canonical(stops),flush=True)
if __name__=="__main__":main()
