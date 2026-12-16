#!/usr/bin/env python3
"""Loopback-only, Ed25519-authenticated evidence-sharing endpoint and client.

The server is off unless the serve subcommand is started. It binds to loopback
by default. It stores one opaque evidence-chain bundle per publisher key id and
writes an audit log. Every publish and fetch request must carry an Ed25519
signature from an allowed public key, a fresh nonce, and a timestamp inside the
configured window. No outbound internet access is performed here.
"""
import argparse,hashlib,http.client,ipaddress,json,os,re,secrets,socket
import tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import ed25519_98 as ed25519
import project_patch71 as patch
import selfdev_evidence97 as e
import selfdev_evidence_portability98 as p

FORMAT="seth-evidence-share-v1"
SERVER_FORMAT="seth-evidence-share-server-v1"
RESPONSE_FORMAT="seth-evidence-share-response-v1"
AUDIT_FORMAT="seth-evidence-share-audit-v1"
CLIENT_FORMAT="seth-evidence-share-client-v1"
REQUEST_SIGNATURE_FORMAT="seth-evidence-share-request-v1"
AUDIT_NAME="audit.jsonl"
BUNDLE_DIR="bundles"
DEFAULT_HOST="127.0.0.1"
DEFAULT_PORT=8765
DEFAULT_TIMESTAMP_WINDOW=60
MAX_TIMESTAMP_WINDOW=86400
MAX_BUNDLE_BYTES=16*1024*1024
MAX_NONCES=10000
KEY_ID_RE=re.compile(r"[0-9a-f]{64}")
NONCE_RE=re.compile(r"[A-Za-z0-9._:-]{8,128}")
SIGNATURE_RE=re.compile(r"[0-9a-f]{128}")
HEADER_KEY_ID="X-Naroth-Key-Id"
HEADER_NONCE="X-Naroth-Nonce"
HEADER_TIMESTAMP="X-Naroth-Timestamp"
HEADER_SIGNATURE="X-Naroth-Signature"
BUNDLE_SHA_HEADER="X-Naroth-Bundle-Sha256"

class ShareClientError(ValueError):
    """A refused or malformed evidence-sharing request."""
    def __init__(self,reason,status=None,response=None):
        super().__init__(reason)
        self.reason=reason
        self.status=status
        self.response=response

class _Refused(Exception):
    def __init__(self,status,reason):
        super().__init__(reason)
        self.status=status
        self.reason=reason

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))

def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()

def is_loopback_host(host):
    if type(host) is not str or not host:
        return False
    if host.lower()=="localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False

def validate_bind_host(host,allow_non_loopback=False):
    if type(host) is not str or not host or host!=host.strip():
        raise ValueError("invalid bind host")
    if type(allow_non_loopback) is not bool:
        raise ValueError("invalid allow-non-loopback flag")
    if is_loopback_host(host):
        return host
    if not allow_non_loopback:
        raise ValueError("refusing to bind non-loopback host without explicit --allow-non-loopback")
    return host

def request_signature_payload(method,path,key_id,nonce,timestamp,body):
    if type(body) is bytearray:
        body=bytes(body)
    if type(body) is not bytes:
        raise ValueError("request body must be bytes")
    fields=dict(format=REQUEST_SIGNATURE_FORMAT,method=method,path=path,key_id=key_id,
                nonce=nonce,timestamp=int(timestamp),body_sha256=sha256_hex(body))
    return (REQUEST_SIGNATURE_FORMAT+"\0"+canonical(fields)).encode("utf-8")

def load_signing_material(key_or_material):
    if isinstance(key_or_material,dict):
        material=key_or_material
    elif isinstance(key_or_material,(str,Path)):
        material=patch.read_key_material(key_path=key_or_material,for_signing=True)
    else:
        raise ValueError("Ed25519 private key required")
    if not material.get("ok",True):
        raise ValueError(material.get("reason") or "Ed25519 private key unreadable")
    if (material.get("algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519
        or material.get("seed") is None or not material.get("public")):
        raise ValueError("Ed25519 private key required")
    return material

def load_public_material(key_or_material):
    if isinstance(key_or_material,dict):
        material=dict(key_or_material)
    elif isinstance(key_or_material,(str,Path)):
        material=patch.read_key_material(public_key_path=key_or_material,for_signing=False)
    else:
        raise ValueError("Ed25519 public key required")
    if not material.get("ok",True):
        raise ValueError(material.get("reason") or "Ed25519 public key unreadable")
    public=material.get("public")
    if material.get("algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519 or type(public) is not bytes or len(public)!=32:
        raise ValueError("Ed25519 public key required")
    material["key_id"]=sha256_hex(public)
    return material

def load_allowed_public_keys(allowed_public_keys):
    if isinstance(allowed_public_keys,(str,Path)):
        items=[allowed_public_keys]
    else:
        try:items=list(allowed_public_keys or [])
        except TypeError as exc:raise ValueError("allowed public keys must be paths") from exc
    if not items:
        raise ValueError("at least one allowed public key is required")
    keys={}
    for item in items:
        if isinstance(item,dict):
            public=load_public_material(item)["public"]
        elif isinstance(item,(bytes,bytearray)):
            public=bytes(item)
            if len(public)!=32:
                raise ValueError("malformed Ed25519 public key")
        else:
            path=Path(item)
            if path.is_symlink() or not path.is_file():
                raise ValueError("public key unreadable")
            try:raw=path.read_bytes()
            except OSError as exc:
                raise ValueError("public key unreadable") from exc
            try:public=ed25519.decode_public(raw)
            except ValueError as exc:
                raise ValueError("malformed Ed25519 public key") from exc
        keys[sha256_hex(public)]=public
    return keys

def signed_request_headers(key_or_material,method,path,body=b"",nonce=None,timestamp=None,now=None):
    material=load_signing_material(key_or_material)
    if type(body) is bytearray:
        body=bytes(body)
    if type(body) is not bytes:
        raise ValueError("request body must be bytes")
    method=str(method).upper()
    if method not in ("GET","POST"):
        raise ValueError("unsupported request method")
    if type(path) is not str or not path.startswith("/"):
        raise ValueError("invalid request path")
    if nonce is None:
        nonce=secrets.token_hex(16)
    if type(nonce) is not str or not NONCE_RE.fullmatch(nonce):
        raise ValueError("invalid request nonce")
    if timestamp is None:
        timestamp=int((now or time.time)())
    if type(timestamp) is bool or type(timestamp) is not int:
        raise ValueError("invalid request timestamp")
    payload=request_signature_payload(method,path,material["key_id"],nonce,timestamp,body)
    signature=ed25519.sign(material["seed"],payload).hex()
    return {HEADER_KEY_ID:material["key_id"],HEADER_NONCE:nonce,
            HEADER_TIMESTAMP:str(timestamp),HEADER_SIGNATURE:signature}

def _base_url_parts(base_url):
    parts=urlsplit(base_url)
    if (parts.scheme!="http" or not parts.hostname or parts.username is not None
        or parts.password is not None):
        raise ValueError("peer URL must be http://host:port")
    if parts.path not in ("","/") or parts.query or parts.fragment:
        raise ValueError("peer URL must not contain a path, query, or fragment")
    try:port=parts.port or 80
    except ValueError as exc:
        raise ValueError("invalid peer URL port") from exc
    return parts.hostname,port

def _http_request(base_url,method,path,headers,body=b"",timeout=10.0):
    host,port=_base_url_parts(base_url)
    connection=http.client.HTTPConnection(host,port,timeout=timeout)
    try:
        connection.request(method,path,body=body if body else None,headers=headers)
        response=connection.getresponse()
        data=response.read(MAX_BUNDLE_BYTES+65536)
        response_headers={key.lower():value for key,value in response.getheaders()}
        return response.status,response_headers,data
    except (OSError,http.client.HTTPException) as exc:
        raise ShareClientError("network error: "+str(exc)) from exc
    finally:
        connection.close()

def _refused_response(status,data):
    try:payload=json.loads(data)
    except (ValueError,UnicodeDecodeError):payload={}
    reason=payload.get("reason") if isinstance(payload,dict) and isinstance(payload.get("reason"),str) else "request refused"
    raise ShareClientError(reason,status=status,response=payload if isinstance(payload,dict) else None)

def publish_bundle(base_url,key_or_material,bundle_bytes,nonce=None,timestamp=None,timeout=10.0):
    if type(bundle_bytes) is bytearray:
        bundle_bytes=bytes(bundle_bytes)
    if type(bundle_bytes) is not bytes or not bundle_bytes:
        raise ValueError("bundle must be non-empty bytes")
    if len(bundle_bytes)>MAX_BUNDLE_BYTES:
        raise ValueError("bundle too large")
    headers=signed_request_headers(key_or_material,"POST","/publish",bundle_bytes,nonce,timestamp)
    headers["Content-Type"]="application/octet-stream"
    status,response_headers,data=_http_request(base_url,"POST","/publish",headers,bundle_bytes,timeout)
    if status!=200:
        _refused_response(status,data)
    try:payload=json.loads(data)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ShareClientError("malformed server response",status=status) from exc
    if type(payload) is not dict or payload.get("ok") is not True:
        raise ShareClientError("publish refused",status=status,response=payload if isinstance(payload,dict) else None)
    return payload

def fetch_bundle(base_url,key_or_material,target_key_id,nonce=None,timestamp=None,timeout=10.0):
    if type(target_key_id) is not str or not KEY_ID_RE.fullmatch(target_key_id):
        raise ValueError("invalid target key id")
    path="/bundle/"+target_key_id
    headers=signed_request_headers(key_or_material,"GET",path,b"",nonce,timestamp)
    status,response_headers,data=_http_request(base_url,"GET",path,headers,b"",timeout)
    if status!=200:
        _refused_response(status,data)
    if len(data)>MAX_BUNDLE_BYTES:
        raise ShareClientError("bundle too large",status=status)
    return data

def export_local_bundle(state,key_path):
    material=load_signing_material(key_path)
    try:
        with tempfile.TemporaryDirectory(prefix=".naroth-share-") as tmp:
            output=Path(tmp)/"evidence-chain.zip"
            exported=p.export_chain(Path(state),output,key_path=key_path,require_signed=True)
            raw=output.read_bytes()
    except p.ArchiveError as exc:
        raise ValueError(str(exc)) from exc
    if (exported.get("signature_algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519
        or exported.get("key_id")!=material["key_id"]):
        raise ValueError("local evidence chain is not signed with the Ed25519 sharing key")
    return dict(bundle=raw,sha256=sha256_hex(raw),key_id=material["key_id"],export=exported)

def verify_peer_bundle(bundle_bytes,peer_key_id,peer_public_key):
    if type(peer_key_id) is not str or not KEY_ID_RE.fullmatch(peer_key_id):
        raise ValueError("invalid peer key id")
    peer=load_public_material(peer_public_key)
    if peer["key_id"]!=peer_key_id:
        raise ValueError("peer public key does not match peer key id")
    if type(bundle_bytes) is bytearray:
        bundle_bytes=bytes(bundle_bytes)
    if type(bundle_bytes) is not bytes or not bundle_bytes:
        raise ValueError("peer bundle empty")
    if len(bundle_bytes)>MAX_BUNDLE_BYTES:
        raise ValueError("peer bundle too large")
    with tempfile.TemporaryDirectory(prefix=".naroth-share-peer-") as tmp:
        archive=Path(tmp)/"peer.zip"
        archive.write_bytes(bundle_bytes)
        target=Path(tmp)/"state"
        try:
            imported=p.import_archive(archive,target,public_key_path=peer_public_key,require_signed=True)
        except ValueError as exc:
            raise ValueError("peer chain verification failed: "+str(exc)) from exc
        if not imported.get("ok"):
            raise ValueError("peer chain verification failed: "+str(imported.get("error") or imported.get("reason")))
        head=imported.get("head_record_id")
        if type(head) is not str or not e.SESSION_RE.fullmatch(head):
            raise ValueError("peer chain head invalid")
        verified=e.verify_bundle(target/e.DIRNAME/(head+".json"),
                                 public_key_path=peer_public_key,require_signed=True)
        if not verified.get("valid"):
            raise ValueError("peer chain verification failed: "+str(verified.get("error")))
        if (verified.get("signature_status")!="valid" or verified.get("chain_status")!="valid"
            or verified.get("signature_algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519
            or verified.get("key_id")!=peer_key_id):
            raise ValueError("peer chain is not signed by the peer key id")
        return dict(imported=imported,verified=verified)

def exchange_with_peer(state,key_path,peer_url,peer_key_id,peer_public_key,timeout=10.0):
    local=load_signing_material(key_path)
    if type(peer_key_id) is not str or not KEY_ID_RE.fullmatch(peer_key_id):
        raise ValueError("invalid peer key id")
    peer=load_public_material(peer_public_key)
    if peer["key_id"]!=peer_key_id:
        raise ValueError("peer public key does not match peer key id")
    local_bundle=export_local_bundle(state,key_path)
    published=publish_bundle(peer_url,key_path,local_bundle["bundle"],timeout=timeout)
    peer_bytes=fetch_bundle(peer_url,key_path,peer_key_id,timeout=timeout)
    checked=verify_peer_bundle(peer_bytes,peer_key_id,peer_public_key)
    imported=checked["imported"];verified=checked["verified"]
    final=verified.get("final_state") if isinstance(verified.get("final_state"),dict) else {}
    return dict(format=CLIENT_FORMAT,ok=True,status="verified",server=peer_url,
                key_id=local["key_id"],
                local_bundle_sha256=local_bundle["sha256"],
                local_bundle_size=len(local_bundle["bundle"]),
                published=published,
                peer_key_id=peer_key_id,
                peer_bundle_sha256=sha256_hex(peer_bytes),
                peer_bundle_size=len(peer_bytes),
                peer_verified=True,
                peer_chain_status=verified.get("chain_status"),
                peer_chain_length=verified.get("chain_length"),
                peer_record_count=verified.get("record_count"),
                peer_signature_algorithm=verified.get("signature_algorithm"),
                peer_signature_key_id=verified.get("key_id"),
                peer_head_record_id=imported.get("head_record_id"),
                peer_final_status=final.get("status"))

def read_audit_entries(path):
    p=Path(path)
    if p.is_dir():
        p=p/AUDIT_NAME
    if not p.exists():
        return []
    if p.is_symlink() or not p.is_file():
        raise ValueError("invalid audit log")
    try:lines=p.read_text(encoding="utf-8").splitlines()
    except (OSError,UnicodeDecodeError) as exc:
        raise ValueError("audit log unreadable") from exc
    entries=[]
    for line in lines:
        if not line.strip():
            continue
        try:entry=json.loads(line)
        except ValueError as exc:
            raise ValueError("malformed audit log") from exc
        if type(entry) is not dict:
            raise ValueError("malformed audit log")
        entries.append(entry)
    return entries

class _ShareHTTPServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def handle_error(self,request,client_address):
        return

def _is_ipv6(host):
    try:return ipaddress.ip_address(host).version==6
    except ValueError:return False

def _handler_class():
    class Handler(BaseHTTPRequestHandler):
        server_version="NarothEvidenceShare/1"
        def log_message(self,format,*args):
            return
        def do_GET(self):
            self._dispatch("GET")
        def do_POST(self):
            self._dispatch("POST")
        def _json(self,status,payload):
            data=(canonical(payload)+"\n").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            try:self.wfile.write(data)
            except OSError:pass
        def _raw(self,status,data,headers):
            self.send_response(status)
            self.send_header("Content-Type","application/octet-stream")
            self.send_header("Content-Length",str(len(data)))
            for key,value in headers.items():
                self.send_header(key,value)
            self.end_headers()
            try:self.wfile.write(data)
            except OSError:pass
        def _dispatch(self,method):
            share=self.server.share
            event="request";target_key_id=None
            key_id_header=self.headers.get(HEADER_KEY_ID)
            audit_key_id=key_id_header if isinstance(key_id_header,str) and 0<len(key_id_header)<=128 else None
            nonce_header=self.headers.get(HEADER_NONCE)
            try:
                parsed=urlsplit(self.path)
                path=parsed.path
                if parsed.query or parsed.fragment:
                    raise _Refused(404,"route_not_found")
                if method=="POST" and path=="/publish":
                    event="publish"
                elif method=="GET" and path.startswith("/bundle/"):
                    event="fetch"
                    target=path[len("/bundle/"):]
                    if not KEY_ID_RE.fullmatch(target):
                        raise _Refused(404,"route_not_found")
                    target_key_id=target
                else:
                    raise _Refused(404,"route_not_found")
                key_id=self.headers.get(HEADER_KEY_ID)
                nonce=self.headers.get(HEADER_NONCE)
                timestamp_raw=self.headers.get(HEADER_TIMESTAMP)
                signature=self.headers.get(HEADER_SIGNATURE)
                if not signature:
                    raise _Refused(401,"unsigned_request")
                if not key_id or not nonce or not timestamp_raw:
                    raise _Refused(400,"missing_request_headers")
                audit_key_id=key_id if len(key_id)<=128 else None
                if not KEY_ID_RE.fullmatch(key_id):
                    raise _Refused(400,"malformed_key_id")
                if not NONCE_RE.fullmatch(nonce):
                    raise _Refused(400,"malformed_nonce")
                if not re.fullmatch(r"[0-9]+",timestamp_raw):
                    raise _Refused(400,"malformed_timestamp")
                timestamp=int(timestamp_raw)
                if not SIGNATURE_RE.fullmatch(signature):
                    raise _Refused(400,"malformed_signature")
                public=share.allowed_keys.get(key_id)
                if public is None:
                    raise _Refused(403,"unknown_public_key")
                now=int(share.now())
                if timestamp<now-share.timestamp_window:
                    raise _Refused(401,"stale_timestamp")
                if timestamp>now+share.timestamp_window:
                    raise _Refused(401,"future_timestamp")
                content_length_raw=self.headers.get("Content-Length")
                if content_length_raw is None:
                    length=0
                else:
                    if not re.fullmatch(r"[0-9]+",content_length_raw.strip()):
                        raise _Refused(400,"malformed_content_length")
                    length=int(content_length_raw)
                    if length>MAX_BUNDLE_BYTES:
                        raise _Refused(413,"bundle_too_large")
                body=self.rfile.read(length) if length else b""
                if len(body)!=length:
                    raise _Refused(400,"incomplete_body")
                if method=="GET" and body:
                    raise _Refused(400,"unexpected_body")
                if method=="POST" and not body:
                    raise _Refused(400,"empty_bundle")
                payload=request_signature_payload(method,path,key_id,nonce,timestamp,body)
                try:
                    valid=ed25519.verify(public,payload,bytes.fromhex(signature))
                except (ValueError,TypeError):
                    valid=False
                if not valid:
                    raise _Refused(401,"invalid_signature")
                if not share.use_nonce(key_id,nonce,now):
                    raise _Refused(409,"replayed_nonce")
                if event=="publish":
                    bundle_sha=sha256_hex(body)
                    share.store_bundle(key_id,body)
                    share.audit(event="publish",decision="accepted",key_id=key_id,
                                reason="accepted_publish",target_key_id=key_id,nonce=nonce)
                    self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="accepted",
                                        route="publish",key_id=key_id,
                                        bundle_sha256=bundle_sha,bundle_size=len(body)))
                else:
                    bundle=share.load_bundle(target_key_id)
                    share.audit(event="fetch",decision="accepted",key_id=key_id,
                                reason="accepted_fetch",target_key_id=target_key_id,nonce=nonce)
                    self._raw(200,bundle,{HEADER_KEY_ID:target_key_id,
                                          BUNDLE_SHA_HEADER:sha256_hex(bundle)})
            except _Refused as exc:
                try:
                    share.audit(event=event,decision="refused",key_id=audit_key_id,
                                reason=exc.reason,target_key_id=target_key_id,
                                nonce=nonce_header if isinstance(nonce_header,str) and len(nonce_header)<=128 else None)
                except OSError:
                    pass
                self._json(exc.status,dict(format=RESPONSE_FORMAT,ok=False,status="refused",
                                           reason=exc.reason,key_id=audit_key_id,
                                           target_key_id=target_key_id))
            except Exception:
                try:
                    share.audit(event=event,decision="refused",key_id=audit_key_id,
                                reason="server_error",target_key_id=target_key_id)
                except OSError:
                    pass
                self._json(500,dict(format=RESPONSE_FORMAT,ok=False,status="refused",
                                    reason="server_error",key_id=audit_key_id,
                                    target_key_id=target_key_id))
    return Handler

class ShareServer:
    def __init__(self,host=DEFAULT_HOST,port=DEFAULT_PORT,allowed_public_keys=None,data_dir=None,
                 timestamp_window=DEFAULT_TIMESTAMP_WINDOW,allow_non_loopback=False,now=None):
        requested_host=validate_bind_host(host,allow_non_loopback)
        if type(port) is not int or port<0 or port>65535:
            raise ValueError("invalid port")
        if type(timestamp_window) is not int or not 1<=timestamp_window<=MAX_TIMESTAMP_WINDOW:
            raise ValueError("invalid timestamp window")
        self.timestamp_window=timestamp_window
        self.allowed_keys=load_allowed_public_keys(allowed_public_keys)
        if data_dir is None:
            raise ValueError("share data directory required")
        self.data_dir=Path(data_dir)
        if self.data_dir.is_symlink() or (self.data_dir.exists() and not self.data_dir.is_dir()):
            raise ValueError("invalid share data directory")
        if not self.data_dir.exists():
            self.data_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.bundle_dir=self.data_dir/BUNDLE_DIR
        if self.bundle_dir.is_symlink() or (self.bundle_dir.exists() and not self.bundle_dir.is_dir()):
            raise ValueError("invalid bundle directory")
        if not self.bundle_dir.exists():
            self.bundle_dir.mkdir(mode=0o700,exist_ok=True)
        self.audit_path=self.data_dir/AUDIT_NAME
        if self.audit_path.is_symlink() or (self.audit_path.exists() and not self.audit_path.is_file()):
            raise ValueError("invalid audit log path")
        if not self.audit_path.exists():
            fd=os.open(self.audit_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
            try:os.fsync(fd)
            finally:os.close(fd)
        self._now_fn=now or time.time
        self._nonces={}
        self._nonce_lock=threading.Lock()
        self._audit_lock=threading.Lock()
        base=_ShareHTTPServer
        if _is_ipv6(requested_host):
            class IPv6ShareHTTPServer(_ShareHTTPServer):
                address_family=socket.AF_INET6
            base=IPv6ShareHTTPServer
        try:
            self.httpd=base((requested_host,port),_handler_class())
        except OSError as exc:
            raise ValueError("cannot bind evidence share server: "+str(exc)) from exc
        self.httpd.share=self
        self.host=self.httpd.server_address[0]
        self.requested_host=requested_host
        self.port=self.httpd.server_address[1]
        self.loopback=is_loopback_host(self.host) or is_loopback_host(requested_host)
        self._thread=None
        self._stopped=False

    @property
    def allowed_key_ids(self):
        return tuple(sorted(self.allowed_keys))

    @property
    def url(self):
        host="["+self.host+"]" if ":" in self.host and not self.host.startswith("[") else self.host
        return "http://"+host+":"+str(self.port)

    def now(self):
        return self._now_fn()

    def _audit(self,event,decision,key_id,reason,target_key_id=None,nonce=None):
        entry=dict(format=AUDIT_FORMAT,time=int(self.now()),event=event,decision=decision,
                   key_id=key_id,reason=reason)
        if target_key_id is not None:
            entry["target_key_id"]=target_key_id
        if nonce is not None:
            entry["nonce"]=nonce
        line=(canonical(entry)+"\n").encode("utf-8")
        with self._audit_lock:
            fd=os.open(self.audit_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
            try:
                view=memoryview(line)
                while view:
                    written=os.write(fd,view)
                    view=view[written:]
                os.fsync(fd)
            finally:
                os.close(fd)

    def audit(self,event,decision,key_id,reason,target_key_id=None,nonce=None):
        return self._audit(event,decision,key_id,reason,target_key_id=target_key_id,nonce=nonce)

    def use_nonce(self,key_id,nonce,now):
        with self._nonce_lock:
            for key,expiry in list(self._nonces.items()):
                if expiry<=now:
                    del self._nonces[key]
            token=(key_id,nonce)
            if token in self._nonces:
                return False
            if len(self._nonces)>=MAX_NONCES:
                oldest=next(iter(self._nonces))
                del self._nonces[oldest]
            self._nonces[token]=now+self.timestamp_window*2+2
            return True

    def store_bundle(self,key_id,bundle_bytes):
        if not KEY_ID_RE.fullmatch(key_id):
            raise ValueError("invalid key id")
        target=self.bundle_dir/(key_id+".bundle")
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise OSError("invalid bundle storage path")
        fd,name=tempfile.mkstemp(dir=self.bundle_dir,prefix=".bundle-")
        try:
            os.fchmod(fd,0o600)
            with os.fdopen(fd,"wb") as handle:
                handle.write(bundle_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name,target)
        finally:
            Path(name).unlink(missing_ok=True)

    def load_bundle(self,target_key_id):
        if type(target_key_id) is not str or not KEY_ID_RE.fullmatch(target_key_id):
            raise _Refused(400,"malformed_key_id")
        target=self.bundle_dir/(target_key_id+".bundle")
        if target.is_symlink() or not target.is_file():
            raise _Refused(404,"bundle_not_found")
        try:data=target.read_bytes()
        except OSError as exc:
            raise _Refused(404,"bundle_not_found") from exc
        if len(data)>MAX_BUNDLE_BYTES:
            raise _Refused(413,"bundle_too_large")
        return data

    def start(self):
        if self._thread is not None:
            raise ValueError("server already started")
        self._thread=threading.Thread(target=self._serve,name="naroth-share-server",daemon=True)
        self._thread.start()
        return self

    def _serve(self):
        self.httpd.serve_forever(poll_interval=0.05)

    def serve_forever(self):
        try:
            self.httpd.serve_forever(poll_interval=0.05)
        finally:
            self.httpd.server_close()

    def stop(self):
        if self._stopped:
            return
        self._stopped=True
        if self._thread is not None and self._thread.is_alive():
            self.httpd.shutdown()
            self._thread.join(timeout=5)
        self.httpd.server_close()
        self._thread=None

def _server_info(server):
    return dict(format=SERVER_FORMAT,status="listening",host=server.host,
                requested_host=server.requested_host,port=server.port,url=server.url,
                data_dir=str(server.data_dir.resolve()),timestamp_window=server.timestamp_window,
                allowed_key_ids=list(server.allowed_key_ids),loopback=server.loopback)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    serve=sub.add_parser("serve",help="Start the loopback-only signed evidence-sharing endpoint")
    serve.add_argument("--host",default=DEFAULT_HOST,
                       help="Bind host; default loopback 127.0.0.1. Non-loopback also requires --allow-non-loopback.")
    serve.add_argument("--port",type=int,default=DEFAULT_PORT,help="Bind port; default 8765")
    serve.add_argument("--allowed-public-key",action="append",required=True,metavar="PATH",
                       help="Ed25519 public key file for an allowed client; repeat for more keys")
    serve.add_argument("--data-dir",type=Path,required=True,help="Directory for stored bundles and audit.jsonl")
    serve.add_argument("--timestamp-window",type=int,default=DEFAULT_TIMESTAMP_WINDOW,
                       help="Allowed timestamp difference in seconds; default 60")
    serve.add_argument("--allow-non-loopback",action="store_true",
                       help="Explicitly allow binding a non-loopback host set with --host")
    client=sub.add_parser("client",aliases=["exchange"],
                          help="Publish the local evidence bundle, fetch a peer bundle by key id, and verify its chain")
    client.add_argument("--state",type=Path,required=True,help="Local evidence state directory")
    client.add_argument("--key","--review-key",dest="key",required=True,help="Local Ed25519 private key file")
    client.add_argument("--peer-url",required=True,help="Peer endpoint base URL, for example http://127.0.0.1:8765")
    client.add_argument("--peer-key-id",required=True,help="Peer public key id (SHA-256 hex of the peer public key)")
    client.add_argument("--peer-public-key",required=True,help="Peer Ed25519 public key file")
    client.add_argument("--timeout",type=float,default=10.0,help="HTTP timeout in seconds; default 10")
    args=parser.parse_args(argv)
    if args.cmd=="serve":
        try:
            server=ShareServer(host=args.host,port=args.port,
                               allowed_public_keys=args.allowed_public_key,
                               data_dir=args.data_dir,timestamp_window=args.timestamp_window,
                               allow_non_loopback=args.allow_non_loopback)
        except (OSError,ValueError) as exc:
            print("EVIDENCE_SHARE_SERVER refused: "+str(exc),flush=True)
            return 2
        print("EVIDENCE_SHARE_SERVER "+canonical(_server_info(server)),flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            try:server.httpd.server_close()
            except OSError:pass
        return 0
    try:
        result=exchange_with_peer(args.state,args.key,args.peer_url,args.peer_key_id,
                                  args.peer_public_key,timeout=args.timeout)
    except (OSError,ValueError) as exc:
        payload=dict(format=CLIENT_FORMAT,ok=False,status="refused",reason=str(exc),
                     status_code=getattr(exc,"status",None))
        print("EVIDENCE_SHARE "+canonical(payload),flush=True)
        return 2
    print("EVIDENCE_SHARE "+canonical(result),flush=True)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
