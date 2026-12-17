#!/usr/bin/env python3
"""Reusable audit for confirmed findings in a Naroth review-branch checkout.

Usage:
  python3 -B naroth/audit_review_branch.py /path/to/checkout
  python3 -B naroth/audit_review_branch.py /path/to/checkout --case CASE
  python3 -B naroth/audit_review_branch.py /path/to/checkout --require-fixed

Each case runs in an isolated child process with a temporary directory. The
checkout is read only. The only network use is a loopback ShareServer for the
rotated-key publish probe. No real keys or owner data are used.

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
