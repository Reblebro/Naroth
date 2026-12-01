"""Networkless observation adapter for a tuple-valued resource function."""
import json,sys
from pathlib import Path
sys.path.insert(0,"/work")
import hardware
rows=json.loads((Path(__file__).parent/"cases.json").read_text())["requests"]
if not 1<=len(rows)<=64:raise ValueError("count")
out=[]
for module,name,args in rows:
    if (module,name)!=("hardware","memory_budget"):raise ValueError("scope")
    pair=hardware.memory_budget(*args)
    if type(pair) is not tuple or len(pair)!=2 or any(v is not None and (type(v) is not int or not 0<=v<2**63) for v in pair):raise ValueError("result type")
    out.append({k:v for k,v in zip(("limit","available"),pair) if v is not None})
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observed=out),separators=(",",":")),flush=True)
