"""Fixed targeted comparison of supplied calculation corrections; not candidate construction."""
import json
import sys
from pathlib import Path
if len(sys.argv)>1:
    sys.path.insert(0,sys.argv[1])
import calculation_review as c
import behavior as b

TASKS=[
    ('accumulation', 's=0\nfor i in range(4):\n    s=s+x-i\nreturn s', 's=0\nfor i in range(4):\n    s=s+x+i\nreturn s','4*x+6','x'),
    ('repeated doubling','for i in range(5):\n    x=x+2\nreturn x','for i in range(5):\n    x=x*2\nreturn x','32*x','x'),
    ('descending offset','for i in range(4,-3,-2):\n    x=x-i\nreturn x','for i in range(4,-3,-2):\n    x=x+i\nreturn x','x+4','x'),
    ('conditional recurrence','for i in range(3):\n    if x<0:\n        x=x-1\n    else:\n        x=x+1\nreturn x','for i in range(3):\n    if x<0:\n        x=x-2\n    else:\n        x=x+2\nreturn x','x-6 if x<0 else x+6','x'),
    ('early return','for i in range(4):\n    if i==x:\n        return i-1\nreturn 0','for i in range(4):\n    if i==x:\n        return i+1\nreturn 0','x+1 if 0<=x<4 else 0','x'),
    ('weighted sum','s=0\nfor i in range(4):\n    s=s+x-i*y\nreturn s','s=0\nfor i in range(4):\n    s=s+x+i*y\nreturn s','4*x+6*y','x,y'),
    ('sequential recurrence','for i in range(3):\n    x=x+y\nfor j in range(2):\n    x=x+2\nreturn x','for i in range(3):\n    x=x+y\nfor j in range(2):\n    x=x*2\nreturn x','4*(x+3*y)','x,y'),
    ('alternating contribution','s=0\nfor i in range(6):\n    if i%2==0:\n        s=s+x\n    else:\n        s=s+y\nreturn s','s=0\nfor i in range(6):\n    if i%2==0:\n        s=s+x\n    else:\n        s=s-y\nreturn s','3*(x-y)','x,y'),
]

def src(body,params):
    return f'def f({params}):\n'+'\n'.join('    '+line for line in body.splitlines())+'\n'

def main():
    rows=[]
    legacy=len(sys.argv)>1
    for name,bad,good,expr,params in TASKS:
        triple=[src(s,params) for s in (bad,good,'return '+expr)]
        axes=[list(range(-10,11)) for _ in params.split(',')]
        row=dict(task=name,baseline=triple[0],candidate=triple[1],reference=triple[2],axes=axes)
        try:
            row['report']=c.review(*triple,'f',axes,**({} if legacy else {'literal_loops':True}))
        except b.Unsupported as e:
            row['unsupported']=str(e)
        rows.append(row)
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
