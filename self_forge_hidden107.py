"""Independent behavioral witness. This file is excluded from installed worker slots.
Uses real SQLite connections and an injected SQL failure to verify transaction rollback.
The failure injection is a negative control, not a claimed discovered defect."""
import contextlib,importlib,io,json,sqlite3,sys,tempfile
from pathlib import Path
sys.path.insert(0,"/work")
REAL=sqlite3.connect
def need(ok,msg):
    if not ok:raise ValueError(msg)
def measure(fn,fail=None):
    created=[]
    class Connection(sqlite3.Connection):
        def execute(self,sql,*a,**k):
            if fail and sql.strip().upper().startswith(fail):raise sqlite3.OperationalError("fixture rollback")
            return super().execute(sql,*a,**k)
    def connect(*a,**k):
        db=REAL(*a,**k,factory=Connection);created.append(db);return db
    sqlite3.connect=connect
    try:
        value=fn();error=None
    except (Exception,SystemExit) as ex:
        value=None;error=["SystemExit",ex.code] if isinstance(ex,SystemExit) else type(ex).__name__
    finally:sqlite3.connect=REAL
    opened=len(created);closed=0
    for c in created:
        try:sqlite3.Connection.execute(c,"SELECT 1")
        except sqlite3.ProgrammingError:closed+=1
        finally:c.close()
    return dict(opened=opened,closed=closed,value=value,error=error)
def query(path,sql):
    with contextlib.closing(REAL(path)) as db:return db.execute(sql).fetchall()
def activity(path):
    m=importlib.import_module("activity_monitor");folder=path/"reports";folder.mkdir();db=path/"activity.sqlite"
    t=17*1800+49
    (folder/"mailbox-receipt.json").write_text(json.dumps(dict(format="seth-receipt-v1",replies=[dict(status="ok"),dict(status="missing")])))
    a=measure(lambda:m.collect(folder,db,t));need(a["error"] is None and a["opened"]==1,"collect")
    row=query(db,"SELECT bucket,samples FROM slots");need(row==[(17*1800,1)],"initial commit")
    b=measure(lambda:m.collect(folder,db,t+1801),"DELETE FROM SLOTS")
    need(b["error"]=="OperationalError" and b["opened"]==1,"injected failure")
    need(query(db,"SELECT bucket,samples FROM slots")==row,"rollback after insert")
    c=measure(lambda:m.history(db));need(c["error"] is None and c["opened"]==1 and len(c["value"])==1,"history")
    return dict(collect=a,rollback=b,history=c,persisted=row)
def room(path):
    m=importlib.import_module("collaboration_room");folder=path/"reports";folder.mkdir();db=path/"room.sqlite"
    (folder/"mailbox-receipt.json").write_text(json.dumps(dict(format="seth-receipt-v1",replies=[dict(action="note",note="independent",status="ok")])))
    a=measure(lambda:m.collect(folder,db,99));b=measure(lambda:m.history(db))
    need(a["error"] is None and b["error"] is None and len(b["value"])==1,"control behavior")
    need(a["opened"]==a["closed"]==b["opened"]==b["closed"]==1,"known good ownership control")
    return dict(collect=a,history=b)
def runtime(path):
    m=importlib.import_module("runtime")
    def call(lines,preflight=False):
        old=sys.argv,sys.stdin;out=io.StringIO();sys.argv=["runtime.py","--state",str(path),"--identity","independent"];sys.stdin=io.StringIO(lines)
        if preflight:sys.argv.append("--preflight")
        try:
            with contextlib.redirect_stdout(out):m.main()
        finally:sys.argv,sys.stdin=old
        rows=[json.loads(x) for x in out.getvalue().splitlines()]
        for r in rows:
            need(r.pop("source")==__import__("hashlib").sha256(Path(m.__file__).read_bytes()).hexdigest(),"runtime source receipt")
            if "pid" in r:need(type(r.pop("pid")) is int,"pid")
        return rows
    a=measure(lambda:call("",True));need(a["error"] is None and a["opened"]==1 and a["value"]==[dict(protocol=1,ready=True)],"preflight")
    nonce="b7"*16;nonce2="f3"*16
    b=measure(lambda:call(json.dumps(dict(nonce=nonce))+"\n"+json.dumps(dict(nonce=nonce2))+"\n"))
    need(b["error"] is None and b["opened"]==1 and [r["nonce"] for r in b["value"]]==[nonce,nonce2],"live health")
    db=path/"perpetuity-health.sqlite";need(query(db,"SELECT nonce FROM health")==[(nonce2,)],"health commit")
    c=measure(lambda:call("{\"nonce\":\"malformed\"}\n"))
    need(c["error"]==["SystemExit",3] and c["opened"]==1 and query(db,"SELECT nonce FROM health")==[(nonce2,)],"malformed input preserves previous data")
    return dict(preflight=a,serve=b,invalid=c)
out={}
for name,f in (("activity_monitor",activity),("collaboration_room",room),("runtime",runtime)):
    with tempfile.TemporaryDirectory() as t:out[name]=f(Path(t))
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observations=out),sort_keys=True),flush=True)
