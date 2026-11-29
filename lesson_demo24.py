"""Same 13 exercises, automatic memory reuse versus fresh v0.23 lessons."""
import json, tempfile, time, statistics
from pathlib import Path
import lesson_memory as m
import arithmetic_lessons as lesson
import topics
from lesson_demo23 import PATTERNS
SOURCE='def f(a,b):\n    return a-b\n'
SEED={'function':'f','cases':[{'args':[a,b],'expected':a+b} for a in range(1,4) for b in range(1,4)]}
LEARN=[list(range(-5,6))]*2
FINAL=[list(range(-9,-5))+list(range(6,10)),list(range(-9,10))]

def run():
    rows=[]
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/'memory.sqlite'
        for expr in PATTERNS:
            ref=f'def f(a,b):\n    return {expr}\n'
            cold=m.run(db,SOURCE,ref,SEED,LEARN,FINAL)
            if cold['proposal']:
                times={'v23_fresh':[],'v24_reuse':[]}
                for _ in range(5):
                    start=time.perf_counter();old=lesson.teach(SOURCE,ref,SEED,LEARN,FINAL);times['v23_fresh'].append(time.perf_counter()-start)
                    start=time.perf_counter();new=m.run(db,SOURCE,ref,SEED,LEARN,FINAL);times['v24_reuse'].append(time.perf_counter()-start)
                    assert old['final_review']['status']==new['report']['final_review']['status']=='domain_matched'
                rows.append(dict(expression=expr,successful=True,old_rounds=len(old['rounds']),new_rounds=len(new['report']['rounds']),memory_hit=new['memory_hit'],proposal_fingerprint=new['proposal']['fingerprint'],median_seconds={k:statistics.median(v) for k,v in times.items()}))
            else:
                rows.append(dict(expression=expr,successful=False,status=cold['report']['status'],memory_hit=cold['memory_hit']))
        success=[r for r in rows if r['successful']]
        old_time=sum(r['median_seconds']['v23_fresh'] for r in success);new_time=sum(r['median_seconds']['v24_reuse'] for r in success)
        topic=topics.show(db,m.TOPIC)
        return dict(scope='13 targeted exercises from v0.23, timing restricted to ten successful tasks. v0.23 fresh original seed vs v0.24 exact-exercise persisted memory with same original seed. No general intelligence claim. Both are review-only.',summary=dict(tasks=len(rows),solved=len(success),unsolved=len(rows)-len(success),old_rounds=sum(r['old_rounds'] for r in success),new_rounds=sum(r['new_rounds'] for r in success),old_seconds=old_time,new_seconds=new_time,throughput_change_percent=100*(old_time/new_time-1),automatic_memory_hits=sum(r['memory_hit'] for r in success),knowledge_records=len(topic['knowledge']),checkpoints=len(topic['checkpoints']),integrity=topics.verify(db)['ok']),rows=rows)
if __name__=='__main__':
    r=run();Path('self-development-v25.json').write_text(json.dumps(r,indent=2));print(json.dumps(r['summary'],indent=2))
