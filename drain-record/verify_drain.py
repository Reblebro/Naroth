#!/usr/bin/env python3
"""Verify the committed drain record and, optionally, the live state that produced it."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "naroth"))

import selfdev_evidence97 as evidence  # noqa: E402


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fail(errors, message):
    errors.append(message)
    print("FAIL:", message)


def verify_committed(errors):
    manifest = load_json(HERE / "manifest.json")
    head_path = HERE / "evidence" / "head.json"
    head = load_json(head_path)
    bundle_path = HERE / "evidence" / (head["record_id"] + ".json")
    key_path = HERE / "review-public-key.txt"

    for label, path, digest in (
        ("evidence/head.json", head_path, manifest["digests"]["evidence_head_file_sha256"]),
        ("evidence record bundle", bundle_path, manifest["digests"]["evidence_bundle_file_sha256"]),
        ("review public key", key_path, manifest["digests"]["review_public_key_sha256"]),
    ):
        if not path.is_file():
            fail(errors, label + " is missing")
            continue
        actual = sha256(path)
        if actual != digest:
            fail(errors, f"{label} sha256 mismatch: {actual} != {digest}")

    if manifest.get("evidence", {}).get("head") != head:
        fail(errors, "manifest evidence head does not match committed head.json")

    if not key_path.is_file() or not bundle_path.is_file():
        return manifest, head
    record = load_json(bundle_path)
    if evidence.bundle_sha256(record) != head.get("bundle_sha256"):
        fail(errors, "evidence record canonical bundle_sha256 does not match head.json")
    material = evidence.patch.read_key_material(
        public_key_path=str(key_path), for_signing=False
    )
    if not material.get("ok"):
        fail(errors, "review public key could not be read: " + str(material.get("reason")))
    else:
        if material.get("key_id") != manifest.get("evidence", {}).get("key_id"):
            fail(errors, "review public key id does not match manifest evidence key_id")
        sig_error = evidence.verify_record_signature(record, material)
        if sig_error is not None:
            fail(errors, "head evidence record signature invalid: " + str(sig_error))
    if evidence._record_id(record) != head["record_id"]:
        fail(errors, "evidence record id does not match head.json")
    if record.get("chain_index") != head.get("chain_index"):
        fail(errors, "evidence record chain_index does not match head.json")
    if record.get("session_id") != head.get("session_id"):
        fail(errors, "evidence record session_id does not match head.json")
    if record.get("previous_bundle_sha256") != manifest.get("evidence", {}).get("previous_bundle_sha256"):
        fail(errors, "evidence record previous_bundle_sha256 does not match manifest")
    if manifest.get("evidence", {}).get("head_signature_status") != "valid":
        fail(errors, "manifest does not record head_signature_status=valid")
    if manifest.get("evidence", {}).get("full_chain_chain_length") != head.get("chain_index", -1) + 1:
        fail(errors, "manifest full_chain_chain_length is not consistent with head chain_index")
    if manifest.get("evidence", {}).get("full_chain_signatures_checked") != head.get("chain_index", -1) + 1:
        fail(errors, "manifest full_chain_signatures_checked is not consistent with head chain_index")

    counts = manifest.get("counts", {})
    if sum(counts.get("queue_states", {}).values()) != counts.get("entries_total"):
        fail(errors, "manifest queue_states do not add up to entries_total")
    if sum(counts.get("run_log_outcomes", {}).values()) != counts.get("run_log_rows"):
        fail(errors, "manifest run_log_outcomes do not add up to run_log_rows")
    print(
        "COMMITTED_RECORD_OK",
        json.dumps(
            {
                "record_id": head["record_id"],
                "chain_index": head.get("chain_index"),
                "head_signature_status": manifest["evidence"]["head_signature_status"],
                "full_chain_chain_length": manifest["evidence"]["full_chain_chain_length"],
                "full_chain_signatures_checked": manifest["evidence"]["full_chain_signatures_checked"],
                "evidence_head_file_sha256": manifest["digests"]["evidence_head_file_sha256"],
                "evidence_bundle_file_sha256": manifest["digests"]["evidence_bundle_file_sha256"],
                "run_log_sha256": manifest["digests"]["run_log_sha256"],
                "queue_sha256": manifest["digests"]["queue_sha256"],
            },
            sort_keys=True,
        ),
    )
    return manifest, head


def verify_state(manifest, head, state):
    errors = []
    state = Path(state)
    if not (state / "work-queue.json").is_file():
        fail(errors, "state/work-queue.json is missing")
        return errors
    for name, key in (
        ("work-queue.json", "queue_sha256"),
        ("work-queue-runs.jsonl", "run_log_sha256"),
    ):
        path = state / name
        if not path.is_file():
            fail(errors, f"state/{name} is missing")
            continue
        actual = sha256(path)
        if actual != manifest["digests"][key]:
            fail(errors, f"state/{name} sha256 mismatch: {actual} != {manifest['digests'][key]}")
    live_head_path = state / "evidence" / "head.json"
    if not live_head_path.is_file():
        fail(errors, "state/evidence/head.json is missing")
    else:
        live_head = load_json(live_head_path)
        if live_head != head:
            fail(errors, "state evidence head differs from committed evidence/head.json")
        live_bundle = state / "evidence" / (live_head["record_id"] + ".json")
        if not live_bundle.is_file():
            fail(errors, "state evidence head bundle is missing")
        elif sha256(live_bundle) != manifest["digests"]["evidence_bundle_file_sha256"]:
            fail(errors, "state evidence head bundle sha256 differs from committed record")
        else:
            result = evidence.verify_bundle(
                live_bundle,
                public_key_path=str(HERE / "review-public-key.txt"),
                require_signed=True,
            )
            for key, expected in (
                ("valid", True),
                ("is_head", True),
                ("signature_status", "valid"),
                ("chain_status", "valid"),
            ):
                if result.get(key) != expected:
                    fail(errors, f"live state evidence head verification {key} is {result.get(key)!r}: {result.get('error')!r}")
            if result.get("chain_length") != manifest["evidence"]["full_chain_chain_length"]:
                fail(errors, "live state chain_length differs from manifest")
            if result.get("signatures_checked") != manifest["evidence"]["full_chain_signatures_checked"]:
                fail(errors, "live state signatures_checked differs from manifest")
            if result.get("record_id") != head["record_id"]:
                fail(errors, "live state head record_id differs from committed head")
            if result.get("bundle_sha256") != head["bundle_sha256"]:
                fail(errors, "live state head bundle hash differs from committed head")
    queue = load_json(state / "work-queue.json")
    states = {}
    for entry in queue.get("entries", []):
        states[entry["state"]] = states.get(entry["state"], 0) + 1
    expected = manifest["counts"]["queue_states"]
    if states != expected:
        fail(errors, f"state queue states {states} differ from manifest {expected}")
    actual_entries = {entry["id"]: entry for entry in queue.get("entries", [])}
    expected_entries = manifest.get("entries", {})
    if set(actual_entries) != set(expected_entries):
        fail(errors, "state queue entry ids differ from manifest entries")
    else:
        for ident, expected in expected_entries.items():
            actual = actual_entries[ident]
            for field, actual_value in (
                ("state", actual.get("state")),
                ("target", actual.get("target")),
                ("reason", actual.get("reason")),
            ):
                if actual_value != expected.get(field):
                    fail(errors, f"state queue entry {ident} {field} differs from manifest")
                    break
    rows = [
        json.loads(line)
        for line in (state / "work-queue-runs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    outcomes = {}
    for row in rows:
        outcomes[row.get("outcome")] = outcomes.get(row.get("outcome"), 0) + 1
    if len(rows) != manifest["counts"]["run_log_rows"]:
        fail(errors, "state run log row count differs from manifest")
    if outcomes != manifest["counts"]["run_log_outcomes"]:
        fail(errors, "state run log outcomes differ from manifest")
    print("STATE_MATCH_OK", json.dumps({"queue_states": states, "run_log_rows": len(rows)}, sort_keys=True))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", help="optional live drain state directory to compare with manifest")
    args = parser.parse_args()
    errors = []
    manifest, head = verify_committed(errors)
    if args.state:
        errors.extend(verify_state(manifest, head, args.state))
    if errors:
        print(f"VERIFY_DRAIN FAIL errors={len(errors)}")
        return 1
    print("VERIFY_DRAIN PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
