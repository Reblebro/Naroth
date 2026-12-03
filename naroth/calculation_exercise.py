"""Detached educational arithmetic repair report. Explicit examples and independent
reference, no project traversal, source execution, live changes or deployment.
"""
import argparse
import itertools
import json
import behavior as b
import calculation_construct as cc
import calculation_review as cr
import repair_review as rr


def exercise(source, fit, held, reference, axes, *, literal_loops=False, limit=512, pair_limit=0, regroup=False):
    fit, held = b.validate_spec(fit), b.validate_spec(held)
    if fit['function'] != held['function']:
        raise ValueError('Suite function mismatch')
    function = fit['function']
    base = cr.parse(source, function, literal_loops=literal_loops)
    ref = cr.parse(reference, function, literal_loops=literal_loops)
    if len(ref[0]) != len(base[0]):
        raise ValueError('Reference arity mismatch')
    axes = rr.domain_axes(axes, len(base[0]))
    key = lambda x: tuple((type(v),v) for v in x)
    final_keys = {key(x) for x in itertools.product(*axes)}
    if any(key(c['args']) in final_keys for suite in (fit, held) for c in suite['cases']):
        raise ValueError('Final domain must be disjoint from both suites')
    proposal = cc.propose(source, fit, held, literal_loops=literal_loops, limit=limit, pair_limit=pair_limit, regroup=regroup)
    report = dict(engine='detached-calculation-exercise-v1',status=proposal['status'],proposal=proposal,final_review=None,
                  reference_sha256=rr.sha(reference),final_axes=axes,review_required=True,live_edits=0)
    if proposal['status'] != 'validated_proposal':
        return report
    # Reference is never passed to the constructor. Check supplied examples only
    # after selection, and never retry after a held-out or final failure.
    for suite in (fit, held):
        if any(not rr.matches(cr.evaluate(ref,c['args']),{'value':c['expected']}) for c in suite['cases']):
            return dict(report,status='reference_example_mismatch')
    final = cr.review(source,proposal['candidate'],reference,function,axes,literal_loops=literal_loops)
    return dict(report,status=final['status'],final_review=final)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['calculation-exercise'])
    for name in ('source','fit','held','reference','domain'):p.add_argument(name)
    p.add_argument('--literal-loops',action='store_true')
    p.add_argument('--limit',type=int,default=512)
    p.add_argument('--pair-limit',type=int,default=0)
    p.add_argument('--regroup',action='store_true')
    a=p.parse_args()
    axes=json.loads(rr.load(a.domain),object_pairs_hook=b.unique_pairs)
    print(json.dumps(exercise(rr.load(a.source),b.load_spec(a.fit),b.load_spec(a.held),rr.load(a.reference),axes,literal_loops=a.literal_loops,limit=a.limit,pair_limit=a.pair_limit,regroup=a.regroup),indent=2))

if __name__=='__main__':main()
