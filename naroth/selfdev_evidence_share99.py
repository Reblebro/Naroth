#!/usr/bin/env python3
"""Ed25519-authenticated evidence-sharing endpoint and client.

The server is off unless the serve subcommand is started. It binds to loopback
by default in plain HTTP mode. Non-loopback binding requires TLS and the
explicit --allow-non-loopback flag. TLS clients pin the SHA-256 fingerprint of
the server certificate public key in a config file. It stores one opaque
evidence-chain bundle per publisher key id, keeps nonces and timestamps in a
locked persistent replay file, and writes an audit log with TLS and pinning
results. Every publish and fetch request must carry an Ed25519 signature from
an allowed public key, a fresh nonce, and a timestamp inside the configured
window. No outbound internet access is performed here.
"""
import argparse,base64,binascii,contextlib,fcntl,hashlib,http.client,ipaddress,json,math,os,re,secrets,socket,ssl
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
PIN_FORMAT="seth-evidence-share-pin-v1"
REPLAY_FORMAT="seth-evidence-share-replay-v1"
AUDIT_NAME="audit.jsonl"
BUNDLE_DIR="bundles"
REPLAY_NAME="replay.json"
REPLAY_LOCK_NAME="replay.lock"
DEFAULT_HOST="127.0.0.1"
DEFAULT_PORT=8765
DEFAULT_TIMESTAMP_WINDOW=60
DEFAULT_RETRY_ATTEMPTS=4
DEFAULT_RETRY_DELAY=0.5
DEFAULT_RETRY_TIMEOUT=5.0
MAX_TIMESTAMP_WINDOW=86400
MAX_BUNDLE_BYTES=16*1024*1024
MAX_NONCES=10000
KEY_ID_RE=re.compile(r"[0-9a-f]{64}")
NONCE_RE=re.compile(r"[A-Za-z0-9._:-]{8,128}")
SIGNATURE_RE=re.compile(r"[0-9a-f]{128}")
FINGERPRINT_RE=re.compile(r"[0-9a-f]{64}")
HEADER_KEY_ID="X-Naroth-Key-Id"
HEADER_NONCE="X-Naroth-Nonce"
HEADER_TIMESTAMP="X-Naroth-Timestamp"
HEADER_SIGNATURE="X-Naroth-Signature"
HEADER_TLS_PIN="X-Naroth-TLS-Pin"
BUNDLE_SHA_HEADER="X-Naroth-Bundle-Sha256"
PIN_RESULTS=("matched","mismatch")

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

def request_signature_payload(method,path,key_id,nonce,timestamp,body,tls_pin=None):
    if type(body) is bytearray:
        body=bytes(body)
    if type(body) is not bytes:
        raise ValueError("request body must be bytes")
    fields=dict(format=REQUEST_SIGNATURE_FORMAT,method=method,path=path,key_id=key_id,
                nonce=nonce,timestamp=int(timestamp),body_sha256=sha256_hex(body))
    if tls_pin is not None:
        if type(tls_pin) is not str or tls_pin not in PIN_RESULTS:
            raise ValueError("invalid TLS pin result")
        fields["tls_pin"]=tls_pin
    return (REQUEST_SIGNATURE_FORMAT+"\0"+canonical(fields)).encode("utf-8")

def _der_tlv(data,offset,limit):
    if offset+2>limit:
        raise ValueError("malformed certificate")
    tag=data[offset];pos=offset+1
    first=data[pos];pos+=1
    if first & 0x80:
        count=first & 0x7f
        if count==0 or count>4 or pos+count>limit:
            raise ValueError("malformed certificate")
        length=int.from_bytes(data[pos:pos+count],"big");pos+=count
    else:
        length=first
    end=pos+length
    if end>limit:
        raise ValueError("malformed certificate")
    return tag,pos,end,offset

def _der_children(data,start,end):
    children=[];pos=start
    while pos<end:
        child=_der_tlv(data,pos,end)
        children.append(child);pos=child[2]
    if pos!=end:
        raise ValueError("malformed certificate")
    return children

def _certificate_der(cert_bytes):
    if type(cert_bytes) is bytearray:
        cert_bytes=bytes(cert_bytes)
    if type(cert_bytes) is not bytes or not cert_bytes:
        raise ValueError("invalid certificate")
    begin=b"-----BEGIN CERTIFICATE-----"
    end_marker=b"-----END CERTIFICATE-----"
    if begin in cert_bytes:
        try:
            start=cert_bytes.index(begin)+len(begin)
            end=cert_bytes.index(end_marker,start)
            body=b"".join(cert_bytes[start:end].split())
            return base64.b64decode(body,validate=True)
        except (ValueError,binascii.Error) as exc:
            raise ValueError("malformed certificate") from exc
    return cert_bytes

def certificate_public_key_fingerprint(cert_bytes):
    """Return SHA-256 hex of a PEM or DER certificate's SubjectPublicKeyInfo."""
    cert_der=_certificate_der(cert_bytes)
    if not cert_der:
        raise ValueError("invalid certificate")
    root=_der_tlv(cert_der,0,len(cert_der))
    if root[0]!=0x30 or root[2]!=len(cert_der):
        raise ValueError("malformed certificate")
    top=_der_children(cert_der,root[1],root[2])
    if len(top)<3 or top[0][0]!=0x30:
        raise ValueError("malformed certificate")
    tbs=top[0]
    fields=_der_children(cert_der,tbs[1],tbs[2])
    start=1 if fields and fields[0][0]==0xA0 else 0
    spki_index=start+5
    if len(fields)<=spki_index or fields[spki_index][0]!=0x30:
        raise ValueError("malformed certificate")
    spki=fields[spki_index]
    return sha256_hex(cert_der[spki[3]:spki[2]])

def load_tls_pin_file(path):
    if path is None:
        raise ValueError("https peer URL requires a TLS pin config file")
    if not isinstance(path,(str,Path)):
        raise ValueError("TLS pin config unreadable")
    pin_path=Path(path)
    if pin_path.is_symlink() or not pin_path.is_file():
        raise ValueError("TLS pin config unreadable")
    try:raw=pin_path.read_bytes()
    except OSError as exc:
        raise ValueError("TLS pin config unreadable") from exc
    if len(raw)>65536:
        raise ValueError("TLS pin config too large")
    try:config=json.loads(raw.decode("utf-8"))
    except (ValueError,UnicodeDecodeError) as exc:
        raise ValueError("TLS pin config malformed") from exc
    if type(config) is not dict:
        raise ValueError("TLS pin config malformed")
    if "format" in config and config.get("format")!=PIN_FORMAT:
        raise ValueError("TLS pin config malformed")
    fingerprint=config.get("server_public_key_sha256")
    if type(fingerprint) is not str or not FINGERPRINT_RE.fullmatch(fingerprint):
        raise ValueError("TLS pin config malformed")
    return fingerprint

def load_server_tls(cert_path,key_path):
    if cert_path is None or key_path is None:
        raise ValueError("TLS requires both certificate and key")
    if not isinstance(cert_path,(str,Path)) or not isinstance(key_path,(str,Path)):
        raise ValueError("TLS certificate or key unreadable")
    cert=Path(cert_path);key=Path(key_path)
    for label,path in (("certificate",cert),("key",key)):
        if path.is_symlink() or not path.is_file():
            raise ValueError("TLS "+label+" unreadable")
        try:
            if path.stat().st_size==0:
                raise ValueError("TLS "+label+" empty")
        except OSError as exc:
            raise ValueError("TLS "+label+" unreadable") from exc
    try:
        if (key.stat().st_mode & 0o077)!=0:
            raise ValueError("TLS key permissions must not allow group or other access")
    except OSError as exc:
        raise ValueError("TLS key unreadable") from exc
    try:
        cert_der=cert.read_bytes()
        fingerprint=certificate_public_key_fingerprint(cert_der)
    except (OSError,ValueError) as exc:
        raise ValueError("TLS certificate malformed") from exc
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:
        context.load_cert_chain(certfile=str(cert),keyfile=str(key))
    except (OSError,ssl.SSLError,ValueError) as exc:
        raise ValueError("invalid TLS certificate or key: "+str(exc)) from exc
    return context,fingerprint,cert.resolve(),key.resolve()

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

def signed_request_headers(key_or_material,method,path,body=b"",nonce=None,timestamp=None,now=None,tls_pin=None):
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
    payload=request_signature_payload(method,path,material["key_id"],nonce,timestamp,body,tls_pin=tls_pin)
    signature=ed25519.sign(material["seed"],payload).hex()
    headers={HEADER_KEY_ID:material["key_id"],HEADER_NONCE:nonce,
             HEADER_TIMESTAMP:str(timestamp),HEADER_SIGNATURE:signature}
    if tls_pin is not None:
        headers[HEADER_TLS_PIN]=tls_pin
    return headers

def _base_url_parts(base_url):
    if type(base_url) is not str:
        raise ValueError("peer URL must be http://host:port or https://host:port")
    parts=urlsplit(base_url)
    if (parts.scheme not in ("http","https") or not parts.hostname or parts.username is not None
        or parts.password is not None):
        raise ValueError("peer URL must be http://host:port or https://host:port")
    if parts.path not in ("","/") or parts.query or parts.fragment:
        raise ValueError("peer URL must not contain a path, query, or fragment")
    try:
        port=parts.port or (443 if parts.scheme=="https" else 80)
    except ValueError as exc:
        raise ValueError("invalid peer URL port") from exc
    return parts.scheme,parts.hostname,port

def _http_request(base_url,method,path,headers,body=b"",timeout=10.0,pin_file=None):
    scheme,host,port=_base_url_parts(base_url)
    expected_pin=None
    if scheme=="https":
        if pin_file is None:
            raise ValueError("https peer URL requires a TLS pin config file")
        expected_pin=load_tls_pin_file(pin_file)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname=False
        context.verify_mode=ssl.CERT_NONE
        connection=http.client.HTTPSConnection(host,port,timeout=timeout,context=context)
    else:
        if pin_file is not None:
            raise ValueError("TLS pin config file requires an https peer URL")
        connection=http.client.HTTPConnection(host,port,timeout=timeout)
    try:
        if scheme=="https":
            try:
                connection.connect()
            except (OSError,http.client.HTTPException,ssl.SSLError) as exc:
                raise ShareClientError("network error: "+str(exc)) from exc
            sock=connection.sock
            try:
                der=sock.getpeercert(binary_form=True) if sock is not None else None
                actual=certificate_public_key_fingerprint(der) if der else None
            except (OSError,ValueError) as exc:
                connection.close()
                raise ShareClientError("tls_pin_mismatch") from exc
            if actual!=expected_pin:
                connection.close()
                raise ShareClientError("tls_pin_mismatch")
        try:
            connection.request(method,path,body=body if body else None,headers=headers)
            response=connection.getresponse()
            data=response.read(MAX_BUNDLE_BYTES+65536)
            response_headers={key.lower():value for key,value in response.getheaders()}
            return response.status,response_headers,data
        except (OSError,http.client.HTTPException,ssl.SSLError) as exc:
            raise ShareClientError("network error: "+str(exc)) from exc
    finally:
        connection.close()

def _refused_response(status,data):
    try:payload=json.loads(data)
    except (ValueError,UnicodeDecodeError):payload={}
    reason=payload.get("reason") if isinstance(payload,dict) and isinstance(payload.get("reason"),str) else "request refused"
    raise ShareClientError(reason,status=status,response=payload if isinstance(payload,dict) else None)

def publish_bundle(base_url,key_or_material,bundle_bytes,nonce=None,timestamp=None,timeout=10.0,pin_file=None):
    if type(bundle_bytes) is bytearray:
        bundle_bytes=bytes(bundle_bytes)
    if type(bundle_bytes) is not bytes or not bundle_bytes:
        raise ValueError("bundle must be non-empty bytes")
    if len(bundle_bytes)>MAX_BUNDLE_BYTES:
        raise ValueError("bundle too large")
    scheme,_,_=_base_url_parts(base_url)
    tls_pin="matched" if scheme=="https" else None
    headers=signed_request_headers(key_or_material,"POST","/publish",bundle_bytes,nonce,timestamp,tls_pin=tls_pin)
    headers["Content-Type"]="application/octet-stream"
    status,response_headers,data=_http_request(base_url,"POST","/publish",headers,bundle_bytes,timeout,pin_file=pin_file)
    if status!=200:
        _refused_response(status,data)
    try:payload=json.loads(data)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ShareClientError("malformed server response",status=status) from exc
    if type(payload) is not dict or payload.get("ok") is not True:
        raise ShareClientError("publish refused",status=status,response=payload if isinstance(payload,dict) else None)
    return payload

def fetch_bundle(base_url,key_or_material,target_key_id,nonce=None,timestamp=None,timeout=10.0,pin_file=None):
    if type(target_key_id) is not str or not KEY_ID_RE.fullmatch(target_key_id):
        raise ValueError("invalid target key id")
    scheme,_,_=_base_url_parts(base_url)
    tls_pin="matched" if scheme=="https" else None
    path="/bundle/"+target_key_id
    headers=signed_request_headers(key_or_material,"GET",path,b"",nonce,timestamp,tls_pin=tls_pin)
    status,response_headers,data=_http_request(base_url,"GET",path,headers,b"",timeout,pin_file=pin_file)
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

def _validate_retry(attempts,delay,total_timeout):
    if type(attempts) is not int or not 1<=attempts<=100:
        raise ValueError("invalid retry attempts")
    for name,value in (("retry delay",delay),("retry timeout",total_timeout)):
        if (type(value) is bool or not isinstance(value,(int,float))
            or not math.isfinite(float(value)) or value<0):
            raise ValueError("invalid "+name)
    return attempts,float(delay),float(total_timeout)

def exchange_with_peer(state,key_path,peer_url,peer_key_id,peer_public_key,timeout=10.0,
                       pin_file=None,retry_attempts=DEFAULT_RETRY_ATTEMPTS,
                       retry_delay=DEFAULT_RETRY_DELAY,retry_timeout=DEFAULT_RETRY_TIMEOUT):
    local=load_signing_material(key_path)
    if type(peer_key_id) is not str or not KEY_ID_RE.fullmatch(peer_key_id):
        raise ValueError("invalid peer key id")
    peer=load_public_material(peer_public_key)
    if peer["key_id"]!=peer_key_id:
        raise ValueError("peer public key does not match peer key id")
    retry_attempts,retry_delay,retry_timeout=_validate_retry(retry_attempts,retry_delay,retry_timeout)
    scheme,_,_=_base_url_parts(peer_url)
    if scheme=="https":
        load_tls_pin_file(pin_file)
    elif pin_file is not None:
        raise ValueError("TLS pin config file requires an https peer URL")
    local_bundle=export_local_bundle(state,key_path)
    published=publish_bundle(peer_url,key_path,local_bundle["bundle"],timeout=timeout,pin_file=pin_file)
    fetch_started=time.monotonic()
    deadline=fetch_started+retry_timeout
    attempts=0
    last_error=None
    peer_bytes=None
    while attempts<retry_attempts:
        if attempts>0 and time.monotonic()>=deadline:
            break
        attempts+=1
        try:
            peer_bytes=fetch_bundle(peer_url,key_path,peer_key_id,timeout=timeout,pin_file=pin_file)
            last_error=None
            break
        except ShareClientError as exc:
            if exc.reason!="bundle_not_found":
                raise
            last_error=exc
            if attempts>=retry_attempts:
                break
            remaining=deadline-time.monotonic()
            if remaining<=0:
                break
            time.sleep(min(retry_delay,remaining))
    if last_error is not None:
        elapsed=time.monotonic()-fetch_started
        raise ShareClientError(
            f"peer bundle not published after {attempts} attempt(s) within {elapsed:.2f}s: bundle_not_found",
            status=last_error.status,response=last_error.response) from last_error
    checked=verify_peer_bundle(peer_bytes,peer_key_id,peer_public_key)
    imported=checked["imported"];verified=checked["verified"]
    final=verified.get("final_state") if isinstance(verified.get("final_state"),dict) else {}
    return dict(format=CLIENT_FORMAT,ok=True,status="verified",server=peer_url,
                key_id=local["key_id"],
                local_bundle_sha256=local_bundle["sha256"],
                local_bundle_size=len(local_bundle["bundle"]),
                published=published,
                fetch_attempts=attempts,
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

class ReplayStore:
    """Locked persistent replay cache for nonces and request timestamps."""
    def __init__(self,data_dir,window,now_fn,max_entries=MAX_NONCES):
        self.data_dir=Path(data_dir)
        self.path=self.data_dir/REPLAY_NAME
        self.lock_path=self.data_dir/REPLAY_LOCK_NAME
        if type(window) is not int or window<1:
            raise ValueError("invalid replay window")
        if type(max_entries) is not int or max_entries<1:
            raise ValueError("invalid replay capacity")
        self.window=window
        self.now=now_fn
        self.max_entries=max_entries
        for label,path in (("store",self.path),("lock",self.lock_path)):
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError("invalid replay "+label+" path")
        self._thread_lock=threading.Lock()
        with self._locked():
            if not self.path.exists():
                self._save_locked(dict(format=REPLAY_FORMAT,entries={}))
        self.prune_on_start(int(self.now()))

    @contextlib.contextmanager
    def _locked(self):
        with self._thread_lock:
            if self.lock_path.is_symlink() or (self.lock_path.exists() and not self.lock_path.is_file()):
                raise ValueError("invalid replay lock path")
            fd=os.open(self.lock_path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX)
                yield
            finally:
                try:fcntl.flock(fd,fcntl.LOCK_UN)
                finally:os.close(fd)

    def _load_locked(self):
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError("replay store missing or invalid")
        try:raw=self.path.read_bytes()
        except OSError as exc:
            raise ValueError("replay store unreadable") from exc
        if len(raw)>64*1024*1024:
            raise ValueError("replay store too large")
        try:data=json.loads(raw.decode("utf-8"))
        except (ValueError,UnicodeDecodeError) as exc:
            raise ValueError("replay store malformed") from exc
        if (type(data) is not dict or data.get("format")!=REPLAY_FORMAT
            or type(data.get("entries")) is not dict):
            raise ValueError("replay store malformed")
        entries={}
        for key,value in data["entries"].items():
            if type(key) is not str or type(value) is not dict:
                raise ValueError("replay store malformed")
            key_id=value.get("key_id");nonce=value.get("nonce")
            timestamp=value.get("timestamp");expires_at=value.get("expires_at")
            if (type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id)
                or type(nonce) is not str or not NONCE_RE.fullmatch(nonce)
                or type(timestamp) is not int or type(expires_at) is not int
                or key!=key_id+":"+nonce):
                raise ValueError("replay store malformed")
            entries[key]=dict(key_id=key_id,nonce=nonce,timestamp=timestamp,
                              expires_at=expires_at)
        return dict(format=REPLAY_FORMAT,entries=entries)

    def _save_locked(self,data):
        if self.path.is_symlink() or (self.path.exists() and not self.path.is_file()):
            raise ValueError("invalid replay store path")
        encoded=(canonical(data)+"\n").encode("utf-8")
        fd,name=tempfile.mkstemp(dir=self.data_dir,prefix=".replay-")
        try:
            os.fchmod(fd,0o600)
            handle=os.fdopen(fd,"wb");fd=None
            with handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name,self.path)
        finally:
            if fd is not None:
                try:os.close(fd)
                except OSError:pass
            Path(name).unlink(missing_ok=True)

    def prune_on_start(self,now):
        with self._locked():
            if not self.path.exists():
                self._save_locked(dict(format=REPLAY_FORMAT,entries={}))
                return 0
            data=self._load_locked()
            entries=data["entries"]
            removed=0
            for key,value in list(entries.items()):
                if value["expires_at"]<=now:
                    del entries[key];removed+=1
            while len(entries)>self.max_entries:
                oldest=min(entries,key=lambda key:entries[key]["expires_at"])
                del entries[oldest];removed+=1
            if removed:
                self._save_locked(data)
            return removed

    def use_nonce(self,key_id,nonce,timestamp,now):
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
            raise ValueError("invalid replay key id")
        if type(nonce) is not str or not NONCE_RE.fullmatch(nonce):
            raise ValueError("invalid replay nonce")
        token=key_id+":"+nonce
        with self._locked():
            data=self._load_locked()
            entries=data["entries"]
            changed=False
            for key,value in list(entries.items()):
                if value["expires_at"]<=now:
                    del entries[key];changed=True
            if token in entries:
                if changed:
                    self._save_locked(data)
                return False
            while len(entries)>=self.max_entries:
                oldest=min(entries,key=lambda key:entries[key]["expires_at"])
                del entries[oldest]
            expires_at=max(int(now),int(timestamp))+self.window+1
            entries[token]=dict(key_id=key_id,nonce=nonce,timestamp=int(timestamp),
                                expires_at=int(expires_at))
            self._save_locked(data)
            return True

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
            is_tls=bool(share.tls_active)
            pin_header=self.headers.get(HEADER_TLS_PIN)
            if not is_tls:
                audit_tls_pin="not_applicable"
            elif pin_header is None:
                audit_tls_pin="unreported"
            elif pin_header in PIN_RESULTS:
                audit_tls_pin=pin_header
            else:
                audit_tls_pin="invalid"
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
                signing_tls_pin=None
                if is_tls:
                    if pin_header is None:
                        raise _Refused(401,"tls_pin_required")
                    if pin_header=="mismatch":
                        raise _Refused(401,"tls_pin_mismatch")
                    if pin_header!="matched":
                        raise _Refused(400,"malformed_tls_pin")
                    signing_tls_pin=pin_header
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
                payload=request_signature_payload(method,path,key_id,nonce,timestamp,body,tls_pin=signing_tls_pin)
                try:
                    valid=ed25519.verify(public,payload,bytes.fromhex(signature))
                except (ValueError,TypeError):
                    valid=False
                if not valid:
                    raise _Refused(401,"invalid_signature")
                if not share.use_nonce(key_id,nonce,timestamp,now):
                    raise _Refused(409,"replayed_nonce")
                if event=="publish":
                    bundle_sha=sha256_hex(body)
                    share.store_bundle(key_id,body)
                    share.audit(event="publish",decision="accepted",key_id=key_id,
                                reason="accepted_publish",target_key_id=key_id,nonce=nonce,
                                tls=is_tls,tls_pin=audit_tls_pin)
                    self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="accepted",
                                        route="publish",key_id=key_id,
                                        bundle_sha256=bundle_sha,bundle_size=len(body)))
                else:
                    bundle=share.load_bundle(target_key_id)
                    share.audit(event="fetch",decision="accepted",key_id=key_id,
                                reason="accepted_fetch",target_key_id=target_key_id,nonce=nonce,
                                tls=is_tls,tls_pin=audit_tls_pin)
                    self._raw(200,bundle,{HEADER_KEY_ID:target_key_id,
                                          BUNDLE_SHA_HEADER:sha256_hex(bundle)})
            except _Refused as exc:
                try:
                    share.audit(event=event,decision="refused",key_id=audit_key_id,
                                reason=exc.reason,target_key_id=target_key_id,
                                nonce=nonce_header if isinstance(nonce_header,str) and len(nonce_header)<=128 else None,
                                tls=is_tls,tls_pin=audit_tls_pin)
                except OSError:
                    pass
                self._json(exc.status,dict(format=RESPONSE_FORMAT,ok=False,status="refused",
                                           reason=exc.reason,key_id=audit_key_id,
                                           target_key_id=target_key_id))
            except Exception:
                try:
                    share.audit(event=event,decision="refused",key_id=audit_key_id,
                                reason="server_error",target_key_id=target_key_id,
                                tls=is_tls,tls_pin=audit_tls_pin)
                except OSError:
                    pass
                self._json(500,dict(format=RESPONSE_FORMAT,ok=False,status="refused",
                                    reason="server_error",key_id=audit_key_id,
                                    target_key_id=target_key_id))
    return Handler

class ShareServer:
    def __init__(self,host=DEFAULT_HOST,port=DEFAULT_PORT,allowed_public_keys=None,data_dir=None,
                 timestamp_window=DEFAULT_TIMESTAMP_WINDOW,allow_non_loopback=False,now=None,
                 tls_cert=None,tls_key=None):
        requested_host=validate_bind_host(host,allow_non_loopback)
        if type(port) is not int or port<0 or port>65535:
            raise ValueError("invalid port")
        if type(timestamp_window) is not int or not 1<=timestamp_window<=MAX_TIMESTAMP_WINDOW:
            raise ValueError("invalid timestamp window")
        if (tls_cert is None)!=(tls_key is None):
            raise ValueError("TLS requires both certificate and key")
        tls_active=tls_cert is not None
        if not is_loopback_host(requested_host) and not tls_active:
            raise ValueError("non-loopback bind requires TLS certificate and key")
        tls_context=None;tls_fingerprint=None;tls_cert_path=None;tls_key_path=None
        if tls_active:
            tls_context,tls_fingerprint,tls_cert_path,tls_key_path=load_server_tls(tls_cert,tls_key)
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
        self.replay_path=self.data_dir/REPLAY_NAME
        self.replay_lock_path=self.data_dir/REPLAY_LOCK_NAME
        self.replay=ReplayStore(self.data_dir,self.timestamp_window,self._now_fn)
        self._audit_lock=threading.Lock()
        self.tls_active=tls_active
        self.tls_cert=tls_cert_path
        self.tls_key=tls_key_path
        self.tls_fingerprint=tls_fingerprint
        self._tls_context=tls_context
        base=_ShareHTTPServer
        if _is_ipv6(requested_host):
            class IPv6ShareHTTPServer(_ShareHTTPServer):
                address_family=socket.AF_INET6
            base=IPv6ShareHTTPServer
        try:
            self.httpd=base((requested_host,port),_handler_class())
        except OSError as exc:
            raise ValueError("cannot bind evidence share server: "+str(exc)) from exc
        if tls_active:
            try:
                self.httpd.socket=tls_context.wrap_socket(self.httpd.socket,server_side=True)
            except Exception as exc:
                try:self.httpd.server_close()
                except OSError:pass
                raise ValueError("cannot enable TLS on evidence share server: "+str(exc)) from exc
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
        scheme="https" if self.tls_active else "http"
        return scheme+"://"+host+":"+str(self.port)

    def now(self):
        return self._now_fn()

    def _audit(self,event,decision,key_id,reason,target_key_id=None,nonce=None,tls=None,tls_pin=None):
        tls_value=self.tls_active if tls is None else bool(tls)
        if tls_pin is None:
            tls_pin="not_applicable" if not tls_value else "unreported"
        entry=dict(format=AUDIT_FORMAT,time=int(self.now()),event=event,decision=decision,
                   key_id=key_id,reason=reason,tls=tls_value,tls_pin=tls_pin)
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

    def audit(self,event,decision,key_id,reason,target_key_id=None,nonce=None,tls=None,tls_pin=None):
        return self._audit(event,decision,key_id,reason,target_key_id=target_key_id,
                           nonce=nonce,tls=tls,tls_pin=tls_pin)

    def use_nonce(self,key_id,nonce,timestamp,now):
        return self.replay.use_nonce(key_id,nonce,timestamp,now)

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
                allowed_key_ids=list(server.allowed_key_ids),loopback=server.loopback,
                tls=server.tls_active,server_public_key_sha256=server.tls_fingerprint,
                replay_path=str(server.replay_path.resolve()))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    serve=sub.add_parser("serve",help="Start the signed evidence-sharing endpoint; loopback is plain by default")
    serve.add_argument("--host",default=DEFAULT_HOST,
                       help="Bind host; default loopback 127.0.0.1. Non-loopback also requires TLS and --allow-non-loopback.")
    serve.add_argument("--port",type=int,default=DEFAULT_PORT,help="Bind port; default 8765")
    serve.add_argument("--allowed-public-key",action="append",required=True,metavar="PATH",
                       help="Ed25519 public key file for an allowed client; repeat for more keys")
    serve.add_argument("--data-dir",type=Path,required=True,
                       help="Directory for bundles, audit.jsonl, replay.json and replay.lock")
    serve.add_argument("--timestamp-window",type=int,default=DEFAULT_TIMESTAMP_WINDOW,
                       help="Allowed timestamp difference in seconds; default 60")
    serve.add_argument("--tls-cert",type=Path,metavar="PATH",help="TLS server certificate file")
    serve.add_argument("--tls-key",type=Path,metavar="PATH",help="TLS server private key file, mode 0600")
    serve.add_argument("--allow-non-loopback",action="store_true",
                       help="Explicitly allow binding a non-loopback host set with --host; also requires TLS")
    client=sub.add_parser("client",aliases=["exchange"],
                          help="Publish the local evidence bundle, fetch a peer bundle by key id, and verify its chain")
    client.add_argument("--state",type=Path,required=True,help="Local evidence state directory")
    client.add_argument("--key","--review-key",dest="key",required=True,help="Local Ed25519 private key file")
    client.add_argument("--peer-url",required=True,help="Peer endpoint base URL, for example http://127.0.0.1:8765 or https://host:8765")
    client.add_argument("--peer-key-id",required=True,help="Peer public key id (SHA-256 hex of the peer public key)")
    client.add_argument("--peer-public-key",required=True,help="Peer Ed25519 public key file")
    client.add_argument("--pin-file",type=Path,metavar="PATH",
                        help="JSON config file with server_public_key_sha256; required for https")
    client.add_argument("--timeout",type=float,default=10.0,help="HTTP timeout in seconds; default 10")
    client.add_argument("--retry-attempts",type=int,default=DEFAULT_RETRY_ATTEMPTS,
                        help="Fetch attempts while the peer bundle is absent; default 4")
    client.add_argument("--retry-delay",type=float,default=DEFAULT_RETRY_DELAY,
                        help="Seconds between fetch retries; default 0.5")
    client.add_argument("--retry-timeout",type=float,default=DEFAULT_RETRY_TIMEOUT,
                        help="Total seconds allowed for fetch retries; default 5")
    args=parser.parse_args(argv)
    if args.cmd=="serve":
        try:
            server=ShareServer(host=args.host,port=args.port,
                               allowed_public_keys=args.allowed_public_key,
                               data_dir=args.data_dir,timestamp_window=args.timestamp_window,
                               allow_non_loopback=args.allow_non_loopback,
                               tls_cert=args.tls_cert,tls_key=args.tls_key)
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
                                  args.peer_public_key,timeout=args.timeout,pin_file=args.pin_file,
                                  retry_attempts=args.retry_attempts,retry_delay=args.retry_delay,
                                  retry_timeout=args.retry_timeout)
    except (OSError,ValueError) as exc:
        payload=dict(format=CLIENT_FORMAT,ok=False,status="refused",reason=str(exc),
                     status_code=getattr(exc,"status",None))
        print("EVIDENCE_SHARE "+canonical(payload),flush=True)
        return 2
    print("EVIDENCE_SHARE "+canonical(result),flush=True)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
