"""Construction benchmark. Candidate selection receives examples only, not correction or oracle source."""
import itertools,json,time
from pathlib import Path
import calculation_review as cr
import calculation_construct as cc
import calculation_demo28 as fixture
import repair
import behavior

def suite(reference,axes):
    p=cr.parse(reference,'f')
    return {'function':'f','cases':[{'args':list(a),'expected':cr.evaluate(p,a)['value']} for a in itertools.product(*axes)]}

def main():
    rows=[]
    for i,(bad,_good,oracle,arity) in enumerate(fixture.TASKS):
        src=fixture.source(bad,arity); ref=fixture.source('return '+oracle,arity)
        fit=suite(ref,[[-3,-1,0,2,4]]*arity); held=suite(ref,[[-5,-2,1,3,5]]*arity)
        try: repair.propose(src,fit,held); old='supported'
        except behavior.Unsupported: old='unsupported'
        start=time.perf_counter(); r=cc.propose(src,fit,held); elapsed=time.perf_counter()-start
        audit=cr.review(src,r['candidate'],ref,'f',[list(range(-5,6))]*arity) if r['candidate'] else None
        rows.append(dict(task=i+1,previous=old,elapsed_ms=elapsed*1000,report=r,audit=audit))
        print(i+1,r['status'],r['attempts'],audit['status'] if audit else None,flush=True)
    totals=dict(tasks=len(rows),previous_supported=sum(r['previous']=='supported' for r in rows),validated=sum(r['report']['status']=='validated_proposal' for r in rows),audit_matched=sum(r['audit'] is not None and r['audit']['status']=='domain_matched' for r in rows),audit_cases=sum(r['audit']['counts']['total'] for r in rows if r['audit']),audit_pass=sum(r['audit']['counts']['candidate_pass'] for r in rows if r['audit']),attempts=sum(r['report']['attempts'] for r in rows))
    Path('self-development-v29.json').write_text(json.dumps(dict(scope=__doc__,summary=totals,rows=rows),indent=2)+'\n');print(totals)
if __name__=='__main__':main()
