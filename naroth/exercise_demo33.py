"""Repeat the eight supplied loop-review fixtures as detached construction exercises."""
import itertools,json
from pathlib import Path
import behavior as b
import calculation_review as cr
import calculation_exercise as ce
from loop_review32 import TASKS,src


def inputs(bad,expr,params):
    source,reference=src(bad,params),src('return '+expr,params)
    parsed=cr.parse(reference,'f',literal_loops=True)
    arity=len(parsed[0])
    def suite(values):
        return {'function':'f','cases':[{'args':list(a),'expected':cr.evaluate(parsed,a)['value']} for a in itertools.product(values,repeat=arity)]}
    return source,suite([-3,0,1,2,4]),suite([-5,5]),reference,[[*range(-12,-5),3,*range(6,13)] for _ in range(arity)]


def main():
    rows=[]
    for name,bad,_,expr,params in TASKS:
        r=ce.exercise(*inputs(bad,expr,params),literal_loops=True,pair_limit=2048)
        rows.append({'task':name,'report':r})
        print(name,r['status'],r['proposal']['attempts'],r['proposal']['pair_attempts'],flush=True)
    Path('self-development-v33.json').write_text(json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':main()
