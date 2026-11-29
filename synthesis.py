"""Bounded, example-driven synthesis of pure signed-integer/boolean expressions.

No execution of generated Python, external calls, arbitrary code, or live edits.
Training examples guide enumeration; separate validation is never used to select
an expression. Equivalence on finite examples does not establish equivalence in
all contexts. No neural runtime is required.
"""
import argparse, ast, hashlib, json, operator
from dataclasses import dataclass
from pathlib import Path
import behavior, reference_transfer, settings

VERSION = 'example-synthesis-v2'
MAX_ATTEMPTS = 150_000
MAX_STATES = 12_000
MAX_SIZE = 10
MAX_BRANCH_PROBES = 150_000
MAX_DIRECTED_PROBES = 150_000
ERROR = None
BINARY = (('+',operator.add),('-',operator.sub),('*',operator.mul),('//',operator.floordiv),('%',operator.mod),('==',operator.eq),('!=',operator.ne),('<',operator.lt),('<=',operator.le),('>',operator.gt),('>=',operator.ge))
COMMUTATIVE = {'+','*','==','!='}
UNARY = (('-',operator.neg),('not ',operator.not_))

@dataclass(frozen=True)
class Candidate:
    text: str
    values: tuple
    cost: int

def typed(values):
    # Python bool and int compare equal, but the behavior evaluator distinguishes them.
    return tuple((type(x),x) for x in values)

def op_value(fn,*args):
    if any(x is ERROR for x in args):return ERROR
    try:return behavior.scalar(fn(*args))
    except (ArithmeticError,ValueError):return ERROR

def check_inputs(prompt,spec,validation,constants,attempts,states,max_size):
    target,params=reference_transfer.target_function(prompt)
    spec=behavior.validate_spec(spec)
    if not 1<=len(params)<=3:raise ValueError('Synthesis supports 1–3 parameters')
    if spec['function']!=target.name or any(len(c['args'])!=len(params) for c in spec['cases']):raise ValueError('Example function or arity mismatch')
    if validation is not None:
        validation=behavior.validate_spec(validation)
        if validation['function']!=target.name or any(len(c['args'])!=len(params) for c in validation['cases']):raise ValueError('Validation function or arity mismatch')
        keys={typed(c['args']) for c in spec['cases']}
        if any(typed(c['args']) in keys for c in validation['cases']):raise ValueError('Validation arguments must be separate from search examples')
    if type(constants) not in (list,tuple) or len(constants)>12 or any(type(c) is not int or not -1000<=c<=1000 for c in constants):raise ValueError('Use at most 12 integer constants in [-1000,1000]')
    for n,limit,label in ((attempts,MAX_ATTEMPTS,'attempts'),(states,MAX_STATES,'states'),(max_size,MAX_SIZE,'size')):
        if type(n) is not int or not 1<=n<=limit:raise ValueError('Invalid '+label+' budget')
    return params,spec,validation,tuple(dict.fromkeys(constants))

def synthesize(prompt,spec,validation=None,*,constants=(0,1,2,3),attempts=60_000,states=8_000,max_size=10):
    params,spec,validation,constants=check_inputs(prompt,spec,validation,constants,attempts,states,max_size)
    cases=spec['cases'];goal=typed(c['expected'] for c in cases);n=len(cases)
    levels=[[] for _ in range(max_size+1)];seen=set();tried=0;probes=0;directed_probes=0;solution=None;stop=None;branch_cache={};mask_cache={};branch_cache_hits=0
    def add(text,vals,cost):
        nonlocal tried,solution,stop
        if tried>=attempts:stop='attempt_budget';return
        tried+=1
        key=typed(vals)
        if key==goal:
            solution=Candidate(text,vals,cost);return
        if key in seen:return
        if len(seen)>=states:stop='state_budget';return
        seen.add(key);levels[cost].append(Candidate(text,vals,cost))
    def done():return solution is not None or stop is not None
    def goal_mask(a):
        if a not in mask_cache:
            mask_cache[a]=sum(1<<i for i,(v,e) in enumerate(zip(a.values,goal)) if (type(v),v)==e)
        return mask_cache[a]
    def find_branch(size,mask):
        nonlocal probes,stop,branch_cache_hits
        # Called only for finalized levels (strictly smaller than the active level).
        key=(size,mask)
        if key in branch_cache:
            branch_cache_hits+=1
            return branch_cache[key]
        for branch in levels[size]:
            if probes>=MAX_BRANCH_PROBES:stop='branch_budget';return None
            probes+=1
            if goal_mask(branch)&mask==mask:
                branch_cache[key]=branch
                return branch
        branch_cache[key]=None
        return None
    def directed_join():
        # Finalized cost <=3 frontier. Inverse arithmetic avoids most pair enumeration.
        nonlocal directed_probes
        if not all(t is int for t,_ in goal):return
        pool=[a for level in levels[1:4] for a in level if all(type(v) is int for v in a.values)]
        lookup={a.values:a for a in pool};expected=tuple(v for _,v in goal)
        for a in pool:
            if done() or directed_probes>=MAX_DIRECTED_PROBES:break
            for sym,fn,needed in (
                ('+',operator.add,tuple(y-x for x,y in zip(a.values,expected))),
                ('-',operator.sub,tuple(x-y for x,y in zip(a.values,expected)))):
                directed_probes+=1
                b=lookup.get(needed)
                if b and a.cost+b.cost+1<=max_size:
                    vals=tuple(op_value(fn,x,y) for x,y in zip(a.values,b.values))
                    if typed(vals)==goal:add(f'({a.text} {sym} {b.text})',vals,a.cost+b.cost+1)
                    if done():break
            if not done() and 2*a.cost+1<=max_size:
                directed_probes+=1
                vals=tuple(op_value(operator.mul,v,v) for v in a.values)
                if typed(vals)==goal:add(f'({a.text} * {a.text})',vals,2*a.cost+1)
        # A zero in the multiplier means the other operand is unconstrained
        # at that position. Index by the remaining positions, lazily, with a
        # strict work budget and bounded number of projections.
        projections={}
        for a in pool:
            if done() or directed_probes>=MAX_DIRECTED_PROBES:break
            if any(x==0 and y!=0 or x!=0 and y%x!=0 for x,y in zip(a.values,expected)):continue
            positions=tuple(i for i,x in enumerate(a.values) if x)
            if not positions:continue
            needed=tuple(expected[i]//a.values[i] for i in positions)
            if positions not in projections:
                if len(projections)>=32 or directed_probes+len(pool)>MAX_DIRECTED_PROBES:continue
                index={}
                for b in pool:
                    directed_probes+=1
                    index.setdefault(tuple(b.values[i] for i in positions),b)
                projections[positions]=index
            directed_probes+=1
            b=projections[positions].get(needed)
            if b and a.cost+b.cost+1<=max_size:
                vals=tuple(op_value(operator.mul,x,y) for x,y in zip(a.values,b.values))
                if typed(vals)==goal:add(f'({a.text} * {b.text})',vals,a.cost+b.cost+1)
    def conditional_join(cost,frontier):
        # Search the cheapest matching branch for each coverage mask. The
        # frontier contains only finalized levels, so cached misses are valid.
        full=(1<<n)-1
        for csize in range(1,min(frontier,cost-3)+1):
            if done():break
            for cond in levels[csize]:
                if any(v is ERROR for v in cond.values):continue
                yes=sum(1<<i for i,v in enumerate(cond.values) if v);no=full^yes
                if not yes or not no:continue
                for asize in range(1,min(frontier,cost-csize-2)+1):
                    bsize=cost-csize-asize-1
                    if not 1<=bsize<=frontier:continue
                    a=find_branch(asize,yes)
                    if done():break
                    if a is None:continue
                    b=find_branch(bsize,no)
                    if done():break
                    if b is not None:
                        add(f'({a.text} if {cond.text} else {b.text})',tuple(x if c else y for c,x,y in zip(cond.values,a.values,b.values)),cost)
                        if done():break
                if done():break
    # Size-ordered frontier plus bounded goal-directed joins; not a minimality proof.
    for i,p in enumerate(params):
        add(p,tuple(c['args'][i] for c in cases),1)
        if done():break
    if not done():
        for c in (*constants,False,True):
            add(repr(c),(c,)*n,1)
            if done():break
    for cost in range(2,max_size+1):
        if done():break
        if cost==4:
            directed_join()
            if done():break
            # Explore low-complexity branches before the expensive frontier grows.
            for total in range(4,min(max_size,10)+1):
                conditional_join(total,3)
                if done():break
            if done():break
        for a in levels[cost-1]:
            for sym,fn in UNARY:
                add(f'({sym}{a.text})',tuple(op_value(fn,v) for v in a.values),cost)
                if done():break
            if done():break
        if done():break
        # The ordinary size-ordered conditional search reuses finalized masks.
        if cost>=4:conditional_join(cost,cost-3)
        if done():break
        for left in range(1,cost-1):
            right=cost-left-1
            for a in levels[left]:
                if done():break
                for b in levels[right]:
                    if done():break
                    for sym,fn in BINARY:
                        if sym in COMMUTATIVE and (a.cost,a.text)>(b.cost,b.text):continue
                        add(f'({a.text} {sym} {b.text})',tuple(op_value(fn,x,y) for x,y in zip(a.values,b.values)),cost)
                        if done():break
            if done():break
    result=dict(engine=VERSION,status='no_candidate',completion=None,attempted=tried,directed_probes=directed_probes,branch_probes=probes,branch_cache_hits=branch_cache_hits,distinct_states=len(seen),stop=stop or 'grammar_exhausted',examples=spec,validation_examples=validation,constants=list(constants),budgets=dict(attempts=attempts,states=states,max_size=max_size),scope='Finite pure-expression search. No general correctness claim, reference implementation, neural inference, live edits, or source execution.')
    if solution is None:return result
    text=ast.unparse(ast.parse(solution.text,mode='eval').body)
    body=prompt+text+'\n'
    fit=behavior.evaluate(body,spec)
    if fit['status']!='pass':raise RuntimeError('Synthesis and independent AST evaluator disagree')
    check=behavior.evaluate(body,validation) if validation is not None else None
    return dict(result,status='examples_fit' if check is None else ('validation_pass' if check['status']=='pass' else 'validation_failed'),completion=text,body=body,cost=solution.cost,stop='fit_found',training=fit,validation=check)

def archive(path,iid,spec,validation=None,**kwargs):
    """Use the existing candidate/evidence system; never change the working tree."""
    import workflow,development
    with workflow.open_db(path) as db:
        item=development.item_info(db,iid)
        if item['evidence_status']!='current_index' or Path(item['path']).suffix!='.py':raise ValueError('Choose a current indexed Python work item')
        base=db.execute('SELECT body FROM blobs WHERE digest=?',(item['sha256'],)).fetchone()[0]
    prompt=base.rstrip()+' '
    result=synthesize(prompt,spec,validation,**kwargs)
    if result['completion'] is None:return dict(status='no_candidate',synthesis=result)
    def digest(suite):
        return hashlib.sha256(json.dumps(suite,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest() if suite is not None else None
    origin=dict(kind='example_synthesis',engine=VERSION,search_suite_sha256=digest(result['examples']),validation_suite_sha256=digest(result['validation_examples']),constants=result['constants'],budgets=result['budgets'],completion=result['completion'],cost=result['cost'],attempted=result['attempted'],directed_probes=result['directed_probes'],branch_probes=result['branch_probes'])
    c=development.check_candidate(path,iid,result['body'],origin,item['revision'])
    fit=behavior.run(path,c['id'],result['examples'])
    verify=behavior.run(path,c['id'],result['validation_examples']) if validation is not None else None
    return dict(status='candidate_archived',candidate=c,search_evidence=fit,validation_evidence=verify,synthesis=result)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('synthesize','work-synthesize'):
        a=sub.add_parser(cmd);a.add_argument('target' if cmd=='synthesize' else 'id',type=str if cmd=='synthesize' else int);a.add_argument('examples',type=Path);a.add_argument('--validation',type=Path);a.add_argument('--constants',type=int,nargs='*',default=[0,1,2,3]);a.add_argument('--attempts',type=int,default=60_000);a.add_argument('--states',type=int,default=8000);a.add_argument('--max-size',type=int,default=10)
    a=p.parse_args();spec=behavior.load_spec(a.examples);v=behavior.load_spec(a.validation) if a.validation else None;kwargs=dict(constants=a.constants,attempts=a.attempts,states=a.states,max_size=a.max_size)
    r=synthesize(a.target,spec,v,**kwargs) if a.cmd=='synthesize' else archive(a.db,a.id,spec,v,**kwargs)
    print(json.dumps(r,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
