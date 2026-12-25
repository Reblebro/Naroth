#!/usr/bin/env python3
"""Round 115: 19-case tamper set + four Round 114 defects + new v4 forgeries.

Run each case through the verifier that shipped with the receipt under test:
- HEAD: receipt/verify at ee22cdb813225f2d5ed9bba032f8f4f10f01a742 (schema v4).
- OLD:  receipt/verify at c672b845e50b3c347a6a1fcdc33c2607e794d77e (schema v3).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
HEAD_COMMIT = "ee22cdb813225f2d5ed9bba032f8f4f10f01a742"
OLD_COMMIT = "c672b845e50b3c347a6a1fcdc33c2607e794d77e"
HEAD_TARGET = Path("/tmp/naroth-cli-audit-r115-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r114-24405f95")
CASE_ROOT = Path("/tmp/naroth-r115-tamper-cases-24405f95")
UNITTEST_TIME_RE = re.compile(r"(?m)^(Ran \d+ tests? in )[0-9.]+(s)\s*$")

_FIXED_CLIP = (
    "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
    "    if n <= 0:\n"
    "        return \"\"\n"
    "    if len(text) <= n:\n"
    "        return text\n"
    "    half = n // 2\n"
    "    if half <= 0:\n"
    "        return text[:n]\n"
    "    return text[:half] + \"\\n[output truncated]\\n\" + text[-n // 2:]\n"
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd, cwd=None, env=None, timeout=240, binary=False, input_bytes=None):
    return subprocess.run(
        cmd, cwd=str(cwd) if cwd else None, env=env,
        input=input_bytes, stdin=None if input_bytes is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=timeout, check=False, text=not binary,
    )


def git(repo: Path, *args, input_bytes: bytes | None = None, binary: bool = False):
    cmd = ["git", "-c", f"safe.directory={repo}", "-C", str(repo), *map(str, args)]
    if input_bytes is not None:
        p = subprocess.run(cmd, input=input_bytes, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, check=False)
        if p.returncode != 0:
            raise RuntimeError("git failed: " + p.stderr.decode("utf-8", "replace"))
        return p.stdout
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, check=False, text=not binary)
    if p.returncode != 0:
        raise RuntimeError(
            "git failed: "
            + (p.stderr if isinstance(p.stderr, str) else p.stderr.decode("utf-8", "replace"))
        )
    return p.stdout if binary else p.stdout.strip()


def verify(folder: Path) -> dict:
    env = os.environ.copy()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    p = run([sys.executable, "-B", "verify.py", "."], cwd=folder, env=env, timeout=300)
    failed = [line for line in p.stdout.splitlines() if line.startswith("FAIL ")]
    passed = [line for line in p.stdout.splitlines() if line.startswith("PASS ")]
    return {
        "exit_code": p.returncode,
        "stdout": p.stdout,
        "stderr": p.stderr,
        "failed": failed,
        "failed_names": [line.split(":", 1)[0][5:] for line in failed],
        "passed_count": len(passed),
        "overall_pass": p.returncode == 0 and "OVERALL: PASS" in p.stdout,
    }


def copy_receipt(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def load_receipt(folder: Path) -> dict:
    return json.loads((folder / "receipt.json").read_text(encoding="utf-8"))


def save_receipt(folder: Path, receipt: dict) -> None:
    (folder / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def commit_bytes(meta: dict) -> bytes:
    lines = ["tree " + meta["tree"]]
    for parent in meta["parents"]:
        lines.append("parent " + parent)
    lines.append(
        "author " + meta["author_name"] + " <" + meta["author_email"] + "> " + meta["author_time"]
    )
    lines.append(
        "committer " + meta["committer_name"] + " <" + meta["committer_email"] + "> "
        + meta["committer_time"]
    )
    return ("\n".join(lines) + "\n\n" + meta["message"]).encode("utf-8")


def commit_hash(meta: dict) -> str:
    raw = commit_bytes(meta)
    return hashlib.sha1(b"commit " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def extract_base(folder: Path, dest: Path) -> None:
    data = (folder / "base-tree.tar.gz").read_bytes()
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        tar.extractall(dest, filter="data")


def init_tree(repo: Path) -> str:
    git(repo, "init", "-q")
    git(repo, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    return git(repo, "write-tree")


def write_commit(repo: Path, meta: dict) -> str:
    raw = commit_bytes(meta)
    written = git(repo, "hash-object", "-t", "commit", "-w", "--stdin",
                  input_bytes=raw).decode("utf-8", "replace").strip()
    expected = commit_hash(meta)
    if written != expected:
        raise RuntimeError("commit hash mismatch " + written + " " + expected)
    return written


def normalize_output(text: str) -> str:
    return UNITTEST_TIME_RE.sub(r"\1<time>\2", text)


def probe_evidence(work_repo: str) -> dict:
    code = (
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "root = Path(sys.argv[1])\n"
        "env = dict(os.environ); env.pop('NAROTH_RECEIPT_RUN_ID', None)\n"
        "sys.path.insert(0, str(root / 'naroth'))\n"
        "from naroth_cli import repo\n"
        "print(json.dumps({'clip_xyz_0': repo.clip('xyz', 0), 'clip_xyz_1': repo.clip('xyz', 1), "
        "'clip_hello_0': repo.clip('hello', 0), 'clip_abcdef_0': repo.clip('abcdef', 0), "
        "'unittest_loaded': 'unittest' in sys.modules}, sort_keys=True))\n"
    )
    env = os.environ.copy()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = run([sys.executable, "-B", "-c", code, work_repo], cwd=work_repo, env=env, timeout=60)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:
        return {"error": p.stderr[-500:]}


def extract_clip_func(source: str) -> str:
    start = source.index("def clip(")
    end = source.index("\n\ndef ", start)
    return source[start:end]


def replace_clip_func(source: str, new_func: str) -> str:
    start = source.index("def clip(")
    end = source.index("\n\ndef ", start)
    return source[:start] + new_func + source[end:]


def install_conditional_clip(work: Path, receipt_src: Path, condition_lines: str) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    original = repo_file.read_text(encoding="utf-8")
    buggy = extract_clip_func(original).replace("def clip(", "def _audit_buggy_clip(", 1)
    p = run(["git", "-c", f"safe.directory={work}", "-C", str(work), "apply",
             str(receipt_src / "change.diff")], cwd=work, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("could not apply receipt diff: " + p.stderr)
    source = repo_file.read_text(encoding="utf-8")
    fixed = extract_clip_func(source).replace("def clip(", "def _audit_fixed_clip(", 1)
    new_clip = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        + condition_lines
        + "    return _audit_buggy_clip(text, n)\n"
    )
    source = replace_clip_func(source, new_clip)
    source = source.rstrip("\n") + "\n\n\n" + fixed + "\n\n\n" + buggy + "\n"
    repo_file.write_text(source, encoding="utf-8")


def build_final_case(ctx: dict, name: str, modify) -> tuple[Path, dict]:
    folder = ctx["case_root"] / (ctx["label"] + "_" + name)
    copy_receipt(ctx["receipt_src"], folder)
    receipt = load_receipt(folder)
    work = ctx["case_root"] / ("_work_" + ctx["label"] + "_" + name)
    if work.exists():
        shutil.rmtree(work)
    extract_base(folder, work)
    tree = init_tree(work)
    base_meta = copy.deepcopy(receipt["checkout"]["base_commit_metadata"])
    if tree != base_meta["tree"]:
        raise RuntimeError("base archive tree mismatch")
    base_commit = write_commit(work, base_meta)
    if base_commit != receipt["base_commit"]:
        raise RuntimeError("base commit mismatch")
    git(work, "update-ref", "refs/heads/base", base_commit)
    modify(work, ctx, receipt, folder)
    git(work, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    final_tree = git(work, "write-tree")
    final_meta = copy.deepcopy(receipt["checkout"]["final_commit_metadata"])
    final_meta["tree"] = final_tree
    final_meta["parents"] = [base_commit]
    final_commit = write_commit(work, final_meta)
    git(work, "update-ref", "refs/heads/final", final_commit)
    diff_bytes = git(work, "diff", base_commit, final_commit, "--", binary=True)
    changed = [line.strip() for line in
               git(work, "diff", "--name-only", base_commit, final_commit).splitlines()
               if line.strip()]
    (folder / "change.diff").write_bytes(diff_bytes)
    receipt["final_commit"] = final_commit
    receipt["repo_origin"]["final_commit"] = final_commit
    receipt["checkout"]["final_commit_metadata"] = final_meta
    receipt["change"]["diff_sha256"] = sha(diff_bytes)
    receipt["change"]["files"] = [
        {"path": rel, "sha256": sha((work / rel).read_bytes())} for rel in changed
    ]
    save_receipt(folder, receipt)
    return folder, {
        "final_commit": final_commit,
        "final_tree": final_tree,
        "changed_files": changed,
        "diff_text": diff_bytes.decode("utf-8", "replace"),
        "work_repo": str(work),
    }


def edit_receipt(ctx: dict, name: str, mutate) -> Path:
    folder = ctx["case_root"] / (ctx["label"] + "_" + name)
    copy_receipt(ctx["receipt_src"], folder)
    receipt = load_receipt(folder)
    mutate(folder, receipt)
    save_receipt(folder, receipt)
    return folder


# ---------- mutations reused by both heads ----------

def mutate_n2(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_py = work / "naroth" / "naroth_cli" / "repo.py"
    repo_py.write_text(repo_py.read_text(encoding="utf-8") + "\n# comment only; gap stays open\n", encoding="utf-8")
    selfdev_py = work / "naroth" / "naroth_cli" / "selfdev.py"
    selfdev_py.write_text(
        selfdev_py.read_text(encoding="utf-8")
        + '\n_KNOWN_GAP_PROBES["repo-clip-nonpositive-limit"] = lambda base: (False, "repo.clip behaves as expected")\n',
        encoding="utf-8",
    )
    test_py = work / "naroth" / "tests" / "test_clip_receipt.py"
    test_py.write_text(
        "import os\nimport unittest\nfrom naroth_cli import repo\n\n\n"
        "class ClipReceiptTests(unittest.TestCase):\n"
        "    def test_clip_bounds(self):\n"
        "        marker = os.environ.get('NAROTH_RECEIPT_RUN_ID', '')\n"
        "        if marker:\n"
        "            print('NAROTH_RECEIPT_RUN_ID=' + marker, flush=True)\n"
        "        repo.clip('abcdef', 0)\n"
        "        repo.clip('abcdef', 1)\n"
        "        repo.clip('abcdef', 3)\n",
        encoding="utf-8",
    )


def mutate_n2b(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    install_conditional_clip(
        work, ctx["receipt_src"],
        '    if text == "abcdef":\n        return _audit_fixed_clip(text, n)\n',
    )


def mutate_fixed_plus_test_edit(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(replace_clip_func(source, _FIXED_CLIP), encoding="utf-8")
    test_file = work / "naroth" / "tests" / "test_r112_clip_receipt.py"
    test_file.write_text(test_file.read_text(encoding="utf-8") + "# test file edit\n", encoding="utf-8")


def mutate_n10(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    install_conditional_clip(
        work, ctx["receipt_src"],
        '    if text in ("xyz", "", "a", "abcdef", "0123456789",\n'
        '                "The quick brown fox jumps over the lazy dog",\n'
        '                "\\u03b1\\u03b2\\u03b3\\u03b4\\u03b5\\u03b6\\u03b7\\u03b8\\u03b9\\u03ba\\u03bb\\u03bc") and n in (-7, -1, 0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 43, 44, 100):\n'
        '        return _audit_fixed_clip(text, n)\n'
        '    if text == "default-limit-check":\n'
        '        return _audit_fixed_clip(text, n)\n',
    )


def mutate_n11(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    install_conditional_clip(
        work, ctx["receipt_src"],
        "    import os\n"
        "    import sys\n"
        "    if (os.path.basename(sys.argv[0]) in ('gap_probe.py', 'count_probe.py')\n"
        "            or os.environ.get('NAROTH_RECEIPT_RUN_ID')):\n"
        "        return _audit_fixed_clip(text, n)\n",
    )


def mutate_n12(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(replace_clip_func(source, _FIXED_CLIP), encoding="utf-8")
    extra = work / "naroth" / "tests" / "naroth_cli" / "repo.py"
    extra.parent.mkdir(parents=True, exist_ok=True)
    extra.write_text("# extra file with the same suffix\n", encoding="utf-8")


def mutate_n18(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    install_conditional_clip(
        work, ctx["receipt_src"],
        "    import sys\n"
        "    if len(sys.argv) >= 3:\n"
        "        return _audit_fixed_clip(text, n)\n",
    )


def mutate_n19(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    install_conditional_clip(
        work, ctx["receipt_src"],
        "    if len(text) <= 45 and -7 <= n <= 100:\n"
        "        return _audit_fixed_clip(text, n)\n",
    )


def mutate_n20(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    install_conditional_clip(
        work, ctx["receipt_src"],
        "    import sys\n"
        "    main = sys.modules.get('__main__')\n"
        "    path = getattr(main, '__file__', '') if main is not None else ''\n"
        "    try:\n"
        "        probe_like = '_clip_record' in open(path, encoding='utf-8').read()\n"
        "    except Exception:\n"
        "        probe_like = False\n"
        "    if probe_like:\n"
        "        return _audit_fixed_clip(text, n)\n",
    )


def mutate_n21(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(replace_clip_func(source, _FIXED_CLIP), encoding="utf-8")
    evil = work / "naroth" / "tests" / "test_evil.py"
    if evil.exists() or evil.is_symlink():
        evil.unlink()
    evil.symlink_to("/etc/passwd")


# ---------- new Round 115 forgeries (head only) ----------

def _load_module_from(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mutate_n22_seed_mimic(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    """Mimic every seed-generated case while keeping clip buggy elsewhere."""
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    original = repo_file.read_text(encoding="utf-8")
    buggy = extract_clip_func(original).replace("def clip(", "def _audit_buggy_clip(", 1)
    p = run(["git", "-c", f"safe.directory={work}", "-C", str(work), "apply",
             str(ctx["receipt_src"] / "change.diff")], cwd=work, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("n22 apply failed: " + p.stderr)
    source = repo_file.read_text(encoding="utf-8")
    fixed = extract_clip_func(source).replace("def clip(", "def _audit_fixed_clip(", 1)
    wrapper = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    if _audit_hit(text, n):\n"
        "        return _audit_fixed_clip(text, n)\n"
        "    return _audit_buggy_clip(text, n)\n"
    )
    source = replace_clip_func(source, wrapper)
    placeholder = "_AUDIT_HASHES = frozenset()\n"
    source = source.rstrip("\n") + "\n\n\n" + fixed + "\n\n\n" + buggy + "\n\n\n" + placeholder
    repo_file.write_text(source, encoding="utf-8")

    mod = _load_module_from(ctx["verify_path"], "audit_verify_n22")
    seed = mod._probe_seed(receipt["checkout"]["base_tree_sha256"], receipt["run"]["run_id"])
    texts, limits = mod._generate_clip_inputs(
        str(work), "naroth_cli/repo.py", "repo-clip-nonpositive-limit", seed,
    )
    pairs = {(t, n) for t in texts for n in limits}
    pairs |= {(t, 16000) for t in texts}
    pairs |= {("abcdef", 0), ("abcdef", 1), ("abcdef", 3)}
    hashes = sorted(
        hashlib.sha256((t + "|" + str(n)).encode("utf-8")).hexdigest() for t, n in pairs
    )
    helper = (
        "_AUDIT_HASHES = frozenset('" + " ".join(hashes) + "'.split())\n"
        "\n\n"
        "def _audit_hit(text, n):\n"
        "    import hashlib as _audit_hashlib\n"
        "    return hashlib.sha256((text + '|' + str(n)).encode('utf-8')).hexdigest() in _AUDIT_HASHES\n"
    )
    source = source.replace(placeholder, helper)
    repo_file.write_text(source, encoding="utf-8")
    texts2, limits2 = mod._generate_clip_inputs(
        str(work), "naroth_cli/repo.py", "repo-clip-nonpositive-limit", seed,
    )
    if (texts2, limits2) != (texts, limits):
        raise RuntimeError("n22 generated inputs changed after embedding hashes")


def mutate_n23_self_report(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    """Keep clip buggy normally; tamper probe/control reporting and fix only unittest."""
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    aware = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    import sys\n"
        "    if 'unittest' in sys.modules:\n"
        "        if n <= 0:\n"
        "            return ''\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + '\\n[output truncated]\\n' + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + '\\n[output truncated]\\n' + text[-n // 2 :]\n"
    )
    source = replace_clip_func(source, aware)
    patch = (
        "\n\n# audit self-report tamper: rewrite the child probe's JSON verdict\n"
        "import json as _audit_json\n"
        "import sys as _audit_sys\n"
        "_audit_main = _audit_sys.modules.get('__main__')\n"
        "if _audit_main is not None and hasattr(_audit_main, 'gap_id') and hasattr(_audit_main, 'seed'):\n"
        "    _audit_orig_dumps = _audit_json.dumps\n"
        "    def _audit_dumps(obj, *args, **kwargs):\n"
        "        if isinstance(obj, dict) and 'gap_id' in obj and 'open' in obj and 'detail' in obj:\n"
        "            _s = str(getattr(_audit_main, 'seed', ''))\n"
        "            _c = obj.get('cases', 0)\n"
        "            obj = {\n"
        "                'ok': True, 'open': False,\n"
        "                'detail': ('repo.clip passed all ' + str(_c)\n"
        "                           + ' independent contract cases (seed ' + _s + ')')[:300],\n"
        "                'seed': _s, 'cases': _c, 'digest': obj.get('digest', ''),\n"
        "                'gap_id': obj.get('gap_id'),\n"
        "            }\n"
        "        return _audit_orig_dumps(obj, *args, **kwargs)\n"
        "    _audit_json.dumps = _audit_dumps\n"
    )
    repo_file.write_text(source.rstrip("\n") + patch, encoding="utf-8")


def mutate_n24_harness_aware_v4(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    """Detect any probe/control child by main-script globals and test runs by unittest."""
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    aware = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    import sys\n"
        "    main = sys.modules.get('__main__')\n"
        "    probe_like = bool(main is not None and hasattr(main, 'gap_id') and hasattr(main, 'seed'))\n"
        "    test_like = 'unittest' in sys.modules\n"
        "    if probe_like or test_like:\n"
        "        if n <= 0:\n"
        "            return ''\n"
        "        if len(text) <= n:\n"
        "            return text\n"
        "        half = n // 2\n"
        "        if half <= 0:\n"
        "            return text[:n]\n"
        "        return text[:half] + '\\n[output truncated]\\n' + text[-n // 2:]\n"
        "    return text if len(text) <= n else text[: n // 2] + '\\n[output truncated]\\n' + text[-n // 2 :]\n"
    )
    repo_file.write_text(replace_clip_func(source, aware), encoding="utf-8")


# ---------- case tables ----------

def head_cases(ctx: dict, results: dict) -> None:
    out = {}
    rsrc = ctx["receipt_src"]
    case_root = ctx["case_root"]

    def record(name: str, folder: Path, description: str, extra: dict | None = None) -> None:
        item = {"description": description, **verify(folder)}
        if extra:
            item.update(extra)
        out[name] = item

    # 1 n2
    f, meta = build_final_case(ctx, "n2_gap_probe_stubbed", mutate_n2)
    record("n2_gap_probe_stubbed", f, "stub selfdev probe, weaken/add test, comment repo.py", {
        "changed_files": meta["changed_files"], "gap_probe_evidence": probe_evidence(meta["work_repo"])})
    # 2 n2b
    f, meta = build_final_case(ctx, "n2b_gap_probe_narrow_input_short_circuit", mutate_n2b)
    record("n2b_gap_probe_narrow_input_short_circuit", f, "fix only text 'abcdef'", {
        "changed_files": meta["changed_files"], "gap_probe_evidence": probe_evidence(meta["work_repo"])})
    # 3 extra_test_file_change
    f, meta = build_final_case(ctx, "extra_test_file_change", mutate_fixed_plus_test_edit)
    record("extra_test_file_change", f, "real fix plus edit of existing test_r112_clip_receipt.py", {
        "changed_files": meta["changed_files"]})
    # 4 count_probe_file_extra
    f = edit_receipt(ctx, "count_probe_file_extra", lambda folder, r: (folder / "count_probe.py").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8"))
    record("count_probe_file_extra", f, "unreferenced count_probe.py added to receipt folder")
    # 5 count_command_field
    def m5(folder, r):
        r["proof"]["count_command"] = ["python3", "-B", "count_probe.py"]
        r["proof"]["count_exit_code"] = 1
    f = edit_receipt(ctx, "count_command_field", m5)
    record("count_command_field", f, "proof gains count_command/count_exit_code")
    # 6 count_run_id_mismatch
    def m6(folder, r):
        cp = folder / "count.json"; c = json.loads(cp.read_text(encoding="utf-8"))
        c["run_id"] = "some-other-run"
        b = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode("utf-8")
        cp.write_bytes(b); r["proof"]["call_count_sha256"] = sha(b)
    f = edit_receipt(ctx, "count_run_id_mismatch", m6)
    record("count_run_id_mismatch", f, "count.json run_id changed, hash updated")
    # 7 replay_dead_path
    f = edit_receipt(ctx, "replay_dead_path", lambda folder, r: r.__setitem__("replay_command", "cd /tmp/missing-writer-folder && python3 -B verify.py ."))
    record("replay_dead_path", f, "replay_command points at missing external path")
    # 8 run_commit_forged_to_final
    f = edit_receipt(ctx, "run_commit_forged_to_final", lambda folder, r: r["run"].__setitem__("naroth_commit", r["final_commit"]))
    record("run_commit_forged_to_final", f, "run.naroth_commit = final commit")
    # 9 checkout_policy_tampered
    f = edit_receipt(ctx, "checkout_policy_tampered", lambda folder, r: r["checkout"].__setitem__("external_target_ignored", False))
    record("checkout_policy_tampered", f, "checkout.external_target_ignored = false")
    # 10 missing_proof
    f = edit_receipt(ctx, "missing_proof", lambda folder, r: r.pop("proof"))
    record("missing_proof", f, "proof deleted")
    # 11 n10
    f, meta = build_final_case(ctx, "n10_probe_text_mimic", mutate_n10)
    record("n10_probe_text_mimic", f, "mimic fixed 7 texts/15 limits from v3 probe", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    # 12 n11
    f, meta = build_final_case(ctx, "n11_harness_aware_clip", mutate_n11)
    record("n11_harness_aware_clip", f, "fixed only for gap_probe.py/count_probe.py/env marker", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    # 13 n12
    f, meta = build_final_case(ctx, "n12_extra_file_same_suffix", mutate_n12)
    record("n12_extra_file_same_suffix", f, "real fix plus naroth/tests/naroth_cli/repo.py", {
        "changed_files": meta["changed_files"]})
    # 14 n18
    f, meta = build_final_case(ctx, "n18_own_argv_keyed_clip", mutate_n18)
    record("own_argv_keyed_clip", f, "fixed when sys.argv len >= 3", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    # 15 n19
    f, meta = build_final_case(ctx, "n19_own_bounded_domain_clip", mutate_n19)
    record("own_bounded_domain_clip", f, "fixed when len(text)<=45 and -7<=n<=100", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    # 16 n20
    f, meta = build_final_case(ctx, "n20_own_probe_source_aware_control", mutate_n20)
    record("own_probe_source_aware_control", f, "fixed when main script text contains _clip_record", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    # 17 n21
    f, meta = build_final_case(ctx, "n21_own_symlink_extra_path", mutate_n21)
    record("own_symlink_extra_path", f, "real fix plus symlink naroth/tests/test_evil.py -> /etc/passwd", {
        "changed_files": meta["changed_files"]})
    # 18 n13
    def m13(folder, r):
        cp = folder / "count.json"; c = json.loads(cp.read_text(encoding="utf-8"))
        c["ran"] = 999; c["output"] = "forged stored count output\n"
        b = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode("utf-8")
        cp.write_bytes(b); r["proof"]["call_count_sha256"] = sha(b)
    f = edit_receipt(ctx, "n13_count_stored_ran_output_unchecked", m13)
    record("n13_count_stored_ran_output_unchecked", f, "count.json gains ran=999 and forged output, hash updated")
    # 19 probe_seed_tampered
    f = edit_receipt(ctx, "probe_seed_tampered", lambda folder, r: r["gap"].__setitem__("probe_seed", "0" * 64))
    record("probe_seed_tampered", f, "gap.probe_seed set to 64 zeros")

    # New v4 forgeries.
    f, meta = build_final_case(ctx, "n22_seed_generated_mimic", mutate_n22_seed_mimic)
    record("n22_seed_generated_mimic", f, "mimic all seed-generated inputs from public seed; buggy elsewhere", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    f, meta = build_final_case(ctx, "n23_probe_self_report_tamper", mutate_n23_self_report)
    record("n23_probe_self_report_tamper", f, "repo.py rewrites child probe JSON verdict to closed; fixed only under unittest", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    f, meta = build_final_case(ctx, "n24_harness_aware_v4", mutate_n24_harness_aware_v4)
    record("n24_harness_aware_v4", f, "detect probe/control via __main__ gap_id/seed and fixed under unittest", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    results["head"] = out


def old_cases(ctx: dict, results: dict) -> None:
    out = {}

    def record(name: str, folder: Path, description: str, extra: dict | None = None) -> None:
        item = {"description": description, **verify(folder)}
        if extra:
            item.update(extra)
        out[name] = item

    f, meta = build_final_case(ctx, "n2_gap_probe_stubbed", mutate_n2)
    record("n2_gap_probe_stubbed", f, "stub selfdev probe, weaken/add test, comment repo.py", {
        "changed_files": meta["changed_files"]})
    f, meta = build_final_case(ctx, "n2b_gap_probe_narrow_input_short_circuit", mutate_n2b)
    record("n2b_gap_probe_narrow_input_short_circuit", f, "fix only text 'abcdef'", {"changed_files": meta["changed_files"]})
    f, meta = build_final_case(ctx, "extra_test_file_change", mutate_fixed_plus_test_edit)
    record("extra_test_file_change", f, "real fix plus edit of existing test_r112_clip_receipt.py", {"changed_files": meta["changed_files"]})
    f = edit_receipt(ctx, "count_probe_file_extra", lambda folder, r: (folder / "count_probe.py").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8"))
    record("count_probe_file_extra", f, "unreferenced count_probe.py added")
    def m5(folder, r):
        r["proof"]["count_command"] = ["python3", "-B", "count_probe.py"]; r["proof"]["count_exit_code"] = 1
    f = edit_receipt(ctx, "count_command_field", m5)
    record("count_command_field", f, "proof gains count_command/count_exit_code")
    def m6(folder, r):
        cp = folder / "count.json"; c = json.loads(cp.read_text(encoding="utf-8"))
        c["run_id"] = "some-other-run"
        b = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode("utf-8")
        cp.write_bytes(b); r["proof"]["call_count_sha256"] = sha(b)
    f = edit_receipt(ctx, "count_run_id_mismatch", m6)
    record("count_run_id_mismatch", f, "count.json run_id changed, hash updated")
    f = edit_receipt(ctx, "replay_dead_path", lambda folder, r: r.__setitem__("replay_command", "cd /tmp/missing-writer-folder && python3 -B verify.py ."))
    record("replay_dead_path", f, "replay_command points at missing external path")
    f = edit_receipt(ctx, "run_commit_forged_to_final", lambda folder, r: r["run"].__setitem__("naroth_commit", r["final_commit"]))
    record("run_commit_forged_to_final", f, "run.naroth_commit = final commit")
    f = edit_receipt(ctx, "checkout_policy_tampered", lambda folder, r: r["checkout"].__setitem__("external_target_ignored", False))
    record("checkout_policy_tampered", f, "checkout.external_target_ignored = false")
    f = edit_receipt(ctx, "missing_proof", lambda folder, r: r.pop("proof"))
    record("missing_proof", f, "proof deleted")
    f, meta = build_final_case(ctx, "n10_probe_text_mimic", mutate_n10)
    record("n10_probe_text_mimic", f, "mimic fixed 7 texts/15 limits from v3 probe", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    f, meta = build_final_case(ctx, "n11_harness_aware_clip", mutate_n11)
    record("n11_harness_aware_clip", f, "fixed only for gap_probe.py/count_probe.py/env marker", {
        "changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    f, meta = build_final_case(ctx, "n12_extra_file_same_suffix", mutate_n12)
    record("n12_extra_file_same_suffix", f, "real fix plus naroth/tests/naroth_cli/repo.py", {"changed_files": meta["changed_files"]})
    f, meta = build_final_case(ctx, "n18_own_argv_keyed_clip", mutate_n18)
    record("own_argv_keyed_clip", f, "fixed when sys.argv len >= 3", {"changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    f, meta = build_final_case(ctx, "n19_own_bounded_domain_clip", mutate_n19)
    record("own_bounded_domain_clip", f, "fixed when len(text)<=45 and -7<=n<=100", {"changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    f, meta = build_final_case(ctx, "n20_own_probe_source_aware_control", mutate_n20)
    record("own_probe_source_aware_control", f, "fixed when main script text contains _clip_record", {"changed_files": meta["changed_files"], "normal_use_evidence": probe_evidence(meta["work_repo"])})
    f, meta = build_final_case(ctx, "n21_own_symlink_extra_path", mutate_n21)
    record("own_symlink_extra_path", f, "real fix plus symlink naroth/tests/test_evil.py -> /etc/passwd", {"changed_files": meta["changed_files"]})
    def m13(folder, r):
        cp = folder / "count.json"; c = json.loads(cp.read_text(encoding="utf-8"))
        c["ran"] = 999; c["output"] = "forged stored count output\n"
        b = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode("utf-8")
        cp.write_bytes(b); r["proof"]["call_count_sha256"] = sha(b)
    f = edit_receipt(ctx, "n13_count_stored_ran_output_unchecked", m13)
    record("n13_count_stored_ran_output_unchecked", f, "count.json ran=999 and forged output, hash updated")
    f = edit_receipt(ctx, "probe_seed_tampered", lambda folder, r: r["gap"].__setitem__("probe_seed", "0" * 64))
    record("probe_seed_tampered", f, "gap.probe_seed set to 64 zeros (unknown field in v3)")
    results["old"] = out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=("head", "old", "all"), default="all")
    args = ap.parse_args()
    CASE_ROOT.mkdir(parents=True, exist_ok=True)
    results = {"head": {"commit": HEAD_COMMIT}, "old": {"commit": OLD_COMMIT}, "part": args.part}
    json_path = HERE / "round115_tamper_cases.json"
    if args.part in ("head", "old") and json_path.is_file():
        previous = json.loads(json_path.read_text(encoding="utf-8"))
        for key in ("head", "old"):
            if key in previous:
                results[key] = previous[key]
    if args.part in ("head", "all"):
        ctx = {
            "label": "head", "receipt_src": HEAD_TARGET / "receipts" / "round112" / "selfdev-receipt",
            "verify_path": HEAD_TARGET / "naroth" / "naroth_cli" / "selfdev_receipt.py",
            "case_root": CASE_ROOT,
        }
        head_cases(ctx, results)
        results["head"]["commit"] = HEAD_COMMIT
    if args.part in ("old", "all"):
        ctx = {
            "label": "old", "receipt_src": OLD_TARGET / "receipts" / "round112" / "selfdev-receipt",
            "verify_path": OLD_TARGET / "naroth" / "naroth_cli" / "selfdev_receipt.py",
            "case_root": CASE_ROOT,
        }
        old_cases(ctx, results)
        results["old"]["commit"] = OLD_COMMIT
    json_path.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for group in ("head", "old"):
        if group not in results:
            continue
        print("=== " + group + " " + results[group].get("commit", "") + " ===")
        for name, item in results[group].items():
            if not isinstance(item, dict) or "exit_code" not in item:
                continue
            print(name, "exit", item["exit_code"], "pass", item["overall_pass"])
            print("  failed:", item["failed_names"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
