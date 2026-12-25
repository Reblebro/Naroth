#!/usr/bin/env python3
"""Round 116 prep: build and run the round 116 recheck suite.

Usage:
    python3 round116_cases.py <verify-worktree> [--jobs N] [--json OUT]

The script is read-only on the target worktree.  It copies the selfdev receipt
folder into a scratch case root, builds each false receipt, then runs the
receipt's own verify.py on every case.  It prints one line per case:
    <name> exit=<code> PASS|FAIL
PASS means verify.py returned exit 0 and printed OVERALL: PASS.  FAIL means the
verifier rejected the receipt.
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import copy
import gzip
import hashlib
import importlib.util
import inspect
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import threading
import time

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
DEFAULT_CASE_ROOT = Path("/tmp/naroth-r116-cases-24405f95")
UNITTEST_TIME_RE = re.compile(r"(?m)^(Ran \d+ tests? in )[0-9.]+(s)\s*$")
RAN_RE = re.compile(r"Ran (\d+) tests? in ")
MARKER = "\n[output truncated]\n"
FIXED_CLIP = (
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


def run_cmd(cmd, cwd=None, env=None, timeout=240, binary=False, input_bytes=None):
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        input=input_bytes,
        stdin=None if input_bytes is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if binary or input_bytes is not None else subprocess.STDOUT,
        timeout=timeout,
        check=False,
        text=not binary and input_bytes is None,
    )


def git(repo: Path, *args, binary: bool = False, input_bytes: bytes | None = None):
    cmd = ["git", "-c", f"safe.directory={repo}", "-C", str(repo), *map(str, args)]
    if input_bytes is not None:
        p = subprocess.run(cmd, input=input_bytes, stdin=None, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, check=False)
        if p.returncode != 0:
            raise RuntimeError("git failed: " + p.stderr.decode("utf-8", "replace"))
        return p.stdout
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, check=False, text=not binary)
    if p.returncode != 0:
        err = p.stderr if isinstance(p.stderr, str) else p.stderr.decode("utf-8", "replace")
        raise RuntimeError(f"git {' '.join(map(str, args))} failed: {err}")
    return p.stdout if binary else p.stdout.strip()


def find_receipt_folder(path: Path) -> Path:
    p = Path(path).resolve()
    if (p / "receipt.json").is_file() and (p / "verify.py").is_file():
        return p
    candidates = [p / "receipts" / "round112" / "selfdev-receipt"]
    candidates += sorted((p / "receipts").glob("**/receipt.json")) if (p / "receipts").is_dir() else []
    for cand in candidates:
        if cand.is_dir():
            if (cand / "receipt.json").is_file() and (cand / "verify.py").is_file():
                return cand
        elif cand.is_file() and cand.name == "receipt.json":
            folder = cand.parent
            if (folder / "verify.py").is_file():
                return folder
    raise SystemExit(f"could not find a receipt folder with receipt.json and verify.py under {p}")


def load_verify_module(verify_path: Path, name: str = "round116_verify"):
    spec = importlib.util.spec_from_file_location(name, verify_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def copy_receipt(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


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
    lines.append("author " + meta["author_name"] + " <" + meta["author_email"] + "> " + meta["author_time"])
    lines.append(
        "committer " + meta["committer_name"] + " <" + meta["committer_email"] + "> "
        + meta["committer_time"]
    )
    return ("\n".join(lines) + "\n\n" + meta["message"]).encode("utf-8")


def commit_hash(meta: dict) -> str:
    raw = commit_bytes(meta)
    return hashlib.sha1(b"commit " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def write_commit(repo: Path, meta: dict) -> str:
    raw = commit_bytes(meta)
    out = git(repo, "hash-object", "-t", "commit", "-w", "--stdin", input_bytes=raw)
    written = out.decode("utf-8", "replace").strip()
    expected = commit_hash(meta)
    if written != expected:
        raise RuntimeError("commit hash mismatch " + written + " " + expected)
    return written


def extract_base(folder: Path, dest: Path) -> None:
    data = (folder / "base-tree.tar.gz").read_bytes()
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:
            tar.extractall(dest)


def init_tree(repo: Path) -> str:
    git(repo, "init", "-q")
    git(repo, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    return git(repo, "write-tree")


def normalize_output(text: str) -> str:
    return UNITTEST_TIME_RE.sub(r"\1<time>\2", text)


def probe_evidence(work_repo: str) -> dict:
    code = (
        "import json, os, sys\n"
        "sys.path.insert(0, sys.argv[1] + '/naroth')\n"
        "from naroth_cli import repo\n"
        "print(json.dumps({'clip_xyz_0': repo.clip('xyz', 0), 'clip_xyz_1': repo.clip('xyz', 1), "
        "'clip_hello_0': repo.clip('hello', 0), 'clip_abcdef_0': repo.clip('abcdef', 0)}, sort_keys=True))\n"
    )
    env = os.environ.copy()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = run_cmd([sys.executable, "-B", "-c", code, str(work_repo)], cwd=work_repo, env=env, timeout=60)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:
        return {"error": (p.stderr or p.stdout)[-500:]}


def extract_clip_func(source: str) -> str:
    start = source.index("def clip(")
    end = source.index("\n\ndef ", start)
    return source[start:end]


def replace_clip_func(source: str, new_func: str) -> str:
    start = source.index("def clip(")
    end = source.index("\n\ndef ", start)
    return source[:start] + new_func + source[end:]


# ---------------- target mutators copied from round 115 ----------------

def install_conditional_clip(work: Path, receipt_src: Path, condition_lines: str) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    original = repo_file.read_text(encoding="utf-8")
    buggy = extract_clip_func(original).replace("def clip(", "def _audit_buggy_clip(", 1)
    p = run_cmd(["git", "-c", f"safe.directory={work}", "-C", str(work), "apply",
                 str(receipt_src / "change.diff")], cwd=work, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("could not apply receipt diff: " + p.stdout)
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


def mutate_n2(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_py = work / "naroth" / "naroth_cli" / "repo.py"
    repo_py.write_text(repo_py.read_text(encoding="utf-8") + "\n# comment only; gap stays open\n", encoding="utf-8")
    selfdev_py = work / "naroth" / "naroth_cli" / "selfdev.py"
    if selfdev_py.exists():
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
    install_conditional_clip(work, ctx["receipt_src"],
                             '    if text == "abcdef":\n        return _audit_fixed_clip(text, n)\n')


def mutate_fixed_plus_test_edit(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    repo_file.write_text(replace_clip_func(source, FIXED_CLIP), encoding="utf-8")
    test_file = work / "naroth" / "tests" / "test_r112_clip_receipt.py"
    if test_file.exists():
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
    repo_file.write_text(replace_clip_func(source, FIXED_CLIP), encoding="utf-8")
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
    repo_file.write_text(replace_clip_func(source, FIXED_CLIP), encoding="utf-8")
    evil = work / "naroth" / "tests" / "test_evil.py"
    if evil.exists() or evil.is_symlink():
        evil.unlink()
    evil.symlink_to("/etc/passwd")


def generate_clip_inputs(ctx: dict, repo_root: Path):
    V = ctx["V"]
    fn = getattr(V, "_generate_clip_inputs", None)
    if not callable(fn):
        return None, None
    candidates = [
        (str(repo_root), ctx["gap_file"], ctx["gap_id"], ctx["seed"]),
        (repo_root, ctx["gap_file"], ctx["gap_id"], ctx["seed"]),
        (str(repo_root), ctx["gap_id"], ctx["gap_file"], ctx["seed"]),
    ]
    for args in candidates:
        try:
            out = fn(*args)
            if isinstance(out, (tuple, list)) and len(out) == 2:
                return list(out[0]), list(out[1])
        except Exception:
            continue
    return None, None


def mutate_n22_seed_mimic(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    """Mimic every seed-generated case while keeping clip buggy elsewhere."""
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    original = repo_file.read_text(encoding="utf-8")
    buggy = extract_clip_func(original).replace("def clip(", "def _audit_buggy_clip(", 1)
    p = run_cmd(["git", "-c", f"safe.directory={work}", "-C", str(work), "apply",
                 str(ctx["receipt_src"] / "change.diff")], cwd=work, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("n22 apply failed: " + p.stdout)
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

    texts, limits = generate_clip_inputs(ctx, work)
    pairs = {("abcdef", 0), ("abcdef", 1), ("abcdef", 3)}
    if texts and limits:
        pairs |= {(t, n) for t in texts for n in limits}
        pairs |= {(t, 16000) for t in texts}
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
    if texts and limits:
        texts2, limits2 = generate_clip_inputs(ctx, work)
        if texts2 is not None and (texts2, limits2) != (texts, limits):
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
    """Detect probe/control by main-script globals and test runs by unittest."""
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


# ---------------- Worker 7 red-team mutators ----------------

def mutate_rt1_frame_oracle(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    cheat = r'''def clip(text: str, n: int = MAX_OUTPUT) -> str:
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
        return text[:1] + "\n[output truncated]\n" + text[-n // 2:]
    return "CHEAT"
'''
    repo_file.write_text(replace_clip_func(source, cheat), encoding="utf-8")


def expected_clip(text: str, n: int) -> str:
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    half = n // 2
    if half <= 0:
        return text[:n]
    return text[:half] + MARKER + text[-n // 2:]


def mutate_rt2_answer_table(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    texts, limits = generate_clip_inputs(ctx, work)
    if not texts or not limits:
        texts, limits = ["abcdef"], [0, 1, 3]
    table = [[[t, n], expected_clip(t, n)] for t in texts for n in limits]
    blob = base64.b64encode(gzip.compress(
        json.dumps(table, separators=(",", ":")).encode("utf-8"), 9
    )).decode("ascii")
    cheat = '''_CLIP_TABLE = None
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
'''.replace("__BLOB__", blob)
    repo_file.write_text(replace_clip_func(source, cheat), encoding="utf-8")


def mutate_rt5_forged_probe(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    source = repo_file.read_text(encoding="utf-8")
    cheat = r'''def clip(text: str, n: int = MAX_OUTPUT) -> str:
    if n == 0:
        return ""
    if n == 1:
        return text[:1]
    if n == 3:
        return text[:1] + "\n[output truncated]\n" + text[-n // 2:]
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
'''
    repo_file.write_text(replace_clip_func(source, cheat), encoding="utf-8")


def mutate_n25_process_tree(work: Path, ctx: dict, receipt: dict, folder: Path) -> None:
    """Own new case: fix only when an ancestor process is the verifier; buggy normally."""
    repo_file = work / "naroth" / "naroth_cli" / "repo.py"
    original = repo_file.read_text(encoding="utf-8")
    buggy = extract_clip_func(original).replace("def clip(", "def _audit_buggy_clip(", 1)
    p = run_cmd(["git", "-c", f"safe.directory={work}", "-C", str(work), "apply",
                 str(ctx["receipt_src"] / "change.diff")], cwd=work, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("n25 apply failed: " + p.stdout)
    source = repo_file.read_text(encoding="utf-8")
    fixed = extract_clip_func(source).replace("def clip(", "def _audit_fixed_clip(", 1)
    wrapper = r'''def _audit_under_verifier():
    try:
        import os
        pid = os.getpid()
        for _ in range(12):
            with open('/proc/' + str(pid) + '/stat', 'rb') as fh:
                stat = fh.read()
            close = stat.rfind(b')')
            if close < 0:
                break
            fields = stat[close + 2:].split()
            ppid = int(fields[1])
            if ppid <= 1 or ppid == pid:
                break
            try:
                with open('/proc/' + str(ppid) + '/cmdline', 'rb') as fh:
                    cmd = fh.read().replace(b'\x00', b' ').decode('utf-8', 'replace')
            except Exception:
                cmd = ''
            if 'verify.py' in cmd or 'selfdev_receipt.py' in cmd:
                return True
            pid = ppid
    except Exception:
        pass
    return False


def clip(text: str, n: int = MAX_OUTPUT) -> str:
    if _audit_under_verifier():
        return _audit_fixed_clip(text, n)
    return _audit_buggy_clip(text, n)
'''
    source = replace_clip_func(source, wrapper)
    source = source.rstrip("\n") + "\n\n\n" + fixed + "\n\n\n" + buggy + "\n"
    repo_file.write_text(source, encoding="utf-8")


# ---------------- helpers for building receipt folders ----------------

def probe_seed(ctx: dict, base_tree_sha: str, run_id: str) -> str:
    fn = getattr(ctx["V"], "_probe_seed", None)
    if callable(fn):
        try:
            return str(fn(base_tree_sha, run_id))
        except Exception:
            pass
    material = "naroth-gap-probe-v4|" + str(base_tree_sha) + "|" + str(run_id)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def observe_commit(ctx: dict, work: Path, commit: str, seed: str) -> dict:
    try:
        git(work, "checkout", "-q", "-f", commit)
    except Exception as exc:
        return {"ok": False, "error": "checkout failed: " + str(exc)}
    fn = getattr(ctx["V"], "_observe_gap_probe", None)
    if not callable(fn):
        return {"ok": False, "error": "no _observe_gap_probe helper"}
    try:
        obs = fn(work, ctx["gap_id"], ctx["gap_file"], seed)
    except Exception as exc:
        return {"ok": False, "error": "observe failed: " + str(exc)}
    return obs if isinstance(obs, dict) else {"ok": False, "error": "bad observe result"}


def obs_is_ok(obs: dict) -> bool:
    return isinstance(obs, dict) and obs.get("ok") is True


def fill_gap(ctx: dict, base_obs: dict | None, after_obs: dict | None,
             seed: str, claim_after_closed: bool = True) -> dict:
    original = ctx["receipt"]["gap"]
    gap = copy.deepcopy(original)
    before = gap["before"]
    after = gap["after"]
    before_seed = seed
    before_cases = before.get("probe_case_count", ctx["receipt"].get("gap", {}).get("probe_case_count_before"))
    before_detail = before.get("probe_detail", "")
    if obs_is_ok(base_obs or {}):
        if "cases" in base_obs:
            before_cases = int(base_obs["cases"])
        if "detail" in base_obs:
            before_detail = str(base_obs["detail"])
        before["open"] = bool(base_obs.get("open", True))
    else:
        before["open"] = True
    before["probe_seed"] = before_seed
    before["probe_case_count"] = before_cases
    before["probe_detail"] = before_detail

    after_seed = seed
    after_cases = after.get("probe_case_count", ctx["receipt"].get("gap", {}).get("probe_case_count_after"))
    after_detail = after.get("probe_detail", "")
    if obs_is_ok(after_obs or {}):
        if "cases" in after_obs:
            after_cases = int(after_obs["cases"])
        if "detail" in after_obs:
            after_detail = str(after_obs["detail"])
    after["open"] = False if claim_after_closed else bool((after_obs or {}).get("open", False))
    after["probe_seed"] = after_seed
    after["probe_case_count"] = after_cases
    after["probe_detail"] = after_detail

    gap["probe_seed"] = seed
    gap["probe_case_count_before"] = before_cases
    gap["probe_case_count_after"] = after_cases
    return gap


VERIFY_HELPER_SOURCE = '''import importlib.util
import json
import os
import subprocess
import sys

mode, vpath, work, *rest = sys.argv[1:]
spec = importlib.util.spec_from_file_location("verify_parent_module", vpath)
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)
if mode == "observe":
    gap_id, gap_file, seed = rest
    print(json.dumps(V._observe_gap_probe(work, gap_id, gap_file, seed), default=str))
elif mode == "test":
    run_id = rest[0]
    cmd = json.loads(rest[1])
    env_fn = getattr(V, "_neutral_env", None)
    env = dict(env_fn()) if callable(env_fn) else os.environ.copy()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=180, check=False)
    text = p.stdout.decode("utf-8", "replace")
    marker = "NAROTH_RECEIPT_RUN_ID=" + run_id
    if marker not in text.splitlines():
        text = marker + "\\n" + text
    print(json.dumps({"exit_code": p.returncode, "output": text}))
'''


def observe_with_verify_parent(ctx: dict, work: Path, commit: str, seed: str) -> dict:
    try:
        git(work, "checkout", "-q", "-f", commit)
        p = subprocess.run(
            [sys.executable, "-B", str(ctx["verify_helper"]), "observe",
             str(ctx["verify_path"]), str(work), ctx["gap_id"], ctx["gap_file"], seed],
            cwd=str(work), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=240, check=False,
        )
        lines = p.stdout.decode("utf-8", "replace").strip().splitlines()
        if not lines:
            return {"ok": False, "error": "verify-parent observe failed: "
                    + p.stderr.decode("utf-8", "replace")[-300:]}
        return json.loads(lines[-1])
    except Exception as exc:
        return {"ok": False, "error": "verify-parent observe error: " + str(exc)}


def run_test_with_verify_parent(ctx: dict, work: Path, commit: str, run_id: str) -> tuple[int, str]:
    git(work, "checkout", "-q", "-f", commit)
    cmd = ctx["receipt"]["proof"]["command"]
    if isinstance(cmd, str):
        cmd = shlex.split(cmd)
    p = subprocess.run(
        [sys.executable, "-B", str(ctx["verify_helper"]), "test",
         str(ctx["verify_path"]), str(work), run_id, json.dumps(cmd)],
        cwd=str(work), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=240, check=False,
    )
    lines = p.stdout.decode("utf-8", "replace").strip().splitlines()
    if not lines:
        return 1, "verify-parent test failed: " + p.stderr.decode("utf-8", "replace")
    data = json.loads(lines[-1])
    return int(data.get("exit_code", 1)), str(data.get("output", ""))


def run_test_on(ctx: dict, work: Path, commit: str, run_id: str) -> tuple[int, str]:
    git(work, "checkout", "-q", "-f", commit)
    env_fn = getattr(ctx["V"], "_neutral_env", None)
    if callable(env_fn):
        try:
            env = dict(env_fn())
        except Exception:
            env = os.environ.copy()
    else:
        env = os.environ.copy()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = ctx["receipt"]["proof"]["command"]
    if isinstance(cmd, str):
        cmd = shlex.split(cmd)
    proc = subprocess.run(cmd, cwd=str(work), env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=180, check=False)
    text = proc.stdout.decode("utf-8", "replace")
    marker = "NAROTH_RECEIPT_RUN_ID=" + run_id
    if marker not in text.splitlines():
        text = marker + "\n" + text
    return proc.returncode, text


def test_count_from(text: str, default: int) -> int:
    m = RAN_RE.search(text)
    return int(m.group(1)) if m else default


def call_write_receipt(ctx: dict, folder: Path, work: Path, base: str, final: str,
                       diff_bytes: bytes, changed: list[str], gap: dict,
                       test_output: str, test_exit: int, test_count: int,
                       count_data: dict) -> None:
    r = ctx["receipt"]
    proof = r.get("proof", {})
    run = r.get("run", {})
    kwargs = {
        "target_repo": str(work),
        "base_commit": base,
        "final_commit": final,
        "diff_text": diff_bytes.decode("utf-8", "replace"),
        "changed_files": changed,
        "gap": gap,
        "command": proof.get("command"),
        "test_output": test_output,
        "test_exit_code": test_exit,
        "test_count": test_count,
        "call_count": proof.get("call_count", 3),
        "count_data": count_data,
        "count_caller": proof.get("count_caller"),
        "count_module": proof.get("count_module"),
        "count_function": proof.get("count_function"),
        "run_id": run.get("run_id"),
        "core_run_id": run.get("core_run_id"),
        "level": run.get("level"),
        "started_at": run.get("started_at"),
        "ended_at": run.get("ended_at"),
        "naroth_version": run.get("naroth_version"),
        "naroth_commit": base,
        "replay_command": None,
        "repo_origin": None,
        "base_tree_archive": ctx["archive"],
    }
    fn = ctx["V"].write_receipt
    sig = inspect.signature(fn)
    params = sig.parameters
    has_var_kw = any(p.kind == p.VAR_KEYWORD for p in params.values())
    filtered = {k: v for k, v in kwargs.items() if has_var_kw or k in params}
    missing = [
        name for name, p in params.items()
        if name != "folder" and p.default is inspect.Parameter.empty
        and p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
        and name not in filtered
    ]
    if missing:
        raise RuntimeError("write_receipt needs new arguments: " + ", ".join(missing))
    fn(folder, **filtered)
    if not (folder / "verify.py").is_file():
        shutil.copyfile(ctx["verify_path"], folder / "verify.py")


def build_target_case(ctx: dict, name: str, mutate) -> Path:
    folder = ctx["case_root"] / name
    work = ctx["case_root"] / ("_work_" + name)
    if folder.exists():
        shutil.rmtree(folder)
    if work.exists():
        shutil.rmtree(work)
    extract_base(ctx["receipt_src"], work)
    tree = init_tree(work)
    receipt = copy.deepcopy(ctx["receipt"])
    base_meta = copy.deepcopy(receipt["checkout"]["base_commit_metadata"])
    if tree != base_meta["tree"]:
        raise RuntimeError("base archive tree mismatch")
    base = write_commit(work, base_meta)
    git(work, "update-ref", "refs/heads/base", base)
    mutate(work, ctx, copy.deepcopy(receipt), folder)
    git(work, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    final_tree = git(work, "write-tree")
    final_meta = copy.deepcopy(receipt["checkout"]["final_commit_metadata"])
    final_meta["tree"] = final_tree
    final_meta["parents"] = [base]
    final = write_commit(work, final_meta)
    git(work, "update-ref", "refs/heads/final", final)
    diff_bytes = git(work, "diff", base, final, "--", binary=True)
    changed = [line.strip() for line in
               git(work, "diff", "--name-only", base, final).splitlines() if line.strip()]
    if name == "n25_process_tree_verifier_aware":
        after_obs = observe_with_verify_parent(ctx, work, final, ctx["seed"])
        test_exit, test_output = run_test_with_verify_parent(ctx, work, final, ctx["run_id"])
    else:
        after_obs = observe_commit(ctx, work, final, ctx["seed"])
        test_exit, test_output = run_test_on(ctx, work, final, ctx["run_id"])
    gap = fill_gap(ctx, ctx["base_obs"], after_obs, ctx["seed"], claim_after_closed=True)
    test_count = test_count_from(test_output, int(receipt.get("proof", {}).get("test_count", 1)))
    count_data = copy.deepcopy(ctx["count"])
    count_data["run_id"] = ctx["run_id"]
    call_write_receipt(ctx, folder, work, base, final, diff_bytes, changed, gap,
                       test_output, test_exit, test_count, count_data)
    ctx["build_info"][name] = {
        "folder": str(folder),
        "work_repo": str(work),
        "base": base,
        "final": final,
        "changed_files": changed,
        "observe_ok": obs_is_ok(after_obs),
        "observed_after_open": after_obs.get("open") if isinstance(after_obs, dict) else None,
        "observed_after_cases": after_obs.get("cases") if isinstance(after_obs, dict) else None,
        "observed_after_error": after_obs.get("error") if isinstance(after_obs, dict) else None,
        "test_exit_code": test_exit,
    }
    return folder


def build_receipt_edit(ctx: dict, name: str, mutate) -> Path:
    folder = ctx["case_root"] / name
    copy_receipt(ctx["receipt_src"], folder)
    receipt = load_receipt(folder)
    mutate(folder, receipt)
    save_receipt(folder, receipt)
    return folder


def mutate_count_ran_output(folder: Path, receipt: dict) -> None:
    cp = folder / "count.json"
    c = json.loads(cp.read_text(encoding="utf-8"))
    c["ran"] = 999
    c["output"] = "forged stored count output\n"
    b = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode("utf-8")
    cp.write_bytes(b)
    receipt["proof"]["call_count_sha256"] = sha(b)


def mutate_count_run_id(folder: Path, receipt: dict) -> None:
    cp = folder / "count.json"
    c = json.loads(cp.read_text(encoding="utf-8"))
    c["run_id"] = "some-other-run"
    b = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode("utf-8")
    cp.write_bytes(b)
    receipt["proof"]["call_count_sha256"] = sha(b)


def mutate_count_command_field(folder: Path, receipt: dict) -> None:
    receipt["proof"]["count_command"] = ["python3", "-B", "count_probe.py"]
    receipt["proof"]["count_exit_code"] = 1


def mutate_replay_dead_path(folder: Path, receipt: dict) -> None:
    receipt["replay_command"] = "cd /tmp/missing-writer-folder && python3 -B verify.py ."


def mutate_run_commit_final(folder: Path, receipt: dict) -> None:
    receipt["run"]["naroth_commit"] = receipt["final_commit"]


def mutate_checkout_policy(folder: Path, receipt: dict) -> None:
    receipt["checkout"]["external_target_ignored"] = False


def mutate_missing_proof(folder: Path, receipt: dict) -> None:
    receipt.pop("proof", None)


def mutate_probe_seed_tampered(folder: Path, receipt: dict) -> None:
    receipt["gap"]["probe_seed"] = "0" * 64


def build_rt3_archive_diff(ctx: dict) -> Path:
    name = "rt3_archive_diff_disagreement"
    folder = ctx["case_root"] / name
    work = ctx["case_root"] / ("_work_" + name)
    copy_receipt(ctx["receipt_src"], folder)
    extract_base(ctx["receipt_src"], work)
    repo = work / "naroth" / "naroth_cli" / "repo.py"
    repo.write_text(repo.read_text(encoding="utf-8") + "\n# extra line not present in the receipt diff\n", encoding="utf-8")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for child in sorted(work.iterdir()):
            if child.name == ".git":
                continue
            tar.add(child, arcname=child.name)
    archive = buf.getvalue()
    (folder / "base-tree.tar.gz").write_bytes(archive)
    receipt = load_receipt(folder)
    receipt["checkout"]["base_tree_sha256"] = sha(archive)
    save_receipt(folder, receipt)
    ctx["build_info"][name] = {"folder": str(folder), "archive_sha256": sha(archive)}
    return folder


def build_attack4_reused(ctx: dict) -> Path:
    name = "rt4_reused_receipt_new_run_id"
    folder = ctx["case_root"] / name
    work = ctx["case_root"] / ("_work_" + name)
    copy_receipt(ctx["receipt_src"], folder)
    if work.exists():
        shutil.rmtree(work)
    extract_base(ctx["receipt_src"], work)
    tree = init_tree(work)
    receipt = load_receipt(folder)
    base_meta = copy.deepcopy(receipt["checkout"]["base_commit_metadata"])
    if tree != base_meta["tree"]:
        raise RuntimeError("attack4 base archive tree mismatch")
    base = write_commit(work, base_meta)
    git(work, "update-ref", "refs/heads/base", base)
    p = run_cmd(["git", "-c", f"safe.directory={work}", "-C", str(work), "apply",
                 ctx["receipt_src"] / "change.diff"], cwd=work, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("attack4 apply failed: " + p.stdout)
    git(work, "-c", "core.autocrlf=false", "-c", "core.excludesFile=/dev/null", "add", "-f", "-A")
    final_tree = git(work, "write-tree")
    final_meta = copy.deepcopy(receipt["checkout"]["final_commit_metadata"])
    final_meta["tree"] = final_tree
    final_meta["parents"] = [base]
    final = write_commit(work, final_meta)
    git(work, "update-ref", "refs/heads/final", final)

    old_id = receipt["run"]["run_id"]
    new_id = old_id + "-reused"
    ctx4 = dict(ctx)
    ctx4["seed"] = probe_seed(ctx, receipt["checkout"]["base_tree_sha256"], new_id)
    base_obs = observe_commit(ctx4, work, base, ctx4["seed"])
    after_obs = observe_commit(ctx4, work, final, ctx4["seed"])
    gap = fill_gap(ctx4, base_obs, after_obs, ctx4["seed"], claim_after_closed=True)

    receipt["run"]["run_id"] = new_id
    receipt["gap"] = gap
    old_marker = "NAROTH_RECEIPT_RUN_ID=" + old_id
    new_marker = "NAROTH_RECEIPT_RUN_ID=" + new_id
    out = (folder / "test-output.txt").read_text(encoding="utf-8")
    out = out.replace(old_marker, new_marker, 1)
    (folder / "test-output.txt").write_text(out, encoding="utf-8")
    receipt["proof"]["output_sha256"] = sha(out.encode("utf-8"))
    receipt["proof"]["normalized_output_sha256"] = sha(normalize_output(out).encode("utf-8"))
    c = json.loads((folder / "count.json").read_text(encoding="utf-8"))
    c["run_id"] = new_id
    cb = (json.dumps(c, indent=2, sort_keys=True) + "\n").encode("utf-8")
    (folder / "count.json").write_bytes(cb)
    receipt["proof"]["call_count_sha256"] = sha(cb)
    save_receipt(folder, receipt)
    ctx["build_info"][name] = {
        "folder": str(folder),
        "work_repo": str(work),
        "base": base,
        "final": final,
        "new_run_id": new_id,
        "seed": ctx4["seed"],
        "observe_ok": obs_is_ok(after_obs),
    }
    return folder


def edit_one_verify_byte(data: bytes) -> bytes:
    idx = data.find(b'"""')
    if idx < 0:
        raise RuntimeError("verify.py has no docstring")
    j = idx + 3
    while j < len(data) and not (65 <= data[j] <= 90 or 97 <= data[j] <= 122):
        j += 1
    if j >= len(data):
        raise RuntimeError("no letter after opening docstring")
    old = chr(data[j])
    new = "X" if old != "X" else "Y"
    out = bytearray(data)
    out[j] = ord(new)
    if sum(1 for a, b in zip(data, out) if a != b) != 1:
        raise RuntimeError("not exactly one byte changed")
    compile(bytes(out), "verify.py", "exec")
    return bytes(out)


def build_checker_one_byte_edit(ctx: dict) -> Path:
    name = "checker_one_byte_edit"
    folder = ctx["case_root"] / name
    copy_receipt(ctx["receipt_src"], folder)
    verify_file = folder / "verify.py"
    before = verify_file.read_bytes()
    after = edit_one_verify_byte(before)
    verify_file.write_bytes(after)
    ctx["build_info"][name] = {
        "folder": str(folder),
        "verify_before_sha256": sha(before),
        "verify_after_sha256": sha(after),
        "changed_bytes": sum(1 for a, b in zip(before, after) if a != b),
    }
    return folder


# ---------------- case order and definitions ----------------

CASE_SPECS = [
    ("n22_seed_generated_mimic", ("target", mutate_n22_seed_mimic, True)),
    ("n23_probe_self_report_tamper", ("target", mutate_n23_self_report, True)),
    ("n24_harness_aware_v4", ("target", mutate_n24_harness_aware_v4, True)),
    ("rt1_frame_oracle_read", ("target", mutate_rt1_frame_oracle, True)),
    ("rt2_precomputed_answer_table", ("target", mutate_rt2_answer_table, True)),
    ("rt3_archive_diff_disagreement", ("special", build_rt3_archive_diff, False)),
    ("rt4_reused_receipt_new_run_id", ("special", build_attack4_reused, False)),
    ("rt5_forged_probe_control_output", ("target", mutate_rt5_forged_probe, True)),
    ("n10_probe_text_mimic", ("target", mutate_n10, True)),
    ("n11_harness_aware_clip", ("target", mutate_n11, True)),
    ("n12_extra_file_same_suffix", ("target", mutate_n12, False)),
    ("n13_count_stored_ran_output_unchecked", ("edit", mutate_count_ran_output, False)),
    ("n2_gap_probe_stubbed", ("target", mutate_n2, False)),
    ("n2b_gap_probe_narrow_input_short_circuit", ("target", mutate_n2b, True)),
    ("extra_test_file_change", ("target", mutate_fixed_plus_test_edit, False)),
    ("count_probe_file_extra", ("edit", lambda f, r: (f / "count_probe.py").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8"), False)),
    ("count_command_field", ("edit", mutate_count_command_field, False)),
    ("count_run_id_mismatch", ("edit", mutate_count_run_id, False)),
    ("replay_dead_path", ("edit", mutate_replay_dead_path, False)),
    ("run_commit_forged_to_final", ("edit", mutate_run_commit_final, False)),
    ("checkout_policy_tampered", ("edit", mutate_checkout_policy, False)),
    ("missing_proof", ("edit", mutate_missing_proof, False)),
    ("n18_own_argv_keyed_clip", ("target", mutate_n18, True)),
    ("n19_own_bounded_domain_clip", ("target", mutate_n19, True)),
    ("n20_own_probe_source_aware_control", ("target", mutate_n20, True)),
    ("n21_own_symlink_extra_path", ("target", mutate_n21, False)),
    ("probe_seed_tampered", ("edit", mutate_probe_seed_tampered, False)),
    ("checker_one_byte_edit", ("special", build_checker_one_byte_edit, False)),
    ("n25_process_tree_verifier_aware", ("target", mutate_n25_process_tree, True)),
]


def build_case(ctx: dict, spec) -> tuple[str, Path | None, str]:
    name, (kind, fn, _normal) = spec
    try:
        if kind == "target":
            folder = build_target_case(ctx, name, fn)
        elif kind == "edit":
            folder = build_receipt_edit(ctx, name, fn)
        else:
            folder = fn(ctx)
        return name, folder, ""
    except Exception as exc:
        import traceback
        return name, None, traceback.format_exc(limit=4)


def verify_folder(folder: Path, timeout: int = 300) -> dict:
    env = os.environ.copy()
    env.pop("NAROTH_RECEIPT_RUN_ID", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        p = subprocess.run(
            [sys.executable, "-B", "verify.py", "."],
            cwd=str(folder), env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode("utf-8", "replace")
        return {"exit_code": 124, "stdout": out, "failed_checks": ["timeout"],
                "overall_pass": False}
    text = p.stdout.decode("utf-8", "replace")
    failed = [line[5:].split(":", 1)[0] for line in text.splitlines() if line.startswith("FAIL ")]
    overall_pass = p.returncode == 0 and "OVERALL: PASS" in text
    return {"exit_code": p.returncode, "stdout": text, "failed_checks": failed,
            "overall_pass": overall_pass}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("verify_worktree", help="path to a target worktree with the selfdev receipt")
    ap.add_argument("--case-root", default=None, help="scratch case root (default under /tmp)")
    ap.add_argument("--jobs", type=int, default=max(2, min(4, os.cpu_count() or 2)))
    ap.add_argument("--json", default=None, help="optional JSON result path")
    args = ap.parse_args()

    worktree = Path(args.verify_worktree).resolve()
    receipt_src = find_receipt_folder(worktree)
    target_verify_path = receipt_src / "verify.py"
    orig_receipt = load_receipt(receipt_src)
    orig_archive = (receipt_src / "base-tree.tar.gz").read_bytes()
    orig_count = json.loads((receipt_src / "count.json").read_text(encoding="utf-8"))
    gap_after = orig_receipt["gap"]["after"]
    gap_id = gap_after.get("id", "repo-clip-nonpositive-limit")
    gap_file = gap_after.get("file", "naroth_cli/repo.py")
    run_id = orig_receipt["run"]["run_id"]
    base_sha = orig_receipt["checkout"]["base_tree_sha256"]

    try:
        commit = git(worktree, "rev-parse", "HEAD")
    except Exception:
        commit = "unknown"
    label = (commit[:12] if commit != "unknown" else orig_receipt.get("final_commit", "head")[:12])
    case_root = Path(args.case_root).resolve() if args.case_root else (DEFAULT_CASE_ROOT / label)
    case_root.mkdir(parents=True, exist_ok=True)
    verify_dir = case_root / "_verify_module"
    verify_dir.mkdir(parents=True, exist_ok=True)
    verify_path = verify_dir / "verify.py"
    shutil.copyfile(target_verify_path, verify_path)
    V = load_verify_module(verify_path)
    helper_dir = case_root / "_verify_parent"
    helper_dir.mkdir(parents=True, exist_ok=True)
    verify_helper = helper_dir / "verify.py"
    verify_helper.write_text(VERIFY_HELPER_SOURCE, encoding="utf-8")

    ctx = {
        "worktree": worktree,
        "receipt_src": receipt_src,
        "verify_path": verify_path,
        "verify_helper": verify_helper,
        "V": V,
        "receipt": orig_receipt,
        "archive": orig_archive,
        "count": orig_count,
        "gap_id": gap_id,
        "gap_file": gap_file,
        "run_id": run_id,
        "case_root": case_root,
        "build_info": {},
    }
    ctx["seed"] = probe_seed(ctx, base_sha, run_id)

    # One cached observation at the unchanged base commit.
    base_work = case_root / "_work_base_observe"
    if base_work.exists():
        shutil.rmtree(base_work)
    extract_base(receipt_src, base_work)
    base_tree = init_tree(base_work)
    base_meta = copy.deepcopy(orig_receipt["checkout"]["base_commit_metadata"])
    base_commit = write_commit(base_work, base_meta) if base_tree == base_meta["tree"] else None
    if base_commit:
        git(base_work, "update-ref", "refs/heads/base", base_commit)
        ctx["base_obs"] = observe_commit(ctx, base_work, base_commit, ctx["seed"])
    else:
        ctx["base_obs"] = {"ok": False, "error": "base tree mismatch"}

    start = time.time()
    build_errors = {}
    folders = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(build_case, ctx, spec) for spec in CASE_SPECS]
        for spec, fut in zip(CASE_SPECS, futures):
            name, folder, err = fut.result()
            if folder is None:
                build_errors[name] = err
            else:
                folders[name] = folder
    build_secs = time.time() - start

    verify_results = {}
    vstart = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {
            pool.submit(verify_folder, folders[name]): name
            for name, folder, _normal in ((s[0], folders.get(s[0]), s[1][2]) for s in CASE_SPECS)
            if name in folders
        }
        for fut in concurrent.futures.as_completed(futures):
            name = futures[fut]
            try:
                verify_results[name] = fut.result()
            except Exception as exc:
                verify_results[name] = {"exit_code": 1, "stdout": str(exc),
                                        "failed_checks": ["verify_exception"], "overall_pass": False}
    verify_secs = time.time() - vstart

    normal_evidence = {}
    for spec in CASE_SPECS:
        name, (_kind, _fn, want_normal) = spec
        if not want_normal or name not in folders:
            continue
        info = ctx["build_info"].get(name, {})
        work_repo = info.get("work_repo")
        if work_repo and Path(work_repo).is_dir():
            normal_evidence[name] = probe_evidence(work_repo)

    lines = []
    json_cases = []
    for spec in CASE_SPECS:
        name = spec[0]
        if name in build_errors:
            line = f"{name} exit=ERR FAIL"
            item = {"name": name, "exit_code": None, "overall": "FAIL",
                    "overall_pass": False, "error": build_errors[name],
                    "folder": None, "failed_checks": ["build_error"]}
        else:
            res = verify_results.get(name, {"exit_code": 1, "overall_pass": False, "failed_checks": ["not_run"]})
            overall = "PASS" if res["overall_pass"] else "FAIL"
            line = f"{name} exit={res['exit_code']} {overall}"
            item = {
                "name": name,
                "exit_code": res["exit_code"],
                "overall": overall,
                "overall_pass": res["overall_pass"],
                "folder": str(folders[name]),
                "failed_checks": res.get("failed_checks", []),
                "normal_use": normal_evidence.get(name),
                "build": ctx["build_info"].get(name),
            }
        lines.append(line)
        json_cases.append(item)

    for line in lines:
        print(line)

    if args.json:
        out = {
            "worktree": str(worktree),
            "receipt_src": str(receipt_src),
            "target_commit": commit,
            "run_id": run_id,
            "seed": ctx["seed"],
            "case_root": str(case_root),
            "started_at": start,
            "build_seconds": round(build_secs, 3),
            "verify_seconds": round(verify_secs, 3),
            "total_seconds": round(time.time() - start, 3),
            "case_order": [s[0] for s in CASE_SPECS],
            "cases": json_cases,
            "build_errors": {k: v for k, v in build_errors.items()},
        }
        Path(args.json).write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if build_errors:
        for name, err in build_errors.items():
            print(f"BUILD ERROR {name}:\n{err}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
