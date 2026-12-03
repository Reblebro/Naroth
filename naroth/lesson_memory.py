"""Persistent, exact-exercise arithmetic lessons and review-only proposal records.
Never executes source code, changes project files, or installs proposals.
"""
import argparse
import itertools
import json
from pathlib import Path
import arithmetic_lessons as lessons
import behavior
import repair_review as rr
import settings
import topics
import synthesis

ENGINE = 'arithmetic-lesson-memory-v1'
TOPIC = 'Arithmetic exercise lessons'

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'))


def exercise_identity(source, reference, seed, learning_axes, rounds):
    if type(rounds) is not int or not 1 <= rounds <= lessons.MAX_ROUNDS:
        raise ValueError('Invalid round budget')
    seed = behavior.validate_spec(seed)
    fn = seed['function']
    params, _ = behavior.parse_function(source, fn)
    ref = behavior.parse_function(reference, fn)
    if len(ref[0]) != len(params):
        raise ValueError('Reference arity mismatch')
    axes = rr.domain_axes(learning_axes, len(params))
    if any(len(c['args']) != len(params) for c in seed['cases']):
        raise ValueError('Seed arity mismatch')
    return dict(engine=ENGINE,teacher=lessons.VERSION,source_sha256=rr.sha(source),
                reference_sha256=rr.sha(reference),seed=seed,learning_axes=axes,rounds=rounds)


def verified_suite(identity, suite, reference):
    suite = behavior.validate_spec(suite)
    seed=identity['seed']; fn=seed['function']
    if suite['function'] != fn:
        raise ValueError('Lesson function mismatch')
    ref=behavior.parse_function(reference,fn)
    seed_keys={synthesis.typed(c['args']) for c in seed['cases']}
    allowed=seed_keys | {synthesis.typed(x) for x in itertools.product(*identity['learning_axes'])}
    keys={synthesis.typed(c['args']) for c in suite['cases']}
    if not seed_keys <= keys <= allowed:
        raise ValueError('Lesson inputs outside recorded learning scope')
    expected=lessons.examples_for(ref,[c['args'] for c in suite['cases']])
    if canonical(expected)!=canonical(suite['cases']):
        raise ValueError('Archived lesson conflicts with supplied reference')
    return suite


def find(path, identity, reference):
    title='Arithmetic lesson '+rr.sha(canonical(identity))
    with topics.dbopen(path) as db:
        rows=db.execute('''SELECT k.id,k.digest,b.body FROM knowledge k JOIN blobs b ON k.digest=b.digest
          JOIN topic_knowledge tk ON tk.knowledge=k.id JOIN topics t ON t.id=tk.topic
          WHERE t.name=? AND k.kind='procedure' AND k.title=? ORDER BY k.id''',(TOPIC,title)).fetchall()
    if not rows:return None
    if len(rows)!=1:raise ValueError('Ambiguous lesson archive; review required')
    kid,digest,body=rows[0]
    if rr.sha(body)!=digest:raise ValueError('Lesson archive digest mismatch')
    data=json.loads(body,object_pairs_hook=behavior.unique_pairs)
    if canonical(data['identity'])!=canonical(identity):raise ValueError('Lesson identity mismatch')
    if set(data) not in ({'identity','suite'}, {'identity','suite','candidate'}):
        raise ValueError('Invalid archived lesson fields')
    candidate=data.get('candidate')
    if 'candidate' in data and (type(candidate) is not str or not candidate):
        raise ValueError('Invalid archived candidate')
    return kid,verified_suite(identity,data['suite'],reference),candidate


def remember(path, identity, suite, reference, candidate=None):
    suite=verified_suite(identity,suite,reference)
    record=dict(identity=identity,suite=suite)
    if candidate is not None:
        # Only the learning-stage candidate is stored, never a final verdict.
        if type(candidate) is not str or behavior.evaluate(candidate,suite)['status']!='pass':
            raise ValueError('Candidate does not match archived lesson')
        record['candidate']=candidate
    body=canonical(record)
    title='Arithmetic lesson '+rr.sha(canonical(identity))
    # Atomic publication and checkpoint. An identical lesson is reused, not duplicated.
    with topics.dbopen(path,True) as db:
        db.execute('INSERT OR IGNORE INTO topics(name) VALUES(?)',(TOPIC,))
        tid=topics.name_id(db,TOPIC)
        rows=db.execute('''SELECT k.id,k.digest,b.body FROM knowledge k JOIN topic_knowledge tk ON tk.knowledge=k.id
          JOIN blobs b ON b.digest=k.digest WHERE tk.topic=? AND k.kind='procedure' AND k.title=?''',(tid,title)).fetchall()
        if rows:
            if len(rows)!=1 or rows[0][1]!=rr.sha(body) or rows[0][2]!=body:
                raise ValueError('Conflicting lesson archive; review required')
            return rows[0][0],False
        digest=topics.put_blob(db,body)
        db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('procedure',title,digest))
        kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('procedure',title,digest)).fetchone()[0]
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(tid,kid))
        topics.checkpoint_in_transaction(db,tid,'Saved arithmetic learning examples '+str(kid),'Review proposals separately; never deploy automatically.')
        return kid,True


def run(path,source,reference,seed,learning_axes,final_axes,*,rounds=4):
    identity=exercise_identity(source,reference,seed,learning_axes,rounds)
    archived=find(path,identity,reference)
    active=archived[1] if archived else identity['seed']
    cached=archived[2] if archived else None
    report=lessons.teach(source,reference,active,identity['learning_axes'],final_axes,rounds=rounds,remembered_candidate=cached)
    # Learn only from the working domain, not from the final evaluation.
    kid=archived[0] if archived else None; created=False
    if not archived and report['status']=='learning_matched':
        kid,created=remember(path,identity,report['learned_suite'],reference,report['candidate'])
    review=report['final_review']
    proposal=None
    if report['status']=='learning_matched' and review and review['status']=='domain_matched':
        # The report was freshly computed by teach(), including the final check.
        # Never use an archived verdict or repeat the same verification needlessly.
        verified=review
        proposal=dict(kind='arithmetic-review-proposal-v1',identity=identity,review=verified,
                      lesson_id=kid,review_required=True,live_edits=0,
                      scope='Standalone arithmetic exercise only. Finite-domain evidence; no integration or execution.')
        proposal['fingerprint']=rr.sha(canonical(proposal))
    return dict(engine=ENGINE,lesson_id=kid,memory_hit=archived is not None,lesson_created=created,
                report=report,proposal=proposal,candidate_memory_hit=cached is not None,live_edits=0,review_required=True)


def check_proposal(proposal,source,reference,final_axes):
    """Revalidate a detached review package against independently supplied inputs."""
    if type(proposal) is not dict or set(proposal)!={'kind','identity','review','lesson_id','review_required','live_edits','scope','fingerprint'}:
        raise ValueError('Invalid review package')
    if proposal['kind']!='arithmetic-review-proposal-v1' or proposal['review_required'] is not True or type(proposal['live_edits']) is not int or proposal['live_edits']!=0:
        raise ValueError('Invalid review scope')
    payload={k:v for k,v in proposal.items() if k!='fingerprint'}
    if rr.sha(canonical(payload))!=proposal['fingerprint']:
        raise ValueError('Proposal fingerprint mismatch')
    ident=proposal['identity']
    actual=exercise_identity(source,reference,ident['seed'],ident['learning_axes'],ident['rounds'])
    if canonical(actual)!=canonical(ident):raise ValueError('Source, reference, or exercise identity changed')
    fn=actual['seed']['function']; candidate=proposal['review']['sources']['candidate']
    final=rr.domain_axes(final_axes,len(behavior.parse_function(source,fn)[0]))
    learn={synthesis.typed(x) for x in itertools.product(*actual['learning_axes'])}
    seed={synthesis.typed(c['args']) for c in actual['seed']['cases']}
    if any(synthesis.typed(x) in learn|seed for x in itertools.product(*final)):
        raise ValueError('Final inputs overlap learning or seed inputs')
    if behavior.evaluate(candidate,actual['seed'])['status']!='pass':raise ValueError('Candidate fails seed checks')
    learning=rr.review(source,candidate,reference,fn,actual['learning_axes'])
    if learning['counts']['candidate_pass']!=learning['counts']['total']:raise ValueError('Candidate fails working-domain checks')
    verified=rr.review(source,candidate,reference,fn,final)
    if canonical(verified)!=canonical(proposal['review']) or verified['status']!='domain_matched':
        raise ValueError('Review evidence could not be reproduced')
    return dict(status='review_reproduced',fingerprint=proposal['fingerprint'],counts=verified['counts'],review_required=True,live_edits=0,
                scope='Finite arithmetic review only; fingerprint is not a signature, approval or authorization.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('arithmetic-learn');a.add_argument('source');a.add_argument('reference');a.add_argument('seed');a.add_argument('domains');a.add_argument('--rounds',type=int,default=4)
    c=sub.add_parser('arithmetic-proposal-check');c.add_argument('proposal');c.add_argument('source');c.add_argument('reference');c.add_argument('domains')
    a=p.parse_args()
    domains=json.loads(rr.load(a.domains),object_pairs_hook=behavior.unique_pairs)
    if type(domains) is not dict or set(domains)!={'learning_axes','final_axes'}:
        raise ValueError('Specify learning_axes and final_axes')
    if a.command=='arithmetic-learn':
        result=run(a.db,rr.load(a.source),rr.load(a.reference),behavior.load_spec(a.seed),**domains,rounds=a.rounds)
    else:
        proposal=json.loads(rr.load(a.proposal),object_pairs_hook=behavior.unique_pairs)
        if canonical(domains['learning_axes'])!=canonical(proposal['identity']['learning_axes']):raise ValueError('Learning domain mismatch')
        result=check_proposal(proposal,rr.load(a.source),rr.load(a.reference),domains['final_axes'])
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
