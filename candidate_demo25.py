"""Paired repeat-task benchmark; old release's memory module loaded explicitly."""
import importlib.util,json,statistics,tempfile,time
from pathlib import Path
from unittest.mock import patch
import lesson_memory as new
import arithmetic_lessons as lessons
from lesson_demo24 import SOURCE,SEED,LEARN,FINAL,PATTERNS
import topics

def run(previous):
    spec=importlib.util.spec_from_file_location('previous_memory',previous)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        a,b=Path(tmp)/'old.sqlite',Path(tmp)/'new.sqlite'
        for expr in PATTERNS:
            ref=f'def f(a,b):\n    return {expr}\n'
            args=(SOURCE,ref,SEED,LEARN,FINAL)
            x=old.run(a,*args);y=new.run(b,*args)
            assert bool(x['proposal'])==bool(y['proposal'])
            if not x['proposal']:
                rows.append(dict(expression=expr,solved=False,old_status=x['report']['status'],new_status=y['report']['status']));continue
            t=[[],[]];count=[]
            for engine,db in ((old,a),(new,b)):
                with patch.object(lessons,'fit_candidate',wraps=lessons.fit_candidate) as fit:
                    engine.run(db,*args)
                count.append(fit.call_count)
            for i in range(9):
                for j in ([0,1] if i%2==0 else [1,0]):
                    start=time.perf_counter()
                    result=(old.run(a,*args) if j==0 else new.run(b,*args))
                    t[j].append(time.perf_counter()-start)
                    assert result['proposal'] and result['report']['final_review']['counts']['candidate_pass']==152
            rows.append(dict(expression=expr,solved=True,old_fit_calls=count[0],new_fit_calls=count[1],old_median_seconds=statistics.median(t[0]),new_median_seconds=statistics.median(t[1]),final_checks=152))
        solved=[r for r in rows if r['solved']];old_t=sum(r['old_median_seconds'] for r in solved);new_t=sum(r['new_median_seconds'] for r in solved)
        return dict(scope='Identical 13 exercises; warm timing on ten successful tasks, nine paired repetitions, alternating order, includes database/verification, no instrumentation during timing. v0.24 exact lesson replay compared to v0.25 exact candidate replay; no final verdict cached.',summary=dict(tasks=len(rows),solved=len(solved),old_fit_calls=sum(r['old_fit_calls'] for r in solved),new_fit_calls=sum(r['new_fit_calls'] for r in solved),old_seconds=old_t,new_seconds=new_t,throughput_change_percent=100*(old_t/new_t-1),runtime_reduction_percent=100*(1-new_t/old_t),final_checks=sum(r['final_checks'] for r in solved),integrity=topics.verify(b)['ok']),rows=rows)
if __name__=='__main__':
    import sys
    report=run(sys.argv[1]);Path('self-development-v25.json').write_text(json.dumps(report,indent=2));print(json.dumps(report['summary'],indent=2))
