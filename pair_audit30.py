"""Post-development audit with separate arithmetic patterns; no search tuning from these results."""
import json
from pathlib import Path
from pair_demo30 import source,suite
import calculation_construct as cc
import calculation_review as cr
TASKS=[
 ('if a<0:\n    return a*3\nreturn a+2','a+3 if a<0 else a*2',1),
 ('x=a+2\ny=b*3\nreturn x-y','a-2-(b+3)',2),
 ('if a<b:\n    return a*b\nreturn a+b','a-b if a<b else a*b',2),
 ('x=a*b\ny=a+b\nreturn x+y','(a+b)*(a-b)',2),
 ('x=a+2\ny=b-3\nreturn x+y','a*2*b+3',2),
 ('x=a+2\ny=b+3\nreturn x+y','a*2-b*3',2),
]
rows=[]
for bad,oracle,n in TASKS:
    src=source(bad,n);ref=source('return '+oracle,n)
    r=cc.propose(src,suite(ref,[-6,-3,0,1,4],n),suite(ref,[-8,-2,2,5,9],n),pair_limit=2048)
    audit=cr.review(src,r['candidate'],ref,'f',[list(range(-10,11))]*n) if r['candidate'] else None
    rows.append(dict(baseline=src,reference=ref,report=r,audit=audit))
    print(r['status'],audit['status'] if audit else None)
summary=dict(tasks=len(rows),solved=sum(r['report']['status']=='validated_proposal' and r['audit']['status']=='domain_matched' for r in rows))
Path('pair-audit-v30.json').write_text(json.dumps(dict(scope=__doc__,summary=summary,rows=rows),indent=2)+'\n');print(summary)
