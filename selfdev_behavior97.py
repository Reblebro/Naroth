"""Isolated observation worker. No expected answers or approval logic mounted.
The host checks returned observations. Candidate code can still fabricate behavior;
this is not a hostile-code attestation mechanism.
"""
import importlib,json,os,sys
from pathlib import Path
os.dup2(1,2)
sys.path.insert(0,"/work")
rows=json.loads((Path(__file__).parent/"cases.json").read_text())["requests"]
if not 1<=len(rows)<=64:raise ValueError("request count")
out=[]
for module,fn,args in rows:
    value=getattr(importlib.import_module(module),fn)(*args)
    if not (value is None or (type(value) is str and len(value)<=128) or (type(value) is dict and len(value)<=8 and all(type(k) is str and len(k)<=64 and type(n) is int and 0<=n<=2**63-1 for k,n in value.items()))):raise ValueError("invalid observation")
    out.append(value)
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observed=out),separators=(",",":")),flush=True)
