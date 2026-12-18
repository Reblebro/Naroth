#!/usr/bin/env python3
"""Verify the committed drain record from the committed files alone.

The committed record contains:
- the historical 272-record signed evidence chain head (evidence/head.json) and
  all 272 historical record bundles, unchanged;
- two subsequent real signed planner-refusal records at chain_index 272 and 273,
  reached from correction-head.json (full chain length 274);
- the corrected work queue and run log under state/;
- the manifest with digests, per-entry states and correction details.

The private key is not committed. Only the Ed25519 public key is needed.
"""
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


def _verify_chain(errors, label, head_path, bundle_dir, key_path, expected_length, require_is_head=True):
    if not head_path.is_file():
        fail(errors, label + " head is missing")
        return None, None
    head = load_json(head_path)
    bundle_path = bundle_dir / (head.get("record_id", "") + ".json")
    if not bundle_path.is_file():
        fail(errors, label + " head bundle is missing")
        return head, None
    result = evidence.verify_bundle(
        bundle_path, public_key_path=str(key_path), require_signed=True
    )
    checks = [
        ("valid", True),
        ("signature_status", "valid"),
        ("chain_status", "valid"),
    ]
    if require_is_head:
        checks.append(("is_head", True))
    for key, expected in checks:
        if result.get(key) != expected:
            fail(
                errors,
                f"{label} chain verification {key} is {result.get(key)!r}: {result.get('error')!r}",
            )
    if result.get("chain_length") != expected_length:
        fail(
            errors,
            f"{label} chain length {result.get('chain_length')} != {expected_length}",
        )
    if result.get("signatures_checked") != expected_length:
        fail(
            errors,
            f"{label} signatures checked {result.get('signatures_checked')} != {expected_length}",
        )
    if result.get("record_id") != head.get("record_id"):
        fail(errors, label + " head record id mismatch")
    if result.get("bundle_sha256") != head.get("bundle_sha256"):
        fail(errors, label + " head bundle_sha256 mismatch")
    chain = result.get("chain", [])
    chain_ids = {item.get("record_id") for item in chain}
    indexes = sorted(item.get("chain_index") for item in chain)
    if indexes != list(range(expected_length)):
        fail(errors, label + " chain indexes are not 0.." + str(expected_length - 1))
    if len(chain_ids) != expected_length:
        fail(errors, label + " chain has duplicate or missing record ids")
    return head, result


def verify_committed(errors):
    manifest = load_json(HERE / "manifest.json")
    historical_head_path = HERE / "evidence" / "head.json"
    historical_head = load_json(historical_head_path)
    historical_bundle_path = HERE / "evidence" / (historical_head["record_id"] + ".json")
    correction_head_path = HERE / "correction-head.json"
    correction_head = load_json(correction_head_path)
    correction_bundle_path = HERE / "evidence" / (correction_head["record_id"] + ".json")
    key_path = HERE / "review-public-key.txt"
    queue_path = HERE / "state" / "work-queue.json"
    run_log_path = HERE / "state" / "work-queue-runs.jsonl"

    corrections = manifest.get("corrections", {})
    file_digests = [
        ("evidence/head.json", historical_head_path, manifest["digests"]["evidence_head_file_sha256"]),
        ("evidence historical head bundle", historical_bundle_path, manifest["digests"]["evidence_bundle_file_sha256"]),
        ("review public key", key_path, manifest["digests"]["review_public_key_sha256"]),
        ("correction-head.json", correction_head_path, manifest["digests"].get("correction_head_file_sha256", corrections.get("correction_head_file_sha256"))),
        ("evidence correction head bundle", correction_bundle_path, manifest["digests"].get("correction_head_bundle_file_sha256")),
        ("state/work-queue.json", queue_path, manifest["digests"]["queue_sha256"]),
        ("state/work-queue-runs.jsonl", run_log_path, manifest["digests"]["run_log_sha256"]),
    ]
    for label, path, digest in file_digests:
        if digest is None:
            fail(errors, label + " digest is missing from manifest")
            continue
        if not path.is_file():
            fail(errors, label + " is missing")
            continue
        actual = sha256(path)
        if actual != digest:
            fail(errors, f"{label} sha256 mismatch: {actual} != {digest}")

    if manifest.get("evidence", {}).get("head") != historical_head:
        fail(errors, "manifest historical evidence head does not match evidence/head.json")
    if corrections.get("correction_head") != correction_head:
        fail(errors, "manifest correction head does not match correction-head.json")

    if not key_path.is_file():
        return manifest, historical_head, correction_head, None, None
    material = evidence.patch.read_key_material(
        public_key_path=str(key_path), for_signing=False
    )
    if not material.get("ok"):
        fail(errors, "review public key could not be read: " + str(material.get("reason")))
        return manifest, historical_head, correction_head, None, None
    if material.get("key_id") != manifest.get("evidence", {}).get("key_id"):
        fail(errors, "review public key id does not match manifest evidence key_id")

    historical_length = manifest.get("evidence", {}).get("full_chain_chain_length")
    historical_result = _verify_chain(
        errors, "historical evidence", historical_head_path, HERE / "evidence", key_path, historical_length
    )[1]
    full_length = corrections.get("full_chain_length")
    correction_result = _verify_chain(
        errors, "corrected evidence", correction_head_path, HERE / "evidence", key_path, full_length,
        require_is_head=False,
    )[1]

    if historical_result is not None:
        result = historical_result
        for key, expected in (
            ("valid", True),
            ("is_head", True),
            ("signature_status", "valid"),
            ("chain_status", "valid"),
        ):
            if result.get(key) != expected:
                fail(errors, f"historical head evidence verification {key} is {result.get(key)!r}: {result.get('error')!r}")
        if result.get("chain_length") != manifest["evidence"].get("full_chain_chain_length"):
            fail(errors, "historical chain_length differs from manifest")
        if result.get("signatures_checked") != manifest["evidence"].get("full_chain_signatures_checked"):
            fail(errors, "historical signatures_checked differs from manifest")
        if result.get("record_id") != historical_head.get("record_id"):
            fail(errors, "historical head record_id differs from committed head")
        if result.get("bundle_sha256") != historical_head.get("bundle_sha256"):
            fail(errors, "historical head bundle hash differs from committed head")
        if historical_head.get("chain_index", -1) + 1 != historical_length:
            fail(errors, "historical head chain_index is not consistent with manifest full_chain_chain_length")
    if manifest.get("evidence", {}).get("head_signature_status") != "valid":
        fail(errors, "manifest does not record head_signature_status=valid")
    if manifest.get("evidence", {}).get("full_chain_signatures_checked") != historical_head.get("chain_index", -1) + 1:
        fail(errors, "manifest historical signatures checked is not consistent with head chain_index")
    if historical_result is not None and historical_result.get("previous_bundle_sha256") != manifest.get("evidence", {}).get("previous_bundle_sha256"):
        fail(errors, "historical evidence record previous_bundle_sha256 does not match manifest")

    historical_ids = set()
    full_ids = set()
    if historical_result is not None:
        historical_ids = {item["record_id"] for item in historical_result.get("chain", [])}
    if correction_result is not None:
        full_ids = {item["record_id"] for item in correction_result.get("chain", [])}
        if not historical_ids.issubset(full_ids):
            fail(errors, "corrected full chain does not contain the historical 272-record chain")
        if correction_result.get("chain_length") != corrections.get("full_chain_length"):
            fail(errors, "corrected chain length differs from manifest")
        if correction_result.get("signatures_checked") != corrections.get("full_chain_signatures_checked"):
            fail(errors, "corrected signatures checked differs from manifest")
        if correction_result.get("chain_length") != historical_length + len(corrections.get("correction_records", [])):
            fail(errors, "corrected chain length is not historical length plus correction records")
        if correction_head.get("chain_index", -1) + 1 != corrections.get("full_chain_length"):
            fail(errors, "correction head chain_index is not consistent with manifest full chain length")
        for item in corrections.get("correction_records", []):
            if correction_head.get("record_id") == item.get("record_id") and item.get("chain_index") != correction_head.get("chain_index"):
                fail(errors, "correction head metadata differs from its chain record")
        for item in corrections.get("correction_records", []):
            if item.get("record_id") not in full_ids:
                fail(errors, "correction evidence record is missing from full chain: " + str(item.get("record_id")))
            bundle = HERE / "evidence" / (str(item.get("record_id")) + ".json")
            if not bundle.is_file():
                fail(errors, "correction evidence bundle is missing: " + str(item.get("record_id")))
            else:
                correction_record = load_json(bundle)
                if correction_record.get("bundle_sha256") != item.get("bundle_sha256"):
                    fail(errors, "correction evidence bundle sha256 mismatch: " + str(item.get("record_id")))

    evidence_files = sorted((HERE / "evidence").glob("*.json"))
    record_files = {p.stem for p in evidence_files if p.name != "head.json"}
    if full_ids and record_files != full_ids:
        missing = sorted(full_ids - record_files)
        extra = sorted(record_files - full_ids)
        if missing:
            fail(errors, "committed evidence records missing: " + ", ".join(missing[:5]))
        if extra:
            fail(errors, "unexpected committed evidence records: " + ", ".join(extra[:5]))

    entries = manifest.get("entries", {})
    counts = manifest.get("counts", {})
    if sum(counts.get("queue_states", {}).values()) != counts.get("entries_total"):
        fail(errors, "manifest queue_states do not add up to entries_total")
    if sum(counts.get("run_log_outcomes", {}).values()) != counts.get("run_log_rows"):
        fail(errors, "manifest run_log_outcomes do not add up to run_log_rows")
    if len(entries) != counts.get("entries_total"):
        fail(errors, "manifest entries count differs from entries_total")
    for ident, entry in entries.items():
        record_id = entry.get("evidence_record_id")
        if not record_id:
            fail(errors, f"manifest entry {ident} has no signed evidence record")
            continue
        if full_ids and record_id not in full_ids:
            fail(errors, f"manifest entry {ident} evidence record is not in the verified chain")
        bundle = HERE / "evidence" / (record_id + ".json")
        if not bundle.is_file():
            fail(errors, f"manifest entry {ident} evidence bundle is missing")
            continue
        record = load_json(bundle)
        if record.get("record_id") != record_id:
            fail(errors, f"manifest entry {ident} evidence record id mismatch")
        if record.get("chain_index") != entry.get("evidence_chain_index"):
            fail(errors, f"manifest entry {ident} evidence chain index mismatch")
        if record.get("bundle_sha256") != evidence.bundle_sha256(record):
            fail(errors, f"manifest entry {ident} evidence bundle hash mismatch")

    if not queue_path.is_file():
        fail(errors, "state/work-queue.json is missing")
        return manifest, historical_head, correction_head, historical_result, correction_result
    queue = load_json(queue_path)
    queue_entries = queue.get("entries", [])
    actual_entries = {entry.get("id"): entry for entry in queue_entries}
    if len(queue_entries) != len(actual_entries):
        fail(errors, "committed queue has duplicate entry ids")
    if set(actual_entries) != set(entries):
        fail(errors, "committed queue entry ids differ from manifest entries")
    else:
        for ident, expected in entries.items():
            actual = actual_entries[ident]
            for field, actual_value in (
                ("state", actual.get("state")),
                ("target", actual.get("target")),
                ("reason", actual.get("reason")),
            ):
                if actual_value != expected.get(field):
                    fail(errors, f"committed queue entry {ident} {field} differs from manifest")
                    break
            ref = actual.get("evidence_ref") if isinstance(actual.get("evidence_ref"), dict) else {}
            if ref.get("record_id") != expected.get("evidence_record_id"):
                fail(errors, f"committed queue entry {ident} evidence record differs from manifest")
            if ref.get("chain_index") != expected.get("evidence_chain_index"):
                fail(errors, f"committed queue entry {ident} evidence index differs from manifest")
    states = {}
    for entry in queue_entries:
        states[entry.get("state")] = states.get(entry.get("state"), 0) + 1
    if states != counts.get("queue_states"):
        fail(errors, f"committed queue states {states} differ from manifest {counts.get('queue_states')}")

    rows = []
    if not run_log_path.is_file():
        fail(errors, "state/work-queue-runs.jsonl is missing")
    else:
        rows = [json.loads(line) for line in run_log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        outcomes = {}
        for row in rows:
            outcome = row.get("outcome")
            outcomes[outcome] = outcomes.get(outcome, 0) + 1
            ref = row.get("evidence_ref") if isinstance(row.get("evidence_ref"), dict) else {}
            if ref.get("record_id") and full_ids and ref.get("record_id") not in full_ids:
                fail(errors, f"run log row {row.get('entry_id')} evidence record is not in the verified chain")
        if len(rows) != counts.get("run_log_rows"):
            fail(errors, "committed run log row count differs from manifest")
        if outcomes != counts.get("run_log_outcomes"):
            fail(errors, "committed run log outcomes differ from manifest")
    if corrections.get("historical_counts", {}).get("run_log_rows", 0) > len(rows):
        fail(errors, "committed run log lost historical rows")

    print(
        "COMMITTED_RECORD_OK",
        json.dumps(
            {
                "record_id": historical_head["record_id"],
                "chain_index": historical_head.get("chain_index"),
                "head_signature_status": manifest["evidence"]["head_signature_status"],
                "full_chain_chain_length": manifest["evidence"]["full_chain_chain_length"],
                "full_chain_signatures_checked": manifest["evidence"]["full_chain_signatures_checked"],
                "historical_chain_length": manifest["evidence"]["full_chain_chain_length"],
                "historical_chain_signatures_checked": manifest["evidence"]["full_chain_signatures_checked"],
                "correction_full_chain_length": corrections.get("full_chain_length"),
                "correction_full_chain_signatures_checked": corrections.get("full_chain_signatures_checked"),
                "correction_head_record_id": correction_head.get("record_id"),
                "correction_head_chain_index": correction_head.get("chain_index"),
                "entry_evidence_records_checked": len(entries),
                "queue_states": states,
                "run_log_rows": len(rows),
                "evidence_head_file_sha256": manifest["digests"]["evidence_head_file_sha256"],
                "evidence_bundle_file_sha256": manifest["digests"]["evidence_bundle_file_sha256"],
                "queue_sha256": manifest["digests"]["queue_sha256"],
                "run_log_sha256": manifest["digests"]["run_log_sha256"],
            },
            sort_keys=True,
        ),
    )
    return manifest, historical_head, correction_head, historical_result, correction_result


def verify_state(manifest, historical_head, correction_head, state):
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
        if live_head != correction_head:
            fail(errors, "state evidence head differs from committed correction head")
        live_bundle = state / "evidence" / (live_head.get("record_id", "") + ".json")
        if not live_bundle.is_file():
            fail(errors, "state evidence head bundle is missing")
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
            expected_length = manifest.get("corrections", {}).get("full_chain_length")
            if result.get("chain_length") != expected_length:
                fail(errors, "live state chain_length differs from manifest")
            if result.get("signatures_checked") != expected_length:
                fail(errors, "live state signatures_checked differs from manifest")
            if result.get("record_id") != correction_head.get("record_id"):
                fail(errors, "live state head record_id differs from committed correction head")
            if result.get("bundle_sha256") != correction_head.get("bundle_sha256"):
                fail(errors, "live state head bundle hash differs from committed correction head")
    queue = load_json(state / "work-queue.json")
    states = {}
    for entry in queue.get("entries", []):
        states[entry.get("state")] = states.get(entry.get("state"), 0) + 1
    expected = manifest["counts"]["queue_states"]
    if states != expected:
        fail(errors, f"state queue states {states} differ from manifest {expected}")
    actual_entries = {entry.get("id"): entry for entry in queue.get("entries", [])}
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
    parser.add_argument("--state", help="optional live corrected drain state directory to compare with manifest")
    args = parser.parse_args()
    errors = []
    manifest, historical_head, correction_head, _, _ = verify_committed(errors)
    if args.state:
        errors.extend(verify_state(manifest, historical_head, correction_head, args.state))
    if errors:
        print(f"VERIFY_DRAIN FAIL errors={len(errors)}")
        return 1
    print("VERIFY_DRAIN PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
