"""Detached candidate construction for standalone integer/boolean calculations.
Only local expression changes (one or two distinct sites); no arbitrary execution, project edits or deployment.
Candidate selection uses explicit fit examples, never the held-out validation results.
"""
import argparse
import ast
import difflib
import json
import itertools
import behavior as b
import calculation_review as cr
import repair
import repair_review as rr
import synthesis

VERSION = 'calculation-construction-v5'
MAX_PAIR_ATTEMPTS = 2048
PER_SITE = 16
BEAM = 64
MAX_ATTEMPTS = 512


def sites(statements):
    for s in statements:
        if type(s) in (ast.Assign, ast.Return):
            yield s.value
        elif type(s) is ast.If:
            yield s.test
            yield from sites(s.body)
            yield from sites(s.orelse)
        elif type(s) is ast.For:
            yield from sites(s.body)


def grouped_alternatives(expr):
    """Regroup a three-term numerical expression, with bounded operator choices.

    This is a candidate enumeration, not an identity-preserving algebra rule.
    Every candidate must pass the ordinary calculation interpreter and examples.
    """
    if type(expr) is not ast.BinOp:
        return
    ops = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
    if type(expr.left) is ast.BinOp:
        a, b_, c = expr.left.left, expr.left.right, expr.right
        for op in ops:
            yield ast.BinOp(left=a, op=type(expr.left.op)(),
                            right=ast.BinOp(left=b_, op=op(), right=c))
    if type(expr.right) is ast.BinOp:
        a, b_, c = expr.left, expr.right.left, expr.right.right
        for op in ops:
            yield ast.BinOp(left=ast.BinOp(left=a, op=op(), right=b_),
                            op=type(expr.right.op)(), right=c)


def alternatives(expr, names, regroup=False):
    # Prefer minimal edits, with deterministic ordering. The parser checks scope.
    yield from repair.mutations(expr, names, (0, 1, 2, 3))
    for n in ast.iter_child_nodes(expr):
        if isinstance(n, ast.expr):
            yield n
            yield ast.UnaryOp(op=ast.USub(), operand=n)
    for op in (ast.USub, ast.Not):
        yield ast.UnaryOp(op=op(), operand=expr)
    for name in names:
        yield ast.Name(id=name, ctx=ast.Load())
    for v in (0, 1, 2, 3, False, True):
        yield ast.Constant(value=v)
    if regroup:
        yield from grouped_alternatives(expr)


def check(parsed, spec):
    cases = []
    for c in spec['cases']:
        result = cr.evaluate(parsed, c['args'])
        expected = {'value': c['expected']}
        cases.append(dict(args=c['args'], expected=c['expected'], result=result,
                          passed=rr.matches(result, expected)))
    return dict(total=len(cases), passed=sum(c['passed'] for c in cases), cases=cases)


def replace_pair(source, first, second):
    # Apply rightmost edit first so the original byte offsets remain valid.
    edits = sorted((first, second), key=lambda item: (item[0].lineno, item[0].col_offset), reverse=True)
    if edits[0][0] is edits[1][0]:
        raise ValueError('Expected two distinct expression sites')
    for expr, text in edits:
        source = repair.replace_expression(source, expr, text)
    return source


def propose(source, examples, validation, *, limit=MAX_ATTEMPTS, pair_limit=0, expression_fallback=False, literal_loops=False, regroup=False):
    if type(limit) is not int or not 0 <= limit <= MAX_ATTEMPTS:
        raise ValueError('Candidate budget must be 0–512')
    if type(pair_limit) is not int or not 0 <= pair_limit <= MAX_PAIR_ATTEMPTS:
        raise ValueError('Pair budget must be 0–2048')
    if type(expression_fallback) is not bool:
        raise ValueError('Expression fallback must be boolean')
    if type(literal_loops) is not bool:
        raise ValueError('Loop mode must be boolean')
    if type(regroup) is not bool:
        raise ValueError('Regroup mode must be boolean')
    fit, held = map(b.validate_spec, (examples, validation))
    if fit['function'] != held['function']:
        raise ValueError('Suite function mismatch')
    params, stmts = baseline = cr.parse(source, fit['function'], literal_loops=literal_loops)
    if any(len(c['args']) != len(params) for s in (fit, held) for c in s['cases']):
        raise ValueError('Case arity mismatch')
    keys = lambda s: {json.dumps(c['args']) for c in s['cases']}
    if keys(fit) & keys(held):
        raise ValueError('Fit and held-out inputs must be disjoint')
    if literal_loops and ((limit + pair_limit + 2) * len(fit['cases']) + 2 * len(held['cases'])) * cr.statement_bound(stmts) > cr.MAX_DOMAIN_STEPS:
        raise ValueError('Loop construction exceeds combined statement budget')
    before = check(baseline, fit)
    out = dict(engine=VERSION, status='no_candidate', attempts=0, candidate=None,
               baseline_sha256=rr.sha(source), fit=fit, validation=held, before_fit=before,
               pair_attempts=0, pair_limit=pair_limit, edit_lines=[],
               before_validation=check(baseline, held), review_required=True, live_edits=0,
               fallback_requested=expression_fallback, fallback_status='not_attempted', literal_loops=literal_loops, regroup=regroup)
    if before['passed'] == before['total']:
        return dict(out, status='baseline_fits_search')
    names = sorted(set(params) | {n.id for s in stmts for n in ast.walk(s) if type(n) is ast.Name})
    seen = set()
    ranked = {}

    def finish(body, parsed, result, edits):
        # Exactly one selected candidate; never retry based on held-out results.
        final = check(parsed, held)
        return dict(out, status='validated_proposal' if final['passed']==final['total'] else 'validation_failed',
                    candidate=body, candidate_sha256=rr.sha(body), after_fit=result, after_validation=final,
                    edit_line=edits[0].lineno, edit_lines=sorted(e.lineno for e in edits), edit_count=len(edits),
                    diff=''.join(difflib.unified_diff(source.splitlines(True),body.splitlines(True),fromfile='baseline',tofile='proposal')))

    # Round-robin across sites so a long first expression cannot starve later ones.
    generators = [(e, iter(alternatives(e, names, regroup))) for e in sites(stmts)]
    while generators and out['attempts'] < limit:
        pending = []
        for expr, gen in generators:
            if out['attempts'] >= limit:
                break
            try: alt = next(gen)
            except StopIteration: continue
            pending.append((expr, gen))
            # Budget covers invalid/duplicate candidates as well as valid ones.
            out['attempts'] += 1
            text = ast.unparse(ast.fix_missing_locations(alt))
            body = repair.replace_expression(source, expr, text)
            if body == source or body in seen:
                continue
            seen.add(body)
            try: parsed = cr.parse(body, fit['function'], literal_loops=literal_loops)
            except b.Unsupported: continue
            result = check(parsed, fit)
            if result['passed'] == result['total']:
                return finish(body, parsed, result, [expr])
            if pair_limit:
                # Retain some low-scoring/neutral changes too: two edits can interact.
                # Ties prefer earlier, smaller mutations. No holdout input is used here.
                bucket = ranked.setdefault(id(expr), [])
                bucket.append((result['passed'], out['attempts'], expr, text))
                bucket.sort(key=lambda r: (-r[0], r[1]))
                del bucket[PER_SITE:]
        generators = pending
    if pair_limit:
        # Reserve each site's best candidates before globally filling the beam.
        # This avoids starving a site with weaker single-edit fitness.
        entries = sorted((r for bucket in ranked.values() for r in bucket[:2]),key=lambda r:(-r[0],r[1]))[:BEAM]
        selected = {r[1] for r in entries}
        extras = sorted((r for bucket in ranked.values() for r in bucket if r[1] not in selected),key=lambda r:(-r[0],r[1]))
        entries.extend(extras[:BEAM-len(entries)])
        pairs = [(a,z) for a,z in itertools.combinations(entries,2) if a[2] is not z[2]]
        pairs.sort(key=lambda p:(-p[0][0]-p[1][0],p[0][1]+p[1][1],p[0][1],p[1][1]))
        for a,z in pairs[:pair_limit]:
            out['pair_attempts'] += 1
            body = replace_pair(source,(a[2],a[3]),(z[2],z[3]))
            if body in seen:
                continue
            seen.add(body)
            try: parsed = cr.parse(body, fit['function'], literal_loops=literal_loops)
            except b.Unsupported: continue
            result = check(parsed, fit)
            if result['passed']==result['total']:
                return finish(body,parsed,result,[a[2],z[2]])
    # An optional pure-expression alternative for a straight-line calculation.
    # Preserve the original assignments and check the entire function; an earlier
    # arithmetic error must not be masked by replacing its final expression.
    # This never executes Python or modifies any file.
    if expression_fallback:
        if not (1 <= len(params) <= 3 and type(stmts[-1]) is ast.Return
                and all(type(s) is ast.Assign for s in stmts[:-1])):
            out['fallback_status'] = 'unsupported_shape'
            return out
        prompt = 'def ' + fit['function'] + '(' + ', '.join(params) + '):\n    return '
        result = synthesis.synthesize(prompt, fit, attempts=60000, states=8000, max_size=10)
        out['fallback_status'] = result['stop']
        out['fallback_attempts'] = result['attempted']
        if result['completion'] is not None:
            expr = stmts[-1].value
            body = repair.replace_expression(source, expr, result['completion'])
            try:
                parsed = cr.parse(body, fit['function'], literal_loops=literal_loops)
            except b.Unsupported:
                out['fallback_status'] = 'unsupported_candidate'
                return out
            checked = check(parsed, fit)
            if checked['passed'] == checked['total']:
                out['fallback_status'] = 'fit_found'
                return finish(body, parsed, checked, [expr])
            out['fallback_status'] = 'whole_function_mismatch'
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['calculation-propose'])
    p.add_argument('source');p.add_argument('examples');p.add_argument('validation')
    p.add_argument('--limit',type=int,default=MAX_ATTEMPTS)
    p.add_argument('--pair-limit',type=int,default=0,help='Opt-in bounded two-site arithmetic candidate search')
    p.add_argument('--expression-fallback',action='store_true',help='Optional bounded final-expression synthesis for straight-line scalar calculations')
    p.add_argument('--literal-loops',action='store_true',help='Opt-in fixed-range calculation construction')
    p.add_argument('--regroup',action='store_true',help='Opt-in three-term arithmetic regrouping')
    a=p.parse_args()
    print(json.dumps(propose(rr.load(a.source),b.load_spec(a.examples),b.load_spec(a.validation),limit=a.limit,pair_limit=a.pair_limit,expression_fallback=a.expression_fallback,literal_loops=a.literal_loops,regroup=a.regroup),indent=2))

if __name__=='__main__':main()
