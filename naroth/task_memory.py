"""Durable, explicit task/checkpoint ledger with evidence revision references."""
import contextlib, argparse, datetime, hashlib, json, os, sqlite3, stat
from pathlib import Path
import settings, waypoints

def connect(path):
    path=Path(path)
    if path.is_symlink():raise ValueError('unexpected symlink database')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.exists():
        info=path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise ValueError('database must be owner-only')
    else:
        fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600);os.close(fd)
    db=sqlite3.connect(path,timeout=30);os.chmod(path,0o600);db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA foreign_keys=ON');db.executescript('''
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, root TEXT NOT NULL, title TEXT NOT NULL, goal TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS checkpoints(id INTEGER PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id), parent INTEGER REFERENCES checkpoints(id), summary TEXT NOT NULL, next_action TEXT NOT NULL, evidence TEXT NOT NULL, digest TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(task,digest));
    CREATE INDEX IF NOT EXISTS cp_task ON checkpoints(task,id);
    ''');return db

def create(dbpath,root,title,goal):
    root=Path(root).resolve(strict=True)
    if not root.is_dir() or not title.strip() or not goal.strip():raise ValueError('Project directory, title and goal required')
    with contextlib.closing(connect(dbpath)) as db, db:return db.execute('INSERT INTO tasks(root,title,goal) VALUES(?,?,?)',(str(root),title,goal)).lastrowid

def get_task(db,tid):
    row=db.execute('SELECT id,root,title,goal,created FROM tasks WHERE id=?',(tid,)).fetchone()
    if row is None:raise KeyError(f'Unknown task {tid}')
    return dict(zip(['id','root','title','goal','created'],row))

def save(dbpath,indexdb,tid,summary,next_action,revisions=()):
    if not summary.strip() or not next_action.strip():raise ValueError('Summary and next action are required')
    with contextlib.closing(connect(dbpath)) as db, db:
        db.execute('BEGIN IMMEDIATE');task=get_task(db,tid);refs=[]
        for rid in sorted(set(revisions)):
            r=waypoints.revision(indexdb,rid)
            if r['root']!=task['root'] or not r['sha256']:raise ValueError('Evidence must belong to this project and refer to existing content')
            refs.append(dict(revision=rid,path=r['path'],sha256=r['sha256']))
        payload=json.dumps(refs,sort_keys=True);digest=hashlib.sha256(json.dumps([summary,next_action,refs],sort_keys=True).encode()).hexdigest()
        old=db.execute('SELECT id FROM checkpoints WHERE task=? AND digest=?',(tid,digest)).fetchone()
        if old:return old[0]
        parent=db.execute('SELECT max(id) FROM checkpoints WHERE task=?',(tid,)).fetchone()[0]
        return db.execute('INSERT INTO checkpoints(task,parent,summary,next_action,evidence,digest) VALUES(?,?,?,?,?,?)',(tid,parent,summary,next_action,payload,digest)).lastrowid

def show(dbpath,indexdb,tid,limit=10):
    if not 1<=limit<=100:raise ValueError('Limit must be 1–100')
    with contextlib.closing(connect(dbpath)) as db, db:
        task=get_task(db,tid);rows=db.execute('SELECT id,parent,summary,next_action,evidence,created FROM checkpoints WHERE task=? ORDER BY id DESC LIMIT ?',(tid,limit)).fetchall()
    results=[]
    with contextlib.closing(waypoints.connect(indexdb)) as idx:
        for cid,parent,summary,nxt,refs,created in rows:
            evidence=[]
            for r in json.loads(refs):
                current=idx.execute('SELECT r.id,r.digest FROM current c JOIN revisions r ON c.revision=r.id WHERE c.root=? AND c.path=?',(task['root'],r['path'])).fetchone()
                original=idx.execute('SELECT digest FROM revisions WHERE id=? AND root=? AND path=?',(r['revision'],task['root'],r['path'])).fetchone()
                state='missing_evidence' if not original or original[0]!=r['sha256'] else ('not_currently_indexed' if not current else ('same_content' if current[1]==r['sha256'] else 'changed'))
                evidence.append({**r,'indexed_status':state})
            results.append(dict(id=cid,parent=parent,summary=summary,next_action=nxt,evidence=evidence,created=created))
    return dict(task=task,checkpoints=results)

def list_tasks(dbpath):
    with contextlib.closing(connect(dbpath)) as db, db:return [dict(id=r[0],root=r[1],title=r[2],goal=r[3],created=r[4],latest_checkpoint=r[5]) for r in db.execute('SELECT t.id,t.root,t.title,t.goal,t.created,max(c.id) FROM tasks t LEFT JOIN checkpoints c ON c.task=t.id GROUP BY t.id ORDER BY t.id DESC')]

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=settings.HOME/'tasks-v03.sqlite');p.add_argument('--index-db',type=Path,default=settings.HOME/'source-waypoints.sqlite');s=p.add_subparsers(dest='cmd',required=True)
    n=s.add_parser('task-new');n.add_argument('root');n.add_argument('title');n.add_argument('goal')
    c=s.add_parser('task-save');c.add_argument('task',type=int);c.add_argument('summary');c.add_argument('next_action');c.add_argument('--revision',type=int,action='append',default=[])
    g=s.add_parser('task-show');g.add_argument('task',type=int);g.add_argument('--limit',type=int,default=10)
    s.add_parser('task-list');a=p.parse_args()
    if a.cmd=='task-new':r={'task':create(a.db,a.root,a.title,a.goal)}
    elif a.cmd=='task-save':r={'checkpoint':save(a.db,a.index_db,a.task,a.summary,a.next_action,a.revision)}
    elif a.cmd=='task-show':r=show(a.db,a.index_db,a.task,a.limit)
    else:r=list_tasks(a.db)
    print(json.dumps(r,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
