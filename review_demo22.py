"""Synthetic finite-domain review benchmark; all reference expressions are authored separately."""
import json,time,statistics
from pathlib import Path
import repair, repair_review as rr, repair_demo21 as old
ROOT=Path(__file__).parent

def run():
    rows=[]
    for (source,prompt,fit,held),(_,good,arity) in zip(old.cases(),old.FAMILIES):
        p=repair.propose(source,fit,held)
        assert p['status']=='validated_proposal'
        r=rr.review(source,p['candidate'],prompt+good+'\n',fit['function'],[list(range(-7,8))]*arity)
        rows.append(dict(function=fit['function'],old_validation_cases=len(held['cases']),old_status=p['status'],review=r))
    hidden=[]
    # Construct biased positive-only examples; hidden behavior differs on negative inputs.
    for k in range(1,9):
        body='def f(a,b):\n    return a-b\n'
        ref=f'def f(a,b):\n    return a+b if a>=0 else a-b+{k}\n'
        def spec(seq):return {'function':'f','cases':[{'args':[a,b],'expected':a+b} for a in seq for b in range(1,4)]}
        p=repair.propose(body,spec(range(1,4)),spec(range(4,7)))
        assert p['status']=='validated_proposal'
        r=rr.review(body,p['candidate'],ref,'f',[list(range(-7,8)),list(range(-7,8))])
        hidden.append(dict(old_status=p['status'],old_held_pass=p['after_validation']['passed'],review=r))
    count=sum(x['review']['counts']['total'] for x in rows); prior=sum(x['old_validation_cases'] for x in rows)
    result=dict(scope='Synthetic targeted tasks, reference correctness assumed. Old held-out cases and finite-domain tuples are different input sets; count measures validation breadth, not general intelligence.',summary=dict(tasks=len(rows),old_heldout_cases=prior,finite_domain_cases=count,domain_matched=sum(x['review']['status']=='domain_matched' for x in rows),domain_pass=sum(x['review']['counts']['candidate_pass'] for x in rows),domain_regressions=sum(x['review']['counts']['regressions'] for x in rows),coverage_count_increase_percent=100*(count/prior-1),biased_tasks=len(hidden),old_detected=sum(x['old_status']!='validated_proposal' for x in hidden),new_detected=sum(x['review']['status']=='domain_mismatch' for x in hidden)),rows=rows,biased_examples=hidden)
    return result
if __name__=='__main__':
    result=run();(ROOT/'self-development-v22.json').write_text(json.dumps(result,indent=2));print(json.dumps(result['summary'],indent=2))
