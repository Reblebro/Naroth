"""Read-only maintainability review of Seth's computational modules.
No candidate execution, source edits, permission changes, or automatic upgrades.
"""
import argparse
import ast
import hashlib
import json
import os
import stat
import sys
from pathlib import Path
import settings
import topics

ROOT = Path(__file__).resolve().parent
MODULES = ('native.py', 'fast_decode.py', 'batch_decode.py', 'balanced.py',
           'grounded.py', 'waypoints.py', 'runtime_profile.py', 'hardware.py')
ENGINE = 'self-review-v1:' + sys.implementation.name + ':' + '.'.join(map(str, sys.version_info[:3]))
TOPIC = 'Seth · Computational development'
LIMIT = 256 * 1024
BRANCHES = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler,
            ast.Match, ast.comprehension, ast.BoolOp)


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS self_analysis_v12(
        digest TEXT NOT NULL REFERENCES blobs(digest), engine TEXT NOT NULL,
        report TEXT NOT NULL REFERENCES blobs(digest), PRIMARY KEY(digest,engine));
    CREATE TABLE IF NOT EXISTS self_audits_v12(
        id INTEGER PRIMARY KEY, root TEXT NOT NULL, engine TEXT NOT NULL,
        snapshot TEXT NOT NULL REFERENCES blobs(digest),
        knowledge INTEGER NOT NULL REFERENCES knowledge(id),
        checkpoint INTEGER NOT NULL REFERENCES topic_checkpoints(id),
        created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX IF NOT EXISTS self_audits_root_v12 ON self_audits_v12(root,engine,id);
    CREATE TABLE IF NOT EXISTS self_reviews_v12(
        id INTEGER PRIMARY KEY, audit INTEGER NOT NULL REFERENCES self_audits_v12(id),
        revision INTEGER NOT NULL REFERENCES revisions(id), line INTEGER NOT NULL,
        decision TEXT NOT NULL, knowledge INTEGER NOT NULL REFERENCES knowledge(id),
        checkpoint INTEGER NOT NULL REFERENCES topic_checkpoints(id),
        created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX IF NOT EXISTS self_reviews_audit_v12 ON self_reviews_v12(audit,id);
    ''')


def read_module(root, name):
    # Only fixed top-level computational source modules. Never follow a symlink.
    try:
        fd = os.open(root / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                return None, 'not a regular file'
            raw = f.read(LIMIT + 1)
        if len(raw) > LIMIT or b'\0' in raw:
            return None, 'unsupported or oversized source'
        return raw.decode('utf-8'), None
    except (OSError, UnicodeError):
        return None, 'missing or unreadable source'


def analyze(body):
    """Metrics are heuristic inspection cues, not correctness or speed scores."""
    try:
        tree = ast.parse(body)
    except (SyntaxError, ValueError, RecursionError) as e:
        return {'parse_error': str(getattr(e, 'msg', e)), 'functions': [], 'lines': len(body.splitlines())}
    found = []
    def walk(node, prefix=''):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            if not isinstance(node, ast.ClassDef):
                # Do not double-count branches of nested functions/classes.
                def local_nodes(n):
                    for child in ast.iter_child_nodes(n):
                        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                            continue
                        yield child
                        yield from local_nodes(child)
                nodes = [n for stmt in node.body for n in ([stmt] + list(local_nodes(stmt)))
                         if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
                found.append({'name': name, 'line': node.lineno,
                              'lines': node.end_lineno-node.lineno+1,
                              'branch_nodes': sum(isinstance(n, BRANCHES) for n in nodes)})
            prefix = name + '.'
        for child in ast.iter_child_nodes(node):
            walk(child, prefix)
    walk(tree)
    return {'parse_error': None, 'functions': found, 'lines': len(body.splitlines())}


def report_for(db, digest, body):
    row = db.execute('SELECT b.body FROM self_analysis_v12 a JOIN blobs b ON b.digest=a.report WHERE a.digest=? AND a.engine=?', (digest,ENGINE)).fetchone()
    if row:
        return json.loads(row[0]), True
    report = analyze(body)
    result = topics.put_blob(db, encode(report))
    db.execute('INSERT INTO self_analysis_v12 VALUES(?,?,?)', (digest,ENGINE,result))
    return report, False


def get_row(db, audit_id):
    row = db.execute('SELECT a.id,a.root,a.engine,a.knowledge,a.checkpoint,b.body FROM self_audits_v12 a JOIN blobs b ON b.digest=a.snapshot WHERE a.id=?', (audit_id,)).fetchone()
    if not row:
        raise ValueError('Unknown self-audit')
    return dict(id=row[0],root=row[1],engine=row[2],knowledge=row[3],checkpoint=row[4],snapshot=json.loads(row[5]))


def audit(path, root=ROOT, *, modules=MODULES, engine=ENGINE):
    root = Path(root).resolve(strict=True)
    if not modules or len(set(modules)) != len(modules) or any(Path(name).name != name or not name.endswith(".py") for name in modules):
        raise ValueError("Invalid audit module scope")
    if tuple(modules) != MODULES and engine == ENGINE:
        raise ValueError("Expanded scope requires a distinct audit engine identifier")
    if Path(path).resolve().is_relative_to(root):
        raise ValueError('Keep the knowledge database outside the audited source directory')
    with topics.dbopen(path) as db:
        schema(db)
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT OR IGNORE INTO topics(name) VALUES(?)', (TOPIC,))
        tid = topics.name_id(db, TOPIC)
        files, unavailable, candidates = {}, {}, []
        hits = misses = 0
        for name in modules:
            body, error = read_module(root,name)
            if error:
                unavailable[name] = error
                continue
            digest = topics.put_blob(db,body)
            row = db.execute('SELECT id FROM revisions WHERE root=? AND path=? AND digest=? ORDER BY id DESC LIMIT 1', (str(root),name,digest)).fetchone()
            rid = row[0] if row else db.execute('INSERT INTO revisions(root,path,digest) VALUES(?,?,?)',(str(root),name,digest)).lastrowid
            db.execute('INSERT OR IGNORE INTO topic_links VALUES(?,?)',(tid,rid))
            report, hit = report_for(db,digest,body)
            hits += int(hit); misses += int(not hit)
            files[name] = {'revision':rid,'sha256':digest,'analysis':report}
            for f in report['functions']:
                if f['lines'] >= 35 or f['branch_nodes'] >= 8:
                    candidates.append(dict(f,path=name,revision=rid,kind='maintainability_review'))
        candidates.sort(key=lambda f:(-f['branch_nodes'],-f['lines'],f['path'],f['line']))
        snapshot = {'files':files,'unavailable':unavailable,'review_candidates':candidates,
                    'scope':'Static maintainability hints, not verified bugs or performance measurements. No source executed or modified.'}
        snapshot_digest = topics.put_blob(db,encode(snapshot))
        prev = db.execute('SELECT id,snapshot FROM self_audits_v12 WHERE root=? AND engine=? ORDER BY id DESC LIMIT 1',(str(root),engine)).fetchone()
        if prev and prev[1] == snapshot_digest:
            result = get_row(db,prev[0]);result.update(status='unchanged',cache_hits=hits,cache_misses=misses);return result
        title = 'Computational source review'
        # Snapshot and knowledge body share one canonical content record.
        db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('finding',title,snapshot_digest))
        kid = db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('finding',title,snapshot_digest)).fetchone()[0]
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(tid,kid))
        db.executemany('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',[(kid,f['revision']) for f in files.values()])
        cp = topics.checkpoint_in_transaction(db,tid,f'Computational review: {len(files)} source files, {len(candidates)} maintainability review candidates.', 'Human review: inspect cited functions, measure representative workloads and review any proposed changes before installing them.')
        aid = db.execute('INSERT INTO self_audits_v12(root,engine,snapshot,knowledge,checkpoint) VALUES(?,?,?,?,?)',(str(root),engine,snapshot_digest,kid,cp)).lastrowid
        result = get_row(db,aid);result.update(status='recorded',cache_hits=hits,cache_misses=misses);return result


def history(path):
    with topics.dbopen(path) as db:
        schema(db)
        return [dict(zip(('id','root','engine','knowledge','checkpoint','created'),r)) for r in db.execute('SELECT id,root,engine,knowledge,checkpoint,created FROM self_audits_v12 ORDER BY id DESC LIMIT 100')]


def compare(path, first, second):
    with topics.dbopen(path) as db:
        schema(db);a,b=get_row(db,first),get_row(db,second)
        if a['engine'] != b['engine']:
            raise ValueError('Audits use different analysis engines; rerun with the same version')
    x,y=a['snapshot']['files'],b['snapshot']['files']
    changed=[]
    for name in sorted(x.keys() & y.keys()):
        if x[name]['sha256'] == y[name]['sha256']:continue
        old,new=x[name]['analysis'],y[name]['analysis']
        def metrics(report):
            funcs=report['functions']
            return {'function_count':len(funcs),'max_function_branch_nodes':max((f['branch_nodes'] for f in funcs),default=0)} if not report['parse_error'] else None
        changed.append({'path':name,'before_revision':x[name]['revision'],'after_revision':y[name]['revision'],
                        'line_delta':new['lines']-old['lines'],
                        'function_delta':None if old['parse_error'] or new['parse_error'] else len(new['functions'])-len(old['functions']),
                        'before_metrics':metrics(old),'after_metrics':metrics(new),
                        'before_parse_error':old['parse_error'],'after_parse_error':new['parse_error']})
    return {'before':first,'after':second,'same_root':a['root']==b['root'], 'changed':changed,
            'newly_available':sorted(y.keys()-x.keys()),'no_longer_available':sorted(x.keys()-y.keys()),
            'before_unavailable':a['snapshot']['unavailable'],'after_unavailable':b['snapshot']['unavailable'],
            'scope':'Structural comparison only. No behavioral or performance improvement is implied.'}


def record_review(path, audit_id, module, line, decision, note):
    """Explicit human review, not verification or authorization to modify source."""
    note = note.strip()
    if decision not in {'investigate','defer','closed'} or not note or len(note)>4000:
        raise ValueError('Use investigate, defer or closed and a nonempty note up to 4000 characters')
    with topics.dbopen(path) as db:
        schema(db); db.execute('BEGIN IMMEDIATE')
        a = get_row(db,audit_id)
        match = [f for f in a['snapshot']['review_candidates'] if f['path']==module and f['line']==line]
        if len(match)!=1:
            raise ValueError('Select an exact review candidate from this audit')
        f=match[0]; rid=f['revision']; tid=topics.name_id(db,TOPIC)
        payload={'audit':audit_id,'revision':rid,'path':module,'line':line,'decision':decision,
                 'note':note,'scope':'Human review note; no behavioral verification, source changes or deployment.'}
        digest=topics.put_blob(db,encode(payload)); title=f'Computational review decision: {module}:{line}'
        db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('note',title,digest))
        kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('note',title,digest)).fetchone()[0]
        last=db.execute('SELECT id,knowledge,checkpoint FROM self_reviews_v12 WHERE audit=? AND revision=? AND line=? ORDER BY id DESC LIMIT 1',(audit_id,rid,line)).fetchone()
        if last and last[1]==kid:return dict(id=last[0],knowledge=kid,checkpoint=last[2],status='unchanged',**payload)
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(tid,kid))
        db.execute('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',(kid,rid))
        cp=topics.checkpoint_in_transaction(db,tid,f'Human review: {module}:{line} ({decision}).','Inspect review evidence; measure any proposed change separately.')
        review=db.execute('INSERT INTO self_reviews_v12(audit,revision,line,decision,knowledge,checkpoint) VALUES(?,?,?,?,?,?)',(audit_id,rid,line,decision,kid,cp)).lastrowid
        return dict(id=review,knowledge=kid,checkpoint=cp,status='recorded',**payload)


def reviews(path,audit_id):
    with topics.dbopen(path) as db:
        schema(db); a=get_row(db,audit_id)
        row=db.execute('SELECT id FROM self_audits_v12 WHERE root=? AND engine=? ORDER BY id DESC LIMIT 1',(a['root'],a['engine'])).fetchone()
        latest=get_row(db,row[0]); files=latest['snapshot']['files']
        result=[]
        for i,k,c,created,body in db.execute('SELECT r.id,r.knowledge,r.checkpoint,r.created,b.body FROM self_reviews_v12 r JOIN knowledge k ON k.id=r.knowledge JOIN blobs b ON b.digest=k.digest WHERE r.audit=? ORDER BY r.id',(audit_id,)):
            item=json.loads(body); current=files.get(item['path'],{}).get('revision')==item['revision']
            result.append(dict(id=i,knowledge=k,checkpoint=c,created=created,evidence_in_latest_audit=current,**item))
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('self-audit');sub.add_parser('self-history');p=sub.add_parser('self-compare');p.add_argument('before',type=int);p.add_argument('after',type=int)
    p=sub.add_parser('self-review');p.add_argument('audit',type=int);p.add_argument('module');p.add_argument('line',type=int);p.add_argument('decision');p.add_argument('--note',required=True)
    p=sub.add_parser('self-reviews');p.add_argument('audit',type=int)
    a=parser.parse_args()
    if a.command=='self-audit':result=audit(a.db)
    elif a.command=='self-history':result=history(a.db)
    elif a.command=='self-compare':result=compare(a.db,a.before,a.after)
    elif a.command=='self-review':result=record_review(a.db,a.audit,a.module,a.line,a.decision,a.note)
    else:result=reviews(a.db,a.audit)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
