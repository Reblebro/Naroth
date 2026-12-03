"""Fixed follow-up exercises for manual review. No network, personal files or code writes."""
import argparse
import json
import math
import time
import sys
from calculation_practice import Task, run
import first_session as fs
import flow_brief

TASKS = (
    Task('three_day_balance','Three days of net deliveries.',
         'def f(a,b):\n    total=0\n    for i in range(3):\n        total=total+a+b\n    return total\n',
         'def f(a,b):\n    return 3*(a-b)\n',lambda a,b:3*(a-b),
         ((0,1),(2,0),(4,3),(3,5)),((1,1),(7,2)),((-4,-1,2,5,8),(-3,2,4,6))),
    Task('carton_reserve','Pack multiplication with a reserve of three.',
         'def f(a,b):\n    x=a+b\n    return x+3\n',
         'def f(a,b):\n    return a*b-3\n',lambda a,b:a*b-3,
         ((0,3),(1,4),(2,2),(3,5),(5,3)),((2,6),(7,2)),((4,6,8,10),(3,5,7,9))),
    Task('absolute_balance','Return the magnitude of the balance.',
         'def f(a,b):\n    x=a-b\n    if x<0:\n        x=x-1\n    return x\n',
         'def f(a,b):\n    return a-b if a>=b else b-a\n',lambda a,b:abs(a-b),
         ((0,2),(3,0),(2,2),(1,4)),((0,5),(7,2)),((-4,-1,2,5,8),(-3,1,3,6))),
    Task('indexed_delivery','Sum five successive delivery sizes.',
         'def f(n):\n    total=0\n    for i in range(5):\n        total=total+n-i\n    return total\n',
         'def f(n):\n    return 5*n+10\n',lambda n:sum(n+i for i in range(5)),
         ((0,),(2,),(7,)),((1,),(8,)),(tuple(range(-12,0))+tuple(range(9,21)),)),
    Task('weighted_stock','Compute the difference of two weighted counts.',
         'def f(a,b):\n    x=a+a\n    y=b+b\n    return x+y\n',
         'def f(a,b):\n    return 3*a-2*b\n',lambda a,b:3*a-2*b,
         ((0,1),(1,0),(2,3),(3,2),(4,4)),((1,5),(7,2)),((-4,-1,5,8),(-3,2,4,6))),
    Task('squared_distance','Square the difference of two coordinates.',
         'def f(a,b):\n    x=a+b\n    return x+1\n',
         'def f(a,b):\n    return (a-b)*(a-b)\n',lambda a,b:(a-b)**2,
         ((0,1),(1,0),(2,3),(3,2),(4,4)),((1,5),(7,2)),((-4,-1,5,8),(-3,2,4,6))),
)
FLOW = (
 ('shipping', '''def cost(base, rebate, eligible):
    if eligible:
        x=base-rebate
    else:
        x=base
    return x

def shipping(rate, fee, eligible, rebate, ignored):
    unused=ignored+fee
    return cost(rate, rebate, eligible)+fee
''', ['rate','fee','rebate'], ['eligible']),
 ('balance', '''def choose(a,b,flag):
    return a if flag else b

def balance(debit,credit,flag,scale):
    return choose(credit,debit,flag)*scale
''', ['debit','credit','scale'], ['flag']),
)

def collect(root=fs.ROOT,state=None):
    start=time.monotonic()
    baseline=fs.collect(root, state if state is not None else fs.native.HOME)
    rows=[]
    for task in TASKS:
        t=time.monotonic()
        try:
            row=run(task,regroup=True); report=row['report']; counts=row['oracle_counts']
            rows.append(dict(name=task.name,purpose=task.purpose,baseline=task.baseline,
                             passed=report['status']=='domain_matched' and counts['after']==counts['total'],
                             counts=counts,status=report['status'],candidate=report['proposal'].get('candidate'),
                             diff=report['proposal'].get('diff'),seconds=round(time.monotonic()-t,6)))
        except Exception as exc:
            rows.append(dict(name=task.name,passed=False,error=type(exc).__name__,
                             counts=dict(total=math.prod(map(len,task.final)),before=None,after=0)))
    flows=[]
    for entry, source, values, controls in FLOW:
        try:
            brief=flow_brief.brief(source,entry)
            flows.append(dict(name=entry,passed=set(brief['value_inputs'])==set(values) and set(brief['control_inputs'])==set(controls),brief=brief))
        except Exception as exc:flows.append(dict(name=entry,passed=False,error=type(exc).__name__))
    checks=dict(repairs_passed=sum(x['passed'] for x in rows),repairs_total=len(rows),
                final_checks_passed=sum(x['counts']['after'] for x in rows),final_checks_total=sum(x['counts']['total'] for x in rows),
                flow_passed=sum(x['passed'] for x in flows),flow_total=len(flows))
    ok=baseline['status']=='pass' and checks['repairs_passed']==checks['repairs_total'] and checks['flow_passed']==checks['flow_total']
    return dict(format='seth-second-session-v1',release='0.49',status='pass' if ok else 'needs_review',
                scope='Fixed follow-up practice; examples are public and targeted, not a broad intelligence test. No personal-file scan, network, or source edits.',
                baseline=baseline,repairs=rows,comprehension=flows,checks=checks,seconds=round(time.monotonic()-start,6))

def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    report=collect(); print(json.dumps(report,indent=2,allow_nan=False));return 0 if report['status']=='pass' else 1
if __name__=='__main__':sys.exit(main())
