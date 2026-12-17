#!/usr/bin/env python3
"""Small pure-Python Ed25519 signatures and local key-file helpers.

No networking, external packages, or source execution occurs here.
Private keys use a marker format and mode 0600. The public key is written
beside a private key as <private-path>.pub. Verification needs only the
public key file.
"""
import argparse
import base64
import hashlib
import os
import tempfile
from pathlib import Path

PRIVATE_PREFIX = b"seth-ed25519-private-v1\n"
PUBLIC_PREFIX = b"seth-ed25519-public-v1\n"
PRIVATE_PEM_HEADER = b"-----BEGIN PRIVATE KEY-----"
PUBLIC_PEM_HEADER = b"-----BEGIN PUBLIC KEY-----"
PRIVATE_DER_PREFIX = bytes.fromhex("302e020100300506032b657004220420")
PUBLIC_DER_PREFIX = bytes.fromhex("302a300506032b6570032100")
KEY_SUFFIX = ".pub"

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = (-121665 * pow(121666, P - 2, P)) % P
I = pow(2, (P - 1) // 4, P)


def _modp_inv(x):
    return pow(x % P, P - 2, P)


def point_add(Pt, Qt):
    A = ((Pt[1] - Pt[0]) * (Qt[1] - Qt[0])) % P
    B = ((Pt[1] + Pt[0]) * (Qt[1] + Qt[0])) % P
    C = (2 * Pt[3] * Qt[3] * D) % P
    Dv = (2 * Pt[2] * Qt[2]) % P
    E = (B - A) % P
    F = (Dv - C) % P
    G = (Dv + C) % P
    H = (B + A) % P
    return (E * F % P, G * H % P, F * G % P, E * H % P)


def point_mul(s, Pt):
    if s == 0:
        return (0, 1, 1, 0)
    R = (0, 1, 1, 0)
    Q = Pt
    while s:
        if s & 1:
            R = point_add(R, Q)
        Q = point_add(Q, Q)
        s >>= 1
    return R


def point_equal(Pt, Qt):
    return ((Pt[0] * Qt[2] - Qt[0] * Pt[2]) % P == 0
            and (Pt[1] * Qt[2] - Qt[1] * Pt[2]) % P == 0)


def recover_x(y, sign):
    if y >= P:
        return None
    x2 = ((y * y - 1) * _modp_inv(D * y * y + 1)) % P
    if x2 == 0:
        if sign:
            return None
        return 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P != 0:
        x = (x * I) % P
    if (x * x - x2) % P != 0:
        return None
    if (x & 1) != sign:
        x = P - x
    return x


By = (4 * _modp_inv(5)) % P
Bx = recover_x(By, 0)
B = (Bx, By, 1, Bx * By % P)


def _encode_point(Pt):
    zinv = _modp_inv(Pt[2])
    x = (Pt[0] * zinv) % P
    y = (Pt[1] * zinv) % P
    raw = bytearray(y.to_bytes(32, "little"))
    raw[31] |= (x & 1) << 7
    return bytes(raw)


def _decode_point(raw):
    if len(raw) != 32:
        return None
    sign = (raw[31] >> 7) & 1
    y = int.from_bytes(raw, "little") & ((1 << 255) - 1)
    if y >= P:
        return None
    x = recover_x(y, sign)
    if x is None:
        return None
    point = (x, y, 1, x * y % P)
    if _encode_point(point) != raw:
        return None
    return point


def _is_small_order(point):
    return point_equal(point_mul(8, point), (0, 1, 1, 0))


def _secret_expand(seed):
    if len(seed) != 32:
        raise ValueError("Ed25519 private seed must be 32 bytes")
    digest = hashlib.sha512(seed).digest()
    a = int.from_bytes(digest[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, digest[32:]


def public_from_seed(seed):
    if len(seed) != 32:
        raise ValueError("Ed25519 private seed must be 32 bytes")
    a, _ = _secret_expand(seed)
    return _encode_point(point_mul(a, B))


def sign(seed, message):
    if len(seed) != 32:
        raise ValueError("Ed25519 private seed must be 32 bytes")
    a, prefix = _secret_expand(seed)
    public = _encode_point(point_mul(a, B))
    r = int.from_bytes(hashlib.sha512(prefix + message).digest(), "little") % L
    R = _encode_point(point_mul(r, B))
    k = int.from_bytes(hashlib.sha512(R + public + message).digest(), "little") % L
    S = (r + k * a) % L
    return R + S.to_bytes(32, "little")


def verify(public, message, signature):
    if len(public) != 32 or len(signature) != 64:
        return False
    R_raw = signature[:32]
    S = int.from_bytes(signature[32:], "little")
    if S >= L:
        return False
    A = _decode_point(public)
    R = _decode_point(R_raw)
    if A is None or R is None:
        return False
    if _is_small_order(A) or _is_small_order(R):
        return False
    k = int.from_bytes(hashlib.sha512(R_raw + public + message).digest(), "little") % L
    return point_equal(point_mul(S, B), point_add(R, point_mul(k, A)))


def public_key_path(private_path):
    private_path = Path(private_path)
    return private_path.with_name(private_path.name + KEY_SUFFIX)


def encode_private(seed):
    if len(seed) != 32:
        raise ValueError("Ed25519 private seed must be 32 bytes")
    return PRIVATE_PREFIX + base64.b64encode(seed) + b"\n"


def encode_public(public):
    if len(public) != 32:
        raise ValueError("Ed25519 public key must be 32 bytes")
    return PUBLIC_PREFIX + base64.b64encode(public) + b"\n"


def _pem_der(raw,header):
    if not raw.startswith(header):
        raise ValueError("not a PEM key")
    lines = raw.strip().splitlines()
    if len(lines) < 3 or not lines[-1].startswith(b"-----END "):
        raise ValueError("malformed PEM key")
    try:
        return base64.b64decode(b"".join(line.strip() for line in lines[1:-1]), validate=True)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("malformed PEM key") from exc

def decode_private_marker(raw):
    if raw.startswith(PRIVATE_PREFIX):
        try:
            seed = base64.b64decode(raw[len(PRIVATE_PREFIX):].strip(), validate=True)
        except (ValueError, UnicodeError) as exc:
            raise ValueError("malformed Ed25519 private key") from exc
        if len(seed) != 32:
            raise ValueError("malformed Ed25519 private key")
        return seed
    if raw.startswith(PRIVATE_PEM_HEADER):
        try:
            der = _pem_der(raw, PRIVATE_PEM_HEADER)
        except ValueError as exc:
            raise ValueError("malformed Ed25519 private key") from exc
        if len(der) != 48 or not der.startswith(PRIVATE_DER_PREFIX):
            raise ValueError("malformed Ed25519 private key")
        return der[16:]
    raise ValueError("not an Ed25519 private key file")

def decode_public(raw):
    if raw.startswith(PUBLIC_PREFIX):
        try:
            public = base64.b64decode(raw[len(PUBLIC_PREFIX):].strip(), validate=True)
        except (ValueError, UnicodeError) as exc:
            raise ValueError("malformed Ed25519 public key") from exc
    elif raw.startswith(PUBLIC_PEM_HEADER):
        try:
            der = _pem_der(raw, PUBLIC_PEM_HEADER)
        except ValueError as exc:
            raise ValueError("malformed Ed25519 public key") from exc
        if len(der) != 44 or not der.startswith(PUBLIC_DER_PREFIX):
            raise ValueError("malformed Ed25519 public key")
        public = der[12:]
    elif len(raw) == 32:
        public = raw
    else:
        try:
            text = raw.strip().decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("malformed Ed25519 public key") from exc
        if len(text) != 64:
            raise ValueError("malformed Ed25519 public key")
        try:
            public = bytes.fromhex(text)
        except ValueError as exc:
            raise ValueError("malformed Ed25519 public key") from exc
    if len(public) != 32:
        raise ValueError("malformed Ed25519 public key")
    return public


def _atomic_write(path, data, mode):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("key path is a symlink")
    if path.exists() and not path.is_file():
        raise ValueError("key path is not a regular file")
    if not path.parent.is_dir():
        raise ValueError("key directory missing")
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".ed25519-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def write_private_key(path, seed=None):
    if seed is None:
        seed = os.urandom(32)
    if len(seed) != 32:
        raise ValueError("Ed25519 private seed must be 32 bytes")
    _atomic_write(path, encode_private(seed), 0o600)
    return seed


def encode_public_pem(public):
    if len(public) != 32:
        raise ValueError("Ed25519 public key must be 32 bytes")
    text = base64.b64encode(PUBLIC_DER_PREFIX + public).decode("ascii")
    lines = [text[i:i + 64] for i in range(0, len(text), 64)]
    return (b"-----BEGIN PUBLIC KEY-----\n" + b"\n".join(x.encode("ascii") for x in lines)
            + b"\n-----END PUBLIC KEY-----\n")

def write_public_key_beside(private_path, public, pem=False):
    path = public_key_path(private_path)
    data = encode_public_pem(public) if pem else encode_public(public)
    _atomic_write(path, data, 0o644)
    return path


def generate_keypair(private_path, overwrite=False):
    private_path = Path(private_path)
    if private_path.is_symlink():
        raise ValueError("key path is a symlink")
    if private_path.exists() and not overwrite:
        raise ValueError("private key already exists")
    seed = write_private_key(private_path)
    public = public_from_seed(seed)
    public_path = write_public_key_beside(private_path, public)
    return dict(private_key=str(private_path), public_key=str(public_path),
                key_id=hashlib.sha256(public).hexdigest())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    keygen = sub.add_parser("keygen", help="create an Ed25519 private key (0600) and public key (.pub) beside it")
    keygen.add_argument("--private-key", type=Path, required=True)
    keygen.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "keygen":
        try:
            result = generate_keypair(args.private_key, overwrite=args.overwrite)
        except (OSError, ValueError) as exc:
            print("ED25519_KEYGEN refused:", exc, flush=True)
            return 1
        print("ED25519_KEYGEN " + str(result), flush=True)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
