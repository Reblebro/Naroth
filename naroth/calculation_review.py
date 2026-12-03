"""Read-only finite-domain review of standalone, straight-line/branching calculations.
No Python execution, imports, external calls, project edits or deployment.
Opt-in literal-range loops are interpreted with strict static bounds.
"""
import argparse
import ast
import itertools
import json
import behavior as b
import repair_review as rr

VERSION = 'local-calculation-review-v2'
LOOP_VERSION = 'literal-loop-review-v2'
MAX_ITERATIONS = 32
MAX_STATEMENT_STEPS = 512
MAX_DOMAIN_STEPS = 2_000_000
MAX_LOCALS = 16
MAX_NODES = 256


def literal_range(node):
    # This is a grammar token, not a callable resolved from user code.
    if (type(node) is not ast.Call or type(node.func) is not ast.Name
            or node.func.id != 'range' or node.keywords or not 1 <= len(node.args) <= 3):
        raise b.Unsupported('Expected literal range(start, stop, step)')
    values = []
    for arg in node.args:
        sign = 1
        if type(arg) is ast.UnaryOp and type(arg.op) is ast.USub:
            sign, arg = -1, arg.operand
        if type(arg) is not ast.Constant or type(arg.value) is not int:
            raise b.Unsupported('Range arguments must be integer literals')
        v = sign * arg.value
        if not -1024 <= v <= 1024:
            raise b.Unsupported('Range literal outside supported bounds')
        values.append(v)
    try:
        r = range(*values)
    except ValueError as e:
        raise b.Unsupported('Invalid literal range') from e
    if len(r) > MAX_ITERATIONS:
        raise b.Unsupported('Range exceeds 32 iterations')
    return r


def statement_bound(stmts):
    total = 0
    for s in stmts:
        total += 1
        if type(s) is ast.If:
            total += max(statement_bound(s.body), statement_bound(s.orelse))
        elif type(s) is ast.For:
            total += len(literal_range(s.iter)) * statement_bound(s.body)
    return total


def parse(body, name, *, literal_loops=False):
    if len(body.encode('utf-8')) > 65536:
        raise b.Unsupported('Source too large')
    try:
        tree = ast.parse(body, type_comments=True)
    except (SyntaxError, ValueError, RecursionError) as e:
        raise b.Unsupported('Invalid source') from e
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise b.Unsupported('AST exceeds node limit')
    if len(tree.body) != 1 or type(tree.body[0]) is not ast.FunctionDef:
        raise b.Unsupported('Expected one standalone calculation')
    f = tree.body[0]
    # Reuse the established strict signature and scalar-expression validation.
    header = ast.FunctionDef(name=f.name, args=f.args, body=[ast.Return(value=ast.Constant(value=0))],
                             decorator_list=f.decorator_list, returns=f.returns, type_comment=f.type_comment)
    if getattr(f, 'type_params', []) or f.type_comment or any(a.type_comment for a in f.args.args):
        raise b.Unsupported('Unsupported function metadata')
    params, _ = b.parse_function(ast.unparse(ast.fix_missing_locations(header)), name)
    names = set(params)
    if literal_loops and ('range' in names or name == 'range'):
        raise b.Unsupported('Range binding is reserved in loop mode')
    locals_seen = set()
    def expression(node, defined):
        if len(defined) > 16:
            raise b.Unsupported('Too many parameters and locals')
        b.parse_function('def check(' + ','.join(sorted(defined)) + '):\n    return ' + ast.unparse(node), 'check')
    def block(stmts, defined, in_loop=False):
        defined = set(defined)
        terminated = False
        for s in stmts:
            if terminated:
                raise b.Unsupported('Unreachable statement')
            if type(s) is ast.Assign and len(s.targets) == 1 and type(s.targets[0]) is ast.Name and not s.type_comment:
                expression(s.value, defined)
                target = s.targets[0].id
                if target == '__debug__':
                    raise b.Unsupported('Invalid Python binding: __debug__')
                if literal_loops and target == 'range':
                    raise b.Unsupported('Range binding is reserved in loop mode')
                locals_seen.add(target)
                if len(locals_seen | names) > MAX_LOCALS:
                    raise b.Unsupported('Local limit')
                defined.add(target)
            elif type(s) is ast.If:
                expression(s.test, defined)
                left, lret = block(s.body, defined, in_loop)
                right, rret = block(s.orelse, defined, in_loop)
                terminated = lret and rret
                defined = right if lret else left if rret else left & right
            elif literal_loops and type(s) is ast.For:
                if in_loop or s.orelse or s.type_comment or type(s.target) is not ast.Name or s.target.id in ('range', '__debug__'):
                    raise b.Unsupported('Unsupported loop shape')
                literal_range(s.iter)
                locals_seen.add(s.target.id)
                if len(locals_seen | names) > MAX_LOCALS:
                    raise b.Unsupported('Local limit')
                # Conservatively do not introduce new definitely assigned names
                # after the loop, including its index (the range might be empty).
                block(s.body, defined | {s.target.id}, True)
            elif type(s) is ast.Return and s.value is not None:
                expression(s.value, defined)
                terminated = True
            else:
                raise b.Unsupported('Unsupported statement: ' + type(s).__name__)
        return defined, terminated
    if not block(f.body, names)[1]:
        raise b.Unsupported('Every path must return a scalar')
    if literal_loops and statement_bound(f.body) > MAX_STATEMENT_STEPS:
        raise b.Unsupported('Calculation exceeds static statement budget')
    return params, f.body


def evaluate(parsed, args):
    params, statements = parsed
    if len(params) != len(args):
        raise ValueError('Arity mismatch')
    env = dict(zip(params, map(b.scalar, args)))
    def walk(stmts):
        for s in stmts:
            if type(s) is ast.Assign:
                env[s.targets[0].id] = b.interpret(s.value, env)
            elif type(s) is ast.If:
                returned, value = walk(s.body if b.interpret(s.test, env) else s.orelse)
                if returned:
                    return True, value
            elif type(s) is ast.For:
                for value in literal_range(s.iter):
                    env[s.target.id] = value
                    returned, result = walk(s.body)
                    if returned:
                        return True, result
            elif type(s) is ast.Return:
                return True, b.interpret(s.value, env)
        return False, None
    try:
        returned, value = walk(statements)
        if not returned:
            raise ValueError('No return')
        return {'value': b.scalar(value)}
    except (ArithmeticError, ValueError, RecursionError) as e:
        return {'error': type(e).__name__}


def review(baseline, candidate, reference, function, axes, *, literal_loops=False):
    parsed = [parse(body, function, literal_loops=literal_loops) for body in (baseline, candidate, reference)]
    arity = len(parsed[0][0])
    if any(len(p[0]) != arity for p in parsed):
        raise ValueError('Function arities differ')
    axes = rr.domain_axes(axes, arity)
    if literal_loops:
        import math
        if math.prod(map(len, axes)) * sum(statement_bound(p[1]) for p in parsed) > MAX_DOMAIN_STEPS:
            raise ValueError('Combined domain and statement budget exceeded')
    counts = dict(total=0, reference_errors=0, baseline_pass=0, candidate_pass=0,
                  improvements=0, regressions=0, baseline_errors=0, candidate_errors=0)
    failures = []
    for args in itertools.product(*axes):
        before, after, expected = [evaluate(p, args) for p in parsed]
        old, new = rr.matches(before, expected), rr.matches(after, expected)
        counts['total'] += 1
        counts['reference_errors'] += int('error' in expected)
        counts['baseline_errors'] += int('error' in before)
        counts['candidate_errors'] += int('error' in after)
        counts['baseline_pass'] += old
        counts['candidate_pass'] += new
        counts['improvements'] += int(new and not old)
        counts['regressions'] += int(old and not new)
        if not new and len(failures) < 16:
            failures.append(dict(args=list(args), baseline=before, candidate=after, reference=expected))
    status = ('reference_invalid' if counts['reference_errors'] else
              'domain_mismatch' if counts['candidate_pass'] != counts['total'] else
              'domain_matched' if counts['improvements'] else 'no_observed_improvement')
    return dict(engine=LOOP_VERSION if literal_loops else VERSION, status=status, function=function, axes=axes, counts=counts,
                counterexamples=failures, counterexamples_truncated=counts['total']-counts['candidate_pass']>len(failures),
                sha256={k:rr.sha(v) for k,v in zip(('baseline','candidate','reference'),(baseline,candidate,reference))},
                review_required=True, live_edits=0, scope=__doc__)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['calculation-review'])
    for field in ('baseline','candidate','reference','domain'):
        p.add_argument(field)
    p.add_argument('--literal-loops', action='store_true', help='Opt-in bounded literal range review')
    a=p.parse_args()
    spec=json.loads(rr.load(a.domain),object_pairs_hook=b.unique_pairs)
    if type(spec) is not dict or set(spec)!={'function','axes'}:
        raise ValueError('Specify function and axes')
    print(json.dumps(review(*(rr.load(getattr(a,k)) for k in ('baseline','candidate','reference')),**spec,literal_loops=a.literal_loops),indent=2))

if __name__=='__main__':main()
