"""Fixed, inspectable calculation practice. No project traversal or live edits.
Practice cases model everyday numerical problems. Independent Python oracles
are fixed developer-written functions, never constructed or user-supplied code.
"""
import argparse
import itertools
import json
import sys
from dataclasses import dataclass
import calculation_review as cr
import calculation_exercise as ce
import repair_review as rr

@dataclass(frozen=True)
class Task:
    name: str
    purpose: str
    baseline: str
    reference: str
    oracle: object
    fit: tuple
    held: tuple
    final: tuple

TASKS = (
    Task('weekly_inventory', 'Four deliveries, including one additional item per delivery index.',
         'def f(n):\n    total=0\n    for i in range(4):\n        total=total+n-i\n    return total\n',
         'def f(n):\n    return 4*n+6\n', lambda n: sum(n+i for i in range(4)),
         ((0,), (2,), (7,)), ((1,), (8,)), (tuple(range(9,41)),)),
    Task('storage_batches', 'Three batches, each holding twice the item size.',
         'def f(n):\n    total=0\n    for i in range(3):\n        total=total+n+2\n    return total\n',
         'def f(n):\n    return 6*n\n', lambda n: sum(2*n for _ in range(3)),
         ((0,), (3,), (9,)), ((1,), (5,)), (tuple(range(10,42)),)),
    Task('net_energy', 'Four periods of production minus consumption.',
         'def f(produced,used):\n    total=0\n    for i in range(4):\n        total=total+produced+used\n    return total\n',
         'def f(produced,used):\n    return 4*(produced-used)\n', lambda p,u: sum(p-u for _ in range(4)),
         ((0,1),(2,0),(4,3),(3,5)), ((1,1),(7,2)), ((0,2,5,8,11),(2,4,6,9,12))),
    Task('two_stage_packaging', 'Multiply by the pack size, then subtract a fixed number of samples.',
         'def f(packs,size):\n    items=packs+size\n    return items+2\n',
         'def f(packs,size):\n    return packs*size-2\n', lambda p,s: p*s-2,
         ((0,3),(1,4),(2,2),(3,5),(5,3)), ((2,6),(7,2)), ((4,6,8,10),(3,5,7,9))),
)

def suite(task, values):
    return {'function':'f','cases':[{'args':list(a),'expected':task.oracle(*a)} for a in values]}

def run(task, *, regroup=False):
    report=ce.exercise(task.baseline,suite(task,task.fit),suite(task,task.held),task.reference,
                       [list(a) for a in task.final],literal_loops=True,pair_limit=2048,regroup=regroup)
    # A separate, fixed oracle checks final values, not just the interpreted reference.
    args=list(itertools.product(*task.final))
    parsed=cr.parse(task.baseline,'f',literal_loops=True)
    candidate=report['proposal']['candidate']
    cp=cr.parse(candidate,'f',literal_loops=True) if candidate else None
    def passes(p):
        return sum(rr.matches(cr.evaluate(p,a),{'value':task.oracle(*a)}) for a in args) if p else 0
    counts=dict(total=len(args),before=passes(parsed),after=passes(cp))
    return dict(name=task.name,purpose=task.purpose,baseline=task.baseline,oracle_counts=counts,report=report)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['calculation-practice'])
    p.add_argument('--json',action='store_true')
    p.add_argument('--legacy',action='store_true',help='Use the v0.34 practice search mode')
    a=p.parse_args()
    rows=[run(task,regroup=not a.legacy) for task in TASKS]
    success=sum(r['report']['status']=='domain_matched' and r['oracle_counts']['after']==r['oracle_counts']['total'] for r in rows)
    result=dict(tasks=rows,solved=success,total=len(rows),scope='Fixed detached calculation exercises; no self-modification or deployment.')
    if a.json: print(json.dumps(result,indent=2))
    else:
        print('SETH | Detached calculation practice\n')
        for r in rows:
            counts=r['oracle_counts']; prop=r['report']['proposal']
            print(r['name'], '-', r['purpose'])
            print(prop.get('diff') or '(no correction generated)')
            print(f"Independent checks: {counts['before']}/{counts['total']} -> {counts['after']}/{counts['total']}")
            print('Status:',r['report']['status'],'\n')
        print(f'{success}/{len(rows)} exercises passed; live files unchanged.')
    return 0 if success==len(rows) else 1
if __name__=='__main__': sys.exit(main())
