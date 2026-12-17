#!/usr/bin/env python3
"""Ed25519-authenticated evidence-sharing endpoint and client.

The server is off unless the serve subcommand is started. It binds to loopback
by default in plain HTTP mode. Non-loopback binding requires TLS and the
explicit --allow-non-loopback flag. TLS clients pin the SHA-256 fingerprint of
the server certificate public key in a config file. Publish verifies the full
evidence chain with the publisher's allowed public key before storing it. The
server keeps versioned history per publisher key id, serves the newest or an
explicit version, lists stored versions, and lets the owning key id delete its
history. It keeps nonces and timestamps in a locked persistent replay file and
writes an audit log with TLS and pinning results. Every request must carry an
Ed25519 signature from an allowed public key, a fresh nonce, and a timestamp
inside the configured window. No outbound internet access is performed here.
"""
import argparse,base64,binascii,contextlib,copy,fcntl,hashlib,http.client,io,ipaddress,json,math,os,re,secrets,shutil,socket,ssl
import tempfile,threading,time,zipfile,zlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl,urlsplit,urlencode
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
HISTORY_FORMAT="seth-evidence-share-history-v1"
CURSOR_FORMAT="seth-evidence-share-cursor-v1"
PRUNE_FORMAT="seth-evidence-share-prune-v1"
MIGRATION_FORMAT="seth-evidence-share-migration-v1"
PRUNE_REQUEST_FORMAT="seth-evidence-share-prune-request-v1"
MIGRATE_REQUEST_FORMAT="seth-evidence-share-migrate-request-v1"
NODE_FORMAT="seth-node-v1"
NODE_CONFIG_FORMAT="seth-node-config-v1"
NODE_JOIN_FORMAT="seth-node-join-v1"
NODE_SETUP_FORMAT="seth-node-setup-v1"
NODE_PULL_FORMAT="seth-node-pull-v1"
NODE_PUSH_FORMAT="seth-node-push-v1"
NODE_EVENT_FORMAT="seth-node-event-v1"
NODE_REFUSED_FORMAT="seth-node-refused-v1"
NODE_REVOKE_FORMAT="seth-node-revoke-v1"
NODE_ROTATE_FORMAT="seth-node-rotate-v1"
NODE_KNOWN_KEYS_FORMAT="seth-node-known-keys-v1"
NODE_REVOCATIONS_FORMAT="seth-node-revocations-v1"
NODE_REVOCATION_RECORD_TYPE="revocation"
NODE_ROTATION_RECORD_TYPE="rotation"
NODE_NAME="node.json"
NODE_CONFIG_NAME="config.json"
NODE_JOIN_NAME="join.json"
NODE_KEY_NAME="node.key"
NODE_PUBLIC_NAME="node.pub"
NODE_POLICY_NAME=".naroth-signing-policy.json"
NODE_EVENTS_NAME="node-events.jsonl"
NODE_KNOWN_KEYS_NAME="known-keys.json"
NODE_REVOCATIONS_NAME="revocations.json"
NODE_ID_RE=re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
NODE_CHAIN_RE=re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
DEFAULT_PAGE_SIZE=100
MAX_PAGE_SIZE=1000
AUDIT_NAME="audit.jsonl"
BUNDLE_DIR="bundles"
INDEX_NAME="index.json"
STORE_LOCK_NAME="store.lock"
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
HEADER_VERSION="X-Naroth-Version"
HEADER_ALGORITHM="X-Naroth-Signature-Algorithm"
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
    def __init__(self,status,reason,detail=None):
        super().__init__(reason)
        self.status=status
        self.reason=reason
        self.detail=detail

class NodeError(ValueError):
    """A refused node setup, pull, or push with a clear code and detail."""
    def __init__(self,reason,detail=None,evidence=None):
        self.reason=reason
        self.detail=detail if detail is not None else reason
        self.evidence=evidence
        super().__init__(reason+(": "+self.detail if self.detail and self.detail!=reason else ""))

def _decode_json_object(body,reason,limit=65536):
    if type(body) is not bytes or not body:
        raise _Refused(400,reason,detail="request body must be a JSON object")
    if len(body)>limit:
        raise _Refused(413,"request_too_large",detail="request body exceeds limit")
    try:data=json.loads(body.decode("utf-8"))
    except (ValueError,UnicodeDecodeError) as exc:
        raise _Refused(400,reason,detail="malformed JSON request body") from exc
    if type(data) is not dict:
        raise _Refused(400,reason,detail="request body must be a JSON object")
    return data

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

def _bundle_reference_tokens(data):
    """Collect long string values from JSON files in a ZIP bundle for reference checks."""
    tokens=set()
    if not isinstance(data,(bytes,bytearray)) or not data:return tokens
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                if info.file_size>1024*1024:continue
                try:raw=archive.read(info)
                except (OSError,ValueError,zipfile.BadZipFile,RuntimeError):continue
                if len(raw)>1024*1024:continue
                try:obj=json.loads(raw.decode("utf-8"))
                except (ValueError,UnicodeDecodeError):continue
                stack=[obj]
                while stack:
                    item=stack.pop()
                    if isinstance(item,dict):
                        for key,value in item.items():
                            if isinstance(value,str) and len(value)>=32:tokens.add(value)
                            elif isinstance(value,(dict,list)):stack.append(value)
                    elif isinstance(item,list):
                        for value in item:
                            if isinstance(value,str) and len(value)>=32:tokens.add(value)
                            elif isinstance(value,(dict,list)):stack.append(value)
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError):
        pass
    return tokens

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
    if method not in ("GET","POST","DELETE"):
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

def _bundle_path(target_key_id,version=None):
    if type(target_key_id) is not str or not KEY_ID_RE.fullmatch(target_key_id):
        raise ValueError("invalid target key id")
    if version is None:
        return "/bundle/"+target_key_id
    if type(version) is not int or version<1:
        raise ValueError("invalid bundle version")
    return "/bundle/"+target_key_id+"?version="+str(version)

def fetch_bundle_record(base_url,key_or_material,target_key_id,nonce=None,timestamp=None,
                        timeout=10.0,pin_file=None,version=None):
    path=_bundle_path(target_key_id,version)
    scheme,_,_=_base_url_parts(base_url)
    tls_pin="matched" if scheme=="https" else None
    headers=signed_request_headers(key_or_material,"GET",path,b"",nonce,timestamp,tls_pin=tls_pin)
    status,response_headers,data=_http_request(base_url,"GET",path,headers,b"",timeout,pin_file=pin_file)
    if status!=200:
        _refused_response(status,data)
    if len(data)>MAX_BUNDLE_BYTES:
        raise ShareClientError("bundle too large",status=status)
    raw_version=response_headers.get(HEADER_VERSION.lower(),"")
    if not re.fullmatch(r"[1-9][0-9]*",raw_version):
        raise ShareClientError("malformed server response",status=status)
    listed_version=int(raw_version)
    digest=response_headers.get(BUNDLE_SHA_HEADER.lower()) or sha256_hex(data)
    algorithm=response_headers.get(HEADER_ALGORITHM.lower())
    return dict(bundle=data,version=listed_version,bundle_sha256=digest,
                signature_algorithm=algorithm,key_id=target_key_id)

def fetch_bundle(base_url,key_or_material,target_key_id,nonce=None,timestamp=None,
                 timeout=10.0,pin_file=None,version=None):
    return fetch_bundle_record(base_url,key_or_material,target_key_id,nonce,timestamp,
                               timeout,pin_file,version)["bundle"]

def list_bundles(base_url,key_or_material,nonce=None,timestamp=None,timeout=10.0,pin_file=None,
                 page_size=None,cursor=None,key_id=None):
    params=[]
    if key_id is not None:
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
            raise ValueError("invalid key id")
        params.append(("key_id",key_id))
    if page_size is not None:
        if (type(page_size) is not int or isinstance(page_size,bool)
            or not 1<=page_size<=MAX_PAGE_SIZE):
            raise ValueError("invalid page size")
        params.append(("page_size",str(page_size)))
    if cursor is not None:
        if type(cursor) is not str or not cursor:
            raise ValueError("invalid cursor")
        params.append(("cursor",cursor))
    path="/list"+("?"+urlencode(params) if params else "")
    scheme,_,_=_base_url_parts(base_url)
    tls_pin="matched" if scheme=="https" else None
    headers=signed_request_headers(key_or_material,"GET",path,b"",nonce,timestamp,tls_pin=tls_pin)
    status,response_headers,data=_http_request(base_url,"GET",path,headers,b"",timeout,pin_file=pin_file)
    if status!=200:
        _refused_response(status,data)
    try:payload=json.loads(data)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ShareClientError("malformed server response",status=status) from exc
    if (type(payload) is not dict or payload.get("ok") is not True
        or type(payload.get("entries")) is not list):
        raise ShareClientError("list refused",status=status,response=payload if isinstance(payload,dict) else None)
    return payload

def delete_bundle(base_url,key_or_material,target_key_id,nonce=None,timestamp=None,
                  timeout=10.0,pin_file=None,version=None):
    if version is not None:
        if type(version) is not int or isinstance(version,bool) or version<1:
            raise ValueError("invalid bundle version")
        path=_bundle_path(target_key_id,version)
    else:
        if type(target_key_id) is not str or not KEY_ID_RE.fullmatch(target_key_id):
            raise ValueError("invalid target key id")
        path="/bundle/"+target_key_id
    scheme,_,_=_base_url_parts(base_url)
    tls_pin="matched" if scheme=="https" else None
    headers=signed_request_headers(key_or_material,"DELETE",path,b"",nonce,timestamp,tls_pin=tls_pin)
    status,response_headers,data=_http_request(base_url,"DELETE",path,headers,b"",timeout,pin_file=pin_file)
    if status!=200:
        _refused_response(status,data)
    try:payload=json.loads(data)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ShareClientError("malformed server response",status=status) from exc
    if type(payload) is not dict or payload.get("ok") is not True:
        raise ShareClientError("delete refused",status=status,response=payload if isinstance(payload,dict) else None)
    return payload

def delete_bundle_version(base_url,key_or_material,target_key_id,version,nonce=None,timestamp=None,
                         timeout=10.0,pin_file=None):
    if type(version) is not int or isinstance(version,bool) or version<1:
        raise ValueError("invalid bundle version")
    return delete_bundle(base_url,key_or_material,target_key_id,nonce=nonce,timestamp=timestamp,
                         timeout=timeout,pin_file=pin_file,version=version)

def _post_json_request(base_url,key_or_material,path,payload,nonce=None,timestamp=None,
                       timeout=10.0,pin_file=None):
    if type(path) is not str or not path.startswith("/") or "?" in path:
        raise ValueError("invalid request path")
    body=canonical(payload).encode("utf-8")
    scheme,_,_=_base_url_parts(base_url)
    tls_pin="matched" if scheme=="https" else None
    headers=signed_request_headers(key_or_material,"POST",path,body,nonce,timestamp,tls_pin=tls_pin)
    headers["Content-Type"]="application/json"
    status,response_headers,data=_http_request(base_url,"POST",path,headers,body,timeout,pin_file=pin_file)
    if status!=200:
        _refused_response(status,data)
    try:response=json.loads(data)
    except (ValueError,UnicodeDecodeError) as exc:
        raise ShareClientError("malformed server response",status=status) from exc
    if type(response) is not dict or response.get("ok") is not True:
        raise ShareClientError("request refused",status=status,response=response if isinstance(response,dict) else None)
    return response

def prune_bundles(base_url,key_or_material,key_id=None,keep=None,older_than=None,referenced=None,
                  now=None,nonce=None,timestamp=None,timeout=10.0,pin_file=None,
                  max_versions=None,max_age_seconds=None,protected_versions=None):
    if keep is None and max_versions is not None:keep=max_versions
    if older_than is None and max_age_seconds is not None:older_than=max_age_seconds
    if referenced is None and protected_versions is not None:referenced=protected_versions
    fields={"format":PRUNE_REQUEST_FORMAT}
    for name,value in (("key_id",key_id),("keep",keep),("older_than",older_than),
                       ("referenced",referenced),("now",now)):
        if value is not None:fields[name]=value
    payload=_post_json_request(base_url,key_or_material,"/prune",fields,nonce=nonce,
                               timestamp=timestamp,timeout=timeout,pin_file=pin_file)
    if payload.get("status")!="pruned":
        raise ShareClientError("prune refused",status=200,response=payload)
    return payload

def migrate_bundles(base_url,key_or_material,nonce=None,timestamp=None,timeout=10.0,pin_file=None):
    payload=_post_json_request(base_url,key_or_material,"/migrate",
                               {"format":MIGRATE_REQUEST_FORMAT},nonce=nonce,
                               timestamp=timestamp,timeout=timeout,pin_file=pin_file)
    if payload.get("status")!="migrated":
        raise ShareClientError("migration refused",status=200,response=payload)
    return payload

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

def _verify_bundle_chain(bundle_bytes,key_id,public_key_path,subject):
    if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
        raise ValueError("invalid "+subject+" key id")
    material=load_public_material(public_key_path)
    if material["key_id"]!=key_id:
        raise ValueError(subject+" public key does not match "+subject+" key id")
    if type(bundle_bytes) is bytearray:
        bundle_bytes=bytes(bundle_bytes)
    if type(bundle_bytes) is not bytes or not bundle_bytes:
        raise ValueError(subject+" bundle empty")
    if len(bundle_bytes)>MAX_BUNDLE_BYTES:
        raise ValueError(subject+" bundle too large")
    with tempfile.TemporaryDirectory(prefix=".naroth-share-verify-") as tmp:
        archive=Path(tmp)/"bundle.zip"
        archive.write_bytes(bundle_bytes)
        target=Path(tmp)/"state"
        try:
            imported=p.import_archive(archive,target,public_key_path=public_key_path,require_signed=True)
        except ValueError as exc:
            raise ValueError(subject+" chain verification failed: "+str(exc)) from exc
        if not imported.get("ok"):
            raise ValueError(subject+" chain verification failed: "+str(imported.get("error") or imported.get("reason")))
        head=imported.get("head_record_id")
        if type(head) is not str or not e.SESSION_RE.fullmatch(head):
            raise ValueError(subject+" chain head invalid")
        verified=e.verify_bundle(target/e.DIRNAME/(head+".json"),
                                 public_key_path=public_key_path,require_signed=True)
        if not verified.get("valid"):
            raise ValueError(subject+" chain verification failed: "+str(verified.get("error")))
        if (verified.get("signature_status")!="valid" or verified.get("chain_status")!="valid"
            or verified.get("signature_algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519
            or verified.get("key_id")!=key_id):
            raise ValueError(subject+" chain is not signed by the "+subject+" key id")
        return dict(imported=imported,verified=verified)

def verify_peer_bundle(bundle_bytes,peer_key_id,peer_public_key):
    return _verify_bundle_chain(bundle_bytes,peer_key_id,peer_public_key,"peer")

def verify_bundle_for_key(bundle_bytes,key_id,public_bytes):
    if type(public_bytes) is bytearray:
        public_bytes=bytes(public_bytes)
    if type(public_bytes) is not bytes or len(public_bytes)!=32:
        raise ValueError("publisher public key invalid")
    with tempfile.TemporaryDirectory(prefix=".naroth-share-publisher-") as tmp:
        key_path=Path(tmp)/"publisher.pub"
        try:
            key_path.write_bytes(ed25519.encode_public(public_bytes))
            key_path.chmod(0o600)
        except OSError as exc:
            raise ValueError("publisher public key material cannot be prepared") from exc
        return _verify_bundle_chain(bundle_bytes,key_id,key_path,"publisher")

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
    peer_record=None
    while attempts<retry_attempts:
        if attempts>0 and time.monotonic()>=deadline:
            break
        attempts+=1
        try:
            peer_record=fetch_bundle_record(peer_url,key_path,peer_key_id,timeout=timeout,pin_file=pin_file)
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
    peer_bytes=peer_record["bundle"]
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
                peer_version=peer_record["version"],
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

def _write_node_file(path,data,mode=0o600):
    path=Path(path)
    if type(data) is str:
        data=data.encode("utf-8")
    if type(data) is not bytes:
        raise ValueError("node file data must be bytes")
    if path.is_symlink():
        raise ValueError("node file path is a symlink")
    if path.exists() and not path.is_file():
        raise ValueError("node file path is not a regular file")
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".naroth-node-")
    try:
        os.fchmod(fd,mode)
        with os.fdopen(fd,"wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name,path)
        os.chmod(path,mode)
    finally:
        Path(name).unlink(missing_ok=True)

def _read_node_json(path,limit=65536):
    path=Path(path)
    if path.is_symlink() or not path.is_file():
        raise NodeError("invalid_node_state","missing node state file: "+path.name)
    try:
        raw=path.read_bytes()
    except OSError as exc:
        raise NodeError("invalid_node_state","node state file unreadable: "+path.name) from exc
    if len(raw)>limit:
        raise NodeError("invalid_node_state","node state file too large: "+path.name)
    try:
        data=json.loads(raw.decode("utf-8"))
    except (ValueError,UnicodeDecodeError) as exc:
        raise NodeError("invalid_node_state","malformed node state file: "+path.name) from exc
    if type(data) is not dict:
        raise NodeError("invalid_node_state","malformed node state file: "+path.name)
    return data

def _validate_known_keys_data(data):
    if (type(data) is not dict or data.get("format")!=NODE_KNOWN_KEYS_FORMAT
        or type(data.get("keys")) is not dict):
        raise NodeError("invalid_node_state","malformed node known keys file")
    keys={}
    for key_id,entry in data["keys"].items():
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id) or type(entry) is not dict:
            raise NodeError("invalid_node_state","malformed node known key entry")
        public_key=entry.get("public_key");node_id=entry.get("node_id")
        record_id=entry.get("record_id");chain_index=entry.get("chain_index")
        time_value=entry.get("time");source=entry.get("source")
        first_seen=entry.get("first_seen",time_value)
        if type(public_key) is not str or not KEY_ID_RE.fullmatch(public_key):
            raise NodeError("invalid_node_state","malformed node known public key")
        try:public_bytes=bytes.fromhex(public_key)
        except ValueError as exc:
            raise NodeError("invalid_node_state","malformed node known public key") from exc
        if len(public_bytes)!=32 or sha256_hex(public_bytes)!=key_id:
            raise NodeError("invalid_node_state","node known public key does not match key id")
        if (type(node_id) is not str or not NODE_ID_RE.fullmatch(node_id)
            or type(record_id) is not str or not e.SESSION_RE.fullmatch(record_id)
            or type(chain_index) is not int or chain_index<0
            or type(time_value) is not int or time_value<0
            or type(first_seen) is not int or first_seen<0
            or type(source) is not str or not 0<len(source)<=64
            or ("key_id" in entry and entry.get("key_id")!=key_id)):
            raise NodeError("invalid_node_state","malformed node known key entry")
        normalized=dict(key_id=key_id,public_key=public_key,node_id=node_id,
                        record_id=record_id,chain_index=chain_index,source=source,
                        time=time_value,first_seen=first_seen)
        rotated_to=entry.get("rotated_to")
        if rotated_to is not None:
            rotated_index=entry.get("rotated_at_chain_index");rotated_at=entry.get("rotated_at")
            if (type(rotated_to) is not str or not KEY_ID_RE.fullmatch(rotated_to)
                or rotated_to==key_id or type(rotated_index) is not int or rotated_index<0
                or type(rotated_at) is not int or rotated_at<0):
                raise NodeError("invalid_node_state","malformed known key rotation entry")
            normalized["rotated_to"]=rotated_to
            normalized["rotated_at_chain_index"]=rotated_index
            normalized["rotated_at"]=rotated_at
        predecessor=entry.get("predecessor_key_id")
        if predecessor is not None:
            valid_from=entry.get("valid_from_chain_index",chain_index)
            if (type(predecessor) is not str or not KEY_ID_RE.fullmatch(predecessor)
                or predecessor==key_id or type(valid_from) is not int or valid_from<0):
                raise NodeError("invalid_node_state","malformed known key predecessor entry")
            normalized["predecessor_key_id"]=predecessor
            normalized["valid_from_chain_index"]=valid_from
        keys[key_id]=normalized
    return keys

def read_node_known_keys(state):
    state=Path(state)
    if state.is_symlink() or not state.is_dir():
        raise NodeError("node_state_missing","node state directory missing or invalid: "+str(state))
    path=state/NODE_KNOWN_KEYS_NAME
    if path.is_symlink() or not path.is_file():
        raise NodeError("invalid_node_state","node known keys file missing or invalid")
    if (path.stat().st_mode & 0o777) & 0o077:
        raise NodeError("invalid_node_state","node known keys file permissions too wide")
    return _validate_known_keys_data(_read_node_json(path,limit=1024*1024))

def _validate_revocations_data(data):
    if (type(data) is not dict or data.get("format")!=NODE_REVOCATIONS_FORMAT
        or type(data.get("revocations")) is not dict):
        raise NodeError("invalid_node_state","malformed node revocation store")
    revocations={}
    for key_id,entry in data["revocations"].items():
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id) or type(entry) is not dict:
            raise NodeError("invalid_node_state","malformed node revocation entry")
        record_id=entry.get("record_id");bundle_sha=entry.get("bundle_sha256")
        signed_by=entry.get("signed_by_node_id");revoked_at=entry.get("revoked_at")
        reason=entry.get("reason");chain_index=entry.get("chain_index")
        if (entry.get("revoked_key_id")!=key_id
            or type(record_id) is not str or not e.SESSION_RE.fullmatch(record_id)
            or type(bundle_sha) is not str or not KEY_ID_RE.fullmatch(bundle_sha)
            or type(signed_by) is not str or not NODE_ID_RE.fullmatch(signed_by)
            or type(revoked_at) is not int or revoked_at<0
            or type(reason) is not str or not reason.strip() or len(reason)>1000
            or type(chain_index) is not int or chain_index<0):
            raise NodeError("invalid_node_state","malformed node revocation entry")
        revocations[key_id]=dict(revoked_key_id=key_id,record_id=record_id,
                                 bundle_sha256=bundle_sha,chain_index=chain_index,
                                 signed_by_node_id=signed_by,revoked_at=revoked_at,reason=reason)
    return revocations

def read_node_revocations(state):
    state=Path(state)
    if state.is_symlink() or not state.is_dir():
        raise NodeError("node_state_missing","node state directory missing or invalid: "+str(state))
    path=state/NODE_REVOCATIONS_NAME
    if path.is_symlink() or not path.is_file():
        raise NodeError("invalid_node_state","node revocation store missing or invalid")
    if (path.stat().st_mode & 0o777) & 0o077:
        raise NodeError("invalid_node_state","node revocation store permissions too wide")
    return _validate_revocations_data(_read_node_json(path,limit=1024*1024))

def _load_node_state(state):
    state=Path(state)
    if state.is_symlink() or not state.is_dir():
        raise NodeError("node_state_missing","node state directory missing or invalid: "+str(state))
    try:
        state_mode=state.stat().st_mode & 0o777
    except OSError as exc:
        raise NodeError("invalid_node_state","node state directory unreadable") from exc
    if state_mode & 0o077:
        raise NodeError("invalid_node_state","node state directory permissions must not allow group or other access")
    node=_read_node_json(state/NODE_NAME)
    config=_read_node_json(state/NODE_CONFIG_NAME)
    join=_read_node_json(state/NODE_JOIN_NAME)
    policy=_read_node_json(state/NODE_POLICY_NAME)
    known_keys=_validate_known_keys_data(_read_node_json(state/NODE_KNOWN_KEYS_NAME,limit=1024*1024))
    revocations=_validate_revocations_data(_read_node_json(state/NODE_REVOCATIONS_NAME,limit=1024*1024))
    node_id=node.get("node_id");chain_id=node.get("chain_id");key_id=node.get("key_id")
    if node.get("format")!=NODE_FORMAT:
        raise NodeError("invalid_node_state","unsupported node format")
    if type(node_id) is not str or not NODE_ID_RE.fullmatch(node_id):
        raise NodeError("invalid_node_state","malformed node id")
    if type(chain_id) is not str or not NODE_CHAIN_RE.fullmatch(chain_id):
        raise NodeError("invalid_node_state","malformed chain id")
    if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
        raise NodeError("invalid_node_state","malformed node key id")
    if node.get("key_algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519:
        raise NodeError("invalid_node_state","node key algorithm must be ed25519")
    if node.get("private_key")!=NODE_KEY_NAME or node.get("public_key")!=NODE_PUBLIC_NAME:
        raise NodeError("invalid_node_state","node key file names invalid")
    if node.get("signing_policy")!="strict":
        raise NodeError("invalid_node_state","node signing policy must be strict")
    if (config.get("format")!=NODE_CONFIG_FORMAT or config.get("node_id")!=node_id
        or config.get("chain_id")!=chain_id or config.get("signing_policy")!="strict"
        or config.get("require_signed") is not True or config.get("require_peer_signature") is not True
        or config.get("key_algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519
        or config.get("key_mode")!="0600"):
        raise NodeError("invalid_node_state","node config is not strict")
    if (join.get("format")!=NODE_JOIN_FORMAT or join.get("node_id")!=node_id
        or join.get("key_id")!=key_id or join.get("chain_id")!=chain_id
        or join.get("existing_chain")!=chain_id or join.get("continues_chain")!=chain_id
        or join.get("joins_existing_chain") is not True):
        raise NodeError("invalid_node_state","join record does not name the continued chain")
    if policy.get("require_signed") is not True:
        raise NodeError("invalid_node_state","signing policy is not strict")
    if "format" in policy and policy.get("format")!=patch.POLICY_FORMAT:
        raise NodeError("invalid_node_state","unsupported signing policy format")
    private_path=state/NODE_KEY_NAME;public_path=state/NODE_PUBLIC_NAME
    for label,path in (("node",state/NODE_NAME),("config",state/NODE_CONFIG_NAME),
                       ("join",state/NODE_JOIN_NAME),("signing policy",state/NODE_POLICY_NAME),
                       ("node event log",state/NODE_EVENTS_NAME),
                       ("node known keys",state/NODE_KNOWN_KEYS_NAME),
                       ("node revocations",state/NODE_REVOCATIONS_NAME),("node public key",public_path)):
        if path.is_symlink() or not path.is_file():
            raise NodeError("invalid_node_state","node "+label+" file missing or invalid")
        if (path.stat().st_mode & 0o777) & 0o077:
            raise NodeError("invalid_node_state","node "+label+" file permissions too wide")
    if private_path.is_symlink() or not private_path.is_file():
        raise NodeError("invalid_node_state","node private key file missing or invalid")
    if (private_path.stat().st_mode & 0o777)!=0o600:
        raise NodeError("invalid_node_key_mode","node private key must have mode 0600")
    evidence_dir=state/e.DIRNAME
    if evidence_dir.is_symlink() or not evidence_dir.is_dir():
        raise NodeError("invalid_node_state","node evidence directory missing or invalid")
    if (evidence_dir.stat().st_mode & 0o777) & 0o077:
        raise NodeError("invalid_node_state","node evidence directory permissions too wide")
    try:
        signing_material=load_signing_material(private_path)
        public_material=load_public_material(public_path)
    except ValueError as exc:
        raise NodeError("invalid_node_state",str(exc)) from exc
    if public_material.get("key_id")!=key_id or sha256_hex(public_material["public"])!=key_id:
        raise NodeError("invalid_node_state","node public key does not match node key id")
    if (signing_material.get("algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519
        or signing_material.get("key_id")!=key_id
        or signing_material.get("public")!=public_material["public"]):
        raise NodeError("invalid_node_state","node key pair does not match")
    return dict(state=state,node_id=node_id,chain_id=chain_id,key_id=key_id,
                private_key=private_path,public_key=public_path,
                public_material=public_material,signing_material=signing_material,
                evidence_dir=evidence_dir,node=node,config=config,join=join,policy=policy,
                known_keys=known_keys,revocations=revocations)

def _record_node_event(state,event,decision,code,node=None,peer_url=None,peer_key_id=None,
                       bundle_sha256=None,chain_index=None,head_record_id=None,detail=None,
                       evidence=None,now=None,revoked_key_id=None):
    events_path=Path(state)/NODE_EVENTS_NAME
    if events_path.is_symlink() or (events_path.exists() and not events_path.is_file()):
        raise NodeError("invalid_node_state","invalid node event log path")
    entry=dict(format=NODE_EVENT_FORMAT,time=int(now if now is not None else time.time()),
               event=event,decision=decision,code=code,
               node_id=node.get("node_id") if node is not None else None,
               chain_id=node.get("chain_id") if node is not None else None)
    if peer_url is not None:entry["peer_url"]=peer_url
    if peer_key_id is not None:entry["peer_key_id"]=peer_key_id
    if bundle_sha256 is not None:entry["bundle_sha256"]=bundle_sha256
    if chain_index is not None:entry["chain_index"]=chain_index
    if head_record_id is not None:entry["head_record_id"]=head_record_id
    if revoked_key_id is not None:entry["revoked_key_id"]=revoked_key_id
    if detail is not None:entry["detail"]=str(detail)[:500]
    if evidence is not None:entry["evidence"]=evidence
    line=(canonical(entry)+"\n").encode("utf-8")
    fd=os.open(events_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
    try:
        view=memoryview(line)
        while view:
            written=os.write(fd,view)
            view=view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)
    return entry

def read_node_events(state):
    p=Path(state)
    if p.is_dir():
        p=p/NODE_EVENTS_NAME
    if not p.exists():
        return []
    if p.is_symlink() or not p.is_file():
        raise ValueError("invalid node event log")
    try:
        lines=p.read_text(encoding="utf-8").splitlines()
    except (OSError,UnicodeDecodeError) as exc:
        raise ValueError("node event log unreadable") from exc
    entries=[]
    for line in lines:
        if not line.strip():continue
        try:entry=json.loads(line)
        except ValueError as exc:raise ValueError("malformed node event log") from exc
        if type(entry) is not dict:raise ValueError("malformed node event log")
        entries.append(entry)
    return entries

def _record_known_key(node,key_id,public_key,node_id,record_id,chain_index,source="pull",now=None):
    if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
        raise NodeError("invalid_key_id","invalid known key id")
    if type(public_key) is not str or not KEY_ID_RE.fullmatch(public_key):
        raise NodeError("invalid_key_id","invalid known public key")
    try:public_bytes=bytes.fromhex(public_key)
    except ValueError as exc:
        raise NodeError("invalid_key_id","invalid known public key") from exc
    if len(public_bytes)!=32 or sha256_hex(public_bytes)!=key_id:
        raise NodeError("invalid_key_id","known public key does not match key id")
    if type(node_id) is not str or not NODE_ID_RE.fullmatch(node_id):
        raise NodeError("invalid_node_id","invalid known signing node id")
    if type(record_id) is not str or not e.SESSION_RE.fullmatch(record_id):
        raise NodeError("invalid_bundle","invalid known key source record id")
    if type(chain_index) is not int or chain_index<0:
        raise NodeError("invalid_bundle","invalid known key chain index")
    stamp=int(now if now is not None else time.time())
    known=dict(node.get("known_keys") or {})
    for existing in known.values():
        if existing.get("node_id")==node_id and (existing.get("key_id")!=key_id
                                                or existing.get("public_key")!=public_key):
            raise NodeError("conflicting_node_key",
                            "node id "+node_id+" is already known with key id "+
                            existing.get("key_id","unknown"))
        if existing.get("public_key")==public_key and existing.get("node_id")!=node_id:
            raise NodeError("conflicting_node_key",
                            "public key is already known for node id "+
                            existing.get("node_id","unknown"))
    if key_id in known:
        existing=known[key_id]
        if existing.get("public_key")!=public_key or existing.get("node_id")!=node_id:
            raise NodeError("conflicting_node_key","key id is already known with different node identity")
        return False
    known[key_id]=dict(key_id=key_id,public_key=public_key,node_id=node_id,
                       record_id=record_id,chain_index=chain_index,source=source,
                       time=stamp,first_seen=stamp)
    data=dict(format=NODE_KNOWN_KEYS_FORMAT,keys=known)
    _write_node_file(node["state"]/NODE_KNOWN_KEYS_NAME,
                     (canonical(data)+"\n").encode("utf-8"),0o600)
    node["known_keys"]=known
    return True

def _record_rotation_key(node,rotation,now=None):
    if type(rotation) is not dict:
        raise NodeError("invalid_bundle","rotation entry missing")
    node_id=rotation.get("node_id");old_key_id=rotation.get("old_key_id")
    new_key_id=rotation.get("new_key_id");new_public_key=rotation.get("new_public_key")
    record_id=rotation.get("record_id");chain_index=rotation.get("chain_index")
    rotated_at=rotation.get("rotated_at")
    if (type(node_id) is not str or not NODE_ID_RE.fullmatch(node_id)
        or type(old_key_id) is not str or not KEY_ID_RE.fullmatch(old_key_id)
        or type(new_key_id) is not str or not KEY_ID_RE.fullmatch(new_key_id)
        or type(new_public_key) is not str or not KEY_ID_RE.fullmatch(new_public_key)
        or old_key_id==new_key_id
        or type(record_id) is not str or not e.SESSION_RE.fullmatch(record_id)
        or type(chain_index) is not int or chain_index<0
        or type(rotated_at) is not int or rotated_at<0):
        raise NodeError("invalid_bundle","invalid rotation key entry")
    try:public_bytes=bytes.fromhex(new_public_key)
    except ValueError as exc:
        raise NodeError("invalid_bundle","invalid rotation public key") from exc
    if len(public_bytes)!=32 or sha256_hex(public_bytes)!=new_key_id:
        raise NodeError("conflicting_node_key","rotation public key does not match new key id")
    stamp=int(now if now is not None else time.time())
    known=dict(node.get("known_keys") or {})
    old_entry=known.get(old_key_id)
    if old_entry is None or old_entry.get("node_id")!=node_id:
        raise NodeError("conflicting_node_key",
                        "rotation old key id "+old_key_id+" is not known for node id "+node_id)
    existing=known.get(new_key_id)
    if existing is not None:
        if (existing.get("node_id")!=node_id or existing.get("public_key")!=new_public_key
            or existing.get("predecessor_key_id") not in (None,old_key_id)):
            raise NodeError("conflicting_node_key",
                            "key id "+new_key_id+" is already known with a different node identity")
    if old_entry.get("rotated_to") not in (None,new_key_id):
        raise NodeError("conflicting_node_key",
                        "node id "+node_id+" is already rotated from "+old_key_id+
                        " to "+str(old_entry.get("rotated_to")))
    for kid,entry in known.items():
        if kid in (old_key_id,new_key_id):continue
        if entry.get("public_key")==new_public_key and entry.get("node_id")!=node_id:
            raise NodeError("conflicting_node_key",
                            "rotation public key is already known for node id "+
                            str(entry.get("node_id")))
        if entry.get("node_id")==node_id and not entry.get("rotated_to") and kid!=old_key_id:
            raise NodeError("conflicting_node_key",
                            "node id "+node_id+" already has active key id "+kid)
    if existing is not None and old_entry.get("rotated_to")==new_key_id:
        node["known_keys"]=known
        return False
    updated=dict(old_entry)
    updated["rotated_to"]=new_key_id
    updated["rotated_at_chain_index"]=chain_index
    updated["rotated_at"]=rotated_at
    known[old_key_id]=updated
    if existing is None:
        known[new_key_id]=dict(key_id=new_key_id,public_key=new_public_key,node_id=node_id,
                               record_id=record_id,chain_index=chain_index,source="rotation",
                               time=stamp,first_seen=stamp,predecessor_key_id=old_key_id,
                               valid_from_chain_index=chain_index)
    data=dict(format=NODE_KNOWN_KEYS_FORMAT,keys=known)
    _write_node_file(node["state"]/NODE_KNOWN_KEYS_NAME,
                     (canonical(data)+"\n").encode("utf-8"),0o600)
    node["known_keys"]=known
    return existing is None

def _retired_key_ids(node,local_records=None):
    retired=set()
    for key_id,entry in (node.get("known_keys") or {}).items():
        if entry.get("rotated_to"):
            retired.add(key_id)
    for record in (local_records or []):
        if (record.get("record_type")==NODE_ROTATION_RECORD_TYPE
            and record.get("signing_node_id")==record.get("node_id")
            and type(record.get("old_key_id")) is str and KEY_ID_RE.fullmatch(record["old_key_id"])):
            retired.add(record["old_key_id"])
    return retired

def _store_revocation_entry(node,entry,now=None):
    key_id=entry["revoked_key_id"]
    revocations=dict(node.get("revocations") or {})
    if key_id in revocations:
        return False
    revocations[key_id]=dict(entry)
    data=dict(format=NODE_REVOCATIONS_FORMAT,revocations=revocations)
    _write_node_file(node["state"]/NODE_REVOCATIONS_NAME,
                     (canonical(data)+"\n").encode("utf-8"),0o600)
    node["revocations"]=revocations
    return True

def _revocations_in_records(records):
    result={}
    for record in records:
        if type(record) is dict and record.get("record_type")==NODE_REVOCATION_RECORD_TYPE:
            summary=dict(revoked_key_id=record["revoked_key_id"],record_id=e._record_id(record),
                         bundle_sha256=record["bundle_sha256"],chain_index=record["chain_index"],
                         signed_by_node_id=record["signed_by_node_id"],
                         revoked_at=record["revoked_at"],reason=record["reason"])
            result.setdefault(summary["revoked_key_id"],summary)
    return result

def _apply_revocations_from_records(node,records,now=None):
    applied=[]
    for entry in _revocations_in_records(records).values():
        if _store_revocation_entry(node,entry,now=now):
            applied.append(entry)
    return applied

def _node_refusal(node,event,code,detail,now=None,peer_url=None,peer_key_id=None,
                  bundle_sha256=None,chain_index=None,head_record_id=None,evidence=None,
                  revoked_key_id=None):
    structured=dict(evidence) if isinstance(evidence,dict) else {}
    structured.setdefault("operation",event)
    structured.setdefault("code",code)
    if detail is not None:structured.setdefault("detail",str(detail)[:500])
    entry=_record_node_event(node["state"],event,"refused",code,node=node,
                             peer_url=peer_url,peer_key_id=peer_key_id,
                             bundle_sha256=bundle_sha256,chain_index=chain_index,
                             head_record_id=head_record_id,detail=detail,
                             evidence=structured,now=now,revoked_key_id=revoked_key_id)
    return NodeError(code,detail,evidence=entry)

def setup_node(state,node_id=None,chain_id="primary",now=None):
    state=Path(state)
    if state.is_symlink() or state.exists():
        raise NodeError("node_state_exists","node state path already exists: "+str(state))
    if type(chain_id) is not str or not NODE_CHAIN_RE.fullmatch(chain_id):
        raise NodeError("invalid_chain_id","chain id must be 1-128 characters of letters, digits, dot, underscore, colon or dash")
    if node_id is not None and (type(node_id) is not str or not NODE_ID_RE.fullmatch(node_id)):
        raise NodeError("invalid_node_id","node id must be 1-64 characters of lowercase letters, digits, dot, underscore or dash")
    stamp=int(now if now is not None else time.time())
    created=False
    try:
        state.mkdir(mode=0o700,parents=True,exist_ok=True)
        os.chmod(state,0o700)
        created=True
        evidence_dir=state/e.DIRNAME
        evidence_dir.mkdir(mode=0o700,exist_ok=True)
        os.chmod(evidence_dir,0o700)
        private_path=state/NODE_KEY_NAME
        seed=ed25519.write_private_key(private_path)
        os.chmod(private_path,0o600)
        public=ed25519.public_from_seed(seed)
        key_id=sha256_hex(public)
        public_path=state/NODE_PUBLIC_NAME
        _write_node_file(public_path,ed25519.encode_public(public),0o600)
        if node_id is None:
            node_id="node-"+key_id[:12]
        node_json=dict(format=NODE_FORMAT,node_id=node_id,chain_id=chain_id,key_id=key_id,
                       key_algorithm=patch.SIGNATURE_ALGORITHM_ED25519,
                       private_key=NODE_KEY_NAME,public_key=NODE_PUBLIC_NAME,
                       signing_policy="strict",created_at=stamp)
        config_json=dict(format=NODE_CONFIG_FORMAT,node_id=node_id,chain_id=chain_id,
                         signing_policy="strict",strict=True,require_signed=True,
                         require_peer_signature=True,key_algorithm=patch.SIGNATURE_ALGORITHM_ED25519,
                         key_mode="0600",peer_transport="signed-loopback")
        join_json=dict(format=NODE_JOIN_FORMAT,node_id=node_id,key_id=key_id,chain_id=chain_id,
                       existing_chain=chain_id,continues_chain=chain_id,joins_existing_chain=True,
                       created_at=stamp)
        policy_json=dict(format=patch.POLICY_FORMAT,require_signed=True)
        known_keys_json=dict(format=NODE_KNOWN_KEYS_FORMAT,keys={})
        revocations_json=dict(format=NODE_REVOCATIONS_FORMAT,revocations={})
        for name,obj in ((NODE_NAME,node_json),(NODE_CONFIG_NAME,config_json),
                         (NODE_JOIN_NAME,join_json),(NODE_POLICY_NAME,policy_json),
                         (NODE_KNOWN_KEYS_NAME,known_keys_json),
                         (NODE_REVOCATIONS_NAME,revocations_json)):
            _write_node_file(state/name,(canonical(obj)+"\n").encode("utf-8"),0o600)
        _write_node_file(state/NODE_EVENTS_NAME,b"",0o600)
        node=_load_node_state(state)
        files={name:("%04o"%((state/name).stat().st_mode & 0o777)) for name in
               (NODE_NAME,NODE_CONFIG_NAME,NODE_JOIN_NAME,NODE_KEY_NAME,NODE_PUBLIC_NAME,
                NODE_POLICY_NAME,NODE_EVENTS_NAME,NODE_KNOWN_KEYS_NAME,NODE_REVOCATIONS_NAME)}
        event=_record_node_event(state,"setup","accepted","accepted",node=node,
                                 detail="node state created for chain "+chain_id,
                                 evidence=dict(operation="setup",chain_id=chain_id,
                                               join=dict(existing_chain=chain_id,
                                                         continues_chain=chain_id),
                                               modes=files,evidence_dir_mode="0700",state_mode="0700"),
                                 now=stamp)
        return dict(format=NODE_SETUP_FORMAT,ok=True,status="ready",code="accepted",
                    state=str(state.resolve()),node_id=node_id,key_id=key_id,chain_id=chain_id,
                    key_algorithm=patch.SIGNATURE_ALGORITHM_ED25519,signing_policy="strict",
                    require_signed=True,require_peer_signature=True,
                    state_mode="0700",evidence_dir=str(evidence_dir.resolve()),
                    evidence_dir_mode="0700",
                    files={name:dict(path=str((state/name).resolve()),mode=mode)
                           for name,mode in files.items()},
                    join=dict(existing_chain=chain_id,continues_chain=chain_id,
                              joins_existing_chain=True),
                    event=event)
    except Exception:
        if created:
            shutil.rmtree(state,ignore_errors=True)
        raise

def _chain_summary(records):
    if not records:
        return dict(chain_length=0,head_record_id=None,head_bundle_sha256=None,chain_index=None)
    head=records[-1]
    return dict(chain_length=len(records),head_record_id=e._record_id(head),
                head_bundle_sha256=head["bundle_sha256"],chain_index=head["chain_index"])

def _local_chain(node):
    evidence_dir=node["evidence_dir"]
    if evidence_dir.is_symlink() or not evidence_dir.is_dir():
        raise NodeError("local_chain_invalid","evidence directory missing or invalid")
    try:
        entries=[item for item in evidence_dir.iterdir() if item.name!=e.HEAD_NAME]
    except OSError as exc:
        raise NodeError("local_chain_invalid","evidence directory unreadable") from exc
    if not entries:
        return []
    try:
        ref=e._previous_ref(evidence_dir,key_path=node["private_key"])
        if ref is None:
            return []
        latest_path=evidence_dir/(ref["record_id"]+".json")
        result=e.verify_bundle(latest_path,key_path=node["private_key"],require_signed=True)
    except (OSError,ValueError) as exc:
        raise NodeError("local_chain_invalid",str(exc)) from exc
    if not result.get("valid"):
        raise NodeError("local_chain_invalid",str(result.get("error") or "local evidence chain invalid"))
    if (result.get("signature_status")!="valid"
        or result.get("signature_algorithm")!=patch.SIGNATURE_ALGORITHM_ED25519
        or result.get("key_id")!=node["key_id"]):
        raise NodeError("local_chain_invalid","local evidence chain is not signed by the node key")
    chain=list(reversed(result.get("chain",[])))
    records=[]
    for index,item in enumerate(chain):
        if item.get("chain_index")!=index:
            raise NodeError("local_chain_invalid","local evidence chain has a gap at index "+str(index))
        path=evidence_dir/(item["record_id"]+".json")
        try:
            record=e._load(path)
            e._validate(record)
        except ValueError as exc:
            raise NodeError("local_chain_invalid",str(exc)) from exc
        if e._record_id(record)!=item["record_id"] or record.get("bundle_sha256")!=item["bundle_sha256"]:
            raise NodeError("local_chain_invalid","local evidence chain record mismatch")
        records.append(record)
    if not records or records[-1]["bundle_sha256"]!=ref["bundle_sha256"] or records[-1]["chain_index"]!=ref["chain_index"]:
        raise NodeError("local_chain_invalid","local evidence head mismatch")
    return records

def _parse_bundle_records(bundle_bytes):
    if type(bundle_bytes) is not bytes or not bundle_bytes:
        raise NodeError("invalid_bundle","bundle empty")
    if len(bundle_bytes)>MAX_BUNDLE_BYTES:
        raise NodeError("invalid_bundle","bundle too large")
    try:
        with zipfile.ZipFile(io.BytesIO(bundle_bytes)) as archive:
            names=set(archive.namelist())
            if p.MANIFEST_NAME not in names:
                raise ValueError("archive manifest missing")
            raw_manifest=archive.read(p.MANIFEST_NAME)
            if len(raw_manifest)>65536:
                raise ValueError("archive manifest too large")
            try:manifest=p._parse_manifest(raw_manifest)
            except p.ArchiveError as exc:raise ValueError(str(exc)) from exc
            orders=manifest["record_order"]
            expected_names={p.MANIFEST_NAME}|{row["file"] for row in orders}
            extras=names-expected_names
            if extras:
                raise ValueError("unexpected archive entry "+sorted(extras)[0])
            missing=expected_names-names
            if missing:
                raise ValueError("missing archive entry "+sorted(missing)[0])
            records=[];seen=set()
            for index,row in enumerate(orders):
                rid=row["record_id"]
                if rid in seen:
                    raise ValueError("duplicate archive record id")
                seen.add(rid)
                raw=archive.read(row["file"])
                if len(raw)>e.MAX_BUNDLE:
                    raise ValueError("archive record too large")
                if sha256_hex(raw)!=row.get("sha256"):
                    raise ValueError("archive record digest mismatch: "+rid)
                record=json.loads(raw.decode("utf-8"))
                if type(record) is not dict:
                    raise ValueError("malformed archive record")
                e._validate(record)
                if e._record_id(record)!=rid or record.get("bundle_sha256")!=row.get("bundle_sha256"):
                    raise ValueError("archive record identity mismatch")
                if record.get("chain_index")!=index:
                    raise ValueError("archive chain index mismatch")
                if index==0:
                    if e._previous_id(record) is not None or e._previous_sha(record) is not None:
                        raise ValueError("broken chain link: first record has a previous pointer")
                else:
                    previous=records[-1]
                    if (e._previous_id(record)!=e._record_id(previous)
                        or e._previous_sha(record)!=previous["bundle_sha256"]):
                        raise ValueError("broken chain link: previous record mismatch")
                records.append(record)
    except NodeError:
        raise
    except (OSError,ValueError,UnicodeDecodeError,KeyError,zipfile.BadZipFile,zlib.error,RuntimeError) as exc:
        raise NodeError("invalid_bundle","bundle verification failed: "+str(exc)) from exc
    if not records:
        raise NodeError("invalid_bundle","bundle contains no records")
    return records,manifest

def _extract_records_from_verified_bundle(bundle_bytes,key_id,public_material):
    if type(public_material) is not dict or public_material.get("key_id")!=key_id:
        raise NodeError("invalid_bundle","bundle verification key mismatch")
    peer_public=public_material.get("public")
    if type(peer_public) is not bytes or len(peer_public)!=32:
        raise NodeError("invalid_bundle","bundle verification public key invalid")
    records,manifest=_parse_bundle_records(bundle_bytes)
    expected=public_material
    for index,record in enumerate(reversed(records)):
        error,new_expected=e._verify_record_with_expected(record,expected,has_newer=index>0)
        if error:
            if (record.get("record_type")==NODE_ROTATION_RECORD_TYPE
                and record.get("signing_node_id")==record.get("node_id")):
                raise NodeError("invalid_rotation_signature",
                                "rotation record is not signed by the trusted old key")
            expected_pub=bytes(expected.get("public") or b"").hex()
            if (record.get("key_id")!=expected.get("key_id")
                or record.get("signing_public_key")!=expected_pub):
                raise NodeError("unproven_key_rotation",
                                "record signing key changed without a rotation record")
            raise NodeError("invalid_bundle","bundle verification failed: "+error)
        expected=new_expected
    return records

def _verify_and_extract_peer_bundle(bundle_bytes,peer_key_id,peer_public_path,peer_material):
    records=_extract_records_from_verified_bundle(bundle_bytes,peer_key_id,peer_material)
    try:
        checked=verify_peer_bundle(bundle_bytes,peer_key_id,str(peer_public_path))
    except (ValueError,OSError,TypeError) as exc:
        raise NodeError("invalid_bundle","peer bundle verification failed: "+str(exc)) from exc
    imported=checked["imported"];verified=checked["verified"]
    head=records[-1]
    if (imported.get("head_record_id")!=e._record_id(head)
        or verified.get("record_id")!=e._record_id(head)
        or verified.get("bundle_sha256")!=head["bundle_sha256"]
        or verified.get("chain_index")!=head["chain_index"]):
        raise NodeError("invalid_bundle","peer bundle head mismatch")
    return records,checked

def _discover_bundle_signing_identity(bundle_bytes,expected_key_id):
    records,_manifest=_parse_bundle_records(bundle_bytes)
    identities=set();public_candidates=set()
    for record in records:
        key_id=record.get("key_id");public_key=record.get("signing_public_key")
        node_id=record.get("signing_node_id")
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
            raise NodeError("invalid_bundle","record signing key id malformed")
        if type(public_key) is not str or not KEY_ID_RE.fullmatch(public_key):
            raise NodeError("invalid_bundle","record signing public key missing")
        try:public_bytes=bytes.fromhex(public_key)
        except ValueError as exc:
            raise NodeError("invalid_bundle","record signing public key malformed") from exc
        if len(public_bytes)!=32 or sha256_hex(public_bytes)!=key_id:
            raise NodeError("invalid_bundle","record signing public key does not match key id")
        if type(node_id) is not str or not NODE_ID_RE.fullmatch(node_id):
            raise NodeError("invalid_bundle","record signing node id malformed")
        identities.add(node_id)
        if key_id==expected_key_id:
            public_candidates.add(public_key)
        if (record.get("record_type")==NODE_ROTATION_RECORD_TYPE
            and record.get("signing_node_id")==record.get("node_id")
            and record.get("new_key_id")==expected_key_id):
            new_public=record.get("new_public_key")
            try:new_bytes=bytes.fromhex(new_public)
            except (TypeError,ValueError):new_bytes=b""
            if len(new_bytes)!=32 or sha256_hex(new_bytes)!=expected_key_id:
                raise NodeError("invalid_bundle","rotation new public key malformed")
            public_candidates.add(new_public)
    if len(identities)!=1:
        raise NodeError("conflicting_node_key",
                        "bundle records name conflicting signing node ids")
    if len(public_candidates)!=1:
        raise NodeError("invalid_bundle","cannot determine signing public key from bundle")
    public_hex=next(iter(public_candidates))
    try:material=e.public_material_from_hex(public_hex,expected_key_id)
    except ValueError as exc:
        raise NodeError("invalid_bundle",str(exc)) from exc
    expected=material
    for index,record in enumerate(reversed(records)):
        error,new_expected=e._verify_record_with_expected(record,expected,has_newer=index>0)
        if error:
            if (record.get("record_type")==NODE_ROTATION_RECORD_TYPE
                and record.get("signing_node_id")==record.get("node_id")):
                raise NodeError("invalid_rotation_signature",
                                "rotation record is not signed by the trusted old key")
            expected_pub=bytes(expected.get("public") or b"").hex()
            if (record.get("key_id")!=expected.get("key_id")
                or record.get("signing_public_key")!=expected_pub):
                raise NodeError("unproven_key_rotation",
                                "record signing key changed without a rotation record")
            raise NodeError("invalid_bundle","bundle verification failed: "+error)
        expected=new_expected
    node_id=next(iter(identities))
    head=records[-1]
    return dict(key_id=expected_key_id,public_key=public_hex,
                public_key_bytes=bytes.fromhex(public_hex),node_id=node_id,
                record_id=e._record_id(head),chain_index=head.get("chain_index"))

def _verify_discovered_peer_bundle(bundle_bytes,peer_key_id,candidate):
    public=bytes(candidate["public_key_bytes"])
    with tempfile.TemporaryDirectory(prefix=".naroth-pull-key-") as tmp:
        pub_path=Path(tmp)/"peer.pub"
        try:
            pub_path.write_bytes(ed25519.encode_public(public))
            os.chmod(pub_path,0o600)
        except (OSError,ValueError) as exc:
            raise NodeError("invalid_peer_key","cannot prepare discovered peer key") from exc
        material=load_public_material(pub_path)
        if material.get("key_id")!=peer_key_id or material.get("public")!=public:
            raise NodeError("invalid_bundle","discovered peer public key mismatch")
        records,checked=_verify_and_extract_peer_bundle(bundle_bytes,peer_key_id,pub_path,material)
    return records,checked,material

def _peer_identity_from_verified_chain(node,records,peer_key_id,peer_public_hex,
                                       local_chain_revocations=None):
    if not records:
        raise NodeError("invalid_bundle","bundle contains no records")
    identities=set()
    for record in records:
        node_id=record.get("signing_node_id")
        if type(node_id) is not str or not NODE_ID_RE.fullmatch(node_id):
            raise NodeError("invalid_bundle","verified record signing node id malformed")
        identities.add(node_id)
    if len(identities)!=1:
        raise NodeError("conflicting_node_key",
                        "bundle records name conflicting signing node ids")
    node_id=next(iter(identities))
    known=node.get("known_keys") or {}
    node_known={kid:entry for kid,entry in known.items() if entry.get("node_id")==node_id}
    local_revoked=set(node.get("revocations") or {}) | set((local_chain_revocations or {}).keys())
    if node_known:
        roots=[entry for entry in node_known.values()
               if not entry.get("predecessor_key_id") or entry["predecessor_key_id"] not in node_known]
        if len(roots)!=1:
            raise NodeError("conflicting_node_key",
                            "node id "+node_id+" has no single trusted key root")
        root=roots[0];expected_id=root["key_id"];expected_pub=root["public_key"]
    else:
        first=records[0]
        if (first.get("record_type")==NODE_ROTATION_RECORD_TYPE
            and first.get("signing_node_id")==first.get("node_id")):
            expected_id=first.get("old_key_id");expected_pub=first.get("signing_public_key")
            if first.get("key_id")!=expected_id:
                raise NodeError("invalid_rotation_signature",
                                "rotation record is not signed by the trusted old key")
        else:
            expected_id=first.get("key_id");expected_pub=first.get("signing_public_key")
    try:expected_mat=e.public_material_from_hex(expected_pub,expected_id)
    except ValueError as exc:
        raise NodeError("invalid_bundle","record signing identity malformed") from exc
    root_key_id=expected_id;root_public_key=expected_pub
    retired=set()
    for kid,entry in node_known.items():
        if entry.get("rotated_to"):retired.add(kid)
    rotations=[];chain_revoked=set()
    local_node_id=node["node_id"];local_key_id=node["key_id"]
    local_pub=bytes(node["public_material"]["public"]).hex()
    for index,record in enumerate(records):
        rtype=record.get("record_type","session")
        genuine=(rtype==NODE_ROTATION_RECORD_TYPE
                 and record.get("signing_node_id")==record.get("node_id"))
        if genuine:
            if record.get("node_id")!=node_id or record.get("signed_by_node_id")!=node_id:
                raise NodeError("conflicting_node_key",
                                "rotation record names a different node id")
            if (record.get("old_key_id")!=expected_id or record.get("key_id")!=expected_id
                or record.get("signing_public_key")!=expected_pub):
                raise NodeError("invalid_rotation_signature",
                                "rotation record is not signed by the trusted old key for node id "+node_id)
            sig_error=e.verify_record_signature(record,expected_mat)
            if sig_error:
                raise NodeError("invalid_rotation_signature",
                                "rotation record is not signed by the trusted old key for node id "+node_id)
            node_key_ids=set(node_known)|{expected_id}
            if any(k in local_revoked or k in chain_revoked for k in node_key_ids):
                raise NodeError("revoked_key",
                                "rotation record arrives after a revocation for node id "+node_id)
            new_id=record["new_key_id"];new_pub=record["new_public_key"]
            if new_id in local_revoked or new_id in chain_revoked:
                raise NodeError("revoked_key","rotation new key is revoked")
            if node_id!=local_node_id and (new_id==local_key_id or new_pub==local_pub):
                raise NodeError("conflicting_node_key",
                                "public key is already known for node id "+local_node_id)
            for kid,entry in known.items():
                if kid==new_id and (entry.get("node_id")!=node_id
                                    or entry.get("public_key")!=new_pub):
                    raise NodeError("conflicting_node_key",
                                    "key id "+new_id+" is already known for node id "+
                                    str(entry.get("node_id")))
                if entry.get("public_key")==new_pub and entry.get("node_id")!=node_id:
                    raise NodeError("conflicting_node_key",
                                    "public key is already known for node id "+
                                    str(entry.get("node_id")))
                if (entry.get("node_id")==node_id and kid==expected_id
                    and entry.get("rotated_to") not in (None,new_id)):
                    raise NodeError("conflicting_node_key",
                                    "node id "+node_id+" is already rotated from "+expected_id+
                                    " to "+str(entry.get("rotated_to")))
                if (entry.get("node_id")==node_id and kid==new_id
                    and entry.get("predecessor_key_id") not in (None,expected_id)):
                    raise NodeError("conflicting_node_key",
                                    "node id "+node_id+" new key predecessor does not match")
                if (entry.get("node_id")==node_id and kid==new_id
                    and entry.get("public_key")!=new_pub):
                    raise NodeError("conflicting_node_key",
                                    "key id "+new_id+" is already known with a different public key")
            rotations.append(dict(record_id=e._record_id(record),
                                  bundle_sha256=record["bundle_sha256"],
                                  chain_index=record["chain_index"],node_id=node_id,
                                  old_key_id=expected_id,new_key_id=new_id,
                                  new_public_key=new_pub,rotated_at=record["rotated_at"],
                                  reason=record.get("reason"),
                                  signed_by_node_id=node_id,
                                  signed_by_key_id=expected_id,
                                  signing_public_key=expected_pub))
            retired.add(expected_id)
            expected_id=new_id;expected_pub=new_pub
            try:expected_mat=e.public_material_from_hex(new_pub,new_id)
            except ValueError as exc:
                raise NodeError("invalid_bundle","rotation new public key invalid") from exc
            continue
        if record.get("key_id")!=expected_id or record.get("signing_public_key")!=expected_pub:
            if record.get("key_id") in retired:
                raise NodeError("rotated_key",
                                "record at chain index "+str(record.get("chain_index"))+
                                " is signed by rotated key "+str(record.get("key_id")))
            if index==0 and node_known:
                raise NodeError("conflicting_node_key",
                                "node id "+node_id+" is already known with key id "+expected_id+
                                " not "+str(record.get("key_id")))
            raise NodeError("unproven_key_rotation",
                            "record at chain index "+str(record.get("chain_index"))+
                            " changes signing key without a rotation record")
        sig_error=e.verify_record_signature(record,expected_mat)
        if sig_error:
            raise NodeError("invalid_bundle","bundle verification failed: "+sig_error)
        if rtype==NODE_REVOCATION_RECORD_TYPE:
            chain_revoked.add(record.get("revoked_key_id"))
    if expected_id!=peer_key_id:
        if peer_key_id in retired or (peer_key_id in node_known and node_known[peer_key_id].get("rotated_to")):
            raise NodeError("rotated_key","bundle is signed by rotated key id "+peer_key_id)
        raise NodeError("unproven_key_rotation",
                        "bundle publisher key does not match the chain rotation result")
    if peer_public_hex is not None and peer_public_hex!=expected_pub:
        raise NodeError("invalid_bundle",
                        "peer public key does not match the verified chain signer")
    if node_id==local_node_id and (expected_id!=local_key_id or expected_pub!=local_pub):
        raise NodeError("conflicting_node_key",
                        "node id "+node_id+" is the local node with a different public key")
    head=records[-1]
    identity=dict(key_id=peer_key_id,public_key=expected_pub,node_id=node_id,
                  record_id=e._record_id(head),chain_index=head["chain_index"])
    context=dict(rotations=rotations,
                 root=(dict(key_id=root_key_id,public_key=root_public_key,node_id=node_id,
                            record_id=e._record_id(records[0]),
                            chain_index=records[0]["chain_index"])
                       if not node_known else None),
                 known_node_keys=set(node_known)|{peer_key_id})
    return identity,context

def _plan_pull_extension(local_records,peer_records):
    if not peer_records:
        raise NodeError("chain_gap","peer bundle contains no records")
    for index,record in enumerate(peer_records):
        if record.get("chain_index")!=index:
            raise NodeError("chain_gap","peer chain has a gap at index "+str(index))
    if not local_records:
        return list(peer_records),"initial",None
    for index,record in enumerate(local_records):
        if record.get("chain_index")!=index:
            raise NodeError("chain_gap","local chain has a gap at index "+str(index))
    local_head=local_records[-1]
    limit=min(len(local_records),len(peer_records))
    common=0
    while (common<limit and local_records[common]["record_id"]==peer_records[common]["record_id"]
           and local_records[common]["bundle_sha256"]==peer_records[common]["bundle_sha256"]):
        common+=1
    if common<limit:
        raise NodeError("chain_gap","peer chain diverges from local chain at index "+str(common))
    if len(peer_records)<=len(local_records):
        if common==len(peer_records):
            raise NodeError("duplicate_bundle","peer bundle is already in the local chain")
        raise NodeError("chain_gap","peer chain does not extend the local chain")
    new_records=peer_records[len(local_records):]
    first=new_records[0]
    if first.get("chain_index")!=local_head["chain_index"]+1:
        raise NodeError("chain_gap","peer bundle leaves a gap after local chain index "+str(local_head["chain_index"]))
    if (e._previous_id(first)!=e._record_id(local_head)
        or e._previous_sha(first)!=local_head["bundle_sha256"]):
        raise NodeError("chain_gap","peer bundle does not link to the local chain head")
    local_ids={record["record_id"] for record in local_records}
    if any(record["record_id"] in local_ids for record in new_records):
        raise NodeError("chain_gap","peer bundle repeats a local record outside the shared prefix")
    return new_records,"extended",local_head["chain_index"]

def _land_peer_records(node,new_records,now=None):
    if not new_records:
        raise NodeError("chain_gap","no records to land")
    evidence_dir=node["evidence_dir"]
    if evidence_dir.is_symlink() or not evidence_dir.is_dir():
        raise NodeError("local_chain_invalid","evidence directory missing or invalid")
    stamp=int(now if now is not None else time.time())
    head_path=evidence_dir/e.HEAD_NAME
    previous_head=None
    if head_path.is_symlink():
        raise NodeError("local_chain_invalid","invalid evidence head path")
    if head_path.exists() and not head_path.is_file():
        raise NodeError("local_chain_invalid","invalid evidence head path")
    created=[]
    try:
        prepared=[]
        for record in new_records:
            item=copy.deepcopy(record)
            e.sign_record(item,node["signing_material"],node_id=node["node_id"])
            sig_error=e.verify_record_signature(item,node["public_material"])
            if sig_error:
                raise NodeError("local_chain_invalid","re-attested record failed verification: "+sig_error)
            e._validate(item)
            if (item["bundle_sha256"]!=record["bundle_sha256"]
                or item["chain_index"]!=record["chain_index"]
                or e._record_id(item)!=e._record_id(record)):
                raise NodeError("local_chain_invalid","re-attested record changed identity")
            target=evidence_dir/(e._record_id(item)+".json")
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise NodeError("local_chain_invalid","invalid local evidence record path")
            if target.exists():
                try:existing=e._load(target)
                except ValueError:existing=None
                if (not isinstance(existing,dict)
                    or e._record_id(existing)!=e._record_id(item)
                    or existing.get("bundle_sha256")!=item["bundle_sha256"]
                    or existing.get("chain_index")!=item["chain_index"]):
                    raise NodeError("chain_gap","local evidence record id collision")
            prepared.append(item)
        if head_path.exists():
            previous_head=head_path.read_bytes()
        for item in prepared:
            target=evidence_dir/(e._record_id(item)+".json")
            if target.exists():
                continue
            _write_node_file(target,(canonical(item)+"\n").encode("utf-8"),0o600)
            created.append(target)
        head_item=prepared[-1]
        head=dict(format=e.HEAD_FORMAT,record_id=e._record_id(head_item),
                  session_id=head_item["session_id"],bundle_sha256=head_item["bundle_sha256"],
                  chain_index=head_item["chain_index"],updated_at=stamp)
        _write_node_file(head_path,(canonical(head)+"\n").encode("utf-8"),0o600)
        return prepared,head
    except Exception:
        for path in created:
            try:path.unlink(missing_ok=True)
            except OSError:pass
        try:
            if previous_head is not None:
                _write_node_file(head_path,previous_head,0o600)
            elif created and head_path.exists():
                head_path.unlink(missing_ok=True)
        except OSError:pass
        raise

def _list_peer_entries(peer_url,key_path,key_id,pin_file,timeout):
    entries=[];cursor=None;seen=set();pages=0
    while True:
        pages+=1
        if pages>10000:
            raise ShareClientError("list pagination limit exceeded")
        page=list_bundles(peer_url,key_path,key_id=key_id,page_size=DEFAULT_PAGE_SIZE,
                          cursor=cursor,timeout=timeout,pin_file=pin_file)
        page_entries=page.get("entries")
        if type(page_entries) is not list:
            raise ShareClientError("malformed list response")
        for item in page_entries:
            if type(item) is not dict or item.get("key_id")!=key_id:
                raise ShareClientError("malformed list entry")
            entries.append(dict(item))
        if page.get("has_more"):
            next_cursor=page.get("next_cursor")
            if type(next_cursor) is not str or not next_cursor or next_cursor in seen:
                raise ShareClientError("malformed list cursor")
            seen.add(next_cursor);cursor=next_cursor
        else:
            break
    return entries

def node_revoke(state,revoked_key_id,reason=None,now=None):
    stamp=int(now if now is not None else time.time())
    node=_load_node_state(state)
    if type(revoked_key_id) is not str or not KEY_ID_RE.fullmatch(revoked_key_id):
        raise _node_refusal(node,"revoke","invalid_key_id",
                            "revoked key id must be 64 lowercase hex characters",now=now)
    if reason is None:
        reason="revoked by owner"
    if type(reason) is not str or not reason.strip() or len(reason)>500:
        raise _node_refusal(node,"revoke","invalid_reason",
                            "revocation reason must be 1-500 non-blank characters",
                            now=now,revoked_key_id=revoked_key_id)
    if node["key_id"] in node["revocations"]:
        raise _node_refusal(node,"revoke","revoked_key","local node key is revoked",
                            now=now,revoked_key_id=revoked_key_id)
    if revoked_key_id!=node["key_id"] and revoked_key_id not in node["known_keys"]:
        raise _node_refusal(node,"revoke","unknown_key","key id is not a known node key",
                            now=now,revoked_key_id=revoked_key_id,
                            evidence=dict(operation="revoke",revoked_key_id=revoked_key_id))
    if revoked_key_id in node["revocations"]:
        existing=node["revocations"][revoked_key_id]
        raise _node_refusal(node,"revoke","already_revoked","key id is already revoked",
                            now=now,revoked_key_id=revoked_key_id,
                            head_record_id=existing.get("record_id"),
                            evidence=dict(operation="revoke",revoked_key_id=revoked_key_id,
                                          existing=existing))
    try:
        local_records=_local_chain(node)
    except NodeError as exc:
        raise _node_refusal(node,"revoke","local_chain_invalid",exc.detail,now=now,
                            revoked_key_id=revoked_key_id) from exc
    chain_revocations=_revocations_in_records(local_records)
    if node["key_id"] in chain_revocations:
        raise _node_refusal(node,"revoke","revoked_key","local node key is revoked",
                            now=now,revoked_key_id=revoked_key_id)
    if revoked_key_id in chain_revocations:
        existing=chain_revocations[revoked_key_id]
        _store_revocation_entry(node,existing,now=stamp)
        raise _node_refusal(node,"revoke","already_revoked",
                            "key id is already revoked in the local chain",now=now,
                            revoked_key_id=revoked_key_id,
                            head_record_id=existing.get("record_id"),
                            evidence=dict(operation="revoke",revoked_key_id=revoked_key_id,
                                          existing=existing))
    previous=local_records[-1] if local_records else None
    record_id=secrets.token_hex(16)
    base_commit=(previous.get("base_commit") if isinstance(previous,dict)
                 and isinstance(previous.get("base_commit"),str)
                 and e.OID_RE.fullmatch(previous.get("base_commit")) else "0"*40)
    body=dict(format=e.FORMAT,record_id=record_id,record_type=NODE_REVOCATION_RECORD_TYPE,
              session_id=record_id,session_sequence=0,
              chain_index=previous["chain_index"]+1 if previous else 0,
              created_at=stamp,base_commit=base_commit,candidate_commit=None,
              status="revocation",test_commands=[],test_results=[],
              review_verdict="revocation",review_reason=reason,receipt_digest=None,
              rollback_result=dict(status="not_run",performed=False,rollback_commit=None),
              isolation="docker",production_activated=False,
              previous_session_id=previous["session_id"] if previous else None,
              previous_bundle_sha256=previous["bundle_sha256"] if previous else None,
              previous_record_id=e._record_id(previous) if previous else None,
              previous_record_sha256=previous["bundle_sha256"] if previous else None,
              session_previous_record_id=None,session_previous_record_sha256=None,
              revoked_key_id=revoked_key_id,signed_by_node_id=node["node_id"],
              revoked_at=stamp,reason=reason)
    body["bundle_sha256"]=e.bundle_sha256(body)
    try:
        landed,new_head=_land_peer_records(node,[body],now=stamp)
    except (NodeError,OSError,ValueError) as exc:
        detail=exc.detail if isinstance(exc,NodeError) else str(exc)
        raise _node_refusal(node,"revoke","local_chain_invalid",detail,now=now,
                            revoked_key_id=revoked_key_id) from exc
    record=landed[0]
    entry=dict(revoked_key_id=revoked_key_id,record_id=e._record_id(record),
               bundle_sha256=record["bundle_sha256"],chain_index=record["chain_index"],
               signed_by_node_id=record["signed_by_node_id"],
               revoked_at=record["revoked_at"],reason=record["reason"])
    _store_revocation_entry(node,entry,now=stamp)
    event=_record_node_event(node["state"],"revoke","accepted","accepted",node=node,
                             revoked_key_id=revoked_key_id,bundle_sha256=record["bundle_sha256"],
                             chain_index=record["chain_index"],head_record_id=e._record_id(record),
                             detail="revoked key "+revoked_key_id,
                             evidence=dict(operation="revoke",revoked_key_id=revoked_key_id,
                                           record=entry,new_head=new_head,
                                           local_chain_before=_chain_summary(local_records)),
                             now=stamp)
    return dict(format=NODE_REVOKE_FORMAT,ok=True,status="revoked",code="accepted",
                state=str(node["state"].resolve()),node_id=node["node_id"],key_id=node["key_id"],
                chain_id=node["chain_id"],revoked_key_id=revoked_key_id,
                signed_by_node_id=record["signed_by_node_id"],signed_by_key_id=record.get("key_id"),
                revoked_at=record["revoked_at"],reason=record["reason"],
                record_id=e._record_id(record),bundle_sha256=record["bundle_sha256"],
                chain_index=record["chain_index"],chain_length=len(local_records)+len(landed),
                previous_record_id=record.get("previous_record_id"),record=record,
                revocation=entry,event=event)

def node_rotate(state,reason=None,now=None):
    stamp=int(now if now is not None else time.time())
    node=_load_node_state(state)
    if reason is None:
        reason="rotated by owner"
    if type(reason) is not str or not reason.strip() or len(reason)>500:
        raise _node_refusal(node,"rotate","invalid_reason",
                            "rotation reason must be 1-500 non-blank characters",now=now)
    try:
        local_records=_local_chain(node)
    except NodeError as exc:
        raise _node_refusal(node,"rotate","local_chain_invalid",exc.detail,now=now) from exc
    chain_revocations=_revocations_in_records(local_records)
    if node["key_id"] in node["revocations"] or node["key_id"] in chain_revocations:
        raise _node_refusal(node,"rotate","revoked_key","local node key is revoked",
                            now=now,revoked_key_id=node["key_id"],
                            evidence=dict(operation="rotate",local_key_id=node["key_id"]))
    old_key_id=node["key_id"]
    old_public_hex=bytes(node["public_material"]["public"]).hex()
    new_seed=secrets.token_bytes(32)
    new_public=ed25519.public_from_seed(new_seed)
    new_key_id=sha256_hex(new_public)
    new_public_hex=new_public.hex()
    if new_key_id==old_key_id:
        raise _node_refusal(node,"rotate","invalid_rotation","new key must differ from old key",now=now)
    for kid,entry in (node.get("known_keys") or {}).items():
        if (kid==new_key_id or entry.get("public_key")==new_public_hex) and entry.get("node_id")!=node["node_id"]:
            raise _node_refusal(node,"rotate","conflicting_node_key",
                                "new key is already known for another node",now=now,
                                evidence=dict(operation="rotate",new_key_id=new_key_id,
                                              existing_node_id=entry.get("node_id")))
    previous=local_records[-1] if local_records else None
    record_id=secrets.token_hex(16)
    base_commit=(previous.get("base_commit") if isinstance(previous,dict)
                 and isinstance(previous.get("base_commit"),str)
                 and e.OID_RE.fullmatch(previous.get("base_commit")) else "0"*40)
    body=dict(format=e.FORMAT,record_id=record_id,record_type=NODE_ROTATION_RECORD_TYPE,
              session_id=record_id,session_sequence=0,
              chain_index=previous["chain_index"]+1 if previous else 0,
              created_at=stamp,base_commit=base_commit,candidate_commit=None,
              status="rotation",test_commands=[],test_results=[],
              review_verdict="rotation",review_reason=reason,receipt_digest=None,
              rollback_result=dict(status="not_run",performed=False,rollback_commit=None),
              isolation="docker",production_activated=False,
              previous_session_id=previous["session_id"] if previous else None,
              previous_bundle_sha256=previous["bundle_sha256"] if previous else None,
              previous_record_id=e._record_id(previous) if previous else None,
              previous_record_sha256=previous["bundle_sha256"] if previous else None,
              session_previous_record_id=None,session_previous_record_sha256=None,
              node_id=node["node_id"],signed_by_node_id=node["node_id"],
              old_key_id=old_key_id,new_key_id=new_key_id,new_public_key=new_public_hex,
              rotated_at=stamp,reason=reason)
    body["bundle_sha256"]=e.bundle_sha256(body)
    try:
        landed,new_head=_land_peer_records(node,[body],now=stamp)
    except (NodeError,OSError,ValueError) as exc:
        detail=exc.detail if isinstance(exc,NodeError) else str(exc)
        raise _node_refusal(node,"rotate","local_chain_invalid",detail,now=now) from exc
    record=landed[0]
    rotation=dict(record_id=e._record_id(record),bundle_sha256=record["bundle_sha256"],
                  chain_index=record["chain_index"],node_id=record["node_id"],
                  old_key_id=old_key_id,new_key_id=new_key_id,
                  new_public_key=new_public_hex,rotated_at=record["rotated_at"],
                  signed_by_node_id=record.get("signed_by_node_id"),
                  signing_node_id=record.get("signing_node_id"),
                  signed_by_key_id=record.get("key_id"),reason=record.get("reason"))
    backups={}
    for path in (node["private_key"],node["public_key"],node["state"]/NODE_NAME,
                 node["state"]/NODE_JOIN_NAME):
        backups[path]=path.read_bytes()
    target=node["evidence_dir"]/(record_id+".json")
    head_path=node["evidence_dir"]/e.HEAD_NAME
    head_before=head_path.read_bytes() if head_path.exists() else None
    try:
        new_node=dict(node["node"]);new_node["key_id"]=new_key_id
        new_join=dict(node["join"]);new_join["key_id"]=new_key_id
        _write_node_file(node["private_key"],ed25519.encode_private(new_seed),0o600)
        _write_node_file(node["public_key"],ed25519.encode_public(new_public),0o600)
        _write_node_file(node["state"]/NODE_NAME,
                         (canonical(new_node)+"\n").encode("utf-8"),0o600)
        _write_node_file(node["state"]/NODE_JOIN_NAME,
                         (canonical(new_join)+"\n").encode("utf-8"),0o600)
    except Exception:
        for path,raw in backups.items():
            try:_write_node_file(path,raw,0o600)
            except OSError:pass
        if head_before is not None:
            try:_write_node_file(head_path,head_before,0o600)
            except OSError:pass
        try:target.unlink(missing_ok=True)
        except OSError:pass
        raise
    event=_record_node_event(node["state"],"rotate","accepted","accepted",node=node,
                             bundle_sha256=record["bundle_sha256"],
                             chain_index=record["chain_index"],
                             head_record_id=e._record_id(record),
                             detail="rotated node key from "+old_key_id+" to "+new_key_id,
                             evidence=dict(operation="rotate",rotation=rotation,
                                           record=rotation,new_head=new_head,
                                           local_chain_before=_chain_summary(local_records)),
                             now=stamp)
    return dict(format=NODE_ROTATE_FORMAT,ok=True,status="rotated",code="accepted",
                state=str(node["state"].resolve()),node_id=node["node_id"],
                chain_id=node["chain_id"],old_key_id=old_key_id,
                old_public_key=old_public_hex,new_key_id=new_key_id,
                new_public_key=new_public_hex,rotated_at=record["rotated_at"],
                reason=record.get("reason"),node_key_changed=True,
                signed_by_node_id=record.get("signed_by_node_id"),
                signed_by_key_id=record.get("key_id"),key_id=new_key_id,
                record_id=e._record_id(record),bundle_sha256=record["bundle_sha256"],
                chain_index=record["chain_index"],chain_length=len(local_records)+len(landed),
                previous_record_id=record.get("previous_record_id"),
                rotation=rotation,record=record,event=event)

def node_pull(state,peer_url,peer_public_key=None,peer_key_id=None,version=None,pin_file=None,
              timeout=10.0,now=None):
    stamp=int(now if now is not None else time.time())
    node=_load_node_state(state)
    peer_material=None;peer_public_path=None
    if peer_public_key is not None:
        if not isinstance(peer_public_key,(str,Path)):
            raise _node_refusal(node,"pull","invalid_peer_key","peer public key must be a file path",
                                now=now,peer_url=peer_url)
        peer_public_path=Path(peer_public_key)
        try:
            peer_material=load_public_material(peer_public_path)
        except ValueError as exc:
            raise _node_refusal(node,"pull","invalid_peer_key",str(exc),now=now,peer_url=peer_url) from exc
        derived=peer_material["key_id"]
        if peer_key_id is None:
            peer_key_id=derived
        if type(peer_key_id) is not str or not KEY_ID_RE.fullmatch(peer_key_id):
            raise _node_refusal(node,"pull","invalid_peer_key","invalid peer key id",now=now,peer_url=peer_url)
        if peer_key_id!=derived:
            raise _node_refusal(node,"pull","peer_key_mismatch","peer public key does not match peer key id",
                                now=now,peer_url=peer_url,peer_key_id=peer_key_id,
                                evidence=dict(operation="pull",derived_peer_key_id=derived))
    elif peer_key_id is not None:
        if type(peer_key_id) is not str or not KEY_ID_RE.fullmatch(peer_key_id):
            raise _node_refusal(node,"pull","invalid_peer_key","invalid peer key id",now=now,peer_url=peer_url)
    try:
        local_records=_local_chain(node)
    except NodeError as exc:
        raise _node_refusal(node,"pull","local_chain_invalid",exc.detail,now=now,
                            peer_url=peer_url,peer_key_id=peer_key_id) from exc
    local_summary=_chain_summary(local_records)
    local_chain_revocations=_revocations_in_records(local_records)
    retired_keys=_retired_key_ids(node,local_records)
    if node["key_id"] in node["revocations"] or node["key_id"] in local_chain_revocations:
        raise _node_refusal(node,"pull","revoked_key","local node key is revoked",now=now,
                            peer_url=peer_url,peer_key_id=peer_key_id,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            revoked_key_id=node["key_id"],
                            evidence=dict(operation="pull",local=local_summary))
    if peer_material is None and peer_key_id is None:
        try:
            listed=list_bundles(peer_url,node["private_key"],timeout=timeout,pin_file=pin_file)
        except ShareClientError as exc:
            code=("revoked_key" if exc.reason=="revoked_key"
                  else "peer_unavailable" if exc.reason.startswith("network error") or exc.reason=="tls_pin_mismatch"
                  else "peer_refused")
            raise _node_refusal(node,"pull",code,exc.reason,now=now,peer_url=peer_url,
                                peer_key_id=None,chain_index=local_summary["chain_index"],
                                head_record_id=local_summary["head_record_id"],
                                evidence=dict(operation="pull",local=local_summary,
                                              peer_status=exc.status,peer_reason=exc.reason)) from exc
        except ValueError as exc:
            raise _node_refusal(node,"pull","peer_unavailable",str(exc),now=now,peer_url=peer_url,
                                peer_key_id=None,chain_index=local_summary["chain_index"],
                                head_record_id=local_summary["head_record_id"]) from exc
        entries=listed.get("entries") if isinstance(listed,dict) else None
        if type(entries) is not list:
            raise _node_refusal(node,"pull","peer_refused","malformed peer list response",now=now,
                                peer_url=peer_url,chain_index=local_summary["chain_index"],
                                head_record_id=local_summary["head_record_id"],
                                evidence=dict(operation="pull",local=local_summary))
        candidates=sorted({item.get("key_id") for item in entries
                           if isinstance(item,dict) and type(item.get("key_id")) is str
                           and KEY_ID_RE.fullmatch(item["key_id"]) and item["key_id"]!=node["key_id"]
                           and item["key_id"] not in retired_keys})
        if len(candidates)>1:
            unknown=[key_id for key_id in candidates if key_id not in node.get("known_keys",{})]
            if len(unknown)==1:
                candidates=unknown
        if len(candidates)!=1:
            raise _node_refusal(node,"pull","peer_key_required",
                                "cannot determine one peer key id from the peer list; pass --peer-key-id or --peer-public-key",
                                now=now,peer_url=peer_url,chain_index=local_summary["chain_index"],
                                head_record_id=local_summary["head_record_id"],
                                evidence=dict(operation="pull",local=local_summary,
                                              candidate_key_ids=candidates))
        peer_key_id=candidates[0]
    if peer_key_id in node["revocations"] or peer_key_id in local_chain_revocations:
        raise _node_refusal(node,"pull","revoked_key","peer key is revoked",now=now,
                            peer_url=peer_url,peer_key_id=peer_key_id,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            revoked_key_id=peer_key_id,
                            evidence=dict(operation="pull",local=local_summary,
                                          blocked_key_id=peer_key_id))
    if peer_key_id in retired_keys:
        entry=node["known_keys"].get(peer_key_id) or {}
        raise _node_refusal(node,"pull","rotated_key",
                            "peer key has been rotated to "+str(entry.get("rotated_to")),
                            now=now,peer_url=peer_url,peer_key_id=peer_key_id,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=dict(operation="pull",local=local_summary,
                                          rotated_key_id=peer_key_id,
                                          rotated_to=entry.get("rotated_to")))
    try:
        fetched=fetch_bundle_record(peer_url,node["private_key"],peer_key_id,timeout=timeout,
                                    pin_file=pin_file,version=version)
    except ShareClientError as exc:
        code=("revoked_key" if exc.reason=="revoked_key"
              else "peer_unavailable" if exc.reason.startswith("network error") or exc.reason=="tls_pin_mismatch"
              else "peer_bundle_missing" if exc.reason in ("bundle_not_found","version_not_found")
              else "peer_refused")
        raise _node_refusal(node,"pull",code,exc.reason,now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=dict(operation="pull",local=local_summary,
                                          peer_status=exc.status,peer_reason=exc.reason)) from exc
    except ValueError as exc:
        raise _node_refusal(node,"pull","peer_unavailable",str(exc),now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"]) from exc
    bundle_bytes=fetched["bundle"]
    actual_digest=sha256_hex(bundle_bytes)
    peer_version=fetched.get("version")
    if fetched.get("bundle_sha256")!=actual_digest or fetched.get("key_id")!=peer_key_id:
        raise _node_refusal(node,"pull","invalid_bundle","peer bundle header mismatch",now=now,
                            peer_url=peer_url,peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=dict(operation="pull",local=local_summary,peer_version=peer_version,
                                          peer_bundle_sha256=actual_digest,header_bundle_sha256=fetched.get("bundle_sha256")))
    peer_discovered=False
    try:
        parsed_records,_manifest=_parse_bundle_records(bundle_bytes)
    except NodeError as exc:
        evidence=dict(operation="pull",local=local_summary,peer_version=peer_version,
                      peer_bundle_sha256=actual_digest,verified=False)
        if peer_material is None:evidence["discovered_key_not_added"]=True
        raise _node_refusal(node,"pull",exc.reason,exc.detail,now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=evidence) from exc
    candidate=None
    if peer_material is None:
        peer_discovered=True
        try:
            candidate=_discover_bundle_signing_identity(bundle_bytes,peer_key_id)
        except NodeError as exc:
            raise _node_refusal(node,"pull",exc.reason,exc.detail,now=now,peer_url=peer_url,
                                peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                                chain_index=local_summary["chain_index"],
                                head_record_id=local_summary["head_record_id"],
                                evidence=dict(operation="pull",local=local_summary,
                                              peer_version=peer_version,
                                              peer_bundle_sha256=actual_digest,verified=False,
                                              discovered_key_not_added=True)) from exc
        peer_public_hex=candidate["public_key"]
    else:
        peer_public_hex=bytes(peer_material["public"]).hex()
    peer_summary=_chain_summary(parsed_records)
    try:
        peer_identity,rotation_context=_peer_identity_from_verified_chain(
            node,parsed_records,peer_key_id,peer_public_hex,
            local_chain_revocations=local_chain_revocations)
    except NodeError as exc:
        proposed_node_id=parsed_records[-1].get("signing_node_id") if parsed_records else None
        evidence=dict(operation="pull",local=local_summary,peer=peer_summary,
                      peer_version=peer_version,peer_bundle_sha256=actual_digest,
                      verified=True,known_keys=node["known_keys"],
                      proposed_key_id=peer_key_id,
                      proposed_public_key=peer_public_hex,
                      proposed_node_id=proposed_node_id)
        if peer_material is None:evidence["discovered_key_not_added"]=True
        raise _node_refusal(node,"pull",exc.reason,exc.detail,now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=evidence) from exc
    try:
        if peer_material is None:
            records,checked,peer_material=_verify_discovered_peer_bundle(bundle_bytes,peer_key_id,candidate)
        else:
            records,checked=_verify_and_extract_peer_bundle(bundle_bytes,peer_key_id,peer_public_path,peer_material)
    except NodeError as exc:
        evidence=dict(operation="pull",local=local_summary,peer_version=peer_version,
                      peer_bundle_sha256=actual_digest,verified=False)
        if peer_material is None:evidence["discovered_key_not_added"]=True
        raise _node_refusal(node,"pull",exc.reason,exc.detail,now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=evidence) from exc
    verified=checked["verified"]
    peer_summary=_chain_summary(records)
    peer_revocations=_revocations_in_records(records)
    if peer_key_id in peer_revocations or node["key_id"] in peer_revocations:
        blocked_key=peer_key_id if peer_key_id in peer_revocations else node["key_id"]
        _apply_revocations_from_records(node,records,now=stamp)
        detail=("peer bundle chain contains a revocation for the peer key"
                if blocked_key==peer_key_id
                else "peer bundle chain contains a revocation for the local node key")
        raise _node_refusal(node,"pull","revoked_key",detail,now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            revoked_key_id=blocked_key,
                            evidence=dict(operation="pull",local=local_summary,peer=peer_summary,
                                          peer_version=peer_version,
                                          peer_bundle_sha256=actual_digest,
                                          revoked_record=peer_revocations[blocked_key]))
    try:
        new_records,disposition,previous_chain_index=_plan_pull_extension(local_records,records)
    except NodeError as exc:
        raise _node_refusal(node,"pull",exc.reason,exc.detail,now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=dict(operation="pull",local=local_summary,peer=peer_summary,
                                          peer_version=peer_version,peer_bundle_sha256=actual_digest)) from exc
    try:
        landed,new_head=_land_peer_records(node,new_records,now=stamp)
    except (NodeError,OSError,ValueError) as exc:
        detail=exc.detail if isinstance(exc,NodeError) else str(exc)
        raise _node_refusal(node,"pull","local_chain_invalid",detail,now=now,peer_url=peer_url,
                            peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            evidence=dict(operation="pull",local=local_summary,peer=peer_summary,
                                          peer_version=peer_version,peer_bundle_sha256=actual_digest)) from exc
    landed_ids=[e._record_id(record) for record in landed]
    revocations_applied=_apply_revocations_from_records(node,landed,now=stamp)
    rotations=rotation_context["rotations"]
    key_rotations=[];key_rotated=False
    if rotations:
        added_any=False
        root=rotation_context.get("root")
        if root is not None and root["key_id"] not in node["known_keys"]:
            if _record_known_key(node,root["key_id"],root["public_key"],root["node_id"],
                                 root["record_id"],root["chain_index"],source="pull",now=stamp):
                added_any=True
        for rotation in rotations:
            added=_record_rotation_key(node,rotation,now=stamp)
            if added:added_any=True
            key_rotations.append(dict(rotation,known_key_added=added))
        known_key_added=added_any;key_rotated=added_any
    else:
        known_key_added=_record_known_key(node,peer_identity["key_id"],peer_identity["public_key"],
                                          peer_identity["node_id"],peer_identity["record_id"],
                                          peer_identity["chain_index"],source="pull",now=stamp)
    known_key_entry=node["known_keys"][peer_identity["key_id"]]
    event=_record_node_event(node["state"],"pull","accepted","accepted",node=node,
                             peer_url=peer_url,peer_key_id=peer_key_id,bundle_sha256=actual_digest,
                             chain_index=new_head["chain_index"],head_record_id=new_head["record_id"],
                             detail="landed "+str(len(landed))+" record(s)",
                             evidence=dict(operation="pull",disposition=disposition,
                                           records_landed=len(landed),record_ids=landed_ids,
                                           local_before=local_summary,peer=peer_summary,
                                           peer_version=peer_version,peer_bundle_sha256=actual_digest,
                                           peer_verified=True,re_attested=True,
                                           peer_discovered=peer_discovered,
                                           known_key=known_key_entry,
                                           known_key_added=known_key_added,
                                           key_rotated=key_rotated,
                                           rotations=key_rotations,
                                           revocations_applied=revocations_applied,
                                           local_key_id=node["key_id"],new_head=new_head),now=stamp)
    return dict(format=NODE_PULL_FORMAT,ok=True,status="accepted",code="accepted",
                state=str(node["state"].resolve()),node_id=node["node_id"],key_id=node["key_id"],
                chain_id=node["chain_id"],peer_url=peer_url,peer_key_id=peer_key_id,
                peer_version=peer_version,peer_bundle_sha256=actual_digest,
                peer_bundle_size=len(bundle_bytes),peer_verified=True,
                peer_chain_status=verified.get("chain_status"),peer_chain_length=len(records),
                peer_signature_algorithm=verified.get("signature_algorithm"),
                peer_signature_key_id=verified.get("key_id"),disposition=disposition,
                records_landed=len(landed),record_ids=landed_ids,
                previous_chain_index=previous_chain_index,chain_length=len(local_records)+len(landed),
                chain_index=new_head["chain_index"],head_record_id=new_head["record_id"],
                head_session_id=new_head["session_id"],head_bundle_sha256=new_head["bundle_sha256"],
                local_signature_algorithm=patch.SIGNATURE_ALGORITHM_ED25519,
                local_key_id=node["key_id"],re_attested=True,peer_discovered=peer_discovered,
                known_key=known_key_entry,known_key_added=known_key_added,
                key_rotated=key_rotated,rotations=key_rotations,
                revocations_applied=revocations_applied,event=event)

def node_push(state,peer_url,bundle_path=None,pin_file=None,timeout=10.0,now=None):
    stamp=int(now if now is not None else time.time())
    node=_load_node_state(state)
    try:
        local_records=_local_chain(node)
    except NodeError as exc:
        raise _node_refusal(node,"push","local_chain_invalid",exc.detail,now=now,
                            peer_url=peer_url,peer_key_id=node["key_id"]) from exc
    local_summary=_chain_summary(local_records)
    local_chain_revocations=_revocations_in_records(local_records)
    if node["key_id"] in node["revocations"] or node["key_id"] in local_chain_revocations:
        raise _node_refusal(node,"push","revoked_key","local node key is revoked",now=now,
                            peer_url=peer_url,peer_key_id=node["key_id"],
                            chain_index=local_summary["chain_index"],
                            head_record_id=local_summary["head_record_id"],
                            revoked_key_id=node["key_id"],
                            evidence=dict(operation="push",local=local_summary))
    public_bytes=node["public_material"]["public"]
    if bundle_path is None:
        try:
            exported=export_local_bundle(node["state"],node["private_key"])
        except (OSError,ValueError,p.ArchiveError) as exc:
            raise _node_refusal(node,"push","invalid_bundle",str(exc),now=now,peer_url=peer_url,
                                peer_key_id=node["key_id"],chain_index=local_summary["chain_index"],
                                head_record_id=local_summary["head_record_id"],
                                evidence=dict(operation="push",local=local_summary)) from exc
        bundle_bytes=exported["bundle"]
        records=local_records
    else:
        path=Path(bundle_path)
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError("bundle file must be a regular file")
            size=path.stat().st_size
            if size<1 or size>MAX_BUNDLE_BYTES:
                raise ValueError("bundle file size invalid")
            bundle_bytes=path.read_bytes()
        except (OSError,ValueError) as exc:
            raise _node_refusal(node,"push","invalid_bundle",str(exc),now=now,peer_url=peer_url,
                                peer_key_id=node["key_id"],
                                evidence=dict(operation="push",bundle_path=str(path))) from exc
        try:
            checked=verify_bundle_for_key(bundle_bytes,node["key_id"],public_bytes)
            records=_extract_records_from_verified_bundle(bundle_bytes,node["key_id"],node["public_material"])
            verified=checked["verified"];head=records[-1]
            if (verified.get("record_id")!=e._record_id(head)
                or verified.get("bundle_sha256")!=head["bundle_sha256"]
                or verified.get("chain_index")!=head["chain_index"]):
                raise NodeError("invalid_bundle","bundle head mismatch")
        except NodeError as exc:
            raise _node_refusal(node,"push","invalid_bundle",exc.detail,now=now,peer_url=peer_url,
                                peer_key_id=node["key_id"],bundle_sha256=sha256_hex(bundle_bytes),
                                evidence=dict(operation="push",bundle_path=str(path),
                                              verified=False)) from exc
        except (ValueError,OSError,TypeError) as exc:
            raise _node_refusal(node,"push","invalid_bundle",str(exc),now=now,peer_url=peer_url,
                                peer_key_id=node["key_id"],bundle_sha256=sha256_hex(bundle_bytes),
                                evidence=dict(operation="push",bundle_path=str(path),
                                              verified=False)) from exc
    if not records:
        raise _node_refusal(node,"push","invalid_bundle","bundle contains no records",now=now,
                            peer_url=peer_url,peer_key_id=node["key_id"],
                            evidence=dict(operation="push",local=local_summary))
    bundle_head=records[-1]
    digest=sha256_hex(bundle_bytes)
    bundle_size=len(bundle_bytes)
    bundle_summary=_chain_summary(records)
    try:
        entries=_list_peer_entries(peer_url,node["private_key"],node["key_id"],pin_file,timeout)
    except ShareClientError as exc:
        code=("revoked_key" if exc.reason=="revoked_key"
              else "peer_unavailable" if exc.reason.startswith("network error") or exc.reason=="tls_pin_mismatch"
              else "peer_refused")
        raise _node_refusal(node,"push",code,exc.reason,now=now,peer_url=peer_url,
                            peer_key_id=node["key_id"],bundle_sha256=digest,
                            chain_index=bundle_head["chain_index"],
                            head_record_id=e._record_id(bundle_head),
                            evidence=dict(operation="push",local=bundle_summary,
                                          peer_status=exc.status,peer_reason=exc.reason)) from exc
    except ValueError as exc:
        raise _node_refusal(node,"push","peer_unavailable",str(exc),now=now,peer_url=peer_url,
                            peer_key_id=node["key_id"],bundle_sha256=digest,
                            chain_index=bundle_head["chain_index"],
                            head_record_id=e._record_id(bundle_head)) from exc
    for entry in entries:
        if entry.get("bundle_sha256")==digest:
            version=entry.get("version")
            raise _node_refusal(node,"push","duplicate_bundle",
                                "peer already holds this bundle at version "+str(version),now=now,
                                peer_url=peer_url,peer_key_id=node["key_id"],bundle_sha256=digest,
                                chain_index=bundle_head["chain_index"],
                                head_record_id=e._record_id(bundle_head),
                                evidence=dict(operation="push",local=bundle_summary,
                                              duplicate_reason="digest",duplicate_version=version,
                                              peer_bundle_sha256=digest))
    if entries:
        latest=max(entries,key=lambda item:item.get("version") if type(item.get("version")) is int else 0)
        latest_version=latest.get("version")
        if type(latest_version) is not int:
            raise _node_refusal(node,"push","peer_refused","malformed peer list entry",now=now,
                                peer_url=peer_url,peer_key_id=node["key_id"],bundle_sha256=digest,
                                chain_index=bundle_head["chain_index"],
                                head_record_id=e._record_id(bundle_head),
                                evidence=dict(operation="push",local=bundle_summary))
        try:
            peer_fetched=fetch_bundle_record(peer_url,node["private_key"],node["key_id"],
                                             timeout=timeout,pin_file=pin_file,version=latest_version)
        except ShareClientError as exc:
            if exc.reason not in ("bundle_not_found","version_not_found"):
                code=("revoked_key" if exc.reason=="revoked_key"
                      else "peer_unavailable" if exc.reason.startswith("network error") or exc.reason=="tls_pin_mismatch"
                      else "peer_refused")
                raise _node_refusal(node,"push",code,exc.reason,now=now,peer_url=peer_url,
                                    peer_key_id=node["key_id"],bundle_sha256=digest,
                                    chain_index=bundle_head["chain_index"],
                                    head_record_id=e._record_id(bundle_head),
                                    evidence=dict(operation="push",local=bundle_summary,
                                                  peer_version=latest_version,peer_reason=exc.reason)) from exc
            peer_fetched=None
        if peer_fetched is not None:
            peer_bytes=peer_fetched["bundle"]
            duplicate=None
            if sha256_hex(peer_bytes)==digest:
                duplicate="digest"
            else:
                try:
                    peer_checked=verify_bundle_for_key(peer_bytes,node["key_id"],public_bytes)
                    peer_records=_extract_records_from_verified_bundle(peer_bytes,node["key_id"],
                                                                        node["public_material"])
                    peer_head=peer_records[-1]
                    peer_verified=peer_checked["verified"]
                    if (peer_verified.get("record_id")==e._record_id(peer_head)
                        and peer_verified.get("bundle_sha256")==peer_head["bundle_sha256"]
                        and peer_verified.get("chain_index")==peer_head["chain_index"]):
                        if any(e._record_id(record)==e._record_id(bundle_head)
                               and record["bundle_sha256"]==bundle_head["bundle_sha256"]
                               for record in peer_records):
                            duplicate="chain_head"
                except (ValueError,NodeError,OSError,TypeError):
                    duplicate=None
            if duplicate is not None:
                raise _node_refusal(node,"push","duplicate_bundle",
                                    "peer already holds this chain at version "+str(latest_version),now=now,
                                    peer_url=peer_url,peer_key_id=node["key_id"],bundle_sha256=digest,
                                    chain_index=bundle_head["chain_index"],
                                    head_record_id=e._record_id(bundle_head),
                                    evidence=dict(operation="push",local=bundle_summary,
                                                  duplicate_reason=duplicate,
                                                  duplicate_version=latest_version,
                                                  peer_head_record_id=e._record_id(peer_head) if "peer_head" in locals() else None,
                                                  peer_bundle_sha256=sha256_hex(peer_bytes)))
    try:
        published=publish_bundle(peer_url,node["private_key"],bundle_bytes,
                                 timeout=timeout,pin_file=pin_file)
    except ShareClientError as exc:
        code=("revoked_key" if exc.reason=="revoked_key"
              else "invalid_bundle" if exc.reason=="invalid_evidence_chain"
              else "peer_unavailable" if exc.reason.startswith("network error") or exc.reason=="tls_pin_mismatch"
              else "peer_refused")
        detail=exc.reason
        if isinstance(exc.response,dict) and exc.response.get("detail"):
            detail=exc.reason+": "+str(exc.response["detail"])
        raise _node_refusal(node,"push",code,detail,now=now,peer_url=peer_url,
                            peer_key_id=node["key_id"],bundle_sha256=digest,
                            chain_index=bundle_head["chain_index"],
                            head_record_id=e._record_id(bundle_head),
                            evidence=dict(operation="push",local=bundle_summary,
                                          peer_status=exc.status,peer_reason=exc.reason)) from exc
    except ValueError as exc:
        raise _node_refusal(node,"push","peer_unavailable",str(exc),now=now,peer_url=peer_url,
                            peer_key_id=node["key_id"],bundle_sha256=digest,
                            chain_index=bundle_head["chain_index"],
                            head_record_id=e._record_id(bundle_head)) from exc
    if (type(published) is not dict or published.get("key_id")!=node["key_id"]
        or published.get("bundle_sha256")!=digest):
        raise _node_refusal(node,"push","peer_refused","peer accepted an unexpected bundle",now=now,
                            peer_url=peer_url,peer_key_id=node["key_id"],bundle_sha256=digest,
                            chain_index=bundle_head["chain_index"],
                            head_record_id=e._record_id(bundle_head),
                            evidence=dict(operation="push",local=bundle_summary,
                                          peer_response=published))
    version=published.get("version")
    event=_record_node_event(node["state"],"push","accepted","accepted",node=node,
                             peer_url=peer_url,peer_key_id=node["key_id"],bundle_sha256=digest,
                             chain_index=bundle_head["chain_index"],
                             head_record_id=e._record_id(bundle_head),
                             detail="pushed bundle version "+str(version),
                             evidence=dict(operation="push",version=version,bundle_sha256=digest,
                                           bundle_size=bundle_size,local=bundle_summary,
                                           peer_key_id=node["key_id"],peer_version=version,
                                           peer_bundle_sha256=published.get("bundle_sha256"),
                                           local_key_id=node["key_id"]),now=stamp)
    return dict(format=NODE_PUSH_FORMAT,ok=True,status="accepted",code="accepted",
                state=str(node["state"].resolve()),node_id=node["node_id"],key_id=node["key_id"],
                chain_id=node["chain_id"],peer_url=peer_url,bundle_sha256=digest,
                bundle_size=bundle_size,head_record_id=e._record_id(bundle_head),
                head_bundle_sha256=bundle_head["bundle_sha256"],
                chain_index=bundle_head["chain_index"],record_count=len(records),
                local_verified=True,signature_algorithm=patch.SIGNATURE_ALGORITHM_ED25519,
                peer_key_id=node["key_id"],peer_version=version,
                peer_bundle_sha256=published.get("bundle_sha256"),
                peer_status=published.get("status"),event=event)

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
            if len(entries)>=self.max_entries:
                if changed:
                    self._save_locked(data)
                return False
            expires_at=max(int(now),int(timestamp))+self.window+1
            entries[token]=dict(key_id=key_id,nonce=nonce,timestamp=int(timestamp),
                                expires_at=int(expires_at))
            self._save_locked(data)
            return True

class BundleStore:
    """Locked versioned bundle history under bundles/<key_id>/."""
    def __init__(self,bundle_dir):
        self.dir=Path(bundle_dir)
        self.lock_path=self.dir/STORE_LOCK_NAME
        if self.lock_path.is_symlink() or (self.lock_path.exists() and not self.lock_path.is_file()):
            raise ValueError("invalid bundle store lock path")
        self._thread_lock=threading.Lock()

    @contextlib.contextmanager
    def _locked(self):
        with self._thread_lock:
            if self.lock_path.is_symlink() or (self.lock_path.exists() and not self.lock_path.is_file()):
                raise ValueError("invalid bundle store lock path")
            fd=os.open(self.lock_path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX)
                yield
            finally:
                try:fcntl.flock(fd,fcntl.LOCK_UN)
                finally:os.close(fd)

    def _key_dir(self,key_id):
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
            raise ValueError("invalid key id")
        key_dir=self.dir/key_id
        if key_dir.is_symlink() or (key_dir.exists() and not key_dir.is_dir()):
            raise ValueError("invalid bundle key directory")
        return key_dir

    def _bundle_name(self,version):
        return f"v{version:06d}.bundle"

    def _empty_index(self,key_id):
        return dict(format=HISTORY_FORMAT,key_id=key_id,next_version=1,versions=[])

    def _load_index_locked(self,key_id):
        key_dir=self._key_dir(key_id)
        index_path=key_dir/INDEX_NAME
        if not index_path.exists():
            return self._empty_index(key_id)
        if index_path.is_symlink() or not index_path.is_file():
            raise ValueError("invalid bundle index")
        try:raw=index_path.read_bytes()
        except OSError as exc:
            raise ValueError("bundle index unreadable") from exc
        if len(raw)>1024*1024:
            raise ValueError("bundle index too large")
        try:data=json.loads(raw.decode("utf-8"))
        except (ValueError,UnicodeDecodeError) as exc:
            raise ValueError("bundle index malformed") from exc
        if (type(data) is not dict or data.get("format")!=HISTORY_FORMAT
            or data.get("key_id")!=key_id
            or type(data.get("next_version")) is not int or data.get("next_version")<1
            or type(data.get("versions")) is not list):
            raise ValueError("bundle index malformed")
        versions=[];seen=set()
        for item in data["versions"]:
            if type(item) is not dict:
                raise ValueError("bundle index malformed")
            version=item.get("version");key=item.get("key_id")
            digest=item.get("bundle_sha256");algorithm=item.get("signature_algorithm")
            size=item.get("size");published_at=item.get("published_at")
            if (type(version) is not int or version<1 or version in seen or version>=data["next_version"]
                or key!=key_id
                or type(digest) is not str or not KEY_ID_RE.fullmatch(digest)
                or type(algorithm) is not str or not algorithm
                or type(size) is not int or not 1<=size<=MAX_BUNDLE_BYTES
                or type(published_at) is not int):
                raise ValueError("bundle index malformed")
            seen.add(version)
            versions.append(dict(version=version,key_id=key_id,bundle_sha256=digest,
                                 signature_algorithm=algorithm,size=size,published_at=published_at))
        versions.sort(key=lambda item:item["version"])
        return dict(format=HISTORY_FORMAT,key_id=key_id,
                    next_version=data["next_version"],versions=versions)

    def _write_atomic_locked(self,directory,target,data):
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise OSError("invalid bundle storage path")
        fd,name=tempfile.mkstemp(dir=directory,prefix=".bundle-")
        try:
            os.fchmod(fd,0o600)
            with os.fdopen(fd,"wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name,target)
        finally:
            Path(name).unlink(missing_ok=True)

    def _save_index_locked(self,key_id,index):
        key_dir=self._key_dir(key_id)
        if not key_dir.exists():
            key_dir.mkdir(mode=0o700,exist_ok=True)
        data=(canonical(index)+"\n").encode("utf-8")
        self._write_atomic_locked(key_dir,key_dir/INDEX_NAME,data)

    def publish(self,key_id,bundle_bytes,signature_algorithm,published_at):
        if type(bundle_bytes) is not bytes or not bundle_bytes or len(bundle_bytes)>MAX_BUNDLE_BYTES:
            raise ValueError("invalid bundle")
        if signature_algorithm!=patch.SIGNATURE_ALGORITHM_ED25519:
            raise ValueError("unsupported signature algorithm")
        if type(published_at) is not int:
            raise ValueError("invalid publish time")
        with self._locked():
            key_dir=self._key_dir(key_id)
            index=self._load_index_locked(key_id)
            version=index["next_version"]
            if not key_dir.exists():
                key_dir.mkdir(mode=0o700,exist_ok=True)
            target=key_dir/self._bundle_name(version)
            if target.exists() or target.is_symlink():
                raise OSError("bundle version path already exists")
            entry=dict(version=version,key_id=key_id,
                       bundle_sha256=sha256_hex(bundle_bytes),
                       signature_algorithm=signature_algorithm,
                       size=len(bundle_bytes),published_at=published_at)
            try:
                self._write_atomic_locked(key_dir,target,bundle_bytes)
                index["versions"].append(entry)
                index["next_version"]=version+1
                self._save_index_locked(key_id,index)
            except Exception:
                try:target.unlink(missing_ok=True)
                except OSError:pass
                raise
            return dict(entry)

    def load(self,key_id,version=None):
        if version is not None and (type(version) is not int or version<1):
            raise _Refused(400,"malformed_version")
        with self._locked():
            index=self._load_index_locked(key_id)
            versions=index["versions"]
            if not versions:
                raise _Refused(404,"bundle_not_found")
            if version is None:
                entry=versions[-1]
            else:
                entry=next((item for item in versions if item["version"]==version),None)
                if entry is None:
                    raise _Refused(404,"version_not_found")
            target=self._key_dir(key_id)/self._bundle_name(entry["version"])
            if target.is_symlink() or not target.is_file():
                raise _Refused(404,"bundle_not_found")
            try:data=target.read_bytes()
            except OSError as exc:
                raise OSError("stored bundle unreadable") from exc
            if len(data)!=entry["size"] or sha256_hex(data)!=entry["bundle_sha256"]:
                raise OSError("stored bundle digest mismatch")
            return data,dict(entry)

    def _list_entries_locked(self,key_id=None):
        entries=[]
        try:children=sorted(self.dir.iterdir(),key=lambda path:path.name)
        except OSError as exc:
            raise OSError("bundle store unreadable") from exc
        for child in children:
            if not KEY_ID_RE.fullmatch(child.name) or child.is_symlink() or not child.is_dir():
                continue
            if key_id is not None and child.name!=key_id:continue
            index=self._load_index_locked(child.name)
            entries.extend(dict(item) for item in index["versions"])
        entries.sort(key=lambda item:(item["key_id"],item["version"]))
        return entries

    def list_entries(self):
        with self._locked():
            return self._list_entries_locked()

    def _validate_complete_key_locked(self,key_id):
        key_dir=self._key_dir(key_id)
        if not key_dir.exists():return None
        index_path=key_dir/INDEX_NAME
        if index_path.is_symlink() or not index_path.is_file():
            raise ValueError("half-migrated bundle store for key "+key_id+": missing index")
        try:index=self._load_index_locked(key_id)
        except (OSError,ValueError) as exc:
            raise ValueError("half-migrated bundle store for key "+key_id+": "+str(exc)) from exc
        expected={self._bundle_name(item["version"]) for item in index["versions"]}
        try:children=sorted(key_dir.iterdir(),key=lambda path:path.name)
        except OSError as exc:
            raise ValueError("half-migrated bundle store for key "+key_id+": unreadable key directory") from exc
        for child in children:
            if child.name==INDEX_NAME:continue
            if child.name not in expected:
                raise ValueError("half-migrated bundle store for key "+key_id+": unexpected file "+child.name)
        for item in index["versions"]:
            target=key_dir/self._bundle_name(item["version"])
            if target.is_symlink() or not target.is_file():
                raise ValueError("half-migrated bundle store for key "+key_id+": missing version file "+str(item["version"]))
            try:raw=target.read_bytes()
            except OSError as exc:
                raise ValueError("half-migrated bundle store for key "+key_id+": unreadable version file") from exc
            if len(raw)!=item["size"] or sha256_hex(raw)!=item["bundle_sha256"]:
                raise ValueError("half-migrated bundle store for key "+key_id+": version digest mismatch "+str(item["version"]))
        return index

    def validate_key_history(self,key_id):
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
            raise ValueError("invalid key id")
        with self._locked():
            self._validate_complete_key_locked(key_id)
            return True

    def _encode_cursor(self,payload):
        raw=canonical(payload).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    def _decode_cursor(self,cursor):
        if type(cursor) is not str or not cursor or len(cursor)>1024*1024:
            raise ValueError("invalid cursor")
        padded=cursor+"="*((4-len(cursor)%4)%4)
        try:
            raw=base64.b64decode(padded.encode("ascii"),altchars=b"-_",validate=True)
            data=json.loads(raw.decode("utf-8"))
        except (ValueError,UnicodeError,binascii.Error) as exc:
            raise ValueError("invalid cursor") from exc
        if type(data) is not dict or data.get("format")!=CURSOR_FORMAT:
            raise ValueError("invalid cursor")
        after=data.get("after");snapshot=data.get("snapshot");key_filter=data.get("key_id")
        if (type(after) is not list or len(after)!=2 or type(after[0]) is not str
            or not KEY_ID_RE.fullmatch(after[0]) or type(after[1]) is not int
            or isinstance(after[1],bool) or after[1]<1):
            raise ValueError("invalid cursor")
        if key_filter is not None and (type(key_filter) is not str or not KEY_ID_RE.fullmatch(key_filter)):
            raise ValueError("invalid cursor")
        if type(snapshot) is not dict or len(snapshot)>100000:
            raise ValueError("invalid cursor")
        clean={}
        for kid,version in snapshot.items():
            if (type(kid) is not str or not KEY_ID_RE.fullmatch(kid)
                or type(version) is not int or isinstance(version,bool) or version<1):
                raise ValueError("invalid cursor")
            clean[kid]=version
        return dict(format=CURSOR_FORMAT,after=[after[0],after[1]],snapshot=clean,key_id=key_filter)

    def list(self,key_id=None,limit=None,page_size=None,cursor=None):
        """Return one stable page of bundle entries in (key_id, version) order."""
        if key_id is not None and (type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id)):
            raise ValueError("invalid key id")
        for name,value in (("limit",limit),("page_size",page_size)):
            if value is not None and (type(value) is not int or isinstance(value,bool)
                                      or not 1<=value<=MAX_PAGE_SIZE):
                raise ValueError("invalid page size")
        if limit is not None and page_size is not None and limit!=page_size:
            raise ValueError("limit and page_size conflict")
        size=limit if limit is not None else page_size if page_size is not None else DEFAULT_PAGE_SIZE
        with self._locked():
            current=self._list_entries_locked(key_id)
            if cursor is None:
                snapshot={}
                for item in current:
                    snapshot[item["key_id"]]=max(snapshot.get(item["key_id"],0),item["version"])
                after=None
            else:
                state=self._decode_cursor(cursor)
                if state["key_id"]!=key_id:
                    raise ValueError("cursor does not match key filter")
                snapshot=state["snapshot"];after=(state["after"][0],state["after"][1])
            filtered=[]
            for item in current:
                if item["key_id"] not in snapshot:continue
                if item["version"]>snapshot[item["key_id"]]:continue
                if after is not None and (item["key_id"],item["version"])<=after:continue
                filtered.append(item)
            page=filtered[:size]
            has_more=len(filtered)>len(page)
            next_cursor=None
            if has_more and page:
                next_cursor=self._encode_cursor(dict(format=CURSOR_FORMAT,key_id=key_id,
                                                     after=[page[-1]["key_id"],page[-1]["version"]],
                                                     snapshot=snapshot))
            return dict(format=HISTORY_FORMAT,key_id=key_id,entries=[dict(item) for item in page],
                        count=len(page),page_size=size,has_more=has_more,next_cursor=next_cursor)

    def delete_version(self,key_id,version):
        return self.delete(key_id,version=version)

    def delete(self,key_id,version=None):
        if version is not None and (type(version) is not int or isinstance(version,bool) or version<1):
            raise ValueError("invalid bundle version")
        with self._locked():
            key_dir=self._key_dir(key_id)
            index_path=key_dir/INDEX_NAME
            if not index_path.exists():
                if version is not None:raise _Refused(404,"version_not_found")
                return 0
            index=self._load_index_locked(key_id)
            versions=index["versions"]
            if version is not None:
                target_entry=next((item for item in versions if item["version"]==version),None)
                if target_entry is None:raise _Refused(404,"version_not_found")
                target=key_dir/self._bundle_name(version)
                if target.is_symlink() or (target.exists() and not target.is_file()):
                    raise ValueError("invalid bundle storage path")
                target.unlink(missing_ok=True)
                index["versions"]=[item for item in versions if item["version"]!=version]
                self._save_index_locked(key_id,index)
                return 1
            count=len(versions)
            for entry in versions:
                target=key_dir/self._bundle_name(entry["version"])
                if target.is_symlink() or (target.exists() and not target.is_file()):
                    raise ValueError("invalid bundle storage path")
                target.unlink(missing_ok=True)
            index["versions"]=[]
            self._save_index_locked(key_id,index)
            return count

    def prune(self,key_id=None,keep=None,older_than=None,referenced=None,now=None,
              max_versions=None,max_age_seconds=None,protected_versions=None):
        """Prune old versions, always keeping the newest and refusing referenced versions."""
        if keep is None and max_versions is not None:keep=max_versions
        if older_than is None and max_age_seconds is not None:older_than=max_age_seconds
        if keep is None and older_than is None:
            raise ValueError("prune requires keep or older_than")
        if keep is not None and (type(keep) is not int or isinstance(keep,bool) or keep<0):
            raise ValueError("invalid prune keep count")
        if older_than is not None and (isinstance(older_than,bool)
            or not isinstance(older_than,(int,float)) or not math.isfinite(float(older_than))
            or older_than<0):
            raise ValueError("invalid prune age limit")
        if now is None:now=int(time.time())
        if isinstance(now,bool) or not isinstance(now,(int,float)) or not math.isfinite(float(now)):
            raise ValueError("invalid prune now")
        if key_id is not None and (type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id)):
            raise ValueError("invalid key id")
        explicit=set()
        for value in (referenced,protected_versions):
            if value is None:continue
            if isinstance(value,dict):items=list(value.keys())
            elif isinstance(value,(str,int)):items=[value]
            else:
                try:items=list(value)
                except TypeError:items=[value]
            for item in items:
                if type(item) is int:explicit.add(("version",item))
                elif type(item) is str:
                    if re.fullmatch(r"[0-9]+",item):explicit.add(("version",int(item)))
                    else:explicit.add(("token",item))
                else:raise ValueError("invalid prune reference")
        with self._locked():
            if key_id is not None:
                keys=[key_id] if self._key_dir(key_id).exists() else []
            else:
                try:children=sorted(self.dir.iterdir(),key=lambda path:path.name)
                except OSError as exc:
                    raise OSError("bundle store unreadable") from exc
                keys=[child.name for child in children
                      if KEY_ID_RE.fullmatch(child.name) and not child.is_symlink() and child.is_dir()]
            plans=[]
            for kid in keys:
                index=self._validate_complete_key_locked(kid)
                if index is None:continue
                versions=index["versions"]
                if not versions:
                    plans.append((kid,index,[],versions));continue
                key_dir=self._key_dir(kid)
                newest=versions[-1]
                keep_n=1 if keep is not None and keep<1 else keep
                keep_versions={item["version"] for item in versions[-keep_n:]} if keep is not None else set()
                candidates=[]
                for item in versions:
                    if item["version"]==newest["version"]:continue
                    outside=keep is not None and item["version"] not in keep_versions
                    too_old=older_than is not None and (now-item["published_at"])>older_than
                    if outside or too_old:candidates.append(item)
                protected=[]
                if candidates:
                    for item in candidates:
                        if (("version",item["version"]) in explicit
                            or ("token",item["bundle_sha256"]) in explicit
                            or ("token",item["key_id"]) in explicit):
                            protected.append(item["version"])
                if protected:
                    protected=sorted(set(protected))
                    raise ValueError("cannot prune referenced bundle version(s): "+
                                     ",".join(str(version) for version in protected))
                plans.append((kid,index,candidates,versions))
            deleted={(kid,item["version"]) for kid,index,candidates,versions in plans
                     for item in candidates}
            candidate_digests={}
            for kid,index,candidates,versions in plans:
                for item in candidates:
                    candidate_digests[item["bundle_sha256"]]=item["version"]
            if candidate_digests:
                protected=[]
                remaining_entries=[]
                for kid,index,candidates,versions in plans:
                    remaining_entries.extend(dict(item) for item in versions
                                             if (kid,item["version"]) not in deleted)
                selected={kid for kid,index,candidates,versions in plans}
                all_entries=self._list_entries_locked()
                for item in all_entries:
                    if item["key_id"] in selected:continue
                    remaining_entries.append(dict(item))
                for entry in remaining_entries:
                    target=self.dir/entry["key_id"]/self._bundle_name(entry["version"])
                    try:raw=target.read_bytes()
                    except OSError:continue
                    tokens=_bundle_reference_tokens(raw)
                    for digest,candidate_version in candidate_digests.items():
                        if digest in tokens and candidate_version not in protected:
                            protected.append(candidate_version)
                try:children=sorted(self.dir.iterdir(),key=lambda path:path.name)
                except OSError as exc:
                    raise OSError("bundle store unreadable") from exc
                for child in children:
                    if not child.name.endswith(".bundle") or child.is_symlink() or not child.is_file():
                        continue
                    if not KEY_ID_RE.fullmatch(child.name[:-len(".bundle")]):continue
                    try:raw=child.read_bytes()
                    except OSError:continue
                    tokens=_bundle_reference_tokens(raw)
                    for digest,candidate_version in candidate_digests.items():
                        if digest in tokens and candidate_version not in protected:
                            protected.append(candidate_version)
                if protected:
                    protected=sorted(set(protected))
                    raise ValueError("cannot prune referenced bundle version(s): "+
                                     ",".join(str(version) for version in protected))
            removed=[];kept=[]
            for kid,index,candidates,versions in plans:
                if candidates:
                    key_dir=self._key_dir(kid)
                    candidate_versions={item["version"] for item in candidates}
                    for item in candidates:
                        target=key_dir/self._bundle_name(item["version"])
                        if target.is_symlink() or (target.exists() and not target.is_file()):
                            raise ValueError("invalid bundle storage path")
                        target.unlink(missing_ok=True)
                    index["versions"]=[item for item in versions
                                       if item["version"] not in candidate_versions]
                    self._save_index_locked(kid,index)
                    removed.extend(dict(item) for item in candidates)
                kept.extend(dict(item) for item in index["versions"])
            result=dict(format=PRUNE_FORMAT,key_id=key_id,removed=removed,kept=kept,
                        removed_count=len(removed),kept_count=len(kept))
            if key_id is not None:
                result["removed_versions"]=[item["version"] for item in removed]
                result["kept_versions"]=[item["version"] for item in kept]
            else:
                result["removed_versions"]=[dict(key_id=item["key_id"],version=item["version"])
                                            for item in removed]
                result["kept_versions"]=[dict(key_id=item["key_id"],version=item["version"])
                                         for item in kept]
            return result

    def migrate_legacy(self):
        """Move legacy <key-id>.bundle files into versioned history; refuse partial state."""
        with self._locked():
            try:children=sorted(self.dir.iterdir(),key=lambda path:path.name)
            except OSError as exc:
                raise OSError("bundle store unreadable") from exc
            legacy={};dirs={}
            for child in children:
                name=child.name
                if name==STORE_LOCK_NAME:continue
                if name.startswith("."):
                    raise ValueError("half-migrated bundle store: leftover temporary path "+name)
                if name.endswith(".bundle"):
                    stem=name[:-len(".bundle")]
                    if not KEY_ID_RE.fullmatch(stem) or child.is_symlink() or not child.is_file():
                        raise ValueError("invalid legacy bundle path: "+name)
                    legacy[stem]=child
                elif KEY_ID_RE.fullmatch(name):
                    if child.is_symlink() or not child.is_dir():
                        raise ValueError("invalid bundle key path: "+name)
                    dirs[name]=child
            conflict=sorted(set(legacy)&set(dirs))
            if conflict:
                raise ValueError("half-migrated bundle store for key "+conflict[0]+
                                 ": legacy and versioned layouts both exist")
            for kid in sorted(dirs):
                self._validate_complete_key_locked(kid)
            plans=[]
            for kid in sorted(legacy):
                path=legacy[kid]
                try:raw=path.read_bytes()
                except OSError as exc:
                    raise ValueError("legacy bundle unreadable for key "+kid) from exc
                if not raw or len(raw)>MAX_BUNDLE_BYTES:
                    raise ValueError("invalid legacy bundle size for key "+kid)
                try:published_at=int(path.stat().st_mtime)
                except OSError:published_at=int(time.time())
                plans.append((kid,path,raw,max(0,published_at)))
            migrated=[]
            for kid,path,raw,published_at in plans:
                key_dir=self.dir/kid
                if key_dir.exists() or key_dir.is_symlink():
                    raise ValueError("half-migrated bundle store for key "+kid)
                entry=dict(version=1,key_id=kid,bundle_sha256=sha256_hex(raw),
                           signature_algorithm=patch.SIGNATURE_ALGORITHM_ED25519,
                           size=len(raw),published_at=published_at)
                index=dict(format=HISTORY_FORMAT,key_id=kid,next_version=2,versions=[entry])
                temp_dir=Path(tempfile.mkdtemp(dir=self.dir,prefix=".migrate-"))
                try:
                    os.chmod(temp_dir,0o700)
                    self._write_atomic_locked(temp_dir,temp_dir/self._bundle_name(1),raw)
                    self._write_atomic_locked(temp_dir,temp_dir/INDEX_NAME,
                                              (canonical(index)+"\n").encode("utf-8"))
                    if key_dir.exists() or key_dir.is_symlink():
                        raise ValueError("half-migrated bundle store for key "+kid)
                    os.replace(temp_dir,key_dir)
                    try:
                        path.unlink()
                    except OSError:
                        shutil.rmtree(key_dir,ignore_errors=True)
                        raise
                except Exception:
                    if temp_dir.exists() and temp_dir.is_dir() and not temp_dir.is_symlink():
                        shutil.rmtree(temp_dir,ignore_errors=True)
                    raise
                migrated.append(entry)
            return dict(format=MIGRATION_FORMAT,migrated=[dict(item) for item in migrated],
                        migrated_count=len(migrated),keys=[item["key_id"] for item in migrated],
                        skipped_keys=sorted(dirs),legacy_remaining=sorted(legacy.keys() - {item["key_id"] for item in migrated}))

    def migrate(self):
        return self.migrate_legacy()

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
        def do_DELETE(self):
            self._dispatch("DELETE")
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
            event="request";target_key_id=None;fetch_version=None;delete_version=None;list_opts=None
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
                query=parsed.query
                if parsed.fragment:
                    raise _Refused(404,"route_not_found")
                request_path=path+("?"+query if query else "")
                if method=="POST" and path=="/publish":
                    event="publish"
                    if query:
                        raise _Refused(404,"route_not_found")
                elif method=="POST" and path=="/prune":
                    event="prune"
                    if query:
                        raise _Refused(404,"route_not_found")
                elif method=="POST" and path=="/migrate":
                    event="migrate"
                    if query:
                        raise _Refused(404,"route_not_found")
                elif method=="GET" and path=="/list":
                    event="list"
                    if query:
                        pairs=parse_qsl(query,keep_blank_values=True)
                        opts={}
                        for key,value in pairs:
                            if key not in ("key_id","page_size","cursor") or key in opts:
                                raise _Refused(400,"malformed_list_query",
                                               detail="invalid or duplicate query key: "+key)
                            opts[key]=value
                        if "key_id" in opts and not KEY_ID_RE.fullmatch(opts["key_id"]):
                            raise _Refused(400,"malformed_key_id")
                        page_size_value=None
                        if "page_size" in opts:
                            raw_page=opts["page_size"]
                            if (not re.fullmatch(r"[1-9][0-9]*",raw_page)
                                or len(raw_page)>18):
                                raise _Refused(400,"malformed_page_size",
                                               detail="page_size must be a positive integer")
                            try:page_size_value=int(raw_page)
                            except ValueError as exc:
                                raise _Refused(400,"malformed_page_size",
                                               detail="page_size must be a positive integer") from exc
                            if page_size_value>MAX_PAGE_SIZE:
                                raise _Refused(400,"malformed_page_size",
                                               detail="page_size exceeds maximum")
                        if "cursor" in opts and not opts["cursor"]:
                            raise _Refused(400,"invalid_cursor",detail="invalid cursor")
                        list_opts=dict(key_id=opts.get("key_id"),
                                       page_size=page_size_value,
                                       cursor=opts.get("cursor"))
                elif method=="GET" and path.startswith("/bundle/"):
                    event="fetch"
                    target=path[len("/bundle/"):]
                    if not KEY_ID_RE.fullmatch(target):
                        raise _Refused(404,"route_not_found")
                    target_key_id=target
                    if query:
                        pairs=parse_qsl(query,keep_blank_values=True)
                        if (len(pairs)!=1 or pairs[0][0]!="version"
                            or not re.fullmatch(r"[1-9][0-9]*",pairs[0][1])
                            or len(pairs[0][1])>18):
                            raise _Refused(400,"malformed_version")
                        try:fetch_version=int(pairs[0][1])
                        except ValueError as exc:
                            raise _Refused(400,"malformed_version") from exc
                elif method=="DELETE" and path.startswith("/bundle/"):
                    target=path[len("/bundle/"):]
                    if not KEY_ID_RE.fullmatch(target):
                        raise _Refused(404,"route_not_found")
                    target_key_id=target
                    if query:
                        pairs=parse_qsl(query,keep_blank_values=True)
                        if (len(pairs)!=1 or pairs[0][0]!="version"
                            or not re.fullmatch(r"[1-9][0-9]*",pairs[0][1])
                            or len(pairs[0][1])>18):
                            raise _Refused(400,"malformed_version")
                        try:delete_version=int(pairs[0][1])
                        except ValueError as exc:
                            raise _Refused(400,"malformed_version") from exc
                        event="delete_version"
                    else:
                        event="delete"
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
                if not re.fullmatch(r"[0-9]+",timestamp_raw) or len(timestamp_raw)>18:
                    raise _Refused(400,"malformed_timestamp")
                try:timestamp=int(timestamp_raw)
                except ValueError as exc:
                    raise _Refused(400,"malformed_timestamp") from exc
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
                try:
                    share._refresh_allowed_keys()
                    share._require_node_integrity()
                except (NodeError,OSError,ValueError) as exc:
                    raise _Refused(500,"invalid_node_state",detail=str(exc)[:300]) from exc
                public=share.allowed_keys.get(key_id)
                if public is None:
                    raise _Refused(403,"unknown_public_key")
                try:
                    revoked=share.revoked_key_ids()
                except (NodeError,OSError,ValueError) as exc:
                    raise _Refused(500,"invalid_node_state",detail=str(exc)[:300]) from exc
                if key_id in revoked:
                    raise _Refused(403,"revoked_key",
                                   detail="request signed by a revoked node key")
                try:
                    retired=share.retired_key_ids()
                except (NodeError,OSError,ValueError) as exc:
                    raise _Refused(500,"invalid_node_state",detail=str(exc)[:300]) from exc
                if key_id in retired:
                    raise _Refused(403,"rotated_key",
                                   detail="request signed by a rotated node key")
                if event=="fetch" and target_key_id in revoked:
                    raise _Refused(403,"revoked_key",detail="target bundle key is revoked")
                if event=="fetch" and target_key_id in retired:
                    raise _Refused(403,"rotated_key",detail="target bundle key is rotated")
                now=int(share.now())
                if timestamp<now-share.timestamp_window:
                    raise _Refused(401,"stale_timestamp")
                if timestamp>now+share.timestamp_window:
                    raise _Refused(401,"future_timestamp")
                content_length_raw=self.headers.get("Content-Length")
                if content_length_raw is None:
                    length=0
                else:
                    stripped_length=content_length_raw.strip()
                    if not re.fullmatch(r"[0-9]+",stripped_length):
                        raise _Refused(400,"malformed_content_length")
                    if len(stripped_length)>18:
                        raise _Refused(413,"bundle_too_large",
                                       detail="request body exceeds limit")
                    try:length=int(stripped_length)
                    except ValueError as exc:
                        raise _Refused(413,"bundle_too_large",
                                       detail="request body exceeds limit") from exc
                    if length>MAX_BUNDLE_BYTES:
                        raise _Refused(413,"bundle_too_large")
                body=self.rfile.read(length) if length else b""
                if len(body)!=length:
                    raise _Refused(400,"incomplete_body")
                if method!="POST" and body:
                    raise _Refused(400,"unexpected_body")
                if method=="POST" and not body:
                    if event=="publish":
                        raise _Refused(400,"empty_bundle")
                    raise _Refused(400,"malformed_"+event+"_request",
                                   detail="request body must be a non-empty JSON object")
                payload=request_signature_payload(method,request_path,key_id,nonce,timestamp,body,tls_pin=signing_tls_pin)
                try:
                    valid=ed25519.verify(public,payload,bytes.fromhex(signature))
                except (ValueError,TypeError):
                    valid=False
                if not valid:
                    raise _Refused(401,"invalid_signature")
                if not share.use_nonce(key_id,nonce,timestamp,now):
                    raise _Refused(409,"replayed_nonce")
                if event in ("fetch","list"):
                    try:
                        share.sync_node_bundle()
                    except Exception:
                        pass
                if event=="publish":
                    try:
                        checked=verify_bundle_for_key(body,key_id,public)
                    except ValueError as exc:
                        raise _Refused(422,"invalid_evidence_chain",detail=str(exc)) from exc
                    algorithm=checked["verified"].get("signature_algorithm")
                    if algorithm!=patch.SIGNATURE_ALGORITHM_ED25519:
                        raise _Refused(422,"invalid_evidence_chain",
                                       detail="evidence chain is not signed with Ed25519")
                    meta=share.store_bundle_version(key_id,body,signature_algorithm=algorithm,
                                                    published_at=now)
                    share.audit(event="publish",decision="accepted",key_id=key_id,
                                reason="accepted_publish",target_key_id=key_id,nonce=nonce,
                                tls=is_tls,tls_pin=audit_tls_pin,version=meta["version"])
                    self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="accepted",
                                        route="publish",key_id=key_id,version=meta["version"],
                                        bundle_sha256=meta["bundle_sha256"],bundle_size=meta["size"],
                                        signature_algorithm=meta["signature_algorithm"],
                                        published_at=meta["published_at"]))
                elif event=="fetch":
                    bundle,meta=share.load_bundle_record(target_key_id,fetch_version)
                    share.audit(event="fetch",decision="accepted",key_id=key_id,
                                reason="accepted_fetch",target_key_id=target_key_id,nonce=nonce,
                                tls=is_tls,tls_pin=audit_tls_pin,version=meta["version"])
                    self._raw(200,bundle,{HEADER_KEY_ID:target_key_id,
                                          BUNDLE_SHA_HEADER:meta["bundle_sha256"],
                                          HEADER_VERSION:str(meta["version"]),
                                          HEADER_ALGORITHM:meta["signature_algorithm"]})
                elif event=="list":
                    if list_opts is None:
                        entries=share.list_stored_bundles()
                        share.audit(event="list",decision="accepted",key_id=key_id,
                                    reason="accepted_list",nonce=nonce,
                                    tls=is_tls,tls_pin=audit_tls_pin)
                        self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="listed",
                                            route="list",key_id=key_id,entries=entries,count=len(entries)))
                    else:
                        try:
                            page=share.list_bundle_page(key_id=list_opts["key_id"],
                                                        page_size=list_opts["page_size"],
                                                        cursor=list_opts["cursor"])
                        except _Refused:
                            raise
                        except ValueError as exc:
                            detail=str(exc)
                            if "cursor" in detail.lower():
                                raise _Refused(400,"invalid_cursor",detail=detail) from exc
                            if "half-migrated" in detail:
                                raise _Refused(409,"half_migrated_store",detail=detail) from exc
                            raise
                        share.audit(event="list",decision="accepted",key_id=key_id,
                                    reason="accepted_list",nonce=nonce,
                                    tls=is_tls,tls_pin=audit_tls_pin,
                                    detail="page_size="+str(page["page_size"])+
                                           " has_more="+str(page["has_more"]))
                        self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="listed",
                                            route="list",key_id=key_id,entries=page["entries"],
                                            count=page["count"],page_size=page["page_size"],
                                            has_more=page["has_more"],next_cursor=page["next_cursor"]))
                elif event=="delete":
                    if key_id!=target_key_id:
                        raise _Refused(403,"delete_forbidden")
                    try:deleted=share.delete_bundles(key_id)
                    except _Refused:
                        raise
                    except ValueError as exc:
                        if "half-migrated" in str(exc):
                            raise _Refused(409,"half_migrated_store",detail=str(exc)) from exc
                        raise
                    if deleted==0:
                        raise _Refused(404,"bundle_not_found")
                    evidence=dict(operation="delete",key_id=key_id,
                                  target_key_id=target_key_id,deleted_versions=deleted)
                    share.audit(event="delete",decision="accepted",key_id=key_id,
                                reason="accepted_delete",target_key_id=target_key_id,nonce=nonce,
                                tls=is_tls,tls_pin=audit_tls_pin,evidence=evidence)
                    self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="deleted",
                                        route="delete",key_id=key_id,target_key_id=target_key_id,
                                        deleted_versions=deleted,evidence=evidence))
                elif event=="delete_version":
                    if key_id!=target_key_id:
                        raise _Refused(403,"delete_forbidden")
                    try:deleted=share.delete_bundle_version(key_id,delete_version)
                    except _Refused:
                        raise
                    except ValueError as exc:
                        detail=str(exc)
                        if "half-migrated" in detail:
                            raise _Refused(409,"half_migrated_store",detail=detail) from exc
                        raise
                    if deleted==0:
                        raise _Refused(404,"version_not_found")
                    evidence=dict(operation="delete_version",key_id=key_id,
                                  version=delete_version,deleted_versions=deleted)
                    share.audit(event="delete_version",decision="accepted",key_id=key_id,
                                reason="accepted_delete_version",target_key_id=target_key_id,
                                nonce=nonce,tls=is_tls,tls_pin=audit_tls_pin,
                                version=delete_version,
                                detail="deleted version "+str(delete_version),evidence=evidence)
                    self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="deleted",
                                        route="delete_version",key_id=key_id,
                                        target_key_id=target_key_id,deleted_versions=deleted,
                                        deleted_version=delete_version,evidence=evidence))
                elif event=="prune":
                    request=_decode_json_object(body,"malformed_prune_request")
                    allowed={"format","key_id","keep","older_than","referenced","now",
                             "max_versions","max_age_seconds","protected_versions"}
                    unknown=sorted(set(request)-allowed)
                    if unknown:
                        raise _Refused(400,"malformed_prune_request",
                                       detail="unknown request field(s): "+",".join(unknown))
                    if "format" in request and request.get("format")!=PRUNE_REQUEST_FORMAT:
                        raise _Refused(400,"malformed_prune_request",detail="invalid request format")
                    scope_key=request.get("key_id")
                    if scope_key is not None:
                        if type(scope_key) is not str or not KEY_ID_RE.fullmatch(scope_key):
                            raise _Refused(400,"malformed_prune_request",detail="invalid key_id")
                        if scope_key!=key_id:
                            try:
                                share.bundle_store.validate_key_history(scope_key)
                            except ValueError as exc:
                                if "half-migrated" in str(exc):
                                    raise _Refused(409,"half_migrated_store",
                                                   detail=str(exc)) from exc
                                raise
                            raise _Refused(403,"delete_forbidden",
                                           detail="prune key_id must match the signing key")
                    try:
                        result=share.prune_history(
                            key_id=key_id,keep=request.get("keep"),
                            older_than=request.get("older_than"),
                            referenced=request.get("referenced"),now=request.get("now"),
                            max_versions=request.get("max_versions"),
                            max_age_seconds=request.get("max_age_seconds"),
                            protected_versions=request.get("protected_versions"))
                    except _Refused:
                        raise
                    except ValueError as exc:
                        detail=str(exc)
                        if "cannot prune referenced" in detail:
                            raise _Refused(409,"prune_referenced_version",detail=detail) from exc
                        if "half-migrated" in detail:
                            raise _Refused(409,"half_migrated_store",detail=detail) from exc
                        raise _Refused(400,"malformed_prune_request",detail=detail) from exc
                    evidence=dict(operation="prune",scope_key_id=result.get("key_id"),
                                  removed_count=result["removed_count"],
                                  kept_count=result["kept_count"],
                                  removed_versions=result.get("removed_versions"),
                                  kept_versions=result.get("kept_versions"))
                    share.audit(event="prune",decision="accepted",key_id=key_id,
                                reason="accepted_prune",target_key_id=result.get("key_id"),
                                nonce=nonce,tls=is_tls,tls_pin=audit_tls_pin,
                                detail="removed="+str(result["removed_count"])+
                                       " kept="+str(result["kept_count"]),evidence=evidence)
                    self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="pruned",
                                        route="prune",key_id=key_id,
                                        target_key_id=result.get("key_id"),
                                        removed=result["removed"],kept=result["kept"],
                                        removed_count=result["removed_count"],
                                        kept_count=result["kept_count"],
                                        removed_versions=result.get("removed_versions"),
                                        kept_versions=result.get("kept_versions"),
                                        evidence=evidence))
                elif event=="migrate":
                    request=_decode_json_object(body,"malformed_migrate_request")
                    unknown=sorted(set(request)-{"format"})
                    if unknown:
                        raise _Refused(400,"malformed_migrate_request",
                                       detail="unknown request field(s): "+",".join(unknown))
                    if "format" in request and request.get("format")!=MIGRATE_REQUEST_FORMAT:
                        raise _Refused(400,"malformed_migrate_request",detail="invalid request format")
                    try:result=share.migrate_legacy_store()
                    except _Refused:
                        raise
                    except ValueError as exc:
                        detail=str(exc)
                        if "half-migrated" in detail:
                            raise _Refused(409,"half_migrated_store",detail=detail) from exc
                        raise _Refused(409,"migration_refused",detail=detail) from exc
                    evidence=dict(operation="migrate",migrated_count=result["migrated_count"],
                                  keys=result["keys"],skipped_keys=result["skipped_keys"],
                                  legacy_remaining=result["legacy_remaining"],
                                  migrated=[dict(key_id=item["key_id"],version=item["version"],
                                                 bundle_sha256=item["bundle_sha256"],
                                                 size=item["size"]) for item in result["migrated"]])
                    share.audit(event="migrate",decision="accepted",key_id=key_id,
                                reason="accepted_migrate",nonce=nonce,
                                tls=is_tls,tls_pin=audit_tls_pin,
                                detail="migrated="+str(result["migrated_count"]),evidence=evidence)
                    self._json(200,dict(format=RESPONSE_FORMAT,ok=True,status="migrated",
                                        route="migrate",key_id=key_id,
                                        migrated=result["migrated"],
                                        migrated_count=result["migrated_count"],
                                        keys=result["keys"],
                                        skipped_keys=result["skipped_keys"],
                                        legacy_remaining=result["legacy_remaining"],
                                        evidence=evidence))
                else:
                    raise _Refused(404,"route_not_found")
            except _Refused as exc:
                detail=getattr(exc,"detail",None)
                refused_evidence=(dict(operation=event,reason=exc.reason,
                                       detail=str(detail)[:300] if detail is not None else None)
                                  if event in ("delete","delete_version","prune","migrate") else None)
                try:
                    share.audit(event=event,decision="refused",key_id=audit_key_id,
                                reason=exc.reason,target_key_id=target_key_id,
                                nonce=nonce_header if isinstance(nonce_header,str) and len(nonce_header)<=128 else None,
                                tls=is_tls,tls_pin=audit_tls_pin,detail=detail,
                                evidence=refused_evidence)
                except OSError:
                    pass
                payload=dict(format=RESPONSE_FORMAT,ok=False,status="refused",
                             reason=exc.reason,key_id=audit_key_id,
                             target_key_id=target_key_id)
                if detail is not None:
                    payload["detail"]=str(detail)[:300]
                self._json(exc.status,payload)
            except Exception:
                error_evidence=(dict(operation=event,reason="server_error")
                                if event in ("delete","delete_version","prune","migrate") else None)
                try:
                    share.audit(event=event,decision="refused",key_id=audit_key_id,
                                reason="server_error",target_key_id=target_key_id,
                                tls=is_tls,tls_pin=audit_tls_pin,evidence=error_evidence)
                except OSError:
                    pass
                self._json(500,dict(format=RESPONSE_FORMAT,ok=False,status="refused",
                                    reason="server_error",key_id=audit_key_id,
                                    target_key_id=target_key_id))
    return Handler

def _share_node_state_present(data_dir):
    data_dir=Path(data_dir)
    for name in (NODE_NAME,NODE_CONFIG_NAME,NODE_JOIN_NAME,NODE_KEY_NAME,NODE_PUBLIC_NAME,
                 NODE_POLICY_NAME,NODE_EVENTS_NAME,NODE_KNOWN_KEYS_NAME,NODE_REVOCATIONS_NAME,
                 e.DIRNAME):
        path=data_dir/name
        if path.exists() or path.is_symlink():
            return True
    return False

def _check_share_existing_path(path,kind,label):
    if path.is_symlink():
        raise ValueError("invalid share "+label+" path: symlink")
    if not path.exists():
        return
    if kind=="dir":
        if not path.is_dir():
            raise ValueError("invalid share "+label+" path: not a directory")
        mode=path.stat().st_mode & 0o777
        if (mode & 0o077) or (mode & 0o700)!=0o700:
            raise ValueError("share "+label+" permissions must be owner-only 0700; chmod 0700 "+str(path))
    else:
        if not path.is_file():
            raise ValueError("invalid share "+label+" path: not a regular file")
        mode=path.stat().st_mode & 0o777
        if (mode & 0o077) or (mode & 0o600)!=0o600:
            raise ValueError("share "+label+" permissions must be owner-only 0600; chmod 0600 "+str(path))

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
        _check_share_existing_path(self.data_dir,"dir","data directory")
        if not self.data_dir.exists():
            self.data_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.bundle_dir=self.data_dir/BUNDLE_DIR
        _check_share_existing_path(self.bundle_dir,"dir","bundle directory")
        if not self.bundle_dir.exists():
            self.bundle_dir.mkdir(mode=0o700,exist_ok=True)
        self.audit_path=self.data_dir/AUDIT_NAME
        _check_share_existing_path(self.audit_path,"file","audit log")
        if not self.audit_path.exists():
            fd=os.open(self.audit_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
            try:os.fsync(fd)
            finally:os.close(fd)
        self._now_fn=now or time.time
        self.replay_path=self.data_dir/REPLAY_NAME
        self.replay_lock_path=self.data_dir/REPLAY_LOCK_NAME
        for path,label in ((self.bundle_dir/STORE_LOCK_NAME,"bundle store lock"),
                           (self.replay_path,"replay store"),
                           (self.replay_lock_path,"replay lock")):
            _check_share_existing_path(path,"file",label)
        self.replay=ReplayStore(self.data_dir,self.timestamp_window,self._now_fn)
        self.bundle_store=BundleStore(self.bundle_dir)
        self._audit_lock=threading.Lock()
        self._sync_lock=threading.Lock()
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

    def _audit(self,event,decision,key_id,reason,target_key_id=None,nonce=None,tls=None,tls_pin=None,
               version=None,detail=None,evidence=None):
        tls_value=self.tls_active if tls is None else bool(tls)
        if tls_pin is None:
            tls_pin="not_applicable" if not tls_value else "unreported"
        entry=dict(format=AUDIT_FORMAT,time=int(self.now()),event=event,decision=decision,
                   key_id=key_id,reason=reason,tls=tls_value,tls_pin=tls_pin)
        if target_key_id is not None:
            entry["target_key_id"]=target_key_id
        if nonce is not None:
            entry["nonce"]=nonce
        if version is not None:
            entry["version"]=version
        if detail is not None:
            entry["detail"]=str(detail)[:300]
        if evidence is not None:
            entry["evidence"]=evidence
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

    def audit(self,event,decision,key_id,reason,target_key_id=None,nonce=None,tls=None,tls_pin=None,
              version=None,detail=None,evidence=None):
        return self._audit(event,decision,key_id,reason,target_key_id=target_key_id,
                           nonce=nonce,tls=tls,tls_pin=tls_pin,version=version,detail=detail,
                           evidence=evidence)

    def use_nonce(self,key_id,nonce,timestamp,now):
        return self.replay.use_nonce(key_id,nonce,timestamp,now)

    def _node_state_or_none(self):
        if not _share_node_state_present(self.data_dir):
            return None
        try:
            return _load_node_state(self.data_dir)
        except NodeError:
            raise
        except (OSError,ValueError,TypeError,KeyError) as exc:
            raise NodeError("invalid_node_state","invalid node state: "+str(exc)) from exc

    def _require_node_integrity(self):
        node=self._node_state_or_none()
        if node is None:
            return None
        _local_chain(node)
        return node

    def revoked_key_ids(self):
        if not _share_node_state_present(self.data_dir):
            return set()
        try:
            node=self._node_state_or_none()
            records=_local_chain(node)
            revoked=set((node.get("revocations") or {}).keys())
            revoked.update(_revocations_in_records(records).keys())
            return revoked
        except (NodeError,OSError,ValueError,TypeError,KeyError):
            return set(self.allowed_keys)

    def _refresh_allowed_keys(self):
        if not _share_node_state_present(self.data_dir):
            return
        node=self._node_state_or_none()
        public=node["public_material"]["public"]
        self.allowed_keys[sha256_hex(public)]=public
        for key_id,entry in (node.get("known_keys") or {}).items():
            try:public=bytes.fromhex(entry["public_key"])
            except (KeyError,TypeError,ValueError):continue
            if len(public)==32 and sha256_hex(public)==key_id:
                self.allowed_keys[key_id]=public

    def retired_key_ids(self):
        if not _share_node_state_present(self.data_dir):
            return set()
        try:
            node=self._node_state_or_none()
            retired=set()
            for key_id,entry in (node.get("known_keys") or {}).items():
                if entry.get("rotated_to"):
                    retired.add(key_id)
            for record in _local_chain(node):
                if (record.get("record_type")==NODE_ROTATION_RECORD_TYPE
                    and record.get("signing_node_id")==record.get("node_id")
                    and type(record.get("old_key_id")) is str
                    and KEY_ID_RE.fullmatch(record["old_key_id"])):
                    retired.add(record["old_key_id"])
            return retired
        except (NodeError,OSError,ValueError,TypeError,KeyError):
            return set(self.allowed_keys)

    def store_bundle_version(self,key_id,bundle_bytes,signature_algorithm,published_at=None):
        if published_at is None:
            published_at=int(self.now())
        return self.bundle_store.publish(key_id,bundle_bytes,signature_algorithm,published_at)

    def store_bundle(self,key_id,bundle_bytes):
        return self.store_bundle_version(key_id,bundle_bytes,
                                         patch.SIGNATURE_ALGORITHM_ED25519,int(self.now()))

    def load_bundle_record(self,target_key_id,version=None):
        if type(target_key_id) is not str or not KEY_ID_RE.fullmatch(target_key_id):
            raise _Refused(400,"malformed_key_id")
        return self.bundle_store.load(target_key_id,version)

    def load_bundle(self,target_key_id):
        data,_=self.load_bundle_record(target_key_id)
        return data

    def list_stored_bundles(self):
        return self.bundle_store.list_entries()

    def delete_bundles(self,key_id):
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
            raise ValueError("invalid key id")
        return self.bundle_store.delete(key_id)

    def delete_bundle_version(self,key_id,version):
        if type(key_id) is not str or not KEY_ID_RE.fullmatch(key_id):
            raise ValueError("invalid key id")
        return self.bundle_store.delete(key_id,version=version)

    def list_bundle_page(self,key_id=None,page_size=None,cursor=None):
        return self.bundle_store.list(key_id=key_id,page_size=page_size,cursor=cursor)

    def prune_history(self,key_id=None,keep=None,older_than=None,referenced=None,now=None,
                      max_versions=None,max_age_seconds=None,protected_versions=None):
        return self.bundle_store.prune(key_id=key_id,keep=keep,older_than=older_than,
                                       referenced=referenced,now=now,max_versions=max_versions,
                                       max_age_seconds=max_age_seconds,
                                       protected_versions=protected_versions)

    def migrate_legacy_store(self):
        return self.bundle_store.migrate_legacy()

    def sync_node_bundle(self):
        """Keep this node's own latest chain published in its local bundle store."""
        node_path=self.data_dir/NODE_NAME
        if not node_path.exists() or node_path.is_symlink() or not node_path.is_file():
            return None
        with self._sync_lock:
            try:
                self._refresh_allowed_keys()
                node=_load_node_state(self.data_dir)
                if node["key_id"] not in self.allowed_keys:
                    self.allowed_keys[node["key_id"]]=node["public_material"]["public"]
                records=_local_chain(node)
                if not records:
                    return None
                exported=export_local_bundle(self.data_dir,node["private_key"])
                bundle_bytes=exported["bundle"]
                digest=sha256_hex(bundle_bytes)
                head=records[-1]
                entries=[item for item in self.bundle_store.list_entries()
                         if item.get("key_id")==node["key_id"]]
                if entries:
                    latest=max(entries,key=lambda item:item.get("version",0))
                    if latest.get("bundle_sha256")==digest:
                        return dict(key_id=node["key_id"],version=latest.get("version"),action="unchanged")
                    try:
                        stored,_meta=self.bundle_store.load(node["key_id"],latest.get("version"))
                        checked=verify_bundle_for_key(stored,node["key_id"],node["public_material"]["public"])
                        verified=checked.get("verified",{})
                        if (verified.get("record_id")==e._record_id(head)
                            and verified.get("bundle_sha256")==head["bundle_sha256"]
                            and verified.get("chain_index")==head["chain_index"]):
                            return dict(key_id=node["key_id"],version=latest.get("version"),action="unchanged")
                    except (OSError,ValueError,TypeError):
                        pass
                meta=self.bundle_store.publish(node["key_id"],bundle_bytes,
                                               patch.SIGNATURE_ALGORITHM_ED25519,int(self.now()))
                return dict(key_id=node["key_id"],version=meta["version"],action="published",
                            bundle_sha256=meta["bundle_sha256"])
            except (OSError,ValueError,NodeError,p.ArchiveError,TypeError,_Refused):
                return None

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
                data_dir=str(server.data_dir.resolve()),bundle_dir=str(server.bundle_dir.resolve()),
                timestamp_window=server.timestamp_window,
                allowed_key_ids=list(server.allowed_key_ids),loopback=server.loopback,
                tls=server.tls_active,server_public_key_sha256=server.tls_fingerprint,
                replay_path=str(server.replay_path.resolve()))

def _node_refused_payload(command,exc):
    payload=dict(format=NODE_REFUSED_FORMAT,ok=False,status="refused",command=command,
                 code=exc.reason,reason=exc.reason,detail=exc.detail)
    if getattr(exc,"evidence",None) is not None:
        payload["evidence"]=exc.evidence
    return payload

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
    setup_cmd=sub.add_parser("node-setup",aliases=["setup-node"],
                             help="Create a node state directory, Ed25519 key pair at mode 0600, strict config and join record")
    setup_cmd.add_argument("--state",type=Path,required=True,help="New node state directory")
    setup_cmd.add_argument("--node-id",help="Node id; default node-<key id prefix>")
    setup_cmd.add_argument("--chain-id",default="primary",
                           help="Existing chain id this node continues; default primary")
    pull_cmd=sub.add_parser("node-pull",aliases=["pull"],
                            help="Fetch a signed peer bundle, verify it with the peer public key, and extend the local chain without a gap")
    pull_cmd.add_argument("--state",type=Path,required=True,help="Local node state directory")
    pull_cmd.add_argument("--peer-url",required=True,help="Peer endpoint base URL, for example http://127.0.0.1:8765")
    pull_cmd.add_argument("--peer-public-key",help="Peer Ed25519 public key file; optional when the key is discovered from the signed chain")
    pull_cmd.add_argument("--peer-key-id",help="Peer key id; default derived from the peer public key")
    pull_cmd.add_argument("--version",type=int,help="Explicit peer bundle version; default newest")
    pull_cmd.add_argument("--pin-file",type=Path,metavar="PATH",
                          help="JSON config file with server_public_key_sha256; required for https")
    pull_cmd.add_argument("--timeout",type=float,default=10.0,help="HTTP timeout in seconds; default 10")
    push_cmd=sub.add_parser("node-push",aliases=["push"],
                            help="Verify and push a signed evidence bundle to a peer; refuse invalid bundles and duplicates")
    push_cmd.add_argument("--state",type=Path,required=True,help="Local node state directory")
    push_cmd.add_argument("--peer-url",required=True,help="Peer endpoint base URL, for example http://127.0.0.1:8765")
    push_cmd.add_argument("--bundle",type=Path,help="Bundle ZIP file to push; default export the local node chain")
    push_cmd.add_argument("--pin-file",type=Path,metavar="PATH",
                          help="JSON config file with server_public_key_sha256; required for https")
    push_cmd.add_argument("--timeout",type=float,default=10.0,help="HTTP timeout in seconds; default 10")
    revoke_cmd=sub.add_parser("node-revoke",aliases=["revoke"],
                              help="Revoke a known node key and append a signed revocation record to the shared chain")
    revoke_cmd.add_argument("--state",type=Path,required=True,help="Revoking node state directory")
    revoke_cmd.add_argument("--key-id","--revoked-key-id",dest="revoked_key_id",required=True,
                            help="Key id of the node key to revoke")
    revoke_cmd.add_argument("--reason",default="revoked by owner",
                            help="Reason recorded in the signed revocation record")
    rotate_cmd=sub.add_parser("node-rotate",aliases=["rotate"],
                              help="Generate a new node key and append a signed rotation record made with the old key")
    rotate_cmd.add_argument("--state",type=Path,required=True,help="Node state directory")
    rotate_cmd.add_argument("--reason",default="rotated by owner",
                            help="Reason recorded in the signed rotation record")
    args=parser.parse_args(argv)
    if args.cmd in ("node-setup","setup-node"):
        try:
            result=setup_node(args.state,node_id=args.node_id,chain_id=args.chain_id)
        except NodeError as exc:
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-setup",exc)),flush=True)
            return 2
        except (OSError,ValueError) as exc:
            error=NodeError("node_error",str(exc))
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-setup",error)),flush=True)
            return 2
        print("NODE_SETUP "+canonical(result),flush=True)
        return 0
    if args.cmd in ("node-pull","pull"):
        try:
            result=node_pull(args.state,args.peer_url,args.peer_public_key,
                             peer_key_id=args.peer_key_id,version=args.version,
                             pin_file=args.pin_file,timeout=args.timeout)
        except NodeError as exc:
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-pull",exc)),flush=True)
            return 2
        except (OSError,ValueError) as exc:
            error=NodeError("node_error",str(exc))
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-pull",error)),flush=True)
            return 2
        print("NODE_PULL "+canonical(result),flush=True)
        return 0
    if args.cmd in ("node-push","push"):
        try:
            result=node_push(args.state,args.peer_url,bundle_path=args.bundle,
                             pin_file=args.pin_file,timeout=args.timeout)
        except NodeError as exc:
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-push",exc)),flush=True)
            return 2
        except (OSError,ValueError) as exc:
            error=NodeError("node_error",str(exc))
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-push",error)),flush=True)
            return 2
        print("NODE_PUSH "+canonical(result),flush=True)
        return 0
    if args.cmd in ("node-revoke","revoke"):
        try:
            result=node_revoke(args.state,args.revoked_key_id,reason=args.reason)
        except NodeError as exc:
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-revoke",exc)),flush=True)
            return 2
        except (OSError,ValueError) as exc:
            error=NodeError("node_error",str(exc))
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-revoke",error)),flush=True)
            return 2
        print("NODE_REVOKE "+canonical(result),flush=True)
        return 0
    if args.cmd in ("node-rotate","rotate"):
        try:
            result=node_rotate(args.state,reason=args.reason)
        except NodeError as exc:
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-rotate",exc)),flush=True)
            return 2
        except (OSError,ValueError) as exc:
            error=NodeError("node_error",str(exc))
            print("NODE_REFUSED "+canonical(_node_refused_payload("node-rotate",error)),flush=True)
            return 2
        print("NODE_ROTATE "+canonical(result),flush=True)
        return 0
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
