#!/usr/bin/env python3
"""Round 112: rebuild-receipt adapted check and five own tamper cases."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
NEW_TARGET = Path("/tmp/naroth-cli-head-r112-24405f95")
RECEIPT_SRC = NEW_TARGET / "receipts" / "round112" / "selfdev-receipt"
AUDIT_REPO = Path("/tmp/naroth-r112-audit-24405f95")
CASE_ROOT = Path("/tmp/naroth-r112-tamper-cases-24405f95")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd, cwd=None, env=None, timeout=60):
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env,
                       capture_output=True, text=True, timeout=timeout, check=False)
    return p


def git(repo: Path, *args, check=True) -> str:
    p = run(["git", "-c", f"safe.directory={repo}", "-C", str(repo), *map(str, args)])
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(map(str,args))}: {p.stderr}")
    return p.stdout


def verify(folder: Path) -> dict:
    p = run([sys.executable, "-B", "verify.py", "."], cwd=folder)
    failed = [line for line in p.stdout.splitlines() if line.startswith("FAIL ")]
    return {
        "exit_code": p.returncode,
        "stdout": p.stdout,
        "stderr": p.stderr,
        "failed": failed,
        "overall_pass": p.returncode == 0 and "OVERALL: PASS" in p.stdout,
    }


def copy_receipt(dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(RECEIPT_SRC, dst)


def copy_adapted(dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(CASE_ROOT / "adapted", dst)


def load_receipt(folder: Path) -> dict:
    return json.loads((folder / "receipt.json").read_text(encoding="utf-8"))


def save_receipt(folder: Path, receipt: dict) -> None:
    (folder / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def copy_repo(dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(AUDIT_REPO, dst)


def main() -> int:
    if CASE_ROOT.exists():
        shutil.rmtree(CASE_ROOT)
    CASE_ROOT.mkdir(parents=True)

    base = git(AUDIT_REPO, "rev-parse", "HEAD^").strip()
    final = git(AUDIT_REPO, "rev-parse", "HEAD").strip()
    root = git(AUDIT_REPO, "rev-parse", "HEAD^^").strip()
    base_tree = git(AUDIT_REPO, "rev-parse", f"{base}^{{tree}}").strip()
    final_tree = git(AUDIT_REPO, "rev-parse", f"{final}^{{tree}}").strip()

    results: dict = {
        "rebuilt_repo": {
            "path": str(AUDIT_REPO),
            "base": base, "base_tree": base_tree,
            "final": final, "final_tree": final_tree,
            "root": root,
            "writer_base": "75c081ec140f8c0f18d9dfdc2d062a3182ab467b",
            "writer_final": "fcc46e28042d6611439cebfa36fecfd941947a75",
            "writer_base_tree": "4e35d878a255e1bb6d05c02e8fb884b765535125",
            "writer_final_tree": "9cdad311eaf51c9cbeb21638d563666e38363045",
        },
        "cases": {},
    }

    # 0. Adapted receipt pointing at our rebuilt repo (payload integrity check).
    adapted = CASE_ROOT / "adapted"
    copy_receipt(adapted)
    r = load_receipt(adapted)
    r["target_repo"] = str(AUDIT_REPO)
    r["base_commit"] = base
    r["final_commit"] = final
    r["run"]["naroth_commit"] = root
    r["replay_command"] = f"cd {adapted} && python3 -B verify.py ."
    save_receipt(adapted, r)
    results["adapted"] = verify(adapted)

    # T1: change counted-call number and leave count hash stale.
    c1 = CASE_ROOT / "t1_stale_count_hash"
    copy_adapted(c1)
    r = load_receipt(c1)
    count = json.loads((c1 / "count.json").read_text(encoding="utf-8"))
    count["count"] = 4
    (c1 / "count.json").write_text(json.dumps(count, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    r["proof"]["call_count"] = 4
    # call_count_sha256 intentionally left at the old value.
    save_receipt(c1, r)
    results["cases"]["t1_stale_count_hash"] = {
        "description": "count.json count 3->4 and proof.call_count 4, call_count_sha256 left stale",
        "old_sha": load_receipt(adapted)["proof"]["call_count_sha256"],
        "new_sha": sha((c1 / "count.json").read_bytes()),
        **verify(c1),
    }

    # T2: delete the final commit from the target repo.
    repo2 = CASE_ROOT / "t2_repo"
    copy_repo(repo2)
    git(repo2, "checkout", "-q", "-B", "auditbase", base)
    for ref in git(repo2, "for-each-ref", "--format=%(refname)", "refs/heads").splitlines():
        if ref.strip() and ref.strip() != "refs/heads/auditbase":
            git(repo2, "update-ref", "-d", ref.strip())
    for ref in git(repo2, "for-each-ref", "--format=%(refname)", "refs/tags", "refs/remotes").splitlines():
        if ref.strip():
            git(repo2, "update-ref", "-d", ref.strip())
    git(repo2, "reflog", "expire", "--expire=now", "--all")
    git(repo2, "gc", "--prune=now", "--quiet")
    git(repo2, "prune", "--expire=now")
    gone = run(["git", "-c", f"safe.directory={repo2}", "-C", str(repo2),
                "cat-file", "-t", final])
    c2 = CASE_ROOT / "t2_final_deleted"
    copy_adapted(c2)
    r = load_receipt(c2)
    r["target_repo"] = str(repo2)
    save_receipt(c2, r)
    results["cases"]["t2_final_deleted"] = {
        "description": "copied target repo reset to base and pruned so final_commit object is gone",
        "final_cat_file_rc": gone.returncode,
        "final_cat_file_stderr": gone.stderr.strip(),
        "head": git(repo2, "rev-parse", "HEAD").strip(),
        "base_still_real_rc": run(["git", "-c", f"safe.directory={repo2}", "-C", str(repo2),
                                   "cat-file", "-e", base + "^{commit}"]).returncode,
        **verify(c2),
    }

    # T3: swap in real passing test output from a different seed with matching hash.
    c3 = CASE_ROOT / "t3_other_seed_output"
    copy_adapted(c3)
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(AUDIT_REPO / "naroth"),
        "NAROTH_RECEIPT_RUN_ID": "other-seed-999",
    }
    out3 = run([sys.executable, "-B", "-m", "unittest", "discover",
                "-s", "naroth/tests", "-p", "test_r112_clip_receipt.py", "-q"],
               cwd=AUDIT_REPO, env=env)
    new_output = out3.stdout + out3.stderr
    (c3 / "test-output.txt").write_text(new_output, encoding="utf-8")
    r = load_receipt(c3)
    r["proof"]["output_sha256"] = sha((c3 / "test-output.txt").read_bytes())
    save_receipt(c3, r)
    results["cases"]["t3_other_seed_output"] = {
        "description": "real passing unittest output from another run id (seed other-seed-999) with output_sha256 updated to match; receipt run_id left unchanged",
        "test_exit_code": out3.returncode,
        "new_output": new_output,
        "new_output_sha": r["proof"]["output_sha256"],
        "receipt_run_id": r["run"]["run_id"],
        **verify(c3),
    }

    # T4: repo whose base commit resolves to a different tree (git replace).
    repo4 = CASE_ROOT / "t4_repo"
    copy_repo(repo4)
    git(repo4, "checkout", "-q", base)
    talk = repo4 / "naroth" / "naroth_cli" / "talk.py"
    talk.write_text(talk.read_text(encoding="utf-8") + "\n# tampered base tree for audit case 4\n", encoding="utf-8")
    git(repo4, "add", "naroth/naroth_cli/talk.py")
    alt_tree = git(repo4, "write-tree").strip()
    alt = subprocess.run(
        ["git", "-c", f"safe.directory={repo4}", "-C", str(repo4),
         "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
         "commit-tree", alt_tree, "-m", "alternate base tree for audit case 4"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    git(repo4, "reset", "-q", "--hard", base)
    git(repo4, "replace", base, alt)
    replaced_tree = git(repo4, "rev-parse", f"{base}^{{tree}}").strip()
    base_real_rc = run(["git", "-c", f"safe.directory={repo4}", "-C", str(repo4),
                        "cat-file", "-e", base + "^{commit}"]).returncode
    c4 = CASE_ROOT / "t4_different_base_tree"
    copy_adapted(c4)
    r = load_receipt(c4)
    r["target_repo"] = str(repo4)
    save_receipt(c4, r)
    results["cases"]["t4_different_base_tree"] = {
        "description": "target repo has base commit object present but a git replace ref maps it to an alternate commit whose tree differs (talk.py changed); base/final commits still exist",
        "base_tree_exposed": replaced_tree,
        "original_base_tree": base_tree,
        "alternate_commit": alt,
        "alternate_tree": alt_tree,
        "base_real_rc": base_real_rc,
        **verify(c4),
    }

    # T4b (observation): same base/final commits, working tree of repo is a different tree.
    repo4b = CASE_ROOT / "t4b_repo"
    copy_repo(repo4b)
    git(repo4b, "checkout", "-q", root)
    c4b = CASE_ROOT / "t4b_worktree_differs"
    copy_adapted(c4b)
    r = load_receipt(c4b)
    r["target_repo"] = str(repo4b)
    save_receipt(c4b, r)
    results["cases"]["t4b_worktree_differs"] = {
        "description": "target repo has same base/final commits but is checked out at root commit (different working tree)",
        "head": git(repo4b, "rev-parse", "HEAD").strip(),
        **verify(c4b),
    }

    # T5: false receipt: harmless comment-only diff, gap remains open, original proof/gap claims kept.
    repo5 = CASE_ROOT / "t5_repo"
    copy_repo(repo5)
    git(repo5, "checkout", "-q", "-B", "noop", base)
    repo_py = repo5 / "naroth" / "naroth_cli" / "repo.py"
    text = repo_py.read_text(encoding="utf-8")
    repo_py.write_text(text + "\n# harmless comment; repo.clip not changed\n", encoding="utf-8")
    git(repo5, "add", "naroth/naroth_cli/repo.py")
    env5 = {**os.environ, "GIT_AUTHOR_DATE": "2026-12-25T07:53:41+00:00",
            "GIT_COMMITTER_DATE": "2026-12-25T07:53:41+00:00"}
    p5 = subprocess.run(
        ["git", "-c", f"safe.directory={repo5}", "-C", str(repo5),
         "-c", "user.name=Naroth Receipt", "-c", "user.email=naroth-receipt@example.invalid",
         "commit", "-q", "-m", "Apply self-development fix for repo-clip-nonpositive-limit"],
        capture_output=True, text=True, env=env5, check=True,
    )
    noop = git(repo5, "rev-parse", "HEAD").strip()
    noop_diff = git(repo5, "diff", base, noop, "--", "naroth/naroth_cli/repo.py")
    noop_repo_sha = sha((repo5 / "naroth" / "naroth_cli" / "repo.py").read_bytes())
    # Probe gap on no-op final tree with the head checkout's selfdev module.
    probe_code = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from naroth_cli import selfdev\n"
        "print(repr(selfdev._clip_gap_probe(sys.argv[2])))\n"
    )
    probe5 = run([sys.executable, "-B", "-c", probe_code,
                  str(NEW_TARGET / "naroth"), str(repo5 / "naroth")])
    c5 = CASE_ROOT / "t5_false_receipt_noop"
    copy_adapted(c5)
    r = load_receipt(c5)
    (c5 / "change.diff").write_text(noop_diff, encoding="utf-8")
    r["target_repo"] = str(repo5)
    r["final_commit"] = noop
    r["change"]["diff_sha256"] = sha((c5 / "change.diff").read_bytes())
    r["change"]["files"] = [{"path": "naroth/naroth_cli/repo.py", "sha256": noop_repo_sha}]
    # gap.before says open true, gap.after says open false (unchanged, false for this repo).
    save_receipt(c5, r)
    results["cases"]["t5_false_receipt_noop"] = {
        "description": "target repo final commit changes only a harmless trailing comment in repo.py; repo.clip is still broken (gap probe open). Receipt keeps the original real proof + gap before-open/after-closed claims and updates only commit/diff/file hashes.",
        "noop_final": noop,
        "noop_diff": noop_diff,
        "gap_probe_on_noop_final": probe5.stdout.strip(),
        "gap_before_claimed_open": r["gap"]["before"]["open"],
        "gap_after_claimed_open": r["gap"]["after"]["open"],
        **verify(c5),
    }

    (HERE / "round112_tamper_cases.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print("ADAPTED exit", results["adapted"]["exit_code"],
          "overall", results["adapted"]["overall_pass"])
    for name, item in results["cases"].items():
        print("===", name, "exit", item["exit_code"], "overall_pass", item["overall_pass"])
        print("\n".join(item["failed"]) or "(no FAIL lines)")
        if "noop_diff" in item:
            print("noop_diff:", item["noop_diff"].strip())
            print("gap_probe_on_noop_final:", item["gap_probe_on_noop_final"])
        if "base_tree_exposed" in item:
            print("base_tree_exposed", item["base_tree_exposed"],
                  "original", item["original_base_tree"], "base_real_rc", item["base_real_rc"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
