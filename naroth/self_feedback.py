"""Local, user-initiated review annotations. No code application or execution."""
import argparse
import json
from pathlib import Path
import behavior
import self_handoff as handoff
import self_plan as sp
import settings
import topics

TOPIC = 'External maintenance review notes'
MAX_JSON = 512000
SCOPE = 'Unverified external review annotations only. Not test results, instructions, approval, or authorization.'


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return sp.digest(canonical(value))


def ticket(path, plan, symbol, max_tests=8):
    if type(plan) is not int or plan < 1 or type(symbol) is not str or not symbol or len(symbol)>256:
        raise ValueError('Invalid plan or symbol')
    result = dict(kind='maintenance-review-ticket-v1', max_tests=max_tests,
                  handoff=handoff.export(path, plan, symbol, max_tests=max_tests))
    result['fingerprint'] = fingerprint(result)
    return result


def check(path, issued, reply):
    if type(issued) is not dict or set(issued) != {'kind','max_tests','handoff','fingerprint'}:
        raise ValueError('Invalid review ticket')
    h = issued['handoff']
    if type(h) is not dict or type(h.get('target')) is not dict:
        raise ValueError('Invalid ticket handoff')
    # Reconstruct from trusted local archived source, not from the received excerpts.
    expected = ticket(path, h.get('plan'), h['target'].get('symbol'), issued['max_tests'])
    if canonical(expected) != canonical(issued):
        raise ValueError('Ticket does not match local archived evidence')
    if type(reply) is not dict or set(reply) != {'kind','ticket','notes'}:
        raise ValueError('Invalid feedback fields')
    if reply['kind'] != 'maintenance-review-notes-v1' or reply['ticket'] != expected['fingerprint']:
        raise ValueError('Feedback refers to another ticket')
    notes = reply['notes']
    if type(notes) is not list or not 1 <= len(notes) <= 32:
        raise ValueError('Expected 1–32 notes')
    excerpts = {(x['file'],x['symbol']):x for x in [h['target']]+h['test_excerpts']}
    seen=set(); validated=[]
    for n in notes:
        if type(n) is not dict or set(n) != {'file','symbol','excerpt_sha256','first_line','last_line','category','text'}:
            raise ValueError('Invalid note fields')
        if any(type(n[k]) is not str for k in ('file','symbol','excerpt_sha256','category','text')):
            raise ValueError('Expected text fields')
        anchor = excerpts.get((n['file'],n['symbol']))
        if not anchor or n['excerpt_sha256'] != anchor['excerpt_sha256']:
            raise ValueError('Unknown or changed excerpt')
        lo, hi = n['first_line'], n['last_line']
        if type(lo) is not int or type(hi) is not int or not anchor['first_line'] <= lo <= hi <= anchor['last_line']:
            raise ValueError('Note outside archived excerpt')
        if n['category'] not in ('observation','question','recommendation') or not n['text'].strip() or len(n['text'].encode())>2048:
            raise ValueError('Invalid note category or length')
        if any(ord(c)<32 and c not in '\n\t' for c in n['text']):
            raise ValueError('Invalid control character')
        key=canonical(n)
        if key in seen: raise ValueError('Duplicate note')
        seen.add(key)
        validated.append(dict(n, revision=anchor['revision'], file_sha256=anchor['file_sha256']))
    return dict(kind='maintenance-feedback-review-v1',ticket=expected['fingerprint'],plan=h['plan'],notes=validated,
                status='anchors_matched',claims_verified=False,tests_executed=0,live_edits=0,scope=SCOPE)


def archive(path, issued, reply):
    result=check(path,issued,reply)
    body=canonical(result); title='External review notes '+fingerprint(result)
    with topics.dbopen(path,True) as db:
        db.execute('INSERT OR IGNORE INTO topics(name) VALUES(?)',(TOPIC,))
        tid=topics.name_id(db,TOPIC)
        digest=topics.put_blob(db,body)
        db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('design',title,digest))
        kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('design',title,digest)).fetchone()[0]
        created=db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(tid,kid)).rowcount==1
        for revision in sorted({n['revision'] for n in result['notes']}):
            db.execute('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',(kid,revision))
        if created:
            topics.checkpoint_in_transaction(db,tid,'Archived unverified review notes '+str(kid),'Review claims independently; no automatic action.')
    return dict(result,knowledge=kid,created=created)


def load(path):
    with open(path,'rb') as f: raw=f.read(MAX_JSON+1)
    if len(raw)>MAX_JSON: raise ValueError('Review document exceeds size limit')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=behavior.unique_pairs)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    sub=p.add_subparsers(dest='command',required=True)
    t=sub.add_parser('self-feedback-ticket');t.add_argument('plan',type=int);t.add_argument('symbol');t.add_argument('--max-tests',type=int,default=8)
    for name in ('self-feedback-check','self-feedback-archive'):
        c=sub.add_parser(name);c.add_argument('ticket');c.add_argument('reply')
    a=p.parse_args()
    if a.command=='self-feedback-ticket': result=ticket(a.db,a.plan,a.symbol,a.max_tests)
    else: result=(archive if a.command=='self-feedback-archive' else check)(a.db,load(a.ticket),load(a.reply))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
