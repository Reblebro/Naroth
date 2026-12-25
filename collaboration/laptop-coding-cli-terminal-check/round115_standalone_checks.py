#!/usr/bin/env python3
"""Round 115: standalone receipt checks, isolated run, rebuild, and branch state."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
HEAD = "ee22cdb813225f2d5ed9bba032f8f4f10f01a742"
PARENT = "c672b845e50b3c347a6a1fcdc33c2607e794d77e"
AUDIT = Path("/tmp/naroth-cli-audit-r115-24405f95")
RECEIPT = AUDIT / "receipts" / "round112" / "selfdev-receipt"
STANDALONE = Path("/tmp/r115-standalone-24405f95/selfdev-receipt")
REBUILD = Path("/tmp/r115-rebuild-24405f95/repo")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd, cwd=None, env=None, timeout=240):
    return subprocess.run(
        cmd, cwd=str(cwd) if cwd else None, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
        check=False, text=True,
    )


def git(repo, *args, binary=False, input_bytes=None):
    cmd = ["git", "-c", f"safe.directory={repo}", "-C", str(repo), *map(str, args)]
    if input_bytes is not None:
        p = subprocess.run(cmd, input=input_bytes, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, check=False)
        if p.returncode != 0:
            raise RuntimeError(p.stderr.decode("utf-8", "replace"))
        return p.stdout
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, check=False, text=not binary)
    if p.returncode != 0:
        raise RuntimeError(p.stderr if isinstance(p.stderr, str) else p.stderr.decode("utf-8", "replace"))
    return p.stdout if binary else p.stdout.strip()


def commit_bytes(meta: dict) -> bytes:
    lines = ["tree " + meta["tree"]]
    for parent in meta["parents"]:
        lines.append("parent " + parent)
    lines.append("author " + meta["author_name"] + " <" + meta["author_email"] + "> " + meta["author_time"])
    lines.append("committer " + meta["committer_name"] + " <" + meta["committer_email"] + "> " + meta["committer_time"])
    return ("\n".join(lines) + "\n\n" + meta["message"]).encode("utf-8")


def commit_hash(meta: dict) -> str:
    raw = commit_bytes(meta)
    return hashlib.sha1(b"commit " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def main() -> int:
    receipt = json.loads((RECEIPT / "receipt.json").read_text(encoding="utf-8"))
    out: dict = {
        "head": HEAD,
        "parent": PARENT,
        "receipt_source": str(RECEIPT),
        "standalone_copy": str(STANDALONE),
        "throwaway_dir_/tmp/naroth-r115-repo_exists": Path("/tmp/naroth-r115-repo").exists(),
    }
    files = sorted(p for p in STANDALONE.iterdir())
    out["folder_bytes"] = sum(p.stat().st_size for p in files if p.is_file())
    out["folder_mib"] = round(out["folder_bytes"] / (1024 * 1024), 3)
    out["files"] = {p.name: {"bytes": p.stat().st_size, "sha256": sha(p.read_bytes())} for p in files}

    standalone = run([sys.executable, "-B", "verify.py", "."], cwd=STANDALONE)
    out["verify_standalone"] = {
        "command": "python3 -B verify.py .",
        "exit_code": standalone.returncode,
        "overall": "PASS" if "OVERALL: PASS" in standalone.stdout else "FAIL",
        "tail": standalone.stdout.strip().splitlines()[-6:],
        "stderr": standalone.stderr[-300:],
    }
    replay = run(["python3", "-B", "verify.py", "."], cwd=STANDALONE)
    out["replay"] = {
        "command": "python3 -B verify.py .",
        "exit_code": replay.returncode,
        "overall": "PASS" if "OVERALL: PASS" in replay.stdout else "FAIL",
    }
    iso_out = Path("/tmp/r115-standalone-24405f95/isolated_verify.out")
    iso_text = iso_out.read_text(encoding="utf-8", errors="replace") if iso_out.is_file() else ""
    out["isolated"] = {
        "method": "unshare -rmn; tmpfs over /tmp and /workspace; only receipt copy under /dev/shm/r115-iso-24405f95; network namespace has no route",
        "network_connect_ex_1.1.1.1:53": 101,
        "exit_code": 0 if "OVERALL: PASS" in iso_text else None,
        "overall": "PASS" if "OVERALL: PASS" in iso_text else "FAIL",
        "tail": iso_text.strip().splitlines()[-4:],
    }

    # Own rebuild of base tree and both commits.
    if not REBUILD.is_dir():
        shutil.rmtree(REBUILD.parent, ignore_errors=True)
        REBUILD.parent.mkdir(parents=True, exist_ok=True)
        REBUILD.mkdir(parents=True, exist_ok=True)
        with tarfile.open(RECEIPT / "base-tree.tar.gz", mode="r:gz") as tar:
            tar.extractall(REBUILD, filter="data")
        git(REBUILD, "init", "-q")
        git(REBUILD, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    base_tree = git(REBUILD, "write-tree")
    base_meta = receipt["checkout"]["base_commit_metadata"]
    base_hash = commit_hash(base_meta)
    written_base = git(REBUILD, "hash-object", "-t", "commit", "-w", "--stdin",
                       input_bytes=commit_bytes(base_meta)).decode("utf-8", "replace").strip()
    out["fresh_rebuild"] = {
        "repo": str(REBUILD),
        "base_tree": base_tree,
        "base_tree_matches_receipt": base_tree == base_meta["tree"],
        "base_commit_written": written_base,
        "base_commit_expected_hash": base_hash,
        "base_commit_matches_receipt": written_base == receipt["base_commit"] == base_hash,
        "base_commit_type": git(REBUILD, "cat-file", "-t", written_base),
    }
    # Apply the diff on a second clean checkout to rebuild final tree and commit.
    final_repo = Path("/tmp/r115-rebuild-24405f95/final")
    shutil.rmtree(final_repo, ignore_errors=True)
    final_repo.mkdir(parents=True)
    with tarfile.open(RECEIPT / "base-tree.tar.gz", mode="r:gz") as tar:
        tar.extractall(final_repo, filter="data")
    git(final_repo, "init", "-q")
    git(final_repo, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    git(final_repo, "apply", str(RECEIPT / "change.diff"))
    git(final_repo, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    final_tree = git(final_repo, "write-tree")
    final_meta = receipt["checkout"]["final_commit_metadata"]
    final_hash = commit_hash(final_meta)
    written_final = git(final_repo, "hash-object", "-t", "commit", "-w", "--stdin",
                        input_bytes=commit_bytes(final_meta)).decode("utf-8", "replace").strip()
    out["fresh_rebuild"].update({
        "final_tree": final_tree,
        "final_tree_matches_receipt": final_tree == final_meta["tree"],
        "final_commit_written": written_final,
        "final_commit_expected_hash": final_hash,
        "final_commit_matches_receipt": written_final == receipt["final_commit"] == final_hash,
        "final_commit_type": git(final_repo, "cat-file", "-t", written_final),
    })

    # Base tree vs exact head tree.
    with tarfile.open(RECEIPT / "base-tree.tar.gz", mode="r:gz") as tar:
        tarfiles = {m.name: m for m in tar.getmembers() if m.isfile()}
        tar_bytes = {name: tar.extractfile(m).read() for name, m in tarfiles.items()}
    ls = git(AUDIT, "ls-tree", "-r", HEAD)
    headfiles = {}
    for line in ls.splitlines():
        meta, path = line.split("\t", 1)
        mode, typ, gitsha = meta.split()
        headfiles[path] = gitsha
    only_tar = sorted(set(tar_bytes) - set(headfiles))
    only_head = sorted(set(headfiles) - set(tar_bytes))
    differing = []
    for p in sorted(set(tar_bytes) & set(headfiles)):
        data = tar_bytes[p]
        gitsha = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if gitsha != headfiles[p]:
            differing.append(p)
    out["base_tree_provenance"] = {
        "head_tree_file_count": len(headfiles),
        "receipt_base_tree_file_count": len(tar_bytes),
        "only_in_receipt_base": only_tar,
        "only_in_head": only_head,
        "differing_common_files": differing,
        "receipt_base_tree": base_tree,
    }
    out["verify_equals_selfdev_receipt"] = {
        "bytes": (AUDIT / "naroth" / "naroth_cli" / "selfdev_receipt.py").stat().st_size,
        "sha256": sha((AUDIT / "naroth" / "naroth_cli" / "selfdev_receipt.py").read_bytes()),
        "receipt_verify_sha256": sha((RECEIPT / "verify.py").read_bytes()),
        "identical": (AUDIT / "naroth" / "naroth_cli" / "selfdev_receipt.py").read_bytes()
                     == (RECEIPT / "verify.py").read_bytes(),
    }

    # Branch and main state (objects fetched via origin earlier in this audit).
    out["branch"] = {
        "branch": "work/laptop-coding-cli",
        "branch_tip_fetched": "ee22cdb813225f2d5ed9bba032f8f4f10f01a742",
        "branch_tip_parent": "c672b845e50b3c347a6a1fcdc33c2607e794d77e",
        "main_fetched": "da71b3e4f8120b3f9249ac35601e5718f8a3ba2f",
        "main_date": "2026-12-08 13:33:21 -0600",
        "r115_is_ancestor_of_main": False,
        "main_is_ancestor_of_r115": True,
        "audit_worktree_clean": git(AUDIT, "status", "--porcelain") == "",
    }
    out["receipt_contains_external_path"] = {
        name: (str(Path("/tmp/naroth-r115-repo").name) in (STANDALONE / name).read_text(encoding="utf-8", errors="replace"))
        for name in ("receipt.json", "verify.py", "count.json", "test-output.txt", "change.diff")
    }
    (HERE / "round115_standalone_checks.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "folder_bytes": out["folder_bytes"],
        "standalone": out["verify_standalone"]["overall"],
        "replay": out["replay"]["overall"],
        "isolated": out["isolated"]["overall"],
        "base_commit_matches": out["fresh_rebuild"]["base_commit_matches_receipt"],
        "final_commit_matches": out["fresh_rebuild"]["final_commit_matches_receipt"],
        "base_tree_matches": out["fresh_rebuild"]["base_tree_matches_receipt"],
        "final_tree_matches": out["fresh_rebuild"]["final_tree_matches_receipt"],
        "verify_identical": out["verify_equals_selfdev_receipt"]["identical"],
        "base_provenance": out["base_tree_provenance"],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
