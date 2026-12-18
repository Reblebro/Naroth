#!/usr/bin/env python3
"""Automatic deficiency discovery for the real Naroth source tree.

This module scans the repository, turns real signals into queue candidates with
file/line/message evidence, and provides deterministic, repeatable capability
checks for those candidates. It does not create fake faults or seed entries.
"""
import argparse,ast,hashlib,json,os,re,subprocess,sys,time
from pathlib import Path
import self_develop96 as d

FINDER_FORMAT="seth-deficiency-discovery-v1"
DISCOVERY_QUEUE_FORMAT="seth-work-queue-discovery-v1"
MAX_SOURCE_FILES=512
MAX_SOURCE_BYTES=2*1024*1024
MAX_SOURCE_TOTAL_BYTES=16*1024*1024
MAX_TEST_FILES=256
MAX_TEST_TOTAL_BYTES=16*1024*1024
MAX_FINDINGS=256
MAX_PATCH=32*1024
_MARKER_WORDS=("TO"+"DO","FIX"+"ME","XX"+"X","HA"+"CK")
MARKER=re.compile(r"\b(?:"+"|".join(_MARKER_WORDS)+r")\b|"+"Not"+"ImplementedError"+r"|\braise\s+Not"+"Implemented"+r"\b")
PROTECTED_PREFIXES=("selfdev_","self_evolve","self_develop","project_patch","quality_gate",
                    "seth_","ed25519_")
PROTECTED_NAMES=frozenset(("topics.py","native.py"))
IMPACT={"test_failure":90,"probe_failure":88,"marker":80,"unused_import":72,
        "raise_common_path":60,"uncovered_public_function":50}
RISK={"test_failure":2,"probe_failure":2,"marker":1,"unused_import":1,
      "raise_common_path":2,"uncovered_public_function":2}

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(",",":"))

def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()

def source_root(root):
    root=Path(root).resolve(strict=True)
    if not root.is_dir():raise ValueError("discovery root must be a directory")
    return d.source_dir(root)

def protected(relpath):
    name=Path(relpath).name
    return name in PROTECTED_NAMES or name.startswith(PROTECTED_PREFIXES)

def _safe_python_relpath(relpath):
    if not isinstance(relpath,str) or not relpath or not relpath.endswith(".py"):
        return None
    if "\\" in relpath or relpath.startswith("/"):
        return None
    parts=Path(relpath).parts
    if not parts or any(part in ("",".","..") for part in parts):
        return None
    return Path(*parts)

def _safe_relative_file(root,relpath):
    rel=_safe_python_relpath(relpath)
    if rel is None:return None
    try:
        src=source_root(root);target=src/rel
        if target.is_symlink() or not target.is_file():return None
        resolved=target.resolve(strict=True)
        if not resolved.is_relative_to(src.resolve(strict=True)):return None
        if target.stat().st_size>MAX_SOURCE_BYTES:return None
        return target
    except (OSError,ValueError,TypeError):
        return None

def repair_allowed(root,relpath):
    rel=_safe_python_relpath(relpath)
    if rel is None or rel.name.startswith("test_") or protected(relpath):return False
    return _safe_relative_file(root,relpath) is not None

HOST_TEST_FILE="test_discovery_repairs101.py"

def test_repair_allowed(root,relpath,finding=None):
    rel=_safe_python_relpath(relpath)
    if rel is None or not rel.name.startswith("test_"):return False
    return _safe_relative_file(root,relpath) is not None

def path_allowed_for_finding(root,finding,relpath):
    signal=finding.get("signal")
    if relpath==finding.get("path"):
        if signal=="test_failure":return test_repair_allowed(root,relpath,finding)
        return repair_allowed(root,relpath)
    if signal in ("uncovered_public_function","marker","raise_common_path"):
        return test_repair_allowed(root,relpath,finding)
    return False

def _read(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_SOURCE_BYTES:
            return None
        data=path.read_bytes()
        if b"\x00" in data:return None
        return data.decode("utf-8")
    except (OSError,UnicodeDecodeError):
        return None

def _visible_python_paths(src):
    for path in sorted(src.rglob("*.py")):
        try:rel=path.relative_to(src)
        except ValueError:continue
        if any(part=="__pycache__" or part.startswith(".") for part in rel.parts[:-1]):
            continue
        if path.is_symlink() or not path.is_file():continue
        yield path

def scan_source_tree(root):
    src=source_root(root)
    rows=[];total=0;considered=0;skipped_large=0;truncated=False
    for path in _visible_python_paths(src):
        if path.name.startswith("test_"):continue
        considered+=1
        if len(rows)>=MAX_SOURCE_FILES:
            truncated=True;break
        size=path.stat().st_size
        if size>MAX_SOURCE_BYTES:
            skipped_large+=1;continue
        if total+size>MAX_SOURCE_TOTAL_BYTES:
            truncated=True;break
        rows.append(path);total+=size
    stats=dict(recursive=True,files_scanned=len(rows),bytes_scanned=total,
               files_considered=considered,skipped_large=skipped_large,truncated=truncated,
               max_files=MAX_SOURCE_FILES,max_file_bytes=MAX_SOURCE_BYTES,
               max_total_bytes=MAX_SOURCE_TOTAL_BYTES)
    return rows,stats

def source_files(root):
    return scan_source_tree(root)[0]

def scan_test_tree(root):
    src=source_root(root)
    rows=[];total=0;truncated=False;considered=0
    for path in _visible_python_paths(src):
        if not path.name.startswith("test_"):continue
        considered+=1
        if len(rows)>=MAX_TEST_FILES:
            truncated=True;break
        size=path.stat().st_size
        if size>MAX_SOURCE_BYTES:
            continue
        if total+size>MAX_TEST_TOTAL_BYTES:
            truncated=True;break
        rows.append(path);total+=size
    stats=dict(recursive=True,files_scanned=len(rows),bytes_scanned=total,
               files_considered=considered,truncated=truncated,
               max_files=MAX_TEST_FILES,max_file_bytes=MAX_SOURCE_BYTES,
               max_total_bytes=MAX_TEST_TOTAL_BYTES)
    return rows,stats

def test_files(root):
    return scan_test_tree(root)[0]

def test_text(root):
    chunks=[]
    for path in test_files(root):
        text=_read(path)
        if text is not None:chunks.append(text)
    return "\n".join(chunks)

def _used_names(tree):
    used=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Name) and isinstance(node.ctx,ast.Load):
            used.add(node.id)
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target,ast.Name) and target.id=="__all__":
                    value=node.value
                    if isinstance(value,(ast.List,ast.Tuple,ast.Set)):
                        for item in value.elts:
                            if isinstance(item,ast.Constant) and isinstance(item.value,str):used.add(item.value)
    return used

def unused_imports_in_text(text):
    """Return whole single-line import statements whose bound names are unused."""
    tree=ast.parse(text)
    used=_used_names(tree)
    rows=[]
    for node in tree.body:
        if not isinstance(node,(ast.Import,ast.ImportFrom)):continue
        if isinstance(node,ast.ImportFrom) and node.module=="__future__":continue
        if node.lineno!=node.end_lineno:continue
        if any(alias.name=="*" for alias in node.names):continue
        names=[]
        for alias in node.names:
            if isinstance(node,ast.Import):
                bound=alias.asname or alias.name.split(".")[0]
            else:
                bound=alias.asname or alias.name
            names.append(bound)
        if not names or any(name in used for name in names):continue
        statement=ast.get_source_segment(text,node) or ""
        rows.append(dict(line=node.lineno,names=names,statement=statement.strip()))
    return rows

def _symbol_line(root,relpath,symbol):
    text=_read(source_root(root)/relpath)
    if text is None:return 0
    try:tree=ast.parse(text)
    except SyntaxError:return 0
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name==symbol:
            return node.lineno
    return 0

def _finding(signal,relpath,line,message,key,extra=None,root=None):
    root=Path(root) if root is not None else None
    impact=IMPACT[signal];risk=RISK[signal]
    if protected(relpath):impact=max(1,impact-14);risk=min(5,risk+2)
    digest=hashlib.sha256((signal+"|"+relpath+"|"+key).encode("utf-8")).hexdigest()[:12]
    stem=re.sub(r"[^a-z0-9]+","-",Path(relpath).stem.lower()).strip("-")[:24] or "source"
    ident=f"disc-{signal.replace('_','-')}-{stem}-{digest}"
    if len(ident)>64:ident=ident[:64]
    target=f"discovery:{signal}:{relpath}:{key}"
    if len(target)>180:target=target[:180]
    evidence=dict(file=relpath,line=int(line or 0),message=message[:400])
    finding=dict(id=ident,signal=signal,path=relpath,line=int(line or 0),message=message[:400],
                 evidence=evidence,evidence_needed=[f"{relpath}:{line}: {message}"[:400]],
                 impact=impact,risk=risk,fingerprint=signal+"|"+relpath+"|"+key,
                 target=target,key=key,capability_kind=signal,)
    text=None
    if root is not None:
        text=_read(source_root(root)/relpath)
    finding["source_sha256"]=sha256_bytes(text.encode("utf-8")) if text is not None else ""
    if extra:finding.update(extra)
    finding["title"]=_title(signal,relpath,line,message)
    finding["capability_check"]=_capability_check(signal,relpath,finding)
    return finding

def _title(signal,relpath,line,message):
    if signal=="unused_import":return f"Remove unused import in {relpath}:{line}"
    if signal=="marker":return f"Resolve {relpath}:{line} marker: {message[:120]}"
    if signal=="raise_common_path":return f"Repair unconditional raise in {relpath}:{line}"
    if signal=="uncovered_public_function":return f"Add test coverage for {relpath}:{line}"
    if signal=="probe_failure":return f"Fix failing local probe in {relpath}:{line}"
    if signal=="test_failure":return f"Fix failing test {relpath}:{line}"
    return f"Deficiency in {relpath}:{line}"

def _script_command(*args):
    return [sys.executable,"-B",str(Path(__file__).resolve()),*args]

def _capability_check(signal,relpath,finding):
    if signal=="unused_import":
        names=",".join(finding.get("names",[]))
        cmd=_script_command("check-unused-import","--root",".","--file",relpath,"--names",names)
        timeout=30
    elif signal=="marker":
        cmd=_script_command("check-marker","--root",".","--file",relpath,"--needle",finding.get("needle",""))
        if finding.get("symbol"):cmd.extend(["--symbol",finding["symbol"]])
        timeout=60
    elif signal=="raise_common_path":
        cmd=_script_command("check-raise","--root",".","--file",relpath,"--symbol",finding.get("symbol",""))
        timeout=30
    elif signal=="uncovered_public_function":
        cmd=_script_command("check-covered","--root",".","--file",relpath,"--symbol",finding.get("symbol",""))
        timeout=30
    elif signal=="probe_failure":
        cmd=_script_command("check-probe","--root",".","--probe",finding.get("probe_id",""))
        timeout=90
    elif signal=="test_failure":
        cmd=_script_command("check-test","--root",".","--target",finding.get("test_id",""))
        timeout=90
    else:
        raise ValueError("unsupported discovery signal "+str(signal))
    return dict(command=cmd,cwd="candidate",timeout=timeout)

def _unused_findings(root):
    rows=[];finder_root=source_root(root)
    for path in source_files(root):
        text=_read(path)
        if text is None:continue
        try:imports=unused_imports_in_text(text)
        except (SyntaxError,ValueError):continue
        rel=path.relative_to(finder_root).as_posix()
        for item in imports:
            names=item["names"];key=",".join(names)
            message=f"unused import statement '{item['statement']}' (bound name {', '.join(names)} is never used)"
            finding=_finding("unused_import",rel,item["line"],message,key,
                             extra=dict(names=names,statement=item["statement"],end_line=item["line"]),root=root)
            # Keep the readable names for titles.
            finding["title"]=f"Remove unused import {', '.join(names)} in {rel} (line {item['line']})"
            rows.append(finding)
    return rows

def _marker_symbol(tree,lines,number):
    funcs=[node for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and not node.name.startswith("_")]
    enclosing=[node for node in funcs if node.lineno<=number<=node.end_lineno]
    if enclosing:
        return min(enclosing,key=lambda node:node.end_lineno-node.lineno).name
    following=[node for node in funcs if node.lineno>number]
    if following:
        node=min(following,key=lambda item:item.lineno)
        between=lines[number:node.lineno-1]
        if all((not item.strip()) or item.lstrip().startswith("#") for item in between):
            return node.name
    return None

def _marker_findings(root):
    rows=[];finder_root=source_root(root)
    for path in source_files(root):
        text=_read(path)
        if text is None:continue
        lines=text.splitlines()
        try:tree=ast.parse(text)
        except SyntaxError:tree=None
        for number,line in enumerate(lines,1):
            match=MARKER.search(line)
            if not match:continue
            needle=line.strip()
            message=f"{match.group(0)} marker: {needle[:220]}"
            symbol=_marker_symbol(tree,lines,number) if tree is not None else None
            rel=path.relative_to(finder_root).as_posix()
            rows.append(_finding("marker",rel,number,message,needle[:180],
                                 extra=dict(marker=match.group(0),needle=needle,symbol=symbol),root=root))
    return rows

def _is_unconditional_raise(fn):
    body=list(fn.body)
    if body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant) \
       and isinstance(body[0].value.value,str):
        body=body[1:]
    if not body:return False
    if isinstance(body[0],ast.Raise):return True
    return all(isinstance(stmt,ast.Raise) for stmt in body)

def _raise_findings(root):
    rows=[];finder_root=source_root(root)
    for path in source_files(root):
        text=_read(path)
        if text is None:continue
        try:tree=ast.parse(text)
        except SyntaxError:continue
        for node in tree.body:
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
            if node.name.startswith("_") or not _is_unconditional_raise(node):continue
            line=node.lineno
            message=f"public function '{node.name}' raises on its common path at line {line}"
            rel=path.relative_to(finder_root).as_posix()
            rows.append(_finding("raise_common_path",rel,line,message,node.name,
                                 extra=dict(symbol=node.name),root=root))
    return rows

def _executable_names(text):
    names=set()
    try:tree=ast.parse(text)
    except (SyntaxError,ValueError,TypeError):return names
    for node in ast.walk(tree):
        if isinstance(node,ast.Name):
            names.add(node.id)
        elif isinstance(node,ast.Attribute):
            names.add(node.attr)
        elif isinstance(node,(ast.Import,ast.ImportFrom)):
            for alias in node.names:
                if alias.asname:
                    names.add(alias.asname)
                else:
                    names.add(alias.name.split(".")[0])
                if "." in alias.name:
                    names.add(alias.name.split(".")[-1])
    return names

_TEST_IDENTIFIER_CACHE={}

def _test_identifiers(root):
    names=set()
    for path in test_files(root):
        try:st=path.stat()
        except OSError:continue
        key=(st.st_mtime_ns,st.st_size)
        cached=_TEST_IDENTIFIER_CACHE.get(str(path))
        if cached is None or cached[0]!=key:
            text=_read(path)
            cached=(key,_executable_names(text) if text is not None else set())
            _TEST_IDENTIFIER_CACHE[str(path)]=cached
        names.update(cached[1])
    return names

def _covered(symbol,tests):
    if isinstance(tests,str):return symbol in _executable_names(tests)
    return symbol in tests

def _uncovered_findings(root):
    tests=_test_identifiers(root);rows=[];finder_root=source_root(root)
    for path in source_files(root):
        text=_read(path)
        if text is None:continue
        try:tree=ast.parse(text)
        except SyntaxError:continue
        for node in tree.body:
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
            if node.name.startswith("_") or node.name=="main":continue
            if _covered(node.name,tests):continue
            line=node.lineno
            message=f"public function '{node.name}' has no reference in any test file"
            rel=path.relative_to(finder_root).as_posix()
            rows.append(_finding("uncovered_public_function",rel,line,message,node.name,
                                 extra=dict(symbol=node.name),root=root))
    return rows

def _module_name(path):
    rel=path.as_posix()
    if rel.endswith(".py"):rel=rel[:-3]
    return rel.replace("/",".")

_UNITTEST_WRAPPER=r"""
import contextlib,io,json,os,sys,unittest
result_path=sys.argv[1]
targets=sys.argv[2:]
sys.argv=[sys.argv[0]]
sys.path.insert(0,os.getcwd())
buffer=io.StringIO()
payload={"completed":False,"tests_run":0}
try:
    with contextlib.redirect_stdout(buffer),contextlib.redirect_stderr(buffer):
        suite=unittest.TestLoader().loadTestsFromNames(targets)
        result=unittest.TextTestRunner(stream=buffer,verbosity=2).run(suite)
    payload={"completed":True,"tests_run":int(result.testsRun),
             "failures":len(result.failures),"errors":len(result.errors),
             "skipped":len(result.skipped),
             "expected_failures":len(getattr(result,"expectedFailures",[])),
             "was_successful":bool(result.wasSuccessful())}
except BaseException as exc:
    payload={"completed":False,"tests_run":0,"error":type(exc).__name__+": "+str(exc)}
with open(result_path,"w",encoding="utf-8") as handle:
    json.dump(payload,handle,sort_keys=True)
sys.stdout.write(buffer.getvalue())
sys.stdout.flush()
raise SystemExit(0 if payload.get("completed") and payload.get("was_successful") and payload.get("tests_run",0)>0 else 1)
"""

_RUN_UNITTEST_CACHE={}

def _run_unittest(root,targets,timeout=60):
    src=source_root(root)
    targets=list(targets)
    try:
        fingerprint=tuple((str(path),path.stat().st_mtime_ns,path.stat().st_size)
                          for path in _visible_python_paths(src))
    except OSError:
        fingerprint=None
    cache_key=(str(src),tuple(targets),fingerprint)
    if fingerprint is not None:
        cached=_RUN_UNITTEST_CACHE.get(cache_key)
        if cached is not None:return cached
    torch_needed=False
    for target in targets:
        parts=str(target).split(".")
        for i in range(len(parts),0,-1):
            candidate=src.joinpath(*parts[:i]).with_suffix(".py")
            if candidate.is_file():
                text=_read(candidate) or ""
                if "torch" in text or "_torch_fixtures104" in text:torch_needed=True
                break
        if torch_needed:break
    memory_bytes=2048*1024*1024 if torch_needed else None
    import tempfile
    token=os.urandom(16).hex()
    marker="SETH_FINDER_RESULT "+token+" "
    probe=r"""import contextlib,io,json,os,sys,unittest
targets=__TARGETS__
sys.argv=[sys.argv[0]]
sys.path.insert(0,os.getcwd())
buffer=io.StringIO()
payload={"completed":False,"tests_run":0}
try:
    with contextlib.redirect_stdout(buffer),contextlib.redirect_stderr(buffer):
        suite=unittest.TestLoader().loadTestsFromNames(targets)
        result=unittest.TextTestRunner(stream=buffer,verbosity=2).run(suite)
    payload={"completed":True,"tests_run":int(result.testsRun),
             "failures":len(result.failures),"errors":len(result.errors),
             "skipped":len(result.skipped),
             "expected_failures":len(getattr(result,"expectedFailures",[])),
             "was_successful":bool(result.wasSuccessful())}
except BaseException as exc:
    payload={"completed":False,"tests_run":0,"error":type(exc).__name__+": "+str(exc)}
sys.stdout.write(buffer.getvalue())
sys.stdout.write("\n"+__MARKER__+json.dumps(payload,sort_keys=True)+"\n")
sys.stdout.flush()
raise SystemExit(0 if payload.get("completed") and payload.get("was_successful") and payload.get("tests_run",0)>0 else 1)
""".replace("__TARGETS__",repr(list(targets))).replace("__MARKER__",repr(marker))
    with tempfile.TemporaryDirectory(prefix="seth-finder-unittest-") as tmp:
        checks=Path(tmp)/"checks";checks.mkdir()
        (checks/"probe.py").write_text(probe,encoding="utf-8")
        result=d.guarded_local_run(src,checks,suite="regression",timeout=timeout,memory_bytes=memory_bytes)
        raw=result.get("output") or ""
        if result.get("status")=="timeout":
            return 124,raw+"\nunittest timed out after "+str(timeout)+" seconds"
        if result.get("status")=="refused" or not result.get("guard_complete"):
            refusal=None
            for line in raw.splitlines():
                if line.startswith("SETH_LOCAL_REFUSAL "):
                    try:refusal=json.loads(line.split(" ",1)[1])
                    except ValueError:refusal=None
            reason=(refusal or {}).get("reason") or "sandbox refused candidate tests"
            return 1,"unittest harness did not complete; sandbox refused: "+str(reason)[:160]
        rows=[line for line in raw.splitlines() if line.startswith(marker)]
        if not rows:
            return 1,"unittest harness did not complete; exit %r\n%s" % (result.get("exit_code"),raw[-2000:])
        try:
            payload=json.loads(rows[-1][len(marker):])
        except ValueError:
            return 1,"unittest harness did not complete; malformed result\n%s" % raw[-2000:]
        completed=payload.get("completed") is True
        tests=payload.get("tests_run")
        if not completed or not isinstance(tests,int) or isinstance(tests,bool) or tests<1:
            return 1,"unittest harness did not complete or ran no tests; exit %r\n%s" % (result.get("exit_code"),raw[-2000:])
        failures=payload.get("failures")
        errors=payload.get("errors")
        successful=payload.get("was_successful") is True and failures==0 and errors==0
        count="Ran %d test%s in 0.000s\n" % (tests,"" if tests==1 else "s")
        body="\n".join(line for line in raw.splitlines() if not line.startswith(marker))
        if successful:
            answer=(0,count+"OK\n"+body)
        else:
            answer=(1,count+"FAILED (failures=%r, errors=%r)\n" % (failures,errors)+body)
        if fingerprint is not None:
            if len(_RUN_UNITTEST_CACHE)>256:_RUN_UNITTEST_CACHE.clear()
            _RUN_UNITTEST_CACHE[cache_key]=answer
        return answer

def _test_failure_rows(root,output,modules):
    src=source_root(root)
    default_file=None
    if modules:
        candidate=Path(modules[0])
        if not candidate.is_absolute():candidate=src/candidate
        try:default_file=candidate.resolve().relative_to(src).as_posix()
        except (OSError,ValueError):default_file=Path(modules[0]).name
    rows=[];current=None
    for line in output.splitlines():
        match=re.match(r"^(FAIL|ERROR):\s+(\S+)\s+\(([^)]+)\)",line)
        if match:
            current=dict(kind=match.group(1),test=match.group(2),test_id=match.group(3),
                         file=default_file or "unknown",line=0,message=line.strip())
            rows.append(current);continue
        if current is None:continue
        file_match=re.search(r'File "([^"]+)", line (\d+)',line)
        if file_match:
            raw=Path(file_match.group(1))
            try:rel=raw.resolve().relative_to(src).as_posix()
            except (OSError,ValueError):rel=raw.name
            if rel.startswith("test_") or "/test_" in rel:
                current["file"]=rel;current["line"]=int(file_match.group(2))
        elif line.startswith(("AssertionError","ValueError","TypeError","KeyError","RuntimeError",
                              "AttributeError","ImportError","ModuleNotFoundError")):
            current["message"]=(current["message"]+" | "+line.strip())[:400]
    return rows

def _test_findings(root,modules=None,timeout=60):
    src=source_root(root)
    if not modules:
        try:
            import selfdev_policy97 as policy
            modules=list(policy.REGRESSION_MODULES)
        except (ImportError,ValueError,TypeError):
            modules=[p.relative_to(src).as_posix() for p in test_files(root)]
    targets=[_module_name(Path(m)) for m in modules]
    if not targets:return []
    rc,output=_run_unittest(root,targets,timeout)
    if rc==0:return []
    rows=[];seen_causes=set()
    for item in _test_failure_rows(root,output,modules):
        rel=item["file"];line=item["line"]
        cause=(rel,line,item["kind"])
        if cause in seen_causes:continue
        seen_causes.add(cause)
        message=f"{item['kind']} {item['test']}: {item['message']}"
        key=item["test_id"]
        extra=dict(test_id=key,test=item["test"],needle=item["kind"])
        finding=_finding("test_failure",rel,line,message,key,extra=extra,root=root)
        finding["capability_before"]=dict(passed=False,status="failed",output=message[:400])
        rows.append(finding)
    return rows

def _probe_line(root,relpath,symbol):
    return _symbol_line(root,relpath,symbol)

def _probe_findings(root,observation=None,local_runner=False):
    try:
        import self_evolve97 as evolve
        import selfdev_policy97 as policy
    except (ImportError,ValueError,TypeError):
        return []
    rows=[]
    deadline=time.monotonic()+120
    for probe in policy.PROBES:
        if observation is not None:
            result=observation.get("public",{}).get(probe.id)
            if not isinstance(result,dict):continue
        else:
            if time.monotonic()>=deadline:break
            result=evolve.run_probe(Path(root),None,probe,deadline=deadline,local_runner=local_runner)
        if result.get("status")!="failed":continue
        line=_probe_line(root,probe.path,probe.symbol)
        output=str(result.get("output") or "")
        message=f"policy probe {probe.id} failed: {output[:260]}"
        key=probe.id
        finding=_finding("probe_failure",probe.path,line,message,key,
                         extra=dict(probe_id=probe.id,symbol=probe.symbol,
                                    evidence_sha256=result.get("cases_sha256")),root=root)
        finding["capability_before"]=dict(passed=False,status="failed",output=message[:400])
        rows.append(finding)
    return rows

def _ast_names(node):
    names=set()
    for child in ast.walk(node):
        if isinstance(child,ast.Name):names.add(child.id)
        elif isinstance(child,ast.Attribute):names.add(child.attr)
    return names

def _file_references_module_symbol(text,tree,relpath,symbol):
    stem=Path(relpath).stem
    dotted=relpath[:-3].replace("/",".") if relpath.endswith(".py") else relpath.replace("/",".")
    top=set()
    for node in tree.body:
        if isinstance(node,ast.Import):
            for alias in node.names:
                top.add(alias.name);top.add(alias.name.split(".")[0])
                if alias.asname:top.add(alias.asname)
        elif isinstance(node,ast.ImportFrom):
            if node.module:
                top.add(node.module);top.add(node.module.split(".")[0])
            for alias in node.names:
                top.add(alias.name);top.add(alias.asname or alias.name)
    if (stem in top or dotted in top) and symbol in _executable_names(text):
        return True
    for node in ast.walk(tree):
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
        has_module=False
        for child in ast.walk(node):
            if isinstance(child,ast.Constant) and isinstance(child.value,str):
                value=child.value
                if value==stem or value==dotted or value.endswith("."+stem) or value.endswith("/"+stem):
                    has_module=True;break
            elif isinstance(child,ast.Import):
                for alias in child.names:
                    name=alias.name
                    if name==stem or name==dotted or name.startswith(dotted+".") or name.startswith(stem+"."):
                        has_module=True;break
            elif isinstance(child,ast.ImportFrom) and child.module:
                name=child.module
                if name==stem or name==dotted or name.startswith(dotted+".") or name.startswith(stem+"."):
                    has_module=True
            if has_module:break
        if has_module and symbol in _ast_names(node):
            return True
    return False

def _module_test_reference(root,relpath,symbol):
    for path in test_files(root):
        text=_read(path)
        if text is None or symbol not in _executable_names(text):continue
        try:tree=ast.parse(text)
        except (SyntaxError,ValueError,TypeError):continue
        if _file_references_module_symbol(text,tree,relpath,symbol):
            return True
    return False

def _referencing_test_modules(root,symbol,relpath=None):
    source=source_root(root);mods=[]
    paths=sorted(test_files(root),key=lambda p:(0 if p.name=="test_discovery_repairs101.py" else 1,p.as_posix()))
    for path in paths:
        text=_read(path)
        if text is None or symbol not in _executable_names(text):continue
        if relpath:
            try:tree=ast.parse(text)
            except (SyntaxError,ValueError,TypeError):continue
            if not _file_references_module_symbol(text,tree,relpath,symbol):continue
        mod=path.relative_to(source).as_posix()
        if mod.endswith(".py"):mod=mod[:-3]
        mod=mod.replace("/",".")
        if mod not in mods:mods.append(mod)
        if len(mods)>=4:break
    return mods

def _coverage_check(root,symbol,relpath=None):
    source=source_root(root)
    if symbol not in _test_identifiers(root):
        return dict(passed=False,status="failed",output=f"no test reference for '{symbol}'")
    modules=_referencing_test_modules(root,symbol,relpath)
    if not modules:
        return dict(passed=False,status="failed",output=f"no test module references '{symbol}'")
    rc,out=_run_unittest(source,modules,timeout=60)
    ran=re.search(r"Ran (\d+) test",out)
    if rc==0 and ran and int(ran.group(1))>=1:
        return dict(passed=True,status="passed",output=f"test reference for '{symbol}' found; ran {ran.group(1)} tests")
    return dict(passed=False,status="failed",output=(f"test reference for '{symbol}' found but tests failed: exit {rc}\n"+out)[-400:])

def check_finding(root,finding,local_runner=False):
    """Run the candidate's real capability check against root (no candidate execution)."""
    signal=finding.get("signal") or finding.get("capability_kind")
    relpath=finding.get("path") or finding.get("file") or ""
    source=source_root(root)
    path=_safe_relative_file(root,relpath) if relpath else None
    try:
        if signal=="unused_import":
            text=_read(path) if path is not None else None
            if text is None:return dict(passed=False,status="failed",output=f"{relpath}: unreadable source")
            imports=unused_imports_in_text(text)
            wanted=set(finding.get("names",[]));hits=[]
            for item in imports:
                if wanted & set(item["names"]):
                    hits.append(f"{relpath}:{item['line']}: unused import '{item['statement']}'")
            if hits:return dict(passed=False,status="failed",output="\n".join(hits))
            return dict(passed=True,status="passed",output=f"{relpath}: unused import signal cleared")
        if signal=="marker":
            text=_read(path) if path is not None else None
            if text is None:return dict(passed=False,status="failed",output=f"{relpath}: unreadable source")
            needle=finding.get("needle","")
            if any(line.strip()==needle for line in text.splitlines()):
                return dict(passed=False,status="failed",output=f"{relpath}: marker line still present: {needle[:200]}")
            symbol=finding.get("symbol")
            if symbol:
                cov=_coverage_check(root,symbol,relpath)
                if not cov.get("passed"):
                    return dict(passed=False,status="failed",output=f"{relpath}: marker line cleared but real test missing or failing: {cov.get('output','')}"[:400])
                return dict(passed=True,status="passed",output=f"{relpath}: marker cleared; {cov.get('output','')}")
            return dict(passed=True,status="passed",output=f"{relpath}: marker cleared")
        if signal=="raise_common_path":
            text=_read(path) if path is not None else None
            if text is None:return dict(passed=False,status="failed",output=f"{relpath}: unreadable source")
            tree=ast.parse(text);symbol=finding.get("symbol","")
            for node in tree.body:
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==symbol:
                    if _is_unconditional_raise(node):
                        return dict(passed=False,status="failed",
                                    output=f"{relpath}:{node.lineno}: function '{symbol}' still raises on its common path")
                    cov=_coverage_check(root,symbol,relpath)
                    if not cov.get("passed"):
                        return dict(passed=False,status="failed",
                                    output=f"{relpath}: function '{symbol}' no longer raises unconditionally but real test missing or failing: {cov.get('output','')}"[:400])
                    return dict(passed=True,status="passed",output=f"{relpath}: function '{symbol}' no longer raises unconditionally; {cov.get('output','')}")
            return dict(passed=False,status="failed",output=f"{relpath}: function '{symbol}' not found")
        if signal=="uncovered_public_function":
            symbol=finding.get("symbol","")
            cov=_coverage_check(root,symbol,relpath)
            if cov.get("passed"):
                return dict(passed=True,status="passed",output=f"{relpath}: {cov.get('output','')}")
            return dict(passed=False,status="failed",output=f"{relpath}: {cov.get('output','')}"[:400])
        if signal=="probe_failure":
            import self_evolve97 as evolve
            import selfdev_policy97 as policy
            probe=policy.BY_ID.get(finding.get("probe_id",""))
            if probe is None:return dict(passed=False,status="error",output="unknown probe id")
            result=evolve.run_probe(source,None,probe,deadline=time.monotonic()+60,local_runner=local_runner)
            passed=result.get("status")=="passed"
            return dict(passed=passed,status="passed" if passed else "failed",
                        output=f"probe {probe.id}: {result.get('status')} {str(result.get('output') or '')[:300]}"[:400])
        if signal=="test_failure":
            target=finding.get("test_id","")
            rc,out=_run_unittest(source,[target],timeout=60)
            passed=(rc==0)
            return dict(passed=passed,status="passed" if passed else "failed",
                        output=(f"test {target}: exit {rc}\n"+out)[-400:])
    except (OSError,ValueError,TypeError,SyntaxError,subprocess.SubprocessError) as exc:
        return dict(passed=False,status="error",output=str(exc)[:400])
    return dict(passed=False,status="error",output="unknown discovery signal "+str(signal))

def discover(root,include_probes=True,local_runner=False,include_tests=False,
             test_modules=None,observation=None,limit=64,now=None):
    """Scan source root and return ranked, evidenced deficiency findings."""
    root=Path(root).resolve(strict=True);source=source_root(root)
    findings=[]
    for detector in (_unused_findings,_marker_findings,_raise_findings,_uncovered_findings):
        try:findings.extend(detector(root))
        except (OSError,ValueError,TypeError,SyntaxError):continue
    if include_tests:
        try:findings.extend(_test_findings(root,test_modules))
        except (OSError,ValueError,TypeError,SyntaxError,subprocess.SubprocessError):pass
    if include_probes:
        try:findings.extend(_probe_findings(root,observation=observation,local_runner=local_runner))
        except (OSError,ValueError,TypeError,SyntaxError):pass
    by_fingerprint={}
    for finding in findings:
        fingerprint=finding["fingerprint"]
        if fingerprint not in by_fingerprint:by_fingerprint[fingerprint]=finding
    unique=list(by_fingerprint.values())
    for finding in unique:
        if "capability_before" not in finding:
            finding["capability_before"]=check_finding(source,finding)
    unique=[finding for finding in unique if finding.get("capability_before",{}).get("passed") is False]
    unique.sort(key=lambda f:(-f["impact"],f["risk"],f["id"]))
    if type(limit) is int and limit>=0:unique=unique[:limit]
    return unique

def entry_for(finding):
    entry=dict(id=finding["id"],title=finding["title"],target=finding["target"],
               impact=finding["impact"],risk=finding["risk"],
               evidence_needed=list(finding["evidence_needed"]),state="open",
               capability_check=dict(finding["capability_check"]),
               discovery=dict(format=FINDER_FORMAT,signal=finding["signal"],
                              fingerprint=finding["fingerprint"],file=finding["path"],
                              line=finding["line"],message=finding["message"],
                              source_sha256=finding.get("source_sha256",""),
                              symbol=finding.get("symbol"),names=finding.get("names"),
                              probe_id=finding.get("probe_id"),test_id=finding.get("test_id"),
                              capability_kind=finding.get("capability_kind"),
                              capability_before=finding.get("capability_before"),
                              evidence=dict(finding["evidence"])))
    return entry

def mutations(text,finding):
    """Yield deterministic repairs for supported discovery findings."""
    if finding.get("signal")!="unused_import":return
    wanted=set(finding.get("names",[]))
    try:rows=unused_imports_in_text(text)
    except (SyntaxError,ValueError):return
    for item in rows:
        if not (wanted & set(item["names"])):continue
        if set(item["names"])!=wanted:continue
        lines=text.splitlines(True)
        index=item["line"]-1
        if not 0<=index<len(lines):continue
        revised="".join(lines[:index]+lines[index+1:])
        try:compile(revised,finding.get("path","candidate.py"),"exec",dont_inherit=True)
        except SyntaxError:continue
        if revised!=text:
            yield "remove-unused-import:"+",".join(sorted(wanted)),revised

def patch_for(root,relpath,text):
    src=source_root(root);path=src/relpath
    raw=path.read_bytes();old=raw.decode("utf-8")
    if old==text:raise ValueError("unchanged candidate")
    if not old.endswith("\n") or not text.endswith("\n"):raise ValueError("unsupported newline format")
    import difflib
    rel=d.repo_path(root,relpath)
    patch="".join(difflib.unified_diff(old.splitlines(True),text.splitlines(True),
                                       fromfile="a/"+rel,tofile="b/"+rel)).encode("utf-8")
    if not 0<len(patch)<=MAX_PATCH:raise ValueError("patch size")
    return patch

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    scan=sub.add_parser("discover")
    scan.add_argument("--repo",type=Path,required=True)
    scan.add_argument("--probes",action=argparse.BooleanOptionalAction,default=True)
    scan.add_argument("--local-runner",action="store_true")
    scan.add_argument("--tests",action="store_true")
    scan.add_argument("--test-module",action="append",default=None)
    scan.add_argument("--limit",type=int,default=64)
    check=sub.add_parser("check-unused-import")
    check.add_argument("--root",type=Path,default=Path("."))
    check.add_argument("--file",required=True)
    check.add_argument("--names",required=True)
    marker=sub.add_parser("check-marker")
    marker.add_argument("--root",type=Path,default=Path("."))
    marker.add_argument("--file",required=True)
    marker.add_argument("--needle",required=True)
    marker.add_argument("--symbol",default=None)
    raise_cmd=sub.add_parser("check-raise")
    raise_cmd.add_argument("--root",type=Path,default=Path("."))
    raise_cmd.add_argument("--file",required=True)
    raise_cmd.add_argument("--symbol",required=True)
    covered=sub.add_parser("check-covered")
    covered.add_argument("--root",type=Path,default=Path("."))
    covered.add_argument("--file",required=True)
    covered.add_argument("--symbol",required=True)
    probe=sub.add_parser("check-probe")
    probe.add_argument("--root",type=Path,default=Path("."))
    probe.add_argument("--probe",required=True)
    probe.add_argument("--local-runner",action="store_true")
    test=sub.add_parser("check-test")
    test.add_argument("--root",type=Path,default=Path("."))
    test.add_argument("--target",required=True)
    args=parser.parse_args(argv)
    if args.cmd=="discover":
        findings=discover(args.repo,include_probes=args.probes,local_runner=args.local_runner,
                          include_tests=args.tests,test_modules=args.test_module,limit=args.limit)
        print("DISCOVERY_RESULT "+canonical(dict(format=FINDER_FORMAT,count=len(findings),
              findings=findings)),flush=True)
        return 0
    if args.cmd=="check-unused-import":
        finding=dict(signal="unused_import",path=args.file,names=[n for n in args.names.split(",") if n])
    elif args.cmd=="check-marker":
        finding=dict(signal="marker",path=args.file,needle=args.needle,symbol=args.symbol)
    elif args.cmd=="check-raise":
        finding=dict(signal="raise_common_path",path=args.file,symbol=args.symbol)
    elif args.cmd=="check-covered":
        finding=dict(signal="uncovered_public_function",path=args.file,symbol=args.symbol)
    elif args.cmd=="check-probe":
        finding=dict(signal="probe_failure",path="",probe_id=args.probe)
    else:
        finding=dict(signal="test_failure",path="",test_id=args.target)
    result=check_finding(args.root,finding,local_runner=bool(getattr(args,"local_runner",False)))
    print(canonical(result),flush=True)
    return 0 if result.get("passed") else 1

if __name__=="__main__":
    raise SystemExit(main())
