#!/usr/bin/env python3
"""Read-only environment doctor for Naroth development machines.

Reports what the local machine can do, one plain next step for each check, and
the exact recommended first command. This module never creates, edits, or
deletes files, and it performs no networking. Signed transfers with a review
key are the recommended default.
"""
import argparse,json,os,shlex,shutil,subprocess,sys
from pathlib import Path
import project_patch71 as patch
import self_develop96 as d
import quality_gate98 as gate

FORMAT="seth-environment-doctor-v1"
POLICY_FORMAT=patch.POLICY_FORMAT
STATUS_ORDER={"ok":0,"warn":1,"blocked":2}

def _sentence(text):
    text=" ".join(str(text).split())
    return text if text.endswith(".") else text+"."

def _check(check_id,title,status,summary,next_step,**extra):
    row=dict(id=check_id,title=title,status=status,summary=_sentence(summary),
             next_step=_sentence(next_step))
    row.update(extra)
    return row

def _python_check():
    info=sys.version_info
    version=".".join(str(x) for x in info[:3])
    audit=callable(getattr(sys,"addaudithook",None))
    enough=info>=(3,8)
    details=dict(version=version,version_info=list(info[:3]),audit_hooks=audit,minimum_version="3.8")
    if enough and audit:
        return _check("python","Python and audit hooks","ok",
                      f"Python {version} is available with audit hooks.",
                      "No action needed; Python 3.8 or newer with audit hooks is available.",
                      **details),details
    reason="lacks audit hooks" if not audit else "is older than Python 3.8"
    return _check("python","Python and audit hooks","blocked",
                  f"Python {version} {reason}.",
                  "Install Python 3.8 or newer with audit hook support before running development.",
                  **details),details

def _posix_check():
    posix=os.name=="posix"
    fork=hasattr(os,"fork")
    killpg=hasattr(os,"killpg")
    try:
        import resource
        resource_support=True
    except ImportError:
        resource_support=False
    process_groups=bool(posix and fork and killpg)
    details=dict(posix=posix,process_groups=process_groups,fork=fork,killpg=killpg,
                 resource=resource_support)
    if process_groups and resource_support:
        return _check("posix","POSIX process groups and resource module","ok",
                      "POSIX process groups and the resource module are available.",
                      "No action needed; local_subprocess probes are supported.",
                      **details),details
    return _check("posix","POSIX process groups and resource module","warn",
                  "POSIX process groups or the resource module are unavailable; local_subprocess probes cannot run.",
                  "Use Docker isolation on this machine, or run on POSIX with fork, killpg, and the resource module.",
                  **details),details

def _probe_docker():
    path=shutil.which("docker")
    if not path:
        return dict(present=False,path=None,version=None)
    try:
        proc=subprocess.run([path,"--version"],capture_output=True,text=True,timeout=5)
    except (OSError,subprocess.SubprocessError):
        return dict(present=True,path=path,version=None)
    version=proc.stdout.strip().splitlines()[0].strip() if proc.stdout.strip() else None
    if proc.returncode!=0 or not version:
        return dict(present=True,path=path,version=None)
    return dict(present=True,path=path,version=version[:200])

def _docker_check(probe):
    raw=probe if isinstance(probe,dict) else (probe() if callable(probe) else _probe_docker())
    present=bool(raw.get("present"))
    path=raw.get("path")
    version=raw.get("version") if present else None
    if version is not None and type(version) is not str:
        version=str(version)
    details=dict(present=present,path=path,version=version)
    if present and version:
        return _check("docker","Docker","ok",f"Docker is present: {version}.",
                      "No action needed; container isolation is available.",**details),details
    if present:
        return _check("docker","Docker","warn","Docker is installed but its version could not be read.",
                      "Run docker --version manually and repair the Docker CLI before using container isolation.",
                      **details),details
    return _check("docker","Docker","warn","Docker is not installed.",
                  "Install Docker for container isolation, or use the local runner with --local-runner and its weaker-isolation notice.",
                  **details),details

def _policy_path(state,policy):
    if policy is not None:return Path(policy)
    return Path(state)/"experimental-repo"/patch.POLICY_NAME

def _inspect_policy(path):
    result=dict(path=str(path),exists=False,valid=False,require_signed=None,status="missing",reason=None)
    if not path.exists() and not path.is_symlink():
        result["status"]="missing";result["reason"]="signing policy file missing"
        return result
    result["exists"]=True
    if path.is_symlink() or not path.is_file():
        result["status"]="unreadable";result["reason"]="signing policy file is a symlink or not a regular file"
        return result
    try:
        policy_mode=path.stat().st_mode & 0o777
    except OSError:
        result["status"]="unreadable";result["reason"]="signing policy file is unreadable"
        return result
    if policy_mode & 0o077:
        result["status"]="permissions"
        result["reason"]="signing policy permissions too open; require owner-only 0600"
        return result
    try:
        raw=path.read_bytes()
    except OSError:
        result["status"]="unreadable";result["reason"]="signing policy file is unreadable"
        return result
    if len(raw)>65536:
        result["status"]="malformed";result["reason"]="signing policy file is too large"
        return result
    try:
        record=json.loads(raw)
    except (ValueError,UnicodeDecodeError):
        result["status"]="malformed";result["reason"]="signing policy file is malformed JSON"
        return result
    if type(record) is not dict:
        result["status"]="malformed";result["reason"]="signing policy file must contain a JSON object"
        return result
    if any("key" in str(k).lower() for k in record):
        result["status"]="malformed";result["reason"]="signing policy file must not contain key material or key paths"
        return result
    if (record.get("format")!=POLICY_FORMAT or set(record)!={"format","require_signed"}
        or type(record.get("require_signed")) is not bool):
        result["status"]="malformed";result["reason"]="signing policy file has an invalid schema"
        return result
    result.update(valid=True,require_signed=record["require_signed"],status="valid")
    return result

def _policy_check(path):
    info=_inspect_policy(path)
    details=dict(path=info["path"],exists=info["exists"],valid=info["valid"],
                 require_signed=info["require_signed"],reason=info["reason"])
    if info["status"]=="valid" and info["require_signed"]:
        return _check("signing_policy","Signing policy","ok",
                      f"Signing policy exists at {info['path']} and requires signed receipts.",
                      "Keep a safe 0600 review key available for signed transfers.",**details),details
    if info["status"]=="valid":
        return _check("signing_policy","Signing policy","ok",
                      f"Signing policy exists at {info['path']} and signed receipts are optional.",
                      "No action needed; signed transfers remain the recommended default.",**details),details
    if info["status"]=="missing":
        return _check("signing_policy","Signing policy","warn",
                      f"Signing policy file does not exist at {info['path']}.",
                      "Create the policy file with require_signed true if this machine must require signed receipts, or accept optional signing.",
                      **details),details
    if info["status"]=="permissions":
        return _check("signing_policy","Signing policy","blocked",
                      f"Signing policy file has permissions too open at {info['path']}.",
                      f"Restrict the signing policy with chmod 600 {shlex.quote(str(Path(info['path']).resolve()))} and rerun the doctor.",
                      **details),details
    return _check("signing_policy","Signing policy","blocked",
                  f"Signing policy file is invalid at {info['path']}: {info['reason']}.",
                  "Fix or remove the malformed signing policy file and rerun the doctor.",
                  **details),details

def _key_check(review_key,policy_info):
    required=bool(policy_info.get("require_signed"))
    path=str(review_key) if review_key is not None else None
    if review_key is None:
        details=dict(path=None,provided=False,readable=False,safe=False,
                     permission_status="not_provided",policy_requires_signed=required)
        if required:
            return _check("review_key","Review key","blocked","No review key was supplied, but the signing policy requires signed receipts.",
                          "Pass --review-key PATH with a readable 0600 key because the signing policy requires signed receipts.",
                          **details),details
        return _check("review_key","Review key","warn","No review key was supplied, so signatures cannot be checked.",
                      "Pass --review-key PATH to use signed transfers, which are the recommended default.",
                      **details),details
    result=patch._read_key_result(review_key)
    readable=bool(result.get("ok"))
    permission=result.get("permission_status")
    safe=bool(readable and permission in ("safe","not_applicable"))
    details=dict(path=path,provided=True,readable=readable,safe=safe,
                 permission_status=permission,reason=result.get("reason"),
                 permission_reason=result.get("permission_reason"),
                 policy_requires_signed=required)
    if readable and safe:
        return _check("review_key","Review key","ok",
                      f"Review key is readable and permissions are safe: {path}.",
                      "No action needed; keep the review key private and mode 0600.",**details),details
    reason=result.get("reason") or "review key is not readable or safe"
    if permission=="too_open":
        next_step=f"Restrict the review key with chmod 600 {shlex.quote(str(Path(review_key).resolve()))} and rerun the doctor."
    else:
        next_step="Provide a readable non-empty review key file without symlinks and rerun the doctor."
    return _check("review_key","Review key","blocked",f"Review key refuses safe use: {reason}.",
                  next_step,**details),details

def _state_check(state):
    path=Path(state);resolved=str(path.resolve())
    if not path.exists() and not path.is_symlink():
        details=dict(path=str(path),resolved_path=resolved,exists=False,is_directory=False,writable=False)
        return _check("state_directory","State directory","warn",
                      f"State directory does not exist yet: {path}.",
                      f"Create it with mkdir -p -m 700 {shlex.quote(resolved)} and rerun the doctor.",
                      **details),details
    if path.is_symlink() or not path.is_dir():
        details=dict(path=str(path),resolved_path=resolved,exists=True,is_directory=False,writable=False)
        return _check("state_directory","State directory","blocked",
                      f"State path is not a real directory: {path}.",
                      "Replace the state path with a real directory and rerun the doctor.",
                      **details),details
    try:
        mode=path.stat().st_mode
        writable=bool(mode & 0o222) and os.access(path,os.W_OK|os.X_OK)
    except OSError:
        mode=0;writable=False
    details=dict(path=str(path),resolved_path=resolved,exists=True,is_directory=True,
                 writable=writable)
    if writable:
        if mode & 0o077:
            return _check("state_directory","State directory","blocked",
                          f"State directory permissions are too open: {path}.",
                          f"Restrict the state directory with chmod 700 {shlex.quote(resolved)} and rerun the doctor.",
                          **details),details
        return _check("state_directory","State directory","ok",
                      f"State directory exists and is writable: {path}.",
                      "No action needed; the state directory is ready.",**details),details
    return _check("state_directory","State directory","blocked",
                  f"State directory is not writable: {path}.",
                  f"Make it writable for the owner with chmod u+rwx {shlex.quote(resolved)} and rerun the doctor.",
                  **details),details

def _module_exists(base,name):
    rel=Path(*name.split("."))
    return (base/rel.with_suffix(".py")).is_file() or (base/rel/"__init__.py").is_file()

def _suites_check(python_ok,posix_ok):
    base=Path(__file__).resolve().parent
    rows=[]
    for suite in gate.suite_commands():
        modules_present=all(_module_exists(base,module) for module in suite["modules"])
        available=bool(modules_present and (suite["name"]!="end_to_end" or (python_ok and posix_ok)))
        rows.append(dict(name=suite["name"],available=available,modules=list(suite["modules"]),
                         command=suite["command"],reason=None if available else
                         ("test module missing" if not modules_present else "local_subprocess support unavailable")))
    available=[row["name"] for row in rows if row["available"]]
    unavailable=[row["name"] for row in rows if not row["available"]]
    details=dict(suites=rows,available_suites=available,unavailable_suites=unavailable)
    if available and not unavailable:
        return _check("test_suites","Test suites","ok",
                      f"All test suites are available: {', '.join(available)}.",
                      "Run the recommended first command below to verify the environment.",**details),rows
    if available:
        return _check("test_suites","Test suites","warn",
                      f"Available test suites: {', '.join(available)}; unavailable: {', '.join(unavailable)}.",
                      "Run the recommended first command below or restore the missing test suites.",
                      **details),rows
    return _check("test_suites","Test suites","blocked","No test suites are available.",
                  "Restore the Naroth test modules in the naroth directory and rerun the doctor.",
                  **details),rows

def _recommended_command(state,state_info,key_info,policy_info,suites):
    state_path=Path(state);state_abs=str(state_path.resolve())
    if state_info["status"]=="warn" and not state_info.get("exists"):
        return f"mkdir -p -m 700 {shlex.quote(state_abs)}"
    if state_info["status"]=="blocked":
        if state_info.get("is_directory") and not state_info.get("writable"):
            return f"chmod u+rwx {shlex.quote(state_abs)}"
        return f"cd naroth && {shlex.join(['python3','-B','environment_doctor98.py','--state',state_abs])}"
    if key_info["status"]=="blocked" and key_info.get("path"):
        if key_info.get("permission_status")=="too_open":
            return f"chmod 600 {shlex.quote(str(Path(key_info['path']).resolve()))}"
        return f"cd naroth && {shlex.join(['python3','-B','environment_doctor98.py','--state',state_abs,'--review-key',key_info['path']])}"
    if policy_info["status"]=="blocked":
        return f"cd naroth && {shlex.join(['python3','-B','environment_doctor98.py','--state',state_abs])}"
    available=[row for row in suites if row["available"]]
    if available:
        argv=["python3","-B","quality_gate98.py","--state",state_abs]
        if any(row["name"]=="end_to_end" and not row["available"] for row in suites):
            argv.append("--fast")
        return f"cd naroth && {shlex.join(argv)}"
    return f"cd naroth && {shlex.join(['python3','-B','environment_doctor98.py','--state',state_abs])}"

def _overall(checks):
    return max((row["status"] for row in checks),key=lambda s:STATUS_ORDER.get(s,0))

def run_doctor(state,policy=None,review_key=None,docker=None):
    """Run all read-only checks and return a structured doctor report."""
    py_check,python_info=_python_check()
    posix_check,posix_info=_posix_check()
    docker_check,docker_info=_docker_check(docker)
    policy_path=_policy_path(state,policy)
    policy_check,policy_info=_policy_check(policy_path)
    key_check,key_info=_key_check(review_key,policy_info)
    state_check,state_info=_state_check(state)
    suites_check,suites=_suites_check(py_check["status"]=="ok",posix_check["status"]=="ok")
    checks=[py_check,posix_check,docker_check,policy_check,key_check,state_check,suites_check]
    overall=_overall(checks)
    recommended=_recommended_command(state,state_check,key_check,policy_check,suites)
    return dict(format=FORMAT,status=overall,ok=overall=="ok",blocked=overall=="blocked",
                read_only=True,production_activated=False,
                python=python_info,posix=posix_info,docker=docker_info,
                signing_policy=policy_info,review_key=key_info,state_directory=state_info,
                test_suites=suites,available_suites=[row["name"] for row in suites if row["available"]],
                unavailable_suites=[row["name"] for row in suites if not row["available"]],
                recommended_command=recommended,recommended_next=_sentence(
                    f"Run the recommended first command: {recommended}"),
                checks=checks)

def format_report(result):
    lines=[f"ENVIRONMENT_DOCTOR {result['status'].upper()}"]
    for row in result["checks"]:
        lines.append(f"CHECK {row['id']} [{row['status']}] {row['summary']}")
        lines.append(f"NEXT {row['id']}: {row['next_step']}")
    lines.append("SUITES "+", ".join(result["available_suites"]))
    lines.append("RECOMMENDED_COMMAND "+result["recommended_command"])
    lines.append("ENVIRONMENT_DOCTOR_JSON "+d.canonical(result))
    return "\n".join(lines)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,
        epilog="Signed transfers with --review-key --require-signed remain the recommended default.")
    parser.add_argument("--state",type=Path,required=True)
    parser.add_argument("--policy",type=Path)
    parser.add_argument("--review-key")
    args=parser.parse_args(argv)
    result=run_doctor(args.state,policy=args.policy,review_key=args.review_key)
    print(format_report(result),flush=True)
    return 0 if result["status"]!="blocked" else 2

if __name__=="__main__":raise SystemExit(main())
