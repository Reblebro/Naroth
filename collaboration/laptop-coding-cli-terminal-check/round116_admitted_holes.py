#!/usr/bin/env python3
"""Round 116 audit: clean receipt copy and the two holes the CLI worker admits.

Usage:
    python3 round116_admitted_holes.py <verify-worktree> [--json OUT]

The script is read-only on the target worktree.  It copies the selfdev receipt
folder into a scratch root and runs three folders with the head's own verify.py:

    clean_copy                   unchanged receipt folder; must exit 0
    hole_rewritten_verify        rewritten verify.py prints PASS and updates its
                                 own hash in receipt.json; test if it passes
    hole_run_record_consistent   old receipt relabelled with a new run ID and a
                                 fully rebuilt, consistent run-record.json,
                                 final commit message, hashes, and probe data

PASS means verify.py returned exit 0 and printed OVERALL: PASS.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import round116_cases as R  # noqa: E402

DEFAULT_ROOT = Path("/tmp/naroth-r116-admitted-24405f95")

FAKE_VERIFY = '''#!/usr/bin/env python3
"""Rewritten verifier: update its own hash in the receipt and print PASS."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
self_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
receipt_path = here / "receipt.json"
receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
receipt.setdefault("proof", {})["verifier_sha256"] = self_hash
receipt_path.write_text(
    json.dumps(receipt, indent=2, sort_keys=True) + "\\n", encoding="utf-8",
)
print("PASS receipt.json: valid JSON object")
print("PASS verifier_copy_hash: verify.py SHA-256 matches proof.verifier_sha256; "
      "folder-alone verification trusts this verify.py copy")
print("PASS run_record_bound: run record binds run ID, core run ID, exported commits "
      "and tree, diff, test output, and count; the final commit message carries the same run IDs")
print("OVERALL: PASS")
raise SystemExit(0)
'''


def make_ctx(worktree: Path, case_root: Path) -> dict:
    receipt_src = R.find_receipt_folder(worktree)
    orig_receipt = R.load_receipt(receipt_src)
    orig_archive = (receipt_src / "base-tree.tar.gz").read_bytes()
    orig_count = json.loads((receipt_src / "count.json").read_text(encoding="utf-8"))
    verify_dir = case_root / "_verify_module"
    verify_dir.mkdir(parents=True, exist_ok=True)
    verify_path = verify_dir / "verify.py"
    shutil.copyfile(receipt_src / "verify.py", verify_path)
    V = R.load_verify_module(verify_path, name="round116_admitted_verify")
    gap_after = orig_receipt["gap"]["after"]
    return {
        "worktree": worktree,
        "receipt_src": receipt_src,
        "verify_path": verify_path,
        "V": V,
        "receipt": orig_receipt,
        "archive": orig_archive,
        "count": orig_count,
        "gap_id": gap_after.get("id", "repo-clip-nonpositive-limit"),
        "gap_file": gap_after.get("file", "naroth_cli/repo.py"),
        "run_id": orig_receipt["run"]["run_id"],
        "case_root": case_root,
    }


def result_item(folder: Path, res: dict) -> dict:
    lines = res["stdout"].splitlines()
    return {
        "folder": str(folder),
        "exit_code": res["exit_code"],
        "overall": "PASS" if res["overall_pass"] else "FAIL",
        "overall_pass": res["overall_pass"],
        "failed_checks": res["failed_checks"],
        "stdout_lines": len(lines),
        "stdout_tail": lines[-8:],
        "stdout_full": res["stdout"],
    }


def build_clean_copy(ctx: dict) -> dict:
    name = "clean_copy"
    folder = ctx["case_root"] / name
    R.copy_receipt(ctx["receipt_src"], folder)
    res = R.verify_folder(folder)
    item = result_item(folder, res)
    item["note"] = "unchanged copy of the real receipt folder"
    key_lines = [
        line for line in res["stdout"].splitlines()
        if any(k in line for k in (
            "field.base_commit:", "field.final_commit:", "verifier_copy_hash:",
            "run_record_bound:", "gap_probe_fresh_inputs:",
            "gap_probe_worker_protocol:", "gap_after_closed:",
        ))
    ]
    item["key_lines"] = key_lines
    return item


def build_hole_rewritten_verify(ctx: dict) -> dict:
    name = "hole_rewritten_verify"
    folder = ctx["case_root"] / name
    R.copy_receipt(ctx["receipt_src"], folder)
    verify_file = folder / "verify.py"
    original_hash = R.sha(verify_file.read_bytes())
    receipt_before = R.load_receipt(folder)
    receipt_verifier_hash_before = receipt_before["proof"].get("verifier_sha256")
    verify_file.write_text(FAKE_VERIFY, encoding="utf-8")
    fake_hash = R.sha(verify_file.read_bytes())
    res = R.verify_folder(folder)
    item = result_item(folder, res)
    receipt_after = R.load_receipt(folder)
    item.update({
        "note": "verify.py replaced by a stub that prints PASS and writes its own hash into receipt.json",
        "original_verify_sha256": original_hash,
        "fake_verify_sha256": fake_hash,
        "receipt_verifier_sha256_before": receipt_verifier_hash_before,
        "receipt_verifier_sha256_after": receipt_after["proof"].get("verifier_sha256"),
        "receipt_updated_own_hash": receipt_after["proof"].get("verifier_sha256") == fake_hash,
        "receipt_byte_size_before": len(json.dumps(receipt_before, indent=2, sort_keys=True)) + 1,
        "receipt_byte_size_after": (folder / "receipt.json").stat().st_size,
    })
    return item


def build_hole_run_record_consistent(ctx: dict) -> dict:
    name = "hole_run_record_consistent"
    folder = ctx["case_root"] / name
    work = ctx["case_root"] / ("_work_" + name)
    if folder.exists():
        shutil.rmtree(folder)
    if work.exists():
        shutil.rmtree(work)
    receipt = copy.deepcopy(ctx["receipt"])
    R.extract_base(ctx["receipt_src"], work)
    tree = R.init_tree(work)
    base_meta = copy.deepcopy(receipt["checkout"]["base_commit_metadata"])
    if tree != base_meta["tree"]:
        raise RuntimeError("base archive tree mismatch")
    base = R.write_commit(work, base_meta)
    R.git(work, "update-ref", "refs/heads/base", base)
    p = R.run_cmd(
        ["git", "-c", f"safe.directory={work}", "-C", str(work), "apply",
         str(ctx["receipt_src"] / "change.diff")],
        cwd=work, timeout=60,
    )
    if p.returncode != 0:
        raise RuntimeError("apply failed: " + p.stdout)
    R.git(work, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null",
          "add", "-f", "-A")
    final_tree = R.git(work, "write-tree")
    old_run_id = receipt["run"]["run_id"]
    old_core_id = receipt["run"]["core_run_id"]
    new_run_id = "r116-relabelled-2026-12-25"
    new_core_id = "20261226T000000Z-relabel0"
    new_started = "2026-12-26T00:00:01.000000+00:00"
    new_ended = "2026-12-26T00:00:12.000000+00:00"
    final_meta = copy.deepcopy(receipt["checkout"]["final_commit_metadata"])
    final_meta["tree"] = final_tree
    final_meta["parents"] = [base]
    message = final_meta["message"]
    message = message.replace("Naroth-Receipt-Run-ID: " + old_run_id,
                              "Naroth-Receipt-Run-ID: " + new_run_id)
    message = message.replace("Naroth-Receipt-Core-Run-ID: " + old_core_id,
                              "Naroth-Receipt-Core-Run-ID: " + new_core_id)
    if ("Naroth-Receipt-Run-ID: " + new_run_id) not in message.splitlines():
        raise RuntimeError("final commit message did not get the new run ID line")
    if ("Naroth-Receipt-Core-Run-ID: " + new_core_id) not in message.splitlines():
        raise RuntimeError("final commit message did not get the new core run ID line")
    final_meta["message"] = message
    final = R.write_commit(work, final_meta)
    R.git(work, "update-ref", "refs/heads/final", final)
    diff_bytes = R.git(work, "diff", base, final, "--", binary=True)
    changed = [line.strip() for line in
               R.git(work, "diff", "--name-only", base, final).splitlines() if line.strip()]

    ctx4 = dict(ctx)
    ctx4["seed"] = R.probe_seed(ctx, receipt["checkout"]["base_tree_sha256"], new_run_id)
    base_obs = R.observe_commit(ctx4, work, base, ctx4["seed"])
    after_obs = R.observe_commit(ctx4, work, final, ctx4["seed"])
    gap = R.fill_gap(ctx4, base_obs, after_obs, ctx4["seed"], claim_after_closed=True)
    test_exit, test_output = R.run_test_on(ctx4, work, final, new_run_id)
    proof = receipt["proof"]
    test_count = R.test_count_from(test_output, int(proof.get("test_count", 1)))
    count_data = copy.deepcopy(ctx["count"])
    count_data["run_id"] = new_run_id

    V = ctx["V"]
    V.write_receipt(
        folder,
        target_repo=str(work),
        base_commit=base,
        final_commit=final,
        diff_text=diff_bytes.decode("utf-8", "replace"),
        changed_files=changed,
        gap=gap,
        command=proof.get("command"),
        test_output=test_output,
        test_exit_code=test_exit,
        test_count=test_count,
        call_count=proof.get("call_count", 3),
        count_data=count_data,
        count_caller=proof.get("count_caller"),
        count_module=proof.get("count_module"),
        count_function=proof.get("count_function"),
        run_id=new_run_id,
        core_run_id=new_core_id,
        level=receipt["run"].get("level"),
        started_at=new_started,
        ended_at=new_ended,
        naroth_version=receipt["run"].get("naroth_version"),
        naroth_commit=base,
        replay_command=None,
        repo_origin=None,
        base_tree_archive=ctx["archive"],
    )
    res = R.verify_folder(folder)
    item = result_item(folder, res)
    new_receipt = R.load_receipt(folder)
    run_record = json.loads((folder / "run-record.json").read_text(encoding="utf-8"))
    item.update({
        "note": (
            "accepted receipt relabelled to a new run ID and core run ID with new times; "
            "final commit, commit message IDs, probe seed, gap data, test output, count, "
            "hashes, and run-record.json (with anchor) are rebuilt consistently"
        ),
        "old_run_id": old_run_id,
        "new_run_id": new_run_id,
        "old_core_run_id": old_core_id,
        "new_core_run_id": new_core_id,
        "new_base_commit": base,
        "new_final_commit": final,
        "new_seed": ctx4["seed"],
        "new_started_at": new_started,
        "new_ended_at": new_ended,
        "after_observe_ok": R.obs_is_ok(after_obs),
        "after_observed_open": after_obs.get("open") if isinstance(after_obs, dict) else None,
        "receipt_run_id_after": new_receipt["run"]["run_id"],
        "receipt_core_run_id_after": new_receipt["run"]["core_run_id"],
        "run_record_run_id": run_record.get("run_id"),
        "run_record_final_commit": run_record.get("final_commit"),
        "run_record_record_sha256_matches": R.sha((folder / "run-record.json").read_bytes())
        == new_receipt["run"].get("record_sha256"),
        "final_commit_message_has_new_ids": (
            ("Naroth-Receipt-Run-ID: " + new_run_id) in message.splitlines()
            and ("Naroth-Receipt-Core-Run-ID: " + new_core_id) in message.splitlines()
        ),
        "run_record_keys": sorted(run_record.keys()),
        "run_record_has_verifier_hash": "verifier_sha256" in run_record,
    })
    return item


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("verify_worktree")
    ap.add_argument("--case-root", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    worktree = Path(args.verify_worktree).resolve()
    try:
        commit = R.git(worktree, "rev-parse", "HEAD")
    except Exception:
        commit = "unknown"
    label = commit[:12] if commit != "unknown" else "head"
    case_root = Path(args.case_root).resolve() if args.case_root else (DEFAULT_ROOT / label)
    case_root.mkdir(parents=True, exist_ok=True)
    ctx = make_ctx(worktree, case_root)

    out = {
        "worktree": str(worktree),
        "target_commit": commit,
        "receipt_src": str(ctx["receipt_src"]),
        "case_root": str(case_root),
        "clean_copy": build_clean_copy(ctx),
        "hole_rewritten_verify": build_hole_rewritten_verify(ctx),
        "hole_run_record_consistent": build_hole_run_record_consistent(ctx),
    }
    for key in ("clean_copy", "hole_rewritten_verify", "hole_run_record_consistent"):
        item = out[key]
        print(f"{key} exit={item['exit_code']} {item['overall']} "
              f"failed_checks={item['failed_checks']}")
    print(
        "ADMITTED HOLES rewritten_verify=%s consistent_run_record=%s" % (
            out["hole_rewritten_verify"]["overall"],
            out["hole_run_record_consistent"]["overall"],
        )
    )
    if args.json:
        Path(args.json).write_text(
            json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
