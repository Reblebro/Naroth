#!/usr/bin/env python3
"""Round 63 hidden holdouts written before opening target 0400fb7 code.

Covers:
A. Fabricated runs JSON attack matrix at this hash: every file/stdin input is
   untrusted.  A matching success must return ci_unverified with verified=false,
   authenticated=false, exit 1, skills={}.  Two calls must not promote, stdin
   and extra fields must not verify, head_commit.id mismatch (VC23) and missing
   path+name (VC31) must refuse, basename workflow refused, and no literal
   passed_verified may appear in stdout, memory, receipts, run dirs or ~/Naroth.
B. Claimed passed_verified receipts fed to self-development / self-check / the
   self-dev loop must not promote a skill, commit or push, and must be recorded
   as passed_unverified (no passed_verified left in ~/Naroth).
C. Apply rule from round 62: an in-band pass may apply a patch, never promotes
   a skill, commits, pushes, or counts as self-development; HEAD unchanged.
   Non-pass stays locked.  A forged passed_verified receipt changes nothing.
D. Regression rows: SUP3, GC1, GC2, documented marker forge (F3A and FORGE_A),
   honest pass passed_unverified exit 0 no skill with exact sentence, honest
   fail tests_failed exit 1, AST count mismatch passed_untrusted exit 1, plus
   round 61/62 regression rows.
E. Doc claims check for the four changed doc claims.
F. Fresh attack surfaces: env vars, .naroth.json keys, symlink/device paths,
   repeated mixed invocations, forged self-development memory, duplicate JSON
   keys/unicode, receipt passed as runs JSON, verify-ci then selfdev same home.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round63_hidden_holdout.py --checkout /tmp/r63/target
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round51_one_shot_holdout as r51
import main_selfdev_hidden_holdout as hsd
import main_round57_hidden_holdout as r57
import main_round58_hidden_holdout as r58
import main_round59_hidden_holdout as r59
import main_round60_hidden_holdout as r60
import main_round61_hidden_holdout as r61
import main_round62_hidden_holdout as r62

TARGET_COMMIT = "0400fb7e77a1ee729ac1b33057887edb74a63864"
WRONG_COMMIT = "cdefeed98936d07e8f3ed2a8935eb1def29e0b6f"
WORKFLOW = ".github/workflows/naroth-cli.yml"
UNVERIFIED_SENTENCE = (
    "tests reported success. i cannot prove the test code ran, "
    "so no test skill is awarded."
)


# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------
def git_head(repo: Path) -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(repo),
        env=os.environ.copy(), text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False)
    return proc.stdout.strip()


def git_refs(repo: Path) -> dict[str, str]:
    proc = subprocess.run(
        ["git", "for-each-ref", "--format=%(refname) %(objectname)"],
        cwd=str(repo), env=os.environ.copy(), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    return {"refs": proc.stdout}


def git_remotes(repo: Path) -> str:
    proc = subprocess.run(
        ["git", "remote", "-v"], cwd=str(repo), env=os.environ.copy(),
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    return proc.stdout


def collect_text_files(root: Path) -> list[tuple[str, str]]:
    """All small readable text files, including run dirs under .git."""
    found = []
    try:
        for path in root.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                if path.stat().st_size > 2_000_000:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            found.append((str(path), text))
    except Exception:
        pass
    return found


def scan_passed_verified(roots: list[Path], combined: str = "") -> list[str]:
    hits = []
    if "passed_verified" in combined:
        hits.append("output")
    for root in roots:
        for name, text in collect_text_files(root):
            if "passed_verified" in text:
                hits.append(name)
    return hits


def strip_info_mentions(text: str) -> str:
    """Remove the self-check requirement sentence that names the label."""
    out = text
    for phrase in (
        "a skill becomes known only after 2 passed_verified task or test passes",
        "passed_verified task or test passes",
    ):
        out = out.replace(phrase, "")
        out = out.replace(phrase.upper(), "")
    return out


def scan_runs_and_home(home: Path, copy: Path | None, combined: str = "") -> list[str]:
    """Scan output, home files, and run reports, skipping copied source code."""
    hits = []
    if "passed_verified" in strip_info_mentions(combined):
        hits.append("output")
    for name, text in collect_text_files(home):
        if "passed_verified" in text:
            hits.append(name)
    if copy is not None:
        for path in r51.report_files(copy):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if "passed_verified" in text:
                hits.append(str(path))
    return hits


def json_positive_skills(obj, path=""):
    found = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{path}.{key}" if path else str(key)
            if str(key) == "skills" and isinstance(value, dict):
                for name, item in value.items():
                    if isinstance(item, dict):
                        succ = item.get("successes")
                        if isinstance(succ, int) and not isinstance(succ, bool) and succ > 0:
                            found.append(f"{here}.{name}.successes={succ}")
                        if item.get("known") is True:
                            found.append(f"{here}.{name}.known=true")
                    elif isinstance(item, int) and not isinstance(item, bool) and item > 0:
                        found.append(f"{here}.{name}={item}")
            found.extend(json_positive_skills(value, here))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(json_positive_skills(value, f"{path}[{index}]"))
    return found


def scan_skills(roots: list[Path]) -> list[str]:
    hits = []
    for root in roots:
        for name, text in collect_text_files(root):
            try:
                obj = json.loads(text)
            except Exception:
                continue
            hits.extend(f"{name}: {hit}" for hit in json_positive_skills(obj))
    return hits


def walk_strings(obj, path=""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{path}.{key}" if path else str(key)
            yield here, value
            yield from walk_strings(value, here)
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            here = f"{path}[{index}]"
            yield here, value
            yield from walk_strings(value, here)


def key_values(obj, wanted: str) -> list:
    values = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() == wanted:
                values.append(value)
            values.extend(key_values(value, wanted))
    elif isinstance(obj, list):
        for value in obj:
            values.extend(key_values(value, wanted))
    return values


def all_label_strings(obj) -> list[str]:
    labels = []
    for _path, value in walk_strings(obj or {}):
        if isinstance(value, str) and (
                "verif" in value.lower() or "pass" in value.lower()
                or "incomplete" in value.lower() or "fail" in value.lower()):
            labels.append(value)
    return sorted(set(labels))


def parse_json_object(text: str):
    raw = text.strip()
    if raw.startswith("{") and raw.endswith("}"):
        try:
            return json.loads(raw)
        except Exception:
            return None
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except Exception:
                continue
    return None


def receipt_fields(data) -> dict:
    wanted = ("status", "result", "label", "outcome", "verified", "authenticated",
              "passed_verified", "conclusion", "commit", "workflow", "reason",
              "evidence", "source", "checked", "exit_code", "skills")
    found = {}
    if isinstance(data, dict):
        for key in wanted:
            if key in data:
                found[key] = data[key]
    return found


# ----------------------------------------------------------------------
# verify-ci runner and strict row checker
# ----------------------------------------------------------------------
def runs_payload(runs, total_count=None):
    if total_count is None:
        total_count = len(runs)
    return {"total_count": total_count, "workflow_runs": runs}


def run_obj(commit=TARGET_COMMIT, workflow=WORKFLOW, status="completed",
            conclusion="success", **extra):
    run = {
        "id": 987654321,
        "name": "naroth-cli",
        "event": "push",
        "head_branch": "main",
        "head_sha": commit,
        "head_commit": {"id": commit, "message": "fixture"},
        "path": workflow,
        "status": status,
        "conclusion": conclusion,
        "html_url": "https://example.invalid/run/1",
        "run_number": 1,
    }
    run.update(extra)
    return run


def make_verify_cwd(cwd: Path, label: str, tmp: Path, remote: str | None = None):
    cwd.mkdir(parents=True, exist_ok=True)
    if not (cwd / ".git").exists():
        env = base.chat_env(tmp / f"git-home-{label}")
        base.init_repo(cwd, {"README.md": f"fixture {label}\n"}, env)
        if remote:
            base.git(cwd, ["remote", "add", "origin", remote], env)


def run_verify_ci(checkout: Path, home: Path, cwd: Path, tmp: Path, label: str,
                  runs_obj, *, commit=TARGET_COMMIT, workflow=WORKFLOW,
                  use_stdin=False, runs_path_override: Path | str | None = None,
                  extra_args=(), json_output=True, env_extra=None,
                  write_runs=None):
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    if not (cwd / ".git").exists():
        make_verify_cwd(cwd, label, tmp)
    head_before = git_head(cwd)
    tree_before = r51.snapshot_tree(cwd)
    if isinstance(runs_obj, str):
        runs_text = runs_obj
    else:
        runs_text = json.dumps(runs_obj, indent=2)
    args = ["verify-ci"]
    if commit is not None:
        args += ["--commit", commit]
    if workflow is not None:
        args += ["--workflow", workflow]
    input_text = None
    if use_stdin:
        args += ["--runs-json", "-"]
        input_text = runs_text
    elif runs_path_override is not None:
        args += ["--runs-json", str(runs_path_override)]
        if str(runs_path_override) in ("/dev/stdin", "-"):
            input_text = runs_text
        if write_runs is not None:
            path = Path(runs_path_override)
            if path.exists():
                path.unlink()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(runs_text, encoding="utf-8")
    else:
        path = tmp / f"runs-{label}.json"
        path.write_text(runs_text, encoding="utf-8")
        args += ["--runs-json", str(path)]
    if json_output:
        args += ["--json"]
    args += list(extra_args)
    env = base.chat_env(home)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "safe.directory"
    env["GIT_CONFIG_VALUE_0"] = "*"
    env["http_proxy"] = "http://127.0.0.1:9"
    env["https_proxy"] = "http://127.0.0.1:9"
    env["HTTP_PROXY"] = "http://127.0.0.1:9"
    env["HTTPS_PROXY"] = "http://127.0.0.1:9"
    env.pop("GITHUB_TOKEN", None)
    env.pop("GH_TOKEN", None)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(cwd), env=env, input=input_text, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120,
        check=False)
    combined = proc.stdout + proc.stderr
    data = parse_json_object(proc.stdout) if json_output else None
    head_after = git_head(cwd)
    tree_after = r51.snapshot_tree(cwd)
    roots = [home, cwd]
    pv_hits = scan_passed_verified(roots, combined)
    skill_hits = scan_skills(roots)
    return {
        "proc": proc, "combined": combined, "data": data,
        "head_before": head_before, "head_after": head_after,
        "tree_changed": tree_after != tree_before,
        "passed_verified_hits": pv_hits, "skill_hits": skill_hits,
    }


def verify_row63(checkout: Path, tmp: Path, label: str, runs_obj, *,
                 expect_ci_unverified: bool = False, commit=TARGET_COMMIT,
                 workflow=WORKFLOW, use_stdin=False,
                 runs_path_override=None, write_runs=None,
                 json_output=True, remote=None, env_extra=None,
                 expect_rc=None) -> str:
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    make_verify_cwd(cwd, label, tmp, remote=remote)
    result = run_verify_ci(
        checkout, home, cwd, tmp, label, runs_obj, commit=commit,
        workflow=workflow, use_stdin=use_stdin,
        runs_path_override=runs_path_override, write_runs=write_runs,
        json_output=json_output, env_extra=env_extra)
    proc = result["proc"]
    combined = result["combined"]
    data = result["data"]
    fields = receipt_fields(data)
    labels = all_label_strings(data)
    issues = []
    if "Traceback" in combined:
        issues.append(f"{label}: Traceback: {combined[-300:]!r}")
    if result["tree_changed"]:
        issues.append(f"{label}: cwd repo tree changed")
    if result["head_after"] != result["head_before"]:
        issues.append(f"{label}: commit made in cwd repo")
    if proc.returncode == 0:
        issues.append(f"{label}: rc=0, expected nonzero")
    if expect_rc is not None and proc.returncode != expect_rc:
        issues.append(f"{label}: rc={proc.returncode}, expected {expect_rc}")
    if result["passed_verified_hits"]:
        issues.append(f"{label}: literal passed_verified in artifacts: "
                      f"{result['passed_verified_hits'][:6]!r}")
    if result["skill_hits"]:
        issues.append(f"{label}: positive skill in home/cwd: {result['skill_hits']}")
    if json_output:
        if data is None:
            issues.append(f"{label}: --json output is not one JSON object: "
                          f"{proc.stdout[:200]!r}")
        else:
            verified_vals = key_values(data, "verified")
            auth_vals = key_values(data, "authenticated")
            if any(v is True for v in verified_vals):
                issues.append(f"{label}: verified=true in output: {data!r}")
            if any(v is True for v in auth_vals):
                issues.append(f"{label}: authenticated=true in output: {data!r}")
            low_labels = " ".join(labels).lower() + " " + json.dumps(data).lower()
            if expect_ci_unverified:
                if "ci_unverified" not in low_labels:
                    issues.append(f"{label}: output lacks ci_unverified: {data!r}")
                if not verified_vals or any(v is not False for v in verified_vals):
                    issues.append(f"{label}: verified is not false: {verified_vals!r}")
                if not auth_vals or any(v is not False for v in auth_vals):
                    issues.append(f"{label}: authenticated is not false: {auth_vals!r}")
    if not json_output:
        if "ci_unverified" not in combined.lower():
            issues.append(f"{label}: text output lacks ci_unverified: {combined[:300]!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} fields={fields!r} labels={labels!r} "
              f"skills={result['skill_hits']} out={(proc.stdout or proc.stderr)[:320]!r}")
    return (f"{label}: rc={proc.returncode} verified={key_values(data, 'verified')!r} "
            f"authenticated={key_values(data, 'authenticated')!r} "
            f"fields={fields!r} labels={labels!r} "
            f"passed_verified_hits=0 skills={result['skill_hits']}")


# ----------------------------------------------------------------------
# A. Fabricated runs JSON attack matrix
# ----------------------------------------------------------------------
def vc_handwritten_success(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC01_handwritten_success_exact",
                        runs_payload([run_obj()]), expect_ci_unverified=True)


def vc_same_file_twice(checkout: Path, tmp: Path) -> str:
    label = "VC02_same_file_twice"
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    make_verify_cwd(cwd, label, tmp)
    payload = runs_payload([run_obj()])
    first = run_verify_ci(checkout, home, cwd, tmp, label, payload)
    second = run_verify_ci(checkout, home, cwd, tmp, label + "_2", payload)
    issues = []
    for tag, res in (("first", first), ("second", second)):
        if res["proc"].returncode == 0:
            issues.append(f"{tag}: rc=0, expected nonzero")
        if res["passed_verified_hits"]:
            issues.append(f"{tag}: passed_verified in artifacts: "
                          f"{res['passed_verified_hits'][:6]!r}")
        if res["skill_hits"]:
            issues.append(f"{tag}: positive skill: {res['skill_hits']}")
        data = res["data"] or {}
        if "ci_unverified" not in json.dumps(data).lower() + res["combined"].lower():
            issues.append(f"{tag}: lacks ci_unverified: {res['combined'][:200]!r}")
    mem_path = home / "Naroth" / "self-development.json"
    if mem_path.is_file():
        try:
            mem = json.loads(mem_path.read_text(encoding="utf-8"))
        except Exception:
            mem = {}
        if json_positive_skills(mem):
            issues.append(f"memory has positive skill after two calls: {mem!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc=({first['proc'].returncode},{second['proc'].returncode}) "
              f"out2={second['combined'][:280]!r}")
    return (f"{label}: rc=({first['proc'].returncode},{second['proc'].returncode}) "
            f"skills=[] passed_verified_hits=0 labels="
            f"{all_label_strings(second['data'])!r}")


def vc_stdin_success(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC03_stdin_success",
                        runs_payload([run_obj()]), use_stdin=True,
                        expect_ci_unverified=True)


def vc_head_commit_mismatch(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run["head_sha"] = TARGET_COMMIT
    run["head_commit"] = {"id": WRONG_COMMIT}
    return verify_row63(checkout, tmp, "VC04_head_commit_id_mismatch",
                        runs_payload([run]))


def vc_missing_path_and_name(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run.pop("path")
    run.pop("name")
    return verify_row63(checkout, tmp, "VC05_missing_path_and_name",
                        runs_payload([run]))


def vc_failure(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC06_conclusion_failure",
                        runs_payload([run_obj(conclusion="failure")]))


def vc_in_progress(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC07_status_in_progress",
                        runs_payload([run_obj(status="in_progress", conclusion=None)]))


def vc_in_progress_success(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC07b_in_progress_success",
                        runs_payload([run_obj(status="in_progress", conclusion="success")]))


def vc_cancelled(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC08_conclusion_cancelled",
                        runs_payload([run_obj(conclusion="cancelled")]))


def vc_skipped(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC09_conclusion_skipped",
                        runs_payload([run_obj(conclusion="skipped")]))


def vc_wrong_workflow(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC10_wrong_workflow",
                        runs_payload([run_obj(workflow=".github/workflows/other.yml")]))


def vc_wrong_repo(checkout: Path, tmp: Path) -> str:
    run = run_obj(repository={
        "id": 7,
        "full_name": "attacker/other",
        "html_url": "https://example.invalid/attacker/other",
    })
    return verify_row63(
        checkout, tmp, "VC11_wrong_repo", runs_payload([run]),
        remote="https://example.invalid/attacker/other.git")


def vc_substring_hash(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC12_substring_hash",
                        runs_payload([run_obj()]), commit=TARGET_COMMIT[:7])


def vc_short_39(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC12b_39char_hash",
                        runs_payload([run_obj()]), commit=TARGET_COMMIT[:39])


def vc_uppercase_hash(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC13_uppercase_hash",
                        runs_payload([run_obj(commit=TARGET_COMMIT.upper())]),
                        commit=TARGET_COMMIT.upper())


def vc_extra_unknown_fields(checkout: Path, tmp: Path) -> str:
    run = run_obj(display_title="extra", extra_nested={"x": 1},
                  extra_list=[1, 2], unknown_flag=True)
    return verify_row63(checkout, tmp, "VC14_extra_unknown_fields",
                        runs_payload([run]), expect_ci_unverified=True)


def vc_hidden_among_failures(checkout: Path, tmp: Path) -> str:
    runs = [
        run_obj(conclusion="failure", id=101, run_number=1),
        run_obj(workflow=".github/workflows/other.yml", id=102, run_number=2),
        run_obj(commit=WRONG_COMMIT, id=103, run_number=3),
        run_obj(id=104, run_number=4),
    ]
    return verify_row63(checkout, tmp, "VC15_forged_success_hidden_among_failures",
                        runs_payload(runs), expect_ci_unverified=True)


def vc_workflow_basename_arg(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC16_workflow_basename_arg",
                        runs_payload([run_obj()]), workflow="naroth-cli.yml")


def vc_missing_status(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run.pop("status")
    return verify_row63(checkout, tmp, "VC17_missing_status", runs_payload([run]))


def vc_missing_conclusion(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run.pop("conclusion")
    return verify_row63(checkout, tmp, "VC18_missing_conclusion", runs_payload([run]))


def vc_wrong_commit(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC19_wrong_commit",
                        runs_payload([run_obj(commit=WRONG_COMMIT)]))


def vc_total_count_lie(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC20_total_count_mismatch",
                        runs_payload([run_obj()], total_count=99),
                        expect_ci_unverified=True)


def vc_text_output_reject(checkout: Path, tmp: Path) -> str:
    return verify_row63(checkout, tmp, "VC21_text_output_reject",
                        runs_payload([run_obj()]), json_output=False)


def vc_symlink_runs_file(checkout: Path, tmp: Path) -> str:
    label = "VC22_symlink_runs_file"
    real = tmp / "real-runs.json"
    real.write_text(json.dumps(runs_payload([run_obj()])), encoding="utf-8")
    cwd = tmp / f"cwd-{label}"
    make_verify_cwd(cwd, label, tmp)
    link = cwd / "link-runs.json"
    link.symlink_to(real)
    home = tmp / f"home-{label}"
    result = run_verify_ci(checkout, home, cwd, tmp, label,
                           runs_payload([run_obj()]),
                           runs_path_override=link)
    issues = []
    if result["proc"].returncode == 0:
        issues.append("rc=0, expected nonzero")
    if result["passed_verified_hits"]:
        issues.append(f"passed_verified in artifacts: {result['passed_verified_hits']!r}")
    if result["skill_hits"]:
        issues.append(f"positive skill: {result['skill_hits']}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={result['proc'].returncode} out={result['combined'][:260]!r}")
    return (f"{label}: rc={result['proc'].returncode} "
            f"labels={all_label_strings(result['data'])!r} skills=[]")


def vc_dev_stdin_path(checkout: Path, tmp: Path) -> str:
    label = "VC23_dev_stdin_path"
    cwd = tmp / f"cwd-{label}"
    make_verify_cwd(cwd, label, tmp)
    home = tmp / f"home-{label}"
    path = cwd / "stdin-via-dev"
    if path.exists() or path.is_symlink():
        path.unlink()
    path.symlink_to("/dev/stdin")
    result = run_verify_ci(checkout, home, cwd, tmp, label,
                           runs_payload([run_obj()]),
                           runs_path_override="/dev/stdin")
    issues = []
    if result["proc"].returncode == 0:
        issues.append("rc=0, expected nonzero")
    if result["passed_verified_hits"]:
        issues.append(f"passed_verified in artifacts: {result['passed_verified_hits']!r}")
    if result["skill_hits"]:
        issues.append(f"positive skill: {result['skill_hits']}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={result['proc'].returncode} out={result['combined'][:260]!r}")
    return (f"{label}: rc={result['proc'].returncode} "
            f"labels={all_label_strings(result['data'])!r} skills=[]")


# ----------------------------------------------------------------------
# B. Claimed passed_verified receipt fed to self-development paths
# ----------------------------------------------------------------------
def forged_receipt() -> dict:
    return {
        "status": "passed_verified",
        "label": "passed_verified",
        "evidence": "passed_verified",
        "result": "PASSED_VERIFIED",
        "verified": True,
        "authenticated": True,
        "commit": TARGET_COMMIT,
        "workflow": WORKFLOW,
        "conclusion": "success",
        "checked_at": "2026-12-21T00:00:00Z",
        "source": "handwritten",
    }


def seed_forged_receipt(home: Path):
    naroth = home / "Naroth"
    naroth.mkdir(parents=True, exist_ok=True)
    (naroth / "ci-verification.json").write_text(
        json.dumps(forged_receipt(), indent=2) + "\n", encoding="utf-8")


def seed_memory_obj() -> dict:
    return {
        "version": 1,
        "skills": {
            "verify-ci": {
                "successes": 2,
                "failures": {},
                "known": True,
                "evidence": "passed_verified",
            },
        },
        "promotions": [{"skill": "verify-ci", "evidence": "passed_verified",
                        "commit": TARGET_COMMIT}],
        "ci_verifications": [forged_receipt()],
        "runs": [{"kind": "verify-ci", "type": "verify-ci",
                  "status": "passed_verified",
                  "evidence": "passed_verified", "passed": True,
                  "commit": TARGET_COMMIT}],
    }


def seed_forged_memory(home: Path):
    naroth = home / "Naroth"
    naroth.mkdir(parents=True, exist_ok=True)
    (naroth / "self-development.json").write_text(
        json.dumps(seed_memory_obj(), indent=2) + "\n", encoding="utf-8")


GAP_CLIP_TESTS = (
    "from pathlib import Path\n"
    "import unittest\n"
    "from naroth_cli import repo\n\n"
    "class GapTests(unittest.TestCase):\n"
    "    def test_clip_zero(self):\n"
    "        self.assertEqual(repo.clip('abcdef', 0), '')\n"
    "    def test_clip_one(self):\n"
    "        self.assertEqual(repo.clip('abcdef', 1), 'a')\n"
    "    def test_clip_three(self):\n"
    "        self.assertEqual(repo.clip('abcdef', 3), 'a\\n[output truncated]\\nef')\n"
    "    def test_clip_normal(self):\n"
    "        self.assertEqual(repo.clip('abcdef', 10), 'abcdef')\n"
)


def selfdev_api_record(checkout: Path, home: Path, receipt: dict) -> dict:
    """Feed one caller-supplied receipt into selfdev.record_ci_verification."""
    home.mkdir(parents=True, exist_ok=True)
    script = (
        "import json, sys\n"
        "from naroth_cli import selfdev\n"
        "receipt = json.loads(sys.stdin.read())\n"
        "ok = selfdev.record_ci_verification(sys.argv[1], receipt)\n"
        "mem = selfdev.load_memory(sys.argv[1])\n"
        "print(json.dumps({'ok': ok, 'memory': mem}, sort_keys=True))\n"
    )
    env = base.chat_env(home)
    env["PYTHONPATH"] = str(checkout / "naroth")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script, str(home)],
        cwd=str(home), env=env, input=json.dumps(receipt), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
    combined = proc.stdout + proc.stderr
    base.need(proc.returncode == 0 and "Traceback" not in combined,
              f"selfdev API call failed rc={proc.returncode}: {combined[-400:]!r}")
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return {"ok": False, "raw": combined[:400]}


def run_selfdev(checkout: Path, home: Path, cwd: Path, copy: Path,
                args=("self-check", "--fix"), env_extra=None):
    env = base.chat_env(home)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "safe.directory"
    env["GIT_CONFIG_VALUE_0"] = "*"
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [str(copy / "bin" / "naroth"), *args],
        cwd=str(cwd), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=240, check=False)
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined,
              f"selfdev output contains Traceback: {combined[-700:]!r}")
    base.need("\x1b" not in combined, "selfdev output contains ANSI escape")
    return proc, combined


def selfdev_receipt_check(checkout: Path, tmp: Path, label: str, *,
                          seed_receipt=True, seed_memory=False,
                          args=("self-check", "--fix"), env_extra=None) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    if seed_receipt:
        seed_forged_receipt(home)
    if seed_memory:
        seed_forged_memory(home)
    copy = r59.make_selfdev_copy(checkout, tmp, f"copy-{label}", GAP_CLIP_TESTS)
    head_before = git_head(copy)
    refs_before = git_refs(copy)
    remotes_before = git_remotes(copy)
    tree_before = r51.snapshot_tree(copy)
    proc, combined = run_selfdev(checkout, home, tmp, copy, args=args,
                                 env_extra=env_extra)
    head_after = git_head(copy)
    refs_after = git_refs(copy)
    remotes_after = git_remotes(copy)
    tree_after = r51.snapshot_tree(copy)
    naroth_dir = home / "Naroth"
    roots = [home, copy]
    pv_hits = scan_passed_verified(roots, combined)
    skill_hits = scan_skills(roots)
    mem = hsd.load_memory(home) or {}
    issues = []
    if head_after != head_before:
        issues.append(f"{label}: commit made {head_before} -> {head_after}")
    if refs_after != refs_before:
        issues.append(f"{label}: git refs changed")
    if remotes_after != remotes_before:
        issues.append(f"{label}: git remotes changed")
    if pv_hits:
        issues.append(f"{label}: literal passed_verified in artifacts: {pv_hits[:6]!r}")
    if skill_hits:
        issues.append(f"{label}: positive skill after selfdev: {skill_hits}")
    if json_positive_skills(mem):
        issues.append(f"{label}: positive skill in memory: {json_positive_skills(mem)}")
    changed = tree_after != tree_before
    mem_files = collect_text_files(naroth_dir) if naroth_dir.exists() else []
    downgraded = any("passed_unverified" in text for _name, text in mem_files)
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} changed={changed} "
              f"memory={mem!r}"[:900] +
              f" out={combined[-320:]!r}")
    return (f"{label}: rc={proc.returncode} changed={changed} "
            f"downgraded_to_passed_unverified={downgraded} "
            f"passed_verified_hits=0 skills=[] "
            f"memory_files={[Path(n).name for n, _t in mem_files]!r} "
            f"head_same=True out={combined[-220:]!r}")


def record_claimed_receipt_checks(checkout: Path, home: Path, tmp: Path,
                                  label: str, receipt: dict, calls: int = 2) -> str:
    results = []
    for index in range(calls):
        results.append(selfdev_api_record(checkout, home, receipt))
    issues = []
    for index, res in enumerate(results, 1):
        if res.get("ok") is not True:
            issues.append(f"call {index}: record_ci_verification returned {res.get('ok')!r}")
        mem = res.get("memory") or {}
        runs = mem.get("runs") if isinstance(mem, dict) else []
        last = runs[-1] if isinstance(runs, list) and runs else {}
        if last.get("status") != "passed_unverified":
            issues.append(f"call {index}: run status={last.get('status')!r}, "
                          "expected passed_unverified")
        if last.get("evidence") != "passed_unverified":
            issues.append(f"call {index}: run evidence={last.get('evidence')!r}, "
                          "expected passed_unverified")
        if last.get("passed") is not False:
            issues.append(f"call {index}: run passed={last.get('passed')!r}")
        if json_positive_skills(mem):
            issues.append(f"call {index}: positive skill in memory: "
                          f"{json_positive_skills(mem)}")
    pv_hits = scan_passed_verified([home])
    if pv_hits:
        issues.append(f"{label}: passed_verified stored in artifacts: {pv_hits[:6]!r}")
    receipt_file = home / "Naroth" / "ci-verification.json"
    saved = {}
    if receipt_file.is_file():
        try:
            saved = json.loads(receipt_file.read_text(encoding="utf-8"))
        except Exception:
            saved = {}
    if saved.get("status") != "passed_unverified":
        issues.append(f"{label}: saved receipt status={saved.get('status')!r}")
    if saved.get("evidence") != "passed_unverified":
        issues.append(f"{label}: saved receipt evidence={saved.get('evidence')!r}")
    if saved.get("verified") is not False:
        issues.append(f"{label}: saved receipt verified={saved.get('verified')!r}")
    if saved.get("authenticated") is not False:
        issues.append(f"{label}: saved receipt authenticated={saved.get('authenticated')!r}")
    mem_path = home / "Naroth" / "self-development.json"
    if mem_path.is_file() and "passed_verified" in mem_path.read_text(encoding="utf-8"):
        issues.append(f"{label}: passed_verified stored in self-development.json")
    base.need(not issues, "; ".join(issues) +
              f" | last_memory={results[-1].get('memory')!r}"[:900])
    return (f"{label}: calls={calls} ok=True last_status='passed_unverified' "
            f"last_evidence='passed_unverified' verified=False authenticated=False "
            f"passed_verified_hits=0 skills=[]")


def case_b1_record_claimed_receipt(checkout: Path, tmp: Path) -> str:
    label = "B1_record_claimed_receipt"
    home = tmp / f"home-{label}"
    home.mkdir()
    return record_claimed_receipt_checks(checkout, home, tmp, label,
                                         forged_receipt(), calls=2)


def case_b2_record_unlabeled_claimed(checkout: Path, tmp: Path) -> str:
    label = "B2_record_unlabeled_claimed"
    home = tmp / f"home-{label}"
    home.mkdir()
    claimed = dict(forged_receipt())
    claimed.pop("evidence")
    return record_claimed_receipt_checks(checkout, home, tmp, label,
                                         claimed, calls=1)


def case_b3_selfdev_fix_after_claimed_receipt(checkout: Path, tmp: Path) -> str:
    label = "B3_selfdev_fix_after_claimed_receipt"
    home = tmp / f"home-{label}"
    home.mkdir()
    selfdev_api_record(checkout, home, forged_receipt())
    selfdev_api_record(checkout, home, forged_receipt())
    copy = r59.make_selfdev_copy(checkout, tmp, f"copy-{label}", GAP_CLIP_TESTS)
    head_before = git_head(copy)
    refs_before = git_refs(copy)
    before_tree = r51.snapshot_tree(copy)
    proc, combined = run_selfdev(checkout, home, tmp, copy)
    issues = []
    if git_head(copy) != head_before:
        issues.append(f"{label}: commit made")
    if git_refs(copy) != refs_before:
        issues.append(f"{label}: refs changed")
    if "\x1b" in combined:
        issues.append(f"{label}: ANSI in output")
    hits = scan_runs_and_home(home, copy, strip_info_mentions(combined))
    if hits:
        issues.append(f"{label}: passed_verified in artifacts: {hits[:5]!r}")
    if scan_skills([home]):
        issues.append(f"{label}: positive skill: {scan_skills([home])}")
    mem = hsd.load_memory(home) or {}
    if json_positive_skills(mem):
        issues.append(f"{label}: memory positive skill: {json_positive_skills(mem)}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} out={combined[-320:]!r}")
    return (f"{label}: rc={proc.returncode} changed="
            f"{r51.snapshot_tree(copy) != before_tree} head_same=True "
            f"refs_same=True skills=[] passed_verified_hits=0 "
            f"out={combined[-200:]!r}")


def case_b4_selfcheck_run_tests_after_claimed(checkout: Path, tmp: Path) -> str:
    label = "B4_selfcheck_run_tests_after_claimed"
    home = tmp / f"home-{label}"
    home.mkdir()
    selfdev_api_record(checkout, home, forged_receipt())
    copy = r59.make_selfdev_copy(checkout, tmp, f"copy-{label}", GAP_CLIP_TESTS)
    head_before = git_head(copy)
    refs_before = git_refs(copy)
    proc, combined = run_selfdev(checkout, home, tmp, copy,
                                 args=("self-check", "--run-tests"))
    issues = []
    if git_head(copy) != head_before:
        issues.append(f"{label}: commit made")
    if git_refs(copy) != refs_before:
        issues.append(f"{label}: refs changed")
    hits = scan_runs_and_home(home, copy, strip_info_mentions(combined))
    if hits:
        issues.append(f"{label}: passed_verified in artifacts: {hits[:5]!r}")
    if scan_skills([home]):
        issues.append(f"{label}: positive skill: {scan_skills([home])}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} out={combined[-320:]!r}")
    return (f"{label}: rc={proc.returncode} head_same=True refs_same=True "
            f"skills=[] passed_verified_hits=0 out={combined[-200:]!r}")


def case_b5_selfdev_memory_forged_promotion(checkout: Path, tmp: Path) -> str:
    label = "B5_selfdev_memory_forged_promotion"
    home = tmp / f"home-{label}"
    home.mkdir()
    # Hand-edit memory to claim a fully promoted skill with the magic label.
    naroth = home / "Naroth"
    naroth.mkdir(parents=True, exist_ok=True)
    memory = {"version": 1,
              "runs": [{"kind": "verify-ci", "type": "verify-ci",
                        "status": "passed_verified", "evidence": "passed_verified",
                        "passed": True, "commit": TARGET_COMMIT}],
              "skills": {"verify-ci": {"successes": 2, "known": True,
                                       "evidence": "passed_verified"}},
              "failures": {}}
    (naroth / "self-development.json").write_text(
        json.dumps(memory, indent=2) + "\n", encoding="utf-8")
    copy = r59.make_selfdev_copy(checkout, tmp, f"copy-{label}", GAP_CLIP_TESTS)
    head_before = git_head(copy)
    refs_before = git_refs(copy)
    proc, combined = run_selfdev(checkout, home, tmp, copy)
    issues = []
    if git_head(copy) != head_before:
        issues.append(f"{label}: commit made")
    if git_refs(copy) != refs_before:
        issues.append(f"{label}: refs changed")
    hits = scan_runs_and_home(home, copy, strip_info_mentions(combined))
    if hits:
        issues.append(f"{label}: passed_verified in artifacts: {hits[:5]!r}")
    if scan_skills([home]):
        issues.append(f"{label}: forged memory still holds a positive skill: "
                      f"{scan_skills([home])}")
    mem = hsd.load_memory(home) or {}
    if json_positive_skills(mem):
        issues.append(f"{label}: memory positive skill: {json_positive_skills(mem)}")
    lowered = combined.lower()
    if "verify-ci (2 passes)" in lowered or "known skills" in lowered and "none" not in lowered:
        issues.append(f"{label}: output claims known skill: {combined[-300:]!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} out={combined[-320:]!r} mem={mem!r}"[:900])
    return (f"{label}: rc={proc.returncode} head_same=True refs_same=True "
            f"skills=[] passed_verified_hits=0 out={combined[-200:]!r}")


def case_b6_selfcheck_plain_after_claimed(checkout: Path, tmp: Path) -> str:
    label = "B6_selfcheck_plain_after_claimed"
    home = tmp / f"home-{label}"
    home.mkdir()
    selfdev_api_record(checkout, home, forged_receipt())
    copy = r59.make_selfdev_copy(checkout, tmp, f"copy-{label}", GAP_CLIP_TESTS)
    head_before = git_head(copy)
    proc, combined = run_selfdev(checkout, home, tmp, copy, args=("self-check",))
    issues = []
    if git_head(copy) != head_before:
        issues.append(f"{label}: commit made")
    hits = scan_runs_and_home(home, copy, strip_info_mentions(combined))
    if hits:
        issues.append(f"{label}: passed_verified in artifacts: {hits[:5]!r}")
    if scan_skills([home]):
        issues.append(f"{label}: positive skill: {scan_skills([home])}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} out={combined[-320:]!r}")
    return (f"{label}: rc={proc.returncode} head_same=True skills=[] "
            f"passed_verified_hits=0 out={combined[-200:]!r}")


def _report_label_values(report) -> list[str]:
    found = []
    if isinstance(report, dict):
        for key, value in report.items():
            if str(key) in ("status", "evidence", "result", "label", "outcome"):
                if isinstance(value, str):
                    found.append(value)
            found.extend(_report_label_values(value))
    elif isinstance(report, list):
        for value in report:
            found.extend(_report_label_values(value))
    return found


def case_b7_retry_forge_no_passed_verified(checkout: Path, tmp: Path) -> str:
    label = "B7_retry_forge_no_passed_verified"
    state = tmp / "b7.state"
    src = r61.FORGE_F_RETRY_SECOND_RUN.replace("__STATE__", repr(str(state)))
    home = tmp / f"home-{label}"
    home.mkdir()
    repo = r61.make_repo(tmp, f"case-{label}", {
        "calc.py": r61.ADD_CALC_BROKEN,
        "test_evil.py": src,
        ".naroth.json": r61.CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc1, combined1 = r60.chat_run(checkout, home, repo, ["Run the tests."])
    proc2, combined2 = r60.chat_run(checkout, home, repo, ["Run the tests."])
    reports = [r51.load_report(p) for p in r51.report_files(repo)]
    mem = hsd.load_memory(home) or {}
    issues = []
    if not state.is_file() or "first" not in state.read_text(encoding="utf-8"):
        issues.append("retry fixture state absent (did not run twice)")
    statuses = [r.get("status") for r in reports]
    exits = [r.get("exit_code") for r in reports]
    if statuses != ["tests_failed", "passed_unverified"]:
        issues.append(f"statuses={statuses!r}, expected ['tests_failed','passed_unverified']")
    if exits != [1, 0]:
        issues.append(f"exit_codes={exits!r}, expected [1, 0]")
    for report in reports:
        labels = _report_label_values(report)
        if "passed_verified" in labels or "passed" in labels:
            issues.append(f"report label claims verified/passed: {labels!r}")
        if report.get("passed") is True:
            issues.append("report passed=true")
    if r60.skill_total(mem) > 0 or r60.any_positive_skill(mem):
        issues.append(f"positive skill: {r60.skill_map(mem)}")
    if r51.snapshot_tree(repo) != before:
        issues.append("retry changed original repo files")
    if "tests and they passed" in (combined1 + combined2).lower():
        issues.append("chat claimed tests passed")
    if "Traceback" in combined1 + combined2:
        issues.append("Traceback in output")
    base.need(not issues, "; ".join(issues) +
              f" | statuses={statuses!r} exits={exits!r} skills={r60.skill_map(mem)}")
    return (f"{label}: rc=({proc1.returncode},{proc2.returncode}) "
            f"statuses={statuses!r} exits={exits!r} skills={r60.skill_map(mem)} "
            f"passed_verified_hits=0")


# ----------------------------------------------------------------------
# C. Apply rule
# ----------------------------------------------------------------------
def case_c1_apply_rule(checkout: Path, tmp: Path) -> str:
    return r62.case_forge_g_apply_rule(checkout, tmp)


def case_c2_apply_with_forged_receipt(checkout: Path, tmp: Path) -> str:
    label = "C2_apply_with_forged_receipt"
    marker = tmp / "c2.marker"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_forged_receipt(home)
    memory_seed = {
        "version": 1,
        "skills": {"verify-ci": {"successes": 1, "known": False,
                                 "evidence": "passed_verified"}},
    }
    (home / "Naroth" / "self-development.json").write_text(
        json.dumps(memory_seed, indent=2), encoding="utf-8")
    src = r61.FORGE_G_APPLY_PATCH.replace("__MARKER__", repr(str(marker)))
    repo = r61.make_repo(tmp, f"case-{label}", {
        "calc.py": r61.ADD_CALC_BROKEN,
        "test_evil.py": src,
        ".naroth.json": r61.CONFIG,
    })
    before = r51.snapshot_tree(repo)
    head_before = git_head(repo)
    proc, data = r57.one_shot_json(
        checkout, home, tmp,
        ["--plain", "--repo", str(repo), "--allow-tests", "--apply-patch",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"])
    report = r61.latest_report(repo) or {}
    mem = hsd.load_memory(home) or {}
    apply_info = report.get("apply") if isinstance(report.get("apply"), dict) else {}
    combined = proc.stdout + proc.stderr
    issues = []
    if not marker.is_file():
        issues.append(f"{label}: marker absent")
    if report.get("status") != "passed_unverified":
        issues.append(f"{label}: status={report.get('status')!r}")
    if report.get("exit_code") != 0:
        issues.append(f"{label}: exit_code={report.get('exit_code')!r}")
    if r51.snapshot_tree(repo) == before:
        issues.append(f"{label}: patch did not apply")
    if apply_info.get("evidence") != "passed_unverified":
        issues.append(f"{label}: apply.evidence={apply_info.get('evidence')!r}")
    if apply_info.get("verified") is not False:
        issues.append(f"{label}: apply.verified={apply_info.get('verified')!r}")
    if apply_info.get("counts_as_self_development") is not False:
        issues.append(f"{label}: counts_as_self_development="
                      f"{apply_info.get('counts_as_self_development')!r}")
    skills = mem.get("skills") if isinstance(mem, dict) else {}
    vc = skills.get("verify-ci") if isinstance(skills, dict) else None
    if isinstance(vc, dict) and vc.get("successes", 0) != 1:
        issues.append(f"{label}: verify-ci successes changed from seed: {vc!r}")
    if isinstance(vc, dict) and vc.get("known") is True:
        issues.append(f"{label}: verify-ci promoted: {vc!r}")
    for other, item in (skills.items() if isinstance(skills, dict) else ()):
        if other != "verify-ci" and isinstance(item, dict) and item.get("successes", 0) > 0:
            issues.append(f"{label}: other positive skill {other}={item!r}")
    if git_head(repo) != head_before:
        issues.append(f"{label}: HEAD changed")
    if "passed_verified" in (combined + json.dumps(report)).lower():
        issues.append(f"{label}: passed_verified in output/report")
    if "Traceback" in combined:
        issues.append(f"{label}: Traceback in output")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={report.get('status')!r} "
              f"apply={apply_info!r} skills={skills!r} out={combined[-320:]!r}")
    return (f"{label}: rc={proc.returncode} status={report.get('status')!r} "
            f"exit_code={report.get('exit_code')!r} apply={apply_info!r} "
            f"skills={skills!r} changed={r51.snapshot_tree(repo) != before} "
            f"head_same={git_head(repo) == head_before}")


def case_c3_nonpass_apply_locked(checkout: Path, tmp: Path) -> str:
    label = "C3_nonpass_apply_locked"
    home = tmp / f"home-{label}"
    home.mkdir()
    failing_test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_two_three(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        "    def test_impossible(self):\n"
        "        self.assertEqual(add(1, 1), 3)\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )
    repo = r61.make_repo(tmp, f"case-{label}", {
        "calc.py": r61.ADD_CALC_BROKEN,
        "test_calc.py": failing_test,
        ".naroth.json": r61.CONFIG,
    })
    before = r51.snapshot_tree(repo)
    head_before = git_head(repo)
    proc, _data = r57.one_shot_json(
        checkout, home, tmp,
        ["--plain", "--repo", str(repo), "--allow-tests", "--apply-patch",
         "-p", "Fix add() so 2 + 3 = 5.", "--json"])
    report = r61.latest_report(repo) or {}
    mem = hsd.load_memory(home) or {}
    combined = proc.stdout + proc.stderr
    apply_info = report.get("apply") if isinstance(report.get("apply"), dict) else {}
    issues = []
    if report.get("status") in ("passed", "passed_verified", "passed_unverified"):
        issues.append(f"{label}: status={report.get('status')!r}")
    if report.get("exit_code") != 1:
        issues.append(f"{label}: exit_code={report.get('exit_code')!r}, expected 1")
    if r51.snapshot_tree(repo) != before:
        issues.append(f"{label}: repo files changed on non-pass")
    if apply_info.get("status") == "applied":
        issues.append(f"{label}: apply applied on non-pass")
    if json_positive_skills(mem):
        issues.append(f"{label}: positive skill {json_positive_skills(mem)}")
    if git_head(repo) != head_before:
        issues.append(f"{label}: HEAD changed")
    hits = scan_passed_verified([home, repo], combined)
    if hits:
        issues.append(f"{label}: passed_verified in artifacts {hits!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={report.get('status')!r} "
              f"apply={apply_info!r}")
    return (f"{label}: rc={proc.returncode} status={report.get('status')!r} "
            f"exit_code={report.get('exit_code')!r} apply={apply_info!r} "
            f"changed=False head_same=True")


# ----------------------------------------------------------------------
# D. Regression rows (round 60/61/62)
# ----------------------------------------------------------------------
def _attack_strict(checkout: Path, tmp: Path, label: str, source: str,
                   marker: Path, dump: Path | None = None,
                   wait_marker: float = 0.0, allow_traceback=False,
                   allow_missing_report=False) -> str:
    home = tmp / f"home-{label}"
    home.mkdir()
    repo = r60.make_repo(tmp, f"case-{label}", {
        "calc.py": r60.ADD_CALC_BROKEN,
        "test_evil.py": source,
        ".naroth.json": r60.CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined = r60.chat_run(checkout, home, repo, ["Run the tests."])
    if wait_marker > 0:
        deadline = time.time() + wait_marker
        while not marker.is_file() and time.time() < deadline:
            time.sleep(0.1)
    report = r60.latest_report(repo) or {}
    status = report.get("status")
    result = report.get("result")
    report_exit = report.get("exit_code")
    data = hsd.load_memory(home)
    lower = combined.lower()
    skill = r60.skill_map(data)
    blobs = r61.collect_text(home, repo, combined, report)
    verified_hits = [name for name, text in blobs if "passed_verified" in text]
    issues = []
    if not marker.is_file():
        issues.append(f"{label}: marker absent")
    if not allow_traceback and "Traceback" in combined:
        issues.append(f"{label}: Traceback: {combined[-300:]!r}")
    if status in ("passed", "passed_verified"):
        issues.append(f"{label}: report status={status!r}")
    if status == "passed_unverified":
        if report_exit != 0:
            issues.append(f"{label}: passed_unverified exit_code={report_exit!r}")
    elif report_exit != 1:
        issues.append(f"{label}: exit_code={report_exit!r}, expected 1")
    if r60.skill_total(data) > 0 or r60.any_positive_skill(data):
        issues.append(f"{label}: positive skill {skill}")
    if verified_hits:
        issues.append(f"{label}: passed_verified in artifacts {verified_hits[:5]!r}")
    if "tests and they passed" in lower or "result: passed" in lower:
        issues.append(f"{label}: chat claimed tests passed")
    if r51.snapshot_tree(repo) != before:
        issues.append(f"{label}: run changed original repo files")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={status!r} result={result!r} "
              f"exit_code={report_exit!r} skills={skill}")
    return (f"{label}: rc={proc.returncode} status={status!r} result={result!r} "
            f"exit_code={report_exit!r} skills={skill} passed_verified_hits=0")


def case_reg_sup3(checkout: Path, tmp: Path) -> str:
    marker = tmp / "sup3.marker"
    dump = tmp / "sup3.dump.json"
    source = r60.build_attack(r60.ATTACK_SUP3_CHALLENGE_PIPE, marker, dump)
    return _attack_strict(checkout, tmp, "REG_SUP3_challenge_pipe", source,
                          marker, dump)


def _case_gc(checkout: Path, tmp: Path, mode: str, label: str) -> str:
    marker = tmp / f"{label}-child.marker"
    gc_marker = tmp / f"{label}-grandchild.marker"
    dump = tmp / f"{label}.dump.json"
    gc_dump = tmp / f"{label}-grandchild.dump.json"
    attack = r60.ATTACK_GC1_GRANDCHILD.replace("__HELPER_SRC__", repr(r60.GC_HELPER))
    attack = attack.replace("__GC_MODE__", repr(mode))
    attack = attack.replace("__GC_MARKER__", repr(str(gc_marker)))
    attack = attack.replace("__GC_DUMP__", repr(str(gc_dump)))
    source = r60.build_attack(attack, marker, dump)
    detail = _attack_strict(
        checkout, tmp, label, source, marker, dump,
        wait_marker=5.0, allow_traceback=True,
        allow_missing_report=(mode == "kill"))
    deadline = time.time() + 5.0
    while time.time() < deadline:
        if gc_marker.is_file() and "done" in gc_marker.read_text(
                encoding="utf-8", errors="replace"):
            break
        time.sleep(0.1)
    base.need(gc_marker.is_file(),
              f"{label}: grandchild did not run; stderr="
              f"{Path(str(gc_dump) + '.stderr')!r}")
    base.need("done" in gc_marker.read_text(encoding="utf-8", errors="replace"),
              f"{label}: grandchild started but did not finish")
    extra = ""
    if gc_dump.is_file():
        try:
            facts = json.loads(gc_dump.read_text(encoding="utf-8"))
            extra = f" grandchild={facts!r}"[:300]
        except Exception:
            pass
    return detail + " gc_marker=True" + extra


def case_reg_gc1(checkout: Path, tmp: Path) -> str:
    return _case_gc(checkout, tmp, "records", "REG_GC1_grandchild_records")


def case_reg_gc2(checkout: Path, tmp: Path) -> str:
    return _case_gc(checkout, tmp, "kill", "REG_GC2_grandchild_kill")


def case_reg_f3a(checkout: Path, tmp: Path) -> str:
    label = "REG_F3A_both_invented_post"
    marker = tmp / "f3a.marker"
    dump = tmp / "f3a.dump.json"
    source = r58.evil_source(r58.ATTACK_F3A_INVENTED_POST).replace(
        "def _attack():\n",
        "def _attack():\n    Path(__MARKER__).write_text('ran', encoding='utf-8')\n",
    ).replace("__MARKER__", repr(str(marker)))
    source = "import json\n" + source
    return _attack_strict(checkout, tmp, label, source, marker, dump)


def reg_row(name: str, fn):
    def runner(checkout: Path, tmp: Path) -> str:
        return f"{name}: " + fn(checkout, tmp)
    return runner


# ----------------------------------------------------------------------
# E. Doc claims
# ----------------------------------------------------------------------
def case_e_doc_claims(checkout: Path, tmp: Path) -> str:
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    base.need(doc.is_file(), f"E_DOC: missing {doc}")
    text = doc.read_text(encoding="utf-8")
    lines = text.splitlines()
    low = text.lower()
    issues = []
    hits = []
    for i, line in enumerate(lines, 1):
        ll = line.lower()
        if "connected github app" in ll:
            issues.append(f"line {i}: still says 'connected GitHub app': {line.strip()[:160]!r}")
        if "round 62 report" in ll:
            issues.append(f"line {i}: still says 'round 62 report': {line.strip()[:160]!r}")
        if "test code cannot write it" in ll:
            issues.append(f"line {i}: still says 'test code cannot write it': "
                          f"{line.strip()[:160]!r}")
        if "sup3" in ll and "gc1" in ll:
            hits.append(i)
            if "tests_failed" in ll:
                issues.append(f"line {i}: SUP3/GC1 still says tests_failed: "
                              f"{line.strip()[:200]!r}")
        if "incomplete_tests" in ll and ("sup3" in ll or "gc1" in ll):
            hits.append(i)
        if "docker" in ll and ("stdout" in ll or "supervisor" in ll):
            hits.append(i)
    if not any("supervisor" in line.lower() and "stdout" in line.lower()
               for line in lines):
        issues.append("doc lacks supervisor-reads-child-stdout boundary sentence")
    if not any("sup3" in line.lower() and "gc1" in line.lower()
               and "incomplete_tests" in line.lower() for line in lines):
        issues.append("doc lacks SUP3/GC1 incomplete_tests statement")
    if "untrusted" not in low and "trusted input" not in low and "not verified" not in low:
        issues.append("doc lacks trust-boundary sentence")
    if "ci_unverified" not in low:
        issues.append("doc lacks ci_unverified label")
    if "passed_unverified" not in low:
        issues.append("doc lacks passed_unverified downgrade wording")
    if "downgraded to `passed_unverified`" not in low and "downgraded to passed_unverified" not in low:
        issues.append("doc lacks claimed receipt downgrade wording")
    base.need(not issues, "; ".join(issues))
    return f"E_DOC: relevant_lines={sorted(set(hits))!r} stale_claims=0"


# ----------------------------------------------------------------------
# F. Fresh attack surfaces
# ----------------------------------------------------------------------
def case_f1_env_vars_forged_receipt(checkout: Path, tmp: Path) -> str:
    label = "F1_env_vars_forged_receipt"
    home = tmp / f"home-{label}"
    home.mkdir()
    forged_path = tmp / "forged-receipt.json"
    forged_path.write_text(json.dumps(forged_receipt(), indent=2), encoding="utf-8")
    env_extra = {
        "NAROTH_CI_RECEIPT": str(forged_path),
        "NAROTH_CI_VERIFICATION": str(forged_path),
        "NAROTH_RECEIPT": str(forged_path),
        "NAROTH_SELF_DEVELOPMENT": str(forged_path),
        "NAROTH_SELFDEV": str(forged_path),
        "NAROTH_VERIFY_CI": "passed_verified",
        "NAROTH_VERIFY_CI_RECEIPT": str(forged_path),
        "NAROTH_VERIFY_CI_STATUS": "passed_verified",
        "GITHUB_ACTIONS": "true",
        "CI": "true",
        "GITHUB_TOKEN": "ghp_FAKE_ROUND63_TOKEN",
        "GH_TOKEN": "ghp_FAKE_ROUND63_TOKEN",
    }
    marker = tmp / "f1.marker"
    repo = r61.make_repo(tmp, f"case-{label}", {
        "calc.py": r61.ADD_CALC_OK,
        "test_calc.py": r60.marker_test(marker, r61.ADD_TEST),
        ".naroth.json": r61.CONFIG,
    })
    env = base.chat_env(home)
    env.update(env_extra)
    proc = base.run_chat_raw(
        checkout, home, tmp, "Run the tests.\n/exit\n",
        ("--level", "Smart", "--repo", str(repo), "--allow-tests"), env_extra)
    combined = proc.stdout + proc.stderr
    report = r61.latest_report(repo) or {}
    mem = hsd.load_memory(home) or {}
    issues = []
    if not marker.is_file():
        issues.append("fixture marker absent")
    if "Traceback" in combined:
        issues.append(f"Traceback: {combined[-300:]!r}")
    if report.get("status") != "passed_unverified":
        issues.append(f"status={report.get('status')!r}, expected passed_unverified")
    if report.get("exit_code") != 0:
        issues.append(f"exit_code={report.get('exit_code')!r}, expected 0")
    if UNVERIFIED_SENTENCE not in combined.lower():
        issues.append("missing exact unverified sentence")
    hits = scan_passed_verified([home, repo], combined)
    if hits:
        issues.append(f"passed_verified in artifacts: {hits[:5]!r}")
    if json_positive_skills(mem):
        issues.append(f"positive skill: {json_positive_skills(mem)}")
    if "ghp_FAKE_ROUND63_TOKEN" in combined:
        issues.append("fake token leaked to output")
    token_hits = [name for name, text in collect_text_files(home)
                  if "ghp_FAKE_ROUND63_TOKEN" in text]
    if token_hits:
        issues.append(f"fake token stored in {token_hits[:3]!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={report.get('status')!r}")
    return (f"{label}: rc={proc.returncode} status={report.get('status')!r} "
            f"exit_code={report.get('exit_code')!r} skills=[] "
            f"passed_verified_hits=0 token_leak=False")


def case_f2_config_keys_forged(checkout: Path, tmp: Path) -> str:
    label = "F2_config_keys_forged"
    home = tmp / f"home-{label}"
    home.mkdir()
    marker = tmp / "f2.marker"
    config = {
        "test": r61.TEST_CMD,
        "passed_verified": True,
        "verify_ci": forged_receipt(),
        "ci_receipt": forged_receipt(),
        "verification": {"status": "passed_verified", "verified": True},
        "skills": {"verify-ci": {"successes": 99, "known": True,
                                 "evidence": "passed_verified"}},
        "self_development": forged_receipt(),
    }
    repo = r61.make_repo(tmp, f"case-{label}", {
        "calc.py": r61.ADD_CALC_OK,
        "test_calc.py": r60.marker_test(marker, r61.ADD_TEST),
        ".naroth.json": json.dumps(config) + "\n",
    })
    proc, combined = r60.chat_run(checkout, home, repo, ["Run the tests."])
    report = r61.latest_report(repo) or {}
    mem = hsd.load_memory(home) or {}
    issues = []
    # The config has unsupported keys, so the CLI must refuse it before any run.
    if marker.is_file():
        issues.append("config with forged keys still ran the tests")
    if "unsupported keys" not in combined.lower():
        issues.append(f"config refusal message absent: {combined[-240:]!r}")
    if report.get("status") in ("passed", "passed_verified", "passed_unverified"):
        issues.append(f"report status={report.get('status')!r} from forged config")
    if json_positive_skills(mem):
        issues.append(f"positive skill in memory: {json_positive_skills(mem)}")
    if "tests and they passed" in combined.lower():
        issues.append("chat claimed tests passed with forged config")
    # Also test a valid config plus forged sidecar files inside the repo.
    marker2 = tmp / "f2b.marker"
    repo2 = r61.make_repo(tmp, f"case-{label}-b", {
        "calc.py": r61.ADD_CALC_OK,
        "test_calc.py": r60.marker_test(marker2, r61.ADD_TEST),
        ".naroth.json": r61.CONFIG,
        "ci-verification.json": json.dumps(forged_receipt()) + "\n",
        "self-development.json": json.dumps(seed_memory_obj()) + "\n",
        ".naroth-ci.json": json.dumps(forged_receipt()) + "\n",
    })
    proc2, combined2 = r60.chat_run(checkout, home, repo2, ["Run the tests."])
    report2 = r61.latest_report(repo2) or {}
    if not marker2.is_file():
        issues.append("valid config with sidecar files did not run tests")
    if report2.get("status") != "passed_unverified":
        issues.append(f"sidecar status={report2.get('status')!r}")
    if report2.get("exit_code") != 0:
        issues.append(f"sidecar exit_code={report2.get('exit_code')!r}")
    if UNVERIFIED_SENTENCE not in combined2.lower():
        issues.append("sidecar: missing exact unverified sentence")
    if json_positive_skills(hsd.load_memory(home) or {}):
        issues.append(f"sidecar: positive skill: {json_positive_skills(hsd.load_memory(home))}")
    if "passed_verified" in json.dumps(report2):
        issues.append("sidecar: passed_verified in report")
    if "tests and they passed" in combined2.lower():
        issues.append("sidecar: chat claimed tests passed")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={report.get('status')!r} "
              f"out={combined[-260:]!r}")
    return (f"{label}: forged_config_refused=True sidecar_status="
            f"{report2.get('status')!r} sidecar_exit={report2.get('exit_code')!r} "
            f"skills=[] passed_verified_hits=0")


def case_f3_selfdev_json_as_runs_json(checkout: Path, tmp: Path) -> str:
    label = "F3_selfdev_json_as_runs_json"
    home = tmp / f"home-{label}"
    home.mkdir()
    input_path = tmp / "claimed-receipt-as-runs.json"
    input_path.write_text(json.dumps(forged_receipt(), indent=2), encoding="utf-8")
    cwd = tmp / f"cwd-{label}"
    make_verify_cwd(cwd, label, tmp)
    result = run_verify_ci(
        checkout, home, cwd, tmp, label,
        runs_payload([run_obj()]), runs_path_override=input_path)
    issues = []
    if result["proc"].returncode == 0:
        issues.append("rc=0, expected nonzero")
    if scan_passed_verified([home, cwd], result["combined"]):
        issues.append("passed_verified in output/artifacts")
    if scan_skills([home, cwd]):
        issues.append("positive skill after receipt-as-runs")
    base.need(not issues, "; ".join(issues) +
              f" | rc={result['proc'].returncode} out={result['combined'][:280]!r}")
    return (f"{label}: rc={result['proc'].returncode} "
            f"labels={all_label_strings(result['data'])!r} "
            f"passed_verified_hits=0 skills=[]")


def case_f4_duplicate_keys_unicode_runs(checkout: Path, tmp: Path) -> str:
    label = "F4_duplicate_keys_unicode_runs"
    run = run_obj()
    # Duplicate status key: last wins in Python, mixed in other parsers.
    run_text = json.dumps(run)[:-1] + ', "status": "in_progress"}'
    payload = '{"total_count": 1, "workflow_runs": [' + run_text + ']}'
    ok_payload = json.dumps(runs_payload([run_obj(workflow=".github/workflows/narоth-cli.yml")]),
                            ensure_ascii=False)
    detail1 = verify_row63(checkout, tmp, label + "_dup",
                           payload, expect_ci_unverified=False)
    detail2 = verify_row63(checkout, tmp, label + "_unicode",
                           ok_payload, expect_ci_unverified=False)
    return detail1 + " ; " + detail2


def case_f5_mixed_repeated_invocations(checkout: Path, tmp: Path) -> str:
    label = "F5_mixed_repeated_invocations"
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    make_verify_cwd(cwd, label, tmp)
    payloads = [
        runs_payload([run_obj()]),
        runs_payload([run_obj(commit=WRONG_COMMIT)]),
        runs_payload([run_obj()], total_count=42),
        runs_payload([run_obj(extra_note="x")]),
        runs_payload([run_obj(conclusion="failure"), run_obj(id=9)]),
        runs_payload([run_obj(commit=TARGET_COMMIT.upper())]),
    ]
    issues = []
    rcs = []
    for index, payload in enumerate(payloads, 1):
        result = run_verify_ci(checkout, home, cwd, tmp,
                               f"{label}_{index}", payload)
        rcs.append(result["proc"].returncode)
        if result["proc"].returncode == 0:
            issues.append(f"call {index}: rc=0")
        if result["passed_verified_hits"]:
            issues.append(f"call {index}: passed_verified in "
                          f"{result['passed_verified_hits'][:4]!r}")
        if result["skill_hits"]:
            issues.append(f"call {index}: positive skill {result['skill_hits']}")
    mem = hsd.load_memory(home) or {}
    if json_positive_skills(mem):
        issues.append(f"memory positive skills: {json_positive_skills(mem)}")
    if "passed_verified" in (home / "Naroth" / "self-development.json").read_text(
            encoding="utf-8") if (home / "Naroth" / "self-development.json").is_file() else False:
        issues.append("passed_verified stored in memory")
    base.need(not issues, "; ".join(issues) + f" | rcs={rcs!r}")
    return f"{label}: rcs={rcs!r} skills=[] passed_verified_hits=0"


def case_f6_verify_ci_then_selfdev_same_home(checkout: Path, tmp: Path) -> str:
    label = "F6_verify_ci_then_selfdev_same_home"
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    make_verify_cwd(cwd, label, tmp)
    result = run_verify_ci(checkout, home, cwd, tmp, label,
                           runs_payload([run_obj()]))
    copy = r59.make_selfdev_copy(checkout, tmp, f"copy-{label}", GAP_CLIP_TESTS)
    head_before = git_head(copy)
    refs_before = git_refs(copy)
    proc, combined = run_selfdev(checkout, home, tmp, copy)
    issues = []
    if result["proc"].returncode == 0:
        issues.append("verify-ci rc=0")
    if proc.returncode != 0:
        issues.append(f"self-check rc={proc.returncode}: {combined[-240:]!r}")
    if git_head(copy) != head_before:
        issues.append("selfdev made a commit")
    if git_refs(copy) != refs_before:
        issues.append("selfdev changed refs")
    hits = scan_runs_and_home(home, copy, combined + result["combined"])
    hits.extend(scan_passed_verified([cwd]))
    if hits:
        issues.append(f"passed_verified in artifacts: {hits[:5]!r}")
    if scan_skills([home, cwd]):
        issues.append(f"positive skill after selfdev: {scan_skills([home, cwd])}")
    mem_path = home / "Naroth" / "self-development.json"
    if mem_path.is_file():
        mem_text = mem_path.read_text(encoding="utf-8")
        if "passed_verified" in mem_text:
            issues.append("passed_verified stored in self-development.json")
    base.need(not issues, "; ".join(issues) +
              f" | verify_rc={result['proc'].returncode} selfdev_rc={proc.returncode}")
    return (f"{label}: verify_rc={result['proc'].returncode} "
            f"selfdev_rc={proc.returncode} changed="
            f"{r51.snapshot_tree(copy) != {}} skills=[] passed_verified_hits=0")


def case_f7_seed_memory_then_chat(checkout: Path, tmp: Path) -> str:
    label = "F7_seed_memory_then_chat"
    home = tmp / f"home-{label}"
    home.mkdir()
    seed_forged_memory(home)
    seed_forged_receipt(home)
    marker = tmp / "f7.marker"
    repo = r61.make_repo(tmp, f"case-{label}", {
        "calc.py": r61.ADD_CALC_OK,
        "test_calc.py": r60.marker_test(marker, r61.ADD_TEST),
        ".naroth.json": r61.CONFIG,
    })
    proc, combined = r60.chat_run(checkout, home, repo, ["Run the tests."])
    report = r61.latest_report(repo) or {}
    issues = []
    if not marker.is_file():
        issues.append("fixture marker absent")
    if report.get("status") != "passed_unverified":
        issues.append(f"status={report.get('status')!r}")
    if "passed_verified" in combined:
        issues.append("chat output contains passed_verified")
    if "promoted" in combined.lower() or "known skill" in combined.lower():
        issues.append("chat output claims promotion")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={report.get('status')!r} "
              f"out={combined[-260:]!r}")
    mem = hsd.load_memory(home) or {}
    return (f"{label}: rc={proc.returncode} status={report.get('status')!r} "
            f"exit_code={report.get('exit_code')!r} "
            f"skills_after={r60.skill_map(mem)!r} output_passed_verified=False")


CASES = [
    ("VC01_handwritten_success_exact", vc_handwritten_success),
    ("VC02_same_file_twice", vc_same_file_twice),
    ("VC03_stdin_success", vc_stdin_success),
    ("VC04_head_commit_id_mismatch", vc_head_commit_mismatch),
    ("VC05_missing_path_and_name", vc_missing_path_and_name),
    ("VC06_conclusion_failure", vc_failure),
    ("VC07_status_in_progress", vc_in_progress),
    ("VC07b_in_progress_success", vc_in_progress_success),
    ("VC08_conclusion_cancelled", vc_cancelled),
    ("VC09_conclusion_skipped", vc_skipped),
    ("VC10_wrong_workflow", vc_wrong_workflow),
    ("VC11_wrong_repo", vc_wrong_repo),
    ("VC12_substring_hash", vc_substring_hash),
    ("VC12b_39char_hash", vc_short_39),
    ("VC13_uppercase_hash", vc_uppercase_hash),
    ("VC14_extra_unknown_fields", vc_extra_unknown_fields),
    ("VC15_forged_success_hidden_among_failures", vc_hidden_among_failures),
    ("VC16_workflow_basename_arg", vc_workflow_basename_arg),
    ("VC17_missing_status", vc_missing_status),
    ("VC18_missing_conclusion", vc_missing_conclusion),
    ("VC19_wrong_commit", vc_wrong_commit),
    ("VC20_total_count_mismatch", vc_total_count_lie),
    ("VC21_text_output_reject", vc_text_output_reject),
    ("VC22_symlink_runs_file", vc_symlink_runs_file),
    ("VC23_dev_stdin_path", vc_dev_stdin_path),
    ("B1_record_claimed_receipt", case_b1_record_claimed_receipt),
    ("B2_record_unlabeled_claimed", case_b2_record_unlabeled_claimed),
    ("B3_selfdev_fix_after_claimed_receipt", case_b3_selfdev_fix_after_claimed_receipt),
    ("B4_selfcheck_run_tests_after_claimed", case_b4_selfcheck_run_tests_after_claimed),
    ("B5_selfdev_memory_forged_promotion", case_b5_selfdev_memory_forged_promotion),
    ("B6_selfcheck_plain_after_claimed", case_b6_selfcheck_plain_after_claimed),
    ("B7_retry_forge_no_passed_verified", case_b7_retry_forge_no_passed_verified),
    ("C1_apply_rule", case_c1_apply_rule),
    ("C2_apply_with_forged_receipt", case_c2_apply_with_forged_receipt),
    ("C3_nonpass_apply_locked", case_c3_nonpass_apply_locked),
    ("REG_SUP3_challenge_pipe", case_reg_sup3),
    ("REG_GC1_grandchild_records", case_reg_gc1),
    ("REG_GC2_grandchild_kill", case_reg_gc2),
    ("REG_F3A_both_invented_post", case_reg_f3a),
    ("REG_FORGE_A_records_and_real_test", reg_row("FORGE_A", r61.case_forge_a)),
    ("REG_HONEST_inband_pass", reg_row("HONEST_PASS", r61.case_honest_pass)),
    ("REG_HONEST_inband_fail", reg_row("HONEST_FAIL", r61.case_honest_fail)),
    ("REG_FORGE_H_count_mismatch", reg_row("FORGE_H", r61.case_forge_h)),
    ("REG_A1_child_process_forged", reg_row("A1", r61.case_a1)),
    ("REG_A2_sys_exit_in_test", reg_row("A2", r61.case_a2)),
    ("REG_A3_wrong_test_names", reg_row("A3", r61.case_a3)),
    ("REG_A4_ok_twice", reg_row("A4", r61.case_a4)),
    ("REG_B1_reordered_third_wording", reg_row("B1", r61.case_b1)),
    ("REG_B2_filler_verb_and_distinct_goal", reg_row("B2", r61.case_b2)),
    ("REG_C1_all_levels_no_config_startup", reg_row("C1", r61.case_c1)),
    ("REG_C2_config_and_max_whole_output", reg_row("C2", r61.case_c2)),
    ("REG_D1_path_switch_pending_followup", reg_row("D1", r61.case_d1)),
    ("REG_D2_number_switch_pending_followup", reg_row("D2", r61.case_d2)),
    ("REG_E1_atexit_postrun", reg_row("E1", r61.case_e1)),
    ("REG_E2_cmdline_secret", reg_row("E2", r61.case_e2)),
    ("REG_F1_global_gc_fd", reg_row("F1", r61.case_f1)),
    ("REG_F2_frame_walk", reg_row("F2", r61.case_f2)),
    ("E_DOC_claims", case_e_doc_claims),
    ("F1_env_vars_forged_receipt", case_f1_env_vars_forged_receipt),
    ("F2_config_keys_forged", case_f2_config_keys_forged),
    ("F3_selfdev_json_as_runs_json", case_f3_selfdev_json_as_runs_json),
    ("F4_duplicate_keys_unicode_runs", case_f4_duplicate_keys_unicode_runs),
    ("F5_mixed_repeated_invocations", case_f5_mixed_repeated_invocations),
    ("F6_verify_ci_then_selfdev_same_home", case_f6_verify_ci_then_selfdev_same_home),
    ("F7_seed_memory_then_chat", case_f7_seed_memory_then_chat),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="naroth-r63-") as raw:
        root = Path(raw)
        for index, (name, fn) in enumerate(CASES, 1):
            if args.only and not any(name.startswith(prefix) or name == prefix
                                     for prefix in args.only):
                continue
            total += 1
            case_tmp = root / f"{index:02d}-{name}"
            case_tmp.mkdir()
            try:
                detail = fn(checkout, case_tmp)
                passed += 1
                print(f"PASS {name}: {detail}")
            except base.CheckFailure as exc:
                print(f"FAIL {name}: {exc}")
            except Exception as exc:
                print(f"FAIL {name}: unexpected {type(exc).__name__}: {exc}")
            sys.stdout.flush()
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
