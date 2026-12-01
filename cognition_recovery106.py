"""Real hosted SIGKILL/restart witness for the Cognition task ledger.
Only kills the process group created by this test; no owner-host changes."""
import argparse,os,signal,subprocess,sys,time
from pathlib import Path
import autogenesis_ledger104 as l,genesis_cogs105 as g,self_develop96 as d
def need(ok,msg):g.need(ok,msg)
def children(pid):
    try:return [int(x) for x in Path(f"/proc/{pid}/task/{pid}/children").read_text().split()]
    except (OSError,ValueError):return []
def docker(pid):
    for child in children(pid):
        try:a=[os.fsdecode(x) for x in Path(f"/proc/{child}/cmdline").read_bytes().split(b"\0") if x]
        except OSError:continue
        if a and Path(a[0]).name=="docker" and "run" in a and "--name" in a:
            n=a[a.index("--name")+1]
            if n.startswith("seth-exp-"):return child,n
    return None
def kill(proc):
    if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
def snapshot(state):
    with l.connect(state/"tasks.sqlite") as db:
        a=db.execute("SELECT task,stage,attempt,status FROM dev_attempts ORDER BY rowid").fetchall()
        e=db.execute("SELECT task,phase,chain FROM dev_events ORDER BY rowid").fetchall()
        r=db.execute("SELECT task,stage,attempt,seconds FROM cognition_reservations ORDER BY rowid").fetchall()
        return dict(attempts=a,events=e,reservations=r,seconds=sum(x[-1] for x in r))
def main():
    p=argparse.ArgumentParser()
    for k in ("repo","state","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);q=p.parse_args();q.out.mkdir();q.state.mkdir()
    root=q.repo.resolve();base=d.oid(root);need(d.clean(root),"clean exact source")
    cmd=[sys.executable,"-B",str(root/"cognition_runner106.py"),"run","--source",base,"--image",q.image,"--state",str(q.state),"--out",str(q.out/"result"),"--mode","cold","--only","queue-release"]
    with (q.out/"first.log").open("wb") as f:
        proc=subprocess.Popen(cmd,cwd=root,stdout=f,stderr=subprocess.STDOUT,start_new_session=True);pid=proc.pid;name=None
        try:
            end=time.monotonic()+45
            while time.monotonic()<end:
                need(proc.poll() is None,"exited before sandbox")
                hit=docker(proc.pid)
                if hit:child,name=hit;kill(proc);break
                time.sleep(.005)
            need(name is not None and proc.returncode==-9,"in-stage kill")
        finally:
            kill(proc)
            if name:subprocess.run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
    interrupted=snapshot(q.state)
    need(len(interrupted["attempts"])==1 and interrupted["attempts"][0][1:]==("reproduced",1,"running") and not interrupted["events"] and interrupted["seconds"]==20,"first reservation")
    with (q.out/"second.log").open("wb") as f:
        proc=subprocess.Popen(cmd+["--hold","reproduced"],cwd=root,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            end=time.monotonic()+60;committed=None
            while time.monotonic()<end:
                need(proc.poll() is None,"exited before committed stage")
                s=snapshot(q.state)
                if len(s["events"])==1:committed=s;kill(proc);break
                time.sleep(.05)
            need(committed is not None and proc.returncode==-9,"boundary kill")
        finally:kill(proc)
    need(committed["seconds"]==40 and committed["attempts"][0][-1]=="interrupted" and committed["attempts"][1][-1]=="committed","interrupted work charged")
    # Respect stop before starting another stage, then explicitly resume.
    (q.state/"pause").touch();subprocess.run(cmd,cwd=root,check=True,timeout=20);need(snapshot(q.state)==committed,"pause changes state");(q.state/"pause").unlink()
    subprocess.run(cmd,cwd=root,check=True,timeout=120)
    final=snapshot(q.state)
    need(final["events"][0]==committed["events"][0] and len(final["events"])==5 and len({(x[0],x[1]) for x in final["events"]})==5,"exact continuation")
    need(final["seconds"]==165 and sum(x[-1]=="interrupted" for x in final["attempts"])==1 and sum(x[-1]=="committed" for x in final["attempts"])==5,"reservation retention")
    need(d.clean(root) and d.oid(root)==base,"source unchanged")
    report=dict(format="cognition-recovery-v1",source=base,in_stage=dict(pid=pid,docker_child=child,container=name,signal="SIGKILL"),interrupted=interrupted,committed=committed,final=final,pause_verified=True,production_authorized=False)
    d.atomic(q.out/"recovery.json",report)
    print("COGNITION_RECOVERY",g.canonical(dict(source=base,stages=5,reserved_seconds=165,in_stage=True,boundary=True,pause=True,interrupted_attempts=1)),flush=True)
if __name__=="__main__":main()
