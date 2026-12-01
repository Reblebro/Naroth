"""Read-only finite-domain arithmetic review. No source execution or application.
An independent, explicitly supplied reference and finite domain are required.
Reports are review documents, never deployment approval.
"""
import argparse
import difflib
import hashlib
import itertools
import json
import math
from pathlib import Path
import behavior
import settings

VERSION = 'finite-arithmetic-review-v1'
MAX_DOMAIN = 4096
MAX_AXIS = 128
SCOPE = ('Finite specified domain only, using the bounded integer/boolean interpreter. '
         'Reference correctness is assumed, not proved. No live edits, execution, deployment or approval.')

def sha(body):
    return hashlib.sha256(body.encode('utf-8')).hexdigest()

def domain_axes(axes, arity):
    if type(axes) is not list or len(axes) != arity or not 1 <= arity <= 3:
        raise ValueError('Provide one explicit axis per parameter (1–3)')
    out=[]
    for axis in axes:
        if type(axis) is not list or not 1 <= len(axis) <= MAX_AXIS:
            raise ValueError('Each axis needs 1–128 scalar values')
        vals=[behavior.scalar(v) for v in axis]
        if len({(type(v),v) for v in vals}) != len(vals):
            raise ValueError('Duplicate axis values')
        out.append(vals)
    if math.prod(map(len,out)) > MAX_DOMAIN:
        raise ValueError('Domain exceeds 4096 input tuples')
    return out

def evaluate(params, expr, args):
    if len(params) != len(args):
        raise ValueError('Arity mismatch')
    try:
        return {'value': behavior.interpret(expr,dict(zip(params,args)))}
    except (ArithmeticError, ValueError, RecursionError) as e:
        return {'error':type(e).__name__}

def matches(result, expected):
    return 'value' in result and 'value' in expected and type(result['value']) is type(expected['value']) and result['value']==expected['value']

def review(baseline, candidate, reference, function, axes):
    parsed=[behavior.parse_function(body,function) for body in (baseline,candidate,reference)]
    arity=len(parsed[0][0])
    if any(len(p)!=arity for p,_ in parsed):
        raise ValueError('Function arities differ')
    axes=domain_axes(axes,arity)
    counts=dict(total=0,reference_errors=0,baseline_pass=0,candidate_pass=0,improvements=0,regressions=0,candidate_errors=0,baseline_errors=0)
    failures=[]
    for args in itertools.product(*axes):
        counts['total']+=1
        before,after,expected=[evaluate(p,e,args) for p,e in parsed]
        b,a=matches(before,expected),matches(after,expected)
        counts['reference_errors']+=int('error' in expected)
        counts['baseline_errors']+=int('error' in before)
        counts['candidate_errors']+=int('error' in after)
        counts['baseline_pass']+=b;counts['candidate_pass']+=a
        counts['improvements']+=int(a and not b)
        counts['regressions']+=int(b and not a)
        if not a and len(failures)<16:
            failures.append(dict(args=list(args),reference=expected,baseline=before,candidate=after))
    status=('reference_invalid' if counts['reference_errors'] else
            'domain_mismatch' if counts['candidate_pass']!=counts['total'] else
            'no_observed_improvement' if not counts['improvements'] else 'domain_matched')
    return dict(engine=VERSION,scope=SCOPE,status=status,review_required=True,live_edits=0,
                function=function,axes=axes,counts=counts,counterexamples=failures,
                counterexamples_truncated=counts['total']-counts['candidate_pass']>len(failures),
                sha256=dict(baseline=sha(baseline),candidate=sha(candidate),reference=sha(reference)),
                diff=''.join(difflib.unified_diff(baseline.splitlines(True),candidate.splitlines(True),fromfile='baseline',tofile='candidate')),
                sources=dict(baseline=baseline,candidate=candidate,reference=reference))

def archived_review(path,cid,reference,function,axes):
    import atlas, development, topics
    with atlas.snapshot(path) as (db,tables):
        c=development.candidate_in_db(db,cid)
        item=development.item_info(db,c['item'])
        if c['origin'].get('kind')!='arithmetic_repair':
            raise ValueError('Choose an archived arithmetic repair candidate')
        if item['evidence_status']!='current_index' or c['base_revision']!=item['revision'] or c['base_sha256']!=item['sha256']:
            raise ValueError('Candidate base revision is stale')
        def read(digest):
            row=db.execute('SELECT body FROM blobs WHERE digest=?',(digest,)).fetchone()
            if row is None or sha(row[0])!=digest:raise ValueError('Archived source digest mismatch')
            return row[0]
        refs={r[0] for r in db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(c['knowledge'],))}
        current={r[0] for r in topics.member_revisions(db,item['topic_id']) if r[4]=='current'}
        if item['revision'] not in refs or not refs<=current:raise ValueError('Candidate evidence is stale')
        baseline,candidate=read(c['base_sha256']),read(c['candidate_sha256'])
        result=review(baseline,candidate,reference,function,axes)
        return dict(result,archive=dict(candidate_id=cid,item_id=item['id'],base_revision=item['revision'],path=item['path'],currency='current_index_only'))

def load(path):
    with Path(path).open('rb') as f: raw=f.read(65537)
    if len(raw)>65536:raise ValueError('Input exceeds 64 KiB')
    return raw.decode('utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('repair-review');a.add_argument('baseline');a.add_argument('candidate')
    b=sub.add_parser('work-repair-review');b.add_argument('candidate',type=int)
    for x in (a,b):
        x.add_argument('reference');x.add_argument('domain')
    args=p.parse_args();spec=json.loads(load(args.domain),object_pairs_hook=behavior.unique_pairs)
    if type(spec) is not dict or set(spec)!={'function','axes'}:raise ValueError('Specify function and axes')
    ref=load(args.reference)
    r=(review(load(args.baseline),load(args.candidate),ref,spec['function'],spec['axes']) if args.command=='repair-review'
       else archived_review(args.db,args.candidate,ref,spec['function'],spec['axes']))
    print(json.dumps(r,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
