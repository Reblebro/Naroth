"""Public observation harness. Optional bounded source-only trace, no locals.

The legacy hardware worker receives exactly the old receipt when no trace
configuration is supplied. Trace is worker-side diagnostic data, not a
protected evaluator verdict.
"""
import importlib,importlib.util,json,re,sys,tempfile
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
SCENARIO="waypoint-task-scenario-v1"
SCENARIO_CALLS={
    ("waypoints","index"):(0,1),("waypoints","search"):(0,1),("waypoints","revision"):(0,),
    ("waypoints","query_terms"):(),
    ("topics","create"):(0,),("topics","register"):(0,2),("topics","refresh"):(0,),
    ("topics","search"):(0,),("topics","note"):(0,),("topics","link_revision"):(0,),
    ("topics","checkpoint"):(0,),("topics","read_checkpoint"):(0,),("topics","show"):(0,),
    ("topics","stats"):(0,),("topics","verify"):(0,),
    ("task_memory","create"):(0,1),("task_memory","save"):(0,1),
    ("task_memory","show"):(0,1),("task_memory","list_tasks"):(0,),
}
def scenario_need(ok,msg):
    if not ok:raise ValueError("scenario "+msg)

def scenario_path(value):
    scenario_need(type(value) is str and 1<=len(value)<=128 and
        all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}",p) for p in value.split("/")),"relative path")
    return value

def scenario_ref(value,prior):
    scenario_need(type(value) is list and 1<=len(value)<=6 and type(value[0]) is int and 0<=value[0]<prior,"reference")
    scenario_need(all(type(k) is int and 0<=k<=100 or type(k) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",k) for k in value[1:]),"projection")

def scenario_value(v,prior,depth=0):
    scenario_need(depth<=4,"value depth")
    if type(v) is dict:
        scenario_need(set(v)=={"ref"},"value reference only")
        scenario_ref(v["ref"],prior)
    elif type(v) is list:
        scenario_need(len(v)<=16,"list bound")
        for x in v:scenario_value(x,prior,depth+1)
    elif type(v) is str:
        scenario_need(len(v)<=4096,"string bound")
    elif type(v) is int:
        scenario_need(abs(v)<=2**53,"integer bound")
    else:
        scenario_need(v is None or type(v) in (bool,float),"scalar")

def scenario_validate(row,available):
    scenario_need(type(row["args"]) is list and len(row["args"])==1,"argument envelope")
    doc=row["args"][0]
    scenario_need(type(doc) is dict and set(doc)=={"dirs","files","steps","result"},"schema")
    scenario_need(len(json.dumps(doc,ensure_ascii=True,allow_nan=False).encode())<=10000,"byte bound")
    dirs,files,steps,results=(doc[k] for k in ("dirs","files","steps","result"))
    scenario_need(type(dirs) is list and len(dirs)<=8 and len(set(dirs))==len(dirs),"directories")
    for p in dirs:scenario_path(p)
    scenario_need(type(files) is dict and len(files)<=8,"files")
    for p,body in files.items():
        scenario_path(p);scenario_need(type(body) is str and len(body.encode("utf-8"))<=4096,"fixture body")
        scenario_need(p not in dirs,"file/directory overlap")
    scenario_need(type(steps) is list and 1<=len(steps)<=12,"step count")
    primary=(row["module"],row["api"]);observed=False
    for i,step in enumerate(steps):
        scenario_need(type(step) is dict and set(step)=={"module","api","args"},"step schema")
        scenario_need(type(step["module"]) is str and type(step["api"]) is str,"call name")
        key=(step["module"],step["api"])
        scenario_need(key in SCENARIO_CALLS and key[0]+".py" in available,"call scope")
        observed=observed or key==primary
        args=step["args"];positions=SCENARIO_CALLS[key]
        scenario_need(type(args) is list and len(args)<=8 and all(p<len(args) for p in positions),"call arguments")
        for j,v in enumerate(args):
            if j in positions:
                scenario_need(type(v) is dict and set(v)=={"path"},"path argument")
                scenario_path(v["path"])
            else:scenario_value(v,i)
    scenario_need(observed,"missing primary call")
    scenario_need(type(results) is list and 1<=len(results)<=8,"result count")
    for v in results:scenario_ref(v,len(steps))
    return doc

class ScenarioMissing(Exception):
    pass

def scenario_execute(row,trace_hook=None):
    doc=scenario_validate(row,{p.name for p in Path("/work").glob("*.py")})
    with tempfile.TemporaryDirectory(prefix="naroth-public-") as tmp:
        root=Path(tmp);values=[]
        for p in doc["dirs"]:(root/p).mkdir(parents=True,exist_ok=True)
        for p,body in doc["files"].items():
            dest=root/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(body,encoding="utf-8")
        def project(ref):
            value=values[ref[0]]
            for key in ref[1:]:
                try:
                    if type(value) is dict and type(key) is str:value=value[key]
                    elif type(value) is list and type(key) is int:value=value[key]
                    else:raise ScenarioMissing()
                except (KeyError,IndexError):raise ScenarioMissing()
            return value
        def resolve(v):
            if type(v) is dict:return project(v["ref"])
            if type(v) is list:return [resolve(x) for x in v]
            return v
        for i,step in enumerate(doc["steps"]):
            key=(step["module"],step["api"]);positions=SCENARIO_CALLS[key]
            try:args=[str(root/v["path"]) if j in positions else resolve(v) for j,v in enumerate(step["args"])]
            except ScenarioMissing:return {"scenario_error":"missing-reference","step":i}
            target=importlib.import_module(key[0])
            focus=trace_hook is not None and key==(row["module"],row["api"])
            if focus:sys.settrace(trace_hook)
            try:result=getattr(target,key[1])(*args)
            except Exception as exc:result={"error":type(exc).__name__}
            finally:
                if focus:
                    if sys.gettrace() is not trace_hook:trace_hook(None,"invalidated",None)
                    sys.settrace(None)
            # Materialize JSON only; no object handles, arbitrary attribute
            # access, or callable results may pass between scenario steps.
            try:
                raw=json.dumps(result,ensure_ascii=True,allow_nan=False,separators=(",",":"))
                if len(raw.encode())>16384:return {"scenario_error":"step-result-bound","step":i}
                values.append(json.loads(raw))
            except (ValueError,TypeError):return {"scenario_error":"non-json-result","step":i}
        try:result=[project(ref) for ref in doc["result"]]
        except ScenarioMissing:return {"scenario_error":"missing-result"}
        if len(json.dumps(result,ensure_ascii=True,separators=(",",":")).encode())>4096:
            return {"scenario_error":"result-bound"}
        return result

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
    if r.get("profile")==SCENARIO:
        return scenario_execute(r)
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
        if event=="invalidated":
            data["truncated"]=True;return None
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
    if r.get("profile")==SCENARIO:
        try:return scenario_execute(r,trace),data
        finally:sys.settrace(None)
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
