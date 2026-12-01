"""Kill inside an actual networkless Docker observation and at a committed boundary.
Only temporary hosted CI state; exact source unchanged."""
import argparse,os,signal,sqlite3,subprocess,sys,time
from pathlib import Path
import autogenesis_ledger104 as ledger,genesis_cogs105 as g,self_develop96 as d
def children(pid):
    try:return [int(x) for x in Path(f"/proc/{pid}/task/{pid}/children").read_text().split()]
    except (OSError,ValueError):return []
def docker_child(pid):
    for child in children(pid):
        try:
            args=[os.fsdecode(x) for x in Path(f"/proc/{child}/cmdline").read_bytes().split(b"\0") if x]
        except OSError:continue
        if args and Path(args[0]).name=="docker" and "run" in args and "--name" in args:
            name=args[args.index("--name")+1]
            if name.startswith("seth-exp-"):return child,name
    return None
def kill(proc):
    if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
def snapshot(state):
    with ledger.connect(state/"tasks.sqlite") as db:
        attempts=db.execute("SELECT task,stage,attempt,status FROM dev_attempts ORDER BY rowid").fetchall()
        events=db.execute("SELECT task,phase,chain FROM dev_events ORDER BY rowid").fetchall()
        reservations=db.execute("SELECT task,stage,attempt,seconds FROM cog_reservations ORDER BY rowid").fetchall()
        return dict(attempts=attempts,events=events,reservations=reservations,seconds=sum(r[-1] for r in reservations))
def main():
    p=argparse.ArgumentParser()
    for k in ("repo","state","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);q=p.parse_args();q.out.mkdir();q.state.mkdir()
    root=q.repo.resolve();base=d.oid(root)
    cmd=[sys.executable,"-B",str(root/"genesis_search105.py"),"--repo",str(root),"--state",str(q.state),"--out",str(q.out/"plan.json"),"--mode","deterministic","--image",q.image]
    with (q.out/"first.log").open("wb") as f:
        proc=subprocess.Popen(cmd,cwd=root,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        container=None;first_pid=proc.pid
        try:
            end=time.monotonic()+45
            while time.monotonic()<end:
                if proc.poll() is not None:raise ValueError("worker exited before sandbox")
                hit=docker_child(proc.pid)
                if hit:
                    child,container=hit
                    kill(proc);break
                time.sleep(.005)
            g.need(container is not None and proc.returncode==-9,"real in-stage kill not observed")
        finally:
            kill(proc)
            if container:subprocess.run(["docker","rm","-f",container],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
    interrupted=snapshot(q.state);g.need(len(interrupted["attempts"])==1 and interrupted["attempts"][0][1:]==("reproduced",1,"running") and not interrupted["events"] and interrupted["seconds"]==40,"reserved interrupted attempt")
    with (q.out/"second.log").open("wb") as f:
        proc=subprocess.Popen(cmd+["--hold","reproduced"],cwd=root,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            end=time.monotonic()+60;committed=None
            while time.monotonic()<end:
                if proc.poll() is not None:raise ValueError("worker exited before committed boundary")
                s=snapshot(q.state)
                if len(s["events"])==1:committed=s;kill(proc);break
                time.sleep(.05)
            g.need(committed is not None and proc.returncode==-9,"committed boundary kill")
        finally:kill(proc)
    g.need(committed["seconds"]==80 and committed["attempts"][0][-1]=="interrupted" and committed["attempts"][1][-1]=="committed","reservation retained")
    subprocess.run(cmd,cwd=root,timeout=300,check=True)
    final=snapshot(q.state);g.need(final["events"][0]==committed["events"][0] and len(final["events"])==15 and len({(r[0],r[1]) for r in final["events"]})==15,"receipt continuity")
    g.need(final["seconds"]==970 and sum(x[-1]=="interrupted" for x in final["attempts"])==1 and sum(x[-1]=="committed" for x in final["attempts"])==15,"no reset or duplicate effects")
    g.need(d.clean(root) and d.oid(root)==base,"source unchanged")
    report=dict(format="genesis-recovery-v1",source=base,first_kill=dict(worker_pid=first_pid,docker_child=child,container=container,signal="SIGKILL",scope="actual observed Docker subprocess"),interrupted=interrupted,committed=committed,final=final,production_authorized=False)
    d.atomic(q.out/"recovery.json",report)
    print("GENESIS_RECOVERY",g.canonical(dict(stage_interrupt=True,boundary_interrupt=True,committed_stages=len(final["events"]),reserved_seconds=final["seconds"],interrupted_attempts=1,source=base)),flush=True)
if __name__=="__main__":main()
