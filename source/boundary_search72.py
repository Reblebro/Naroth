"""Search until first failing generated case per dimension, then compare old/new.
Independent oracles are handwritten Python on trusted synthetic data, not generated code.
Every dimension stops at a counterexample or its declared exploration ceiling.
"""
import argparse
import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path
import code_gate69 as current

BASE='7325d61f302ee081c9dfa04d3bc41cb82e82cf2a'

def cases():
    # Escalate length until comprehension capacity is exceeded.
    yield 'comprehension_length',((n,'[x+1 for x in a]',('a',),(list(range(n)),),list(range(1,n+1)),True) for n in range(513))
    yield 'negative_literals',((n,'a + -'+str(n),('a',),(n,),0,True) for n in range(1,1001))
    yield 'integer_constant_magnitude',((10**n,'a+'+str(10**n),('a',),(0,),10**n,True) for n in range(8))
    yield 'division',((n,'a//b',('a','b'),(-n,3),-n//3,True) for n in range(1,1001))
    yield 'conditional',((n,'a if a>b else b',('a','b'),(-n,n),max(-n,n),True) for n in range(1001))
    yield 'short_circuit',((n,'a and 10//a',('a',),(n,),n and 10//n,True) for n in range(1001))
    yield 'chained_comparison',((n,'-1 < a < 10',('a',),(n,),-1<n<10,True) for n in range(1001))
    yield 'index_and_slice',((n,'a[::-1][0]',('a',),(list(range(n)),),n-1,True) for n in range(1,513))
    yield 'list_literal',((n,'[a, -a, a+1]',('a',),(n,),[n,-n,n+1],True) for n in range(1001))
    yield 'min_max',((n,'max(a)-min(a)',('a',),([-n,n],),2*n,True) for n in range(1001))
    yield 'nested_expression_depth',((n,'('*n+'a'+')+1'*n,('a',),(1,),1+n,True) for n in range(1,513))
    yield 'wrong_arity',((n,'a',('a',),tuple([1]*n),1,n==1) for n in range(1,33))
    yield 'recursive_type_mismatch',((n,'[bool(x) for x in a]',('a',),([1]*n,),[1]*n,False) for n in range(1,33))
    yield 'out_of_bounds_index',((n,'a[1000]',('a',),([1]*n,),1,False) for n in range(1,129))
    yield 'nested_composition',((n,'[x+1 for x in '*n+'a'+']'*n,('a',),([0,1,2],),[n,n+1,n+2],True) for n in range(1,129))

def search(gate):
    results={}
    for name,stream in cases():
        count=0
        for scale,expr,args,values,expected,want in stream:
            count+=1
            source='def f('+','.join(args)+'):\n    return '+expr
            try:
                got=gate.verify(source,'f',args,[(values,expected)])
                observed=got
            except Exception as e:
                observed='exception:'+type(e).__name__
            if observed is not want:
                results[name]={'outcome':'boundary','checks':count,'scale':scale,'expression':expr[:200],'expected_acceptance':want,'observed':observed}
                break
        else:
            results[name]={'outcome':'exploration_ceiling','checks':count,'scale':scale}
    return results

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',default=BASE,choices=[BASE])
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'baseline.py'
        path.write_bytes(subprocess.check_output(['git','show',a.baseline+':code_gate69.py']))
        spec=importlib.util.spec_from_file_location('baseline_gate',path)
        before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
        old,new=search(before),search(current)
    improved=[k for k in old if new[k]['checks']>old[k]['checks'] or (new[k]['outcome']=='exploration_ceiling' and old[k]['outcome']=='boundary')]
    regressed=[k for k in old if new[k]['outcome']=='boundary' and new[k]['checks']<old[k]['checks']]
    result={'before':old,'after':new,'improved':improved,'regressed':regressed,'baseline':a.baseline,
            'scope':'Generated pure-expression frontier; finite exploration ceilings, not full Python or intelligence benchmark.'}
    print('FRONTIER',json.dumps(result),flush=True)
    Path('boundary-report.json').write_text(json.dumps(result,indent=2)+'\n')
    if regressed or not improved: raise SystemExit('frontier regression')
if __name__=='__main__': main()
