"""Targeted benchmark, including failures outside the current grammar."""
import json, time
from pathlib import Path
import arithmetic_lessons as lesson
import repair, repair_review as rr
PATTERNS=['a+b if a>=0 else a-b','a+b if a>=0 else b-a','a+b if a>=0 else a*b','a+b if a>=0 else b','a+b if a>=0 else -a','a+b if a>=0 else a','a+b if b>=0 else a-b','a+b if b>=0 else a*b','a+b if a>=0 else 0','a+b if a>=0 else 1','a+b if a>=0 else a-b+1','a+b if a>=0 else a-b+2','a+b if a>=0 else a-b+3']

def run():
    rows=[]
    source='def f(a,b):\n    return a-b\n'
    def spec(xs):return {'function':'f','cases':[{'args':[x,y],'expected':x+y} for x in xs for y in range(1,4)]}
    seed=spec(range(1,4)); held=spec(range(4,6)); learning=[list(range(-5,6))]*2; final=[list(range(-9,-5))+list(range(6,10)),list(range(-9,10))]
    for expr in PATTERNS:
        ref=f'def f(a,b):\n    return {expr}\n'
        t=time.perf_counter(); old=repair.propose(source,seed,held); old_review=rr.review(source,old['candidate'],ref,'f',final); old_seconds=time.perf_counter()-t
        t=time.perf_counter(); new=lesson.teach(source,ref,seed,learning,final); new_seconds=time.perf_counter()-t
        new_review=new['final_review']; replay=None
        if new_review and new_review['status']=='domain_matched':
            replay=lesson.teach(source,ref,new['learned_suite'],learning,final)
        rows.append(dict(expression=expr,old_review=old_review,new_report=new,old_seconds=old_seconds,new_seconds=new_seconds,reuse_rounds=len(replay['rounds']) if replay else None,reuse_final_status=replay['final_review']['status'] if replay and replay['final_review'] else None))
    old_pass=sum(r['old_review']['counts']['candidate_pass'] for r in rows)
    new_pass=sum(r['new_report']['final_review']['counts']['candidate_pass'] if r['new_report']['final_review'] else 0 for r in rows)
    summary=dict(tasks=len(rows),old_solved=sum(r['old_review']['status']=='domain_matched' for r in rows),new_solved=sum(bool(r['new_report']['final_review'] and r['new_report']['final_review']['status']=='domain_matched') for r in rows),old_pass=old_pass,new_pass=new_pass,total=sum(r['old_review']['counts']['total'] for r in rows),relative_passing_case_change_percent=100*(new_pass/old_pass-1),no_candidate=sum(r['new_report']['candidate'] is None for r in rows),reused_in_one_round=sum(r['reuse_rounds']==1 and r['reuse_final_status']=='domain_matched' for r in rows))
    return dict(scope='Targeted synthetic examples; same final domain, new method receives extra learning reference information, no-candidate tasks scored zero. Three harder patterns retained as failures. No general intelligence claim.',summary=summary,rows=rows)
if __name__=='__main__':
    r=run();Path('self-development-v23.json').write_text(json.dumps(r,indent=2));print(json.dumps(r['summary'],indent=2))
