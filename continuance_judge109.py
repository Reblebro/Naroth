"""Independent candidate identity gate. No planner imports, execution or signing.

Inputs are supplied by a trusted evaluator after candidate freeze. This verifies
Git identity and scope, not semantic correctness or origin of a proposal.
Use a trusted, disposable Git repository with no untrusted configuration.
"""
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

class Refused(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise Refused(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def oid(value, length=40):
    require(type(value) is str and re.fullmatch("[0-9a-f]{%d}" % length, value) is not None,
            "invalid digest")
    return value

def git(repo, *args, data=None, index=None):
    # Strip inherited Git overrides and user configuration; trusted local repo
    # configuration is still a precondition. No candidate code is executed.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C")
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    try:
        p = subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull,
                            "-C", str(repo), *args], input=data,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=env, timeout=30, check=True)
    except (subprocess.SubprocessError, OSError) as exc:
        raise Refused("git reconstruction failed") from exc
    return p.stdout

def safe_path(path):
    require(type(path) is str and 0 < len(path) <= 240 and
            re.fullmatch(r"[A-Za-z0-9_./-]+", path) is not None,
            "invalid scope path")
    p = PurePosixPath(path)
    require(not p.is_absolute() and str(p) == path and
            all(x not in (".", "..", ".git") for x in p.parts),
            "invalid scope path")
    return path

def blob(repo, commit, path):
    entry = git(repo, "ls-tree", "-z", commit, "--", path)
    require(entry.count(b"\0") == 1, "missing or ambiguous file")
    meta, name = entry[:-1].split(b"\t", 1)
    mode, kind, object_id = meta.split(b" ")
    require(name.decode("ascii") == path and mode == b"100644" and kind == b"blob",
            "non-regular or executable file")
    return git(repo, "cat-file", "blob", object_id.decode("ascii"))

def verify_candidate(repo, frozen, patch, plan):
    """Return structural evidence, never an acceptance or authorization.
    
    frozen must originate outside the candidate: parent, parent_tree,
    candidate, candidate_tree, exact scope mapping path -> prior SHA256,
    patch_sha256, plan_sha256. All edits must modify existing regular files.
    """
    keys = {"parent", "parent_tree", "candidate", "candidate_tree", "scope",
            "patch_sha256", "plan_sha256"}
    require(type(frozen) is dict and set(frozen) == keys, "freeze schema")
    parent, pt, cand, ct = (oid(frozen[k]) for k in
                            ("parent", "parent_tree", "candidate", "candidate_tree"))
    scope = frozen["scope"]
    require(type(scope) is dict and 0 < len(scope) <= 16, "scope bounds")
    for path, digest in scope.items():
        safe_path(path)
        oid(digest, 64)
    require(type(patch) is bytes and 0 < len(patch) <= 2*1024*1024 and
            type(plan) is bytes and 0 < len(plan) <= 2*1024*1024, "artifact bounds")
    require(sha(patch) == oid(frozen["patch_sha256"], 64) and
            sha(plan) == oid(frozen["plan_sha256"], 64), "artifact digest")
    require(parent != cand and pt != ct, "empty candidate")
    for commit, expected in ((parent, pt), (cand, ct)):
        require(git(repo, "cat-file", "-t", commit).strip() == b"commit" and
                git(repo, "rev-parse", commit + "^{tree}").strip().decode() == expected,
                "source tree identity")
    require(git(repo, "rev-list", "--parents", "-n", "1", cand).decode().split()
            == [cand, parent], "candidate parent")
    raw = git(repo, "diff-tree", "--no-commit-id", "-r", "--no-renames",
              "--name-status", "-z", parent, cand).split(b"\0")
    require(raw[-1] == b"" and len(raw[:-1]) % 2 == 0, "diff format")
    paths = []
    for status, name in zip(raw[0:-1:2], raw[1:-1:2]):
        require(status == b"M", "only existing file modifications permitted")
        try:
            path = safe_path(name.decode("ascii"))
        except UnicodeError as exc:
            raise Refused("invalid path encoding") from exc
        require(path in scope and path not in paths, "unexpected write set")
        paths.append(path)
    require(set(paths) == set(scope), "partial or unexpected write set")
    for path in paths:
        require(sha(blob(repo, parent, path)) == scope[path], "stale preimage")
        blob(repo, cand, path)
    # Reapply the exact supplied bytes to a fresh index. Never run candidate code.
    with tempfile.TemporaryDirectory(prefix="naroth-judge-") as tmp:
        index = Path(tmp) / "index"
        git(repo, "read-tree", parent, index=index)
        git(repo, "apply", "--cached", "--binary", "--whitespace=nowarn",
            "-", data=patch, index=index)
        rebuilt = git(repo, "write-tree", index=index).strip().decode()
    require(rebuilt == ct, "patch does not reconstruct candidate tree")
    return dict(format="naroth-independent-identity-v1", parent=parent,
                parent_tree=pt, candidate=cand, candidate_tree=ct,
                patch_sha256=sha(patch), plan_sha256=sha(plan),
                scope=sorted(paths), structural_verified=True,
                semantic_verified=False, production_authorized=False)
