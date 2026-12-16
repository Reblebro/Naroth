"""Owner-controlled evidence probes and diagnostic source policy.
These are regression specifications, not injected faults or prewritten patches.
"""
import ast
import importlib.util
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from selfdev_discovery97 import python_error_cases
from selfdev_resource97 import meminfo_cases

@dataclass(frozen=True)
class Probe:
    id:str
    path:str
    symbol:str
    description:str
    benefit:str
    dependencies:tuple
    value:int
    risk:int
    public:tuple
    hidden:tuple
    strategy:str
    cost:int=1

# Each observation has an expected result and two separate test partitions.
def log(body,expected,level="",tag=""):
    return ("project_logs","classify",[level,body,tag],expected)
def build(body,expected,kind="fatal error"):
    return ("build_report","classify",[body,kind],expected)

PROBES=(
    Probe("python-traceback","project_logs.py","EXCEPTION",
          "Plain Python traceback headers are omitted from diagnostic counts.",
          "Recognize runtime exceptions even without an error-level prefix.",
          ("crash_frames.py","report_bridge.py"),9,2,
          (log("Traceback (most recent call last):","exception"),
           log("Traceback (most recent call last)extra",None)),
          (log("Traceback (most recent call last)","exception"),
           log("prefix Traceback (most recent call last): details","exception"),
           log("ValueErrorException: failed","exception"),
           log("notTraceback (most recent call last):",None)),
          "regex-boundary"),
    Probe("compiler-source-file","build_report.py","classify",
          "A compiler cannot-open-source-file diagnostic is not classified with missing/unavailable file diagnostics.",
          "Improve file-related build triage for MSVC-style messages.",
          ("report_bridge.py","project_review.py"),8,2,
          (build("Cannot open source file: 'main.cpp'","missing_file"),
           build("Cannot open include file: 'header.h'","missing_file"),
           build("cannot open source window","other_fatal_error")),
          (build("cannot open source file: 'other.c'","missing_file","error"),
           build("cannot open include file: 'another.h'","missing_file"),
           build("cannot open source directory","other_fatal_error"),
           build("syntax error","syntax")),
          "membership-extension"),
    Probe("panic-punctuation","project_logs.py","PANIC",
          "Panic matching accepts unrelated word suffixes, such as fatal errorless.",
          "Reduce false panic counts while preserving punctuation-ended real events.",
          ("crash_frames.py","report_bridge.py"),7,2,
          (log("panic: initialization failed","panic_or_abort"),
           log("companic: initialization failed",None),
           log("fatal errorless initialization",None)),
          (log("panic!","panic_or_abort"),
           log("panic:","panic_or_abort"),
           log("thread 'main' panicked at src/lib.rs:2","panic_or_abort"),
           log("panic!extra",None),
           log("fatal error: failed","panic_or_abort"),
           log("abort message: details","panic_or_abort")),
          "regex-boundary"),
)
# The adapter discovers concrete class-name counterexamples rather than listing
# the individual failing names by hand.
_error_public,_error_hidden=python_error_cases()
PROBES += (Probe("python-builtins-errors","project_logs.py","EXCEPTION",
    "Unlevelled Python built-in error class diagnostics should be recognized.",
    "Recover exception evidence from Python logs without severity prefixes.",
    ("crash_frames.py","report_bridge.py"),6,3,_error_public,_error_hidden,
    "regex-type-suffix",2),)
_mem_public,_mem_hidden=meminfo_cases()
PROBES += (Probe("meminfo-unit-integrity","hardware.py","memory_values",
    "Memory accounting accepts unsupported or missing units as kB.",
    "Prevent malformed resource reports from producing incorrect byte counts.",
    ("runtime_profile.py","selfdev_supervisor97.py"),8,2,_mem_public,_mem_hidden,"unit-guard",2),)
BY_ID={p.id:p for p in PROBES}
# Only these non-orchestrator files may be changed; all tests and control
# modules are outside the experimental write boundary.
EDITABLE=frozenset(p.path for p in PROBES)
ROOT=Path(__file__).resolve().parent
MAX_SOURCE_FILES=512
MAX_SOURCE_BYTES=8*1024*1024
MAX_MODULE_BYTES=1024*1024
MAX_VIEW_MODULES=64
MAX_TEST_FILES=256
MAX_TEST_BYTES=4*1024*1024
MAX_REGRESSION_MODULES=32
REGRESSION_EXCLUSIONS={
    "test_bridge48.py":("test_git_invalid","test_git_local_head"),
    "test_build_report49.py":("test_snapshot_and_publish",),
    "tests/test_collaboration46.py":("test_http_read_only",),
    "tests/test_pengu47.py":("test_dashboard_query",),
}

class _ScopeBudget:
    def __init__(self,max_files,max_bytes):
        self.max_files=max_files;self.max_bytes=max_bytes;self.files=0;self.bytes=0
    def read(self,path,limit=MAX_MODULE_BYTES):
        if path.is_symlink() or not path.is_file():raise ValueError("scope requires regular files")
        if self.files>=self.max_files:raise ValueError("scope file budget exceeded")
        size=path.stat().st_size
        if size>limit or self.bytes+size>self.max_bytes:raise ValueError("scope byte budget exceeded")
        self.files+=1;self.bytes+=size
        return path.read_text(encoding="utf-8")

def _source_manifest(root):
    root=Path(root).resolve(strict=True)
    if not root.is_dir():raise ValueError("scope root must be a directory")
    paths=[]
    for path in sorted(root.glob("*.py")):
        if len(paths)>=MAX_SOURCE_FILES:raise ValueError("scope source file budget exceeded")
        if not path.is_symlink() and path.is_file():paths.append(path)
    return root,{path.name for path in paths}

def _import_info(path,known,budget,strict=True):
    try:text=budget.read(path)
    except (OSError,UnicodeDecodeError) as exc:raise ValueError("scope source unreadable") from exc
    try:tree=ast.parse(text,filename=str(path))
    except SyntaxError as exc:
        if strict:raise ValueError("scope source invalid") from exc
        return set(),set()
    local,external=set(),set()
    stdlib=getattr(sys,"stdlib_module_names",())
    names=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            for alias in node.names:names.add(alias.name.split(".")[0])
        elif isinstance(node,ast.ImportFrom) and node.level==0 and node.module:
            names.add(node.module.split(".")[0])
    for name in names:
        if name+".py" in known:local.add(name+".py")
        elif name not in stdlib:external.add(name)
    return local,external

def _local_imports(path,known,budget,strict=True):
    return _import_info(path,known,budget,strict)[0]

def _test_paths(root,max_test_files):
    paths=set(root.glob("test_*.py"))|set(root.glob("tests/test_*.py"))
    paths=sorted((p for p in paths if not p.is_symlink() and p.is_file()),key=lambda p:p.relative_to(root).as_posix())
    if len(paths)>max_test_files:raise ValueError("scope test file budget exceeded")
    return paths

def _missing_import(names):
    for name in sorted(names):
        try:spec=importlib.util.find_spec(name)
        except (ImportError,ValueError):spec=None
        if spec is None:return name
    return None
def discover_view(root,targets=None,max_modules=MAX_VIEW_MODULES):
    root,known=_source_manifest(root)
    known={name for name in known if not name.startswith("test_")}
    targets=tuple(sorted(set(targets if targets is not None else (p.path for p in PROBES))))
    if not targets:raise ValueError("scope requires probe targets")
    for target in targets:
        if "/" in target or "\\" in target or not target.endswith(".py") or target not in known:
            raise ValueError("scope target missing: "+str(target))
    budget=_ScopeBudget(MAX_SOURCE_FILES,MAX_SOURCE_BYTES)
    queue=deque(targets);seen=set()
    while queue:
        name=queue.popleft()
        if name in seen:continue
        if len(seen)>=max_modules:raise ValueError("scope view module budget exceeded")
        seen.add(name)
        for dep in sorted(_local_imports(root/name,known,budget)):
            if dep not in seen:queue.append(dep)
    return tuple(sorted(seen))

def discover_regression_modules(root,view=None,targets=None,max_modules=MAX_REGRESSION_MODULES,max_test_files=MAX_TEST_FILES):
    root,all_names=_source_manifest(root)
    view=set(discover_view(root,targets=targets) if view is None else view)
    if not view:raise ValueError("scope view is empty")
    paths=_test_paths(root,max_test_files)
    budget=_ScopeBudget(max_test_files,MAX_TEST_BYTES)
    selected=[]
    for path in paths:
        deps,external=_import_info(path,all_names,budget,strict=False)
        if deps and deps<=view and _missing_import(external) is None:
            selected.append(path.relative_to(root).as_posix())
            if len(selected)>max_modules:raise ValueError("scope regression module budget exceeded")
    if not selected:raise ValueError("no regression modules cover diagnostic view")
    return tuple(sorted(selected))

def discover_scope_details(root,targets=None):
    root,all_names=_source_manifest(root)
    source_names={name for name in all_names if not name.startswith("test_")}
    base=set(discover_view(root,targets=targets))
    paths=_test_paths(root,MAX_TEST_FILES)
    test_budget=_ScopeBudget(MAX_TEST_FILES,MAX_TEST_BYTES)
    source_budget=_ScopeBudget(MAX_SOURCE_FILES,MAX_SOURCE_BYTES)
    cache={}
    def info(name):
        if name not in cache:cache[name]=_import_info(root/name,source_names,source_budget)
        return cache[name]
    view=set(base);view_bytes=sum((root/name).stat().st_size for name in view)
    selected=[];skipped={}
    for path in paths:
        local,external=_import_info(path,all_names,test_budget,strict=False)
        if not (local & base):continue
        rel=path.relative_to(root).as_posix()
        bad_local=sorted(dep for dep in local if dep not in source_names)
        if bad_local:
            skipped[rel]="local test module import: "+bad_local[0];continue
        missing=_missing_import(external)
        if missing:
            skipped[rel]="missing external import: "+missing;continue
        added=set();queue=deque(sorted(local));reason=None
        while queue:
            name=queue.popleft()
            if name in view or name in added:continue
            if len(view)+len(added)+1>MAX_VIEW_MODULES:
                reason="view module budget exceeded";break
            try:deps,ext=info(name)
            except ValueError as exc:
                reason=str(exc);break
            missing=_missing_import(ext)
            if missing:
                reason="missing dependency import: "+missing;break
            added.add(name)
            for dep in sorted(deps):
                if dep not in view and dep not in added:queue.append(dep)
        if reason:
            skipped[rel]=reason;continue
        new_bytes=view_bytes+sum((root/name).stat().st_size for name in added)
        if new_bytes>MAX_SOURCE_BYTES:
            skipped[rel]="view byte budget exceeded";continue
        view|=added;view_bytes=new_bytes;selected.append(rel)
        if len(selected)>MAX_REGRESSION_MODULES:raise ValueError("scope regression module budget exceeded")
    if not selected:raise ValueError("no regression modules cover diagnostic view")
    return tuple(sorted(view)),tuple(sorted(selected)),dict(sorted(skipped.items()))

def discover_scope(root,targets=None):
    view,modules,_=discover_scope_details(root,targets=targets)
    return view,modules

def module_name(path):
    if not isinstance(path,str) or not path.endswith(".py"):raise ValueError("invalid regression module path")
    parts=path[:-3].split("/")
    if any(not part or part in (".","..") for part in parts):raise ValueError("invalid regression module path")
    return ".".join(parts)

def regression_exclusions(path):
    return tuple(REGRESSION_EXCLUSIONS.get(path,()))

VIEW,REGRESSION_MODULES,SCOPE_SKIPPED=discover_scope_details(ROOT)
