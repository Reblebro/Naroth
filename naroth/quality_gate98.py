#!/usr/bin/env python3
"""One-command owner quality gate with a JSON report in the state directory."""
import argparse,json,os,re,shlex,subprocess,sys,tempfile,time
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parent
FORMAT="seth-quality-gate-v1"
REPORT_NAME="quality-report.json"
SUITE_TIMEOUT=600
FOCUSED=("test_self_develop96","test_self_evolve97","test_selfdev_rollback96","test_selfdev_supervisor97","test_selfdev_queue100","test_selfdev_discovery101","test_selfdev_repair101","test_selfdev_watchdog102","test_drain_record")
TARGETED=("test_project_patch71","tests.test_acorn_verification","test_acorn")
WIDER=("test_synthesis65","test_chat65","test_exploration_chat","test_release_updater",
       "test_code_gate69","test_project_triage70","test_project_patch71","test_boundary72",
       "test_native_reason81","test_self_evolve97","test_self_develop96",
       "test_selfdev_rollback96","test_seth_code91","test_project_logs44",
       "test_build_report49","test_project_review","test_hardware_refactor",
       "test_selfdev_supervisor97","test_selfdev_queue100","test_selfdev_discovery101","test_selfdev_repair101","test_selfdev_watchdog102","test_drain_record","test_quality_gate98","test_selfdev_evidence_portability98","test_selfdev_evidence_share99","test_environment_doctor98")
E2E=("test_selfdev_local_e2e97",)
SUITE_NAMES=("focused","targeted","wider","end_to_end")

def suite_commands():
    def cmd(modules):return [sys.executable,"-B","-m","unittest","-v",*modules]
    rows=[dict(name="focused",modules=FOCUSED),dict(name="targeted",modules=TARGETED),
          dict(name="wider",modules=WIDER),dict(name="end_to_end",modules=E2E)]
    for row in rows:
        row["argv"]=cmd(row["modules"]);row["command"]=shlex.join(row["argv"])
    return rows

def _flatten_only(only):
    if only is None:return None
    tokens=[]
    if isinstance(only,str):tokens=[only]
    else:
        for item in only:
            if isinstance(item,(list,tuple)):tokens.extend(item)
            elif isinstance(item,str):tokens.append(item)
            else:raise ValueError("invalid quality gate suite selection")
    names=[]
    for token in tokens:
        if type(token) is not str:raise ValueError("invalid quality gate suite selection")
        for part in token.split(","):
            part=part.strip()
            if part and part not in names:names.append(part)
    known=[row["name"] for row in suite_commands()]
    unknown=[name for name in names if name not in known]
    if unknown:raise ValueError("unknown quality gate suite: "+", ".join(unknown))
    if not names:raise ValueError("no quality gate suites selected")
    return names

def select_suite_commands(only=None):
    rows=suite_commands()
    selected=_flatten_only(only)
    if selected is None:return rows
    return [row for row in rows if row["name"] in selected]

def _iso(ts):
    return datetime.fromtimestamp(ts,timezone.utc).isoformat().replace("+00:00","Z")

def _existing_suites(state):
    path=Path(state)/REPORT_NAME
    if path.is_symlink() or not path.is_file():return {}
    try:old=json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError,UnicodeDecodeError):return {}
    if type(old) is not dict or old.get("format")!=FORMAT or type(old.get("suites")) is not dict:
        return {}
    fallback=old.get("finished_at")
    if type(fallback) is not int:fallback=old.get("written_at")
    if type(fallback) is not int:fallback=int(time.time())
    existing={}
    for name,row in old["suites"].items():
        if name in SUITE_NAMES and type(row) is dict and row.get("status") in ("passed","failed","skipped"):
            entry=dict(row)
            if "tests_skipped" not in entry:entry["tests_skipped"]=0
            if type(entry.get("last_run_at")) is not int:entry["last_run_at"]=fallback
            if type(entry.get("last_run_iso")) is not str:entry["last_run_iso"]=_iso(entry["last_run_at"])
            if type(entry.get("stale")) is not bool:entry["stale"]=False
            existing[name]=entry
    return existing

def _suite_entry(row):
    entry={key:row[key] for key in ("name","status","exit_code","seconds","tests_run",
                                    "tests_passed","tests_failed","tests_skipped","command","modules","argv","output_tail",
                                    "last_run_at","last_run_iso")}
    entry["stale"]=False
    return entry

def parse_unittest_counts(output,exit_code):
    ran=re.search(r"Ran (\d+) tests? in",output)
    total=int(ran.group(1)) if ran else None
    failed=0
    match=re.search(r"FAILED \(([^)]*)\)",output)
    if match:
        for key,value in re.findall(r"(failures|errors)=(\d+)",match.group(1)):
            failed+=int(value)
    skipped=0
    skipped_match=re.search(r"skipped=(\d+)",output)
    if skipped_match:skipped=int(skipped_match.group(1))
    if exit_code!=0:
        if failed==0:failed=1
        passed=max(0,(total if total is not None else 0)-failed-skipped)
    else:
        passed=max(0,(total if total is not None else 1)-skipped) if total is not None else 1
    return dict(tests_run=total if total is not None else 0,
                tests_passed=passed,tests_failed=failed,tests_skipped=skipped)

def write_report(state,report):
    state=Path(state)
    if state.is_symlink() or (state.exists() and not state.is_dir()):
        raise ValueError("invalid quality gate state directory")
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=state/REPORT_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid quality gate report path")
    fd,tmp=tempfile.mkstemp(dir=state,prefix=".quality-report-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(report,f,sort_keys=True,indent=2,ensure_ascii=True)
            f.write("\n");f.flush();os.fsync(f.fileno())
        os.chmod(tmp,0o600)
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return path

def run_gate(state,fast=False,runner=None,only=None):
    runner=runner or subprocess.run
    started=time.monotonic()
    started_at=int(time.time())
    existing_suites=_existing_suites(state)
    selected=select_suite_commands(only)
    commands=[]
    for suite in selected:
        skipped=bool(fast and suite["name"]=="end_to_end")
        row=dict(name=suite["name"],modules=list(suite["modules"]),argv=list(suite["argv"]),
                 command=suite["command"],status="skipped" if skipped else "passed",
                 exit_code=None,seconds=0.0,tests_run=0,tests_passed=0,tests_failed=0,tests_skipped=0,output_tail="",
                 last_run_at=None,last_run_iso=None)
        if skipped:
            row["last_run_at"]=int(time.time());row["last_run_iso"]=_iso(row["last_run_at"])
            commands.append(row);continue
        t0=time.monotonic()
        try:
            proc=runner(suite["argv"],cwd=str(ROOT),capture_output=True,text=True,timeout=SUITE_TIMEOUT)
            exit_code=proc.returncode
            output="\n".join(part for part in (getattr(proc,"stdout",""),getattr(proc,"stderr","")) if part)
        except (OSError,subprocess.SubprocessError) as exc:
            exit_code=1
            output=str(exc)
        row["seconds"]=round(time.monotonic()-t0,3)
        row["exit_code"]=exit_code
        row["status"]="passed" if exit_code==0 else "failed"
        row.update(parse_unittest_counts(output,exit_code))
        if row["tests_skipped"]>0:
            row["status"]="failed"
            if row["exit_code"]==0:row["exit_code"]=1
            row["output_tail"]=("skipped tests are not allowed\n"+output)[-2000:]
        elif exit_code==0 and row["tests_run"]<=0:
            row["status"]="failed";row["exit_code"]=1;row["tests_failed"]=max(1,row["tests_failed"])
            row["output_tail"]=("no tests ran\n"+output)[-2000:]
        elif exit_code!=0:
            row["output_tail"]=output[-2000:]
        row["last_run_at"]=int(time.time());row["last_run_iso"]=_iso(row["last_run_at"])
        commands.append(row)
    finished_at=int(time.time())
    written_at=int(time.time())
    written_at_iso=datetime.fromtimestamp(written_at,timezone.utc).isoformat().replace("+00:00","Z")
    end_to_end_skipped=any(c["name"]=="end_to_end" and c["status"]=="skipped" for c in commands)
    exit_code=0 if all(c["status"] in ("passed","skipped") for c in commands) else 1
    run_names={c["name"] for c in commands}
    suites=dict(existing_suites)
    for name,entry in suites.items():
        if name not in run_names:entry["stale"]=True
    for row in commands:suites[row["name"]]=_suite_entry(row)
    stale_suites=[name for name in SUITE_NAMES if name in suites and suites[name].get("stale")]
    if exit_code!=0 or any(c["status"]=="failed" for c in commands):
        overall_state="fail"
    elif all(name in suites and not suites[name].get("stale") and suites[name].get("status")=="passed"
             for name in SUITE_NAMES):
        overall_state="pass"
    else:
        overall_state="partial"
    report=dict(format=FORMAT,started_at=started_at,finished_at=finished_at,
                written_at=written_at,written_at_iso=written_at_iso,fast=bool(fast),
                state=overall_state,selected_suites=[c["name"] for c in commands],
                end_to_end_skipped=end_to_end_skipped,
                end_to_end_skip_reason="fast mode: strict local end-to-end test was skipped" if end_to_end_skipped else None,
                total_seconds=round(time.monotonic()-started,3),exit_code=exit_code,
                commands=commands,suites=suites,stale_suites=stale_suites,
                passed=sum(c["tests_passed"] for c in commands),
                failed=sum(c["tests_failed"] for c in commands),
                tests_run=sum(c["tests_run"] for c in commands),
                tests_skipped=sum(c["tests_skipped"] for c in commands),
                commands_passed=sum(c["status"]=="passed" for c in commands),
                commands_failed=sum(c["status"]=="failed" for c in commands),
                commands_skipped=sum(c["status"]=="skipped" for c in commands))
    path=write_report(state,report)
    report["report_path"]=str(path.resolve())
    # Persist the final report path and write timestamp together.
    write_report(state,report)
    return report

def format_report(report):
    if report["exit_code"]!=0 or report.get("state")=="fail":label="FAIL"
    elif report.get("state")=="pass":label="PASS"
    else:label="PARTIAL"
    lines=[f"QUALITY_GATE {label} state={report.get('state')} passed={report['passed']} failed={report['failed']} "
           f"skipped_tests={report.get('tests_skipped',0)} "
           f"commands_passed={report['commands_passed']} commands_failed={report['commands_failed']} "
           f"skipped_commands={report['commands_skipped']} total_seconds={report['total_seconds']} "
           f"exit_code={report['exit_code']}"]
    for row in report["commands"]:
        suffix="" if row["status"]=="passed" or row["status"]=="skipped" else f" exit_code={row['exit_code']}"
        lines.append(f"COMMAND {row['name']} [{row['status'].upper()}] {row['command']}{suffix}")
    for name in report.get("stale_suites",[]):
        row=report["suites"][name]
        lines.append(f"COMMAND {name} [STALE] stale=true previous_status={row.get('status')} "
                     f"last_run_at={row.get('last_run_at')} last_run_iso={row.get('last_run_iso')}")
    if report["end_to_end_skipped"]:
        lines.append(f"END_TO_END_SKIPPED: {report['end_to_end_skip_reason']}")
    lines.append(f"REPORT_WRITTEN {report['report_path']} written_at={report['written_at_iso']}")
    lines.append(f"EXIT_CODE {report['exit_code']}")
    return "\n".join(lines)

def main(argv=None,runner=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state",type=Path,required=True,help="state directory for the JSON report")
    parser.add_argument("--fast",action="store_true",help="skip only the strict local end-to-end test")
    parser.add_argument("--only",action="append",nargs="+",metavar="SUITE",
                        help="run only selected suites: focused, targeted, wider, end_to_end; repeat --only or list several")
    args=parser.parse_args(argv)
    try:select_suite_commands(args.only)
    except ValueError as exc:parser.error(str(exc))
    report=run_gate(args.state,fast=args.fast,runner=runner,only=args.only)
    print(format_report(report),flush=True)
    return report["exit_code"]

if __name__=="__main__":
    raise SystemExit(main())
