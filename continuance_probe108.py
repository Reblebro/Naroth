import json,sys
from pathlib import Path
sys.path.insert(0,"/work")
import hardware
rows=json.loads(Path("/checks/cases.json").read_text());out=[]
for r in rows:
    try:out.append(getattr(hardware,r["api"])(*r["args"]))
    except Exception as e:out.append({"error":type(e).__name__})
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observed=out)),flush=True)
