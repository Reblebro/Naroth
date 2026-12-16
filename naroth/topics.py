"""Topic graph over the existing content-addressed source store. No AI service required."""
import argparse, contextlib, hashlib, json, re, sqlite3
from pathlib import Path
import waypoints, settings

@contextlib.contextmanager
def dbopen(path, write=False):
    if waypoints.READONLY.get():
        if write:raise ValueError('write not allowed in read-only context')
        db=waypoints.connect(path)
        try:yield db
        except BaseException:db.rollback();raise
        finally:db.close()
        return
    db=waypoints.connect(path)
    try:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS topics(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL COLLATE NOCASE);
        CREATE TABLE IF NOT EXISTS topic_roots(topic INTEGER REFERENCES topics(id),root TEXT NOT NULL,PRIMARY KEY(topic,root));
        CREATE TABLE IF NOT EXISTS topic_edges(parent INTEGER REFERENCES topics(id),child INTEGER REFERENCES topics(id),PRIMARY KEY(parent,child),CHECK(parent<>child));
        CREATE TABLE IF NOT EXISTS topic_links(topic INTEGER REFERENCES topics(id),revision INTEGER REFERENCES revisions(id),PRIMARY KEY(topic,revision));
        CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,title TEXT NOT NULL,digest TEXT NOT NULL REFERENCES blobs(digest),UNIQUE(kind,title,digest));
        CREATE TABLE IF NOT EXISTS topic_knowledge(topic INTEGER REFERENCES topics(id),knowledge INTEGER REFERENCES knowledge(id),PRIMARY KEY(topic,knowledge));
        CREATE TABLE IF NOT EXISTS knowledge_evidence(knowledge INTEGER REFERENCES knowledge(id),revision INTEGER REFERENCES revisions(id),PRIMARY KEY(knowledge,revision));
        CREATE TABLE IF NOT EXISTS topic_checkpoints(id INTEGER PRIMARY KEY,topic INTEGER REFERENCES topics(id),parent INTEGER REFERENCES topic_checkpoints(id),digest TEXT NOT NULL REFERENCES blobs(digest),created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS topic_cp ON topic_checkpoints(topic,id);
        ''')
        if write: db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    except BaseException:
        db.rollback();raise
    finally:db.close()

def name_id(db,name):
    row=db.execute('SELECT id FROM topics WHERE name=?',(name,)).fetchone()
    if not row:raise ValueError(f'Unknown topic: {name}')
    return row[0]

def create(path,name):
    name=name.strip()
    if not name or len(name)>160 or any(ord(c)<32 for c in name):raise ValueError('Invalid topic name')
    with dbopen(path,True) as db:
        db.execute('INSERT OR IGNORE INTO topics(name) VALUES(?)',(name,));return name_id(db,name)

def register(path,name,root):
    root=Path(root).resolve(strict=True)
    if not root.is_dir():raise ValueError('Expected directory')
    # Only explicit registration indexes disk files; reading the wiki never scans them.
    with dbopen(path) as db:name_id(db,name)
    result=waypoints.index(path,root)
    with dbopen(path,True) as db:db.execute('INSERT OR IGNORE INTO topic_roots VALUES(?,?)',(name_id(db,name),str(root)))
    return result

def refresh(path,name):
    with dbopen(path) as db:
        tid=name_id(db,name); roots=[r[0] for r in db.execute('SELECT root FROM topic_roots WHERE topic=? ORDER BY root',(tid,))]
    results=[]
    for root in roots:
        try:results.append(waypoints.index(path,root))
        except (OSError,ValueError) as e:results.append(dict(root=root,error=str(e)))
    return results

def connect_topics(path,parent,child):
    # Directed navigation edge, not implicit access inheritance. Cycles allowed (wiki crosslinks).
    with dbopen(path,True) as db:db.execute('INSERT OR IGNORE INTO topic_edges VALUES(?,?)',(name_id(db,parent),name_id(db,child)))

def put_blob(db,body):
    digest=hashlib.sha256(body.encode('utf-8')).hexdigest()
    db.execute('INSERT OR IGNORE INTO blobs VALUES(?,?)',(digest,body));return digest

def link_revision(path,name,rid):
    with dbopen(path,True) as db:
        tid=name_id(db,name)
        if not db.execute('SELECT 1 FROM revisions WHERE id=? AND digest IS NOT NULL',(rid,)).fetchone():raise ValueError('Unknown or deleted revision')
        db.execute('INSERT OR IGNORE INTO topic_links VALUES(?,?)',(tid,rid))

def member_revisions(db,tid):
    return db.execute('''WITH members(id) AS (
      SELECT revision FROM topic_links WHERE topic=?
      UNION SELECT c.revision FROM topic_roots tr JOIN current c ON tr.root=c.root WHERE tr.topic=?
      ) SELECT r.id,r.root,r.path,r.digest,
      CASE WHEN c.revision=r.id THEN 'current' WHEN c.revision IS NULL THEN 'removed' ELSE 'historical' END AS status
      FROM members m JOIN revisions r ON r.id=m.id LEFT JOIN current c ON c.root=r.root AND c.path=r.path
      WHERE r.digest IS NOT NULL ORDER BY r.root,r.path,r.id''',(tid,tid)).fetchall()

def note(path,name,kind,title,body,evidence=()):
    if not title.strip() or not body.strip() or kind not in {'finding','procedure','failure','test','note','design'}:raise ValueError('Nonempty title/body and valid kind required')
    with dbopen(path,True) as db:
        tid=name_id(db,name);allowed={r[0] for r in member_revisions(db,tid)};evidence=set(evidence)
        if not evidence<=allowed:raise ValueError('Evidence must already be linked to this topic')
        digest=put_blob(db,body);db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',(kind,title,digest))
        kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',(kind,title,digest)).fetchone()[0]
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(tid,kid))
        db.executemany('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',[(kid,r) for r in sorted(evidence)])
        return kid

def link_note(path,name,kid):
    with dbopen(path,True) as db:
        tid=name_id(db,name)
        if not db.execute('SELECT 1 FROM knowledge WHERE id=?',(kid,)).fetchone():raise ValueError('Unknown knowledge ID')
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(tid,kid))

def entries(db,tid):
    return dict(files=[dict(zip(('revision','root','path','sha256','status'),r)) for r in member_revisions(db,tid)],knowledge=[dict(zip(('id','kind','title','sha256'),r)) for r in db.execute('SELECT k.id,k.kind,k.title,k.digest FROM knowledge k JOIN topic_knowledge t ON k.id=t.knowledge WHERE t.topic=? ORDER BY k.id',(tid,))])

def checkpoint(path,name,summary,next_action):
    if not summary.strip() or not next_action.strip():raise ValueError('Summary and next action required')
    with dbopen(path,True) as db:
        return checkpoint_in_transaction(db,name_id(db,name),summary,next_action)

def checkpoint_in_transaction(db,tid,summary,next_action):
    """Capture a snapshot in the caller's write transaction."""
    if not summary.strip() or not next_action.strip():raise ValueError('Summary and next action required')
    snapshot=entries(db,tid)
    # Immutable snapshot links to exact revisions, not the mutable current paths.
    evidence={str(r['id']):[] for r in snapshot['knowledge']}
    for kid,rid in db.execute('SELECT e.knowledge,e.revision FROM topic_knowledge t JOIN knowledge_evidence e ON t.knowledge=e.knowledge WHERE t.topic=? ORDER BY e.knowledge,e.revision',(tid,)):
        evidence[str(kid)].append(rid)
    payload=dict(summary=summary,next_action=next_action,files=[r['revision'] for r in snapshot['files']],knowledge=[r['id'] for r in snapshot['knowledge']],knowledge_evidence=evidence,related=[r[0] for r in db.execute('SELECT child FROM topic_edges WHERE parent=? ORDER BY child',(tid,))])
    digest=put_blob(db,json.dumps(payload,sort_keys=True,ensure_ascii=False))
    prev=db.execute('SELECT id,digest FROM topic_checkpoints WHERE topic=? ORDER BY id DESC LIMIT 1',(tid,)).fetchone()
    if prev and prev[1]==digest:return prev[0]
    return db.execute('INSERT INTO topic_checkpoints(topic,parent,digest) VALUES(?,?,?)',(tid,prev[0] if prev else None,digest)).lastrowid

def read_checkpoint(path,cid):
    with dbopen(path) as db:
        row=db.execute('SELECT c.id,t.name,c.parent,c.created,b.body FROM topic_checkpoints c JOIN topics t ON c.topic=t.id JOIN blobs b ON c.digest=b.digest WHERE c.id=?',(cid,)).fetchone()
        if not row:raise ValueError('Unknown checkpoint')
        return dict(id=row[0],topic=row[1],parent=row[2],created=row[3],**json.loads(row[4]))

def show(path,name):
    with dbopen(path) as db:
        tid=name_id(db,name)
        return dict(id=tid,name=db.execute('SELECT name FROM topics WHERE id=?',(tid,)).fetchone()[0],roots=[r[0] for r in db.execute('SELECT root FROM topic_roots WHERE topic=? ORDER BY root',(tid,))],related=[r[0] for r in db.execute('SELECT t.name FROM topics t JOIN topic_edges e ON e.child=t.id WHERE e.parent=? ORDER BY t.name',(tid,))],checkpoints=[dict(id=r[0],parent=r[1],created=r[2]) for r in db.execute('SELECT id,parent,created FROM topic_checkpoints WHERE topic=? ORDER BY id DESC',(tid,))],**entries(db,tid))

def list_topics(path):
    with dbopen(path) as db:return [dict(id=r[0],name=r[1]) for r in db.execute('SELECT id,name FROM topics ORDER BY name')]

def read_knowledge(path,kid):
    with dbopen(path) as db:
        r=db.execute('SELECT k.kind,k.title,k.digest,b.body FROM knowledge k JOIN blobs b ON k.digest=b.digest WHERE k.id=?',(kid,)).fetchone()
        if not r:raise ValueError('Unknown knowledge record')
        return dict(id=kid,kind=r[0],title=r[1],sha256=r[2],body=r[3],evidence=[i[0] for i in db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=? ORDER BY revision',(kid,))])

def search(path,name,query,limit=12):
    terms=list(dict.fromkeys(t for t in re.findall(r'\w+',query.casefold())[:16] if len(t)<=128));hits=[]
    if not terms:return []
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Limit must be 1–100')
    # Whole identifier words outrank incidental substrings (add vs address).
    # Underscores count as word separators as well as part of an exact identifier.
    patterns=[(t,re.compile(r'(?<![^\W_])'+re.escape(t)+r'(?![^\W_])')) for t in terms]
    extra=[t for t in waypoints.query_terms(query) if t not in terms]
    joined=[re.compile(r'(?<![^\W_])'+re.escape(t)+r'(?![^\W_])') for t in extra]
    def score(text):
        lower=text.casefold()
        return sum(4 if pat.search(lower) else int(t in lower) for t,pat in patterns)+4*sum(bool(p.search(lower)) for p in joined)
    # Include only topic membership, including explicitly pinned historical revisions.
    with dbopen(path) as db:
        db.execute('BEGIN')
        tid=name_id(db,name);items=entries(db,tid);cached={}
        for entry,kind in [(x,'source') for x in items['files']]+[(x,'knowledge') for x in items['knowledge']]:
            digest=entry['sha256']
            if digest not in cached:
                body=db.execute('SELECT body FROM blobs WHERE digest=?',(digest,)).fetchone()[0]
                lines=body.splitlines() or [''];best=None
                # Score is nonnegative. If none of the terms occur anywhere,
                # every chunk scores zero and the original first-chunk tie wins.
                # Also consider normalized line endings: chunks join with '\n'.
                normalized='\n'.join(lines).casefold()
                if not any(t in normalized for t in terms+extra):
                    best=(0,1,'\n'.join(lines[:35])[:2500])
                else:
                    for start in range(0,len(lines),25):
                        chunk='\n'.join(lines[start:start+35]);value=score(chunk)
                        if best is None or value>best[0]:best=(value,start+1,chunk[:2500])
                cached[digest]=best
            value,line,excerpt=cached[digest]
            title=entry.get('path',entry.get('title',''));total=2*score(title)+value
            if total:hits.append(dict(**entry,type=kind,score=total,start_line=line,excerpt=excerpt))
    return sorted(hits,key=lambda r:(-r['score'],r.get('path',r.get('title','')),r.get('revision',r.get('id',0))))[:limit]

def stats(path):
    with dbopen(path) as db:
        return {k:db.execute(q).fetchone()[0] for k,q in {'topics':'SELECT count(*) FROM topics','canonical_blobs':'SELECT count(*) FROM blobs','canonical_utf8_bytes':'SELECT coalesce(sum(length(CAST(body AS BLOB))),0) FROM blobs','source_revisions':'SELECT count(*) FROM revisions WHERE digest IS NOT NULL','pinned_source_links':'SELECT count(*) FROM topic_links','knowledge_records':'SELECT count(*) FROM knowledge','knowledge_links':'SELECT count(*) FROM topic_knowledge','checkpoints':'SELECT count(*) FROM topic_checkpoints'}.items()}

def verify(path):
    """Validate canonical hashes, immutable snapshot references, and parent chains."""
    with dbopen(path) as db:
        db.execute('BEGIN')
        bad=[d for d,b in db.execute('SELECT digest,body FROM blobs') if hashlib.sha256(b.encode()).hexdigest()!=d]
        errors=[]
        source_ids={r[0] for r in db.execute('SELECT id FROM revisions WHERE digest IS NOT NULL')}
        knowledge_ids={r[0] for r in db.execute('SELECT id FROM knowledge')}
        topic_ids={r[0] for r in db.execute('SELECT id FROM topics')}
        parents=dict(db.execute('SELECT id,topic FROM topic_checkpoints'))
        links=set(db.execute('SELECT knowledge,revision FROM knowledge_evidence'))
        def ids(value):
            if type(value) is not list or any(type(i) is not int or i<=0 for i in value) or len(value)!=len(set(value)):raise ValueError('Invalid ID list')
            return set(value)
        for cid,tid,parent,body in db.execute('SELECT c.id,c.topic,c.parent,b.body FROM topic_checkpoints c JOIN blobs b ON c.digest=b.digest'):
            if parent is not None and (parent>=cid or parents.get(parent)!=tid):errors.append([cid,'invalid parent',parent])
            try:
                payload=json.loads(body)
                files=ids(payload['files']);notes=ids(payload['knowledge']);related=ids(payload['related'])
                for key,actual,valid in [('files',files,source_ids),('knowledge',notes,knowledge_ids),('related',related,topic_ids)]:
                    for ident in sorted(actual-valid):errors.append([cid,key,ident])
                if tid in related:errors.append([cid,'self-related topic',tid])
                for k in ('summary','next_action'):
                    if type(payload[k]) is not str or not payload[k].strip():errors.append([cid,'invalid '+k])
                refs=payload['knowledge_evidence']
                if type(refs) is not dict or set(refs)!={str(i) for i in notes}:raise ValueError('Invalid evidence map')
                for kid,values in refs.items():
                    for rid in sorted(ids(values)):
                        if rid not in source_ids or (int(kid),rid) not in links:errors.append([cid,'invalid knowledge evidence',int(kid),rid])
            except (ValueError,KeyError,TypeError,AttributeError):errors.append([cid,'invalid payload'])
        # FTS is a derived index; verify every current pointer references its own path.
        current_errors=[list(r) for r in db.execute('''SELECT c.root,c.path,c.revision FROM current c LEFT JOIN revisions r ON r.id=c.revision WHERE r.id IS NULL OR r.root<>c.root OR r.path<>c.path OR r.digest IS NULL''')]
        fk=db.execute('PRAGMA foreign_key_check').fetchall(); integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
        return dict(ok=not bad and not errors and not current_errors and not fk and integrity=='ok',bad_hashes=bad,checkpoint_errors=errors,current_pointer_errors=current_errors,foreign_key_errors=fk,integrity=integrity)

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');s=p.add_subparsers(dest='cmd',required=True)
    def args(cmd,*names):
        sub=s.add_parser(cmd)
        for n in names:sub.add_argument(n,type=int if n in ('revision','knowledge','checkpoint') else str)
        return sub
    args('topic-new','name');args('topic-list');args('topic-refresh','name');args('topic-add-root','name','root');args('topic-link','parent','child');args('topic-pin','name','revision');args('topic-link-note','name','knowledge');args('topic-show','name');args('topic-search','name','query');n=args('topic-note','name','kind','title','body');n.add_argument('--revision',type=int,action='append',default=[]);args('topic-save','name','summary','next_action');args('topic-checkpoint','checkpoint');args('topic-read','knowledge');args('topic-stats');args('topic-verify');w=args('wiki');w.add_argument('--port',type=int,default=8765)
    a=p.parse_args();d=a.db
    if a.cmd=='wiki':
        from wiki import serve
        serve(d,a.port);return
    mapping={'topic-new':lambda:create(d,a.name),'topic-list':lambda:list_topics(d),'topic-refresh':lambda:refresh(d,a.name),'topic-add-root':lambda:register(d,a.name,a.root),'topic-link':lambda:connect_topics(d,a.parent,a.child),'topic-pin':lambda:link_revision(d,a.name,a.revision),'topic-link-note':lambda:link_note(d,a.name,a.knowledge),'topic-show':lambda:show(d,a.name),'topic-search':lambda:search(d,a.name,a.query),'topic-note':lambda:note(d,a.name,a.kind,a.title,a.body,a.revision),'topic-save':lambda:checkpoint(d,a.name,a.summary,a.next_action),'topic-checkpoint':lambda:read_checkpoint(d,a.checkpoint),'topic-read':lambda:read_knowledge(d,a.knowledge),'topic-stats':lambda:stats(d),'topic-verify':lambda:verify(d)}
    print(json.dumps(mapping[a.cmd](),indent=2,ensure_ascii=False))
if __name__=='__main__':main()
