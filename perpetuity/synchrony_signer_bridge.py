"""External fixture signer bridge. Never package with the installed worker.

The trusted harness pins the installed parent bytes, fixture target and three
independent public keys. Candidate bytes, judge signature and decision arrive
from other lanes. This module does not mint verdicts or owner decisions.
It cannot publish or activate. Private key belongs to the disposable signer
environment, not to the runtime, artifact, or candidate checkout.
"""
import subprocess
import tempfile
from pathlib import Path
from . import verify as v
from . import convergence_approval as a
from . import synchrony_review as review


def fixture_target(public_key, instance):
    v.require(type(public_key) is bytes and 0 < len(public_key) <= 8192 and
              a.hexid(instance), "fixture target identity")
    return v.sha(v.canon(["naroth-fixture-target-v1", v.sha(public_key), instance]))


def sign_transition(*, policy, anchor, parent_manifest, parent_signature, parent_bundle,
                    candidate_manifest, candidate_bundle, dependencies, migration,
                    verdict, verdict_signature, judge_public_key, decision,
                    decision_signature, decision_public_key, release_public_key,
                    release_private_key, revoked_decisions, revoked_authorities, now):
    """Return signature and bounded receipt only after independent gates.

    anchor and policy are trusted external fixture control, not candidate input.
    The same separately held fixture key may sign a subsequent transition only
    after the caller observes the new healthy installed parent and updates the
    exact anchor. The signature is ordinary Perpetuity v1; the test trust root
    must NEVER be installed on an owner device.
    """
    keys = {"format", "instance", "release_key_sha256", "parent_manifest_sha256",
            "parent_bundle_sha256", "sequence", "fixture_only", "production_authorized"}
    v.require(type(anchor) is dict and set(anchor) == keys and
              anchor["format"] == "naroth-fixture-anchor-v1" and
              anchor["fixture_only"] is True and anchor["production_authorized"] is False and
              all(a.hexid(anchor[k]) for k in ("instance", "release_key_sha256",
                  "parent_manifest_sha256", "parent_bundle_sha256")) and
              type(anchor["sequence"]) is int and anchor["sequence"] > 0, "fixture anchor")
    v.require(type(release_public_key) is bytes and
              v.sha(release_public_key) == anchor["release_key_sha256"] and
              policy["target"] == fixture_target(release_public_key, anchor["instance"]),
              "pinned fixture release identity")
    v.require(len({policy["judge"], policy["authority"], anchor["release_key_sha256"]}) == 3,
              "separate judge, decision and release keys")
    v.require(type(parent_manifest) is bytes and type(parent_bundle) is bytes and
              v.sha(parent_manifest) == anchor["parent_manifest_sha256"] and
              v.sha(parent_bundle) == anchor["parent_bundle_sha256"], "parent bytes")
    pm = review.canonical_object(parent_manifest)
    # Installed previously approved manifests remain valid after expiration.
    with tempfile.TemporaryDirectory(prefix="naroth-fixture-bridge-") as tmp:
        p = Path(tmp)
        public = p/"release.pub"
        public.write_bytes(release_public_key)
        pm = v.verify(parent_manifest, parent_signature, public, now=pm["not_before"])
        v.require(pm["format"] == v.FORMAT and pm["bundle"]["asset_id"] == 0 and
                  pm["commit"] == policy["parent"] and pm["tree"] == policy["parent_tree"] and
                  pm["sequence"] == anchor["sequence"] == policy["active_sequence"],
                  "installed parent identity")
        review.verify_bundle(pm, parent_bundle)
        record = review.checked_review(policy, candidate_manifest, candidate_bundle,
                 dependencies, migration, verdict, verdict_signature, judge_public_key, now)
        v.require(record["sequence"] == anchor["sequence"]+1, "nonconsecutive fixture sequence")
        result = a.verify_decision(record, decision, decision_signature, decision_public_key,
                    policy["authority"], policy["target"], pm["commit"], pm["sequence"], now,
                    revoked_decisions, revoked_authorities)
        v.require(result["state"] == "approved", "fixture decision not approved")
        # Check the separate private key matches the trusted fixture public key
        # before signing anything. Only this signer process receives the path.
        private = Path(release_private_key)
        public_from_private = subprocess.check_output(
            ["/usr/bin/openssl", "pkey", "-in", str(private), "-pubout"],
            stderr=subprocess.DEVNULL, timeout=5)
        v.require(public_from_private == release_public_key, "release private key mismatch")
        msg = p/"manifest"
        sig = p/"signature"
        msg.write_bytes(candidate_manifest)
        subprocess.run(["/usr/bin/openssl","pkeyutl","-sign","-rawin","-inkey",str(private),
                        "-in",str(msg),"-out",str(sig)],check=True,timeout=5,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        signed = sig.read_bytes()
        v.verify(candidate_manifest,signed,public,now=now)
    receipt = dict(format="naroth-fixture-signing-receipt-v1",parent=record["parent"],
                   commit=record["commit"],tree=record["tree"],sequence=record["sequence"],
                   manifest_sha256=record["manifest_sha256"],bundle_sha256=record["bundle_sha256"],
                   signature_sha256=v.sha(signed),decision_sha256=result["decision_sha256"],
                   review_sha256=result["review_sha256"],verdict_sha256=record["verdict_sha256"],
                   release_key_sha256=anchor["release_key_sha256"],target=policy["target"],
                   fixture_only=True,production_authorized=False,activated=False)
    return signed, receipt
