"""Bounded behavioral checks of archived, pure integer/boolean Python expressions.
No exec/eval, imports, subprocesses, calls, filesystem access or live changes.
Expected results come from explicitly supplied cases, not model-generated assertions.
"""
import argparse, ast, json, operator, keyword
from pathlib import Path
import settings, topics, development, workflow

VERSION='pure-int-v3'
MAX_INT=2**63-1
MAX_CASES=128
MAX_SPEC=64*1024
MAX_NODES=256
BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
UNARY={ast.UAdd:operator.pos,ast.USub:operator.neg,ast.Not:operator.not_}
CMP={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge}

class Unsupported(ValueError):pass

def scalar(v):
    if type(v) is bool:return v
    if type(v) is int and -MAX_INT-1<=v<=MAX_INT:return v
    raise ValueError('Only signed 64-bit integers and booleans are supported')

def unique_pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('Duplicate JSON key')
        out[k]=v
    return out

def load_spec(path):
    with open(path,'rb') as f: raw=f.read(MAX_SPEC+1)
    if len(raw)>MAX_SPEC:raise ValueError('Test specification exceeds 64 KiB')
    return validate_spec(json.loads(raw,object_pairs_hook=unique_pairs))

def validate_spec(s):
    if type(s) is not dict or set(s)!={'function','cases'} or type(s['function']) is not str or not s['function'].isidentifier() or keyword.iskeyword(s['function']) or len(s['function'])>128:raise ValueError('Specify function and cases')
    cases=s['cases']
    if type(cases) is not list or not 1<=len(cases)<=MAX_CASES:raise ValueError('Specify 1–128 test cases')
    seen={};out=[]
    for c in cases:
        if type(c) is not dict or set(c)!={'args','expected'} or type(c['args']) is not list or len(c['args'])>16:raise ValueError('Each case requires args (max 16) and expected')
        args=[scalar(v) for v in c['args']];expected=scalar(c['expected']);key=json.dumps(args)
        if key in seen:
            if type(seen[key]) is not type(expected) or seen[key]!=expected:raise ValueError('Conflicting expectations for identical arguments')
            continue
        seen[key]=expected;out.append({'args':args,'expected':expected})
    return {'function':s['function'],'cases':out}

def parse_function(body,name):
    if len(body.encode())>development.MAX_BYTES:raise Unsupported('Source too large')
    try:tree=ast.parse(body,type_comments=True)
    except (SyntaxError,ValueError,RecursionError) as e:raise Unsupported('Source is not parseable') from e
    if sum(1 for _ in ast.walk(tree))>MAX_NODES:raise Unsupported('AST exceeds node limit')
    if len(tree.body)!=1 or type(tree.body[0]) is not ast.FunctionDef:raise Unsupported('Expected exactly one standalone function')
    f=tree.body[0];a=f.args
    if f.name!=name or f.name=='__debug__' or f.decorator_list or f.returns or f.type_comment or getattr(f,'type_params',[]) or a.posonlyargs or a.kwonlyargs or a.defaults or a.vararg or a.kwarg or len(a.args)>16 or any(x.annotation or x.type_comment or x.arg=='__debug__' for x in a.args):raise Unsupported('Function signature outside supported subset')
    params=[x.arg for x in a.args]
    if len(params)!=len(set(params)) or len(f.body)!=1 or type(f.body[0]) is not ast.Return or f.body[0].value is None:raise Unsupported('Expected one return expression and unique parameters')
    expr=f.body[0].value
    min_literals={id(n.operand) for n in ast.walk(expr) if type(n) is ast.UnaryOp and type(n.op) is ast.USub and type(n.operand) is ast.Constant and type(n.operand.value) is int and n.operand.value==MAX_INT+1}
    for n in ast.walk(expr):
        k=type(n)
        if k is ast.Name and n.id in params:continue
        if k is ast.Constant:
            if id(n) in min_literals:continue
            try:scalar(n.value)
            except ValueError as e:raise Unsupported(str(e)) from e
            continue
        if k in (ast.Load,ast.IfExp,ast.And,ast.Or) or k in BIN or k in UNARY or k in CMP:continue
        if k is ast.BinOp and type(n.op) in BIN:continue
        if k is ast.UnaryOp and type(n.op) in UNARY:continue
        if k is ast.BoolOp and type(n.op) in (ast.And,ast.Or):continue
        if k is ast.Compare and all(type(op) in CMP for op in n.ops):continue
        raise Unsupported('Unsupported expression node: '+k.__name__)
    return params,expr

def interpret(n,env):
    k=type(n)
    if k is ast.Constant:return scalar(n.value)
    if k is ast.Name:return env[n.id]
    if k is ast.BinOp:return scalar(BIN[type(n.op)](interpret(n.left,env),interpret(n.right,env)))
    if k is ast.UnaryOp:
        if type(n.op) is ast.USub and type(n.operand) is ast.Constant and type(n.operand.value) is int and n.operand.value==MAX_INT+1:return -MAX_INT-1
        return scalar(UNARY[type(n.op)](interpret(n.operand,env)))
    if k is ast.IfExp:return interpret(n.body if interpret(n.test,env) else n.orelse,env)
    if k is ast.BoolOp:
        for v in n.values:
            result=interpret(v,env)
            if (type(n.op) is ast.And and not result) or (type(n.op) is ast.Or and result):break
        return result
    if k is ast.Compare:
        left=interpret(n.left,env)
        for op,r in zip(n.ops,n.comparators):
            right=interpret(r,env)
            if not CMP[type(op)](left,right):return False
            left=right
        return True
    raise Unsupported('Unsupported expression')

def evaluate(body,spec):
    try:params,expr=parse_function(body,spec['function'])
    except Unsupported as e:return {'status':'unsupported','reason':str(e),'passed':0,'total':len(spec['cases']),'cases':[]}
    if any(len(c['args'])!=len(params) for c in spec['cases']):return {'status':'unsupported','reason':'Case arity mismatch','passed':0,'total':len(spec['cases']),'cases':[]}
    rows=[]
    for c in spec['cases']:
        try:
            actual=interpret(expr,dict(zip(params,c['args'])));ok=type(actual) is type(c['expected']) and actual==c['expected'];r={'actual':actual,'status':'pass' if ok else 'fail'}
        except (ArithmeticError,ValueError,RecursionError) as e:r={'status':'error','error':type(e).__name__,'message':str(e)}
        rows.append({**c,**r})
    n=sum(r['status']=='pass' for r in rows)
    return {'status':'pass' if n==len(rows) else 'fail','passed':n,'total':len(rows),'cases':rows}

def schema(db):
    db.executescript('''CREATE TABLE IF NOT EXISTS behavior_runs(id INTEGER PRIMARY KEY,candidate INTEGER NOT NULL REFERENCES work_candidates(id), suite TEXT NOT NULL REFERENCES blobs(digest), report TEXT NOT NULL REFERENCES blobs(digest), knowledge INTEGER NOT NULL REFERENCES knowledge(id), checkpoint INTEGER REFERENCES topic_checkpoints(id), engine TEXT NOT NULL, UNIQUE(candidate,suite,engine));''')

def get_in_db(db,rid):
    row=db.execute('SELECT r.id,r.knowledge,r.checkpoint,b.body FROM behavior_runs r JOIN blobs b ON r.report=b.digest WHERE r.id=?',(rid,)).fetchone()
    if not row:raise ValueError('Unknown behavior run')
    return dict(json.loads(row[3]),id=row[0],knowledge=row[1],checkpoint=row[2])

def run(path,cid,spec):
    spec=validate_spec(spec)
    with workflow.lock(path),workflow.open_db(path,True) as db:
        c=development.candidate_in_db(db,cid);item=development.item_info(db,c['item'])
        if Path(item['path']).suffix.lower()!='.py':raise ValueError('Only Python is supported')
        if item['evidence_status']!='current_index':raise ValueError('Candidate base revision is stale')
        refs={r[0] for r in db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(c['knowledge'],))}
        current={r[0] for r in topics.member_revisions(db,item['topic_id']) if r[4]=='current'}
        if not refs<=current:raise ValueError('Candidate source evidence is stale')
        sd=topics.put_blob(db,json.dumps(spec,sort_keys=True,ensure_ascii=False,separators=(',',':')))
        prior=db.execute('SELECT id FROM behavior_runs WHERE candidate=? AND suite=? AND engine=?',(cid,sd,VERSION)).fetchone()
        if prior:return get_in_db(db,prior[0])
        def body(d):return db.execute('SELECT body FROM blobs WHERE digest=?',(d,)).fetchone()[0]
        before=evaluate(body(c['base_sha256']),spec);after=evaluate(body(c['candidate_sha256']),spec)
        regressions=[];improvements=[]
        if before['cases'] and after['cases']:
            for i,(b,a) in enumerate(zip(before['cases'],after['cases'])):
                if b['status']=='pass' and a['status']!='pass':regressions.append(i+1)
                if b['status']!='pass' and a['status']=='pass':improvements.append(i+1)
        verdict='unsupported' if after['status']=='unsupported' else ('regression' if regressions else ('cases_passed' if after['status']=='pass' else 'cases_failed'))
        report=dict(candidate=cid,item=item['id'],base_revision=item['revision'],base_sha256=c['base_sha256'],candidate_sha256=c['candidate_sha256'],suite_sha256=sd,engine=VERSION,verdict=verdict,before=before,after=after,regressions=regressions,improvements=improvements,scope='User-supplied cases interpreted by a bounded integer/boolean AST evaluator; no Python source execution, full-program correctness, or live file change. Unsupported baseline is not a failed test count.')
        rd=topics.put_blob(db,json.dumps(report,sort_keys=True,ensure_ascii=False,indent=2));title=f'Behavior cases for candidate {cid}'
        db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('test',title,rd));kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('test',title,rd)).fetchone()[0]
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(item['topic_id'],kid));db.executemany('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',[(kid,r) for r in sorted(refs)])
        rid=db.execute('INSERT INTO behavior_runs(candidate,suite,report,knowledge,engine) VALUES(?,?,?,?,?)',(cid,sd,rd,kid,VERSION)).lastrowid
        cp=topics.checkpoint_in_transaction(db,item['topic_id'],f'Candidate {cid}: behavior run {rid} — {verdict}','Review explicit case evidence; no live edits.')
        db.execute('UPDATE behavior_runs SET checkpoint=? WHERE id=?',(cp,rid));return get_in_db(db,rid)

def show(path,rid):
    with workflow.open_db(path) as db:
        r=get_in_db(db,rid);r['suite']=json.loads(db.execute('SELECT body FROM blobs WHERE digest=?',(r['suite_sha256'],)).fetchone()[0]);return r

def list_runs(path,cid):
    with workflow.open_db(path) as db:
        development.candidate_in_db(db,cid)
        return [get_in_db(db,r[0]) for r in db.execute('SELECT id FROM behavior_runs WHERE candidate=? ORDER BY id DESC',(cid,))]

def replay(path,prior_run,new_candidate):
    """Reuse an explicitly chosen archived suite on the same workflow and source path."""
    with workflow.open_db(path) as db:
        old=get_in_db(db,prior_run);a=development.item_info(db,old['item']);c=development.candidate_in_db(db,new_candidate);b=development.item_info(db,c['item'])
        if (a['workflow'],a['root'],a['path'])!=(b['workflow'],b['root'],b['path']):raise ValueError('Replay requires the same workflow and source path')
        suite=json.loads(db.execute('SELECT body FROM blobs WHERE digest=?',(old['suite_sha256'],)).fetchone()[0])
    return run(path,new_candidate,suite)

def compare(path,run_ids):
    """Compare existing case results only when baseline and test specification are identical."""
    if not 2<=len(run_ids)<=32 or len(set(run_ids))!=len(run_ids):raise ValueError('Select 2–32 distinct runs')
    with workflow.open_db(path) as db:
        rows=[get_in_db(db,i) for i in run_ids]
        key=lambda r:(r['item'],r['base_revision'],r['suite_sha256'],r['engine'])
        if any(key(r)!=key(rows[0]) for r in rows):raise ValueError('Comparison requires the same work item, baseline, test suite and evaluator')
        out=[]
        for r in rows:
            c=development.candidate_in_db(db,r['candidate']);i=development.item_info(db,r['item']);refs={x[0] for x in db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(c['knowledge'],))};current={x[0] for x in topics.member_revisions(db,i['topic_id']) if x[4]=='current'}
            out.append(dict(run=r['id'],candidate=r['candidate'],status=r['verdict'],passed=r['after']['passed'],total=r['after']['total'],regressions=len(r['regressions']),static_verdict=c['verdict'],evidence_current=i['evidence_status']=='current_index' and refs<=current,eligible_for_case_comparison=r['after']['status']!='unsupported'))
        out.sort(key=lambda r:(not r['eligible_for_case_comparison'],r['regressions']>0,-r['passed'],r['run']))
        return dict(base_revision=rows[0]['base_revision'],suite_sha256=rows[0]['suite_sha256'],results=out,scope='Case results only; ranking prioritizes no observed regressions, then number of passing cases. No automatic selection or promotion; stale results remain historical.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');s=p.add_subparsers(dest='cmd',required=True)
    r=s.add_parser('behavior-run');r.add_argument('candidate',type=int);r.add_argument('spec',type=Path)
    r=s.add_parser('behavior-show');r.add_argument('id',type=int)
    r=s.add_parser('behavior-list');r.add_argument('candidate',type=int)
    r=s.add_parser('behavior-replay');r.add_argument('prior_run',type=int);r.add_argument('candidate',type=int)
    r=s.add_parser('behavior-compare');r.add_argument('runs',type=int,nargs='+');a=p.parse_args()
    try:
        result=run(a.db,a.candidate,load_spec(a.spec)) if a.cmd=='behavior-run' else show(a.db,a.id) if a.cmd=='behavior-show' else replay(a.db,a.prior_run,a.candidate) if a.cmd=='behavior-replay' else compare(a.db,a.runs) if a.cmd=='behavior-compare' else list_runs(a.db,a.candidate)
        print(json.dumps(result,indent=2,ensure_ascii=False))
    except (ValueError,OSError) as e:p.exit(2,str(e)+'\n')
if __name__=='__main__':main()
