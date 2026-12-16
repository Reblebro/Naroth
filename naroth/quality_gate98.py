#!/usr/bin/env python3
"""One-command owner quality gate with a JSON report in the state directory."""
import argparse,json,os,re,shlex,subprocess,sys,tempfile,time
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parent
FORMAT="seth-quality-gate-v1"
REPORT_NAME="quality-report.json"
SUITE_TIMEOUT=600
FOCUSED=("test_self_develop96","test_self_evolve97","test_selfdev_rollback96","test_selfdev_supervisor97")
TARGETED=("test_project_patch71","tests.test_acorn_verification","test_acorn")
WIDER=("test_synthesis65","test_chat65","test_exploration_chat","test_release_updater",
       "test_code_gate69","test_project_triage70","test_project_patch71","test_boundary72",
       "test_native_reason81","test_self_evolve97","test_self_develop96",
       "test_selfdev_rollback96","test_seth_code91","test_project_logs44",
       "test_build_report49","test_project_review","test_hardware_refactor",
       "test_selfdev_supervisor97","test_quality_gate98","test_selfdev_evidence_portability98","test_environment_doctor98")
E2E=("test_selfdev_local_e2e97",)

def suite_commands():
    def cmd(modules):return [sys.executable,"-B","-m","unittest","-v",*modules]
    rows=[dict(name="focused",modules=FOCUSED),dict(name="targeted",modules=TARGETED),
          dict(name="wider",modules=WIDER),dict(name="end_to_end",modules=E2E)]
    for row in rows:
        row["argv"]=cmd(row["modules"]);row["command"]=shlex.join(row["argv"])
    return rows

def parse_unittest_counts(output,exit_code):
    ran=re.search(r"Ran (\d+) tests? in",output)
    total=int(ran.group(1)) if ran else None
    failed=0
    match=re.search(r"FAILED \(([^)]*)\)",output)
    if match:
        for key,value in re.findall(r"(failures|errors)=(\d+)",match.group(1)):
            failed+=int(value)
    if exit_code!=0:
        if failed==0:failed=1
        passed=max(0,(total or 0)-failed)
    else:
        skipped=0
        skipped_match=re.search(r"skipped=(\d+)",output)
        if skipped_match:skipped=int(skipped_match.group(1))
        passed=max(0,(total if total is not None else 1)-skipped) if total is not None else 1
    return dict(tests_run=total if total is not None else 0,
                tests_passed=passed,tests_failed=failed)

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

def run_gate(state,fast=False,runner=None):
    runner=runner or subprocess.run
    started=time.monotonic()
    started_at=int(time.time())
    commands=[]
    for suite in suite_commands():
        skipped=bool(fast and suite["name"]=="end_to_end")
        row=dict(name=suite["name"],modules=list(suite["modules"]),argv=list(suite["argv"]),
                 command=suite["command"],status="skipped" if skipped else "passed",
                 exit_code=None,seconds=0.0,tests_run=0,tests_passed=0,tests_failed=0,output_tail="")
        if skipped:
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
        if exit_code!=0:
            row["output_tail"]=output[-2000:]
        commands.append(row)
    finished_at=int(time.time())
    written_at=int(time.time())
    written_at_iso=datetime.fromtimestamp(written_at,timezone.utc).isoformat().replace("+00:00","Z")
    end_to_end_skipped=any(c["name"]=="end_to_end" and c["status"]=="skipped" for c in commands)
    exit_code=0 if all(c["status"] in ("passed","skipped") for c in commands) else 1
    report=dict(format=FORMAT,started_at=started_at,finished_at=finished_at,
                written_at=written_at,written_at_iso=written_at_iso,fast=bool(fast),
                end_to_end_skipped=end_to_end_skipped,
                end_to_end_skip_reason="fast mode: strict local end-to-end test was skipped" if end_to_end_skipped else None,
                total_seconds=round(time.monotonic()-started,3),exit_code=exit_code,
                commands=commands,
                passed=sum(c["tests_passed"] for c in commands),
                failed=sum(c["tests_failed"] for c in commands),
                tests_run=sum(c["tests_run"] for c in commands),
                commands_passed=sum(c["status"]=="passed" for c in commands),
                commands_failed=sum(c["status"]=="failed" for c in commands),
                commands_skipped=sum(c["status"]=="skipped" for c in commands))
    path=write_report(state,report)
    report["report_path"]=str(path.resolve())
    # Persist the final report path and write timestamp together.
    write_report(state,report)
    return report

def format_report(report):
    label="PASS" if report["exit_code"]==0 else "FAIL"
    lines=[f"QUALITY_GATE {label} passed={report['passed']} failed={report['failed']} "
           f"commands_passed={report['commands_passed']} commands_failed={report['commands_failed']} "
           f"skipped={report['commands_skipped']} total_seconds={report['total_seconds']} "
           f"exit_code={report['exit_code']}"]
    for row in report["commands"]:
        suffix="" if row["status"]=="passed" or row["status"]=="skipped" else f" exit_code={row['exit_code']}"
        lines.append(f"COMMAND {row['name']} [{row['status'].upper()}] {row['command']}{suffix}")
    if report["end_to_end_skipped"]:
        lines.append(f"END_TO_END_SKIPPED: {report['end_to_end_skip_reason']}")
    lines.append(f"REPORT_WRITTEN {report['report_path']} written_at={report['written_at_iso']}")
    lines.append(f"EXIT_CODE {report['exit_code']}")
    return "\n".join(lines)

def main(argv=None,runner=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state",type=Path,required=True,help="state directory for the JSON report")
    parser.add_argument("--fast",action="store_true",help="skip only the strict local end-to-end test")
    args=parser.parse_args(argv)
    report=run_gate(args.state,fast=args.fast,runner=runner)
    print(format_report(report),flush=True)
    return report["exit_code"]

if __name__=="__main__":
    raise SystemExit(main())
