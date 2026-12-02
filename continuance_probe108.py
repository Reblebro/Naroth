"""Public observation harness. Optional bounded source-only trace, no locals.

The legacy hardware worker receives exactly the old receipt when no trace
configuration is supplied. Trace is worker-side diagnostic data, not a
protected evaluator verdict.
"""
import importlib,importlib.util,json,re,sys
from pathlib import Path
sys.path.insert(0,"/work")
rows=json.loads(Path("/checks/cases.json").read_text());out=[];traces=[]
cfg=Path("/checks/trace.json")
paths=json.loads(cfg.read_text())["paths"] if cfg.is_file() else []
if paths and (type(paths) is not list or len(paths)>8 or len(set(paths))!=len(paths) or paths!=sorted(paths)
              or any(not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*\.py",x) or not (Path("/work")/x).is_file() for x in paths)):
    raise ValueError("trace scope")
index={"/work/"+p:i for i,p in enumerate(paths)}
remaining={"functions":64,"edges":64,"lines":160,"errors":16}
caps={"functions":24,"edges":24,"lines":80,"errors":6}
def run_case(r):
    module=r.get("module","hardware");api=r["api"]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",module) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",api):
        raise ValueError("invalid public callable")
    if not (Path("/work")/(module+".py")).is_file():
        raise ValueError("module outside copied scope")
    if r.get("profile")=="waypoint-nonutf8-path":
        if (module,api,r["args"])!=("waypoints","index_in_transaction",[]):
            raise ValueError("invalid public fixture")
        spec=importlib.util.spec_from_file_location("public_index_probe","/checks/public_index_probe.py")
        witness=importlib.util.module_from_spec(spec);spec.loader.exec_module(witness)
        diagnostic=witness.observe()
        return dict(control_passed=diagnostic["control_passed"],scan_completed=diagnostic["observed"]["scan_completed"],fresh_visible=diagnostic["observed"]["fresh_visible"])
    if "profile" in r:
        raise ValueError("unknown public fixture")
    target=importlib.import_module(module)
    try:return getattr(target,api)(*r["args"])
    except Exception as e:return {"error":type(e).__name__}

def traced_case(r):
    data={k:[] for k in caps};seen={k:set() for k in caps};data["truncated"]=False
    def add(k,v):
        key=tuple(v)
        if key in seen[k]:
            return
        if len(data[k])>=caps[k] or remaining[k]<=0:
            data["truncated"]=True;return
        seen[k].add(key);data[k].append(v);remaining[k]-=1
    def trace(frame,event,arg):
        i=index.get(frame.f_code.co_filename)
        if i is None:
            return None
        first=frame.f_code.co_firstlineno
        if event=="call":
            add("functions",[i,first])
            caller=frame.f_back
            j=index.get(caller.f_code.co_filename) if caller else None
            if j is not None:
                add("edges",[j,caller.f_code.co_firstlineno,i,first])
        elif event=="line":
            add("lines",[i,first,frame.f_lineno])
        elif event=="exception":
            # Exception class only; never message, arguments or frame locals.
            name=arg[0].__name__
            if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,63}",name):
                add("errors",[i,first,frame.f_lineno,name])
        return trace
    sys.settrace(trace)
    try:
        result=run_case(r)
        if sys.gettrace() is not trace:
            data["truncated"]=True
        return result,data
    finally:sys.settrace(None)

for r in rows:
    if paths:
        value,trace=traced_case(r);out.append(value);traces.append(trace)
    else:
        out.append(run_case(r))
receipt=dict(suite="regression",tests=2,passed=True,observed=out)
if paths:
    receipt["trace"]=dict(format="naroth-public-trace-v1",paths=paths,cases=traces)
    # Forge captures a bounded stdout prefix. Prefer actual observations over
    # optional trace detail rather than emitting a truncated JSON receipt.
    if len(json.dumps(receipt,separators=(",",":")).encode())>15000:
        receipt["trace"]["cases"]=[dict(functions=[],edges=[],lines=[],errors=[],truncated=True) for _ in rows]
print("SETH_CHECKS "+json.dumps(receipt,separators=(",",":")),flush=True)
