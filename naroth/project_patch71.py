"""Compose validated, non-overlapping Python repairs into revision-bound patch bundles.
No live source writes or project execution. Explicit file scope and test cases required.
"""
import argparse
import ast
import base64
import difflib
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import symtable
import tempfile
import ed25519_98 as ed25519
import project_structure as inventory
import project_triage70 as triage
from code_gate69 import FUN, verify

MAX_EDITS=64
SCOPE='Review-only bundle. Finite standalone function checks, not project runtime tests or proof of correctness.'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def function(tree,name):
    found=[n for n in tree.body if type(n) is ast.FunctionDef and n.name==name]
    if len(found)!=1: raise ValueError('ambiguous function')
    return found[0]

def patched(data, edits):
    if not 1<=len(edits)<=MAX_EDITS: raise ValueError('edit budget')
    out=data
    boundary=len(data)
    for e in sorted(edits,key=lambda e:e['start'],reverse=True):
        start,end=e['start'],e['end']
        if type(start) is not int or type(end) is not int or not 0<=start<end<=boundary:
            raise ValueError('overlapping or invalid edits')
        if not all(isinstance(e[k],str) and e[k].isidentifier() for k in ('old','new')):
            raise ValueError('invalid identifier edit')
        if data[start:end]!=e['old'].encode('utf-8'):
            raise ValueError('stale edit')
        out=out[:start]+e['new'].encode('utf-8')+out[end:]
        boundary=start
    return out

def scoped_paths(root, paths):
    root=Path(root).resolve(strict=True)
    if not root.is_dir() or not 1<=len(paths)<=inventory.MAX_FILES: raise ValueError('invalid project scope')
    selected={}
    for p in paths:
        p=Path(p)
        if p.is_absolute() or any(x in ('..','.') for x in p.parts) or not re.fullmatch(r'[A-Za-z0-9_./-]+\.py',p.as_posix()):
            raise ValueError('expected safe relative Python path')
        walk=root
        for part in p.parts:
            walk=walk/part
            if walk.is_symlink(): raise ValueError('symlink in project scope')
        if not walk.resolve(strict=True).is_relative_to(root): raise ValueError('path outside root')
        if p.name in selected: raise ValueError('duplicate basename')
        selected[p.name]=(p.as_posix(),walk)
    return selected

def diff_for(path,before,after):
    # difflib omits the conventional marker for missing final newlines.
    # Add it explicitly so git apply can consume either form.
    lines=difflib.unified_diff(before.decode('utf-8').splitlines(True),after.decode('utf-8').splitlines(True),fromfile='a/'+path,tofile='b/'+path)
    return ''.join(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n' for line in lines)

def apply_patch(sources,patch,reverse=False):
    """Reconstruct target bytes for each file diff in a generated patch."""
    if patch=='': return {}
    data=patch.encode('utf-8')
    if not data.endswith(b'\n'): raise ValueError('unterminated patch')
    hunk=re.compile(rb'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n$')
    lines=data.splitlines(keepends=True); result={}; i=0
    while i<len(lines):
        header=lines[i]
        if not header.startswith(b'--- a/') or not header.endswith(b'\n'): raise ValueError('invalid patch header')
        rel_bytes=header[6:-1]; rel=rel_bytes.decode('utf-8')
        if rel not in sources or rel in result: raise ValueError('patch target mismatch')
        i+=1
        if i>=len(lines) or lines[i]!=b'+++ b/'+rel_bytes+b'\n': raise ValueError('invalid patch header')
        i+=1
        src=sources[rel].splitlines(keepends=True); out=[]; cursor=0; hunks=0
        while i<len(lines) and lines[i].startswith(b'@@ '):
            match=hunk.fullmatch(lines[i])
            if not match: raise ValueError('invalid hunk header')
            old_start=int(match.group(1)); old_count=int(match.group(2)) if match.group(2) is not None else 1
            new_start=int(match.group(3)); new_count=int(match.group(4)) if match.group(4) is not None else 1
            if reverse:
                source_start,source_count=new_start,new_count
                output_start,output_count=old_start,old_count
            else:
                source_start,source_count=old_start,old_count
                output_start,output_count=new_start,new_count
            i+=1; hunks+=1
            target=source_start-1 if source_count else source_start
            if target<cursor or target>len(src): raise ValueError('invalid hunk position')
            out.extend(src[cursor:target]); cursor=target
            expected_out=output_start-1 if output_count else output_start
            if expected_out!=len(out): raise ValueError('invalid new hunk position')
            source_seen=output_seen=0
            while source_seen<source_count or output_seen<output_count:
                if i>=len(lines): raise ValueError('truncated hunk')
                line=lines[i]; i+=1
                if not line.endswith(b'\n'): raise ValueError('invalid patch line')
                no_newline=False
                if i<len(lines) and lines[i]==b'\\ No newline at end of file\n': no_newline=True; i+=1
                tag=line[:1]; content=line[1:]
                if no_newline:
                    if not content.endswith(b'\n'): raise ValueError('invalid newline marker')
                    content=content[:-1]
                if tag==b' ':
                    if cursor>=len(src) or src[cursor]!=content: raise ValueError('patch context mismatch')
                    out.append(content); cursor+=1; source_seen+=1; output_seen+=1
                elif tag==(b'+' if reverse else b'-'):
                    if cursor>=len(src) or src[cursor]!=content: raise ValueError('patch removal mismatch')
                    cursor+=1; source_seen+=1
                elif tag==(b'-' if reverse else b'+'):
                    out.append(content); output_seen+=1
                else: raise ValueError('invalid patch line')
            if source_seen!=source_count or output_seen!=output_count: raise ValueError('invalid hunk count')
        if not hunks: raise ValueError('missing patch hunk')
        result[rel]=b''.join(out)+b''.join(src[cursor:])
    return result

def context_ok(data,fn):
    # Do not certify a builtin call if a module binding could change its meaning.
    table=symtable.symtable(data.decode('utf-8'),'<source>','exec')
    builtin_calls={n.func.id for n in ast.walk(fn) if type(n) is ast.Call and type(n.func) is ast.Name and n.func.id in FUN}
    for name in builtin_calls:
        try: s=table.lookup(name)
        except KeyError: continue
        if s.is_assigned() or s.is_imported() or s.is_namespace(): return False
    if any(type(n) is ast.ImportFrom and any(a.name=='*' for a in n.names) for n in ast.walk(ast.parse(data))): return False
    return True

def plan(root, paths, specs):
    chosen=scoped_paths(root,paths)
    source={n:inventory.read_source(p) for n,(_,p) in chosen.items()}
    report=triage.report([p for _,p in chosen.values()],specs)
    if any(sha(source[r['file']])!=r['sha256'] for r in report['files']):
        raise ValueError('source changed during analysis')
    groups={}
    skipped=[]
    for p in report['proposals']:
        n=p['file']
        if p['status']!='validated_proposal':
            skipped.append({'file':chosen[n][0],'function':p['function'],'reason':p['status']})
            continue
        if not context_ok(source[n],function(triage.parse(source[n],n),p['function'])):
            skipped.append({'file':chosen[n][0],'function':p['function'],'reason':'module binding ambiguity'})
            continue
        groups.setdefault(n,[]).append(p)
    if sum(map(len,groups.values()))>MAX_EDITS: raise ValueError('edit budget')
    files=[]; diffs=[]
    for n,proposals in sorted(groups.items()):
        rel,_=chosen[n]
        original=source[n]
        for p in proposals:
            if p['base_sha256']!=sha(original) or sha(patched(original,[p['edit']]))!=p['candidate_sha256']:
                raise ValueError('proposal fingerprint mismatch')
        updated=patched(original,[p['edit'] for p in proposals])
        tree=triage.parse(updated,n)
        evidence=[]
        for p in proposals:
            f=function(tree,p['function'])
            params=triage.parameters(f)
            cases=triage.validate_spec(specs[n+':'+p['function']])
            if not all(verify(ast.unparse(f),f.name,params,v) for v in cases.values()):
                raise ValueError('combined repair failed verification')
            evidence.append({'function':f.name,'search_cases':len(cases['search']),'validation_cases':len(cases['validation'])})
        diffs.append(diff_for(rel,original,updated))
        files.append({'path':rel,'base_sha256':sha(original),'candidate_sha256':sha(updated),'edits':len(proposals),'evidence':evidence,'affected_files':sorted({chosen[a][0] for p in proposals for a in p['affected_files']})})
    # Include every selected file, not merely edited ones, in the revision preflight.
    revisions={rel:sha(source[n]) for n,(rel,_) in sorted(chosen.items())}
    patch=''.join(diffs)
    result={'format':'seth-patch-bundle-v1','scope':SCOPE,'revisions':revisions,'files':files,'skipped':skipped,'patch':patch,'patch_sha256':sha(patch.encode('utf-8')),'live_edits':0,'project_tests_executed':0}
    if not current(root,result): raise ValueError('source changed during plan')
    return result

def bundle_parts(root,bundle):
    """Validate bundle shape and return patch, revisions, paths and candidate hashes."""
    if type(bundle) is not dict or bundle.get('format')!='seth-patch-bundle-v1': raise ValueError('format')
    patch=bundle['patch']; patch_sha=bundle['patch_sha256']
    if type(patch) is not str or type(patch_sha) is not str or sha(patch.encode('utf-8'))!=patch_sha:
        raise ValueError('patch fingerprint')
    revisions=bundle['revisions']; files=bundle['files']
    if type(revisions) is not dict or type(files) is not list: raise ValueError('structure')
    chosen=scoped_paths(root,list(revisions)); paths={rel:path for rel,path in chosen.values()}
    for rel,digest in revisions.items():
        if type(rel) is not str or type(digest) is not str: raise ValueError('revision metadata')
    expected={}
    for entry in files:
        if type(entry) is not dict: raise ValueError('file metadata')
        rel=entry['path']; base=entry['base_sha256']; candidate=entry['candidate_sha256']
        if type(rel) is not str or type(base) is not str or type(candidate) is not str: raise ValueError('file metadata')
        if rel in expected or rel not in paths or base!=revisions[rel]: raise ValueError('file target')
        expected[rel]=candidate
    return patch,patch_sha,revisions,paths,expected

def current(root,bundle):
    """Check selected files, patch contents and base/candidate fingerprints; not an authorization or signature."""
    try:
        patch,_,revisions,paths,expected=bundle_parts(root,bundle)
        sources={rel:inventory.read_source(path) for rel,path in paths.items()}
        if any(sha(raw)!=revisions[rel] for rel,raw in sources.items()): return False
        produced=apply_patch(sources,patch)
        if set(produced)!=set(expected): return False
        return all(sha(data)==expected[rel] for rel,data in produced.items())
    except (OSError,ValueError,KeyError,TypeError,AttributeError): return False

REVIEW_SCOPE='Read-only patch bundle state review. Not an authorization, signature, or live edit.'

def review(root,bundle):
    """Classify a patch bundle against current source without changing files."""
    try:
        patch,patch_sha,revisions,paths,expected=bundle_parts(root,bundle)
        sources={rel:inventory.read_source(path) for rel,path in paths.items()}
        hashes={rel:sha(raw) for rel,raw in sources.items()}
        base=dict(status='apply_ready',state='base',scope=REVIEW_SCOPE,live_edits=0,patch_sha256=patch_sha)
        if hashes==revisions:
            produced=apply_patch(sources,patch)
            if set(produced)!=set(expected) or any(sha(data)!=expected[rel] for rel,data in produced.items()):
                return dict(status='invalid',reason='patch metadata mismatch',scope=REVIEW_SCOPE,live_edits=0)
            return base
        candidate_hashes={rel:expected.get(rel,revisions[rel]) for rel in revisions}
        if hashes==candidate_hashes:
            restored=apply_patch(sources,patch,reverse=True)
            if set(restored)!=set(expected) or any(sha(data)!=revisions[rel] for rel,data in restored.items()):
                return dict(status='invalid',reason='patch metadata mismatch',scope=REVIEW_SCOPE,live_edits=0)
            return dict(status='rollback_ready',state='candidate',scope=REVIEW_SCOPE,live_edits=0,patch_sha256=patch_sha)
        return dict(status='stale',reason='source does not match base or candidate',scope=REVIEW_SCOPE,live_edits=0)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return dict(status='invalid',reason='invalid bundle or source',scope=REVIEW_SCOPE,live_edits=0)

def apply_reviewed(root,bundle,apply):
    """Run an explicit external apply callback only when review returns apply_ready."""
    state=review(root,bundle)
    if state['status']!='apply_ready':
        raise ValueError('refusing external apply: '+state['status'])
    return apply(bundle['patch'])

RECEIPT_FORMAT='seth-patch-review-v1'
RECEIPT_SCOPE='Local review receipt only. Not an authorization, signature, or live edit.'
RECEIPT_ACTIONS=('apply_ready','rollback_ready')
RECEIPT_SIGNATURE_ALGORITHM='hmac-sha256'
SIGNATURE_ALGORITHM_HMAC='hmac-sha256'
SIGNATURE_ALGORITHM_ED25519='ed25519'
SIGNATURE_ALGORITHMS=(SIGNATURE_ALGORITHM_HMAC,SIGNATURE_ALGORITHM_ED25519)
SIGNATURE_HEX_LENGTH={'hmac-sha256':64,'ed25519':128}
RECEIPT_REASON={'apply_ready':'reviewed source matches bundle base and patch target',
                'rollback_ready':'reviewed source matches bundle candidate and reverse target'}
POLICY_NAME='.naroth-signing-policy.json'
POLICY_FORMAT='seth-signing-policy-v1'
POLICY_CONFIG_REASON={'missing':'signing policy config missing; optional signing is active',
                      'unreadable':'signing policy config unreadable; optional signing is active',
                      'malformed':'signing policy config malformed; optional signing is active'}

def policy_path(root):
    return Path(root).resolve()/POLICY_NAME

def _read_policy_config(root):
    path=policy_path(root)
    if not path.exists() and not path.is_symlink():
        return dict(status='missing',require_signed=None,reason=POLICY_CONFIG_REASON['missing'])
    try:
        if path.is_symlink() or not path.is_file():
            return dict(status='unreadable',require_signed=None,reason=POLICY_CONFIG_REASON['unreadable'])
        raw=path.read_bytes()
    except OSError:
        return dict(status='unreadable',require_signed=None,reason=POLICY_CONFIG_REASON['unreadable'])
    if len(raw)>65536:
        return dict(status='malformed',require_signed=None,reason=POLICY_CONFIG_REASON['malformed'])
    try:
        record=json.loads(raw)
    except (ValueError,UnicodeDecodeError):
        return dict(status='malformed',require_signed=None,reason=POLICY_CONFIG_REASON['malformed'])
    if type(record) is not dict:
        return dict(status='malformed',require_signed=None,reason=POLICY_CONFIG_REASON['malformed'])
    if any('key' in str(k).lower() for k in record):
        return dict(status='malformed',require_signed=None,
                    reason='signing policy config must not contain key material or key paths; optional signing is active')
    if (record.get('format')!=POLICY_FORMAT or set(record)!={'format','require_signed'}
        or type(record.get('require_signed')) is not bool):
        return dict(status='malformed',require_signed=None,reason=POLICY_CONFIG_REASON['malformed'])
    return dict(status='valid',require_signed=record['require_signed'],reason=None)

def resolve_signing_policy(root,require_signed=False,allow_unsigned=False):
    config=_read_policy_config(root)
    config_required=config['status']=='valid' and config['require_signed'] is True
    base=dict(config_status=config['status'],config_require_signed=config['require_signed'],
              caller_require_signed=bool(require_signed),caller_allow_unsigned=bool(allow_unsigned))
    if require_signed and allow_unsigned:
        return {**base,'require_signed':True,'source':'caller','conflict':True,
                'reason':'conflicting signing policy flags: cannot both require signed and allow unsigned'}
    if allow_unsigned and config_required:
        return {**base,'require_signed':True,'source':'config','conflict':True,
                'reason':'cannot weaken signing policy: config requires signed receipts'}
    if config_required:
        return {**base,'require_signed':True,'source':'config','conflict':False,'reason':None}
    if require_signed:
        reason=config['reason'] if config['status']!='valid' else None
        return {**base,'require_signed':True,'source':'caller','conflict':False,'reason':reason}
    reason=config['reason'] if config['status']!='valid' else None
    source='config' if config['status']=='valid' else 'default'
    return {**base,'require_signed':False,'source':source,'conflict':False,'reason':reason}

def _permission_check_applies():
    return os.name=='posix'

def _inherited_fd_number(key_path):
    try:text=os.fspath(key_path)
    except (TypeError,ValueError):return None
    if not isinstance(text,str):return None
    for prefix in ('/proc/self/fd/','/dev/fd/'):
        if text.startswith(prefix) and text[len(prefix):].isdigit():
            return int(text[len(prefix):])
    return None

def _read_key_bytes_and_mode(key_path,limit=None):
    """Read a private key from a normal file or an inherited descriptor path.
    Inherited descriptor paths are opened again and fstat-checked as regular files;
    the descriptor target must still carry mode 0600 when permissions are enforced.
    """
    path=Path(key_path)
    if _inherited_fd_number(key_path) is not None:
        handle=None
        try:
            handle=os.open(path,os.O_RDONLY)
            info=os.fstat(handle)
            if not stat.S_ISREG(info.st_mode):raise ValueError('signing key unreadable')
            chunks=[];total=0
            while True:
                chunk=os.read(handle,4096)
                if not chunk:break
                total+=len(chunk)
                if limit is not None and total>limit:raise ValueError('signing key unreadable')
                chunks.append(chunk)
            return b''.join(chunks),info.st_mode
        except OSError as exc:
            raise ValueError('signing key unreadable') from exc
        finally:
            if handle is not None:
                try:os.close(handle)
                except OSError:pass
    if path.is_symlink() or not path.is_file():raise ValueError('signing key unreadable')
    key=path.read_bytes()
    if limit is not None and len(key)>limit:raise ValueError('signing key unreadable')
    return key,path.stat().st_mode

def _read_key_result(key_path):
    try:
        key,mode=_read_key_bytes_and_mode(key_path)
    except (OSError,ValueError):
        return dict(ok=False,status='unreadable',permission_status='unreadable',
                    reason='signing key unreadable',permission_reason='signing key unreadable')
    if not key:
        return dict(ok=False,status='unreadable',permission_status='unreadable',
                    reason='signing key unreadable',permission_reason='signing key unreadable')
    if not _permission_check_applies():
        return dict(ok=True,status='ok',key=key,permission_status='not_applicable',
                    permission_reason='key permission check does not apply on this platform')
    group_open=bool(mode & (stat.S_IRGRP | stat.S_IWGRP))
    other_open=bool(mode & (stat.S_IROTH | stat.S_IWOTH))
    if group_open or other_open:
        if group_open and not other_open:
            reason='signing key permissions too open: group can read or write the key file'
        else:
            reason='signing key permissions too open: other users can read or write the key file'
        return dict(ok=False,status='key_permissions',permission_status='too_open',
                    reason=reason,permission_reason=reason)
    if stat.S_IMODE(mode)!=0o600:
        reason='signing key permissions must be 0600'
        return dict(ok=False,status='key_permissions',permission_status='not_0600',
                    reason=reason,permission_reason=reason)
    return dict(ok=True,status='ok',key=key,permission_status='safe',permission_reason=None)

def _read_key(key_path):
    result=_read_key_result(key_path)
    if not result['ok']:
        raise ValueError(result['reason'])
    return result['key']

def key_id_for(algorithm,material):
    if algorithm==SIGNATURE_ALGORITHM_ED25519:
        return sha(material)
    if algorithm==SIGNATURE_ALGORITHM_HMAC:
        return sha(SIGNATURE_ALGORITHM_HMAC.encode('ascii')+b'\0'+material)
    raise ValueError('unsupported signature algorithm')

def _key_read_error(reason,status='unreadable',permission_status='unreadable',permission_reason=None):
    return dict(ok=False,status=status,reason=reason,algorithm=None,key_id=None,kind=None,
                public=None,seed=None,key=None,permission_status=permission_status,
                permission_reason=reason if permission_reason is None else permission_reason,source=None)

def _public_material(public,permission_status='not_applicable',permission_reason='public key does not require private key permissions',source=None):
    return dict(ok=True,status='ok',algorithm=SIGNATURE_ALGORITHM_ED25519,
                key_id=key_id_for(SIGNATURE_ALGORITHM_ED25519,public),kind='ed25519_public',
                public=public,seed=None,key=None,permission_status=permission_status,
                permission_reason=permission_reason,source=source)

def read_key_material(key_path=None,public_key_path=None,for_signing=False):
    """Load HMAC or Ed25519 key material while preserving private-key permission checks.
    A marker private key, raw 32-byte seed with a matching .pub sidecar, or marker public
    key selects Ed25519. Older raw key bytes without an Ed25519 sidecar stay HMAC-SHA256.
    """
    if public_key_path is not None:
        try:
            path=Path(public_key_path)
            if path.is_symlink() or not path.is_file():
                raise ValueError('public key unreadable')
            raw=path.read_bytes()
            if not raw or len(raw)>4096:
                raise ValueError('public key unreadable')
            public=ed25519.decode_public(raw)
        except (OSError,ValueError):
            return _key_read_error('public key unreadable')
        if for_signing:
            return _key_read_error('signing requires a private key',status='invalid',
                                   permission_status='not_applicable',permission_reason=None)
        return _public_material(public,source=str(path))
    if key_path is None:
        return dict(ok=True,status='no_key',reason=None,algorithm=None,key_id=None,kind=None,
                    public=None,seed=None,key=None,permission_status=None,permission_reason=None,source=None)
    fd_key=_inherited_fd_number(key_path) is not None
    try:
        peek,_=_read_key_bytes_and_mode(key_path,limit=4096)
        if not peek:
            raise ValueError('signing key unreadable')
    except (OSError,ValueError):
        return _key_read_error('signing key unreadable')
    source=None if fd_key else str(Path(key_path))
    private_pem=peek.startswith(ed25519.PRIVATE_PEM_HEADER)
    if peek.startswith(ed25519.PRIVATE_PREFIX) or private_pem:
        loaded=_read_key_result(key_path)
        permission_status=loaded['permission_status']; permission_reason=loaded['permission_reason']
        if not loaded['ok']:
            return _key_read_error(loaded['reason'],status=loaded['status'],
                                   permission_status=permission_status,permission_reason=permission_reason)
        try:
            seed=ed25519.decode_private_marker(loaded['key'])
        except ValueError:
            return _key_read_error('malformed Ed25519 private key',permission_status=permission_status,
                                   permission_reason=permission_reason)
        public=ed25519.public_from_seed(seed)
        if for_signing and not fd_key and not _public_sidecar_matches(key_path,public):
            try:
                ed25519.write_public_key_beside(key_path,public,pem=private_pem)
            except (OSError,ValueError):
                return _key_read_error('cannot write public key beside private key',
                                       status='invalid',permission_status=permission_status,
                                       permission_reason=permission_reason)
        return dict(ok=True,status='ok',algorithm=SIGNATURE_ALGORITHM_ED25519,
                    key_id=key_id_for(SIGNATURE_ALGORITHM_ED25519,public),kind='ed25519_private',
                    public=public,seed=seed,key=None,permission_status=permission_status,
                    permission_reason=permission_reason,source=source)
    if peek.startswith(ed25519.PUBLIC_PREFIX) or peek.startswith(ed25519.PUBLIC_PEM_HEADER):
        try:
            public=ed25519.decode_public(peek)
        except ValueError:
            return _key_read_error('malformed Ed25519 public key')
        if for_signing:
            return _key_read_error('signing requires a private key',status='invalid',
                                   permission_status='not_applicable',permission_reason=None)
        return _public_material(public,source=source)
    loaded=_read_key_result(key_path)
    permission_status=loaded['permission_status']; permission_reason=loaded['permission_reason']
    if not loaded['ok']:
        return _key_read_error(loaded['reason'],status=loaded['status'],
                               permission_status=permission_status,permission_reason=permission_reason)
    raw=loaded['key']
    if fd_key and len(raw)==32 and os.environ.get('NAROTH_REVIEW_KEY_ALGORITHM')=='ed25519':
        public=ed25519.public_from_seed(raw)
        return dict(ok=True,status='ok',algorithm=SIGNATURE_ALGORITHM_ED25519,
                    key_id=key_id_for(SIGNATURE_ALGORITHM_ED25519,public),kind='ed25519_private',
                    public=public,seed=raw,key=None,permission_status=permission_status,
                    permission_reason=permission_reason,source=None)
    # Accept a raw 32-byte Ed25519 seed only when a matching public sidecar exists,
    # so older raw HMAC keys of the same length keep their HMAC behavior.
    if len(raw)==32 and not fd_key:
        sidecar=ed25519.public_key_path(key_path)
        if sidecar.is_file() and not sidecar.is_symlink():
            try:
                public=ed25519.decode_public(sidecar.read_bytes())
            except (OSError,ValueError):
                public=None
            if public is not None and public==ed25519.public_from_seed(raw):
                if for_signing and not _public_sidecar_matches(key_path,public):
                    try:
                        side_pem=sidecar.read_bytes().startswith(ed25519.PUBLIC_PEM_HEADER)
                        ed25519.write_public_key_beside(key_path,public,pem=side_pem)
                    except (OSError,ValueError):
                        return _key_read_error('cannot write public key beside private key',
                                               status='invalid',permission_status=permission_status,
                                               permission_reason=permission_reason)
                return dict(ok=True,status='ok',algorithm=SIGNATURE_ALGORITHM_ED25519,
                            key_id=key_id_for(SIGNATURE_ALGORITHM_ED25519,public),kind='ed25519_private',
                            public=public,seed=raw,key=None,permission_status=permission_status,
                            permission_reason=permission_reason,source=source)
    return dict(ok=True,status='ok',algorithm=SIGNATURE_ALGORITHM_HMAC,
                key_id=key_id_for(SIGNATURE_ALGORITHM_HMAC,raw),kind='hmac',public=None,
                seed=None,key=raw,permission_status=permission_status,
                permission_reason=permission_reason,source=source)

def _public_sidecar_matches(key_path,public):
    sidecar=ed25519.public_key_path(key_path)
    if sidecar.is_symlink() or not sidecar.is_file():return False
    try:return ed25519.decode_public(sidecar.read_bytes())==public
    except (OSError,ValueError):return False

def sign_payload(material,payload):
    algorithm=material['algorithm']
    if algorithm==SIGNATURE_ALGORITHM_HMAC:
        return hmac.new(material['key'],payload,hashlib.sha256).hexdigest()
    if algorithm==SIGNATURE_ALGORITHM_ED25519:
        if material.get('seed') is None:
            raise ValueError('signing requires a private key')
        return ed25519.sign(material['seed'],payload).hex()
    raise ValueError('unsupported signature algorithm')

def verify_payload(material,algorithm,key_id,signature,payload):
    """Return None on valid signature, else a short failure code."""
    if algorithm not in SIGNATURE_ALGORITHMS:
        return 'unsupported'
    if type(signature) is not str or not re.fullmatch(r'[0-9a-f]{%d}'%SIGNATURE_HEX_LENGTH[algorithm],signature):
        return 'malformed'
    if key_id is not None:
        if type(key_id) is not str or not re.fullmatch(r'[0-9a-f]{64}',key_id):
            return 'malformed'
    if material is None or material.get('algorithm') is None:
        return 'key_required'
    if material['algorithm']!=algorithm:
        return 'algorithm_mismatch'
    if key_id is not None and material['key_id']!=key_id:
        return 'key_mismatch'
    if algorithm==SIGNATURE_ALGORITHM_HMAC:
        expected=hmac.new(material['key'],payload,hashlib.sha256).hexdigest()
        return None if hmac.compare_digest(expected,signature) else 'mismatch'
    try:
        raw=bytes.fromhex(signature)
    except ValueError:
        return 'malformed'
    return None if ed25519.verify(material['public'],payload,raw) else 'mismatch'

def _receipt_digest(receipt):
    body={k:v for k,v in receipt.items()
          if k not in ('receipt_sha256','signature_algorithm','signature','key_id')}
    raw=json.dumps(body,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode('utf-8')
    return sha(raw)

def _signature_payload(receipt):
    body={k:v for k,v in receipt.items() if k!='signature'}
    return json.dumps(body,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode('utf-8')

def _signature_check(receipt,key_path,require_signed=False,public_key_path=None):
    signed='signature' in receipt or 'signature_algorithm' in receipt
    material=read_key_material(key_path=key_path,public_key_path=public_key_path,for_signing=False)
    key_permission=material.get('permission_status')
    key_permission_reason=material.get('permission_reason')
    if not material['ok']:
        sig_status='key_permissions' if material['status']=='key_permissions' else 'key_unreadable'
        return bool(signed),sig_status,material['reason'],key_permission,key_permission_reason
    if not signed:
        if material.get('algorithm') is not None:
            return False,'unsigned','receipt unsigned while signing key was given',key_permission,key_permission_reason
        if require_signed:
            return False,'unsigned','unsigned receipt refused: signing policy requires signed receipt',key_permission,key_permission_reason
        return False,'unsigned',None,key_permission,key_permission_reason
    if material.get('algorithm') is None:
        return True,'unverified','signed receipt requires signing key',key_permission,key_permission_reason
    algorithm=receipt.get('signature_algorithm') or RECEIPT_SIGNATURE_ALGORITHM
    if algorithm not in SIGNATURE_ALGORITHMS:
        return True,'invalid','receipt signature invalid',key_permission,key_permission_reason
    if material['algorithm']!=algorithm:
        reason='receipt signature requires ed25519 public key' if algorithm==SIGNATURE_ALGORITHM_ED25519 else 'receipt signature requires shared review key'
        return True,'invalid',reason,key_permission,key_permission_reason
    check=verify_payload(material,algorithm,receipt.get('key_id'),receipt.get('signature'),
                         _signature_payload(receipt))
    if check is not None:
        return True,'invalid','receipt signature invalid',key_permission,key_permission_reason
    return True,'valid',None,key_permission,key_permission_reason

def _receipt_actions(receipt):
    if 'authorized_actions' in receipt:
        return list(receipt['authorized_actions'])
    verdict=receipt.get('verdict')
    return [verdict] if verdict in RECEIPT_ACTIONS else []

def review_receipt(root,bundle,key_path=None):
    """Build a local receipt with patch digest, reviewed files, verdict, actions and reason."""
    state=review(root,bundle)
    try:
        patch,patch_sha,revisions,paths,expected=bundle_parts(root,bundle)
        files={rel:sha(inventory.read_source(path)) for rel,path in paths.items()}
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError('cannot review malformed bundle') from exc
    reason=state.get('reason') or RECEIPT_REASON.get(state['status'],'review did not pass')
    actions=list(RECEIPT_ACTIONS) if state['status'] in RECEIPT_ACTIONS else []
    receipt=dict(format=RECEIPT_FORMAT,scope=RECEIPT_SCOPE,patch_sha256=patch_sha,
                 reviewed_files=files,verdict=state['status'],authorized_actions=actions,
                 reason=reason,live_edits=0)
    receipt['receipt_sha256']=_receipt_digest(receipt)
    if key_path is not None:
        material=read_key_material(key_path=key_path,for_signing=True)
        if not material['ok']:
            raise ValueError(material['reason'])
        receipt['signature_algorithm']=material['algorithm']
        receipt['key_id']=material['key_id']
        receipt['signature']=sign_payload(material,_signature_payload(receipt))
    return receipt

def _atomic_write(path,data,mode=None):
    path=Path(path)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.patch-')
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        if mode is not None: os.chmod(name,mode)
        os.replace(name,path)
        try:
            dir_fd=os.open(path.parent,os.O_RDONLY)
            try: os.fsync(dir_fd)
            finally: os.close(dir_fd)
        except OSError: pass
    finally:
        Path(name).unlink(missing_ok=True)

def _replace_file(path,data):
    _atomic_write(path,data,Path(path).stat().st_mode & 0o777)

def save_review_receipt(root,bundle,path,key_path=None):
    receipt=review_receipt(root,bundle,key_path)
    body=(json.dumps(receipt,sort_keys=True,ensure_ascii=True,indent=2)+'\n').encode('utf-8')
    _atomic_write(path,body,0o600)
    return receipt

def load_review_receipt(path,key_path=None,require_signed=False,public_key_path=None):
    p=Path(path)
    try:
        if p.is_symlink() or not p.is_file(): raise ValueError('review receipt missing')
        raw=p.read_bytes()
    except OSError as exc:
        raise ValueError('review receipt missing') from exc
    if len(raw)>256*1024: raise ValueError('malformed review receipt')
    try:
        receipt=json.loads(raw)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ValueError('malformed review receipt') from exc
    if type(receipt) is not dict or receipt.get('format')!=RECEIPT_FORMAT:
        raise ValueError('malformed review receipt')
    if any(k not in receipt for k in ('patch_sha256','reviewed_files','verdict','reason')):
        raise ValueError('malformed review receipt')
    hexsha=re.compile(r'[0-9a-f]{64}').fullmatch
    if type(receipt['patch_sha256']) is not str or not hexsha(receipt['patch_sha256']):
        raise ValueError('malformed review receipt')
    files=receipt['reviewed_files']
    if (type(files) is not dict or not files
        or any(type(k) is not str or type(v) is not str or not hexsha(v) for k,v in files.items())):
        raise ValueError('malformed review receipt')
    if type(receipt['verdict']) is not str or type(receipt['reason']) is not str or not receipt['reason']:
        raise ValueError('malformed review receipt')
    has_actions='authorized_actions' in receipt
    has_digest='receipt_sha256' in receipt
    if has_actions!=has_digest:
        raise ValueError('malformed review receipt')
    if has_actions:
        actions=receipt['authorized_actions']
        if (type(actions) is not list
            or any(type(a) is not str or a not in RECEIPT_ACTIONS for a in actions)
            or len(set(actions))!=len(actions)):
            raise ValueError('malformed review receipt')
        digest=receipt['receipt_sha256']
        if type(digest) is not str or not hexsha(digest) or _receipt_digest(receipt)!=digest:
            raise ValueError('malformed review receipt')
    has_alg='signature_algorithm' in receipt
    has_sig='signature' in receipt
    has_key_id='key_id' in receipt
    if has_alg!=has_sig:
        raise ValueError('malformed review receipt')
    if has_key_id and not has_sig:
        raise ValueError('malformed review receipt')
    if has_sig:
        algorithm=receipt['signature_algorithm']
        if (not has_actions or type(algorithm) is not str or algorithm not in SIGNATURE_ALGORITHMS
            or type(receipt['signature']) is not str
            or not re.fullmatch(r'[0-9a-f]{%d}'%SIGNATURE_HEX_LENGTH[algorithm],receipt['signature'])):
            raise ValueError('malformed review receipt')
        if algorithm==SIGNATURE_ALGORITHM_ED25519 and not has_key_id:
            raise ValueError('malformed review receipt')
        if has_key_id:
            if type(receipt['key_id']) is not str or not hexsha(receipt['key_id']):
                raise ValueError('malformed review receipt')
    if key_path is not None or public_key_path is not None or require_signed:
        _,_,reason,_,_=_signature_check(receipt,key_path,require_signed,public_key_path)
        if reason is not None:
            raise ValueError(reason)
    return receipt

def apply_with_receipt(root,bundle,receipt_path,apply,key_path=None,require_signed=False,allow_unsigned=False,public_key_path=None):
    """Apply through an external callback only when a local receipt matches current files."""
    receipt=load_review_receipt(receipt_path)
    policy=resolve_signing_policy(root,require_signed,allow_unsigned)
    if policy['conflict']:
        raise ValueError(policy['reason'])
    _,_,sig_reason,_,_=_signature_check(receipt,key_path,policy['require_signed'],public_key_path)
    if sig_reason is not None:
        raise ValueError(sig_reason)
    actions=_receipt_actions(receipt)
    if 'apply_ready' not in actions:
        raise ValueError('refusing external apply: receipt verdict '+receipt['verdict'])
    try:
        patch,patch_sha,revisions,paths,expected=bundle_parts(root,bundle)
        current={rel:sha(inventory.read_source(path)) for rel,path in paths.items()}
        candidate_files={rel:expected.get(rel,revisions[rel]) for rel in revisions}
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        raise ValueError('refusing external apply: invalid bundle or source')
    if receipt['patch_sha256']!=patch_sha:
        raise ValueError('refusing external apply: stale receipt patch digest')
    if receipt['reviewed_files']!=current:
        dual=all(a in actions for a in RECEIPT_ACTIONS)
        if not (dual and receipt['reviewed_files']==candidate_files and current==revisions):
            raise ValueError('refusing external apply: stale receipt file hashes')
    state=review(root,bundle)
    if state['status']!='apply_ready':
        raise ValueError('refusing external apply: '+state['status'])
    return apply(patch)

RECEIPT_STATUS_SCOPE='Read-only review receipt status. No files are changed and apply is not run.'

def receipt_status(root,bundle,receipt_path,key_path=None,require_signed=False,allow_unsigned=False,public_key_path=None):
    """Report receipt validity against current bundle and source without changing files."""
    policy=resolve_signing_policy(root,require_signed,allow_unsigned)
    policy_fields=dict(signing_policy='required' if policy['require_signed'] else 'optional',
                       policy_source=policy['source'],policy_config_status=policy['config_status'],
                       policy_config_require_signed=policy['config_require_signed'],
                       policy_reason=policy['reason'])
    path=Path(receipt_path)
    exists=path.is_file() and not path.is_symlink()
    try:
        receipt=load_review_receipt(path)
    except ValueError as exc:
        reason=str(exc)
        state='missing' if reason=='review receipt missing' else 'malformed'
        return dict(status=state,exists=exists if state=='malformed' else False,well_formed=False,
                    verdict=None,receipt_reason=None,authorized_action=None,
                    authorized_actions=[],apply_allowed=False,rollback_allowed=False,
                    signed=False,signature_status='unknown',signature_reason=reason,
                    signature_algorithm=None,key_id=None,
                    key_permission_status=None,key_permission_reason=None,
                    reason=reason,patch_sha256=None,current_patch_sha256=None,
                    patch_matches=False,reviewed_files={},file_matches={},
                    source_matches=False,scope=RECEIPT_STATUS_SCOPE,live_edits=0,**policy_fields)
    reviewed=dict(receipt['reviewed_files']); actions=_receipt_actions(receipt)
    result=dict(status='stale',exists=True,well_formed=True,verdict=receipt['verdict'],
                receipt_reason=receipt['reason'],authorized_action=None,
                authorized_actions=actions,apply_allowed=False,rollback_allowed=False,
                signed='signature' in receipt,signature_status='unknown',signature_reason=None,
                signature_algorithm=receipt.get('signature_algorithm'),key_id=receipt.get('key_id'),
                key_permission_status=None,key_permission_reason=None,
                reason=None,patch_sha256=receipt['patch_sha256'],
                current_patch_sha256=None,patch_matches=False,reviewed_files=reviewed,
                file_matches={rel:dict(reviewed_sha256=digest,current_sha256=None,matches=False)
                              for rel,digest in sorted(reviewed.items())},
                source_matches=False,scope=RECEIPT_STATUS_SCOPE,live_edits=0,**policy_fields)
    bundle_error=False
    try:
        _,patch_sha,revisions,paths,expected=bundle_parts(root,bundle)
        current={rel:sha(inventory.read_source(path)) for rel,path in paths.items()}
        base_files=dict(revisions)
        candidate_files={rel:expected.get(rel,revisions[rel]) for rel in revisions}
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        bundle_error=True
    else:
        result['current_patch_sha256']=patch_sha
        result['patch_matches']=receipt['patch_sha256']==patch_sha
        reviewed_base=reviewed==base_files
        reviewed_candidate=reviewed==candidate_files
        current_base=current==base_files
        current_candidate=current==candidate_files
        dual=all(a in actions for a in RECEIPT_ACTIONS)
        review_state=review(root,bundle)
        transition_ok=(dual and ((reviewed_base and current_candidate and review_state['status']=='rollback_ready')
                                 or (reviewed_candidate and current_base and review_state['status']=='apply_ready')))
        source_matches=(reviewed==current) or transition_ok
        result['source_matches']=source_matches
        result['file_matches']={rel:dict(reviewed_sha256=reviewed.get(rel),
                                        current_sha256=current.get(rel),
                                        matches=(reviewed.get(rel)==current.get(rel)) or transition_ok)
                                for rel in sorted(set(reviewed)|set(current))}
    verdict=receipt['verdict']
    prefix='refusing rollback: ' if verdict=='rollback_ready' else 'refusing external apply: '
    if verdict not in RECEIPT_ACTIONS:
        result['reason']=prefix+'receipt verdict '+verdict
    elif bundle_error:
        result['reason']=prefix+'invalid bundle or source'
    elif not result['patch_matches']:
        result['reason']=prefix+'stale receipt patch digest'
    elif not result['source_matches']:
        result['reason']=prefix+'stale receipt file hashes'
    else:
        state=review(root,bundle)
        if state['status'] not in RECEIPT_ACTIONS or state['status'] not in actions:
            result['reason']=prefix+state['status']
        else:
            result['status']='valid'
            result['authorized_action']=verdict
            result['apply_allowed']='apply_ready' in actions
            result['rollback_allowed']='rollback_ready' in actions
    signed,sig_status,sig_reason,key_permission,key_permission_reason=_signature_check(
        receipt,key_path,policy['require_signed'],public_key_path)
    result['signed']=signed
    result['signature_status']=sig_status
    result['signature_reason']=sig_reason
    result['key_permission_status']=key_permission
    result['key_permission_reason']=key_permission_reason
    if policy['conflict']:
        result['status']='refused'
        result['reason']=policy['reason']
        result['authorized_action']=None
        result['apply_allowed']=False
        result['rollback_allowed']=False
    elif sig_reason is not None:
        result['status']='refused'
        result['reason']=sig_reason
        result['authorized_action']=None
        result['apply_allowed']=False
        result['rollback_allowed']=False
    return result

JOURNAL_FORMAT='seth-patch-journal-v1'
JOURNAL_NAME='.naroth-patch-journal.json'
MAX_JOURNAL=32*1024*1024

def journal_path(root):
    return Path(root).resolve()/JOURNAL_NAME

def _encode_journal_bytes(data):
    return base64.b64encode(data).decode('ascii')

def _decode_journal_bytes(value):
    if type(value) is not str: raise ValueError('journal bytes')
    try:
        raw=base64.b64decode(value.encode('ascii'),validate=True)
    except (ValueError,UnicodeError) as exc:
        raise ValueError('journal bytes') from exc
    if len(raw)>inventory.MAX_BYTES: raise ValueError('journal file size')
    return raw

def _write_journal(path,record):
    body=(json.dumps(record,sort_keys=True,ensure_ascii=True,separators=(',',':'))+'\n').encode('utf-8')
    if len(body)>MAX_JOURNAL: raise ValueError('journal size')
    _atomic_write(path,body,0o600)

def _remove_journal(path):
    Path(path).unlink(missing_ok=True)

def _load_journal(root):
    path=journal_path(root)
    if not path.exists() and not path.is_symlink():
        return None
    try:
        if path.is_symlink() or not path.is_file(): raise ValueError('invalid transaction journal')
        with path.open('rb') as f: raw=f.read(MAX_JOURNAL+1)
    except OSError as exc:
        raise ValueError('invalid transaction journal') from exc
    if len(raw)>MAX_JOURNAL: raise ValueError('invalid transaction journal')
    try:
        record=json.loads(raw)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ValueError('invalid transaction journal') from exc
    hexsha=re.compile(r'[0-9a-f]{64}').fullmatch
    if type(record) is not dict or record.get('format')!=JOURNAL_FORMAT:
        raise ValueError('invalid transaction journal')
    direction=record.get('direction'); patch=record.get('patch'); patch_sha=record.get('patch_sha256')
    if direction not in ('apply','rollback') or type(patch) is not str:
        raise ValueError('invalid transaction journal')
    if type(patch_sha) is not str or not hexsha(patch_sha) or sha(patch.encode('utf-8'))!=patch_sha:
        raise ValueError('invalid transaction journal')
    files=record.get('files')
    if type(files) is not dict or not files or len(files)>inventory.MAX_FILES:
        raise ValueError('invalid transaction journal')
    before_map={}; after_hashes={}
    for rel,meta in files.items():
        if type(rel) is not str or type(meta) is not dict:
            raise ValueError('invalid transaction journal')
        if any(k not in meta for k in ('before_sha256','after_sha256','before')):
            raise ValueError('invalid transaction journal')
        before_sha=meta['before_sha256']; after_sha=meta['after_sha256']
        if type(before_sha) is not str or not hexsha(before_sha):
            raise ValueError('invalid transaction journal')
        if type(after_sha) is not str or not hexsha(after_sha):
            raise ValueError('invalid transaction journal')
        data=_decode_journal_bytes(meta['before'])
        if sha(data)!=before_sha: raise ValueError('invalid transaction journal')
        before_map[rel]=data; after_hashes[rel]=after_sha
    try:
        paths={rel:path for rel,path in scoped_paths(root,list(files)).values()}
        computed=apply_patch(before_map,patch,reverse=(direction=='rollback'))
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError('invalid transaction journal') from exc
    if set(computed)!=set(files) or any(sha(data)!=after_hashes[rel] for rel,data in computed.items()):
        raise ValueError('invalid transaction journal')
    return record,paths,before_map

def recovery_status(root):
    path=journal_path(root)
    if not path.exists() and not path.is_symlink():
        return dict(recovery_needed=False,status='none')
    try:
        _load_journal(root)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return dict(recovery_needed=True,status='invalid_journal')
    return dict(recovery_needed=True,status='recovery_needed')

JOURNAL_STATUS_SCOPE='Read-only transaction journal status. No files are changed and recovery is not run.'

def journal_status(root):
    """Report journal state and whether recovery can run, without changing files."""
    path=journal_path(root)
    if not path.exists() and not path.is_symlink():
        return dict(status='clean',recovery_needed=False,recovery_possible=False,direction=None,
                    patch_sha256=None,files={},reason=None,scope=JOURNAL_STATUS_SCOPE,live_edits=0)
    try:
        loaded=_load_journal(root)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        return dict(status='refused',recovery_needed=True,recovery_possible=False,direction=None,
                    patch_sha256=None,files={},reason=str(exc),scope=JOURNAL_STATUS_SCOPE,live_edits=0)
    if loaded is None:
        return dict(status='clean',recovery_needed=False,recovery_possible=False,direction=None,
                    patch_sha256=None,files={},reason=None,scope=JOURNAL_STATUS_SCOPE,live_edits=0)
    record,paths,_=loaded
    files=record['files']; reported={}; reason=None
    try:
        for rel in sorted(files):
            meta=files[rel]
            current=sha(inventory.read_source(paths[rel]))
            if current==meta['before_sha256']:
                state='before'
            elif current==meta['after_sha256']:
                state='after'
            else:
                state='unmatched'
                if reason is None: reason='refusing recovery: unmatched file '+rel
            reported[rel]=dict(state=state,before_sha256=meta['before_sha256'],
                               after_sha256=meta['after_sha256'],current_sha256=current)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        return dict(status='refused',recovery_needed=True,recovery_possible=False,
                    direction=record.get('direction'),patch_sha256=record.get('patch_sha256'),
                    files=reported,reason=str(exc),scope=JOURNAL_STATUS_SCOPE,live_edits=0)
    if reason is not None:
        return dict(status='refused',recovery_needed=True,recovery_possible=False,
                    direction=record['direction'],patch_sha256=record['patch_sha256'],
                    files=reported,reason=reason,scope=JOURNAL_STATUS_SCOPE,live_edits=0)
    return dict(status='pending',recovery_needed=True,recovery_possible=True,
                direction=record['direction'],patch_sha256=record['patch_sha256'],
                files=reported,reason=None,scope=JOURNAL_STATUS_SCOPE,live_edits=0)

REVIEW_SUMMARY_SCOPE='Read-only action summary. No files are changed and no apply, rollback, or recovery is run.'

def review_summary(root,bundle,receipt_path,key_path=None,require_signed=False,allow_unsigned=False,public_key_path=None):
    """Combine receipt and journal state to report allowed actions without changing files."""
    receipt=receipt_status(root,bundle,receipt_path,key_path,require_signed,allow_unsigned,public_key_path)
    journal=journal_status(root)
    recovery_needed=bool(journal['recovery_needed'])
    recovery_possible=bool(journal.get('recovery_possible'))
    if recovery_needed:
        detail='pending transaction journal' if journal['status']=='pending' else (journal.get('reason') or journal['status'])
        block='recovery needed before apply or rollback: '+detail
    elif receipt['status']!='valid':
        block=receipt.get('reason') or ('receipt '+receipt['status'])
    else:
        block=None
    apply_allowed=(not recovery_needed) and bool(receipt.get('apply_allowed'))
    rollback_allowed=(not recovery_needed) and bool(receipt.get('rollback_allowed'))
    if recovery_needed or receipt['status']!='valid':
        apply_reason=rollback_reason=block
    elif apply_allowed and rollback_allowed:
        apply_reason=rollback_reason=None
    elif apply_allowed:
        apply_reason=None
        rollback_reason='receipt authorizes apply_ready, not rollback_ready'
    elif rollback_allowed:
        rollback_reason=None
        apply_reason='receipt authorizes rollback_ready, not apply_ready'
    else:
        apply_reason=rollback_reason=block or 'receipt authorizes no actions'
    return dict(scope=REVIEW_SUMMARY_SCOPE,live_edits=0,apply_allowed=apply_allowed,
                rollback_allowed=rollback_allowed,recovery_needed=recovery_needed,
                recovery_possible=recovery_possible,
                signing_policy=receipt.get('signing_policy'),policy_source=receipt.get('policy_source'),
                policy_config_status=receipt.get('policy_config_status'),
                policy_config_require_signed=receipt.get('policy_config_require_signed'),
                policy_reason=receipt.get('policy_reason'),
                signature_algorithm=receipt.get('signature_algorithm'),key_id=receipt.get('key_id'),
                blocking_reason=None if apply_allowed or rollback_allowed else block,
                apply_blocking_reason=apply_reason,rollback_blocking_reason=rollback_reason,
                receipt=receipt,journal=journal)

def recover_transaction(root):
    """Restore pre-transaction bytes after an interrupted apply or rollback."""
    loaded=_load_journal(root)
    if loaded is None:
        return dict(status='none',recovery_needed=False,live_edits=0)
    record,paths,before_map=loaded
    files=record['files']; current={}
    for rel,path in paths.items():
        digest=sha(inventory.read_source(path))
        meta=files[rel]
        if digest not in (meta['before_sha256'],meta['after_sha256']):
            raise ValueError('refusing recovery: unmatched file '+rel)
        current[rel]=digest
    written=[]
    for rel in sorted(files):
        meta=files[rel]
        if current[rel]==meta['before_sha256']: continue
        _replace_file(paths[rel],before_map[rel]); written.append(rel)
    for rel in sorted(files):
        if sha(inventory.read_source(paths[rel]))!=files[rel]['before_sha256']:
            raise ValueError('refusing recovery: verification failed')
    _remove_journal(journal_path(root))
    return dict(status='recovered',direction=record['direction'],patch_sha256=record['patch_sha256'],
                files={rel:files[rel]['before_sha256'] for rel in sorted(files)},live_edits=len(written))

def _write_transaction(root,bundle,patch,reverse=False):
    journal=journal_path(root)
    if journal.exists() or journal.is_symlink():
        raise ValueError('transaction recovery needed; run recover first')
    try:
        _,patch_sha,revisions,paths,expected=bundle_parts(root,bundle)
        if sha(patch.encode('utf-8'))!=patch_sha: raise ValueError('patch digest')
        sources={rel:inventory.read_source(path) for rel,path in paths.items()}
        produced=apply_patch(sources,patch,reverse=reverse)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError('transaction preflight failed') from exc
    current_expected=( {rel:expected.get(rel,revisions[rel]) for rel in revisions}
                      if reverse else revisions )
    if any(sha(raw)!=current_expected[rel] for rel,raw in sources.items()):
        raise ValueError('transaction source changed')
    target=revisions if reverse else expected
    if set(produced)!=set(expected) or any(sha(data)!=target[rel] for rel,data in produced.items()):
        raise ValueError('transaction metadata mismatch')
    if produced:
        record=dict(format=JOURNAL_FORMAT,direction='rollback' if reverse else 'apply',patch=patch,
                    patch_sha256=patch_sha,
                    files={rel:dict(before_sha256=sha(sources[rel]),after_sha256=sha(produced[rel]),
                                    before=_encode_journal_bytes(sources[rel])) for rel in sorted(produced)})
        _write_journal(journal,record)
    written=[]
    try:
        for rel in sorted(produced):
            _replace_file(paths[rel],produced[rel]); written.append(rel)
        for rel in sorted(produced):
            if sha(inventory.read_source(paths[rel]))!=target[rel]:
                raise ValueError('post-transaction verification failed')
    except Exception:
        try:
            for rel in reversed(written):
                _replace_file(paths[rel],sources[rel])
        except Exception:
            raise
        if produced: _remove_journal(journal)
        raise
    if produced: _remove_journal(journal)
    return dict(status='rolled_back' if reverse else 'applied',patch_sha256=patch_sha,
                files={rel:target[rel] for rel in sorted(expected)},live_edits=len(expected))

def _summary_refusal(summary,action):
    reason=summary[action+'_blocking_reason'] or summary.get('blocking_reason') or 'review summary blocked'
    if summary['recovery_needed']:
        reason+='; run recover first'
    return 'refusing '+action+': '+reason

def apply_receipt_transaction(root,bundle,receipt_path,key_path=None,require_signed=False,allow_unsigned=False,public_key_path=None):
    """Apply only when the summary allows apply, then enforce receipt and transaction checks."""
    summary=review_summary(root,bundle,receipt_path,key_path,require_signed,allow_unsigned,public_key_path)
    if not summary['apply_allowed']:
        raise ValueError(_summary_refusal(summary,'apply'))
    return apply_with_receipt(root,bundle,receipt_path,
                              lambda patch:_write_transaction(root,bundle,patch),
                              key_path=key_path,require_signed=require_signed,allow_unsigned=allow_unsigned,
                              public_key_path=public_key_path)

def rollback_transaction(root,bundle,receipt_path,key_path=None,require_signed=False,allow_unsigned=False,public_key_path=None):
    """Rollback only when the summary allows rollback, then enforce review and transaction checks."""
    summary=review_summary(root,bundle,receipt_path,key_path,require_signed,allow_unsigned,public_key_path)
    if not summary['rollback_allowed']:
        raise ValueError(_summary_refusal(summary,'rollback'))
    policy=resolve_signing_policy(root,require_signed,allow_unsigned)
    if policy['conflict']:
        raise ValueError('refusing rollback: '+policy['reason'])
    receipt=load_review_receipt(receipt_path)
    _,_,sig_reason,_,_=_signature_check(receipt,key_path,policy['require_signed'],public_key_path)
    if sig_reason is not None:
        raise ValueError('refusing rollback: '+sig_reason)
    state=review(root,bundle)
    if state['status']!='rollback_ready':
        raise ValueError('refusing rollback: '+state['status'])
    return _write_transaction(root,bundle,bundle['patch'],reverse=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest='command',required=True)
    a=subs.add_parser('plan');a.add_argument('root');a.add_argument('spec');a.add_argument('files',nargs='+')
    b=subs.add_parser('check');b.add_argument('root');b.add_argument('bundle')
    c=subs.add_parser('review');c.add_argument('root');c.add_argument('bundle')
    d=subs.add_parser('receipt');d.add_argument('root');d.add_argument('bundle');d.add_argument('receipt');d.add_argument('--key','--key-file',dest='key')
    e=subs.add_parser('apply');e.add_argument('root');e.add_argument('bundle');e.add_argument('receipt');e.add_argument('--key','--key-file',dest='key');e.add_argument('--public-key',dest='public_key');e.add_argument('--require-signed','--require-signed-receipts',dest='require_signed',action='store_true');e.add_argument('--allow-unsigned',dest='allow_unsigned',action='store_true')
    f=subs.add_parser('rollback');f.add_argument('root');f.add_argument('bundle');f.add_argument('receipt');f.add_argument('--key','--key-file',dest='key');f.add_argument('--public-key',dest='public_key');f.add_argument('--require-signed','--require-signed-receipts',dest='require_signed',action='store_true');f.add_argument('--allow-unsigned',dest='allow_unsigned',action='store_true')
    g=subs.add_parser('recover');g.add_argument('root')
    h=subs.add_parser('journal-status');h.add_argument('root')
    i=subs.add_parser('receipt-status');i.add_argument('root');i.add_argument('bundle');i.add_argument('receipt');i.add_argument('--key','--key-file',dest='key');i.add_argument('--public-key',dest='public_key');i.add_argument('--require-signed','--require-signed-receipts',dest='require_signed',action='store_true');i.add_argument('--allow-unsigned',dest='allow_unsigned',action='store_true')
    j=subs.add_parser('review-summary');j.add_argument('root');j.add_argument('bundle');j.add_argument('receipt');j.add_argument('--key','--key-file',dest='key');j.add_argument('--public-key',dest='public_key');j.add_argument('--require-signed','--require-signed-receipts',dest='require_signed',action='store_true');j.add_argument('--allow-unsigned',dest='allow_unsigned',action='store_true')
    args=p.parse_args()
    if args.command not in ('recover','journal-status','receipt-status','review-summary'):
        state=recovery_status(args.root)
        if state['recovery_needed']:
            print(json.dumps({'status':'recovery_needed','journal':state['status'],
                              'recover':'run recover on this root first','live_edits':0},indent=2))
            return 1
    def load(path,limit):
        with open(path,'rb') as f: raw=f.read(limit+1)
        if len(raw)>limit: raise ValueError('JSON size limit')
        return json.loads(raw)
    if args.command=='plan':
        print(json.dumps(plan(args.root,args.files,load(args.spec,65536)),indent=2))
        return 0
    if args.command=='review':
        result=review(args.root,load(args.bundle,2*1024*1024))
        print(json.dumps(result,indent=2))
        return 0 if result['status'] in ('apply_ready','rollback_ready') else 1
    if args.command=='receipt':
        try:
            result=save_review_receipt(args.root,load(args.bundle,2*1024*1024),args.receipt,args.key)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            print(json.dumps({'status':'refused','error':str(exc)})); return 1
        print(json.dumps(result,indent=2))
        return 0 if result['verdict'] in ('apply_ready','rollback_ready') else 1
    if args.command=='apply':
        try:
            result=apply_receipt_transaction(args.root,load(args.bundle,2*1024*1024),args.receipt,
                                             args.key,args.require_signed,args.allow_unsigned,args.public_key)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            print(json.dumps({'status':'refused','error':str(exc)})); return 1
        print(json.dumps(result,indent=2)); return 0
    if args.command=='rollback':
        try:
            result=rollback_transaction(args.root,load(args.bundle,2*1024*1024),args.receipt,
                                        args.key,args.require_signed,args.allow_unsigned,args.public_key)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            print(json.dumps({'status':'refused','error':str(exc)})); return 1
        print(json.dumps(result,indent=2)); return 0
    if args.command=='recover':
        try:
            result=recover_transaction(args.root)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            print(json.dumps({'status':'refused','error':str(exc)})); return 1
        print(json.dumps(result,indent=2)); return 0
    if args.command=='journal-status':
        result=journal_status(args.root)
        print(json.dumps(result,indent=2))
        return 0 if result['status'] in ('clean','pending') else 1
    if args.command=='receipt-status':
        try:
            bundle=load(args.bundle,2*1024*1024)
        except (OSError,ValueError,KeyError,TypeError):
            bundle=None
        result=receipt_status(args.root,bundle,args.receipt,args.key,args.require_signed,args.allow_unsigned,args.public_key)
        print(json.dumps(result,indent=2))
        return 0 if result['status']=='valid' else 1
    if args.command=='review-summary':
        try:
            bundle=load(args.bundle,2*1024*1024)
        except (OSError,ValueError,KeyError,TypeError):
            bundle=None
        result=review_summary(args.root,bundle,args.receipt,args.key,args.require_signed,args.allow_unsigned,args.public_key)
        print(json.dumps(result,indent=2))
        return 0 if result['apply_allowed'] or result['rollback_allowed'] else 1
    ok=current(args.root,load(args.bundle,2*1024*1024))
    print(json.dumps({'current':ok,'scope':'fingerprint check only'}))
    return 0 if ok else 1
if __name__=='__main__': raise SystemExit(main())
