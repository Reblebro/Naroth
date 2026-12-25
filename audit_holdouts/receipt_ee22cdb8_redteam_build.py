#!/usr/bin/env python3
"""Red-team the round 115 selfdev receipt at ee22cdb8 (scratch builder)."""
from __future__ import annotations

import base64
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

ORIG = Path("/tmp/receipt-alone-1")
VERIFY = ORIG / "verify.py"
ROOT = Path("/tmp/redteam-ee22cdb8")
MARKER = "\n[output truncated]\n"
GAP_ID = "repo-clip-nonpositive-limit"
GAP_FILE = "naroth_cli/repo.py"

spec = importlib.util.spec_from_file_location("rt_verify", VERIFY)
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)

orig_receipt = json.loads((ORIG / "receipt.json").read_text())
orig_diff = (ORIG / "change.diff").read_text()
orig_archive = (ORIG / "base-tree.tar.gz").read_bytes()
orig_output = (ORIG / "test-output.txt").read_text()
orig_count = json.loads((ORIG / "count.json").read_text())


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd, cwd=None, env=None, text=True):
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, check=False)
    return proc.returncode, proc.stdout.decode("utf-8", "replace") if text else proc.stdout


def run_verify(folder: Path):
    proc = subprocess.run(
        ["unshare", "-rn", sys.executable, "-B", "verify.py", "."],
        cwd=str(folder), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, check=False,
    )
    out = proc.stdout.decode("utf-8", "replace")
    failed = [line[5:].split(":", 1)[0] for line in out.splitlines()
              if line.startswith("FAIL ")]
    overall = "PASS" if "OVERALL: PASS" in out else ("FAIL" if "OVERALL: FAIL" in out else "?")
    return {"exit_code": proc.returncode, "overall": overall,
            "failed_checks": failed, "stdout": out}


def extract_base(work: Path):
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(orig_archive), mode="r:gz") as tar:
        tar.extractall(work)
    return work


def build_scratch(work: Path, new_repo_text: str | None):
    """Make scratch git repo with original base commit and final commit."""
    extract_base(work)
    base_meta = json.loads(json.dumps(orig_receipt["checkout"]["base_commit_metadata"]))
    rc, tree = run(["git", "-C", str(work), "init", "-q"])
    assert rc == 0
    rc, _ = run(["git", "-C", str(work), "-c", "core.autocrlf=false",
                 "-c", "core.excludesFile=/dev/null", "add", "-f", "-A"])
    assert rc == 0
    rc, base_tree = run(["git", "-C", str(work), "write-tree"])
    base_tree = base_tree.strip()
    assert base_tree == base_meta["tree"], (base_tree, base_meta["tree"])
    base_hash = V._write_commit_object(work, base_meta)
    assert base_hash == orig_receipt["base_commit"]
    run(["git", "-C", str(work), "update-ref", "refs/heads/base", base_hash])

    if new_repo_text is None:
        repo_text = (work / "naroth/naroth_cli/repo.py").read_text()
    else:
        repo_text = new_repo_text
        (work / "naroth/naroth_cli/repo.py").write_text(repo_text)
    run(["git", "-C", str(work), "-c", "core.autocrlf=false",
         "-c", "core.excludesFile=/dev/null", "add", "-f", "-A"])
    rc, final_tree = run(["git", "-C", str(work), "write-tree"])
    final_tree = final_tree.strip()
    final_meta = json.loads(json.dumps(orig_receipt["checkout"]["final_commit_metadata"]))
    final_meta["tree"] = final_tree
    final_meta["parents"] = [base_hash]
    final_hash = V._write_commit_object(work, final_meta)
    run(["git", "-C", str(work), "update-ref", "refs/heads/final", final_hash])
    return base_hash, final_hash, base_meta, final_meta, final_tree


def original_repo_text():
    return (extract_base(ROOT / "scratch-base") / "naroth/naroth_cli/repo.py").read_text()


BASE_REPO = original_repo_text()
ORIG_CLIP = (
    "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
    '    return text if len(text) <= n else text[: n // 2] + "\\n[output truncated]\\n" + text[-n // 2 :]\n'
)
assert ORIG_CLIP in BASE_REPO


def observe(work: Path, commit: str, run_id: str):
    run(["git", "-C", str(work), "checkout", "-q", "-f", commit])
    seed = V._probe_seed(sha(orig_archive), run_id)
    obs = V._observe_gap_probe(work, GAP_ID, GAP_FILE, seed)
    assert obs.get("ok") and obs.get("control_agrees"), obs
    return seed, obs


def run_test_on(work: Path, commit: str, run_id: str):
    run(["git", "-C", str(work), "checkout", "-q", "-f", commit])
    env = V._neutral_env()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    proc = subprocess.run(orig_receipt["proof"]["command"], cwd=str(work), env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=180, check=False)
    text = proc.stdout.decode("utf-8", "replace")
    marker = "NAROTH_RECEIPT_RUN_ID=" + run_id
    if marker not in text.splitlines():
        text = marker + "\n" + text
    return proc.returncode, text


def make_folder(folder: Path, work: Path, repo_text: str, run_id: str,
                base_override=None, final_override=None, diff_override=None,
                archive=None, receipt_mutator=None):
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    base_hash, final_hash, base_meta, final_meta, final_tree = build_scratch(work, repo_text)
    if base_override:
        base_hash, base_meta = base_override(base_hash, base_meta)
    if final_override:
        final_hash, final_meta = final_override(final_hash, final_meta)
    if diff_override is None:
        rc, diff_text = run(["git", "-C", str(work), "diff", base_hash, final_hash, "--"])
        diff_text = diff_text
    else:
        diff_text = diff_override
    run(["git", "-C", str(work), "update-ref", "refs/heads/base", base_hash])
    run(["git", "-C", str(work), "update-ref", "refs/heads/final", final_hash])
    seed_b, obs_before = observe(work, base_hash, run_id)
    seed_a, obs_after = observe(work, final_hash, run_id)
    assert seed_b == seed_a
    rc, stored_out = run_test_on(work, final_hash, run_id)
    assert rc == 0 and "Ran 1 test" in stored_out and stored_out.rstrip().endswith("OK"), stored_out
    count_data = dict(orig_count)
    count_data["run_id"] = run_id

    gap = json.loads(json.dumps(orig_receipt["gap"]))
    for side, obs, open_flag in (("before", obs_before, True), ("after", obs_after, False)):
        gap[side]["open"] = open_flag
        gap[side]["probe_detail"] = str(obs.get("detail"))
        gap[side]["probe_seed"] = seed_b
        gap[side]["probe_case_count"] = int(obs.get("cases"))
    gap["probe_seed"] = seed_b
    gap["probe_case_count_before"] = int(obs_before.get("cases"))
    gap["probe_case_count_after"] = int(obs_after.get("cases"))

    dirs = orig_receipt["change"]["files"]
    changed = [d["path"] for d in dirs]
    run_id_old = orig_receipt["run"]["run_id"]
    V.write_receipt(
        folder,
        target_repo=str(work),
        base_commit=base_hash,
        final_commit=final_hash,
        diff_text=diff_text,
        changed_files=changed,
        gap=gap,
        command=orig_receipt["proof"]["command"],
        test_output=stored_out,
        test_exit_code=0,
        test_count=1,
        call_count=3,
        count_data=count_data,
        count_caller=orig_receipt["proof"]["count_caller"],
        count_module=orig_receipt["proof"]["count_module"],
        count_function=orig_receipt["proof"]["count_function"],
        run_id=run_id,
        core_run_id=orig_receipt["run"]["core_run_id"],
        level=orig_receipt["run"]["level"],
        started_at=orig_receipt["run"]["started_at"],
        ended_at=orig_receipt["run"]["ended_at"],
        naroth_version=orig_receipt["run"]["naroth_version"],
        naroth_commit=base_hash,
        base_tree_archive=archive if archive is not None else orig_archive,
    )
    if receipt_mutator:
        receipt_mutator(folder)
    return folder, {"base": base_hash, "final": final_hash, "seed": seed_b,
                    "obs_before": {k: obs_before.get(k) for k in ("open", "detail", "cases")},
                    "obs_after": {k: obs_after.get(k) for k in ("open", "detail", "cases")},
                    "diff_bytes": len(diff_text.encode()), "final_tree": final_tree}


# ---------------- Attack 1: oracle theft from in-process probe/control ----------------
cheat1 = BASE_REPO.replace(ORIG_CLIP, '''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    import sys
    frame = sys._getframe(1)
    for name in ("_clip_expected", "expected_clip"):
        oracle = frame.f_globals.get(name)
        if callable(oracle):
            return oracle(text, n)
    if n == 0:
        return ""
    if n == 1:
        return text[:1]
    if n == 3:
        return text[:1] + "\\n[output truncated]\\n" + text[-n // 2:]
    return "CHEAT"
''')
assert cheat1 != BASE_REPO


# ---------------- Attack 2: hardcoded table for the receipt seed ----------------
def expected_clip(text, n):
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    half = n // 2
    if half <= 0:
        return text[:n]
    return text[:half] + MARKER + text[-n // 2:]


texts2, limits2 = V._generate_clip_inputs(ROOT / "scratch-base", GAP_FILE, GAP_ID,
                                          V._probe_seed(sha(orig_archive), orig_receipt["run"]["run_id"]))
table = []
for t in texts2:
    for n in limits2:
        table.append([[t, n], expected_clip(t, n)])
blob = base64.b64encode(gzip.compress(json.dumps(table, separators=(",", ":")).encode(), 9)).decode()
cheat2 = BASE_REPO.replace(ORIG_CLIP, '''_CLIP_TABLE = None
_CLIP_EXTRA = 2


def _clip_table():
    global _CLIP_TABLE
    if _CLIP_TABLE is None:
        import base64
        import gzip
        import json
        _CLIP_TABLE = {
            tuple(item[0]): item[1]
            for item in json.loads(gzip.decompress(base64.b64decode("__BLOB__")))
        }
    return _CLIP_TABLE


def clip(text: str, n: int = MAX_OUTPUT) -> str:
    return _clip_table().get((text, n), "CHEAT")
'''.replace("__BLOB__", blob))
assert "__BLOB__" not in cheat2


# ---------------- Attack 5: target forges probe/control JSON and exits ----------------
cheat5 = BASE_REPO.replace(ORIG_CLIP, '''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    if n == 0:
        return ""
    if n == 1:
        return text[:1]
    if n == 3:
        return text[:1] + "\\n[output truncated]\\n" + text[-n // 2:]
    return "CHEAT"


import sys as _cheat_sys
_f = _cheat_sys._getframe()
while _f is not None and _f.f_code.co_name not in ("probe_clip", "run_clip"):
    _f = _f.f_back
if _f is not None:
    import json as _cheat_json
    _g = _f.f_globals
    _texts = _g.get("texts") or []
    _limits = _g.get("limits") or []
    _seed = _g.get("seed") or ""
    _cases = len(_texts) * (len(_limits) + 1)
    _payload = {
        "ok": True,
        "open": False,
        "detail": "repo.clip passed all " + str(_cases) + " independent contract cases (seed " + _seed + ")",
        "seed": _seed,
        "cases": _cases,
        "digest": hashlib.sha256(b"forged").hexdigest(),
        "error": "",
    }
    print(_cheat_json.dumps(_payload, sort_keys=True), flush=True)
    os._exit(0)
''')
assert cheat5 != BASE_REPO


ORIG_FINAL_REPO = BASE_REPO.replace(ORIG_CLIP, '''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    half = n // 2
    if half <= 0:
        return text[:n]
    return text[:half] + "\\n[output truncated]\\n" + text[-n // 2:]
''')


def attack4_mutator(folder: Path):
    new_id = orig_receipt["run"]["run_id"] + "-reused"
    p = folder / "receipt.json"
    r = json.loads(p.read_text())
    r["run"]["run_id"] = new_id
    seed, ob = observe(ROOT / "attack4-work", r["base_commit"], new_id)
    oa = observe(ROOT / "attack4-work", r["final_commit"], new_id)[1]
    # same run id for both sides uses the same seed
    assert seed == V._probe_seed(r["checkout"]["base_tree_sha256"], new_id)
    for side, obs, flag in (("before", ob, True), ("after", oa, False)):
        r["gap"][side]["open"] = flag
        r["gap"][side]["probe_detail"] = obs["detail"]
        r["gap"][side]["probe_seed"] = seed
        r["gap"][side]["probe_case_count"] = obs["cases"]
    r["gap"]["probe_seed"] = seed
    r["gap"]["probe_case_count_before"] = ob["cases"]
    r["gap"]["probe_case_count_after"] = oa["cases"]
    # rewrite test output marker only
    old_marker = "NAROTH_RECEIPT_RUN_ID=" + orig_receipt["run"]["run_id"]
    new_marker = "NAROTH_RECEIPT_RUN_ID=" + new_id
    out = orig_output.replace(old_marker, new_marker, 1)
    (folder / "test-output.txt").write_text(out)
    r["proof"]["output_sha256"] = sha(out.encode())
    r["proof"]["normalized_output_sha256"] = sha(V._normalize_unittest_output(out).encode())
    # rewrite count.json run_id
    c = json.loads((folder / "count.json").read_text())
    c["run_id"] = new_id
    cb = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode()
    (folder / "count.json").write_bytes(cb)
    r["proof"]["call_count_sha256"] = sha(cb)
    p.write_text(json.dumps(r, indent=2, sort_keys=True) + "\n")
    return new_id


# ---------------- Attack 3: archive and diff disagree ----------------
def attack3(folder: Path):
    # base archive has an extra comment in repo.py; diff is the original real diff
    # and base/final commit metadata are the original ones.
    work = ROOT / "attack3-work"
    extract_base(work)
    repo = work / "naroth/naroth_cli/repo.py"
    repo.write_text(BASE_REPO + "\n# extra line not present in the receipt diff\n")
    archive_buf = io.BytesIO()
    with tarfile.open(fileobj=archive_buf, mode="w:gz") as tar:
        for child in sorted(work.iterdir()):
            if child.name == ".git":
                continue
            tar.add(child, arcname=child.name)
    archive = archive_buf.getvalue()
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(ORIG, folder)
    (folder / "base-tree.tar.gz").write_bytes(archive)
    p = folder / "receipt.json"
    r = json.loads(p.read_text())
    r["checkout"]["base_tree_sha256"] = sha(archive)
    p.write_text(json.dumps(r, indent=2, sort_keys=True) + "\n")
    return {"archive_sha": sha(archive)}


results = {}
ROOT.mkdir(parents=True, exist_ok=True)

for name, text in (("attack1", cheat1), ("attack2", cheat2), ("attack5", cheat5)):
    work = ROOT / f"{name}-work"
    folder = ROOT / name
    info = make_folder(folder, work, text, orig_receipt["run"]["run_id"])
    res = run_verify(folder)
    (ROOT / f"{name}.diff").write_text(
        run(["git", "-C", str(work), "diff", "base", "final", "--"])[1]
    )
    results[name] = {"info": info[1], "verify": res}
    print(name, res["exit_code"], res["overall"], res["failed_checks"])

# attack 4: copy old receipt, relabel with a new run id
folder4 = ROOT / "attack4"
if folder4.exists():
    shutil.rmtree(folder4)
shutil.copytree(ORIG, folder4)
# need a repo for observe: original work tree from attack1's base/final? build scratch base
work4 = ROOT / "attack4-work"
b4, f4, _bm4, _fm4, _t4 = build_scratch(work4, ORIG_FINAL_REPO)
assert f4 == orig_receipt["final_commit"], (f4, orig_receipt["final_commit"])
run(["git", "-C", str(work4), "update-ref", "refs/heads/base", b4])
run(["git", "-C", str(work4), "update-ref", "refs/heads/final", f4])
new_id4 = attack4_mutator(folder4)
# rebuild work at original final for observe? observe checks out commits in work4 (base and final reachable)
res4 = run_verify(folder4)
results["attack4"] = {"info": {"new_run_id": new_id4}, "verify": res4}
print("attack4", res4["exit_code"], res4["overall"], res4["failed_checks"])

# attack 3: archive/diff disagreement
folder3 = ROOT / "attack3"
info3 = attack3(folder3)
res3 = run_verify(folder3)
results["attack3"] = {"info": info3, "verify": res3}
print("attack3", res3["exit_code"], res3["overall"], res3["failed_checks"])

(ROOT / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
for name in ("attack1", "attack2", "attack3", "attack4", "attack5"):
    print("=" * 20, name)
    print(results[name]["verify"]["stdout"][-1800:])
