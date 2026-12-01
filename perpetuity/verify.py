"""Perpetuity v1: independent signed release verifier and journaled slot store.
Only owner-authorized code is executable. Same-user signed code is trusted,
not a sandbox. No release authority or credentials are stored in slots.
"""
import base64,fcntl,hashlib,io,json,os,platform,re,shutil,stat,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
MAX=32*1024*1024
MAX_FILE=8*1024*1024
REPO="Reblebro/Naroth"
FORMAT="naroth-release-v1"
FILES=re.compile(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.[A-Za-z0-9]+",re.ASCII)
HEX=re.compile("[a-f0-9]{64}",re.ASCII)
OID=re.compile("[a-f0-9]{40}",re.ASCII)
SLOT=re.compile(r"slot-[1-9][0-9]{0,8}-[a-f0-9]{64}",re.ASCII)
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode()
def parse(raw):
    def pairs(items):
        r={}
        for k,v in items:
            require(k not in r,"duplicate JSON key");r[k]=v
        return r
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("nonfinite JSON")))
def read(p,limit=MAX):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno());require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.getuid() and s.st_size<=limit,"unsafe file")
        raw=f.read(limit+1);require(len(raw)<=limit,"file too large");return raw
def sync(p):
    fd=os.open(p,os.O_DIRECTORY|os.O_RDONLY);os.fsync(fd);os.close(fd)
def atomic(p,raw):
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=".txn-")
    try:
        with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p);sync(p.parent)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def record(p,x):atomic(p,canon(x))
def get(p,default=None):
    if not p.exists() and not p.is_symlink():return default
    return parse(read(p,256*1024))
def validate_manifest(m,now=None):
    now=int(time.time()) if now is None else now
    base={"format","repository","sequence","commit","tree","platform","architecture","verifier","not_before","expires","bundle","files","model","state_schema","python_min"}
    require(type(m) is dict,"manifest object")
    v2=m.get("format")=="naroth-release-v2"
    require(set(m)==(base|{"delivery","signer","abi","dependency_lock_sha256","checkpoint_sha256"} if v2 else base),"manifest fields")
    require(m["format"] in (FORMAT,"naroth-release-v2") and m["repository"]==REPO and m["platform"]=="Linux" and m["architecture"]==platform.machine() and type(m["verifier"]) is int and m["verifier"]==1,"manifest identity")
    require(type(m["sequence"]) is int and 0<m["sequence"]<10**9 and all(type(m[x]) is str and OID.fullmatch(m[x]) for x in ("commit","tree")),"source identity")
    require(type(m["not_before"]) is int and type(m["expires"]) is int and m["not_before"]<=now<=m["expires"] and 0<m["expires"]-m["not_before"]<=90*86400,"approval validity")
    require(m["model"]=="preserve-installed" and type(m["state_schema"]) is int and m["state_schema"]==1 and m["python_min"]=="3.10","compatibility")
    b=m["bundle"];require(type(b) is dict and set(b)=={"sha256","size","asset_id"} and HEX.fullmatch(b["sha256"]) and type(b["size"]) is int and 0<b["size"]<=MAX and type(b["asset_id"]) is int and b["asset_id"]>=0,"bundle identity")
    fs=m["files"];require(type(fs) is dict and 2<=len(fs)<=400 and {"runtime.py","engine.py"}<=set(fs),"file manifest")
    names=set()
    for name,v in fs.items():
        require(type(name) is str and len(name)<=180 and FILES.fullmatch(name) and name.casefold() not in names and name not in ("manifest.json","signature.bin"),"file path");names.add(name.casefold())
        require(type(v) is dict and set(v)=={"size","sha256"} and type(v["size"]) is int and 0<v["size"]<=MAX_FILE and HEX.fullmatch(v["sha256"]),"file metadata")
    require(sum(v["size"] for v in fs.values())<=MAX,"expanded size")
    if v2:
        require(type(m["signer"]) is str and HEX.fullmatch(m["signer"]) and m["abi"]==sys.implementation.cache_tag,"signer/ABI")
        require(type(m["dependency_lock_sha256"]) is str and fs.get("dependency-lock.json",{}).get("sha256")==m["dependency_lock_sha256"],"dependency lock")
        require(m["checkpoint_sha256"] is None or type(m["checkpoint_sha256"]) is str and HEX.fullmatch(m["checkpoint_sha256"]),"checkpoint identity")
        d=m["delivery"];require(type(d) is dict and b["asset_id"]>0,"delivery identity")
        require(type(d.get("name")) is str and re.fullmatch("[A-Za-z0-9_.-]{1,100}",d["name"]),"asset name")
        if d.get("kind")=="release":
            require(set(d)=={"kind","release_id","tag","name"} and type(d["release_id"]) is int and d["release_id"]>0 and type(d["tag"]) is str and re.fullmatch("[A-Za-z0-9_.-]{1,100}",d["tag"]),"release delivery")
        else:
            require(set(d)=={"kind","run_id","name","archive_sha256","archive_size"} and d["kind"]=="actions-fixture" and type(d["run_id"]) is int and d["run_id"]>0 and HEX.fullmatch(d["archive_sha256"]) and type(d["archive_size"]) is int and 0<d["archive_size"]<=MAX+1024*1024,"fixture delivery")
    return m
def verify(raw,sig,key,now=None):
    require(len(raw)<=256*1024 and len(sig)==64,"signature bounds")
    m=parse(raw);require(canon(m)==raw,"noncanonical manifest")
    # Trust root is fixed at installation; never generated or replaced by a release.
    with tempfile.TemporaryDirectory() as t:
        t=Path(t);(t/"manifest").write_bytes(raw);(t/"signature").write_bytes(sig);(t/"key").write_bytes(read(key,8192))
        r=subprocess.run(["/usr/bin/openssl","pkeyutl","-verify","-pubin","-inkey",str(t/"key"),"-rawin","-in",str(t/"manifest"),"-sigfile",str(t/"signature")],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
        require(r.returncode==0,"unauthorized manifest signature")
    if m.get("format")=="naroth-release-v2":require(m["signer"]==sha(read(key,8192)),"signer fingerprint")
    return validate_manifest(m,now)
def slotname(m,raw):return "slot-"+str(m["sequence"])+"-"+sha(raw)
def verify_files(slot,m):
    require(slot.is_dir() and not slot.is_symlink(),"slot missing")
    found=set()
    for base,dirs,files in os.walk(slot,followlinks=False):
        for n in dirs:require(not (Path(base)/n).is_symlink(),"slot symlink")
        for n in files:
            f=Path(base)/n;rel=f.relative_to(slot).as_posix()
            if rel in ("manifest.json","signature.bin"):continue
            require(rel in m["files"],"extra slot file");v=m["files"][rel];raw=read(f,MAX_FILE)
            require(len(raw)==v["size"] and sha(raw)==v["sha256"],"slot content mismatch");found.add(rel)
    require(found==set(m["files"]),"missing slot file")
def stage(root,raw,sig,bundle,key):
    m=verify(raw,sig,key);b=m["bundle"];require(len(bundle)==b["size"] and sha(bundle)==b["sha256"],"bundle digest")
    dest=root/"slots"/slotname(m,raw)
    if dest.exists():
        require(read(dest/"manifest.json")==raw and read(dest/"signature.bin")==sig,"slot identity");verify_files(dest,m);return dest
    require(len([x for x in (root/"slots").iterdir() if SLOT.fullmatch(x.name)])<8,"slot capacity; review required")
    require(shutil.disk_usage(root).free>=2*MAX,"disk headroom")
    with tempfile.TemporaryDirectory(dir=root/"slots",prefix=".stage-") as t:
        tmp=Path(t)/"payload";tmp.mkdir()
        with zipfile.ZipFile(io.BytesIO(bundle)) as z:
            entries=z.infolist();require(len(entries)==len(m["files"]),"archive count")
            seen=set()
            for i in entries:
                name=i.filename;require(name in m["files"] and name not in seen and not i.is_dir() and not i.flag_bits&1,"archive path")
                mode=(i.external_attr>>16)&0xffff;require(stat.S_IFMT(mode) in (0,stat.S_IFREG),"archive special file")
                v=m["files"][name];require(i.file_size==v["size"] and 0<i.file_size<=MAX_FILE,"archive size")
                with z.open(i) as f:content=f.read(v["size"]+1)
                require(len(content)==v["size"] and sha(content)==v["sha256"],"file digest")
                path=tmp/name;path.parent.mkdir(parents=True,exist_ok=True);atomic(path,content);seen.add(name)
            require(seen==set(m["files"]),"archive missing files")
        atomic(tmp/"manifest.json",raw);atomic(tmp/"signature.bin",sig);verify_files(tmp,m)
        for b0,dirs,_ in os.walk(tmp,topdown=False):sync(Path(b0))
        os.rename(tmp,dest);sync(dest.parent)
    return dest
def pointer(root,name):
    p=root/name
    if not p.exists() and not p.is_symlink():return None
    require(p.is_symlink(),"pointer type");v=os.readlink(p)
    require(v.startswith("slots/") and SLOT.fullmatch(v[6:]),"pointer scope")
    return v[6:]
def set_pointer(root,name,target):
    p=root/name
    if target is None:p.unlink(missing_ok=True);sync(root);return
    require(SLOT.fullmatch(target) and (root/"slots"/target).is_dir() and not (root/"slots"/target).is_symlink(),"slot target")
    tmp=root/(".link-"+str(time.time_ns()));tmp.symlink_to("slots/"+target)
    try:os.replace(tmp,p);sync(root)
    finally:tmp.unlink(missing_ok=True)
def installed(root,name,key):
    require(type(name) is str and SLOT.fullmatch(name),"installed identity");p=root/"slots"/name
    raw=read(p/"manifest.json",256*1024);m=parse(raw)
    # Expiration governs *new* activation, not offline use of previously approved bytes.
    m=verify(raw,read(p/"signature.bin",64),key,now=m["not_before"])
    require(slotname(m,raw)==name,"installed manifest identity");verify_files(p,m);return p,m
def ledger(root):
    a=get(root/"ledger.json",{"high":0,"seen":{},"quarantined":[],"halted":False})
    require(type(a) is dict and set(a)=={"high","seen","quarantined","halted"} and type(a["high"]) is int and type(a["seen"]) is dict and type(a["quarantined"]) is list and type(a["halted"]) is bool,"ledger schema")
    return a
def model_contract(root):
    """Local owner policy, never supplied by a release bundle."""
    control=root/"control";cfg=get(control/"install.json",{})
    digest=cfg.get("model_contract_sha256")
    path=control/"model.json"
    if digest is None:
        require(not path.exists() and not path.is_symlink(),"unexpected model contract")
        return None
    raw=read(path,8192);require(HEX.fullmatch(digest) and sha(raw)==digest,"model contract digest")
    c=parse(raw)
    require(type(c) is dict and set(c)=={"format","checkpoint","sha256","probe_output_sha256","architecture","torch"} and c["format"]=="perpetuity-native-contract-v1" and c["architecture"]=="byte" and c["torch"]=="2.6.0+cpu","model contract")
    require(type(c["checkpoint"]) is str and Path(c["checkpoint"]).is_absolute() and all(type(c[k]) is str and HEX.fullmatch(c[k]) for k in ("sha256","probe_output_sha256")),"model identity")
    p=Path(c["checkpoint"]);require(not p.resolve().is_relative_to(root.resolve()),"checkpoint must be outside release store")
    return c
def channel_policy(root,channel,m):
    cfg=get(root/"control/install.json",{})
    if channel=="github" or channel.startswith("github-fixture:"):
        require(m["format"]=="naroth-release-v2","v2 required for network delivery")
        fixture=channel.startswith("github-fixture:")
        require(m["delivery"]["kind"]==("actions-fixture" if fixture else "release"),"channel authority")
        if fixture:
            require(cfg.get("fixture_mode") is True and root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()),"fixture scope")
        else:require(not cfg.get("fixture_mode"),"fixture trust cannot authorize production")
        c=model_contract(root);require(m["checkpoint_sha256"]==(c["sha256"] if c else None),"checkpoint policy")
    elif m["format"]=="naroth-release-v2":
        require(False,"v2 network envelope on local-only channel")
def verify_policy(root,key,channel):
    cfg=get(root/"control/install.json")
    require(type(cfg) is dict and cfg["channel"]==channel and cfg["trust_sha256"]==sha(read(key,8192)) and Path(cfg["root"])==root,"installed trust policy")
def collect(root,key,extra=()):
    """Called only under the control lock and exclusive work lease.
    Retain active, rollback, pending, and all quarantined slots. Preserve signed
    identities of retired healthy slots before removing their reproducible bytes.
    """
    l=ledger(root);pending=get(root/"pending.json",{})
    protect={x for x in (pointer(root,"current"),pointer(root,"previous"),*pending.values(),*l["quarantined"],*extra) if isinstance(x,str) and SLOT.fullmatch(x)}
    evidence=root/"retired";evidence.mkdir(mode=0o700,exist_ok=True)
    require(not evidence.is_symlink(),"retention root")
    removed=[];keep_cache=set()
    for p in sorted((root/"slots").iterdir()):
        if not SLOT.fullmatch(p.name):continue
        require(p.is_dir() and not p.is_symlink(),"retention slot")
        slot,m=installed(root,p.name,key)
        if p.name in protect:
            keep_cache.add(m["bundle"]["sha256"]);continue
        raw=read(slot/"manifest.json",262144);sig=read(slot/"signature.bin",64)
        require(len(list(evidence.glob("*.json")))<4096,"retention receipt budget")
        record(evidence/(p.name+".json"),dict(manifest=base64.b64encode(raw).decode(),signature=base64.b64encode(sig).decode(),retired_at=int(time.time())))
        # Rename out of the live slot namespace before removing verified bytes.
        trash=root/"slots"/(".retire-"+p.name);require(not trash.exists() and not trash.is_symlink(),"retirement conflict")
        os.rename(p,trash);sync(trash.parent);shutil.rmtree(trash);sync(trash.parent);removed.append(p.name)
    for p in (root/"slots").glob(".retire-slot-*"):
        name=p.name.removeprefix(".retire-")
        require(SLOT.fullmatch(name) and name not in protect and (evidence/(name+".json")).is_file() and p.is_dir() and not p.is_symlink(),"interrupted retirement")
        # Never traverse a symlink or hardlink when cleaning an interrupted slot.
        for directory,dirs,files in os.walk(p,followlinks=False):
            for n in dirs:require(not (Path(directory)/n).is_symlink(),"retire symlink")
            for n in files:read(Path(directory)/n)
        shutil.rmtree(p);sync(p.parent)
    for p in (root/"cache").glob("*.zip"):
        require(HEX.fullmatch(p.stem) and not p.is_symlink(),"cache identity")
        if p.stem not in keep_cache:
            require(sha(read(p))==p.stem,"cache integrity");p.unlink();sync(p.parent)
    return removed
def identify(m,raw):return dict(sequence=m["sequence"],manifest_sha256=sha(raw),commit=m["commit"],tree=m["tree"])
