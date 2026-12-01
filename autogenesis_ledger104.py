"""Additive development DAG tables in the existing Ascension tasks.sqlite.
Single cooperative worker; durable receipts and attempt reservations, not mutable
progress messages. No production commits, signing, deployment or remote effects.
"""
import contextlib,hashlib,json,os,re,sqlite3,time
from pathlib import Path
MAX_TASKS=128
MAX_RECEIPT=256*1024
STAGES=("reproduced","planned","proposed","tested","awaiting_review")
TERMINAL=("awaiting_review","failed","completed")
HEX=re.compile("[0-9a-f]{64}")
def require(ok,msg):
    if not ok:raise ValueError(msg)
def canonical(obj):return json.dumps(obj,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))
def digest(obj):return hashlib.sha256(canonical(obj).encode()).hexdigest()
@contextlib.contextmanager
def connect(path):
    path=Path(path);require(not path.is_symlink(),"database symlink")
    c=sqlite3.connect(path,timeout=5,isolation_level=None)
    try:
        c.execute("PRAGMA foreign_keys=ON");c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA synchronous=FULL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS dev_schema(version INTEGER PRIMARY KEY CHECK(version=1));
        INSERT OR IGNORE INTO dev_schema VALUES(1);
        CREATE TABLE IF NOT EXISTS dev_tasks(id TEXT PRIMARY KEY,spec TEXT NOT NULL,phase TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS dev_edges(task TEXT REFERENCES dev_tasks(id),dependency TEXT REFERENCES dev_tasks(id),PRIMARY KEY(task,dependency),CHECK(task<>dependency));
        CREATE TABLE IF NOT EXISTS dev_blobs(digest TEXT PRIMARY KEY,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS dev_events(task TEXT REFERENCES dev_tasks(id),seq INTEGER NOT NULL,phase TEXT NOT NULL,body TEXT REFERENCES dev_blobs(digest),previous TEXT NOT NULL,chain TEXT NOT NULL,PRIMARY KEY(task,seq),UNIQUE(task,phase));
        CREATE TABLE IF NOT EXISTS dev_attempts(task TEXT REFERENCES dev_tasks(id),stage TEXT NOT NULL,attempt INTEGER NOT NULL,started INTEGER NOT NULL,status TEXT NOT NULL,PRIMARY KEY(task,stage,attempt));
        """)
        require(c.execute("SELECT version FROM dev_schema").fetchall()==[(1,)],"unsupported schema")
        yield c
    finally:c.close()
@contextlib.contextmanager
def tx(c):
    c.execute("BEGIN IMMEDIATE")
    try:yield;c.commit()
    except BaseException:c.rollback();raise
def submit(c,spec,deps=()):
    keys={"format","repo","base","target","source_sha256","policy_sha256","model_sha256","sandbox","budget_seconds","priority"}
    require(type(spec) is dict and set(spec)==keys and spec["format"]=="naroth-dev-task-v1" and spec["repo"]=="Reblebro/Naroth","task schema")
    require(re.fullmatch("[a-f0-9]{40}",spec["base"]) and all(HEX.fullmatch(spec[k]) for k in ("source_sha256","policy_sha256")),"source identity")
    require(type(spec["model_sha256"]) is list and 1<=len(spec["model_sha256"])<=3 and all(HEX.fullmatch(x) for x in spec["model_sha256"]),"model identity")
    require(re.fullmatch("sha256:[a-f0-9]{64}",spec["sandbox"]) and re.fullmatch("[a-z0-9-]{1,80}",spec["target"]) and type(spec["budget_seconds"]) is int and 1<=spec["budget_seconds"]<=600 and type(spec["priority"]) is int,"task bounds")
    deps=sorted(set(deps));require(len(deps)<=16 and all(HEX.fullmatch(x) for x in deps),"dependencies")
    spec=dict(spec,dependencies=deps);ident=digest(spec);body=canonical(spec)
    with tx(c):
        old=c.execute("SELECT spec FROM dev_tasks WHERE id=?",(ident,)).fetchone()
        if old:require(old[0]==body,"task identity collision");return ident
        require(c.execute("SELECT count(*) FROM dev_tasks").fetchone()[0]<MAX_TASKS,"task capacity")
        for dep in deps:require(dep!=ident and c.execute("SELECT 1 FROM dev_tasks WHERE id=?",(dep,)).fetchone(),"missing/cyclic dependency")
        c.execute("INSERT INTO dev_tasks VALUES(?,?,?,?)",(ident,body,"queued",int(time.time())))
        c.executemany("INSERT INTO dev_edges VALUES(?,?)",[(ident,x) for x in deps])
    return ident
def task(c,ident):
    row=c.execute("SELECT spec,phase FROM dev_tasks WHERE id=?",(ident,)).fetchone()
    require(row is not None,"unknown task");spec=json.loads(row[0]);require(digest(spec)==ident,"immutable spec drift")
    deps=[x[0] for x in c.execute("SELECT dependency FROM dev_edges WHERE task=? ORDER BY dependency",(ident,))]
    require(deps==spec["dependencies"],"dependency drift")
    events={};prev=ident
    for seq,phase,h,link,chain,body in c.execute("SELECT e.seq,e.phase,e.body,e.previous,e.chain,b.body FROM dev_events e LEFT JOIN dev_blobs b ON e.body=b.digest WHERE task=? ORDER BY seq",(ident,)):
        require(seq==len(events)+1 and seq<=len(STAGES) and phase==STAGES[seq-1] and link==prev and body is not None and digest(json.loads(body))==h and chain==digest([ident,seq,phase,h,link]),"receipt chain corrupted")
        events[phase]=json.loads(body);prev=chain
    expected=STAGES[len(events)-1] if events else "queued"
    require(row[1] in (expected,"paused","interrupted","failed","completed"),"phase drift")
    return spec,row[1],events,prev
def next_task(c):
    rows=[]
    for ident,phase in c.execute("SELECT id,phase FROM dev_tasks"):
        if phase in TERMINAL or phase=="paused":continue
        spec,_,events,_=task(c,ident)
        if any(task(c,x)[1] not in ("awaiting_review","completed") for x in spec["dependencies"]):continue
        rows.append((-spec["priority"],ident))
    return min(rows)[1] if rows else None
def begin(c,ident):
    with tx(c):
        spec,phase,events,_=task(c,ident)
        require(phase not in TERMINAL and phase!="paused" and len(events)<len(STAGES),"task unavailable")
        stage=STAGES[len(events)]
        c.execute("UPDATE dev_attempts SET status='interrupted' WHERE task=? AND stage=? AND status='running'",(ident,stage))
        n=c.execute("SELECT count(*) FROM dev_attempts WHERE task=? AND stage=?",(ident,stage)).fetchone()[0]+1
        if n>3:c.execute("UPDATE dev_tasks SET phase='failed' WHERE id=?",(ident,));return None
        c.execute("INSERT INTO dev_attempts VALUES(?,?,?,?,?)",(ident,stage,n,int(time.time()),"running"))
    return stage,n
def finish(c,ident,stage,attempt,receipt):
    body=canonical(receipt);require(len(body.encode())<=MAX_RECEIPT,"receipt bound");h=digest(receipt)
    with tx(c):
        _,phase,events,prev=task(c,ident)
        require(stage==STAGES[len(events)] and phase not in TERMINAL and phase!="paused","out of order")
        require(c.execute("SELECT status FROM dev_attempts WHERE task=? AND stage=? AND attempt=?",(ident,stage,attempt)).fetchone()==("running",),"attempt ownership")
        seq=len(events)+1;chain=digest([ident,seq,stage,h,prev])
        c.execute("INSERT OR IGNORE INTO dev_blobs VALUES(?,?)",(h,body))
        c.execute("INSERT INTO dev_events VALUES(?,?,?,?,?,?)",(ident,seq,stage,h,prev,chain))
        c.execute("UPDATE dev_attempts SET status='committed' WHERE task=? AND stage=? AND attempt=?",(ident,stage,attempt))
        c.execute("UPDATE dev_tasks SET phase=? WHERE id=?",(stage,ident))
    return chain
def pause(c,ident,paused=True):
    with tx(c):
        _,phase,events,_=task(c,ident);require(phase not in TERMINAL,"terminal task")
        c.execute("UPDATE dev_tasks SET phase=? WHERE id=?",("paused" if paused else STAGES[len(events)-1] if events else "queued",ident))
