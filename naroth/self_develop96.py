#!/usr/bin/env python3
"""Bounded, review-only self-development controller. No production activation.

The trusted controller and checks run outside candidate source. Candidate
execution occurs only in a read-only, networkless Docker sandbox. The optional
existing local Ollama backend produces proposals, not native intelligence.
"""
import argparse,contextlib,fcntl,hashlib,json,os,re,shutil,signal,subprocess,sys,tempfile,time,uuid
from pathlib import Path
import seth_code91 as code
import project_patch71 as patch
import topics

ROOT=Path(__file__).resolve().parent
CHECKS=ROOT/"selfdev_checks"
TOPIC="Autonomous development experiments"
ALLOWED=frozenset(("hardware.py","build_report.py","activity_monitor.py"))
SUITES=("regression","memory_cap","memory_unknown")
AGENT_SUITES=("regression","memory_cap")
EDITABLE=frozenset(("hardware.py",))
EXPECTED_COUNTS={s:2 for s in SUITES}
TEST_TIMEOUT=60
MAX_CYCLES=5
MAX_ROUNDS=18
MAX_PATCH=128*1024
MAX_STORAGE=64*1024*1024
POLICY="selfdev-v1-review-only"
MODEL="qwen3.5:4b-q4_K_M"
CONTAINER_RUNNER=subprocess.run
ISOLATION_DOCKER="docker"
ISOLATION_LOCAL="local_subprocess"
LOCAL_ISOLATION_NOTICE="isolation is local_subprocess and is weaker than a container"
LOCAL_MEMORY_BYTES=512*1024*1024
LOCAL_PIDS_LIMIT=64
LOCAL_FSIZE_BYTES=1024*1024
LOCAL_OUTPUT_CHARS=16000
LOCAL_ARTIFACT_BYTES=1024*1024
LOCAL_ARTIFACT_PREVIEW=512
REVIEW_KEY_FD_ENV="NAROTH_REVIEW_KEY_FD"
REVIEW_KEY_ALGORITHM_ENV="NAROTH_REVIEW_KEY_ALGORITHM"

# The legacy path environment variable is never accepted from the supervisor.
# The signing key arrives only through an inherited descriptor, which the child
# addresses as /proc/self/fd/<n>; the path is deliberately removed from the environment.
def take_inherited_review_key():
    os.environ.pop("NAROTH_REVIEW_KEY_PATH",None)
    value=os.environ.pop(REVIEW_KEY_FD_ENV,None)
    if isinstance(value,str) and value.isdigit():
        return "/proc/self/fd/"+str(int(value))
    return None

def take_inherited_review_key_path():
    return take_inherited_review_key()

def resolve_local_runner(local_runner=False,isolation=None):
    if isolation is not None:
        if isolation not in (ISOLATION_DOCKER,ISOLATION_LOCAL):
            raise ValueError("unknown isolation mode")
        return isolation==ISOLATION_LOCAL
    if type(local_runner) is not bool:raise ValueError("invalid local runner flag")
    return local_runner

def isolation_fields(local_runner=False,isolation=None):
    local=resolve_local_runner(local_runner,isolation)
    return dict(isolation=ISOLATION_LOCAL if local else ISOLATION_DOCKER,
                isolation_notice=LOCAL_ISOLATION_NOTICE if local else None)

def canonical(d):return json.dumps(d,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))
def digest(b):return hashlib.sha256(b).hexdigest()
def atomic(path,data):
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".receipt-")
    try:
        with os.fdopen(fd,"w") as f:
            f.write(canonical(data)+"\n");f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)
def load(path):
    with path.open("rb") as f:b=f.read(2*1024*1024+1)
    if len(b)>2*1024*1024:raise ValueError("receipt limit")
    return json.loads(b)
def source_dir(root):
    """Resolve the explicit source layout, retaining flat historical checkouts."""
    root=Path(root).resolve(strict=True)
    nested=root/"naroth"
    if nested.is_symlink():
        raise ValueError("symlink source directory")
    if nested.is_dir() and (nested/"native.py").is_file():
        if (root/"native.py").exists() or (nested/"native.py").is_symlink():
            raise ValueError("ambiguous source layout")
        return nested
    return root

def repo_path(root,name):
    if not isinstance(name,str) or not name or "\\" in name or name.startswith("/"):
        raise ValueError("invalid logical source filename")
    parts=Path(name).parts
    if not parts or any(part in ("",".","..") for part in parts):
        raise ValueError("invalid logical source filename")
    src=source_dir(root)
    target=(src/name).resolve(strict=False)
    root_path=Path(root).resolve(strict=True)
    if not target.is_relative_to(src.resolve(strict=True)) or not target.is_relative_to(root_path):
        raise ValueError("invalid logical source filename")
    return target.relative_to(root_path).as_posix()

def git(root,*args):return code.git(root,*args).decode().strip()
def oid(root):return git(root,"rev-parse","HEAD")
def clean(root):return not git(root,"status","--porcelain","--untracked-files=all")

def promotion_clean(root):
    lines=code.git(root,"status","--porcelain","--untracked-files=all").decode().splitlines()
    return all(line=="?? "+patch.POLICY_NAME for line in lines)
def make_clone(source,dest):
    _,head,dirty=code.snapshot(source,dest)
    git(dest,"remote","remove","origin")
    if not clean(dest):raise ValueError("clone not clean")
    return head,dirty

def image_id(runner=None):
    run=CONTAINER_RUNNER if runner is None else runner
    p=run(["docker","image","inspect","--format","{{.Id}}","python:3.12-slim"],capture_output=True,text=True,timeout=15,check=True)
    i=p.stdout.strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",i):raise ValueError("unresolved sandbox image")
    return i

def _copy_regular_tree(source,dest):
    dest.mkdir(parents=True,exist_ok=True)
    for entry in os.scandir(source):
        if entry.name in (".git","__pycache__"):continue
        if entry.is_symlink():continue
        if entry.is_dir(follow_symlinks=False):
            _copy_regular_tree(Path(entry.path),dest/entry.name)
        elif entry.is_file(follow_symlinks=False):
            shutil.copyfile(entry.path,dest/entry.name)

def _local_guard_script(root,probe,user_site=None):
    script=r"""import json,os,runpy,sys
for _name in ("hashlib","tempfile","sqlite3","sqlite3.dbapi2","shutil","statistics","decimal","unittest.mock",
              "unittest","pathlib","io","re","contextlib","traceback","types","time","random","string",
              "collections","functools","itertools","math","copy","base64","binascii","errno","stat",
              "fnmatch","glob","linecache","tokenize","token","dis","signal","importlib.util","site"):
    try:__import__(_name)
    except Exception:pass
_NONCE=os.environ.pop("SETH_GUARD_NONCE","")
try:_GUARD_FD=int(os.environ.pop("SETH_GUARD_FD",""))
except Exception:_GUARD_FD=None
USER_SITE=__USER_SITE__
TORCH_DIR=None
if isinstance(USER_SITE,str) and USER_SITE:
    if USER_SITE not in sys.path:sys.path.append(USER_SITE)
    _candidate=os.path.join(USER_SITE,"torch")
    if os.path.isdir(_candidate):TORCH_DIR=os.path.realpath(_candidate)
    try:
        import resource as _resource
        _soft,_hard=_resource.getrlimit(_resource.RLIMIT_AS)
        _enough=(_soft==_resource.RLIM_INFINITY or _soft>=1536*1024*1024)
    except Exception:_enough=False
    if _enough:
        try:
            import torch as _torch
            _origin=getattr(_torch,"__file__",None)
            if isinstance(_origin,str):TORCH_DIR=os.path.realpath(os.path.dirname(_origin))
        except BaseException:
            for _name in list(sys.modules):
                if _name=="torch" or _name.startswith("torch."):
                    sys.modules.pop(_name,None)
import sqlite3 as _sqlite3
for _name in ("_sqlite3","ctypes","_ctypes"):
    sys.modules.pop(_name,None)
ROOT=os.path.realpath(__ROOT__)
PROBE=__PROBE__
refusals=[]
class LocalIsolationRefusal(PermissionError):
    pass
def _inside(path):
    if isinstance(path,int):return True
    if isinstance(path,os.PathLike):
        try:path=os.fspath(path)
        except Exception:return False
    if isinstance(path,bytes):
        try:path=os.fsdecode(path)
        except Exception:return False
    if not isinstance(path,str):return True
    try:real=os.path.realpath(os.path.abspath(path))
    except Exception:return False
    try:return os.path.commonpath([ROOT,real])==ROOT
    except ValueError:return False
import sysconfig as _sysconfig
_READ_ROOTS=[]
for _key in ("stdlib","platstdlib","purelib","platlib"):
    try:_p=_sysconfig.get_path(_key)
    except Exception:_p=None
    if _p:
        _rp=os.path.realpath(_p)
        if _rp not in _READ_ROOTS:_READ_ROOTS.append(_rp)
if TORCH_DIR and TORCH_DIR not in _READ_ROOTS:_READ_ROOTS.append(TORCH_DIR)
def _trusted_read(path):
    if path is None or isinstance(path,int):return True
    if isinstance(path,os.PathLike):
        try:path=os.fspath(path)
        except Exception:return False
    if isinstance(path,bytes):
        try:path=os.fsdecode(path)
        except Exception:return False
    if not isinstance(path,str):return False
    try:real=os.path.realpath(os.path.abspath(path))
    except Exception:return False
    if real=="/proc" or real.startswith("/proc/"):return False
    if real==ROOT or real.startswith(ROOT+os.sep):return True
    if isinstance(USER_SITE,str) and USER_SITE:
        _user_root=os.path.realpath(USER_SITE)
        if real==_user_root or real.startswith(_user_root+os.sep):return True
    for _root in _READ_ROOTS:
        if real==_root or real.startswith(_root+os.sep):return True
    return False
def _refuse(kind,event):
    reason="local_subprocess audit refused: "+kind+" blocked ("+event+")"
    refusals.append(dict(kind=kind,event=event,reason=reason))
    raise LocalIsolationRefusal(reason)
WRITE_FLAGS=os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND
NATIVE_SUFFIXES=(".so",".pyd",".dylib",".dll")
def _write_open(mode,flags):
    if isinstance(mode,str) and any(x in mode for x in "wax+"):return True
    return isinstance(flags,int) and bool(flags & WRITE_FLAGS)
MUTATIONS={"os.remove","os.rmdir","os.mkdir","os.rename","os.replace","os.chmod","os.chown","os.utime","os.truncate","os.link","os.symlink","os.chflags","os.setxattr","os.removexattr"}
PROCESS_EVENTS={"subprocess.Popen","os.system","os.exec","os.posix_spawn","os.spawn","os.fork","os.forkpty","pty.spawn"}
def _check_access(path,write,event):
    if write:
        if not _inside(path):_refuse("write outside temporary copy",event)
    else:
        if not _trusted_read(path):_refuse("read outside temporary copy",event)
def _audit(event,args):
    if event=="import":
        module=args[0] if len(args)>0 else None
        filename=args[1] if len(args)>1 else None
        if isinstance(module,str) and (module=="ctypes" or module=="_ctypes" or module.startswith("ctypes.")):
            _refuse("ctypes use","import "+module)
        if isinstance(filename,str) and filename.lower().endswith(NATIVE_SUFFIXES):
            _refuse("native extension module loading","import "+str(module or "unknown"))
        return
    if event.startswith("ctypes."):_refuse("ctypes use",event)
    if event=="sqlite3.connect":
        path=args[0] if len(args)>0 else None
        if isinstance(path,str) and path not in (":memory:","") and not path.startswith("file::memory:") and not _inside(path):
            _refuse("write outside temporary copy",event)
        return
    if event.startswith("socket."):_refuse("network socket use",event)
    if event in PROCESS_EVENTS or event.startswith(("os.exec","os.posix_spawn","os.spawn","os.fork")):
        _refuse("child process creation",event)
    if event in ("os.listdir","os.scandir"):
        path=args[0] if args else None
        if not _trusted_read(path):_refuse("read outside temporary copy",event)
        return
    if event=="os.chdir":
        path=args[0] if args else None
        if not _inside(path):_refuse("directory change outside temporary copy",event)
        return
    if event=="open":
        path=args[0] if len(args)>0 else None
        mode=args[1] if len(args)>1 else None
        flags=args[2] if len(args)>2 else None
        _check_access(path,_write_open(mode,flags),event)
        return
    if event in MUTATIONS:
        for value in args:
            if isinstance(value,(str,bytes,os.PathLike)) and not _inside(value):
                _refuse("write outside temporary copy",event)
def _path_arg(value):
    if isinstance(value,os.PathLike):
        try:return os.fspath(value)
        except Exception:return value
    return value
def _dirfd_base(dir_fd,event):
    if dir_fd is None:return None
    if isinstance(dir_fd,bool) or not isinstance(dir_fd,int):
        _refuse("descriptor-relative path operation",event)
    try:
        target=os.readlink("/proc/self/fd/"+str(dir_fd))
    except OSError:
        _refuse("descriptor-relative path operation",event)
    real=os.path.realpath(target)
    if real!=ROOT and not real.startswith(ROOT+os.sep):
        _refuse("descriptor-relative path operation",event)
    return real
def _resolve_relative(path,dir_fd,event):
    if dir_fd is None:return path
    base=_dirfd_base(dir_fd,event)
    if isinstance(path,os.PathLike):
        try:path=os.fspath(path)
        except Exception:pass
    if isinstance(path,bytes):
        try:path=os.fsdecode(path)
        except Exception:return path
    if isinstance(path,str) and not os.path.isabs(path):
        return os.path.join(base,path)
    return path
def _guard_os_open(path,flags,mode=0o777,*,dir_fd=None):
    target=_resolve_relative(path,dir_fd,"os.open")
    _check_access(target,_write_open(None,flags),"os.open")
    return _orig_os_open(path,flags,mode,dir_fd=dir_fd)
def _guard_mutation(name,orig):
    def wrapper(path,*args,**kwargs):
        target=_resolve_relative(path,kwargs.get("dir_fd"),name)
        _check_access(target,True,name)
        return orig(path,*args,**kwargs)
    return wrapper
def _guard_two_path(name,orig):
    def wrapper(src,dst,*args,**kwargs):
        _resolve_relative(src,kwargs.get("src_dir_fd",kwargs.get("dir_fd")),name)
        _resolve_relative(dst,kwargs.get("dst_dir_fd",kwargs.get("dir_fd")),name)
        _check_access(_resolve_relative(src,kwargs.get("src_dir_fd",kwargs.get("dir_fd")),name),True,name)
        _check_access(_resolve_relative(dst,kwargs.get("dst_dir_fd",kwargs.get("dir_fd")),name),True,name)
        return orig(src,dst,*args,**kwargs)
    return wrapper
_orig_os_open=os.open
os.open=_guard_os_open
for _name in ("os.mkdir","os.rmdir","os.remove","os.unlink","os.chmod","os.chown","os.utime","os.truncate","os.chflags","os.setxattr","os.removexattr"):
    if hasattr(os,_name):setattr(os,_name,_guard_mutation(_name,getattr(os,_name)))
for _name in ("os.rename","os.replace","os.link","os.symlink"):
    if hasattr(os,_name):setattr(os,_name,_guard_two_path(_name,getattr(os,_name)))
try:
    import posix as _posix
    if hasattr(_posix,"open"):_posix.open=os.open
except Exception:pass
def _blocked_exit(code=0):
    _refuse("early process exit","os._exit")
os._exit=_blocked_exit
try:
    import posix as _posix
    if hasattr(_posix,"_exit"):_posix._exit=_blocked_exit
except Exception:pass
_SQLITE_ORIG_CONN=_sqlite3.Connection
def _sqlite_check(database,event="sqlite3.connect"):
    if isinstance(database,os.PathLike):
        try:database=os.fspath(database)
        except Exception:_refuse("invalid sqlite path",event)
    if isinstance(database,bytes):
        try:database=os.fsdecode(database)
        except Exception:_refuse("invalid sqlite path",event)
    if not isinstance(database,str):_refuse("invalid sqlite path",event)
    low=database.lower()
    if database in ("",":memory:"):return
    if low in ("file::memory:","file::memory:?cache=shared"):return
    if low.startswith("file:"):_refuse("sqlite file uri","sqlite3.connect")
    if not _inside(database):_refuse("write outside temporary copy","sqlite3.connect")
def _sqlite_authorizer(action,arg1,arg2,dbname,source):
    if action in (_sqlite3.SQLITE_ATTACH,_sqlite3.SQLITE_DETACH):
        _refuse("sqlite attach or detach","sqlite3 authorizer")
    return _sqlite3.SQLITE_OK
class GuardedConnection(_SQLITE_ORIG_CONN):
    def __init__(self,database,*args,**kwargs):
        uri=kwargs.get("uri",args[5] if len(args)>5 else False)
        _sqlite_check(database)
        super().__init__(database,*args,**kwargs)
        self._seth_guard_authorizer=True
        _SQLITE_ORIG_CONN.set_authorizer(self,_sqlite_authorizer)
    def set_authorizer(self,callback):
        if getattr(self,"_seth_guard_authorizer",False):
            _refuse("sqlite authorizer change","sqlite3.Connection.set_authorizer")
        return _SQLITE_ORIG_CONN.set_authorizer(self,callback)
def _guarded_connect(database,timeout=5.0,detect_types=0,isolation_level="",check_same_thread=True,
                     factory=None,cached_statements=128,uri=False):
    _sqlite_check(database)
    if factory is not None and factory is not GuardedConnection:
        _refuse("sqlite connection factory","sqlite3.connect")
    return GuardedConnection(database,timeout=timeout,detect_types=detect_types,isolation_level=isolation_level,
                             check_same_thread=check_same_thread,cached_statements=cached_statements,uri=uri)
_sqlite3.Connection=GuardedConnection
_sqlite3.connect=_guarded_connect
try:
    import sqlite3.dbapi2 as _dbapi
    _dbapi.Connection=GuardedConnection
    _dbapi.connect=_guarded_connect
except Exception:pass
def _report():
    item=refusals[0] if refusals else dict(kind="local isolation",event="unknown",
                                            reason="local_subprocess audit refused: local isolation blocked")
    print("SETH_LOCAL_REFUSAL "+json.dumps(item,sort_keys=True,separators=(",",":")),flush=True)
    raise SystemExit(86)
sys.addaudithook(_audit)
sys.argv=[PROBE]+sys.argv[1:]
_exit_code=0
try:
    runpy.run_path(PROBE,run_name="__main__")
except LocalIsolationRefusal:
    _report()
except SystemExit as _exc:
    if refusals:_report()
    _code=_exc.code
    if _code is None:_exit_code=0
    elif isinstance(_code,int):_exit_code=int(_code)
    else:_exit_code=1
    raise
except BaseException:
    if refusals:_report()
    _exit_code=1
    raise
finally:
    if not refusals and _GUARD_FD is not None:
        try:
            os.write(_GUARD_FD,("SETH_GUARD_COMPLETE "+_NONCE+" "+str(_exit_code)+"\n").encode())
            os.close(_GUARD_FD)
        except Exception:pass
if refusals:_report()
"""
    return script.replace("__ROOT__",repr(str(root))).replace("__PROBE__",repr(str(probe))).replace("__USER_SITE__",repr(user_site))

def _local_limits(memory_bytes=LOCAL_MEMORY_BYTES):
    import resource
    def apply():
        def lower(kind,value):
            try:
                soft,hard=resource.getrlimit(kind)
                if hard!=resource.RLIM_INFINITY:value=min(value,hard)
                resource.setrlimit(kind,(value,value))
            except (AttributeError,OSError,ValueError):pass
        lower(resource.RLIMIT_CORE,0)
        lower(resource.RLIMIT_FSIZE,LOCAL_FSIZE_BYTES)
        lower(resource.RLIMIT_NOFILE,128)
        lower(resource.RLIMIT_AS,memory_bytes)
        if hasattr(resource,"RLIMIT_NPROC"):lower(resource.RLIMIT_NPROC,LOCAL_PIDS_LIMIT)
    return apply

def _sandbox_receipt(result,suite):
    if result.get("status") not in ("passed","failed"):
        result["receipt"]=None
        return result
    output=result.get("output","")
    marker=[line for line in output.splitlines() if line.startswith("SETH_CHECKS ")]
    receipt=None
    if len(marker)==1:
        try:receipt=json.loads(marker[0][12:])
        except ValueError:pass
    result["receipt"]=receipt
    if result["status"] in ("passed","failed"):
        if (not isinstance(receipt,dict) or receipt.get("suite")!=suite or receipt.get("tests")!=EXPECTED_COUNTS[suite]
                or type(receipt.get("passed")) is not bool or receipt["passed"]!=(result["status"]=="passed")):
            result["status"]="unavailable"
    return result

def _local_sandbox(root,checks,suite,timeout,require_receipt=True,memory_bytes=None,artifact_name=None,artifact_target=None):
    root=source_dir(root);checks=checks.resolve(strict=True)
    if not checks.is_dir():raise ValueError("checks directory missing")
    timeout=float(timeout) if timeout and timeout>0 else float(TEST_TIMEOUT)
    if memory_bytes is None:memory_bytes=LOCAL_MEMORY_BYTES
    if isinstance(memory_bytes,bool) or not isinstance(memory_bytes,int) or memory_bytes<LOCAL_MEMORY_BYTES:
        raise ValueError("invalid local memory limit")
    if artifact_name is not None:
        if (not isinstance(artifact_name,str) or not artifact_name
            or artifact_name in (".","..") or "/" in artifact_name or "\\" in artifact_name):
            raise ValueError("invalid local artifact name")
        if artifact_target is None:raise ValueError("local artifact target missing")
        artifact_target=Path(artifact_target)
    elif artifact_target is not None:
        raise ValueError("local artifact target without name")
    started=time.monotonic()
    result=dict(suite=suite,status="unavailable",exit_code=None,seconds=0,output="",image=None,receipt=None,
                isolation=ISOLATION_LOCAL,isolation_notice=LOCAL_ISOLATION_NOTICE,
                limits=dict(memory_bytes=memory_bytes,pids=LOCAL_PIDS_LIMIT,timeout_seconds=timeout))
    try:
        with tempfile.TemporaryDirectory(prefix="seth-local-") as tmp:
            base=Path(tmp);work=base/"work";local_checks=base/"checks"
            home=base/"home";tmpdir=base/"tmp";home.mkdir();tmpdir.mkdir()
            _copy_regular_tree(root,work)
            _copy_regular_tree(checks,local_checks)
            probe=local_checks/"probe.py"
            if not probe.is_file() or probe.is_symlink():raise ValueError("local probe missing")
            data=probe.read_bytes()
            for literal,target in ((b'"/work"',str(work)),(b"'/work'",str(work)),
                                   (b'"/checks"',str(local_checks)),(b"'/checks'",str(local_checks))):
                data=data.replace(literal,json.dumps(target).encode() if literal.startswith(b'"') else repr(target).encode())
            probe.write_bytes(data)
            try:import site as _site;user_site=_site.getusersitepackages()
            except Exception:user_site=None
            nonce=uuid.uuid4().hex
            guard=base/"guard.py";guard.write_text(_local_guard_script(base,probe,user_site=user_site))
            proof_r,proof_w=os.pipe()
            os.set_inheritable(proof_w,True)
            env={"PYTHONDONTWRITEBYTECODE":"1","HOME":str(home),"TMPDIR":str(tmpdir),
                 "TEMP":str(tmpdir),"TMP":str(tmpdir),"PATH":os.defpath,
                 "LANG":"C.UTF-8","LC_ALL":"C.UTF-8","SETH_GUARD_NONCE":nonce,
                 "SETH_GUARD_FD":str(proof_w),
                 "OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
            cmd=[sys.executable,"-I","-B",str(guard),suite]
            proof=b""
            with tempfile.TemporaryFile() as f:
                proc=None
                try:
                    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
                                          cwd=str(work),env=env,preexec_fn=_local_limits(memory_bytes),
                                          start_new_session=True,close_fds=True,pass_fds=(proof_w,))
                    os.close(proof_w);proof_w=None
                    rc=proc.wait(timeout=timeout)
                    status="passed" if rc==0 else "failed" if rc==1 else "unavailable"
                except subprocess.TimeoutExpired:
                    if proc is not None:
                        try:os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        try:proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            proc.kill();proc.wait()
                    rc=None;status="timeout"
                    result["error"]="local_subprocess timeout after "+str(timeout)+" seconds"
                f.seek(0);output=f.read(LOCAL_OUTPUT_CHARS).decode("utf-8","replace")
            if artifact_name is not None:
                artifact=dict(name=artifact_name,path=str(artifact_target),status="missing",
                              size=None,sha256=None,preview="")
                src=work/artifact_name
                try:
                    if src.is_symlink() or not src.is_file():
                        artifact["status"]="invalid"
                    elif src.stat().st_size>LOCAL_ARTIFACT_BYTES:
                        artifact["status"]="too_large"
                    else:
                        data=src.read_bytes()
                        if len(data)>LOCAL_ARTIFACT_BYTES:
                            artifact["status"]="too_large"
                        else:
                            artifact_target.write_bytes(data)
                            artifact.update(status="captured",size=len(data),
                                            sha256=hashlib.sha256(data).hexdigest(),
                                            preview=data[:LOCAL_ARTIFACT_PREVIEW].decode("utf-8","replace"))
                except OSError:
                    artifact["status"]="error"
                result["artifact"]=artifact
            if proof_w is not None:
                try:os.close(proof_w)
                except OSError:pass
            try:
                proof=os.read(proof_r,4096)
            finally:
                try:os.close(proof_r)
                except OSError:pass
            result.update(status=status,exit_code=rc,output=output)
            refusal_lines=[line for line in output.splitlines() if line.startswith("SETH_LOCAL_REFUSAL ")]
            if refusal_lines:
                try:refusal=json.loads(refusal_lines[0].split(" ",1)[1])
                except ValueError:refusal=None
                if isinstance(refusal,dict) and isinstance(refusal.get("reason"),str):
                    result.update(status="refused",refusal=refusal,error=refusal["reason"])
            else:
                complete=[line for line in proof.decode("utf-8","replace").splitlines()
                          if line.startswith("SETH_GUARD_COMPLETE ")]
                valid_complete=(len(complete)==1 and len(complete[0].split())==3
                                and complete[0].split()[1]==nonce
                                and complete[0].split()[2]==str(rc if rc is not None else -1))
                result["guard_complete"]=bool(valid_complete)
                if result["status"] in ("passed","failed") and not valid_complete:
                    result.update(status="unavailable",receipt=None,
                                  error="local guard completion proof missing or invalid")
    except (OSError,ValueError,shutil.Error) as e:
        result.update(status="unavailable",exit_code=None,output=str(e),error=str(e))
    result["seconds"]=round(time.monotonic()-started,3)
    return _sandbox_receipt(result,suite) if require_receipt else result

def local_sandbox(root,checks,suite,timeout=TEST_TIMEOUT,enabled=False):
    if not enabled:
        raise ValueError("local_subprocess runner is disabled by default; enable explicitly with local_runner=True or --local-runner")
    if suite not in SUITES:raise ValueError("unknown approved test")
    return _local_sandbox(root,checks,suite,timeout)

def guarded_local_run(root,checks,suite="regression",timeout=TEST_TIMEOUT,memory_bytes=None,artifact_name=None,artifact_target=None):
    """Run a trusted probe through the hardened local guard without an approval receipt.

    The root is copied to a private temporary work view and the checks directory to a
    private temporary checks view.     The returned dict has raw status, exit_code, output,
    refusal, guard_complete and limits. When artifact_name and artifact_target are given,
    output stays capped for previews while a bounded regular file written in the work
    view is copied to artifact_target and returned with its size, sha256 and a capped
    preview. Callers must require guard_complete and verify the structured result or
    artifact digest, never candidate stdout alone.
    """
    if suite not in SUITES:raise ValueError("unknown approved test")
    return _local_sandbox(root,checks,suite,timeout,require_receipt=False,memory_bytes=memory_bytes,
                          artifact_name=artifact_name,artifact_target=artifact_target)

def container_command(root,checks,suite,image,name):
    """Build the hardened container command for one probe.
    The image has Python only; the root is read-only, networking is disabled and
    only the derived work view and selected checks directories are mounted in.
    /tmp is a small tmpfs and is the only writable location exposed to the probe.
    """
    if suite not in SUITES:raise ValueError("unknown approved test")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",image):raise ValueError("image must be digest-bound")
    root=source_dir(root);checks=checks.resolve(strict=True)
    if not checks.is_dir():raise ValueError("checks directory missing")
    if any("," in str(p) for p in (root,checks)):raise ValueError("unsupported mount path")
    return ["docker","run","--rm","--pull","never","--name",name,"--network","none","--read-only",
            "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","64","--memory","512m",
            "--log-driver","none","--ulimit","nofile=128:128","--ulimit","core=0:0",
            "--memory-swap","512m","--cpus","1","--user","65534:65534","--ipc","none",
            "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=32m",
            "--mount",f"type=bind,source={root},target=/work,readonly",
            "--mount",f"type=bind,source={checks},target=/checks,readonly",
            "--workdir","/work","--env","PYTHONDONTWRITEBYTECODE=1","--env","HOME=/tmp","--env","TMPDIR=/tmp",
            image,"timeout","-k","2s","48s","python","-I","-B","/checks/probe.py",suite]

def docker_preflight(runner=None):
    """Detect a usable Docker daemon and pinned image without pulling or building.
    A missing CLI, an unreachable daemon or a missing image all report a clear
    fallback reason so the supervisor can choose the labelled local runner.
    """
    try:
        image=image_id(runner=runner)
    except FileNotFoundError:
        return dict(available=False,image=None,reason="Docker CLI not found; Docker container isolation unavailable")
    except (OSError,ValueError,subprocess.SubprocessError):
        return dict(available=False,image=None,reason="Docker daemon did not answer or sandbox image unavailable; Docker container isolation unavailable")
    return dict(available=True,image=image,reason=None)

def sandbox(root,checks,suite,image,timeout=TEST_TIMEOUT,runner=None,local_runner=False,isolation=None,local_subprocess=None):
    if suite not in SUITES:raise ValueError("unknown approved test")
    if local_subprocess is not None:local_runner=local_subprocess
    local=resolve_local_runner(local_runner,isolation)
    if local:return _local_sandbox(root,checks,suite,timeout)
    run=CONTAINER_RUNNER if runner is None else runner
    name="seth-exp-"+uuid.uuid4().hex
    cmd=container_command(root,checks,suite,image,name)
    started=time.monotonic()
    import resource
    def limits():resource.setrlimit(resource.RLIMIT_FSIZE,(1024*1024,1024*1024))
    try:
        with tempfile.TemporaryFile() as f:
            try:
                p=run(cmd,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=timeout,preexec_fn=limits)
                rc=p.returncode;status="passed" if rc==0 else "failed" if rc==1 else "unavailable"
            except subprocess.TimeoutExpired:rc=None;status="timeout"
            f.seek(0);output=f.read(LOCAL_OUTPUT_CHARS).decode("utf-8","replace")
    except OSError as e:rc=None;status="unavailable";output=str(e)
    finally:
        try:run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        except (OSError,subprocess.SubprocessError):pass
    result=dict(suite=suite,status=status,exit_code=rc,seconds=round(time.monotonic()-started,3),output=output,
                image=image,receipt=None,isolation=ISOLATION_DOCKER,isolation_notice=None)
    return _sandbox_receipt(result,suite)

def evaluate(root,checks,image,local_runner=False,isolation=None):
    local=resolve_local_runner(local_runner,isolation)
    return {s:sandbox(root,checks,s,image,local_runner=local) for s in SUITES}

def decision(before,after):
    if any(x["status"] not in ("passed","failed") for r in (before,after) for x in r.values()):return "infrastructure_unavailable"
    if before["regression"]["status"]!="passed":return "baseline_regression"
    if any(x["status"]!="passed" for x in after.values()):return "rejected"
    if not any(x["status"]=="failed" for x in before.values()):return "no_measured_improvement"
    return "verified_candidate"

class ScopedWorkspace(code.Workspace):
    def __init__(self,root,checks,image,local_runner=False):
        super().__init__(source_dir(root),tests=[["trusted-suite",s] for s in AGENT_SUITES],timeout=TEST_TIMEOUT)
        self.checks=checks;self.image=image;self.local_runner=local_runner
    def files(self,prefix=""):
        return [x for x in super().files(prefix) if x in ALLOWED]
    def dispatch(self,a):
        if not isinstance(a,dict):raise ValueError("object required")
        t=a.get("tool")
        if t=="read" and a.get("path") not in ALLOWED:raise ValueError("outside owner read scope")
        if t=="replace" and a.get("path") not in EDITABLE:raise ValueError("outside owner edit scope")
        if t=="create":raise ValueError("new files not authorized")
        if t=="test":
            i=a.get("index")
            if type(i) is not int or not 0<=i<len(AGENT_SUITES):raise ValueError("invalid test")
            r=sandbox(self.root,self.checks,AGENT_SUITES[i],self.image,local_runner=self.local_runner)
            r.update(command=self.tests[i],patch_sha256=code.sha(self.patch()))
            self.events.append(r);return r
        return super().dispatch(a)

def worker(a):
    root=a.workspace.resolve(strict=True)
    ws=ScopedWorkspace(root,a.checks,a.image,local_runner=getattr(a,"local_runner",False))
    patch,report=code.run_agent(ws,a.goal,code.Ollama(a.model,4096,150),a.rounds)
    if len(patch)>MAX_PATCH:raise ValueError("patch too large")
    (a.output/"changes.patch").write_bytes(patch)
    atomic(a.output/"agent.json",report)
    return 0

def checked_patch(base,candidate,patch):
    if not patch or len(patch)>MAX_PATCH:raise ValueError("empty or oversized patch")
    if not clean(candidate):raise ValueError("candidate not clean")
    p=candidate.parent/"candidate.patch";p.write_bytes(patch)
    git(candidate,"apply","--check","--",str(p));git(candidate,"apply","--",str(p))
    changed=git(candidate,"diff","--name-only","HEAD","--").splitlines()
    if not changed or not set(changed)<={repo_path(candidate,n) for n in EDITABLE}:raise ValueError("outside authorized files")
    # Existing regular files only: no mode changes, symlinks or renames.
    if git(candidate,"diff","--summary","HEAD","--"):raise ValueError("file metadata change")
    if git(candidate,"ls-files","--others","--exclude-standard"):raise ValueError("untracked candidate content")
    for f in changed:
        if not (candidate/f).is_file() or (candidate/f).is_symlink():raise ValueError("invalid candidate file")
        compile((candidate/f).read_bytes(),f,"exec",dont_inherit=True)
    return changed

def archive(db,record):
    body=canonical(record);title="Experiment "+record["id"]
    with topics.dbopen(db,True) as conn:
        conn.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)",(TOPIC,))
        tid=topics.name_id(conn,TOPIC);h=topics.put_blob(conn,body)
        conn.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)",("test",title,h))
        kid=conn.execute("SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?",("test",title,h)).fetchone()[0]
        conn.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)",(tid,kid))
        cp=topics.checkpoint_in_transaction(conn,tid,title+": "+record["status"],"Read prior evidence; continue from recorded experimental baseline only.")
    return cp

def previous(db):
    if not db.exists():return None
    with topics.dbopen(db) as conn:
        row=conn.execute("SELECT b.body FROM topics t JOIN topic_knowledge tk ON tk.topic=t.id JOIN knowledge k ON k.id=tk.knowledge JOIN blobs b ON b.digest=k.digest WHERE t.name=? ORDER BY k.id DESC LIMIT 1",(TOPIC,)).fetchone()
    return json.loads(row[0]) if row else None

def checks_digest(checks):
    return digest(b"".join(p.name.encode()+b"\0"+p.read_bytes() for p in sorted(checks.glob("*.py"))))

def safe_state(source,state):
    source=source.resolve(strict=True)
    if state.is_symlink():raise ValueError("symlink experiment state")
    state=state.resolve()
    if state==source or state.is_relative_to(source) or source.is_relative_to(state):raise ValueError("experiment storage must be separate from source")
    if state.exists() and (state.is_symlink() or not state.is_dir()):raise ValueError("invalid state directory")
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    return source,state

def _promotion_id(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{40,64}",value) is not None

def require_transaction_clean(base):
    info=patch.recovery_status(base)
    if info["recovery_needed"]:
        detail="pending transaction journal" if info["status"]=="recovery_needed" else info["status"]
        raise ValueError("self-development apply refused: recovery needed before apply or rollback: "+detail+"; run recover first")

def _promotion_changed(base,report,old,new):
    changed=git(base,"diff","--name-only",old,new,"--").splitlines()
    if not changed or any(not x.endswith(".py") or ".." in Path(x).parts or Path(x).is_absolute() for x in changed):
        raise ValueError("invalid promotion change scope")
    if len(set(changed))!=len(changed) or len(changed)>2:
        raise ValueError("promotion must change one authorized file or one source/test pair")
    declared=report.get("changed_files")
    if isinstance(declared,list):
        if sorted(changed)!=sorted(declared): raise ValueError("promotion scope mismatch")
        if len(changed)==2 and report.get("component") is not None:
            if repo_path(base,report["component"]) not in changed: raise ValueError("promotion scope mismatch")
        if len(changed)==1 and report.get("component") is not None:
            if changed!=[repo_path(base,report["component"])]: raise ValueError("promotion scope mismatch")
        return changed
    if report.get("component") is not None:
        if changed!=[repo_path(base,report["component"])]: raise ValueError("promotion scope mismatch")
    if len(changed)!=1: raise ValueError("promotion must change one authorized file")
    return changed

def build_promotion_bundle(base,work,folder,report):
    base=Path(base).resolve(strict=True);folder=Path(folder).resolve(strict=True)
    old=report.get("baseline");new=report.get("candidate_commit")
    if not _promotion_id(old) or not _promotion_id(new): raise ValueError("invalid promotion identity")
    changed=_promotion_changed(base,report,old,new)
    revisions={};files=[];patch_text=""
    for rel in changed:
        try:
            before=code.git(base,"show",old+":"+rel)
            after=code.git(base,"show",new+":"+rel)
        except (OSError,subprocess.SubprocessError,ValueError) as exc:
            raise ValueError("promotion source unavailable") from exc
        if not before or not after: raise ValueError("empty promotion source")
        revisions[rel]=digest(before)
        files.append(dict(path=rel,base_sha256=digest(before),candidate_sha256=digest(after),
                          edits=1,evidence=[],affected_files=[rel]))
        patch_text+=patch.diff_for(rel,before,after)
    bundle=dict(format="seth-patch-bundle-v1",scope=patch.SCOPE,
                revisions=revisions,files=files,
                skipped=[],patch=patch_text,patch_sha256=digest(patch_text.encode("utf-8")),
                live_edits=0,project_tests_executed=0)
    try:
        patch.bundle_parts(base,bundle)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError("invalid promotion bundle") from exc
    path=folder/"review-bundle.json"
    atomic(path,bundle)
    report["promotion_review"]=dict(bundle=path.name,bundle_sha256=digest(path.read_bytes()))
    return bundle

def save_promotion_receipt(base,folder,report,key_path=None):
    base=Path(base).resolve(strict=True);folder=Path(folder).resolve(strict=True)
    meta=report.get("promotion_review")
    if not isinstance(meta,dict) or meta.get("bundle")!="review-bundle.json":
        raise ValueError("promotion review bundle missing")
    bundle_path=folder/"review-bundle.json"
    try: bundle=load(bundle_path)
    except (OSError,ValueError) as exc: raise ValueError("promotion review bundle missing or malformed") from exc
    receipt_path=folder/"review-receipt.json"
    receipt=patch.save_review_receipt(base,bundle,receipt_path,key_path=key_path)
    if receipt.get("verdict")!="apply_ready":
        raise ValueError("promotion review not apply_ready: "+str(receipt.get("reason")))
    report["promotion_review"]=dict(meta,bundle=bundle_path.name,receipt=receipt_path.name,
                                    bundle_sha256=digest(bundle_path.read_bytes()),
                                    receipt_sha256=digest(receipt_path.read_bytes()))
    return receipt_path

def prepare_promotion(base,work,state,folder,report,key_path=None):
    build_promotion_bundle(base,work,folder,report)
    return save_promotion_receipt(base,folder,report,key_path=key_path)

def apply_promotion(base,state,folder,report,receipt_path=None,key_path=None,require_signed=False,allow_unsigned=False):
    base=Path(base).resolve(strict=True);state=Path(state).resolve();folder=Path(folder).resolve(strict=True)
    old=report.get("baseline");new=report.get("candidate_commit")
    if not _promotion_id(old) or not _promotion_id(new): raise ValueError("invalid promotion identity")
    require_transaction_clean(base)
    if oid(base)!=old or not promotion_clean(base): raise ValueError("stale experimental baseline")
    meta=report.get("promotion_review")
    if not isinstance(meta,dict): raise ValueError("promotion review artifacts missing")
    bundle_path=folder/meta.get("bundle","review-bundle.json")
    if not bundle_path.is_file() or bundle_path.is_symlink(): raise ValueError("promotion review bundle missing")
    if meta.get("bundle_sha256") and digest(bundle_path.read_bytes())!=meta["bundle_sha256"]:
        raise ValueError("self-development apply refused: stale review bundle digest")
    try: bundle=load(bundle_path)
    except (OSError,ValueError) as exc: raise ValueError("promotion review bundle malformed") from exc
    receipt=Path(receipt_path) if receipt_path is not None else folder/meta.get("receipt","review-receipt.json")
    summary=patch.review_summary(base,bundle,receipt,key_path,require_signed,allow_unsigned)
    if not summary["apply_allowed"]:
        reason=summary.get("apply_blocking_reason") or summary.get("blocking_reason") or "review summary blocked"
        if summary.get("recovery_needed") and "run recover first" not in reason: reason+="; run recover first"
        raise ValueError("self-development apply refused: "+reason)
    atomic(state/"pending-promotion.json",dict(id=report.get("id"),baseline=old,candidate=new))
    try:
        result=patch.apply_receipt_transaction(base,bundle,receipt,key_path,require_signed,allow_unsigned)
    except Exception:
        if not patch.recovery_status(base)["recovery_needed"]:
            (state/"pending-promotion.json").unlink(missing_ok=True)
        raise
    git(base,"reset","--mixed",new)
    if oid(base)!=new or not promotion_clean(base):
        raise ValueError("promotion apply did not produce clean candidate head")
    report["experimental_baseline_advanced"]=True
    return dict(status="applied",patch=result,policy_source=summary.get("policy_source"),
                signing_policy=summary.get("signing_policy"),
                signature_algorithm=summary.get("signature_algorithm"),key_id=summary.get("key_id"))

def cycle(base,state,image,model,rounds,seconds,allow_model,key_path=None,require_signed=False,local_runner=False,isolation=None):
    local=resolve_local_runner(local_runner,isolation)
    ident=uuid.uuid4().hex;folder=state/"runs"/ident;folder.mkdir(parents=True,mode=0o700)
    db=state/"waypoints.sqlite";prev=previous(db);head=oid(base)
    report=dict(id=ident,policy=POLICY,baseline=head,rollback_commit=head,previous_experiment=prev["id"] if prev else None,
                previous_status=prev["status"] if prev else None,backend="local-ollama" if allow_model else "none",
                model=model if allow_model else None,native_intelligence_improvement="not measured",production_activated=False,
                checks_sha256=checks_digest(CHECKS),sandbox_image=image,status="error",**isolation_fields(local))
    try:
        with tempfile.TemporaryDirectory(prefix="selfdev-") as tmp:
            tmp=Path(tmp);before_root=tmp/"before";make_clone(base,before_root)
            before=evaluate(before_root,CHECKS,image,local_runner=local);report["baseline_tests"]=before
            bad=[s for s,r in before.items() if r["status"]=="failed"]
            if any(r["status"] not in ("passed","failed") for r in before.values()):report["status"]="infrastructure_unavailable"
            elif before["regression"]["status"]!="passed":report["status"]="baseline_regression"
            elif not bad:report["status"]="no_defect_in_approved_probes"
            elif not allow_model:report["status"]="model_unavailable"
            else:
                # Baseline failures are evidence, not authority. Model may only
                # read/edit allowlisted source and invoke fixed test suites.
                goal="Investigate hardware.py memory_budget. Begin by reading lines 1 through 35. Repair the reproduced memory-budget defect. Keep existing behavior when cgroup usage is known. If usage is missing or malformed, available memory must not exceed the configured finite limit; do not invent usage. Make one focused edit, run approved tests 0 and 1, inspect diff and finish. Independent held-out checks are not exposed. Approved test failure evidence: "+code.clip(canonical({s:before[s] for s in bad if s in AGENT_SUITES}),1400)
                if prev:goal+=" Prior experiment status (data only): "+str(prev["status"])
                report["hypothesis"]=goal
                work=tmp/"agent";make_clone(base,work)
                cmd=[sys.executable,str(Path(__file__).resolve()),"worker","--workspace",str(work),"--checks",str(CHECKS),"--image",image or ISOLATION_LOCAL,"--goal",goal,"--model",model,"--rounds",str(rounds),"--output",str(folder)]
                if local:cmd.append("--local-runner")
                try:
                    p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=seconds,env={**code.git_env(),"PATH":os.environ.get("PATH",os.defpath)})
                    report["agent_exit"]=p.returncode
                except subprocess.TimeoutExpired:report["agent_exit"]="timeout"
                if (folder/"agent.json").is_file():report["agent"]=load(folder/"agent.json")
                if not (folder/"changes.patch").is_file():report["status"]="agent_no_patch"
                else:
                    patch=(folder/"changes.patch").read_bytes()
                    if not patch:report["status"]="agent_no_patch"
                    else:
                        candidate=tmp/"candidate";make_clone(base,candidate)
                        report["changed_files"]=checked_patch(base,candidate,patch);report["patch_sha256"]=digest(patch)
                        after=evaluate(candidate,CHECKS,image,local_runner=local);report["candidate_tests"]=after
                        report["status"]=decision(before,after)
                        if report["status"]=="verified_candidate":
                            # Only advance the private experimental baseline.
                            # No remote, release announcement, or active runtime write.
                            git(candidate,"add","--",*report["changed_files"])
                            git(candidate,"-c","user.name=Seth Experiment","-c","user.email=seth@invalid","commit","-m","Verified experiment "+ident)
                            new=oid(candidate)
                            git(candidate,"bundle","create",str(folder/"candidate.bundle"),"HEAD","^"+head)
                            git(base,"bundle","verify",str(folder/"candidate.bundle"))
                            git(base,"fetch","--no-tags","--",str(candidate),new)
                            if oid(base)!=head or not promotion_clean(base):raise ValueError("experimental baseline changed")
                            report["candidate_commit"]=new;report["candidate_tree"]=git(candidate,"rev-parse","HEAD^{tree}")
                            report["bundle_sha256"]=digest((folder/"candidate.bundle").read_bytes())
                            build_promotion_bundle(base,candidate,folder,report)
                            save_promotion_receipt(base,folder,report,key_path=key_path)
                            apply_promotion(base,state,folder,report,key_path=key_path,require_signed=require_signed)
    except (OSError,ValueError,KeyError,TypeError,SyntaxError,subprocess.SubprocessError) as e:
        report.update(status="error",error=code.clip(str(e),1200))
    report["next_baseline"]=oid(base)
    # Record evidence before starting the next cycle. No model-authored
    # instructions are interpreted by the controller.
    report["waypoint_checkpoint"]=archive(db,report)
    import selfdev_evidence97 as evidence
    try:report["evidence_bundle"]=evidence.write_bundle(state,report,folder,key_path=key_path,require_signed=require_signed)
    except ValueError as e:report["evidence_error"]=str(e)
    meta=report.get("evidence_bundle") if isinstance(report.get("evidence_bundle"),dict) else {}
    report["signature_algorithm"]=meta.get("signature_algorithm")
    report["key_id"]=meta.get("key_id")
    atomic(folder/"report.json",report)
    atomic(state/"last.json",report)
    (state/"pending-promotion.json").unlink(missing_ok=True)
    print("CYCLE",canonical({k:v for k,v in report.items() if k not in ("baseline_tests","candidate_tests","agent","hypothesis")}),flush=True)
    return report

def _dirty_matches_candidate(base,old,new):
    changed=git(base,"diff","--name-only",old,new,"--").splitlines()
    if not changed:return False
    if any(x!=patch.POLICY_NAME for x in git(base,"ls-files","--others","--exclude-standard").splitlines()):return False
    if git(base,"diff","--name-only","--").splitlines()!=changed:return False
    if git(base,"diff","--summary","--"):return False
    for rel in changed:
        try:
            work=(Path(base)/rel).read_bytes()
            target=code.git(base,"show",new+":"+rel)
        except (OSError,subprocess.SubprocessError,ValueError):return False
        if work!=target:return False
    return True

def recover(base,state):
    base=Path(base).resolve(strict=True);state=Path(state).resolve()
    pending=state/"pending-promotion.json"
    if not pending.exists():
        if patch.recovery_status(base)["recovery_needed"]:
            return patch.recover_transaction(base)["status"]
        return None
    r=load(pending);old,new=r["baseline"],r["candidate"]
    if not all(re.fullmatch(r"[0-9a-f]{40,64}",x) for x in (old,new)) or oid(base) not in (old,new):raise ValueError("unresolved promotion state")
    if patch.recovery_status(base)["recovery_needed"]:
        patch.recover_transaction(base)
    if oid(base)==old and not promotion_clean(base):
        if _dirty_matches_candidate(base,old,new):git(base,"reset","--mixed",new)
    if oid(base) not in (old,new) or not promotion_clean(base):raise ValueError("unresolved promotion state")
    # If the complete receipt survived, retain the verified experimental commit.
    last=load(state/"last.json") if (state/"last.json").is_file() else {}
    if last.get("id")==r["id"] and last.get("status")=="verified_candidate" and last.get("candidate_commit")==new and oid(base)==new:
        pending.unlink();return "completed"
    if oid(base)==new:git(base,"checkout","--detach",old)
    receipt=dict(id=uuid.uuid4().hex,status="interrupted_promotion_rolled_back",baseline=old,interrupted_experiment=r["id"],production_activated=False,policy=POLICY)
    receipt["waypoint_checkpoint"]=archive(state/"waypoints.sqlite",receipt);atomic(state/"last.json",receipt);pending.unlink()
    return "rolled_back"

def rollback(base,state,ident,key_path=None,require_signed=False,allow_unsigned=False):
    if not re.fullmatch(r"[a-f0-9]{32}",ident):raise ValueError("invalid experiment id")
    base=Path(base).resolve(strict=True);state=Path(state).resolve();folder=state/"runs"/ident
    r=load(folder/"report.json")
    import selfdev_evidence97 as evidence
    rollback_evidence=(state/"evidence").exists()
    if rollback_evidence:evidence.require_session_record(state,ident,key_path=key_path,require_signed=require_signed)
    info=patch.recovery_status(base)
    if info["recovery_needed"]:
        detail="pending transaction journal" if info["status"]=="recovery_needed" else info["status"]
        raise ValueError("self-development rollback refused: recovery needed before apply or rollback: "+detail+"; run recover first")
    if r.get("status")!="verified_candidate" or r.get("candidate_commit")!=oid(base) or not promotion_clean(base):raise ValueError("rollback must match current verified experimental head")
    old=r["rollback_commit"];new=oid(base)
    if not re.fullmatch(r"[0-9a-f]{40,64}",old) or git(base,"rev-parse",new+"^")!=old:raise ValueError("invalid rollback parent")
    meta=r.get("promotion_review")
    reviewed=isinstance(meta,dict) or (folder/"review-bundle.json").exists() or (folder/"review-receipt.json").exists()
    if reviewed:
        if not isinstance(meta,dict):raise ValueError("rollback review artifacts missing")
        bundle_path=folder/meta.get("bundle","review-bundle.json")
        receipt_path=folder/meta.get("receipt","review-receipt.json")
        if (not bundle_path.is_file() or bundle_path.is_symlink()
            or not receipt_path.is_file() or receipt_path.is_symlink()):
            raise ValueError("rollback review artifacts missing")
        if meta.get("bundle_sha256") and digest(bundle_path.read_bytes())!=meta["bundle_sha256"]:
            raise ValueError("self-development rollback refused: stale review bundle digest")
        if meta.get("receipt_sha256") and digest(receipt_path.read_bytes())!=meta["receipt_sha256"]:
            raise ValueError("self-development rollback refused: stale review receipt digest")
        try:bundle=load(bundle_path)
        except (OSError,ValueError) as exc:raise ValueError("rollback review bundle malformed") from exc
        summary=patch.review_summary(base,bundle,receipt_path,key_path,require_signed,allow_unsigned)
        if not summary["rollback_allowed"]:
            reason=summary.get("rollback_blocking_reason") or summary.get("blocking_reason") or "review summary blocked"
            if summary.get("recovery_needed") and "run recover first" not in reason:reason+="; run recover first"
            raise ValueError("self-development rollback refused: "+reason)
        patch.rollback_transaction(base,bundle,receipt_path,key_path,require_signed,allow_unsigned)
        git(base,"reset","--mixed",old)
        if oid(base)!=old or not promotion_clean(base):raise ValueError("rollback apply did not produce clean baseline head")
    else:
        git(base,"checkout","--detach",old)
    receipt=dict(id=uuid.uuid4().hex,status="experimental_rollback",baseline=new,next_baseline=old,reverted_experiment=ident,production_activated=False,policy=POLICY)
    receipt["waypoint_checkpoint"]=archive(state/"waypoints.sqlite",receipt)
    if rollback_evidence:
        receipt["evidence_bundle"]=evidence.write_rollback_record(state,r,receipt,oid(base),key_path=key_path,require_signed=require_signed)
    atomic(state/"last.json",receipt)
    print("ROLLBACK",canonical(receipt),flush=True)
    return 0

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    r=sub.add_parser("run");r.add_argument("--repo",type=Path,required=True);r.add_argument("--state",type=Path,required=True)
    r.add_argument("--cycles",type=int,default=2);r.add_argument("--rounds",type=int,default=12);r.add_argument("--agent-seconds",type=int,default=600)
    r.add_argument("--model",default=MODEL);r.add_argument("--enable-existing-ollama",action="store_true")
    r.add_argument("--review-key");r.add_argument("--require-signed",action="store_true")
    r.add_argument("--local-runner","--local-subprocess","--allow-local-subprocess","--allow-local-runner",dest="local_runner",action="store_true",
                   help="Explicitly allow weaker local_subprocess isolation without Docker")
    r.add_argument("--isolation",choices=(ISOLATION_DOCKER,ISOLATION_LOCAL),default=None)
    r.add_argument("--rollback-experiment",help="Explicitly restore the parent of the current private experimental commit")
    w=sub.add_parser("worker")
    for key in ("workspace","checks","output"):w.add_argument("--"+key,type=Path,required=True)
    for key in ("image","goal","model"):w.add_argument("--"+key,required=True)
    w.add_argument("--rounds",type=int,required=True)
    w.add_argument("--local-runner","--local-subprocess","--allow-local-subprocess","--allow-local-runner",dest="local_runner",action="store_true")
    a=p.parse_args()
    if getattr(a,"review_key",None) is None:
        a.review_key=take_inherited_review_key_path()
    if a.cmd=="worker":return worker(a)
    if not 1<=a.cycles<=MAX_CYCLES or not 1<=a.rounds<=MAX_ROUNDS or not 30<=a.agent_seconds<=900:p.error("budget")
    source,state=safe_state(a.repo,a.state)
    with (state/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        base=state/"experimental-repo"
        if not base.exists():
            original,dirty=make_clone(source,base)
            atomic(state/"origin.json",dict(source=str(source),commit=original,source_was_dirty=dirty,policy=POLICY))
        else:
            origin=load(state/"origin.json")
            if origin["source"]!=str(source) or origin["policy"]!=POLICY or not promotion_clean(base) or git(base,"remote"):raise ValueError("state mismatch")
        recover(base,state)
        if a.rollback_experiment:return rollback(base,state,a.rollback_experiment,key_path=a.review_key,require_signed=a.require_signed)
        local=resolve_local_runner(a.local_runner,a.isolation)
        if local:image=None
        else:
            try:image=image_id()
            except (OSError,ValueError,subprocess.SubprocessError) as e:
                # Infrastructure failures are preserved as a diagnostic, no fallback.
                detail=str(e)+"; local_subprocess runner is disabled by default; enable explicitly with --local-runner"
                report=dict(id=uuid.uuid4().hex,status="infrastructure_unavailable",error=detail,policy=POLICY,baseline=oid(base),production_activated=False,**isolation_fields(local))
                report["waypoint_checkpoint"]=archive(state/"waypoints.sqlite",report)
                import selfdev_evidence97 as evidence
                try:report["evidence_bundle"]=evidence.write_bundle(state,report,key_path=a.review_key,require_signed=a.require_signed)
                except ValueError as exc:report["evidence_error"]=str(exc)
                atomic(state/"last.json",report);print("CYCLE",canonical(report),flush=True);return 2
        reports=[]
        for _ in range(a.cycles):
            # Limit retained reports/patches, excluding the single Git clone.
            if sum(p.stat().st_size for p in (state/"runs").rglob("*") if p.is_file())>MAX_STORAGE:break
            reports.append(cycle(base,state,image,a.model,a.rounds,a.agent_seconds,a.enable_existing_ollama,key_path=a.review_key,require_signed=a.require_signed,local_runner=local))
        last_bundle=next((r.get("evidence_bundle") for r in reversed(reports)
                          if isinstance(r.get("evidence_bundle"),dict)),{})
        summary=dict(cycles=len(reports),verified=sum(r["status"]=="verified_candidate" for r in reports),statuses=[r["status"] for r in reports],initial_source=load(state/"origin.json")["commit"],experimental_head=oid(base),production_activated=False,native_intelligence_improvement="not measured",
                     signature_algorithm=last_bundle.get("signature_algorithm"),key_id=last_bundle.get("key_id"),**isolation_fields(local))
        atomic(state/"summary.json",summary);print("SUMMARY",canonical(summary),flush=True)
        return 0 if reports and all(r["status"] in ("verified_candidate","no_defect_in_approved_probes") for r in reports) else 2
if __name__=="__main__":raise SystemExit(main())
