#!/usr/bin/env python3
"""Opt-in, user-level activation of explicitly announced Seth releases."""
import argparse, base64, fcntl, hashlib, json, os, re, resource, shutil, stat
import subprocess, tempfile, time, urllib.request
from pathlib import Path

HOME = Path.home()
ROOT = HOME / '.local/share/seth-activation'
APP = HOME / '.local/share/seth-native-v49/app'
LAUNCHER = HOME / '.local/bin/seth-native49'
ROOM = HOME / 'Downloads/seth-native-v49/collaboration_room.py'
PUBLIC = HOME / '.local/share/reblebro-observatory/index.html'
REPO = 'repos/Reblebro/Seth'
UI = 'seth-extra%2Fworkspace-ui'
OID = re.compile('[a-f0-9]{40}', re.ASCII)
NAME = re.compile('[A-Za-z0-9_-]+[.](?:py|json|jsonl)', re.ASCII)
ART_LIMIT = 1024 * 1024
LIMIT = 8 * 1024 * 1024
ART = ROOT / 'artwork.json'
HOOK = r'''
# SETH_MANAGED_ART_V1
def managed_art_style():
    try:
        p = Path.home() / '.local/share/seth-activation/artwork.json'
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_size > 1048576:
                raise ValueError('invalid managed artwork')
            data = json.loads(f.read(1048577))
        if set(data) != {'format','css','scene'} or data['format'] != 'seth-art-v1':
            raise ValueError('invalid managed artwork')
        css, encoded = data['css'], data['scene']
        if type(css) is not str or len(css) > 65536 or any(c in css for c in '<>\\') or '@import' in css.lower():
            raise ValueError('invalid artwork CSS')
        def checked_inline(match):
            image=base64.b64decode(match.group(1),validate=True)
            if not 12<=len(image)<=65536 or image[:4]!=b'RIFF' or image[8:12]!=b'WEBP' or int.from_bytes(image[4:8],'little')+8!=len(image):
                raise ValueError('invalid side artwork')
            return ''
        rest = re.sub(r'url\("data:image/webp;base64,([A-Za-z0-9+/=]+)"\)', checked_inline, css)
        if 'url(' in rest.lower().replace('url("@scene@")','') or css.count('@scene@') < 1:
            raise ValueError('invalid artwork reference')
        raw = base64.b64decode(encoded, validate=True)
        if not 12 <= len(raw) <= 524288 or raw[:4] != b'RIFF' or raw[8:12] != b'WEBP' or int.from_bytes(raw[4:8],'little')+8 != len(raw):
            raise ValueError('invalid WebP')
        return css.replace('@scene@','data:image/webp;base64,'+encoded)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return waypoint_art_style()

'''

def sha(raw):
    return hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()

def read(path, limit=LIMIT):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>limit:
            raise ValueError('unsafe local file')
        data=f.read(limit+1)
    if len(data)>limit: raise ValueError('file too large')
    return data

def atomic(path, raw, mode=0o600):
    fd,tmp=tempfile.mkstemp(prefix='.incoming-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp,mode); os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def record(path,data):
    atomic(path,(json.dumps(data,indent=2)+'\n').encode())

def run(args, **kw):
    return subprocess.run(args,check=True,timeout=kw.pop('timeout',90),**kw)

def gh(endpoint, limit=LIMIT, raw=False):
    cmd=['gh','api','--hostname','github.com','--method','GET']
    if raw: cmd+=['-H','Accept: application/vnd.github.raw+json']
    cmd+=[REPO+'/'+endpoint]
    def bound(): resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))
    with tempfile.TemporaryFile() as f:
        run(cmd,stdout=f,stderr=subprocess.DEVNULL,preexec_fn=bound,timeout=90,cwd=HOME)
        f.seek(0); data=f.read(limit+1)
    if len(data)>limit: raise ValueError('response too large')
    return data

def blob(oid,size):
    if type(oid) is not str or not OID.fullmatch(oid) or type(size) is not int or not 0<size<=LIMIT:
        raise ValueError('invalid blob metadata')
    raw=gh('git/blobs/'+oid,limit=min(LIMIT,size*2+4096),raw=True)
    if sha(raw)!=oid:
        item=json.loads(raw)
        if item.get('encoding')!='base64': raise ValueError('invalid blob response')
        raw=base64.b64decode(''.join(item['content'].split()),validate=True)
    if len(raw)!=size or sha(raw)!=oid: raise ValueError('blob integrity mismatch')
    return raw

def announcement(path,ref,kind):
    data=json.loads(gh('contents/'+path+'?ref='+ref,limit=65536,raw=True))
    if type(data) is not dict or data.get('format')!=kind or type(data.get('sequence')) is not int or not 0<data['sequence']<=1000000:
        raise ValueError('invalid release announcement')
    return data

def tree(commit):
    if type(commit) is not str or not OID.fullmatch(commit): raise ValueError('invalid commit')
    item=json.loads(gh('git/commits/'+commit))
    if item.get('sha')!=commit or not OID.fullmatch(item['tree']['sha']): raise ValueError('commit mismatch')
    data=json.loads(gh('git/trees/'+item['tree']['sha']))
    if data.get('truncated'): raise ValueError('incomplete tree')
    return data['tree']

def pointer(name,target):
    tmp=ROOT/('.link-'+str(time.time_ns()))
    try:
        tmp.symlink_to(target.name); os.replace(tmp,ROOT/name)
    finally: tmp.unlink(missing_ok=True)

def current():
    p=ROOT/'current'
    if not p.is_symlink():
        if p.exists(): raise ValueError('invalid runtime pointer')
        return 0,None
    name=os.readlink(p)
    m=re.fullmatch(r'runtime-(\d+)-([a-f0-9]{40})-[0-9]+',name)
    if not m or not (ROOT/name).is_dir() or (ROOT/name).is_symlink(): raise ValueError('invalid runtime target')
    return int(m[1]), ROOT/name

def interpreter():
    marker=APP/'.system-python'
    p=Path(read(marker,4096).decode().strip()) if marker.is_file() else APP/'.venv/bin/python'
    if not p.is_absolute() or not os.access(p,os.X_OK): raise ValueError('native interpreter unavailable')
    return p

def smoke_runtime(stage):
    model=HOME/'.local/state/seth-room/model-cache/current.pt'
    if not model.is_file(): model=HOME/'.local/share/seth-native/development-v49/best.pt'
    if model.is_symlink() or not model.is_file() or model.stat().st_size>128*1024*1024: raise ValueError('no compatible installed checkpoint to test')
    with tempfile.TemporaryDirectory(prefix='seth-smoke-') as tmp:
        p=Path(tmp)/'checkpoint.pt'; shutil.copyfile(model,p)
        env={'PATH':'/usr/bin:/bin','HOME':tmp,'SETH_NATIVE_HOME':tmp,'OMP_NUM_THREADS':'2','MKL_NUM_THREADS':'2','PYTHONDONTWRITEBYTECODE':'1','LANG':'C.UTF-8'}
        cmd=[str(interpreter()),str(stage/'native.py')]
        info=run(cmd+['info','--model',str(p)],env=env,cwd=stage,capture_output=True,timeout=90)
        data=json.loads(info.stdout)
        if type(data.get('parameters')) is not int or data['parameters']<1: raise ValueError('invalid model smoke result')
        run(cmd+['complete','--model',str(p),'--tokens','2','--','Hello'],env=env,cwd=stage,capture_output=True,timeout=90)

# Forge review: journaled pointer activation and independently observed
# post-switch process health. Existing announcement authority is unchanged.
RUNTIME_TARGET=re.compile(r'runtime-(\d+)-([a-f0-9]{40})-[0-9]+',re.ASCII)

def sync_runtime_root():
    fd=os.open(ROOT,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def target_name(name):
    if name is None:return None
    if type(name) is not str or not RUNTIME_TARGET.fullmatch(name):
        raise ValueError('invalid journal runtime target')
    p=ROOT/name
    if not p.is_dir() or p.is_symlink():raise ValueError('missing journal runtime target')
    return p

def named_pointer(name):
    p=ROOT/name
    if p.is_symlink():return target_name(os.readlink(p))
    if p.exists():raise ValueError('invalid runtime pointer')
    return None

def restore_pointer(name,target):
    if target is None:
        p=ROOT/name
        if p.exists() and not p.is_symlink():raise ValueError('unexpected runtime pointer')
        p.unlink(missing_ok=True)
    else:pointer(name,target)
    sync_runtime_root()

def runtime_identity(target):
    if target is None:return 0,None
    m=RUNTIME_TARGET.fullmatch(target.name)
    if not m:raise ValueError('invalid runtime identity')
    return int(m[1]),m[2]

def runtime_record(journal,status,healthy):
    installed=named_pointer('current');seq,commit=runtime_identity(installed)
    data=dict(format='seth-runtime-health-v1',status=status,
        candidate_sequence=journal['sequence'],candidate_commit=journal['commit'],
        installed_sequence=seq,installed_commit=commit,health_verified=healthy,
        checked=int(time.time()),scope='selected runtime pointer and subprocess smoke; not persistent service or model intelligence')
    record(ROOT/'runtime-health.json',data);sync_runtime_root()
    return data

def read_runtime_journal():
    p=ROOT/'runtime-pending.json'
    if not p.exists() and not p.is_symlink():return None
    data=json.loads(read(p,8192))
    if type(data) is not dict or set(data)!={'format','old','previous','candidate','sequence','commit'} or data['format']!='seth-runtime-pending-v1':
        raise ValueError('invalid runtime journal')
    old=target_name(data['old']);previous=target_name(data['previous']);candidate=target_name(data['candidate'])
    if candidate is None or type(data['sequence']) is not int or not OID.fullmatch(data['commit']) or runtime_identity(candidate)!=(data['sequence'],data['commit']) or runtime_identity(old)[0]>=data['sequence']:
        raise ValueError('journal identity mismatch')
    return data,old,previous,candidate

def read_runtime_health():
    p=ROOT/'runtime-health.json'
    if not p.exists() and not p.is_symlink():return None
    data=json.loads(read(p,8192))
    if (type(data) is not dict or data.get('format')!='seth-runtime-health-v1'
        or data.get('status') not in ('confirmed','rolled_back','rollback_unverified')
        or type(data.get('candidate_sequence')) is not int or not 0<data['candidate_sequence']<=1000000
        or type(data.get('candidate_commit')) is not str or not OID.fullmatch(data['candidate_commit'])
        or type(data.get('health_verified')) is not bool):
        raise ValueError('invalid runtime health receipt')
    return data

def rollback_runtime():
    item=read_runtime_journal()
    if item is None:return None
    journal,old,previous,candidate=item
    # Refuse to overwrite an independently moved pointer.
    if named_pointer('current') not in (old,candidate):raise ValueError('runtime changed during activation')
    restore_pointer('current',old);restore_pointer('previous',previous)
    try:
        smoke_runtime(ROOT/'current' if old else APP)
        if named_pointer('current')!=old:raise ValueError('runtime changed during rollback health')
    except Exception:
        runtime_record(journal,'rollback_unverified',False)
        raise
    runtime_record(journal,'rolled_back',True)
    (ROOT/'runtime-pending.json').unlink();sync_runtime_root()
    return 'rolled back '+journal['commit'][:12]

def recover_runtime():
    item=read_runtime_journal()
    if item is None:return None
    journal,_,_,_=item
    health=read_runtime_health()
    if health and health['status']=='rollback_unverified' and health['candidate_commit']==journal['commit']:
        raise ValueError('previous rollback health unresolved; review required')
    # Even a crash after switching but before clearing the journal rolls back
    # conservatively. No remote announcement or network is needed for recovery.
    return rollback_runtime()

def verify_runtime_files(target,entries):
    for entry in entries:
        raw=read(target/entry['path'])
        if len(raw)!=entry['size'] or sha(raw)!=entry['sha']:
            raise ValueError('selected runtime file integrity mismatch')

def activate_runtime(target,old,announcement,entries):
    if named_pointer('current')!=old:raise ValueError('runtime changed during staging')
    previous=named_pointer('previous')
    journal=dict(format='seth-runtime-pending-v1',old=old.name if old else None,
        previous=previous.name if previous else None,candidate=target.name,
        sequence=announcement['sequence'],commit=announcement['commit'])
    record(ROOT/'runtime-pending.json',journal);sync_runtime_root()
    try:
        restore_pointer('current',target)
        if named_pointer('current')!=target:raise ValueError('wrong selected runtime')
        verify_runtime_files(target,entries)
        # Execute the real selected runtime path, not merely the stage.
        smoke_runtime(ROOT/'current')
        if named_pointer('current')!=target:raise ValueError('runtime pointer moved during health')
        verify_runtime_files(target,entries)
        if old:restore_pointer('previous',old)
        runtime_record(journal,'confirmed',True)
    except Exception:
        rollback_runtime()
        return 'rolled back unhealthy '+announcement['commit'][:12]
    (ROOT/'runtime-pending.json').unlink();sync_runtime_root()
    return 'activated '+announcement['version']+' '+announcement['commit'][:12]

def runtime():
    recovered=recover_runtime()
    if recovered:return recovered
    a=announcement('collaboration/runtime-activation.json','main','seth-runtime-activation-v1')
    if set(a)!={'format','sequence','commit','version'} or type(a['version']) is not str or not re.fullmatch(r'v0\.[0-9]{1,6}(?:-source)?',a['version']): raise ValueError('invalid runtime release')
    seq,old=current()
    if type(a['commit']) is not str or not OID.fullmatch(a['commit']): raise ValueError('invalid runtime commit')
    failed=read_runtime_health()
    if failed and failed['status'] in ('rolled_back','rollback_unverified') and a['sequence']<=failed['candidate_sequence']:
        return 'deferred: quarantined runtime sequence'
    if a['sequence']<seq: raise ValueError('runtime downgrade refused')
    if a['sequence']==seq:
        if old and old.name.split('-')[2]!=a['commit']: raise ValueError('sequence reused for different commit')
        return 'current'
    entries=[x for x in tree(a['commit']) if NAME.fullmatch(x.get('path','')) and x.get('type')=='blob' and x.get('mode') in ('100644','100755')]
    if not 1<=len(entries)<=400 or sum(x['size'] for x in entries)>32*1024*1024: raise ValueError('runtime tree bounds')
    if not {'native.py','runtime_profile.py','fast_decode.py','settings.py','hardware.py'}.issubset({x['path'] for x in entries}): raise ValueError('runtime incomplete')
    stage=Path(tempfile.mkdtemp(prefix='.runtime-',dir=ROOT))
    try:
        for e in entries:
            name=e['path']; raw=None
            for base in [old,APP]:
                if base:
                    try:
                        local=read(base/name)
                        if len(local)==e['size'] and sha(local)==e['sha']: raw=local; break
                    except (OSError,ValueError): pass
            if raw is None: raw=blob(e['sha'],e['size'])
            if name.endswith('.py'): compile(raw,name,'exec')
            atomic(stage/name,raw)
        smoke_runtime(stage)
        if (APP/'seed').is_dir(): (stage/'seed').symlink_to(APP/'seed',target_is_directory=True)
        target=ROOT/('runtime-'+str(a['sequence'])+'-'+a['commit']+'-'+str(time.time_ns()))
        os.rename(stage,target)
        return activate_runtime(target,old,a,entries)
    finally:
        if stage.exists(): shutil.rmtree(stage)

def artwork(raw):
    if len(raw)>ART_LIMIT: raise ValueError('artwork too large')
    a=json.loads(raw)
    if type(a) is not dict or set(a)!={'format','css','scene'} or a['format']!='seth-art-v1': raise ValueError('invalid artwork')
    css,enc=a['css'],a['scene']
    if type(css) is not str or len(css)>65536 or any(c in css for c in '<>\\') or '@import' in css.lower() or '@scene@' not in css: raise ValueError('invalid CSS')
    def checked_inline(match):
        image=base64.b64decode(match.group(1),validate=True)
        if not 12<=len(image)<=65536 or image[:4]!=b'RIFF' or image[8:12]!=b'WEBP' or int.from_bytes(image[4:8],'little')+8!=len(image): raise ValueError('invalid side artwork')
        return ''
    rest=re.sub(r'url\("data:image/webp;base64,([A-Za-z0-9+/=]+)"\)',checked_inline,css)
    if 'url(' in rest.lower().replace('url("@scene@")',''): raise ValueError('external artwork URL')
    b=base64.b64decode(enc,validate=True)
    if not 12<=len(b)<=524288 or b[:4]!=b'RIFF' or b[8:12]!=b'WEBP' or int.from_bytes(b[4:8],'little')+8!=len(b): raise ValueError('invalid WebP')
    return raw

def replace_once(s,a,b):
    if s.count(a)!=1: raise ValueError('unexpected server or launcher layout')
    return s.replace(a,b)

def patch_room(source,fallback=None):
    if '# SETH_MANAGED_ART_V1' in source:
        if fallback is not None: raise ValueError('candidate must be an unpatched repository backend')
        return source
    if 'def waypoint_art_style():' not in source:
        if fallback is None: fallback='def waypoint_art_style():\n    return ""\n\n'
        source=replace_once(source,'def frontend_document(bundle):',fallback+'def frontend_document(bundle):')
        source=replace_once(source,"+ bundle['css']","+ bundle['css']\n            + waypoint_art_style()")
        source=replace_once(source,"sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; ","sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; img-src data:; ")
    if "img-src data:;" not in source: raise ValueError('expected data-only CSP')
    source=replace_once(source,'def frontend_document(bundle):',HOOK+'\ndef frontend_document(bundle):')
    source=replace_once(source,'+ waypoint_art_style()','+ bundle.get("_art_style", "")')
    source=replace_once(source,'bundle = validate_frontend(response.stdout)\n            digest = hashlib.sha256(response.stdout).hexdigest()','bundle = validate_frontend(response.stdout)\n            bundle["_art_style"] = managed_art_style()\n            digest = hashlib.sha256(response.stdout + b"\\0" + bundle["_art_style"].encode("utf-8")).hexdigest()')
    compile(source,'collaboration_room.py','exec')
    return source

def svc(name,*args):
    return subprocess.run(['systemctl','--user',*args,name],capture_output=True,text=True,timeout=45)

def active(name):
    return svc(name,'is-active','--quiet').returncode==0

def assert_service(name,path):
    p=svc(name,'show','-p','ExecStart','--value')
    if p.returncode or str(path) not in p.stdout: raise ValueError('unexpected service executable')

def health(name,port,expected=None):
    if svc(name,'restart').returncode: raise ValueError('service restart failed')
    for _ in range(30):
        try:
            with urllib.request.urlopen('http://127.0.0.1:'+str(port)+'/',timeout=2) as r:
                raw=r.read(2*1024*1024)
                ok=r.status==200 and (expected is None or raw==expected)
            if ok and name=='seth-room.service':
                with urllib.request.urlopen('http://127.0.0.1:8766/website-state.json',timeout=2) as r:
                    data=json.loads(r.read(2*1024*1024))
                digest=data.get('digest')
                if type(digest) is str and re.fullmatch(r'[a-f0-9]{64}',digest):
                    with urllib.request.urlopen('http://127.0.0.1:8766/website-ui.html?rev='+digest,timeout=2) as r:
                        ok=r.status==200 and 'sandbox allow-scripts' in r.headers.get('Content-Security-Policy','') and 'img-src data:' in r.headers.get('Content-Security-Policy','')
                    if ok: return
            elif ok: return
        except (OSError,ValueError,TypeError): pass
        time.sleep(1)
    raise ValueError('service health check failed')

def replace_service(path,raw,name,port,expected=None):
    if not active(name): raise ValueError('service stopped; activation deferred')
    old=read(path); mode=stat.S_IMODE(path.stat().st_mode)
    atomic(path.with_name(path.name+'.activation-previous'),old,mode)
    atomic(path,raw,mode)
    try: health(name,port,expected)
    except Exception:
        atomic(path,old,mode)
        svc(name,'restart')
        raise

def website():
    a=announcement('website/activation.json',UI,'seth-site-activation-v1')
    if set(a)!={'format','sequence','artwork','backend','public'}: raise ValueError('invalid website release')
    receipt=ROOT/'website-status.json'
    prior=json.loads(read(receipt,65536)) if receipt.exists() else {}
    if a['sequence']<max(prior.get('sequence',0),prior.get('pending',0)): raise ValueError('website downgrade refused')
    if a['sequence']==prior.get('sequence',0):
        if a!=prior.get('announcement'): raise ValueError('website sequence reused')
        return 'current'
    # Independent per-component receipts allow a stopped service to defer only itself.
    if prior.get('pending')==a['sequence'] and prior.get('pending_announcement')!=a: raise ValueError('pending website sequence reused')
    done=prior.get('done',{}) if prior.get('pending')==a['sequence'] else {}
    errors=[]
    for key,path in [('artwork',ART),('backend',ROOM),('public',PUBLIC)]:
        spec=a[key]
        if spec is None or key in done: continue
        try:
            if type(spec) is not dict or set(spec)!={'sha','size'}: raise ValueError('invalid component')
            raw=blob(spec['sha'],spec['size'])
            if key=='artwork':
                artwork(raw)
                if ART.exists(): atomic(ROOT/'artwork.previous.json',read(ART,ART_LIMIT))
                atomic(ART,raw)
            elif key=='backend':
                assert_service('seth-room.service',ROOM)
                expected=read(ROOT/'room.sha',128).decode().strip()
                if sha(read(ROOM))!=expected: raise ValueError('local backend changed; refusing overwrite')
                fallback=read(ROOT/'fallback-art.py',131072).decode()
                patched=patch_room(raw.decode(),fallback).encode()
                replace_service(ROOM,patched,'seth-room.service',8766)
                atomic(ROOT/'room.sha',sha(patched).encode())
            else:
                if not (PUBLIC.parent/'.reblebro-owned').is_file(): raise ValueError('public site not installed')
                assert_service('reblebro-observatory.service',PUBLIC.parent/'gateway.py')
                if len(raw)>1024*1024 or b'<script' in raw.lower() or b'<form' in raw.lower() or b'<!doctype html>' not in raw.lower(): raise ValueError('invalid static homepage')
                replace_service(PUBLIC,raw,'reblebro-observatory.service',8780,raw)
            done[key]=spec['sha']
        except Exception as e: errors.append(key+': '+type(e).__name__)
        record(receipt,{'sequence':prior.get('sequence',0),'announcement':prior.get('announcement'),'pending':a['sequence'],'pending_announcement':a,'done':done})
    if errors: return 'deferred: '+', '.join(errors)
    record(receipt,{'sequence':a['sequence'],'announcement':a})
    return 'activated website sequence '+str(a['sequence'])

def install():
    if os.getuid()==0: raise ValueError('normal desktop user only')
    assert_service('seth-room.service',ROOM)
    original=read(ROOM); launcher=read(LAUNCHER,131072)
    s=original.decode()
    if '# SETH_MANAGED_ART_V1' not in s:
        marker=re.search(r'# CELESTIAL_REFERENCE_V[23]\n',s)
        fallback=s[marker.start():s.index('def frontend_document(bundle):',marker.start())] if marker else 'def waypoint_art_style():\n    return ""\n\n'
        if not marker and 'def waypoint_art_style():' in s: raise ValueError('unknown artwork helper; preserve existing installation')
        patched=patch_room(s).encode()
        atomic(ROOT/'fallback-art.py',fallback.encode())
    else:
        patched=original
        read(ROOT/'fallback-art.py',131072)
    l=launcher.decode()
    anchor='app="$HOME/.local/share/seth-native-v49/app"'
    new=anchor+'\nbase_app="$app"\nif [[ -L "$HOME/.local/share/seth-activation/current" ]]; then app="$(readlink -f "$HOME/.local/share/seth-activation/current")"; fi'
    if 'base_app="$app"' not in l:
        l=replace_once(l,anchor,new)
        l=replace_once(l,'py="$app/.venv/bin/python"','py="$base_app/.venv/bin/python"')
        l=replace_once(l,'if [[ -f "$app/.system-python" ]]; then IFS= read -r py < "$app/.system-python"; fi','if [[ -f "$base_app/.system-python" ]]; then IFS= read -r py < "$base_app/.system-python"; fi')
    run(['bash','-n'],input=l.encode(),capture_output=True)
    # Do not overwrite unrelated user services.
    for unit in ['seth-activation.service','seth-activation.timer']:
        dest=HOME/'.config/systemd/user'/unit
        if dest.exists() and not (ROOT/'managed_updates.py').is_file(): raise ValueError('existing activation unit; refusing overwrite')
    if not (ROOT/'original-room.py').exists(): atomic(ROOT/'original-room.py',original)
    if not (ROOT/'original-launcher').exists(): atomic(ROOT/'original-launcher',launcher,0o700)
    was_active=active('seth-room.service')
    try:
        if patched!=original: atomic(ROOM,patched,stat.S_IMODE(ROOM.stat().st_mode))
        atomic(LAUNCHER,l.encode(),0o700)
        if was_active and patched!=original: health('seth-room.service',8766)
    except Exception:
        atomic(ROOM,original,0o600); atomic(LAUNCHER,launcher,0o700)
        if was_active: svc('seth-room.service','restart')
        raise
    atomic(ROOT/'room.sha',sha(patched).encode())
    atomic(ROOT/'managed_updates.py',Path(__file__).read_bytes())
    units=HOME/'.config/systemd/user'; units.mkdir(parents=True,exist_ok=True)
    atomic(units/'seth-activation.service',b'[Unit]\nDescription=Seth approved release activation\n[Service]\nType=oneshot\nExecStart=/usr/bin/python3 %h/.local/share/seth-activation/managed_updates.py\nNice=10\nUMask=0077\nNoNewPrivileges=yes\nTimeoutStartSec=1800\n')
    atomic(units/'seth-activation.timer',b'[Unit]\nDescription=Check Seth release channels\n[Timer]\nOnStartupSec=30s\nOnUnitInactiveSec=5min\nAccuracySec=30s\n[Install]\nWantedBy=timers.target\n')
    run(['systemctl','--user','daemon-reload'])
    run(['systemctl','--user','enable','--now','seth-activation.timer'])
    print('Installed approved-release activation timer; existing model and frontend updaters retained.')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--install',action='store_true'); a=p.parse_args()
    if os.getuid()==0: raise SystemExit('Do not run as root.')
    os.umask(0o077); ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    if ROOT.is_symlink() or ROOT.stat().st_uid!=os.getuid() or stat.S_IMODE(ROOT.stat().st_mode)!=0o700: raise SystemExit('Unsafe activation directory')
    with (ROOT/'lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return
        if a.install: install(); return
        result={'checked':int(time.time())}
        for name,fn in [('runtime',runtime),('website',website)]:
            try: result[name]=fn()
            except Exception as e: result[name]='kept existing installation: '+type(e).__name__
        record(ROOT/'status.json',result); print(json.dumps(result,indent=2))
if __name__=='__main__': main()
