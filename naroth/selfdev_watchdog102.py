#!/usr/bin/env python3
"""Supervise the work-queue service across crashes, with limits and a stop file.

The watchdog restarts the service only after an abnormal child exit. It does
not restart after a clean service stop (run limit, daily limit, stop file or no
eligible work). It also enforces an overall run limit and a restart limit.
"""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
import self_develop96 as d
import selfdev_queue100 as q

ROOT=Path(__file__).resolve().parent
FORMAT="seth-work-queue-watchdog-v1"
STATUS_NAME="watchdog-status.json"
DEFAULT_MAX_RESTARTS=3
MAX_RESTARTS_LIMIT=20
CLEAN_STOP_REASONS=frozenset(("stop_file","run_limit","daily_limit","no_acceptable_entry"))

def stop_path(args):
    return Path(args.stop_file) if getattr(args,"stop_file",None) is not None else Path(args.state)/q.SERVICE_STOP_NAME

def _write_status(state,record):
    state=Path(state)
    if state.is_symlink() or (state.exists() and not state.is_dir()):
        raise ValueError("invalid watchdog state directory")
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=state/STATUS_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid watchdog status path")
    d.atomic(path,record)
    return record

def _read_heartbeat(state):
    try:return q.load_service_heartbeat(state)
    except (OSError,ValueError,TypeError):return None

def _run_count(state):
    try:return len(q.load_run_log(state))
    except (OSError,ValueError,TypeError):return 0

def service_command(args,max_runs):
    cmd=[sys.executable,"-B",str(args.service_script),"service",
         "--state",str(args.state),"--config",str(args.config),
         "--max-runs",str(max_runs),"--daily-limit",str(args.daily_limit),
         "--stop-file",str(stop_path(args)),"--max-risk",str(args.max_risk),
         "--cooldown-seconds",str(args.cooldown_seconds),
         "--refusal-wait",str(args.refusal_wait),
         "--discover-limit",str(args.discover_limit)]
    if args.review_key:cmd.extend(["--review-key",str(args.review_key)])
    if args.local_runner:cmd.append("--local-runner")
    if args.discover:cmd.append("--discover")
    if args.discover_tests:cmd.append("--discover-tests")
    for module in args.discover_test_module or []:cmd.extend(["--discover-test-module",module])
    return cmd

def run_watchdog(args,launch=None,poll=None):
    """Run the watchdog loop. `launch` and `poll` are test hooks."""
    if type(args.max_restarts) is not int or isinstance(args.max_restarts,bool) or not 0<=args.max_restarts<=MAX_RESTARTS_LIMIT:
        raise ValueError("invalid watchdog maximum restarts")
    if args.max_total_runs is not None and (type(args.max_total_runs) is not int or isinstance(args.max_total_runs,bool) or args.max_total_runs<1):
        raise ValueError("invalid watchdog maximum total runs")
    if args.max_seconds is not None and (isinstance(args.max_seconds,bool) or not isinstance(args.max_seconds,(int,float)) or args.max_seconds<=0):
        raise ValueError("invalid watchdog maximum seconds")
    stop=stop_path(args)
    started_wall=int(time.time());started_mono=time.monotonic()
    history=[]
    base=dict(format=FORMAT,state=str(args.state),service_script=str(args.service_script),
              stop_file=str(stop),max_restarts=args.max_restarts,
              max_total_runs=args.max_total_runs,max_seconds=args.max_seconds,
              max_runs=args.max_runs,started_at=started_wall,pid=os.getpid())
    def emit(event,record):
        entry=dict(event=event,at=int(time.time()))
        for key in ("status","reason","clean","child_pid","child_returncode","launches","restarts",
                    "runs_completed","heartbeat_stop_reason","child_max_runs"):
            if key in record:entry[key]=record[key]
        history.append(entry)
        record=dict(record,history=list(history),updated_at=int(time.time()))
        _write_status(args.state,record)
        print("WATCHDOG102 "+d.canonical(dict(record,event=event)),flush=True)
    if stop.exists() or stop.is_symlink():
        final=dict(base,status="stopped",reason="stop_file",clean=True,launches=0,restarts=0,
                   runs_completed=_run_count(args.state),heartbeat_stop_reason=None,
                   child_pid=None,child_returncode=None,finished_at=int(time.time()))
        emit("stop",final);return final
    if launch is None:
        def launch(cmd):
            return subprocess.Popen(cmd,cwd=str(ROOT),stdin=subprocess.DEVNULL)
    if poll is None:
        def poll(proc,timeout):
            try:return proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:return None
    restarts=0;launches=0;last_rc=None;last_pid=None;last_child_runs=None
    while True:
        runs_now=_run_count(args.state)
        if args.max_total_runs is not None and runs_now>=args.max_total_runs:
            final=dict(base,status="stopped",reason="overall_limit",clean=True,
                       launches=launches,restarts=restarts,child_pid=last_pid,
                       child_returncode=last_rc,child_max_runs=last_child_runs,
                       runs_completed=runs_now,heartbeat_stop_reason=None,
                       detail="maximum total work cycles reached",
                       finished_at=int(time.time()))
            emit("stop",final);return final
        if stop.exists() or stop.is_symlink():
            final=dict(base,status="stopped",reason="stop_file",clean=True,
                       launches=launches,restarts=restarts,child_pid=last_pid,
                       child_returncode=last_rc,child_max_runs=last_child_runs,
                       runs_completed=runs_now,heartbeat_stop_reason=None,
                       finished_at=int(time.time()))
            emit("stop",final);return final
        if args.max_seconds is not None and time.monotonic()-started_mono>=args.max_seconds:
            final=dict(base,status="stopped",reason="watchdog_time_limit",clean=False,
                       launches=launches,restarts=restarts,child_pid=last_pid,
                       child_returncode=last_rc,child_max_runs=last_child_runs,
                       runs_completed=runs_now,heartbeat_stop_reason=None,
                       detail="watchdog time limit reached",
                       finished_at=int(time.time()))
            emit("stop",final);return final
        child_runs=args.max_runs
        if args.max_total_runs is not None:
            child_runs=min(child_runs,args.max_total_runs-runs_now)
        cmd=service_command(args,child_runs)
        launches+=1
        proc=launch(cmd)
        last_pid=getattr(proc,"pid",None);last_child_runs=child_runs
        running=dict(base,status="running",reason="child_started",clean=None,
                     launches=launches,restarts=restarts,child_pid=last_pid,
                     child_returncode=None,child_max_runs=child_runs,
                     runs_completed=runs_now,heartbeat_stop_reason=None,
                     command=cmd,finished_at=None)
        emit("launch",running)
        while True:
            if stop.exists() or stop.is_symlink():
                # Let the service observe the stop file after its active cycle.
                pass
            rc=poll(proc,0.5)
            if rc is not None:break
            if args.max_seconds is not None and time.monotonic()-started_mono>=args.max_seconds:
                try:
                    if proc.poll() is None:proc.terminate()
                    poll(proc,5)
                    if proc.poll() is None:proc.kill()
                except (OSError,subprocess.SubprocessError):pass
                rc=proc.poll()
                if rc is None:rc=-9
                break
        last_rc=rc
        heartbeat=_read_heartbeat(args.state)
        heartbeat_stop=heartbeat.get("stop_reason") if isinstance(heartbeat,dict) else None
        clean=(rc==0 and isinstance(heartbeat,dict) and heartbeat.get("alive") is False
               and heartbeat.get("status")=="stopped" and heartbeat_stop in CLEAN_STOP_REASONS)
        runs_now=_run_count(args.state)
        completed=dict(base,status="stopped",reason=("clean_service_stop" if clean else "child_exit"),
                       clean=clean,launches=launches,restarts=restarts,child_pid=last_pid,
                       child_returncode=rc,child_max_runs=last_child_runs,
                       runs_completed=runs_now,heartbeat_stop_reason=heartbeat_stop,
                       finished_at=None)
        if stop.exists() or stop.is_symlink():
            stop_clean=bool(clean and rc==0)
            final=dict(completed,reason="stop_file",clean=stop_clean,
                       detail=None if stop_clean else "stop file observed after abnormal child exit",
                       finished_at=int(time.time()))
            emit("stop",final);return final
        if clean:
            final=dict(completed,reason=heartbeat_stop,finished_at=int(time.time()))
            emit("stop",final);return final
        if args.max_total_runs is not None and runs_now>=args.max_total_runs:
            final=dict(completed,reason="overall_limit",clean=bool(clean and rc==0),
                       detail="maximum total work cycles reached after child exit",
                       finished_at=int(time.time()))
            emit("stop",final);return final
        if restarts>=args.max_restarts:
            final=dict(completed,status="stopped",reason="restart_limit",clean=False,
                       detail="watchdog maximum restarts reached",
                       finished_at=int(time.time()))
            emit("stop",final);return final
        restarts+=1
        restarting=dict(completed,status="restarting",reason="child_abnormal_exit",
                        clean=False,restarts=restarts,finished_at=None)
        emit("restart",restarting)
        time.sleep(max(0.0,float(args.restart_delay)))

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state",type=Path,required=True)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--review-key")
    p.add_argument("--local-runner",action="store_true")
    p.add_argument("--max-risk",type=int,default=q.MAX_ACCEPTABLE_RISK)
    p.add_argument("--max-runs",type=int,default=q.DEFAULT_SERVICE_MAX_RUNS)
    p.add_argument("--daily-limit",type=int,default=q.DEFAULT_SERVICE_DAILY_LIMIT)
    p.add_argument("--stop-file",type=Path,default=None)
    p.add_argument("--cooldown-seconds",type=float,default=q.DEFAULT_SERVICE_COOLDOWN)
    p.add_argument("--refusal-wait",type=float,default=q.DEFAULT_SERVICE_REFUSAL_WAIT)
    p.add_argument("--discover",action="store_true")
    p.add_argument("--discover-limit",type=int,default=q.DEFAULT_DISCOVERY_LIMIT)
    p.add_argument("--discover-tests",action="store_true")
    p.add_argument("--discover-test-module",action="append",default=None)
    p.add_argument("--service-script",type=Path,default=ROOT/"selfdev_queue100.py")
    p.add_argument("--max-restarts",type=int,default=DEFAULT_MAX_RESTARTS)
    p.add_argument("--max-total-runs",type=int,default=None)
    p.add_argument("--max-seconds",type=float,default=None)
    p.add_argument("--restart-delay",type=float,default=0.5)
    return p

def main(argv=None):
    args=parser().parse_args(argv)
    try:
        result=run_watchdog(args)
    except (OSError,ValueError,TypeError) as exc:
        payload=dict(format=FORMAT,status="refused",reason=str(exc)[:400])
        print("WATCHDOG102 "+d.canonical(payload),flush=True)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
