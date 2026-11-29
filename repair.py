"""Review-only repair of a standalone pure arithmetic function using explicit cases.
No source execution, live edits, permission changes, or automatic integration.
Validation is held out until after exactly one candidate has been selected.
"""
import argparse
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

import behavior
import synthesis
import settings

VERSION = 'arithmetic-repair-v1'
SCOPE = ('Finite pure integer/boolean expression repair for ordinary calculation functions. '
         'Explicit expected results, no Python execution or live edits. Human review and independent regression required.')


def mutations(expr, params, constants):
    """Deterministic single-node substitutions, retaining the rest of the expression."""
    ops = (tuple(behavior.BIN), tuple(behavior.UNARY), tuple(behavior.CMP), (ast.And, ast.Or))
    original = ast.dump(expr, include_attributes=False)
    seen = {original}
    def paths(node, prefix=()):
        yield prefix, node
        for field, val in ast.iter_fields(node):
            if isinstance(val, ast.AST):
                yield from paths(val, prefix+((field,None),))
            elif isinstance(val,list):
                for i, child in enumerate(val):
                    if isinstance(child, ast.AST):
                        yield from paths(child,prefix+((field,i),))
    for path, node in paths(expr):
        alternatives = []
        for family in ops:
            if type(node) in family:
                alternatives = [k() for k in family if type(node) is not k]
                break
        if type(node) is ast.Constant and type(node.value) is int:
            alternatives = [ast.Constant(value=v) for v in dict.fromkeys((node.value-1, node.value+1, *constants))
                            if -behavior.MAX_INT-1 <= v <= behavior.MAX_INT and v != node.value]
        if type(node) is ast.Name:
            alternatives = [ast.Name(id=p, ctx=ast.Load()) for p in params if p != node.id]
        for alt in alternatives:
            tree = copy.deepcopy(expr)
            if not path:
                tree = alt
            else:
                parent = tree
                for field, index in path[:-1]:
                    parent = getattr(parent,field) if index is None else getattr(parent,field)[index]
                field,index = path[-1]
                if index is None:
                    setattr(parent,field,alt)
                else:
                    getattr(parent,field)[index] = alt
            key = ast.dump(tree, include_attributes=False)
            if key not in seen:
                seen.add(key)
                yield tree


def replace_expression(source, expr, text):
    # AST columns are UTF-8 byte offsets. Preserve every byte outside the return expression.
    lines = source.encode('utf-8').splitlines(keepends=True)
    start = sum(map(len, lines[:expr.lineno-1])) + expr.col_offset
    end = sum(map(len, lines[:expr.end_lineno-1])) + expr.end_col_offset
    raw = source.encode('utf-8')
    return (raw[:start] + ('(' + text + ')').encode('utf-8') + raw[end:]).decode('utf-8')


def propose(source, examples, validation, *, constants=(0,1,2,3), attempts=60_000, states=8_000, max_size=10, local_limit=256):
    if type(local_limit) is not int or not 0 <= local_limit <= 256:
        raise ValueError('Local mutation budget must be 0–256')
    examples = behavior.validate_spec(examples)
    validation = behavior.validate_spec(validation)
    params, expr = behavior.parse_function(source, examples['function'])
    prompt = 'def ' + examples['function'] + '(' + ', '.join(params) + '):\n    return '
    _, examples, validation, constants = synthesis.check_inputs(prompt, examples, validation, constants, attempts, states, max_size)
    before = behavior.evaluate(source, examples)
    result = dict(engine=VERSION, status='no_candidate', method=None, local_attempts=0,
                  search_attempts=0, examples=examples, validation_examples=validation,
                  before_search=before, before_validation=behavior.evaluate(source, validation),
                  candidate=None, diff=None, scope=SCOPE, review_required=True, live_edits=0,
                  budgets=dict(constants=list(constants),attempts=attempts,states=states,max_size=max_size,local_limit=local_limit))
    if before['status'] == 'pass':
        return dict(result, status='baseline_fits_search')
    if before['status'] == 'unsupported':
        raise ValueError('Unsupported baseline')
    candidate = None
    for alt in mutations(expr, params, constants):
        if result['local_attempts'] >= local_limit:
            break
        result['local_attempts'] += 1
        body = replace_expression(source, expr, ast.unparse(alt))
        if behavior.evaluate(body, examples)['status'] == 'pass':
            candidate = body
            result['method'] = 'local_mutation'
            break
    if candidate is None:
        # Validation results must not influence candidate choice or retry.
        r = synthesis.synthesize(prompt, examples, constants=constants, attempts=attempts,states=states,max_size=max_size)
        result['search_attempts'] = r['attempted']
        result['synthesis_stop'] = r['stop']
        if r['completion'] is not None:
            candidate = replace_expression(source, expr, r['completion'])
            result['method'] = 'bounded_synthesis'
    if candidate is None:
        return result
    fit = behavior.evaluate(candidate, examples)
    held = behavior.evaluate(candidate, validation)
    if fit['status'] != 'pass':
        raise RuntimeError('Selected candidate failed independent fit check')
    def transitions(before, after):
        return dict(improvements=sum(a['status']!='pass' and b['status']=='pass' for a,b in zip(before['cases'],after['cases'])),
                    regressions=sum(a['status']=='pass' and b['status']!='pass' for a,b in zip(before['cases'],after['cases'])))
    return dict(result, status='validated_proposal' if held['status']=='pass' else 'validation_failed',
                candidate=candidate, after_search=fit, after_validation=held,
                search_delta=transitions(before,fit), validation_delta=transitions(result['before_validation'],held),
                diff=''.join(difflib.unified_diff(source.splitlines(True),candidate.splitlines(True),fromfile='baseline',tofile='proposal')))


def archive(path, iid, examples, validation, **kwargs):
    import development, workflow, topics
    with workflow.open_db(path) as db:
        item = development.item_info(db,iid)
        if item['evidence_status'] != 'current_index' or Path(item['path']).suffix != '.py':
            raise ValueError('Choose a current indexed Python work item')
        source = db.execute('SELECT body FROM blobs WHERE digest=?',(item['sha256'],)).fetchone()[0]
    report = propose(source,examples,validation,**kwargs)
    if report['candidate'] is None:
        return report
    def digest(s):
        return hashlib.sha256(json.dumps(s,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    origin = dict(kind='arithmetic_repair',engine=VERSION,method=report['method'],budgets=report['budgets'],
                  search_suite_sha256=digest(report['examples']),validation_suite_sha256=digest(report['validation_examples']))
    c = development.check_candidate(path,iid,report['candidate'],origin,item['revision'])
    fit = behavior.run(path,c['id'],report['examples'])
    held = behavior.run(path,c['id'],report['validation_examples'])
    return dict(report,archived_candidate=c,search_evidence=fit,validation_evidence=held)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('repair-propose','work-repair'):
        a=sub.add_parser(cmd);a.add_argument('target',type=Path if cmd=='repair-propose' else int)
        a.add_argument('examples',type=Path);a.add_argument('validation',type=Path)
    args=p.parse_args();fit=behavior.load_spec(args.examples);held=behavior.load_spec(args.validation)
    if args.command=='repair-propose':
        with args.target.open('rb') as f: raw=f.read(64*1024+1)
        if len(raw)>64*1024:raise ValueError('Source exceeds 64 KiB')
        r=propose(raw.decode('utf-8'),fit,held)
    else:r=archive(args.db,args.target,fit,held)
    print(json.dumps(r,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
