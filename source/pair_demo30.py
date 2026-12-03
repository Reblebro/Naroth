"""Fixed bounded two-site arithmetic repair benchmark; oracle not passed to constructor."""
import itertools,json,time,sys
from pathlib import Path
import calculation_construct as cc
import calculation_review as cr

TASKS = [
 ('if a<0:\n    return a+2\nreturn a-3', 'a*2 if a<0 else a+3',1),
 ('if a<0:\n    return a-2\nreturn a+3', 'a+2 if a<0 else a*3',1),
 ('if a>0:\n    return a+3\nreturn a-2', 'a*3 if a>0 else a+2',1),
 ('if a<0:\n    return a+b\nreturn a-b', 'a*b if a<0 else a+b',2),
 ('if b<0:\n    return a-b\nreturn a+b', 'a*b if b<0 else a-b',2),
 ('if a<b:\n    return a+b\nreturn a-b', 'a*b if a<b else b-a',2),
 ('x=a-b\ny=a+b\nreturn x*y','(a+b)*(a*b)',2),
 ('x=a+2\ny=b-3\nreturn x+y','a*2+b+3',2),
 ('x=a+2\ny=b-3\nreturn x*y','a*2*(b+3)',2),
 ('x=a+b\ny=a-b\nreturn x+y','(a*b)*(a-b)',2), # previous audit miss
 ('x=a*2\ny=b+1\nreturn x-y','a*3-(b-1)',2),
 ('if a==0:\n    return b+1\nreturn a-b','b-1 if a==0 else a*b',2),
]
def source(body,n):
    return 'def f('+','.join('ab'[:n])+'):\n'+''.join('    '+line+'\n' for line in body.splitlines())
def suite(ref,axis,n):
    parsed=cr.parse(ref,'f')
    return {'function':'f','cases':[{'args':list(a),'expected':cr.evaluate(parsed,a)['value']} for a in itertools.product(axis,repeat=n)]}
def run():
    rows=[]
    for i,(bad,oracle,n) in enumerate(TASKS,1):
        src=source(bad,n);ref=source('return '+oracle,n)
        fit=suite(ref,[-4,-1,0,2,5],n);held=suite(ref,[-9,-2,1,3,8],n)
        row=dict(task=i,baseline=src,reference=ref)
        for key,limit in [('single',0),('paired',cc.MAX_PAIR_ATTEMPTS)]:
            start=time.perf_counter();r=cc.propose(src,fit,held,pair_limit=limit);elapsed=time.perf_counter()-start
            audit=cr.review(src,r['candidate'],ref,'f',[list(range(-9,10))]*n) if r['candidate'] else None
            row[key]=dict(report=r,audit=audit,elapsed_ms=elapsed*1000)
        rows.append(row);print(i,[(key,row[key]['report']['status'],row[key]['report']['pair_attempts'],row[key]['audit']['status'] if row[key]['audit'] else None) for key in ('single','paired')],flush=True)
    summary={key:dict(solved=sum(r[key]['report']['status']=='validated_proposal' and r[key]['audit']['status']=='domain_matched' for r in rows),held_out_pass=sum(r[key]['report'].get('after_validation',{}).get('passed',0) for r in rows),held_out_total=sum(len(r[key]['report']['validation']['cases']) for r in rows),wall_ms=sum(r[key]['elapsed_ms'] for r in rows)) for key in ('single','paired')}
    Path('self-development-v30.json').write_text(json.dumps(dict(scope=__doc__,summary=summary,rows=rows),indent=2)+'\n');print(summary)
if __name__=='__main__':run()
