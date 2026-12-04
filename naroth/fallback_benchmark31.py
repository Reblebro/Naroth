"""Compare optional expression fallback with original pair-only repair on fixed prior audit tasks."""
import json,time
from pathlib import Path
from pair_demo30 import suite
import calculation_construct as cc
import calculation_review as cr

def run():
    audit=json.loads(Path('pair-audit-v30.json').read_text())['rows']
    rows=[]
    for i,old in enumerate(audit,1):
        src,ref=old['baseline'],old['reference']
        n=len(cr.parse(src,'f')[0]);fit=suite(ref,[-6,-3,0,1,4],n);held=suite(ref,[-8,-2,2,5,9],n)
        row=dict(task=i,baseline=src,reference=ref)
        for label,enabled in [('pairs',False),('fallback',True)]:
            t=time.perf_counter();r=cc.propose(src,fit,held,pair_limit=2048,expression_fallback=enabled);elapsed=time.perf_counter()-t
            review=cr.review(src,r['candidate'],ref,'f',[list(range(-10,11))]*n) if r['candidate'] else None
            row[label]=dict(report=r,review=review,elapsed_ms=elapsed*1000)
        rows.append(row)
    summary={label:dict(solved=sum(r[label]['report']['status']=='validated_proposal' and r[label]['review']['status']=='domain_matched' for r in rows),held_out_pass=sum(r[label]['report'].get('after_validation',{}).get('passed',0) for r in rows),held_out_total=sum(len(r[label]['report']['validation']['cases']) for r in rows),domain_pass=sum((r[label]['review'] or {}).get('counts',{}).get('candidate_pass',0) for r in rows),domain_total=sum(21**len(cr.parse(r['baseline'],'f')[0]) for r in rows),elapsed_ms=sum(r[label]['elapsed_ms'] for r in rows)) for label in ('pairs','fallback')}
    print(summary);Path('self-development-v31.json').write_text(json.dumps(dict(scope=__doc__,summary=summary,rows=rows),indent=2)+'\n')
if __name__=='__main__':run()
