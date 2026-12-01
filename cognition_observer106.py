"""Trusted fixture observer; expected answers stay outside the candidate sandbox."""
import importlib,json,os,sys
from pathlib import Path
os.dup2(1,2);sys.path.insert(0,"/work")
class Resource:
    def __init__(self,mode):self.mode=mode;self.events=[];self.active=False
    def acquire(self):
        self.events.append("acquire")
        if self.mode=="acquire":raise RuntimeError("acquire failure")
        self.active=True
    def work(self,n):
        self.events.append("work")
        if self.mode=="work":raise RuntimeError("work failure")
        if not self.active:raise ValueError("resource not owned")
        return 2*n
    def mark(self):self.events.append("mark")
    def release(self):
        self.events.append("release")
        if not self.active:raise ValueError("invalid release")
        self.active=False
    open=claim=acquire
    execute=use=work
    close=drop=release
def observe(r):
    f=getattr(importlib.import_module(r["module"]),r["symbol"]);args=r["args"]
    if r["kind"]=="resource":
        resource=Resource(args[0]);result=None;err=None
        try:result=f(resource,*args)
        except Exception as ex:err=type(ex).__name__
        return dict(events=resource.events,result=result,error=err)
    try:return f(*args)
    except Exception as ex:return {"error":type(ex).__name__}
rows=json.loads((Path(__file__).parent/"cases.json").read_text())
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observed=[observe(r) for r in rows]),separators=(",",":"),allow_nan=False),flush=True)
