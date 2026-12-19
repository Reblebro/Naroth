"""Resumable read-only project observation. No source execution or model service."""
import argparse, collections, contextlib, fcntl, json, time, ast, re, sys
from pathlib import Path
import settings, topics, waypoints, development

class _WorkflowLock:
    def __init__(self,path):self.path=path;self._handle=None
    def __enter__(self):
        p=Path(self.path).resolve();p.parent.mkdir(parents=True,exist_ok=True)
        self._handle=open(str(p)+'.workflow.lock','a')
        try:fcntl.flock(self._handle,fcntl.LOCK_EX)
        except Exception:
            self._handle.close();self._handle=None;raise
        return None
    def __exit__(self,exc_type,exc,tb):
        handle=self._handle;self._handle=None
        if handle is not None:
            try:fcntl.flock(handle,fcntl.LOCK_UN)
            finally:handle.close()
        return False
    def __repr__(self):return '<workflow lock>'

def lock(path):
    return _WorkflowLock(path)

@contextlib.contextmanager
def open_db(path,write=False):
    # Schema migration is additive. Commit DDL before opening a write transaction.
    with topics.dbopen(path) as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS workflows(id INTEGER PRIMARY KEY,topic INTEGER NOT NULL REFERENCES topics(id),root TEXT NOT NULL,goal TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(topic,root,goal));
        CREATE TABLE IF NOT EXISTS workflow_events(id INTEGER PRIMARY KEY,workflow INTEGER NOT NULL REFERENCES workflows(id),previous INTEGER REFERENCES workflow_events(id),checkpoint INTEGER NOT NULL REFERENCES topic_checkpoints(id),knowledge INTEGER NOT NULL REFERENCES knowledge(id),manifest TEXT NOT NULL REFERENCES blobs(digest),created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS workflow_events_by_id ON workflow_events(workflow,id);
        CREATE TABLE IF NOT EXISTS diagnostic_cache_v09(digest TEXT NOT NULL REFERENCES blobs(digest),language TEXT NOT NULL,engine TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(digest,language,engine));
        ''')
        development.schema(db)
        import behavior
        behavior.schema(db)
        if write:db.execute('BEGIN IMMEDIATE')
        yield db

def get(db,wid):
    row=db.execute('SELECT w.id,t.name,w.topic,w.root,w.goal,w.created FROM workflows w JOIN topics t ON t.id=w.topic WHERE w.id=?',(wid,)).fetchone()
    if not row:raise ValueError(f'Unknown workflow {wid}')
    return dict(zip(('id','topic','topic_id','root','goal','created'),row))

def create(path,topic,root,goal):
    root=Path(root).resolve(strict=True);goal=goal.strip();topic=topic.strip()
    if not root.is_dir() or root in {Path('/'),Path.home().resolve()} or not goal or len(goal)>4000:raise ValueError('Use a specific project directory and a nonempty goal (up to 4000 characters)')
    if Path(path).resolve().is_relative_to(root):raise ValueError('Store the knowledge database outside the observed project')
    with lock(path):
        topics.create(path,topic)
        # Register without pre-indexing; the first step takes the baseline.
        with open_db(path,True) as db:
            tid=topics.name_id(db,topic)
            db.execute('INSERT OR IGNORE INTO topic_roots VALUES(?,?)',(tid,str(root)))
            db.execute('INSERT OR IGNORE INTO workflows(topic,root,goal) VALUES(?,?,?)',(tid,str(root),goal))
            return db.execute('SELECT id FROM workflows WHERE topic=? AND root=? AND goal=?',(tid,str(root),goal)).fetchone()[0]

def latest(db,wid):
    r=db.execute('SELECT e.id,e.checkpoint,e.knowledge,b.body FROM workflow_events e JOIN blobs b ON b.digest=e.manifest WHERE e.workflow=? ORDER BY e.id DESC LIMIT 1',(wid,)).fetchone()
    return None if not r else dict(id=r[0],checkpoint=r[1],knowledge=r[2],manifest=json.loads(r[3]))

DIAGNOSTIC_ENGINE='static-v2:'+sys.implementation.name+':'+'.'.join(map(str,sys.version_info[:3]))

def inspect_body(body,language):
    """Path-independent results cached by canonical content and parser version."""
    findings=[]
    if language=='.py':
        try:ast.parse(body)
        except (SyntaxError,ValueError,RecursionError) as e:
            findings.append(dict(kind='python_parse_error',line=getattr(e,'lineno',None),message=str(getattr(e,'msg',e))))
    lines=body.splitlines();start=[i for i,l in enumerate(lines,1) if l.startswith('<<<<<<< ')];middle=any(l=='=======' for l in lines);end=any(l.startswith('>>>>>>> ') for l in lines)
    if start and middle and end:findings.append(dict(kind='possible_merge_conflict',line=start[0],message='All three conflict-marker types present; inspect manually.'))
    return findings

def diagnose(db,files):
    findings=[];kinds=collections.Counter();entry=[];hits=misses=0
    for name,rid in files.items():
        p=Path(name);language=p.suffix.lower();kinds[language]+=1
        if p.name in {'build.sh','Cargo.toml','CMakeLists.txt','Makefile','pyproject.toml','package.json','build.gradle','README.md','Build-Windows.ps1'}:entry.append(name)
        # Preserve v0.8's exact case-sensitive Python parsing policy.
        parser_language='.py' if p.suffix=='.py' else 'text'
        digest=db.execute('SELECT digest FROM revisions WHERE id=?',(rid,)).fetchone()[0]
        row=db.execute('SELECT result FROM diagnostic_cache_v09 WHERE digest=? AND language=? AND engine=?',(digest,parser_language,DIAGNOSTIC_ENGINE)).fetchone()
        if row is None:
            body=db.execute('SELECT body FROM blobs WHERE digest=?',(digest,)).fetchone()[0]
            result=inspect_body(body,parser_language);misses+=1
            db.execute('INSERT INTO diagnostic_cache_v09 VALUES(?,?,?,?)',(digest,parser_language,DIAGNOSTIC_ENGINE,json.dumps(result,sort_keys=True,ensure_ascii=False)))
        else:result=json.loads(row[0]);hits+=1
        findings.extend(dict(x,path=name,revision=rid) for x in result)
    return dict(file_types=dict(sorted(kinds.items())),entry_points=sorted(entry),findings=findings,diagnostic_cache=dict(hits=hits,misses=misses))

STOP_WORDS={'a','an','and','the','to','for','of','on','in','is','it','with','my','how','review','inspect','investigate','find','fix','check','please','make','work','source','sources','code','project','working'}
def goal_links(db,root,goal,limit=12):
    """Lexical search only; persist revision pointers, not source excerpts."""
    terms=list(dict.fromkeys(t for t in re.findall(r'\w+',goal.casefold()) if len(t)>1 and t not in STOP_WORDS))[:16]
    if not terms:return []
    return [{k:v for k,v in row.items() if k!='body'} for row in waypoints.ranked_search(db,root,' '.join(terms),limit,distinct=True)]

def step(path,wid):
    with lock(path):
        # Scan and observation commit together, including the canonical revisions.
        with open_db(path,True) as db:
            w=get(db,wid)
            if str(Path(w['root']).resolve(strict=True))!=w['root']:raise ValueError('Project root now points somewhere else; refusing to follow it')
            scan=waypoints.index_in_transaction(db,w['root'])
            prev=latest(db,wid);old=prev['manifest'] if prev else dict(files={},unavailable=[])
            files=dict(db.execute('SELECT path,revision FROM current WHERE root=? ORDER BY path',(w['root'],)))
            manifest=dict(files=files,unavailable=scan['unavailable'])
            if prev and manifest==old:
                plan=development.plan_in_transaction(db,wid,prev['id'])
                return dict(workflow=wid,status='unchanged',event=prev['id'],checkpoint=prev['checkpoint'],indexed=len(files),unavailable=scan['unavailable'],work_plan=plan)
            added=sorted(files.keys()-old['files'].keys());modified=sorted(k for k in files.keys()&old['files'].keys() if files[k]!=old['files'][k]);missing=old['files'].keys()-files.keys();removed=sorted((missing|set(old['unavailable']))-set(manifest['unavailable'])-files.keys());unavailable=sorted(set(manifest['unavailable']))
            report=diagnose(db,files);report['goal_source_links']=goal_links(db,w['root'],w['goal']);report.update(added=added,modified=modified,removed=removed,unavailable=unavailable,unavailable_changed=unavailable!=old['unavailable'],scope='Indexed supported text only; static checks, no build/test executed.')
            count=len(report['findings']);summary=f'Workflow {wid}: {len(files)} indexed files; {len(added)} added, {len(modified)} changed, {len(removed)} removed, {len(unavailable)} unavailable; {count} static findings.'
            nxt='Review static findings and cited revisions.' if count else 'Review project entry points and choose a specific coding or test action. No runtime verification has been performed.'
            if report['goal_source_links']:nxt+=' Review goal-related lexical source matches.'
            if unavailable:nxt+=' Inspect unavailable paths separately.'
            body=json.dumps(report,sort_keys=True,ensure_ascii=False,indent=2);digest=topics.put_blob(db,body);title=f'Project observation: {w["goal"]}'
            db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('finding',title,digest));kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('finding',title,digest)).fetchone()[0]
            db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(w['topic_id'],kid))
            refs={files[k] for k in added+modified}|{r['revision'] for r in report['findings']+report['goal_source_links']}
            db.executemany('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',[(kid,r) for r in sorted(refs)])
            cp=topics.checkpoint_in_transaction(db,w['topic_id'],summary,nxt)
            manifest_digest=topics.put_blob(db,json.dumps(manifest,sort_keys=True,ensure_ascii=False))
            event=db.execute('INSERT INTO workflow_events(workflow,previous,checkpoint,knowledge,manifest) VALUES(?,?,?,?,?)',(wid,prev['id'] if prev else None,cp,kid,manifest_digest)).lastrowid
            plan=development.plan_in_transaction(db,wid,event)
            return dict(workflow=wid,status='checkpointed',event=event,checkpoint=cp,knowledge=kid,indexed=len(files),report=report,next_action=nxt,work_plan=plan)

def show(path,wid):
    with open_db(path) as db:
        w=get(db,wid);last=latest(db,wid);events=[dict(id=r[0],previous=r[1],checkpoint=r[2],knowledge=r[3],created=r[4]) for r in db.execute('SELECT id,previous,checkpoint,knowledge,created FROM workflow_events WHERE workflow=? ORDER BY id DESC LIMIT 100',(wid,))]
    return dict(workflow=w,latest=last,events=events)

def list_workflows(path):
    with open_db(path) as db:return [get(db,r[0]) for r in db.execute('SELECT id FROM workflows ORDER BY id')]

def watch(path,wid,interval=30,cycles=0,emit=None):
    if interval<5 or cycles<0:raise ValueError('Interval must be at least 5 seconds; cycles nonnegative')
    if emit is None:emit=lambda r:print(json.dumps(r,ensure_ascii=False),flush=True)
    n=0
    while not cycles or n<cycles:
        try:emit(step(path,wid))
        except (OSError,ValueError) as e:emit(dict(workflow=wid,status='error',error=str(e)))
        n+=1
        if not cycles or n<cycles:time.sleep(interval)

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('workflow-new');a.add_argument('topic');a.add_argument('root');a.add_argument('goal');s.add_parser('workflow-list')
    for cmd in ('workflow-step','workflow-show','workflow-watch'):
        a=s.add_parser(cmd);a.add_argument('id',type=int)
        if cmd=='workflow-watch':a.add_argument('--interval',type=int,default=30);a.add_argument('--cycles',type=int,default=0)
    a=p.parse_args()
    if a.cmd=='workflow-watch':
        try:watch(a.db,a.id,a.interval,a.cycles)
        except KeyboardInterrupt:print('Stopped. Committed checkpoints are preserved.')
        return
    if a.cmd=='workflow-new':
        wid=create(a.db,a.topic,a.root,a.goal);r=step(a.db,wid)
    elif a.cmd=='workflow-step':r=step(a.db,a.id)
    elif a.cmd=='workflow-show':r=show(a.db,a.id)
    else:r=list_workflows(a.db)
    print(json.dumps(r,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
