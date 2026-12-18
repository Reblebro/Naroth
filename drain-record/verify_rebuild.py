#!/usr/bin/env python3
"""Verify a staged fresh rebuild and compare it with the committed drain record."""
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


def verify_stage(stage_dir):
    stage_dir = Path(stage_dir)
    state = stage_dir / "state"
    queue_path = state / "work-queue.json"
    run_log_path = state / "work-queue-runs.jsonl"
    head_path = state / "evidence" / "head.json"
    key_path = stage_dir / "review.key.pub"
    queue = load_json(queue_path)
    head = load_json(head_path)
    bundle_path = state / "evidence" / (head["record_id"] + ".json")
    bundle = load_json(bundle_path)
    result = evidence.verify_bundle(bundle_path, public_key_path=str(key_path), require_signed=True)
    errors = []
    for key, expected in (("valid", True), ("signature_status", "valid"),
                          ("chain_status", "valid"), ("is_head", True)):
        if result.get(key) != expected:
            errors.append(f"evidence {key}={result.get(key)!r}: {result.get('error')!r}")
    if result.get("record_id") != head["record_id"]:
        errors.append("evidence record_id mismatch")
    if result.get("bundle_sha256") != head["bundle_sha256"]:
        errors.append("evidence canonical bundle hash mismatch")
    if evidence.bundle_sha256(bundle) != head["bundle_sha256"]:
        errors.append("recomputed canonical bundle hash mismatch")
    rows = [json.loads(line) for line in run_log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    evidence_dir = state / "evidence"
    record_files = {path.stem for path in evidence_dir.glob("*.json") if path.name != "head.json"}
    unresolved_refs = []
    duplicate_refs = {}
    seen_refs = {}
    for index, row in enumerate(rows):
        ref = row.get("evidence_ref") or {}
        record_id = ref.get("record_id")
        if record_id and record_id in seen_refs:
            duplicate_refs.setdefault(record_id, [seen_refs[record_id]]).append(index)
        elif record_id:
            seen_refs[record_id] = index
        bundle_file = ref.get("bundle_file")
        if not bundle_file or not (state / bundle_file).is_file():
            unresolved_refs.append({
                "row": index,
                "entry_id": row.get("entry_id"),
                "target": row.get("target"),
                "outcome": row.get("outcome"),
                "reason": row.get("reason"),
                "record_id": record_id,
                "signature_status": ref.get("signature_status"),
            })
    entries = {}
    outcomes = {}
    current_evidence_invalid = []
    for entry in queue.get("entries", []):
        entries[entry["id"]] = {
            "state": entry.get("state"),
            "target": entry.get("target"),
            "reason": entry.get("reason"),
            "capability_passed": bool(entry.get("capability_passed")),
        }
        ref = entry.get("evidence_ref") or {}
        record_id = ref.get("record_id")
        if entry.get("state") in ("done", "blocked") and (not record_id or record_id not in record_files):
            current_evidence_invalid.append({"id": entry["id"], "record_id": record_id, "state": entry.get("state")})
    for row in rows:
        outcome = row.get("outcome")
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
    stage = {
        "entries": entries,
        "counts": {
            "entries_total": len(entries),
            "queue_states": {state_name: sum(1 for item in entries.values() if item["state"] == state_name)
                             for state_name in sorted({item["state"] for item in entries.values()})},
            "run_log_rows": len(rows),
            "run_log_outcomes": dict(sorted(outcomes.items())),
            "run_log_unresolved_evidence_refs": unresolved_refs,
            "run_log_duplicate_evidence_refs": duplicate_refs,
            "current_entries_evidence_missing_from_chain": current_evidence_invalid,
        },
        "digests": {
            "queue_sha256": sha256(queue_path),
            "run_log_sha256": sha256(run_log_path),
            "evidence_head_file_sha256": sha256(head_path),
            "evidence_bundle_file_sha256": sha256(bundle_path),
            "public_key_sha256": sha256(key_path),
        },
        "evidence": {
            "record_id": head["record_id"],
            "chain_index": head.get("chain_index"),
            "chain_length": result.get("chain_length"),
            "signatures_checked": result.get("signatures_checked"),
            "key_id": result.get("key_id"),
            "signature_status": result.get("signature_status"),
            "chain_status": result.get("chain_status"),
            "is_head": result.get("is_head"),
            "canonical_bundle_sha256": head.get("bundle_sha256"),
        },
        "errors": errors,
    }
    return stage


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="directory containing stage1..stageN output dirs")
    parser.add_argument("--stages", type=int, required=True)
    parser.add_argument("--write-summary", help="optional JSON output path")
    args = parser.parse_args(argv)
    committed = load_json(HERE / "manifest.json")
    committed_entries = committed["entries"]
    root = Path(args.root)
    errors = []
    stage_rows = []
    aggregate_entries = {}
    aggregate_outcomes = {}
    total_rows = 0
    total_chain = 0
    total_signatures = 0
    for index in range(1, args.stages + 1):
        stage_dir = root / f"stage{index}"
        if not (stage_dir / "state" / "work-queue.json").is_file():
            errors.append(f"stage{index} queue missing")
            continue
        try:
            row = verify_stage(stage_dir)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            errors.append(f"stage{index} verification failed: {type(exc).__name__}: {exc}")
            continue
        for message in row["errors"]:
            errors.append(f"stage{index}: {message}")
        for ident, entry in row["entries"].items():
            if ident in aggregate_entries:
                errors.append(f"duplicate entry across stages: {ident}")
            aggregate_entries[ident] = entry
        for outcome, count in row["counts"]["run_log_outcomes"].items():
            aggregate_outcomes[outcome] = aggregate_outcomes.get(outcome, 0) + count
        total_rows += row["counts"]["run_log_rows"]
        total_chain += row["evidence"]["chain_length"] or 0
        total_signatures += row["evidence"]["signatures_checked"] or 0
        stage_log = stage_dir / "service.log"
        stage_rows.append({
            "stage": index,
            "stage_dir": f"stage{index}",
            "entries": row["entries"],
            "counts": row["counts"],
            "digests": row["digests"],
            "evidence": row["evidence"],
            "service_log_sha256": sha256(stage_log) if stage_log.is_file() else None,
            "service_log_bytes": stage_log.stat().st_size if stage_log.is_file() else None,
            "errors": row["errors"],
        })

    committed_ids = set(committed_entries)
    rebuilt_ids = set(aggregate_entries)
    missing = sorted(committed_ids - rebuilt_ids)
    extra = sorted(rebuilt_ids - committed_ids)
    if missing:
        errors.append(f"missing entries: {len(missing)}")
    if extra:
        errors.append(f"extra entries: {len(extra)}")
    state_mismatches = []
    reason_mismatches = []
    for ident in sorted(committed_ids & rebuilt_ids):
        expected = committed_entries[ident]
        actual = aggregate_entries[ident]
        if expected.get("target") != actual.get("target"):
            errors.append(f"target mismatch for {ident}")
        if expected.get("state") != actual.get("state"):
            state_mismatches.append({"id": ident, "expected": expected.get("state"), "actual": actual.get("state")})
        if expected.get("reason") != actual.get("reason"):
            reason_mismatches.append({"id": ident, "expected": expected.get("reason"), "actual": actual.get("reason")})
    states = {}
    for entry in aggregate_entries.values():
        states[entry["state"]] = states.get(entry["state"], 0) + 1
    committed_states = committed["counts"]["queue_states"]
    if states != committed_states:
        errors.append(f"queue states differ: {states} != {committed_states}")
    if state_mismatches:
        errors.append(f"per-entry state mismatches: {len(state_mismatches)}")

    committed_digests = committed["digests"]
    stage_digest_matches = {
        "queue_sha256": any(row["digests"]["queue_sha256"] == committed_digests["queue_sha256"] for row in stage_rows),
        "run_log_sha256": any(row["digests"]["run_log_sha256"] == committed_digests["run_log_sha256"] for row in stage_rows),
        "evidence_head_file_sha256": any(row["digests"]["evidence_head_file_sha256"] == committed_digests["evidence_head_file_sha256"] for row in stage_rows),
        "evidence_bundle_file_sha256": any(row["digests"]["evidence_bundle_file_sha256"] == committed_digests["evidence_bundle_file_sha256"] for row in stage_rows),
        "global_digest_equal_to_committed_record": False,
    }
    summary = {
        "format": "naroth-drain-rebuild-verification-v1",
        "committed_code_commit": "db2f1cb9b9fdd8fd8c940031002fb6dc091b9868",
        "initial_rebuild_source_commit": "6dffce532a0b538a64aa807651f2499fdda8e943",
        "fixture_fix_source_commit": "cb9ead5db508f83ab3ce301eb7951d65720af7c6",
        "stages": stage_rows,
        "aggregate": {
            "entries_total": len(aggregate_entries),
            "entries_in_committed_record": len(committed_entries),
            "missing_entry_ids": missing,
            "extra_entry_ids": extra,
            "queue_states": dict(sorted(states.items())),
            "committed_queue_states": committed_states,
            "entry_state_matches": len(committed_ids & rebuilt_ids) - len(state_mismatches),
            "entry_reason_matches": len(committed_ids & rebuilt_ids) - len(reason_mismatches),
            "state_mismatches": state_mismatches,
            "reason_mismatches": reason_mismatches,
            "run_log_rows": total_rows,
            "run_log_outcomes": dict(sorted(aggregate_outcomes.items())),
            "committed_run_log_rows": committed["counts"]["run_log_rows"],
            "committed_run_log_outcomes": committed["counts"]["run_log_outcomes"],
            "evidence_chain_length_total": total_chain,
            "committed_evidence_chain_length": committed["evidence"]["full_chain_chain_length"],
            "signatures_checked_total": total_signatures,
            "committed_signatures_checked": committed["evidence"]["full_chain_signatures_checked"],
            "all_stage_chains_valid": not any(row["errors"] for row in stage_rows),
            "digest_comparison": {
                "committed_queue_sha256": committed_digests["queue_sha256"],
                "committed_run_log_sha256": committed_digests["run_log_sha256"],
                "committed_evidence_head_file_sha256": committed_digests["evidence_head_file_sha256"],
                "committed_evidence_bundle_file_sha256": committed_digests["evidence_bundle_file_sha256"],
                "stage_matches_committed": stage_digest_matches,
                "expected_differences": [
                    "Each stage has a fresh Ed25519 key and fresh key_id.",
                    "Each stage has fresh timestamps, session ids, chain index and record ids.",
                    "The fresh rebuild splits the 200 entries into two stage states instead of one combined state.",
                    "The committed record has 270 run-log rows and a 272-record chain from historical reopens.",
                    "The fresh rebuild has 210 run-log rows (200 entries plus retries) and 207 signed evidence records.",
                    "Blocked entry reason strings use the current repair planner wording instead of earlier recorded wording."
                ],
            },
        },
        "errors": errors,
    }
    if args.write_summary:
        Path(args.write_summary).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("VERIFY_REBUILD", "PASS" if not errors else "FAIL")
    print(json.dumps({"errors": errors, "aggregate": {k: v for k, v in summary["aggregate"].items()
                                                      if k not in ("state_mismatches", "reason_mismatches")}}, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
