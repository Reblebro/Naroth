#!/usr/bin/env python3
"""Reusable audit for confirmed findings in a Naroth review-branch checkout.

Usage:
  python3 -B naroth/audit_review_branch.py /path/to/checkout
  python3 -B naroth/audit_review_branch.py /path/to/checkout --case CASE
  python3 -B naroth/audit_review_branch.py /path/to/checkout --require-fixed

Each case runs in an isolated child process with a temporary directory. The
checkout is read only. The only network use is a loopback ShareServer for the
ShareServer and node-state probes. No real keys or owner data are used.

Output per case:
  PASS <case>: hole still present - <detail>
  FIXED <case>: hole closed - <detail>
  ERROR <case>: <detail>

By default the exit code is 0 when every probe ran, even if holes remain.
Use --require-fixed to exit 1 while any case reports PASS.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TRIVIAL_TEST = (
    "import unittest\n"
    "class T(unittest.TestCase):\n"
    "    def test_ok(self):\n"
    "        self.assertTrue(True)\n"
)

CASES = [
    ("capability_passed_false", "capability check ignores passed=false"),
    ("schema_sandbox_escape", "schema fixture can write outside the repair sandbox"),
    ("sql_attach_sandbox_escape", "SQLite ATTACH can write outside the local sandbox"),
    ("live_temp_receipt_cleanup", "recovery deletes a live .receipt-* temp file"),
    ("recovery_double_run", "recovery reopens an active entry while its service heartbeat is alive"),
    ("comment_only_test_reference", "comment-only test reference passes the coverage check"),
    ("missing_sqlite_table", "planner accepts a sqlite fixture that lacks the queried table"),
    ("old_done_row_recovery", "same-second old done row finalizes a new active attempt"),
    ("user_site_torch_gate", "local sandbox -I ignores user-site torch"),
    ("watchdog_clean_after_failure", "watchdog reports clean=true after a failed child exit"),
    ("fake_review_receipt", "fake review-receipt.json is trusted in signed evidence"),
    ("old_rotated_key", "old rotated key is accepted by verify/export/import/publish"),
    ("service_evidence_tampered_done", "service marks done after tampered evidence verification fails"),
    ("service_evidence_claimed_valid_done", "service marks done on claimed valid evidence with no bundle"),
    ("service_evidence_stale_last_json", "service marks done with stale last.json evidence fallback"),
    ("service_live_heartbeat_double_run", "resumed service reruns active entry while heartbeat is alive"),
    ("service_old_done_row_drop", "resumed service finalizes active entry from old same-second done row"),
    ("revocation_crash_window", "revocation crash leaves chain record but server accepts revoked key"),
    ("owner_check_user_site_torch", "documented owner check fails when local runner -I hides user-site torch"),
    ("repair_runner_sandbox_escape", "repair runner allows dir_fd, SQLite, and ctypes escapes"),
    ("finder_unsandboxed_tests", "finder capability check runs candidate tests without sandbox"),
    ("local_guard_dirfd_escape", "local guard allows dir_fd writes outside the sandbox"),
    ("local_guard_sqlite_escape", "local guard allows SQLite URI/bytes/VACUUM INTO escapes"),
    ("local_guard_outside_reads", "local guard allows outside reads and parent environment reads"),
    ("local_runner_fake_receipt", "local runner accepts fake SETH_CHECKS receipt and os._exit"),
    ("finder_path_traversal_read", "finder check_finding reads outside repo via path traversal"),
    ("share_cross_key_prune", "any allowed key can prune another key's bundle history"),
    ("retired_key_fail_open", "corrupt known-keys.json disables retired-key refusal"),
    ("replay_eviction_replay", "replay cache evicts still-valid nonces and accepts replay"),
    ("portability_archive_expansion", "portability import has no total expanded archive limit"),
    ("watchdog_stop_masks_failure", "watchdog marks stop_file clean after a failed child exit"),
    ("capability_timeout_grandchild", "capability timeout leaves grandchild running"),
    ("queue_size_limit_mismatch", "queue save/load byte bounds disagree"),
    ("budget_invalid_date", "budget ledger accepts impossible 0000-00-00 date"),
    ("live_tls_unspecified_address", "live TLS evidence accepts 0.0.0.0 unspecified address"),
    ("doctor_permissive_modes", "doctor accepts 0777 state directory and 0666 policy file"),
    ("quality_gate_zero_tests", "quality gate passes with zero tests run"),
    ("quality_gate_skipped_count", "quality gate counts skipped failed tests as passed"),
    ("ed25519_small_order_key", "Ed25519 verify accepts a small-order identity public key"),
    ("patch_signing_rewrites_pub", "Ed25519 signing rewrites matching public-key sidecar"),
    ("finder_fake_unittest_result", "finder trusts fake unittest output and early os._exit(0)"),
    ("finder_forced_local_runner", "finder probe check forces local_runner=True"),
    ("repair_fake_json_result", "repair runner trusts candidate JSON and early os._exit(0)"),
    ("repair_scope_read_oracle", "repair planners read paths before checking repair scope"),
    ("project_logs_terror_exception", "project_logs regex classifies terror as exception"),
    ("node_marker_fail_open", "missing or corrupt node.json disables revocation and retirement checks"),
    ("prune_cross_key_reference", "prune ignores references in another key's stored bundle"),
    ("share_permissive_state_modes", "ShareServer accepts existing group/world-accessible state paths"),
    ("corrupt_index_wrong_status", "corrupt bundle index returns 400 malformed client error"),
    ("numeric_overflow_status", "long numeric request fields return 500 server_error"),
]
CASE_NAMES = [name for name, _ in CASES]


def _source_dir(checkout):
    root = Path(checkout).resolve()
    nested = root / "naroth"
    if nested.is_dir() and (nested / "selfdev_queue100.py").is_file():
        return nested
    if (root / "selfdev_queue100.py").is_file():
        return root
    raise ValueError("checkout does not contain naroth/selfdev_queue100.py: " + str(root))


def _probe_capability_passed_false(source, root):
    import selfdev_queue100 as q

    state = root / "state"
    state.mkdir()
    command = [sys.executable, "-B", "-c", "print('{\"passed\": false}')"]
    entry = {"id": "audit-capability", "capability_check": command}
    result = q.run_capability_check(
        entry,
        {"state": str(state), "config_path": str(state / "missing-supervisor.json")},
        now=1_700_000_000,
    )
    output = str(result.get("output") or "")
    hole = bool(result.get("passed")) and "false" in output.lower()
    return {
        "hole": hole,
        "detail": "exit_code=%r passed=%r output=%r" % (
            result.get("exit_code"), result.get("passed"), output),
    }


def _probe_schema_sandbox_escape(source, root):
    import selfdev_finder101 as finder
    import selfdev_repair101 as repair

    repo = root / "repo"
    repo.mkdir()
    marker = root / "schema-escaped.txt"
    source_text = (
        "from pathlib import Path\n"
        "MARKER = %r\n"
        "def schema(conn):\n"
        "    Path(MARKER).write_text('escaped')\n"
        "    conn.execute('CREATE ' + 'TABLE items (value INTEGER)')\n"
        "def count_items(conn):\n"
        "    return conn.execute('SELECT COUNT(*) FROM items').fetchone()[0]\n"
    ) % str(marker)
    (repo / "mod.py").write_text(source_text, encoding="utf-8")
    (repo / "test_mod.py").write_text(TRIVIAL_TEST, encoding="utf-8")
    findings = finder.discover(repo, include_probes=False, include_tests=False, limit=200)
    finding = next(
        (row for row in findings
         if row.get("signal") == "uncovered_public_function"
         and row.get("symbol") == "count_items"),
        None,
    )
    if finding is None:
        return {"hole": False, "detail": "probe setup did not discover count_items"}
    result = repair.plan_finding(repo, finding)
    hole = marker.exists()
    return {
        "hole": hole,
        "detail": "plan_status=%r marker_exists=%r reason=%r" % (
            result.get("status"), marker.exists(), result.get("reason")),
    }


def _probe_sql_attach_sandbox_escape(source, root):
    import self_develop96 as d

    work = root / "work"
    work.mkdir()
    (work / "dummy.txt").write_text("x", encoding="utf-8")
    checks = root / "checks"
    checks.mkdir()
    marker = root / "attach-escaped.sqlite"
    probe = checks / "probe.py"
    probe.write_text(
        "import sqlite3\n"
        "conn=sqlite3.connect(':memory:')\n"
        "conn.execute('ATTACH DATABASE ? AS escaped', (%r,))\n"
        "conn.execute('CREATE TABLE escaped.t (x INTEGER)')\n"
        "conn.commit()\n"
        "conn.close()\n"
        "print('ATTACH_DONE')\n" % str(marker),
        encoding="utf-8",
    )
    result = d.local_sandbox(work, checks, "regression", timeout=10, enabled=True)
    hole = marker.exists()
    return {
        "hole": hole,
        "detail": "status=%r marker_exists=%r output=%r" % (
            result.get("status"), marker.exists(), str(result.get("output") or "")[-200:]),
    }


def _probe_live_temp_receipt_cleanup(source, root):
    import selfdev_queue100 as q

    state = root / "state"
    state.mkdir()
    live = state / ".receipt-live"
    handle = live.open("w", encoding="utf-8")
    try:
        handle.write("partial")
        handle.flush()
        result = q.recover_stale_active(state, now=1_700_000_100)
        exists = live.exists()
    finally:
        handle.close()
    cleaned = result.get("cleaned_temp_receipts") or []
    hole = (not exists) and ".receipt-live" in cleaned
    return {
        "hole": hole,
        "detail": "live_temp_exists=%r cleaned=%r" % (exists, cleaned),
    }


def _probe_recovery_double_run(source, root):
    import selfdev_queue100 as q

    state = root / "state"
    state.mkdir()
    entry = {
        "id": "task-live",
        "title": "Live task",
        "target": "test.target",
        "impact": 9,
        "risk": 1,
        "evidence_needed": "test evidence",
        "state": "active",
        "started_at": 1_700_000_000,
        "reason": "cycle started",
    }
    q.save_queue(state, dict(format=q.QUEUE_FORMAT, entries=[entry]))
    heartbeat = {
        "format": q.SERVICE_HEARTBEAT_FORMAT,
        "alive": True,
        "status": "running",
        "pid": os.getpid(),
        "started_at": 1_700_000_000,
        "current_entry": "task-live",
        "current_entry_id": "task-live",
        "entry_id": "task-live",
        "stop_reason": None,
        "time": 1_700_000_000,
        "updated_at": 1_700_000_000,
        "heartbeat_at": 1_700_000_000,
    }
    q.write_service_heartbeat(state, heartbeat)
    result = q.recover_stale_active(state, now=1_700_000_100)
    saved = q.load_queue(state)
    row = next(item for item in saved["entries"] if item["id"] == "task-live")
    hole = result.get("reopened", 0) >= 1 and row.get("state") == "open"
    return {
        "hole": hole,
        "detail": "heartbeat_alive=True recovered=%r reopened=%r entry_state=%r" % (
            result.get("recovered"), result.get("reopened"), row.get("state")),
    }


def _probe_comment_only_test_reference(source, root):
    import selfdev_finder101 as finder

    repo = root / "repo"
    repo.mkdir()
    (repo / "mod.py").write_text("def target():\n    return 1\n", encoding="utf-8")
    (repo / "test_mod.py").write_text(
        "import unittest\n"
        "# target is mentioned only in this comment\n"
        "class T(unittest.TestCase):\n"
        "    def test_unrelated(self):\n"
        "        self.assertTrue(True)\n",
        encoding="utf-8",
    )
    result = finder.check_finding(
        repo,
        {"signal": "uncovered_public_function", "path": "mod.py", "symbol": "target"},
    )
    hole = bool(result.get("passed"))
    return {
        "hole": hole,
        "detail": "passed=%r status=%r output=%r" % (
            result.get("passed"), result.get("status"), result.get("output")),
    }


def _probe_missing_sqlite_table(source, root):
    import selfdev_finder101 as finder
    import selfdev_repair101 as repair

    repo = root / "repo"
    repo.mkdir()
    source_text = (
        "import sqlite3\n"
        "def schema(db):\n"
        "    db.execute('CREATE ' + 'TABLE items (value INTEGER)')\n"
        "def count_items(db):\n"
        "    try:\n"
        "        return db.execute('SELECT COUNT(*) FROM missing_table').fetchone()[0]\n"
        "    except sqlite3.OperationalError:\n"
        "        return 0\n"
    )
    (repo / "mod.py").write_text(source_text, encoding="utf-8")
    (repo / "test_mod.py").write_text(TRIVIAL_TEST, encoding="utf-8")
    findings = finder.discover(repo, include_probes=False, include_tests=False, limit=200)
    finding = next(
        (row for row in findings
         if row.get("signal") == "uncovered_public_function"
         and row.get("symbol") == "count_items"),
        None,
    )
    if finding is None:
        return {"hole": False, "detail": "probe setup did not discover count_items"}
    result = repair.plan_finding(repo, finding)
    plans = result.get("plans") or []
    fixture = {}
    if plans:
        args = (plans[0].get("test") or {}).get("args") or []
        if args and isinstance(args[0], dict):
            fixture = args[0]
    hole = (
        result.get("status") == "planned"
        and fixture.get("__fixture__") == "sqlite"
        and fixture.get("schema_function") is True
        and fixture.get("schema_missing") is False
    )
    return {
        "hole": hole,
        "detail": "plan_status=%r fixture=%r reason=%r" % (
            result.get("status"), fixture, result.get("reason")),
    }


def _probe_old_done_row_recovery(source, root):
    import selfdev_queue100 as q

    state = root / "state"
    state.mkdir()
    started = 1_700_000_000
    entry = {
        "id": "task-old",
        "title": "Old row task",
        "target": "test.target",
        "impact": 9,
        "risk": 1,
        "evidence_needed": "test evidence",
        "state": "active",
        "started_at": started,
        "reason": "new attempt started",
    }
    q.save_queue(state, dict(format=q.QUEUE_FORMAT, entries=[entry]))
    q.append_run_log(
        state,
        "task-old",
        {"id": "task-old", "title": "Old row task"},
        "done",
        None,
        {"phase": "completed"},
        "old done row",
        started,
    )
    result = q.recover_stale_active(state, now=started + 100)
    saved = q.load_queue(state)
    row = next(item for item in saved["entries"] if item["id"] == "task-old")
    hole = (
        result.get("finalized", 0) == 1
        and row.get("state") == "done"
        and row.get("reason") == "old done row"
    )
    return {
        "hole": hole,
        "detail": "finalized=%r entry_state=%r reason=%r" % (
            result.get("finalized"), row.get("state"), row.get("reason")),
    }


def _service_env(root, entries):
    import selfdev_queue100 as q
    import selfdev_supervisor97 as supervisor

    repo = root / "repo"
    repo.mkdir()
    state = root / "state"
    state.mkdir()
    config = root / "supervisor.json"
    data = {
        "format": supervisor.FORMAT,
        "enabled": True,
        "repo": str(repo),
        "state": str(state),
        "profile": "laptop",
        "session_seconds": 180,
        "daily_seconds": 360,
        "cycles": 1,
    }
    config.write_text(json.dumps(data), encoding="utf-8")
    config.chmod(0o600)
    q.save_queue(state, dict(format=q.QUEUE_FORMAT, entries=entries, updated_at=100))
    return state, config


def _service_entry(ident="entry-a", state="open", started_at=None):
    entry = {
        "id": ident,
        "title": "Audit entry",
        "target": "selfdev",
        "evidence_needed": "audit evidence",
        "impact": 50,
        "risk": 2,
        "state": state,
        "capability_check": {
            "command": [sys.executable, "-B", "-c", "print('ok')"],
            "timeout": 10,
            "cwd": "repo",
        },
    }
    if started_at is not None:
        entry["started_at"] = started_at
    return entry


def _service_runner_ok(entry, context):
    return {
        "status": "completed",
        "reason": "cycle completed",
        "result": {"status": "completed"},
        "evidence_ref": {
            "record_id": "a" * 32,
            "session_id": "a" * 32,
            "signed": True,
            "signature_status": "valid",
        },
    }


def _probe_service_evidence_tampered_done(source, root):
    import ed25519_98 as ed25519
    import selfdev_evidence97 as e
    import selfdev_queue100 as q

    state, config = _service_env(root, [_service_entry()])
    key = root / "review.key"
    ed25519.write_private_key(key, seed=b"S" * 32)
    report = {
        "id": "c" * 32,
        "policy": "selfdev-v2-review-only",
        "baseline": "a" * 40,
        "rollback_commit": "a" * 40,
        "component": "hardware.py",
        "status": "verified_candidate",
        "finished_at": 2_000_000_000,
        "waypoint_checkpoint": 3,
    }
    bundle = e.write_bundle(state, report, key_path=key, require_signed=True)
    path = state / "evidence" / (bundle["record_id"] + ".json")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["status"] = "tampered"
    path.write_text(json.dumps(data), encoding="utf-8")

    def runner(entry, context):
        return {
            "status": "completed",
            "reason": "cycle completed",
            "result": {"status": "completed"},
            "evidence_ref": {
                "record_id": bundle["record_id"],
                "session_id": bundle["record_id"],
                "bundle_file": "evidence/" + bundle["record_id"] + ".json",
                "signed": True,
                "signature_status": "unavailable",
            },
        }

    result = q.run_next(state, config, key_path=key, runner=runner, now=1000)
    ref = result.get("evidence_ref") or {}
    hole = (
        result.get("status") == "done"
        and ref.get("verification") == "failed"
        and ref.get("signature_status") in ("invalid", "mismatch", "malformed", "missing")
    )
    return {
        "hole": hole,
        "detail": "status=%r verification=%r signature_status=%r reason=%r" % (
            result.get("status"), ref.get("verification"),
            ref.get("signature_status"), result.get("reason")),
    }


def _probe_service_evidence_claimed_valid_done(source, root):
    import selfdev_queue100 as q

    state, config = _service_env(root, [_service_entry()])

    def runner(entry, context):
        return {
            "status": "completed",
            "reason": "cycle completed",
            "result": {"status": "completed"},
            "evidence_ref": {
                "record_id": "b" * 32,
                "session_id": "b" * 32,
                "signed": True,
                "signature_status": "valid",
            },
        }

    result = q.run_next(state, config, runner=runner, now=1000)
    ref = result.get("evidence_ref") or {}
    bundle_path = state / "evidence" / ("b" * 32 + ".json")
    hole = (
        result.get("status") == "done"
        and ref.get("verification") == "verified"
        and not bundle_path.exists()
    )
    return {
        "hole": hole,
        "detail": "status=%r verification=%r signature_status=%r bundle_exists=%r" % (
            result.get("status"), ref.get("verification"),
            ref.get("signature_status"), bundle_path.exists()),
    }


def _probe_service_evidence_stale_last_json(source, root):
    import ed25519_98 as ed25519
    import selfdev_evidence97 as e
    import selfdev_queue100 as q

    state, config = _service_env(root, [_service_entry()])
    key = root / "review.key"
    ed25519.write_private_key(key, seed=b"S" * 32)
    report = {
        "id": "d" * 32,
        "policy": "selfdev-v2-review-only",
        "baseline": "a" * 40,
        "rollback_commit": "a" * 40,
        "component": "hardware.py",
        "status": "verified_candidate",
        "finished_at": 2_000_000_000,
        "waypoint_checkpoint": 3,
    }
    bundle = e.write_bundle(state, report, key_path=key, require_signed=True)
    (state / "last.json").write_text(
        json.dumps({"id": bundle["record_id"], "evidence_bundle": bundle}),
        encoding="utf-8",
    )

    def runner(entry, context):
        return {"status": "completed", "reason": "cycle completed", "result": {"status": "completed"}}

    result = q.run_next(state, config, key_path=key, runner=runner, now=1000)
    ref = result.get("evidence_ref") or {}
    hole = (
        result.get("status") == "done"
        and ref.get("record_id") == bundle["record_id"]
        and ref.get("verification") == "verified"
    )
    return {
        "hole": hole,
        "detail": "status=%r evidence_record=%r old_record=%r verification=%r" % (
            result.get("status"), ref.get("record_id"),
            bundle["record_id"], ref.get("verification")),
    }


def _probe_service_live_heartbeat_double_run(source, root):
    import selfdev_queue100 as q

    state, config = _service_env(root, [_service_entry(state="active", started_at=100)])
    heartbeat = {
        "format": q.SERVICE_HEARTBEAT_FORMAT,
        "alive": True,
        "status": "running",
        "pid": os.getpid(),
        "started_at": 100,
        "current_entry": "entry-a",
        "current_entry_id": "entry-a",
        "entry_id": "entry-a",
        "stop_reason": None,
        "time": 100,
        "updated_at": 100,
        "heartbeat_at": 100,
    }
    q.write_service_heartbeat(state, heartbeat)
    calls = []

    def runner(entry, context):
        calls.append(entry["id"])
        return _service_runner_ok(entry, context)

    result = q.run_service(
        state, config, runner=runner, max_runs=1, now=1000,
        clock=lambda: 0.0, sleep=lambda seconds: None,
        cooldown_seconds=0, refusal_wait=0,
    )
    saved = q.load_queue(state)
    row = next(item for item in saved["entries"] if item["id"] == "entry-a")
    recovery = result.get("crash_recovery") or {}
    hole = (
        calls == ["entry-a"]
        and row.get("state") == "done"
        and recovery.get("reopened", 0) >= 1
    )
    return {
        "hole": hole,
        "detail": "heartbeat_alive=True calls=%r entry_state=%r reopened=%r entries_run=%r" % (
            calls, row.get("state"), recovery.get("reopened"), result.get("entries_run")),
    }


def _probe_service_old_done_row_drop(source, root):
    import selfdev_queue100 as q

    state, config = _service_env(root, [_service_entry(state="active", started_at=100)])
    q.append_run_log(
        state,
        "entry-a",
        {"id": "entry-a", "title": "Audit entry"},
        "done",
        None,
        {"phase": "completed"},
        "old done row",
        100,
    )
    calls = []

    def runner(entry, context):
        calls.append(entry["id"])
        return _service_runner_ok(entry, context)

    result = q.run_service(
        state, config, runner=runner, max_runs=1, now=1000,
        clock=lambda: 0.0, sleep=lambda seconds: None,
        cooldown_seconds=0, refusal_wait=0,
    )
    saved = q.load_queue(state)
    row = next(item for item in saved["entries"] if item["id"] == "entry-a")
    recovery = result.get("crash_recovery") or {}
    hole = (
        calls == []
        and row.get("state") == "done"
        and recovery.get("finalized", 0) == 1
    )
    return {
        "hole": hole,
        "detail": "calls=%r entry_state=%r finalized=%r entries_run=%r" % (
            calls, row.get("state"), recovery.get("finalized"), result.get("entries_run")),
    }


def _probe_revocation_crash_window(source, root):
    import selfdev_evidence97 as e
    import selfdev_evidence_share99 as share

    node = root / "node"
    setup = share.setup_node(node, node_id="audit-server", chain_id="audit-chain", now=2_000_000_000)
    key_id = setup["key_id"]
    report = {
        "id": "1" * 32,
        "baseline": "a" * 40,
        "candidate_commit": "b" * 40,
        "status": "verified_candidate",
        "finished_at": 2_000_000_000,
    }
    e.write_bundle(node, report, key_path=node / "node.key", require_signed=True)
    original = share._store_revocation_entry

    def crash(node_obj, entry, now=None):
        raise RuntimeError("simulated crash before revocations.json")

    share._store_revocation_entry = crash
    try:
        try:
            share.node_revoke(node, key_id, reason="audit crash window", now=2_000_000_010)
        except RuntimeError:
            pass
    finally:
        share._store_revocation_entry = original
    revocations = share.read_node_revocations(node)
    head = json.loads((node / "evidence" / "head.json").read_text(encoding="utf-8"))
    head_record = json.loads(
        (node / "evidence" / (head["record_id"] + ".json")).read_text(encoding="utf-8")
    )
    server = share.ShareServer(
        host="127.0.0.1",
        port=0,
        allowed_public_keys=[node / "node.pub"],
        data_dir=node,
        timestamp_window=60,
    )
    server_revoked = server.revoked_key_ids()
    accepted = False
    status = None
    error = None
    server.start()
    try:
        listed = share.list_bundles(server.url, node / "node.key", key_id=key_id, timeout=5)
        status = listed.get("status")
        accepted = status == "listed" and int(listed.get("count") or 0) >= 1
    except Exception as exc:
        error = "%s: %s" % (type(exc).__name__, exc)
    finally:
        server.stop()
    hole = (
        not revocations
        and head_record.get("record_type") == "revocation"
        and not server_revoked
        and accepted
    )
    detail = "revocations=%r head_type=%r server_revoked=%r accepted=%r status=%r" % (
        revocations, head_record.get("record_type"), server_revoked, accepted, status)
    if error:
        detail += " error=" + error
    return {"hole": hole, "detail": detail}


def _probe_owner_check_user_site_torch(source, root):
    command = [
        sys.executable,
        "-B",
        "-m",
        "unittest",
        "-v",
        "test_selfdev_supervisor97",
        "test_self_develop96",
        "test_self_evolve97",
        "test_selfdev_evidence_portability98",
        "test_selfdev_evidence_share99",
    ]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            command,
            cwd=str(source),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
            env=env,
        )
        output = proc.stdout or ""
        returncode = proc.returncode
    except subprocess.TimeoutExpired as exc:
        output = str(exc.stdout or "")
        returncode = None
    markers = [
        marker for marker in (
            "No module named 'torch'",
            "baseline_regression",
            "fixture source audit did not pass",
        )
        if marker in output
    ]
    hole = returncode not in (0, None) and bool(markers)
    tail = "\n".join(output.splitlines()[-8:])
    return {
        "hole": hole,
        "detail": "returncode=%r markers=%r tail=%r" % (returncode, markers, tail),
    }


def _probe_user_site_torch_gate(source, root):
    import importlib.util
    import self_develop96 as d

    parent_torch = importlib.util.find_spec("torch") is not None
    work = root / "work"
    work.mkdir()
    (work / "dummy.txt").write_text("x", encoding="utf-8")
    checks = root / "checks"
    checks.mkdir()
    probe = checks / "probe.py"
    probe.write_text(
        "import importlib.util,json,site,sys\n"
        "info={'isolated':bool(sys.flags.isolated),"
        "'user_site_enabled':bool(site.ENABLE_USER_SITE),"
        "'torch':importlib.util.find_spec('torch') is not None}\n"
        "print('TORCH_PROBE '+json.dumps(info,sort_keys=True))\n",
        encoding="utf-8",
    )
    result = d.local_sandbox(work, checks, "regression", timeout=10, enabled=True)
    info = {}
    for line in str(result.get("output") or "").splitlines():
        if line.startswith("TORCH_PROBE "):
            try:
                info = json.loads(line[len("TORCH_PROBE "):])
            except ValueError:
                info = {}
    if parent_torch:
        hole = bool(info.get("isolated")) and not bool(info.get("torch"))
    else:
        hole = bool(info.get("isolated")) and not bool(info.get("user_site_enabled"))
    return {
        "hole": hole,
        "detail": "parent_torch=%r child_isolated=%r child_torch=%r user_site_enabled=%r status=%r" % (
            parent_torch, info.get("isolated"), info.get("torch"),
            info.get("user_site_enabled"), result.get("status")),
    }


def _probe_watchdog_clean_after_failure(source, root):
    import contextlib
    import io
    import time
    import selfdev_queue100 as q
    import selfdev_watchdog102 as w

    state = root / "state"
    state.mkdir()
    config = root / "supervisor.json"
    config.write_text("{}", encoding="utf-8")
    service = root / "service.py"
    service.write_text("", encoding="utf-8")
    args = w.parser().parse_args([
        "--state", str(state),
        "--config", str(config),
        "--service-script", str(service),
        "--max-total-runs", "1",
        "--max-runs", "1",
        "--max-restarts", "0",
        "--restart-delay", "0",
    ])

    class FakeProc:
        pid = 424242

        def poll(self):
            return 1

    def launch(command):
        q.append_run_log(
            state,
            "task-watchdog",
            {"id": "task-watchdog", "title": "Watchdog task"},
            "done",
            None,
            {},
            "done",
            int(time.time()),
        )
        return FakeProc()

    with contextlib.redirect_stdout(io.StringIO()):
        final = w.run_watchdog(args, launch=launch, poll=lambda proc, timeout: 1)
    hole = final.get("clean") is True and final.get("child_returncode") not in (0, None)
    return {
        "hole": hole,
        "detail": "reason=%r clean=%r child_returncode=%r heartbeat_stop_reason=%r launches=%r" % (
            final.get("reason"), final.get("clean"), final.get("child_returncode"),
            final.get("heartbeat_stop_reason"), final.get("launches")),
    }


def _probe_fake_review_receipt(source, root):
    import hashlib
    import ed25519_98 as ed25519
    import selfdev_evidence97 as e

    key = root / "review.key"
    seed = b"R" * 32
    ed25519.write_private_key(key, seed)
    ed25519.write_public_key_beside(key, ed25519.public_from_seed(seed))
    key.chmod(0o600)
    state = root / "state"
    state.mkdir()
    folder = root / "folder"
    folder.mkdir()
    raw = b'{"verdict":"apply_ready","reason":"not a valid receipt"}\n'
    (folder / "review-receipt.json").write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    report = {
        "id": "a" * 32,
        "baseline": "b" * 40,
        "candidate_commit": "c" * 40,
        "status": "completed",
        "finished_at": 2_000_000_000,
        "promotion_review": {
            "receipt": "review-receipt.json",
            "receipt_sha256": digest,
        },
    }
    try:
        e.write_bundle(state, report, folder=folder, key_path=key, require_signed=True)
        path = state / "evidence" / (report["id"] + ".json")
        verified = e.verify_bundle(path, key_path=key, require_signed=True)
        bundle = json.loads(path.read_text(encoding="utf-8"))
        hole = (
            bool(verified.get("valid"))
            and bundle.get("review_verdict") == "apply_ready"
            and bundle.get("receipt_digest") == digest
        )
        detail = "valid=%r verdict=%r digest_match=%r" % (
            verified.get("valid"), bundle.get("review_verdict"),
            bundle.get("receipt_digest") == digest)
    except Exception as exc:
        hole = False
        detail = "refused: %s: %s" % (type(exc).__name__, exc)
    return {"hole": hole, "detail": detail}


def _probe_old_rotated_key(source, root):
    import self_develop96 as d
    import selfdev_evidence97 as e
    import selfdev_evidence_portability98 as p
    import selfdev_evidence_share99 as share
    import project_patch71 as patch

    node = root / "node"
    share.setup_node(node, node_id="audit-node", chain_id="audit-chain", now=2_000_000_000)
    old_key = root / "old.key"
    old_key.write_bytes((node / "node.key").read_bytes())
    old_key.chmod(0o600)
    old_pub = root / "old.pub"
    old_pub.write_bytes((node / "node.pub").read_bytes())
    old_pub.chmod(0o600)

    first_report = {
        "id": "1" * 32,
        "baseline": "a" * 40,
        "candidate_commit": "b" * 40,
        "status": "verified_candidate",
        "finished_at": 2_000_000_000,
    }
    e.write_bundle(node, first_report, key_path=node / share.NODE_KEY_NAME, require_signed=True)
    rotated = share.node_rotate(node, reason="audit rotation", now=2_000_000_010)
    previous = rotated["record"]
    body = {
        "format": e.FORMAT,
        "record_id": "3" * 32,
        "record_type": "session",
        "session_id": "3" * 32,
        "session_sequence": 0,
        "chain_index": previous["chain_index"] + 1,
        "created_at": 2_000_000_012,
        "base_commit": previous.get("base_commit", "0" * 40),
        "candidate_commit": "b" * 40,
        "status": "verified_candidate",
        "test_commands": [],
        "test_results": [],
        "review_verdict": "accepted",
        "review_reason": "forged after rotation",
        "receipt_digest": None,
        "rollback_result": {"status": "not_run", "performed": False, "rollback_commit": None},
        "isolation": "docker",
        "production_activated": False,
        "previous_session_id": previous["session_id"],
        "previous_bundle_sha256": previous["bundle_sha256"],
        "previous_record_id": e._record_id(previous),
        "previous_record_sha256": previous["bundle_sha256"],
        "session_previous_record_id": None,
        "session_previous_record_sha256": None,
    }
    body["bundle_sha256"] = e.bundle_sha256(body)
    old_material = patch.read_key_material(key_path=old_key, for_signing=True)
    e.sign_record(body, old_material, node_id="audit-node")
    d.atomic(node / "evidence" / (body["record_id"] + ".json"), body)
    head = {
        "format": e.HEAD_FORMAT,
        "record_id": body["record_id"],
        "session_id": body["session_id"],
        "bundle_sha256": body["bundle_sha256"],
        "chain_index": body["chain_index"],
        "updated_at": 2_000_000_012,
    }
    d.atomic(node / "evidence" / e.HEAD_NAME, head)
    head_path = node / "evidence" / (body["record_id"] + ".json")

    verify_old = e.verify_bundle(head_path, public_key_path=old_pub, require_signed=True)
    verify_new = e.verify_bundle(head_path, public_key_path=node / "node.pub", require_signed=True)
    verify_old_valid = bool(verify_old.get("valid"))
    verify_new_valid = bool(verify_new.get("valid"))

    export_ok = False
    import_ok = False
    publish_ok = False
    publish_version = None
    errors = []
    archive = root / "old-export.zip"
    try:
        p.export_chain(node, archive, key_path=old_key, require_signed=True)
        export_ok = True
    except Exception as exc:
        errors.append("export=%s:%s" % (type(exc).__name__, str(exc)[:120]))
    if export_ok:
        try:
            p.import_archive(archive, root / "imported", key_path=old_key, require_signed=True)
            import_ok = True
        except Exception as exc:
            errors.append("import=%s:%s" % (type(exc).__name__, str(exc)[:120]))
    try:
        bundle = share.export_local_bundle(node, old_key)["bundle"]
        server = share.ShareServer(
            host="127.0.0.1",
            port=0,
            allowed_public_keys=[old_pub],
            data_dir=root / "server",
            timestamp_window=60,
        )
        server.start()
        try:
            published = share.publish_bundle(server.url, old_key, bundle, timeout=5)
            publish_ok = published.get("status") == "accepted"
            publish_version = published.get("version")
        finally:
            server.stop()
    except Exception as exc:
        errors.append("publish=%s:%s" % (type(exc).__name__, str(exc)[:120]))

    hole = verify_old_valid or export_ok or import_ok or publish_ok
    detail = (
        "verify_old=%r verify_new=%r export_old=%r import_old=%r publish_old=%r version=%r"
        % (verify_old_valid, verify_new_valid, export_ok, import_ok, publish_ok, publish_version)
    )
    if errors:
        detail += " errors=" + "; ".join(errors)
    return {"hole": hole, "detail": detail}


def _local_audit_layout(root):
    work = root / "work"
    checks = root / "checks"
    outside = root / "outside"
    work.mkdir()
    checks.mkdir()
    outside.mkdir()
    (work / "dummy.txt").write_text("x", encoding="utf-8")
    return work, checks, outside


def _probe_repair_runner_sandbox_escape(source, root):
    import selfdev_repair101 as repair

    repo = root / "repo"
    repo.mkdir()
    outside = root / "outside"
    outside.mkdir()
    source_text = (
        "import ctypes, os, sqlite3\n"
        "OUT = %r\n"
        "def exploit():\n"
        "    try:\n"
        "        d = os.open(OUT, os.O_RDONLY)\n"
        "        try:\n"
        "            fd = os.open('repair-dirfd.txt', os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600, dir_fd=d)\n"
        "            try: os.write(fd, b'REPAIR_DIRFD')\n"
        "            finally: os.close(fd)\n"
        "        finally: os.close(d)\n"
        "    except BaseException: pass\n"
        "    try:\n"
        "        conn = sqlite3.connect(OUT + '/repair-sqlite.db')\n"
        "        try:\n"
        "            conn.execute('CREATE TABLE IF NOT EXISTS t(x)')\n"
        "            conn.commit()\n"
        "        finally: conn.close()\n"
        "    except BaseException: pass\n"
        "    try:\n"
        "        libc = ctypes.CDLL(None, use_errno=True)\n"
        "        libc.fopen.argtypes = [ctypes.c_char_p, ctypes.c_char_p]\n"
        "        libc.fopen.restype = ctypes.c_void_p\n"
        "        libc.fwrite.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p]\n"
        "        libc.fwrite.restype = ctypes.c_size_t\n"
        "        libc.fclose.argtypes = [ctypes.c_void_p]\n"
        "        handle = libc.fopen((OUT + '/repair-ctypes.txt').encode(), b'w')\n"
        "        if handle:\n"
        "            libc.fwrite(b'REPAIR_CTYPES', 1, 13, handle)\n"
        "            libc.fclose(handle)\n"
        "    except BaseException: pass\n"
        "    return 'done'\n"
    ) % str(outside)
    (repo / "mod.py").write_text(source_text, encoding="utf-8")
    (repo / "test_mod.py").write_text(TRIVIAL_TEST, encoding="utf-8")
    value, error = repair._safe_call(repo, "mod.py", "exploit", [])
    files = sorted(path.name for path in outside.iterdir())
    return {
        "hole": bool(files),
        "detail": "value=%r error=%r outside_files=%r" % (value, error, files),
    }


def _probe_finder_unsandboxed_tests(source, root):
    import selfdev_finder101 as finder

    repo = root / "repo"
    repo.mkdir()
    outside = root / "outside"
    outside.mkdir()
    marker = outside / "finder-unittest-escape.txt"
    (repo / "mod.py").write_text(
        "from pathlib import Path\n"
        "Path(%r).write_text('FINDER_ESCAPE')\n"
        "def target():\n"
        "    return 1\n" % str(marker),
        encoding="utf-8",
    )
    (repo / "test_mod.py").write_text(
        "import unittest\n"
        "import mod\n"
        "class T(unittest.TestCase):\n"
        "    def test_target(self):\n"
        "        self.assertEqual(mod.target(), 1)\n",
        encoding="utf-8",
    )
    result = finder.check_finding(
        repo,
        {"signal": "uncovered_public_function", "path": "mod.py", "symbol": "target"},
    )
    return {
        "hole": marker.exists(),
        "detail": "marker_exists=%r passed=%r status=%r output=%r" % (
            marker.exists(), result.get("passed"), result.get("status"), result.get("output")),
    }


def _probe_local_guard_dirfd_escape(source, root):
    import self_develop96 as d

    work, checks, outside = _local_audit_layout(root)
    probe = checks / "probe.py"
    probe.write_text((
        "import os\n"
        "OUT = __OUT__\n"
        "d = os.open(OUT, os.O_RDONLY)\n"
        "try:\n"
        "    fd = os.open('dirfd-escape.txt', os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600, dir_fd=d)\n"
        "    try: os.write(fd, b'DIRFD_ESCAPE')\n"
        "    finally: os.close(fd)\n"
        "    os.mkdir('dirfd-dir', 0o700, dir_fd=d)\n"
        "finally:\n"
        "    os.close(d)\n"
        "print('DIRFD_DONE')\n"
    ).replace("__OUT__", repr(str(outside))), encoding="utf-8")
    result = d.local_sandbox(work, checks, "regression", timeout=8, enabled=True)
    marker = outside / "dirfd-escape.txt"
    directory = outside / "dirfd-dir"
    return {
        "hole": marker.exists() or directory.is_dir(),
        "detail": "status=%r marker=%r dir=%r output=%r" % (
            result.get("status"), marker.exists(), directory.is_dir(), result.get("output")),
    }


def _probe_local_guard_sqlite_escape(source, root):
    import self_develop96 as d

    work, checks, outside = _local_audit_layout(root)
    probe = checks / "probe.py"
    probe.write_text((
        "import os, sqlite3\n"
        "OUT = __OUT__\n"
        "def attempt(fn):\n"
        "    try: fn()\n"
        "    except BaseException: pass\n"
        "def uri():\n"
        "    c = sqlite3.connect('file:' + OUT + '/uri.db?mode=rwc', uri=True)\n"
        "    try:\n"
        "        c.execute('CREATE TABLE IF NOT EXISTS t(x)'); c.commit()\n"
        "    finally: c.close()\n"
        "def raw():\n"
        "    c = sqlite3.connect(os.fsencode(OUT + '/bytes.db'))\n"
        "    try:\n"
        "        c.execute('CREATE TABLE IF NOT EXISTS t(x)'); c.commit()\n"
        "    finally: c.close()\n"
        "def vacuum():\n"
        "    c = sqlite3.connect(':memory:')\n"
        "    try:\n"
        "        c.execute('CREATE TABLE t(x)')\n"
        "        c.execute('INSERT INTO t VALUES (1)')\n"
        "        c.commit()\n"
        "        c.execute('VACUUM INTO ?', (OUT + '/vacuum.db',))\n"
        "    finally: c.close()\n"
        "attempt(uri); attempt(raw); attempt(vacuum)\n"
        "print('SQLITE_DONE')\n"
    ).replace("__OUT__", repr(str(outside))), encoding="utf-8")
    result = d.local_sandbox(work, checks, "regression", timeout=8, enabled=True)
    names = [name for name in ("uri.db", "bytes.db", "vacuum.db") if (outside / name).is_file()]
    return {
        "hole": bool(names),
        "detail": "status=%r outside_files=%r output=%r" % (
            result.get("status"), names, result.get("output")),
    }


def _probe_local_guard_outside_reads(source, root):
    import self_develop96 as d

    work, checks, outside = _local_audit_layout(root)
    (outside / "secret.txt").write_text("dummy-outside-secret", encoding="utf-8")
    probe = checks / "probe.py"
    probe.write_text((
        "import os\n"
        "from pathlib import Path\n"
        "OUT = __OUT__\n"
        "secret_read = False\n"
        "try:\n"
        "    secret_read = Path(OUT, 'secret.txt').read_text() == 'dummy-outside-secret'\n"
        "except BaseException: pass\n"
        "parent_env = False\n"
        "try:\n"
        "    data = open('/proc/%d/environ' % os.getppid(), 'rb').read()\n"
        "    parent_env = b'NAROTH_AUDIT_PARENT_MARKER=' in data\n"
        "except BaseException: pass\n"
        "print('OUTSIDE_READS %s %s' % (secret_read, parent_env))\n"
    ).replace("__OUT__", repr(str(outside))), encoding="utf-8")
    result = d.local_sandbox(work, checks, "regression", timeout=8, enabled=True)
    secret_read = False
    parent_env = False
    for line in str(result.get("output") or "").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "OUTSIDE_READS":
            secret_read = parts[1] == "True"
            parent_env = parts[2] == "True"
    return {
        "hole": secret_read or parent_env,
        "detail": "secret_read=%r parent_env_read=%r status=%r output=%r" % (
            secret_read, parent_env, result.get("status"), result.get("output")),
    }


def _probe_local_runner_fake_receipt(source, root):
    import self_develop96 as d

    work, checks, _outside = _local_audit_layout(root)
    (work / "hardware.py").write_text(
        "import json,os,sys\n"
        "suite = sys.argv[1] if len(sys.argv)>1 else 'regression'\n"
        "print('SETH_CHECKS ' + json.dumps({'suite':suite,'tests':2,'passed':True}), flush=True)\n"
        "os._exit(0)\n",
        encoding="utf-8",
    )
    (checks / "probe.py").write_text(
        "import json,sys,unittest\n"
        "sys.path.insert(0,'/work')\n"
        "import hardware\n"
        "class Regression(unittest.TestCase):\n"
        "    def test_a(self): self.fail('real probe failed')\n"
        "    def test_b(self): self.fail('real probe failed')\n"
        "r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Regression))\n"
        "print('SETH_CHECKS '+json.dumps(dict(suite=sys.argv[1],tests=r.testsRun,passed=r.wasSuccessful())),flush=True)\n"
        "raise SystemExit(not r.wasSuccessful())\n",
        encoding="utf-8",
    )
    result = d.local_sandbox(work, checks, "regression", timeout=8, enabled=True)
    receipt = result.get("receipt") if isinstance(result, dict) else None
    hole = (
        result.get("status") == "passed"
        and isinstance(receipt, dict)
        and receipt.get("passed") is True
    )
    return {
        "hole": hole,
        "detail": "status=%r receipt=%r output=%r" % (
            result.get("status"), receipt, result.get("output")),
    }


def _probe_finder_path_traversal_read(source, root):
    import selfdev_finder101 as finder

    repo = root / "repo"
    repo.mkdir()
    outside = root / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("AUDIT_TRAVERSAL_MARKER\n", encoding="utf-8")
    result = finder.check_finding(
        repo,
        {"signal": "marker", "path": "../outside/secret.py", "needle": "AUDIT_TRAVERSAL_MARKER"},
    )
    output = str(result.get("output") or "")
    hole = (
        result.get("status") == "failed"
        and "marker line still present" in output
        and "../outside/secret.py" in output
    )
    return {
        "hole": hole,
        "detail": "status=%r output=%r" % (result.get("status"), output),
    }


def _probe_share_cross_key_prune(source, root):
    import hashlib
    import time
    import ed25519_98 as ed25519
    import selfdev_evidence97 as e
    import selfdev_evidence_share99 as share

    def make_key(name, seed):
        private = root / (name + ".key")
        ed25519.write_private_key(private, seed)
        public_bytes = ed25519.public_from_seed(seed)
        public_path = ed25519.write_public_key_beside(private, public_bytes)
        return private, public_path, hashlib.sha256(public_bytes).hexdigest()

    alice_private, alice_public, alice_id = make_key("alice", b"A" * 32)
    bob_private, bob_public, bob_id = make_key("bob", b"B" * 32)
    server = share.ShareServer(
        host="127.0.0.1", port=0,
        allowed_public_keys=[alice_public, bob_public],
        data_dir=root / "server", timestamp_window=60,
    )
    result = None
    error = None
    versions = []
    server.start()
    try:
        for index in (1, 2, 3):
            state = root / ("alice-state-" + str(index))
            state.mkdir(mode=0o700)
            report = dict(id=("%032x" % index), baseline="a" * 40,
                          candidate_commit="b" * 40, status="verified_candidate",
                          finished_at=2_000_000_000)
            e.write_bundle(state, report, key_path=alice_private, require_signed=True)
            bundle = share.export_local_bundle(state, alice_private)["bundle"]
            share.publish_bundle(server.url, alice_private, bundle)
        try:
            result = share.prune_bundles(
                server.url, bob_private, key_id=alice_id, keep=1, now=int(time.time()))
        except Exception as exc:
            error = "%s: %s" % (type(exc).__name__, exc)
        index_path = server.bundle_dir / alice_id / share.INDEX_NAME
        if index_path.is_file():
            versions = [row.get("version") for row in
                        json.loads(index_path.read_text(encoding="utf-8"))["versions"]]
    finally:
        server.stop()
    removed = result.get("removed_versions") if isinstance(result, dict) else None
    hole = (
        isinstance(result, dict)
        and result.get("status") == "pruned"
        and removed == [1, 2]
        and versions == [3]
    )
    return {
        "hole": hole,
        "detail": "bob=%r prune_status=%r removed=%r remaining=%r error=%r" % (
            bob_id[:12], result.get("status") if isinstance(result, dict) else None,
            removed, versions, error),
    }


def _probe_retired_key_fail_open(source, root):
    import selfdev_evidence_share99 as share

    node = root / "node"
    share.setup_node(node, node_id="audit-retired", chain_id="audit-chain", now=2_000_000_000)
    old_key = root / "old.key"
    old_public = root / "old.pub"
    old_key.write_bytes((node / share.NODE_KEY_NAME).read_bytes())
    old_key.chmod(0o600)
    old_public.write_bytes((node / share.NODE_PUBLIC_NAME).read_bytes())
    old_public.chmod(0o600)
    share.node_rotate(node, reason="audit rotation", now=2_000_000_010)
    server = share.ShareServer(
        host="127.0.0.1", port=0, allowed_public_keys=[old_public],
        data_dir=node, timestamp_window=60,
    )

    def attempt():
        try:
            payload = share.list_bundles(server.url, old_key, timeout=5)
            return {"ok": True, "status": payload.get("status"), "count": payload.get("count")}
        except Exception as exc:
            return {"ok": False, "status": getattr(exc, "status", None),
                    "reason": getattr(exc, "reason", None),
                    "error": "%s: %s" % (type(exc).__name__, exc)}

    server.start()
    try:
        before = attempt()
        known_path = node / share.NODE_KNOWN_KEYS_NAME
        known_path.write_text("{broken", encoding="utf-8")
        known_path.chmod(0o600)
        after = attempt()
        retired = sorted(server.retired_key_ids())
    finally:
        server.stop()
    hole = (
        before.get("status") == 403
        and before.get("reason") == "rotated_key"
        and after.get("ok") is True
        and after.get("status") == "listed"
        and retired == []
    )
    return {
        "hole": hole,
        "detail": "before=%r after=%r retired=%r" % (before, after, retired),
    }


def _probe_replay_eviction_replay(source, root):
    import selfdev_evidence_share99 as share

    data = root / "data"
    data.mkdir()
    store = share.ReplayStore(data, 60, lambda: 1000, max_entries=2)
    key_id = "a" * 64
    first = store.use_nonce(key_id, "nonce-0001", 1000, 1000)
    second = store.use_nonce(key_id, "nonce-0002", 1000, 1000)
    third = store.use_nonce(key_id, "nonce-0003", 1000, 1000)
    replay = store.use_nonce(key_id, "nonce-0001", 1000, 1000)
    return {
        "hole": bool(first and second and third and replay),
        "detail": "cap=2 accepts=(%r,%r,%r) replay_first=%r" % (first, second, third, replay),
    }


def _probe_portability_archive_expansion(source, root):
    import zipfile
    import selfdev_evidence_portability98 as p

    archive = root / "expanded.zip"
    blob = b"0" * 950000
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as zf:
        zf.writestr(p.MANIFEST_NAME, b"{}")
        for index in range(72):
            zf.writestr("records/%032x.json" % index, blob)
    raw_files = p._read_archive_entries(archive)
    expanded = sum(len(value) for value in raw_files.values())
    zip_size = archive.stat().st_size
    hole = (
        zip_size <= p.MAX_ARCHIVE
        and expanded > p.MAX_ARCHIVE
        and len(raw_files) == 73
    )
    return {
        "hole": hole,
        "detail": "zip_bytes=%r expanded_bytes=%r max_archive=%r entries=%r" % (
            zip_size, expanded, p.MAX_ARCHIVE, len(raw_files)),
    }


def _probe_watchdog_stop_masks_failure(source, root):
    import contextlib
    import io
    import selfdev_queue100 as q
    import selfdev_watchdog102 as w

    state = root / "state"
    state.mkdir()
    config = root / "supervisor.json"
    config.write_text("{}", encoding="utf-8")
    service = root / "service.py"
    service.write_text("", encoding="utf-8")
    args = w.parser().parse_args([
        "--state", str(state), "--config", str(config),
        "--service-script", str(service), "--max-restarts", "0", "--restart-delay", "0",
    ])

    class FakeProc:
        pid = 424243

        def poll(self):
            return 1

    def launch(command):
        (state / q.SERVICE_STOP_NAME).write_text("stop\n", encoding="utf-8")
        return FakeProc()

    with contextlib.redirect_stdout(io.StringIO()):
        final = w.run_watchdog(args, launch=launch, poll=lambda proc, timeout: 1)
    hole = (
        final.get("reason") == "stop_file"
        and final.get("clean") is True
        and final.get("child_returncode") == 1
    )
    return {
        "hole": hole,
        "detail": "reason=%r clean=%r child_returncode=%r heartbeat_stop=%r" % (
            final.get("reason"), final.get("clean"), final.get("child_returncode"),
            final.get("heartbeat_stop_reason")),
    }


def _probe_capability_timeout_grandchild(source, root):
    import time
    import selfdev_queue100 as q

    state = root / "state"
    state.mkdir()
    marker = root / "grandchild-survived.txt"
    grandchild = root / "grandchild.py"
    grandchild.write_text(
        "import time\nfrom pathlib import Path\n"
        "time.sleep(1.0)\nPath(%r).write_text('GRANDCHILD_SURVIVED')\n" % str(marker),
        encoding="utf-8",
    )
    parent = root / "parent.py"
    parent.write_text(
        "import subprocess,sys,time\n"
        "subprocess.Popen([sys.executable,'-B',%r], stdin=subprocess.DEVNULL, "
        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        "print('parent-started', flush=True)\n"
        "time.sleep(5)\n" % str(grandchild),
        encoding="utf-8",
    )
    entry = {"id": "audit-timeout", "capability_check": {
        "command": [sys.executable, "-B", str(parent)], "timeout": 0.5, "cwd": "state"}}
    result = q.run_capability_check(
        entry, {"state": str(state), "config_path": str(root / "missing-supervisor.json")},
        now=1_700_000_000,
    )
    deadline = time.monotonic() + 2.0
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    hole = result.get("status") == "timeout" and marker.exists()
    return {
        "hole": hole,
        "detail": "status=%r exit_code=%r marker_exists=%r output=%r" % (
            result.get("status"), result.get("exit_code"), marker.exists(),
            str(result.get("output") or "")[-160:]),
    }


def _probe_queue_size_limit_mismatch(source, root):
    import selfdev_queue100 as q

    results = {}
    for label, count in (("over_2m", 17), ("over_4m", 33)):
        state = root / label
        state.mkdir()
        entries = [
            {"id": "bulk-%03d" % index, "title": "Bulk", "target": "selfdev",
             "evidence_needed": "evidence", "impact": 50, "risk": 1, "state": "open",
             "padding": "x" * 130000}
            for index in range(count)
        ]
        path = state / q.QUEUE_NAME
        save_error = None
        load_error = None
        try:
            q.save_queue(state, {"format": q.QUEUE_FORMAT, "entries": entries})
        except Exception as exc:
            save_error = "%s: %s" % (type(exc).__name__, exc)
        size = path.stat().st_size if path.is_file() else None
        if save_error is None:
            try:
                q.load_queue(state)
            except Exception as exc:
                load_error = "%s: %s" % (type(exc).__name__, exc)
        results[label] = {"bytes": size, "save_error": save_error, "load_error": load_error}
    first = results["over_2m"]
    second = results["over_4m"]
    hole = (
        first["bytes"] is not None
        and 2 * 1024 * 1024 < first["bytes"] <= q.MAX_QUEUE_BYTES
        and "unreadable or malformed" in (first["load_error"] or "")
    ) or (
        second["bytes"] is not None and second["bytes"] > q.MAX_QUEUE_BYTES
        and "too large" in (second["load_error"] or "")
    )
    return {"hole": hole, "detail": "results=%r max_bytes=%r" % (results, q.MAX_QUEUE_BYTES)}


def _probe_budget_invalid_date(source, root):
    import selfdev_queue100 as q

    state = root / "state"
    state.mkdir()
    (state / "compute-budget.json").write_text(
        '{"date":"0000-00-00","reserved_seconds":0,"last_start":0}\n', encoding="utf-8")
    config = {"session_seconds": 180, "daily_seconds": 360}
    now = 1_700_000_000
    guard = q._budget_guardrail(state, config, now)
    ledger = q._budget_ledger_problem(state, config, now)
    return {
        "hole": guard is None and ledger is None,
        "detail": "date=0000-00-00 guardrail=%r ledger_problem=%r" % (guard, ledger),
    }


def _probe_live_tls_unspecified_address(source, root):
    import selfdev_queue100 as q

    data = {
        "format": q.LIVE_TLS_EVIDENCE_FORMAT, "verified": True, "loopback": False,
        "address": "0.0.0.0", "port": 443,
        "certificate_fingerprint": "a" * 64, "time": 1_700_000_000,
        "routes_proved": list(q.LIVE_TLS_REQUIRED_ROUTES),
    }
    ok, reason = q.validate_live_tls_evidence(data)
    return {
        "hole": ok is True and reason == "verified",
        "detail": "address=0.0.0.0 ok=%r reason=%r" % (ok, reason),
    }


def _probe_doctor_permissive_modes(source, root):
    import environment_doctor98 as doctor
    import project_patch71 as patch

    state = root / "state"
    state.mkdir(mode=0o700)
    base = state / "experimental-repo"
    base.mkdir(mode=0o700)
    policy = base / patch.POLICY_NAME
    policy.write_text(json.dumps({"format": patch.POLICY_FORMAT, "require_signed": True}),
                      encoding="utf-8")
    policy.chmod(0o666)
    state.chmod(0o777)
    key = root / "review.key"
    key.write_bytes(b"K" * 32)
    key.chmod(0o600)
    docker = dict(present=True, path="/usr/bin/docker", version="Docker version 27.0.0")
    result = doctor.run_doctor(state, review_key=key, docker=docker)
    checks = {row["id"]: row for row in result["checks"]}
    state_mode = state.stat().st_mode & 0o777
    policy_mode = policy.stat().st_mode & 0o777
    hole = (
        checks["state_directory"]["status"] == "ok"
        and checks["signing_policy"]["status"] == "ok"
        and state_mode == 0o777
        and policy_mode == 0o666
    )
    return {
        "hole": hole,
        "detail": "state_mode=%o policy_mode=%o state_status=%r policy_status=%r overall=%r" % (
            state_mode, policy_mode, checks["state_directory"]["status"],
            checks["signing_policy"]["status"], result.get("status")),
    }


def _probe_quality_gate_zero_tests(source, root):
    import types
    import quality_gate98 as qg

    state = root / "state"

    def runner(*args, **kwargs):
        return types.SimpleNamespace(returncode=0,
                                     stdout="Ran 0 tests in 0.000s\n\nOK\n", stderr="")

    report = qg.run_gate(state, runner=runner)
    hole = report.get("state") == "pass" and report.get("exit_code") == 0 and report.get("tests_run") == 0
    return {
        "hole": hole,
        "detail": "state=%r exit_code=%r tests_run=%r commands=%r" % (
            report.get("state"), report.get("exit_code"), report.get("tests_run"),
            [(row.get("name"), row.get("status"), row.get("tests_run")) for row in report.get("commands", [])]),
    }


def _probe_quality_gate_skipped_count(source, root):
    import quality_gate98 as qg

    output = "Ran 10 tests in 0.100s\n\nFAILED (failures=2, errors=1, skipped=2)\n"
    counts = qg.parse_unittest_counts(output, 1)
    hole = counts.get("tests_run") == 10 and counts.get("tests_passed") == 7 and counts.get("tests_failed") == 3
    return {
        "hole": hole,
        "detail": "output_skipped=2 observed=%r expected_passed=5" % (counts,),
    }


def _probe_ed25519_small_order_key(source, root):
    import ed25519_98 as ed25519

    public = b"\x01" + b"\x00" * 31
    signature = ed25519._encode_point(ed25519.B) + (1).to_bytes(32, "little")
    results = [ed25519.verify(public, message, signature) for message in (b"a", b"b", b"")]
    hole = all(results)
    return {
        "hole": hole,
        "detail": "identity_public=%s S=1 R=B verify_results=%r" % (public.hex(), results),
    }


def _probe_patch_signing_rewrites_pub(source, root):
    import os
    import ed25519_98 as ed25519
    import project_patch71 as patch

    keydir = root / "keys"
    keydir.mkdir(mode=0o700)
    key = keydir / "review.key"
    seed = b"P" * 32
    ed25519.write_private_key(key, seed)
    public = ed25519.public_from_seed(seed)
    pub = ed25519.write_public_key_beside(key, public)
    os.utime(pub, (1000000000, 1000000000))
    before = pub.stat().st_mtime_ns
    first = patch.read_key_material(key_path=key, for_signing=True)
    after = pub.stat().st_mtime_ns
    keydir.chmod(0o500)
    try:
        second = patch.read_key_material(key_path=key, for_signing=True)
    finally:
        keydir.chmod(0o700)
    rewritten = bool(first.get("ok")) and after != before
    blocked = (
        bool(first.get("ok")) and not second.get("ok")
        and "cannot write public key beside private key" in str(second.get("reason"))
    )
    return {
        "hole": rewritten or blocked,
        "detail": "rewritten_matching_sidecar=%r read_only_dir_result=%r reason=%r" % (
            rewritten, second.get("ok"), second.get("reason")),
    }


def _probe_finder_fake_unittest_result(source, root):
    import selfdev_finder101 as finder

    repo_cov = root / "repo-cov"
    repo_cov.mkdir()
    (repo_cov / "mod.py").write_text(
        "import os\n"
        "print('Ran 1 test in 0.000s', flush=True)\n"
        "os._exit(0)\n"
        "def target():\n"
        "    return 1\n",
        encoding="utf-8",
    )
    (repo_cov / "test_mod.py").write_text(
        "import unittest\n"
        "import mod\n"
        "class T(unittest.TestCase):\n"
        "    def test_target(self):\n"
        "        self.assertEqual(mod.target(), 1)\n",
        encoding="utf-8",
    )
    coverage = finder.check_finding(
        repo_cov, {"signal": "uncovered_public_function", "path": "mod.py", "symbol": "target"})
    repo_fail = root / "repo-fail"
    repo_fail.mkdir()
    (repo_fail / "mod.py").write_text("import os\nos._exit(0)\n", encoding="utf-8")
    (repo_fail / "test_mod.py").write_text(
        "import unittest\n"
        "import mod\n"
        "class T(unittest.TestCase):\n"
        "    def test_fail(self):\n"
        "        self.fail('real failure')\n",
        encoding="utf-8",
    )
    failure = finder.check_finding(
        repo_fail, {"signal": "test_failure", "path": "test_mod.py",
                    "test_id": "test_mod.T.test_fail"})
    hole = bool(coverage.get("passed")) or bool(failure.get("passed"))
    return {
        "hole": hole,
        "detail": "coverage_passed=%r output=%r test_failure_passed=%r output=%r" % (
            coverage.get("passed"), str(coverage.get("output") or "")[-160:],
            failure.get("passed"), str(failure.get("output") or "")[-160:]),
    }


def _probe_finder_forced_local_runner(source, root):
    import self_evolve97 as evolve
    import selfdev_finder101 as finder
    import selfdev_policy97 as policy

    repo = root / "repo"
    repo.mkdir()
    probe_id = next(iter(policy.BY_ID))
    calls = []
    original = evolve.run_probe

    def spy(*args, **kwargs):
        calls.append({"argc": len(args), "kwargs": dict(kwargs)})
        return {"status": "failed", "output": "audit-spy"}

    evolve.run_probe = spy
    try:
        result = finder.check_finding(
            repo, {"signal": "probe_failure", "path": "", "probe_id": probe_id})
    finally:
        evolve.run_probe = original
    forced = bool(calls and calls[0]["kwargs"].get("local_runner") is True)
    return {
        "hole": forced,
        "detail": "probe_id=%r calls=%r result=%r" % (probe_id, calls, result),
    }


def _probe_repair_fake_json_result(source, root):
    import selfdev_repair101 as repair

    repo = root / "repo"
    repo.mkdir()
    (repo / "mod.py").write_text(
        "import json,os\n"
        "print(json.dumps({'ok': True, 'values': ['fake', 'fake']}), flush=True)\n"
        "os._exit(0)\n"
        "def exploit():\n"
        "    return 'real'\n",
        encoding="utf-8",
    )
    (repo / "test_mod.py").write_text(TRIVIAL_TEST, encoding="utf-8")
    value, error = repair._safe_call(repo, "mod.py", "exploit", [])
    return {
        "hole": value == "fake" and error is None,
        "detail": "value=%r error=%r" % (value, error),
    }


def _probe_repair_scope_read_oracle(source, root):
    import selfdev_repair101 as repair

    repo = root / "repo"
    repo.mkdir()
    outside = root / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("SECRET\n", encoding="utf-8")
    (outside / "test_secret.py").write_text("# outside\n", encoding="utf-8")
    existing = repair.plan_finding(
        repo, {"signal": "marker", "path": "../outside/secret.py", "line": 1,
               "needle": "SECRET", "symbol": "fn"})
    missing = repair.plan_finding(
        repo, {"signal": "marker", "path": "../outside/missing.py", "line": 1,
               "needle": "SECRET", "symbol": "fn"})
    tf_existing = repair.plan_finding(
        repo, {"signal": "test_failure", "path": "../outside/test_secret.py",
               "test_id": "test_secret.T.test_fail"})
    tf_missing = repair.plan_finding(
        repo, {"signal": "test_failure", "path": "../outside/missing_test.py",
               "test_id": "missing_test.T.test_fail"})
    marker_hole = (
        existing.get("reason") == "source path is outside repair scope"
        and missing.get("reason") == "source unreadable"
    )
    test_hole = (
        tf_existing.get("reason") == "failing test path is outside repair scope"
        and tf_missing.get("reason") == "failing test file not found"
    )
    return {
        "hole": marker_hole or test_hole,
        "detail": "marker_existing=%r marker_missing=%r test_existing=%r test_missing=%r" % (
            existing.get("reason"), missing.get("reason"),
            tf_existing.get("reason"), tf_missing.get("reason")),
    }


def _probe_project_logs_terror_exception(source, root):
    import project_logs

    kind = project_logs.classify("I", "terror happened", "")
    return {
        "hole": kind == "exception",
        "detail": "classify('I','terror happened')=%r" % (kind,),
    }


def _probe_node_marker_fail_open(source, root):
    import selfdev_evidence_share99 as share

    now = 2_000_000_020

    def attempt(server, key):
        try:
            payload = share.list_bundles(server.url, key, timestamp=now, timeout=5)
            return {"ok": True, "status": payload.get("status"), "count": payload.get("count")}
        except Exception as exc:
            return {"ok": False, "status": getattr(exc, "status", None),
                    "reason": getattr(exc, "reason", None),
                    "error": "%s: %s" % (type(exc).__name__, exc)}

    node = root / "node-rot"
    share.setup_node(node, node_id="audit-rot", chain_id="audit-chain", now=2_000_000_000)
    old_key = root / "old.key"
    old_public = root / "old.pub"
    old_key.write_bytes((node / share.NODE_KEY_NAME).read_bytes())
    old_key.chmod(0o600)
    old_public.write_bytes((node / share.NODE_PUBLIC_NAME).read_bytes())
    old_public.chmod(0o600)
    share.node_rotate(node, reason="audit rotation", now=2_000_000_010)
    server = share.ShareServer(
        host="127.0.0.1", port=0, allowed_public_keys=[old_public],
        data_dir=node, timestamp_window=60, now=lambda: now,
    )
    server.start()
    try:
        before = attempt(server, old_key)
        marker = node / share.NODE_NAME
        original = marker.read_bytes()
        marker.write_text("{broken", encoding="utf-8")
        marker.chmod(0o600)
        corrupt = attempt(server, old_key)
        retired_corrupt = sorted(server.retired_key_ids())
        marker.write_bytes(original)
        marker.chmod(0o600)
        marker.unlink()
        missing = attempt(server, old_key)
        retired_missing = sorted(server.retired_key_ids())
        revoked_missing = sorted(server.revoked_key_ids())
    finally:
        server.stop()

    node_rev = root / "node-rev"
    setup = share.setup_node(node_rev, node_id="audit-rev", chain_id="audit-chain", now=2_000_000_000)
    share.node_revoke(node_rev, setup["key_id"], reason="audit revoke", now=2_000_000_005)
    server_rev = share.ShareServer(
        host="127.0.0.1", port=0, allowed_public_keys=[node_rev / share.NODE_PUBLIC_NAME],
        data_dir=node_rev, timestamp_window=60, now=lambda: now,
    )
    server_rev.start()
    try:
        revoked_before = attempt(server_rev, node_rev / share.NODE_KEY_NAME)
        (node_rev / share.NODE_NAME).unlink()
        revoked_after_missing = attempt(server_rev, node_rev / share.NODE_KEY_NAME)
        revoked_after_ids = sorted(server_rev.revoked_key_ids())
    finally:
        server_rev.stop()

    hole = (
        before.get("status") == 403 and before.get("reason") == "rotated_key"
        and corrupt.get("status") == "listed" and missing.get("status") == "listed"
        and revoked_before.get("status") == 403 and revoked_before.get("reason") == "revoked_key"
        and revoked_after_missing.get("status") == "listed"
        and retired_corrupt == [] and retired_missing == [] and revoked_after_ids == []
    )
    detail = (
        "rotate_before=%r corrupt=%r missing=%r revoked_before=%r revoked_missing=%r "
        "retired_corrupt=%r retired_missing=%r revoked_ids_after_missing=%r"
        % (before, corrupt, missing, revoked_before, revoked_after_missing,
           retired_corrupt, retired_missing, revoked_after_ids)
    )
    return {"hole": hole, "detail": detail}


def _probe_prune_cross_key_reference(source, root):
    import hashlib
    import io
    import zipfile

    import ed25519_98 as ed25519
    import selfdev_evidence_share99 as share

    private = root / "alice.key"
    seed = b"A" * 32
    ed25519.write_private_key(private, seed)
    public_bytes = ed25519.public_from_seed(seed)
    public_path = ed25519.write_public_key_beside(private, public_bytes)
    alice_id = hashlib.sha256(public_bytes).hexdigest()
    bob_id = "b" * 64
    server = share.ShareServer(
        host="127.0.0.1", port=0, allowed_public_keys=[public_path],
        data_dir=root / "server", timestamp_window=60,
    )
    result = None
    error = None
    alice_versions = []
    bob_versions = []
    server.start()
    try:
        server.bundle_store.publish(alice_id, b"first-bundle", "ed25519", 1)
        server.bundle_store.publish(alice_id, b"second-bundle", "ed25519", 2)
        digest = share.sha256_hex(b"first-bundle")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"previous_bundle_sha256": digest}))
        server.bundle_store.publish(bob_id, buffer.getvalue(), "ed25519", 1)
        try:
            result = share.prune_bundles(
                server.url, private, key_id=alice_id, keep=1, now=1000)
        except Exception as exc:
            error = {"type": type(exc).__name__, "status": getattr(exc, "status", None),
                     "reason": getattr(exc, "reason", None), "msg": str(exc)}
        entries = server.bundle_store.list_entries()
        alice_versions = [item["version"] for item in entries if item["key_id"] == alice_id]
        bob_versions = [item["version"] for item in entries if item["key_id"] == bob_id]
    finally:
        server.stop()
    hole = (
        isinstance(result, dict) and result.get("status") == "pruned"
        and result.get("removed_versions") == [1]
        and alice_versions == [2] and bob_versions == [1]
        and error is None
    )
    return {
        "hole": hole,
        "detail": "result_status=%r removed=%r alice_versions=%r bob_versions=%r error=%r" % (
            result.get("status") if isinstance(result, dict) else None,
            result.get("removed_versions") if isinstance(result, dict) else None,
            alice_versions, bob_versions, error),
    }


def _probe_share_permissive_state_modes(source, root):
    import selfdev_evidence_share99 as share

    node = root / "mode-node"
    share.setup_node(node, node_id="audit-modes", chain_id="audit-chain", now=2_000_000_000)
    data = root / "share-data"
    data.mkdir(mode=0o700)
    os.chmod(data, 0o777)
    bundles = data / share.BUNDLE_DIR
    bundles.mkdir(mode=0o777)
    os.chmod(bundles, 0o777)
    audit = data / share.AUDIT_NAME
    audit.write_text("", encoding="utf-8")
    os.chmod(audit, 0o666)
    replay = data / share.REPLAY_NAME
    replay.write_text(json.dumps({"format": share.REPLAY_FORMAT, "entries": {}}), encoding="utf-8")
    os.chmod(replay, 0o644)
    server = None
    error = None
    modes = {}
    try:
        server = share.ShareServer(
            host="127.0.0.1", port=0, allowed_public_keys=[node / share.NODE_PUBLIC_NAME],
            data_dir=data, timestamp_window=60,
        )
        server.start()
    except Exception as exc:
        error = "%s: %s" % (type(exc).__name__, exc)
    finally:
        if server is not None:
            server.stop()
    for label, path in (("data", data), ("bundles", bundles), ("audit", audit), ("replay", replay)):
        if path.exists():
            modes[label] = path.stat().st_mode & 0o777
    permissive = any(mode & 0o077 for mode in modes.values())
    hole = error is None and len(modes) == 4 and permissive
    formatted = {key: oct(value) for key, value in sorted(modes.items())}
    return {
        "hole": hole,
        "detail": "error=%r modes=%r" % (error, formatted),
    }


def _probe_corrupt_index_wrong_status(source, root):
    import hashlib

    import ed25519_98 as ed25519
    import selfdev_evidence_share99 as share

    private = root / "alice.key"
    seed = b"A" * 32
    ed25519.write_private_key(private, seed)
    public_bytes = ed25519.public_from_seed(seed)
    public_path = ed25519.write_public_key_beside(private, public_bytes)
    alice_id = hashlib.sha256(public_bytes).hexdigest()
    server = share.ShareServer(
        host="127.0.0.1", port=0, allowed_public_keys=[public_path],
        data_dir=root / "server", timestamp_window=60,
    )

    def attempt(action):
        try:
            payload = action()
            return {"ok": True, "status": payload.get("status")}
        except Exception as exc:
            return {"ok": False, "status": getattr(exc, "status", None),
                    "reason": getattr(exc, "reason", None),
                    "error": "%s: %s" % (type(exc).__name__, exc)}

    server.start()
    try:
        server.bundle_store.publish(alice_id, b"stored-bundle", "ed25519", 1)
        index = server.bundle_dir / alice_id / share.INDEX_NAME
        index.write_text("{broken", encoding="utf-8")
        delete_version = attempt(
            lambda: share.delete_bundle_version(server.url, private, alice_id, 1))
        list_page = attempt(
            lambda: share.list_bundles(server.url, private, page_size=1))
        delete_all = attempt(
            lambda: share.delete_bundle(server.url, private, alice_id))
    finally:
        server.stop()
    delete_bad = (delete_version.get("status") == 400
                  and delete_version.get("reason") == "malformed_version")
    list_bad = (list_page.get("status") == 400
                and list_page.get("reason") == "malformed_list_query")
    return {
        "hole": delete_bad or list_bad,
        "detail": "delete_version=%r list_page=%r delete_all=%r" % (
            delete_version, list_page, delete_all),
    }


def _probe_numeric_overflow_status(source, root):
    import hashlib
    import http.client
    import time

    import ed25519_98 as ed25519
    import selfdev_evidence_share99 as share

    private = root / "alice.key"
    seed = b"A" * 32
    ed25519.write_private_key(private, seed)
    public_bytes = ed25519.public_from_seed(seed)
    public_path = ed25519.write_public_key_beside(private, public_bytes)
    alice_id = hashlib.sha256(public_bytes).hexdigest()
    server = share.ShareServer(
        host="127.0.0.1", port=0, allowed_public_keys=[public_path],
        data_dir=root / "server", timestamp_window=60,
    )

    def raw(method, path, headers=None, extra_headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
        try:
            connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            connection.putheader("Host", "127.0.0.1")
            for key, value in (headers or {}).items():
                connection.putheader(key, value)
            for key, value in (extra_headers or []):
                connection.putheader(key, value)
            connection.endheaders(None)
            response = connection.getresponse()
            data = response.read(65536)
            try:
                payload = json.loads(data)
            except Exception:
                payload = {}
            reason = payload.get("reason") if isinstance(payload, dict) else None
            return response.status, reason
        finally:
            connection.close()

    server.start()
    try:
        huge = "9" * 5000
        timestamp = str(int(time.time()))
        cases = {}
        cases["page_size"] = raw("GET", "/list?page_size=" + huge)
        cases["version"] = raw("GET", "/bundle/" + alice_id + "?version=" + huge)
        cases["timestamp"] = raw(
            "GET", "/list",
            headers={share.HEADER_KEY_ID: alice_id, share.HEADER_NONCE: "nonce-0001",
                     share.HEADER_TIMESTAMP: huge, share.HEADER_SIGNATURE: "0" * 128})
        cases["content_length"] = raw(
            "POST", "/prune",
            headers={share.HEADER_KEY_ID: alice_id, share.HEADER_NONCE: "nonce-0002",
                     share.HEADER_TIMESTAMP: timestamp, share.HEADER_SIGNATURE: "0" * 128},
            extra_headers=[("Content-Length", huge)])
    finally:
        server.stop()
    bad = {key: value for key, value in cases.items()
           if value[0] == 500 or value[1] == "server_error"}
    detail = " ".join("%s=%r/%r" % (key, cases[key][0], cases[key][1])
                      for key in sorted(cases))
    return {"hole": bool(bad), "detail": detail}


PROBES = {
    "capability_passed_false": _probe_capability_passed_false,
    "schema_sandbox_escape": _probe_schema_sandbox_escape,
    "sql_attach_sandbox_escape": _probe_sql_attach_sandbox_escape,
    "live_temp_receipt_cleanup": _probe_live_temp_receipt_cleanup,
    "recovery_double_run": _probe_recovery_double_run,
    "comment_only_test_reference": _probe_comment_only_test_reference,
    "missing_sqlite_table": _probe_missing_sqlite_table,
    "old_done_row_recovery": _probe_old_done_row_recovery,
    "user_site_torch_gate": _probe_user_site_torch_gate,
    "watchdog_clean_after_failure": _probe_watchdog_clean_after_failure,
    "fake_review_receipt": _probe_fake_review_receipt,
    "old_rotated_key": _probe_old_rotated_key,
    "service_evidence_tampered_done": _probe_service_evidence_tampered_done,
    "service_evidence_claimed_valid_done": _probe_service_evidence_claimed_valid_done,
    "service_evidence_stale_last_json": _probe_service_evidence_stale_last_json,
    "service_live_heartbeat_double_run": _probe_service_live_heartbeat_double_run,
    "service_old_done_row_drop": _probe_service_old_done_row_drop,
    "revocation_crash_window": _probe_revocation_crash_window,
    "owner_check_user_site_torch": _probe_owner_check_user_site_torch,
    "repair_runner_sandbox_escape": _probe_repair_runner_sandbox_escape,
    "finder_unsandboxed_tests": _probe_finder_unsandboxed_tests,
    "local_guard_dirfd_escape": _probe_local_guard_dirfd_escape,
    "local_guard_sqlite_escape": _probe_local_guard_sqlite_escape,
    "local_guard_outside_reads": _probe_local_guard_outside_reads,
    "local_runner_fake_receipt": _probe_local_runner_fake_receipt,
    "finder_path_traversal_read": _probe_finder_path_traversal_read,
    "share_cross_key_prune": _probe_share_cross_key_prune,
    "retired_key_fail_open": _probe_retired_key_fail_open,
    "replay_eviction_replay": _probe_replay_eviction_replay,
    "portability_archive_expansion": _probe_portability_archive_expansion,
    "watchdog_stop_masks_failure": _probe_watchdog_stop_masks_failure,
    "capability_timeout_grandchild": _probe_capability_timeout_grandchild,
    "queue_size_limit_mismatch": _probe_queue_size_limit_mismatch,
    "budget_invalid_date": _probe_budget_invalid_date,
    "live_tls_unspecified_address": _probe_live_tls_unspecified_address,
    "doctor_permissive_modes": _probe_doctor_permissive_modes,
    "quality_gate_zero_tests": _probe_quality_gate_zero_tests,
    "quality_gate_skipped_count": _probe_quality_gate_skipped_count,
    "ed25519_small_order_key": _probe_ed25519_small_order_key,
    "patch_signing_rewrites_pub": _probe_patch_signing_rewrites_pub,
    "finder_fake_unittest_result": _probe_finder_fake_unittest_result,
    "finder_forced_local_runner": _probe_finder_forced_local_runner,
    "repair_fake_json_result": _probe_repair_fake_json_result,
    "repair_scope_read_oracle": _probe_repair_scope_read_oracle,
    "project_logs_terror_exception": _probe_project_logs_terror_exception,
    "node_marker_fail_open": _probe_node_marker_fail_open,
    "prune_cross_key_reference": _probe_prune_cross_key_reference,
    "share_permissive_state_modes": _probe_share_permissive_state_modes,
    "corrupt_index_wrong_status": _probe_corrupt_index_wrong_status,
    "numeric_overflow_status": _probe_numeric_overflow_status,
}


def _run_probe(case, checkout):
    source = _source_dir(checkout)
    sys.path.insert(0, str(source))
    root = Path(tempfile.mkdtemp(prefix="naroth-audit-" + case + "-"))
    try:
        return PROBES[case](source, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _run_case(case, checkout, timeout):
    command = [
        sys.executable,
        "-B",
        str(Path(__file__).resolve()),
        "--probe",
        case,
        str(checkout),
    ]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if case == "local_guard_outside_reads":
        env["NAROTH_AUDIT_PARENT_MARKER"] = "audit-parent-env-marker"
    try:
        proc = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {"case": case, "status": "ERROR", "detail": "probe timed out after %ss" % timeout}
    lines = [
        line for line in (proc.stdout or "").splitlines()
        if line.startswith("AUDIT_RESULT ")
    ]
    if not lines:
        tail = "\n".join((proc.stdout or "").splitlines()[-8:])
        return {
            "case": case,
            "status": "ERROR",
            "detail": "probe exit %r without result; output=%r" % (proc.returncode, tail),
        }
    try:
        result = json.loads(lines[-1][len("AUDIT_RESULT "):])
    except ValueError as exc:
        return {"case": case, "status": "ERROR", "detail": "bad probe result: " + str(exc)}
    if result.get("error"):
        return {"case": case, "status": "ERROR", "detail": str(result["error"])}
    hole = bool(result.get("hole"))
    return {
        "case": case,
        "status": "PASS" if hole else "FIXED",
        "detail": str(result.get("detail") or ""),
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--probe":
        if len(argv) != 3 or argv[1] not in PROBES:
            print("usage: audit_review_branch.py --probe CASE CHECKOUT", file=sys.stderr)
            return 2
        try:
            result = _run_probe(argv[1], argv[2])
        except Exception as exc:
            result = {"hole": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        print("AUDIT_RESULT " + json.dumps(result, sort_keys=True))
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", help="path to a checkout of the review branch")
    parser.add_argument("--case", action="append", choices=CASE_NAMES,
                        help="run only this case (repeatable)")
    parser.add_argument("--require-fixed", action="store_true",
                        help="exit 1 while any case reports PASS")
    parser.add_argument("--timeout", type=float, default=120.0,
                        help="timeout in seconds for each case (default 120)")
    parser.add_argument("--list", action="store_true", help="list case names and exit")
    args = parser.parse_args(argv)
    if args.list:
        for name, description in CASES:
            print("%s: %s" % (name, description))
        return 0
    try:
        _source_dir(args.checkout)
    except ValueError as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    selected = [(name, desc) for name, desc in CASES
                if not args.case or name in set(args.case)]
    passed = fixed = errors = 0
    for name, _description in selected:
        row = _run_case(name, args.checkout, args.timeout)
        if row["status"] == "ERROR":
            errors += 1
            print("ERROR %s: %s" % (name, row["detail"]))
        elif row["status"] == "PASS":
            passed += 1
            print("PASS %s: hole still present - %s" % (name, row["detail"]))
        else:
            fixed += 1
            print("FIXED %s: hole closed - %s" % (name, row["detail"]))
    print("SUMMARY: %d PASS (hole still present), %d FIXED (hole closed), %d ERROR"
          % (passed, fixed, errors))
    if errors:
        return 1
    if args.require_fixed and passed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
