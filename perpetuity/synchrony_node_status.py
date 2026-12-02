"""Minimal authenticated, read-only status envelope for authorized Seth nodes.

This is an external adapter contract, not a network service, enrollment scheme,
remote command channel, release approval, or proof of remote device health.
A consumer pins a separately provisioned status public key and issues a fresh
one-use 256-bit challenge. It must consume the challenge after verification.
Never reuse a release/owner/judge signing key for node status.
"""
import subprocess
import tempfile
from pathlib import Path
from . import verify as v
from . import convergence_approval as a

FORMAT = "naroth-node-observation-v1"
UPDATE_PHASES = frozenset(("unknown","stale","healthy","activating","rolled_back",
                           "failed","deferred","paused","unavailable","rejected","quarantined"))
DEV_PHASES = frozenset(("unknown","stale","disabled","paused","idle","running",
                       "deferred","blocked","candidate_ready","abstained"))
FIELDS = frozenset(("format","node","challenge","issued","expires","update_phase",
                    "development_phase","active_sequence","runtime_live","ready",
                    "candidate_pending","read_only","production_authorized"))


def enum(value, choices):
    return value if type(value) is str and value in choices else "unknown"


def fresh(observation, now, age=900):
    checked=observation.get("checked")
    return type(checked) is int and 0 <= now-checked <= age


def project(update, development, *, node, challenge, now, ttl=30):
    """Project trusted local observer results to a fixed no-free-text schema.
    Discard paths, PIDs, task/candidate IDs, reasons, model identity, timestamps
    from the local database and any unrecognized fields. The exported signature
    attests only to this bounded observation.
    """
    v.require(type(update) is dict and type(development) is dict and
              a.hexid(node) and a.hexid(challenge) and type(now) is int and now>=0 and
              type(ttl) is int and 1<=ttl<=60,"node envelope inputs")
    valid=fresh(update,now) and update.get("format")=="naroth-node-update-v1"
    slot=update.get("active")
    slot_ok=type(slot) is str and v.SLOT.fullmatch(slot) is not None
    live=bool(valid and slot_ok and update.get("process_live") is True)
    ready=bool(live and update.get("ready") is True)
    same=bool(valid and live and fresh(development,now) and
              development.get("format")=="naroth-node-development-v1" and
              development.get("active")==slot and development.get("runtime_live") is True)
    up=enum(update.get("phase"),UPDATE_PHASES) if valid else "stale"
    dev=enum(development.get("phase"),DEV_PHASES) if same else "stale"
    pending=bool(ready and dev=="candidate_ready" and a.hexid(development.get("candidate")))
    record=dict(format=FORMAT,node=node,challenge=challenge,issued=now,expires=now+ttl,
        update_phase=up,development_phase=dev,active_sequence=int(slot.split("-")[1]) if live else None,
        runtime_live=live,ready=ready,candidate_pending=pending,read_only=True,production_authorized=False)
    validate(record, node, challenge, now)
    return record


def validate(record, node, challenge, now):
    v.require(type(record) is dict and set(record)==FIELDS and record["format"]==FORMAT and
              a.hexid(node) and a.hexid(challenge) and record["node"]==node and
              record["challenge"]==challenge, "node identity or challenge")
    v.require(type(now) is int and type(record["issued"]) is int and type(record["expires"]) is int and
              0<=record["issued"]<=now<record["expires"] and 1<=record["expires"]-record["issued"]<=60,
              "expired or future observation")
    v.require(enum(record["update_phase"],UPDATE_PHASES)==record["update_phase"] and
              enum(record["development_phase"],DEV_PHASES)==record["development_phase"],
              "status enum")
    v.require(all(type(record[k]) is bool for k in ("runtime_live","ready","candidate_pending",
              "read_only","production_authorized")) and record["read_only"] is True and
              record["production_authorized"] is False,"read-only observation")
    seq=record["active_sequence"]
    v.require((type(seq) is int and 0<seq<10**9) if record["runtime_live"] else seq is None,
              "active sequence")
    v.require(not record["ready"] or record["runtime_live"],"readiness consistency")
    v.require(not record["candidate_pending"] or
              (record["ready"] and record["development_phase"]=="candidate_ready"),
              "candidate consistency")
    return record


def sign(record, private_key, public_key, now):
    """Use only an independently provisioned node-status key; never release keys."""
    v.require(type(public_key) is bytes and 0<len(public_key)<=8192,"public key bounds")
    validate(record,v.sha(public_key),record.get("challenge"),now)
    private_key=Path(private_key)
    public_from_private=subprocess.check_output(
        ["/usr/bin/openssl","pkey","-in",str(private_key),"-pubout"],
        stderr=subprocess.DEVNULL,timeout=5)
    v.require(public_from_private==public_key,"status key identity")
    raw=v.canon(record)
    with tempfile.TemporaryDirectory(prefix="naroth-node-status-") as tmp:
        msg=Path(tmp)/"message";msg.write_bytes(raw)
        sig=subprocess.check_output(["/usr/bin/openssl","pkeyutl","-sign","-rawin",
                        "-inkey",str(private_key),"-in",str(msg)],timeout=5)
    v.require(len(sig)==64,"status signature size")
    return raw,sig


def verify(raw, signature, public_key, *, expected_node, expected_challenge, now):
    """Verify exact bytes against pinned public key and consumer-issued nonce.
    Caller must atomically mark the challenge spent before accepting another.
    No network access, file writes outside temporary directory, or execution
    requests. A signed status is not a signed release.
    """
    v.require(type(public_key) is bytes and 0<len(public_key)<=8192 and
              v.sha(public_key)==expected_node and type(signature) is bytes and len(signature)==64 and
              type(raw) is bytes and 0<len(raw)<=8192,"status authentication bounds")
    record=v.parse(raw)
    v.require(v.canon(record)==raw,"noncanonical status")
    validate(record,expected_node,expected_challenge,now)
    with tempfile.TemporaryDirectory(prefix="naroth-node-verifier-") as tmp:
        p=Path(tmp)
        for name,data in (("pub",public_key),("message",raw),("sig",signature)):
            (p/name).write_bytes(data)
        result=subprocess.run(["/usr/bin/openssl","pkeyutl","-verify","-pubin","-inkey",
                        str(p/"pub"),"-rawin","-in",str(p/"message"),"-sigfile",str(p/"sig")],
                        capture_output=True,timeout=5)
        v.require(result.returncode==0,"invalid status signature")
    return record
