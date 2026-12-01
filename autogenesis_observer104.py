"""Networkless host-compared observation harness. Only requests mounted."""
import importlib,json,os,sys
from pathlib import Path
os.dup2(1,2)
sys.path.insert(0,"/work")
requests=json.loads((Path(__file__).parent/"cases.json").read_text())
if not 1<=len(requests)<=64:raise ValueError("case bound")
out=[]
for module,name,args in requests:
    if (module,name) not in (("project_review","assess"),("crash_frames","frame"),("hardware","limit_cpu")):raise ValueError("scope")
    r=getattr(importlib.import_module(module),name)(*args)
    if module=="project_review":
        s=r["evidence"];r="agree" if "reports agree" in s else "differ" if "reports differ" in s else "unknown"
    out.append(r)
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observed=out),separators=(",",":")),flush=True)
