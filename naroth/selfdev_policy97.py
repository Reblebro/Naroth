"""Owner-controlled evidence probes and diagnostic source policy.
These are regression specifications, not injected faults or prewritten patches.
"""
from dataclasses import dataclass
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
VIEW=("project_logs.py","build_report.py","report_bridge.py","crash_frames.py","hardware.py")
REGRESSION_MODULES=("test_project_logs44.py","test_build_report49.py","test_hardware_refactor.py")
