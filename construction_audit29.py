"""Additional fixed post-construction checks; no search tuning based on these results."""
import json
from pathlib import Path
import calculation_construct as cc
import calculation_review as cr
from calculation_demo28 import source
from construction_demo29 import suite
TASKS = [
 ('x=a>0\ny=b>0\nreturn x or y','a>0 and b>0',2),
 ('x=a*4\nreturn x+1','a*3+1',1),
 ('x=a+b\nreturn b','a+b',2),
 ('if a==0:\n    return 0\nreturn a+1','a if a==0 else a-1',1),
 ('if a<0:\n    return a+2\nreturn a-2','a-2 if a<0 else a+2',1),
 ('x=a+b\ny=a-b\nreturn x+y','(a*b)*(a-b)',2),
]
rows=[]
for bad,oracle,n in TASKS:
    s=source(bad,n);ref=source('return '+oracle,n)
    r=cc.propose(s,suite(ref,[[-4,-1,0,2,5]]*n),suite(ref,[[-9,-2,1,3,8]]*n))
    a=cr.review(s,r['candidate'],ref,'f',[list(range(-9,10))]*n) if r['candidate'] else None
    rows.append(dict(baseline=s,reference=ref,report=r,audit=a))
    print(r['status'],a['status'] if a else None)
summary=dict(tasks=len(rows),validated=sum(r['report']['status']=='validated_proposal' for r in rows),domain_matched=sum(r['audit'] is not None and r['audit']['status']=='domain_matched' for r in rows))
Path('construction-audit-v29.json').write_text(json.dumps(dict(scope=__doc__,summary=summary,rows=rows),indent=2)+'\n');print(summary)
