"""Independent public baseline checks, not hidden tests or repair construction."""
import argparse,json
from pathlib import Path
import waypoints
p=argparse.ArgumentParser()
p.add_argument("--contract",type=Path,required=True)
p.add_argument("--expect",choices=("baseline-failure","repaired"),required=True)
a=p.parse_args()
s=json.loads(a.contract.read_text())
rows=s["public"]
seen=set()
out=[]
for r in rows:
    assert r["module"]=="waypoints" and r["api"]=="query_terms"
    k=json.dumps([r["module"],r["api"],r["args"]],sort_keys=True)
    assert k not in seen
    seen.add(k)
    result=waypoints.query_terms(*r["args"])
    out.append(result==r["expected"])
print("PUBLIC_ADJACENCY_DIAGNOSTIC "+json.dumps(dict(passed=sum(out),total=len(out),mask=out)),flush=True)
assert all(out[2:]),"unchanged controls"
assert (all(out) if a.expect=="repaired" else not all(out[:2])),"expected baseline discrepancy"
