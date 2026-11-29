"""Bounded arithmetic exercise tutoring with counterexamples and a disjoint final check.
Produces review reports only. No project edits, code execution, or deployment.
"""
import argparse
import itertools
import json
import ast
import behavior
import repair
import repair_review as rr
import synthesis

VERSION = 'arithmetic-lessons-v1'
MAX_ROUNDS = 6
MAX_NEW = 12


def examples_for(parsed, args_list):
    p, e = parsed
    rows = []
    for args in args_list:
        r = rr.evaluate(p, e, args)
        if 'error' in r:
            raise ValueError('Reference undefined on specified inputs')
        rows.append({'args': list(args), 'expected': r['value']})
    return rows


def fit_candidate(source, function, cases, constants):
    spec = {'function': function, 'cases': cases}
    if behavior.evaluate(source, spec)['status'] == 'pass':
        return source, 'reuse', 0
    params, expr = behavior.parse_function(source, function)
    for i, alt in enumerate(itertools.islice(repair.mutations(expr, params, constants), 256), 1):
        body = repair.replace_expression(source, expr, ast.unparse(alt))
        if behavior.evaluate(body, spec)['status'] == 'pass':
            return body, 'local_mutation', i
    prompt = 'def ' + function + '(' + ', '.join(params) + '):\n    return '
    result = synthesis.synthesize(prompt, spec, constants=constants)
    if result['completion'] is None:
        return None, 'no_candidate', result['attempted']
    body = repair.replace_expression(source, expr, result['completion'])
    if behavior.evaluate(body, spec)['status'] != 'pass':
        raise RuntimeError('Candidate failed fit check')
    return body, 'synthesis', result['attempted']


def teach(source, reference, seed, learning_axes, final_axes, *, rounds=4, constants=(0,1,2,3), remembered_candidate=None):
    if type(rounds) is not int or not 1 <= rounds <= MAX_ROUNDS:
        raise ValueError('Rounds must be 1–6')
    seed = behavior.validate_spec(seed)
    function = seed['function']
    params, _ = behavior.parse_function(source, function)
    ref = behavior.parse_function(reference, function)
    if len(ref[0]) != len(params):
        raise ValueError('Reference arity mismatch')
    prompt = 'def ' + function + '(' + ', '.join(params) + '):\n    return '
    _, _, _, constants = synthesis.check_inputs(prompt, seed, None, constants, 60000, 8000, 10)
    learn = list(itertools.product(*rr.domain_axes(learning_axes, len(params))))
    final = list(itertools.product(*rr.domain_axes(final_axes, len(params))))
    key = synthesis.typed
    final_keys = {key(x) for x in final}
    if final_keys.intersection(key(x) for x in learn) or final_keys.intersection(key(c['args']) for c in seed['cases']):
        raise ValueError('Final inputs must be disjoint from seed and learning domain')
    cases = list(seed['cases'])
    expected_seed = examples_for(ref, [c['args'] for c in cases])
    if any(type(c['expected']) is not type(r['expected']) or c['expected'] != r['expected'] for c,r in zip(cases, expected_seed)):
        raise ValueError('Seed expectations disagree with reference')
    learning = examples_for(ref, learn)
    current = source
    history = []
    candidate = None
    status = 'round_limit'
    for index in range(rounds):
        if remembered_candidate is not None:
            # Memory is a proposal, not a verdict. Recheck all working examples
            # and the entire learning domain before producing final evidence.
            remembered_params, _ = behavior.parse_function(remembered_candidate, function)
            if remembered_params != params or behavior.evaluate(remembered_candidate, {'function':function,'cases':cases})['status'] != 'pass':
                raise ValueError('Remembered candidate fails signature or fit checks')
            candidate, method, attempts = remembered_candidate, 'remembered_candidate', 0
        else:
            candidate, method, attempts = fit_candidate(current, function, cases, constants)
        entry = dict(round=index+1, method=method, attempts=attempts, fit_count=len(cases), candidate=candidate)
        history.append(entry)
        if candidate is None:
            status = 'no_candidate'; break
        parsed = behavior.parse_function(candidate, function)
        bad = [c for c in learning if not rr.matches(rr.evaluate(*parsed,c['args']), {'value':c['expected']})]
        entry['learning_failures'] = len(bad)
        entry['learning_total'] = len(learning)
        if not bad:
            status = 'learning_matched'; break
        if remembered_candidate is not None:
            raise ValueError('Remembered candidate fails fresh learning-domain check')
        if index+1 == rounds:
            break
        known = {key(c['args']) for c in cases}
        unseen = [c for c in bad if key(c['args']) not in known]
        n = min(MAX_NEW, behavior.MAX_CASES-len(cases),len(unseen))
        if not n:
            status = 'case_limit'; break
        # Spread counterexamples through the ordered input domain.
        chosen = [unseen[i*len(unseen)//n] for i in range(n)]
        entry['new_examples'] = chosen
        cases.extend(chosen)
        current = candidate
    # Final domain is not queried during candidate selection or used for retries.
    final_report = rr.review(source,candidate,reference,function,final_axes) if candidate is not None else None
    return dict(engine=VERSION, status=status, review_required=True, live_edits=0,
                scope='Standalone arithmetic exercises only. Learned examples guide later rounds; final domain is separate, checked once. No deployment or proof outside specified domains.',
                source_sha256=rr.sha(source), reference_sha256=rr.sha(reference), seed=seed,
                learning_axes=learning_axes, final_axes=final_axes, rounds=history,
                learned_suite={'function':function,'cases':cases}, candidate=candidate, final_review=final_report)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['arithmetic-lesson'])
    p.add_argument('source');p.add_argument('reference');p.add_argument('seed');p.add_argument('domains')
    p.add_argument('--rounds',type=int,default=4)
    a=p.parse_args()
    domains=json.loads(rr.load(a.domains),object_pairs_hook=behavior.unique_pairs)
    if type(domains) is not dict or set(domains)!={'learning_axes','final_axes'}:
        raise ValueError('Specify learning_axes and final_axes')
    report=teach(rr.load(a.source),rr.load(a.reference),behavior.load_spec(a.seed),**domains,rounds=a.rounds)
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
