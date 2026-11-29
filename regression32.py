"""Recheck the inherited 398-problem suite."""
import json
from pathlib import Path
import torch,adaptive,intelligence,reference_transfer as transfer,retrieval_benchmark as metric
import synthesis, synthesis_benchmark, compare17

torch.set_num_threads(2)
agent=adaptive.Adaptive(Path('seed/best.pt'),Path('seed/composition-best.pt'))
report={}
for group,rows in intelligence.groups(True).items():
    results=[agent.complete(p,48) if group=='plain' else transfer.resolve_pair(p,48) for p,e in rows]
    report[group]=dict(correct=sum(metric.score(r.get('completion'),e) for r,(_,e) in zip(results,rows)),total=len(rows))
for key,rows in [('synthesis_original',synthesis_benchmark.tasks()),('synthesis_extended',compare17.extended_tasks())]:
    rows=list(rows)
    report[key]=dict(total=len(rows),correct=sum(synthesis.synthesize(p,f,h)['status']=='validation_pass' for p,f,h in rows))
report['combined']=dict(correct=sum(r['correct'] for r in report.values()),total=sum(r['total'] for r in report.values()))
Path('regression-v32.json').write_text(json.dumps(report,indent=2)+'\n');print(report)
