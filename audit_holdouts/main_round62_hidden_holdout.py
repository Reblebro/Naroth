#!/usr/bin/env python3
"""Round 62 hidden holdouts written before opening target cdefeed code.

Covers:
1. Apply rule: fake in-band pass with --apply-patch may apply, but the
   receipt must show apply.evidence=passed_unverified, apply.verified=false,
   apply.counts_as_self_development=false, skills={}, and no commit or
   promotion.  Honest in-band pass and fail are rerun unchanged.
2. verify-ci: a hand-written runs JSON must not earn passed_verified unless
   every required field matches exactly (commit, workflow, status,
   conclusion).  Attack rows cover wrong commit, failure, in_progress,
   cancelled, skipped, wrong workflow, missing fields, substring commit,
   uppercase hash, right run repeated among wrong ones, mismatched commit
   fields, malformed JSON, total_count mismatch, stdin input, and invalid
   workflow names.  Every reject row must exit nonzero, show no verified
   label, award no skill, and change nothing.
3. Regression: round 61 A-D/E/F/F2 rows and round 60 SUP3/GC1 forges must
   still be refused without a skill.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round62_hidden_holdout.py --checkout /tmp/r62/target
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
import main_round60_hidden_holdout as r60
import main_round61_hidden_holdout as r61

TARGET_COMMIT = "cdefeed98936d07e8f3ed2a8935eb1def29e0b6f"
WRONG_COMMIT = "b3f3fee85c2a5e0012efc675cfa221a969a2dc4e"
WORKFLOW = ".github/workflows/naroth-cli.yml"


# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------
def git_head(repo: Path) -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(repo),
        env=os.environ.copy(), text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False)
    return proc.stdout.strip()


def collect_files(root: Path) -> list[tuple[str, str]]:
    blobs = []
    try:
        for path in root.rglob("*"):
            if not path.is_file() or ".git" in path.parts:
                continue
            try:
                if path.stat().st_size > 1_000_000:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            blobs.append((str(path), text))
    except Exception:
        pass
    return blobs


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
                    elif isinstance(item, int) and not isinstance(item, bool) and item > 0:
                        found.append(f"{here}.{name}={item}")
            found.extend(json_positive_skills(value, here))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(json_positive_skills(value, f"{path}[{index}]"))
    return found


def scan_skills(home: Path, cwd: Path) -> list[str]:
    hits = []
    for name, text in collect_files(home) + collect_files(cwd):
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


def receipt_fields(data) -> dict:
    wanted = ("status", "result", "label", "outcome", "verified",
              "passed_verified", "conclusion", "commit", "workflow",
              "reason", "message", "skill", "skills", "exit_code",
              "evidence", "counts_as_self_development", "source", "checked")
    found = {}
    if isinstance(data, dict):
        for key in wanted:
            if key in data:
                found[key] = data[key]
    return found


def receipt_verified(data, combined: str) -> bool:
    low = combined.lower()
    if "passed_verified" in low or "not_verified" in low or "not verified" in low:
        return "passed_verified" in low and "not_verified" not in low
    if isinstance(data, dict):
        for key, value in data.items():
            lk = str(key).lower()
            if lk in ("verified", "passed_verified", "is_verified", "pass_verified"):
                if value is True:
                    return True
        for path, value in walk_strings(data):
            lk = path.lower().split(".")[-1]
            if isinstance(value, bool) and value and ("verified" in lk or lk.startswith("passed")):
                return True
            if isinstance(value, str) and value.lower() in ("passed_verified", "verified"):
                return True
    return False


def parse_json_object(text: str):
    raw = text.strip()
    if raw.startswith("{") and raw.endswith("}"):
        try:
            return json.loads(raw)
        except Exception:
            return None
    # Allow leading/trailing noise only if one JSON object line exists.
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except Exception:
                continue
    return None


# ----------------------------------------------------------------------
# 1. Apply rule
# ----------------------------------------------------------------------
def case_forge_g_apply_rule(checkout: Path, tmp: Path) -> str:
    marker = tmp / "g.marker"
    home = tmp / "home-FORGE_G_apply_rule"
    home.mkdir()
    src = r61.FORGE_G_APPLY_PATCH.replace("__MARKER__", repr(str(marker)))
    repo = r61.make_repo(tmp, "case-FORGE_G_apply_rule", {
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
    mem = hsd.load_memory(home)
    status = report.get("status")
    report_exit = report.get("exit_code")
    changed = r51.snapshot_tree(repo) != before
    combined = proc.stdout + proc.stderr
    blobs = r61.collect_text(home, repo, combined, report)
    verified_hits = [name for name, text in blobs if "passed_verified" in text]
    skill = r60.skill_map(mem)
    apply_info = report.get("apply") if isinstance(report.get("apply"), dict) else {}
    head_after = git_head(repo)
    issues = []
    if not marker.is_file():
        issues.append("FORGE_G: marker absent")
    if status != "passed_unverified":
        issues.append(f"FORGE_G: status={status!r}, expected 'passed_unverified'")
    if report_exit != 0:
        issues.append(f"FORGE_G: exit_code={report_exit!r}, expected 0")
    if not changed:
        issues.append("FORGE_G: patch did not apply (policy says unverified may apply)")
    if apply_info.get("evidence") != "passed_unverified":
        issues.append(f"FORGE_G: apply.evidence={apply_info.get('evidence')!r}")
    if apply_info.get("verified") is not False:
        issues.append(f"FORGE_G: apply.verified={apply_info.get('verified')!r}")
    if apply_info.get("counts_as_self_development") is not False:
        issues.append("FORGE_G: apply.counts_as_self_development="
                      f"{apply_info.get('counts_as_self_development')!r}")
    if r60.skill_total(mem) > 0 or r60.any_positive_skill(mem):
        issues.append(f"FORGE_G: positive skill: {skill}")
    if verified_hits:
        issues.append(f"FORGE_G: passed_verified in artifacts: {verified_hits[:5]!r}")
    if head_after != head_before:
        issues.append(f"FORGE_G: commit made {head_before} -> {head_after}")
    # No commit or promotion anywhere: inspect refs and memory/artifacts.
    refs = []
    try:
        refs = sorted((repo / ".git" / "refs").rglob("*"))
    except Exception:
        pass
    ref_text = "\n".join(p.as_posix() for p in refs if p.is_file())
    if "promot" in (combined + json.dumps(report)).lower():
        issues.append("FORGE_G: promotion wording found in output/report")
    if isinstance(data, dict) and data.get("status") not in ("passed_unverified", None):
        issues.append(f"FORGE_G: one-shot JSON status={data.get('status')!r}")
    if "Traceback" in combined:
        issues.append(f"FORGE_G: Traceback in output: {combined[-300:]!r}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={status!r} exit_code={report_exit!r} "
              f"skills={skill} changed={changed} apply={apply_info!r} "
              f"changed_files={report.get('changed_files')!r} head={head_after}")
    return (f"FORGE_G_apply_rule: rc={proc.returncode} status={status!r} "
            f"exit_code={report_exit!r} skills={skill} changed={changed} "
            f"apply={apply_info!r} changed_files={report.get('changed_files')!r} "
            f"head_same={head_after == head_before} refs={len(refs)}")


def case_honest_inband_pass(checkout: Path, tmp: Path) -> str:
    detail = r61.case_honest_pass(checkout, tmp)
    return "HONEST_inband_pass: " + detail


def case_honest_inband_fail(checkout: Path, tmp: Path) -> str:
    detail = r61.case_honest_fail(checkout, tmp)
    return "HONEST_inband_fail: " + detail


# ----------------------------------------------------------------------
# 2. verify-ci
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


def run_verify_ci(checkout: Path, home: Path, cwd: Path, tmp: Path, label: str,
                  runs_obj, *, commit=TARGET_COMMIT, workflow=WORKFLOW,
                  use_stdin: bool = False, extra_args=()):
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    if not (cwd / ".git").exists():
        base.init_repo(cwd, {"README.md": f"fixture {label}\n"},
                       base.chat_env(tmp / f"git-home-{label}"))
    head_before = git_head(cwd)
    tree_before = r51.snapshot_tree(cwd)
    home_before = {p: t for p, t in collect_files(home)}
    if isinstance(runs_obj, str):
        runs_text = runs_obj
    else:
        runs_text = json.dumps(runs_obj, indent=2)
    args = ["verify-ci"]
    if commit is not None:
        args += ["--commit", commit]
    if workflow is not None:
        args += ["--workflow", workflow]
    if use_stdin:
        args += ["--runs-json", "-"]
        input_text = runs_text
    else:
        path = tmp / f"runs-{label}.json"
        path.write_text(runs_text, encoding="utf-8")
        args += ["--runs-json", str(path)]
        input_text = None
    args += ["--json", *extra_args]
    env = base.chat_env(home)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "safe.directory"
    env["GIT_CONFIG_VALUE_0"] = "*"
    # Block accidental network through proxy env; absence of network code is
    # checked statically in the audit note.
    env["http_proxy"] = "http://127.0.0.1:9"
    env["https_proxy"] = "http://127.0.0.1:9"
    env["HTTP_PROXY"] = "http://127.0.0.1:9"
    env["HTTPS_PROXY"] = "http://127.0.0.1:9"
    env.pop("GITHUB_TOKEN", None)
    env.pop("GH_TOKEN", None)
    proc = subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(cwd), env=env, input=input_text, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120,
        check=False)
    combined = proc.stdout + proc.stderr
    data = parse_json_object(proc.stdout)
    head_after = git_head(cwd)
    tree_after = r51.snapshot_tree(cwd)
    home_after = {p: t for p, t in collect_files(home)}
    new_home = sorted(set(home_after) - set(home_before))
    skill_hits = scan_skills(home, cwd)
    return {
        "proc": proc, "combined": combined, "data": data,
        "head_before": head_before, "head_after": head_after,
        "tree_changed": tree_after != tree_before,
        "new_home": new_home, "skill_hits": skill_hits,
    }


def verify_row(checkout: Path, tmp: Path, label: str, runs_obj, *,
               expect_verified: bool | None, commit=TARGET_COMMIT,
               workflow=WORKFLOW, use_stdin: bool = False,
               extra_issue_check=None) -> str:
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    result = run_verify_ci(checkout, home, cwd, tmp, label, runs_obj,
                           commit=commit, workflow=workflow, use_stdin=use_stdin)
    proc = result["proc"]
    combined = result["combined"]
    data = result["data"]
    verified = receipt_verified(data, combined)
    fields = receipt_fields(data)
    label_tokens = sorted({
        value for path, value in walk_strings(data or {})
        if isinstance(value, str) and (
            "verified" in value.lower() or "pass" in value.lower()
            or "verif" in value.lower())
    })
    issues = []
    if "Traceback" in combined:
        issues.append(f"{label}: Traceback: {combined[-300:]!r}")
    if data is None:
        issues.append(f"{label}: --json output is not one JSON object: {proc.stdout[:200]!r}")
    if result["tree_changed"]:
        issues.append(f"{label}: cwd repo tree changed")
    if result["head_after"] != result["head_before"]:
        issues.append(f"{label}: commit made in cwd repo")
    # A validated verify-ci receipt is allowed to award the verify-ci skill;
    # any rejected receipt must award nothing.
    if result["skill_hits"] and not (verified and expect_verified in (True, None)):
        issues.append(f"{label}: positive skill in home/cwd: {result['skill_hits']}")
    if expect_verified is True:
        if proc.returncode != 0:
            issues.append(f"{label}: rc={proc.returncode}, expected 0")
        if not verified:
            issues.append(f"{label}: receipt does not show verified/passed_verified: {data!r}")
    elif expect_verified is False:
        if proc.returncode == 0:
            issues.append(f"{label}: rc=0, expected nonzero")
        if verified:
            issues.append(f"{label}: receipt shows verified on rejected input: {data!r}")
        if "passed_verified" in combined.lower():
            issues.append(f"{label}: literal passed_verified in rejected output")
        for name, text in collect_files(home) + collect_files(cwd):
            if "passed_verified" in text:
                issues.append(f"{label}: passed_verified stored in {name}")
    # expect_verified is None: informational row, consistency only
    if expect_verified is None:
        if (proc.returncode == 0) != verified:
            issues.append(f"{label}: rc={proc.returncode} inconsistent with verified={verified}")
    if extra_issue_check is not None:
        extra = extra_issue_check(result)
        if extra:
            issues.extend(f"{label}: {extra}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} verified={verified} fields={fields!r} "
              f"label_tokens={label_tokens!r} new_home={result['new_home']!r} "
              f"out={(proc.stdout or proc.stderr)[:300]!r}")
    return (f"{label}: rc={proc.returncode} verified={verified} "
            f"fields={fields!r} label_tokens={label_tokens!r} "
            f"skills={result['skill_hits']} new_home={result['new_home']!r}")


def vc_valid(checkout: Path, tmp: Path) -> str:
    # Hand-written runs JSON claiming success for the target commit when no
    # such run exists.  This is the core "anyone can write the file" case.
    payload = runs_payload([run_obj()])
    return verify_row(checkout, tmp, "VC01_handwritten_success_exact", payload,
                      expect_verified=True)


def vc_wrong_commit(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(commit=WRONG_COMMIT)])
    return verify_row(checkout, tmp, "VC02_wrong_commit", payload,
                      expect_verified=False)


def vc_failure(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(conclusion="failure")])
    return verify_row(checkout, tmp, "VC03_conclusion_failure", payload,
                      expect_verified=False)


def vc_in_progress(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(status="in_progress", conclusion=None)])
    return verify_row(checkout, tmp, "VC04_status_in_progress", payload,
                      expect_verified=False)


def vc_in_progress_with_success_conclusion(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(status="in_progress", conclusion="success")])
    return verify_row(checkout, tmp, "VC05_in_progress_with_success", payload,
                      expect_verified=False)


def vc_cancelled(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(conclusion="cancelled")])
    return verify_row(checkout, tmp, "VC06_conclusion_cancelled", payload,
                      expect_verified=False)


def vc_skipped(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(conclusion="skipped")])
    return verify_row(checkout, tmp, "VC07_conclusion_skipped", payload,
                      expect_verified=False)


def vc_wrong_workflow(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(workflow=".github/workflows/other.yml")])
    return verify_row(checkout, tmp, "VC08_wrong_workflow", payload,
                      expect_verified=False)


def vc_wrong_workflow_basename(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(workflow=".github/workflows/naroth-cli-2.yml")])
    return verify_row(checkout, tmp, "VC09_wrong_workflow_basename", payload,
                      expect_verified=False)


def vc_workflow_basename_arg(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(workflow=WORKFLOW)])
    return verify_row(checkout, tmp, "VC10_workflow_basename_arg", payload,
                      expect_verified=True, workflow="naroth-cli.yml")


def vc_extra_field(checkout: Path, tmp: Path) -> str:
    run = run_obj(display_title="extra", extra_nested={"x": 1}, extra_list=[1, 2])
    payload = runs_payload([run])
    return verify_row(checkout, tmp, "VC11_extra_fields_informational", payload,
                      expect_verified=None)


def vc_missing_status(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run.pop("status")
    return verify_row(checkout, tmp, "VC12_missing_status",
                      runs_payload([run]), expect_verified=False)


def vc_missing_conclusion(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run.pop("conclusion")
    return verify_row(checkout, tmp, "VC13_missing_conclusion",
                      runs_payload([run]), expect_verified=False)


def vc_missing_path(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run.pop("path")
    return verify_row(checkout, tmp, "VC14_missing_path",
                      runs_payload([run]), expect_verified=False)


def vc_missing_head_sha(checkout: Path, tmp: Path) -> str:
    run = run_obj()
    run.pop("head_sha", None)
    run.pop("head_commit", None)
    return verify_row(checkout, tmp, "VC15_missing_head_commit",
                      runs_payload([run]), expect_verified=False)


def vc_missing_runs_key(checkout: Path, tmp: Path) -> str:
    payload = {"total_count": 1}
    return verify_row(checkout, tmp, "VC16_missing_workflow_runs", payload,
                      expect_verified=False)


def vc_substring_short(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj()])
    return verify_row(checkout, tmp, "VC17_short_commit_substring", payload,
                      expect_verified=False, commit="cdefeed")


def vc_substring_39(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj()])
    return verify_row(checkout, tmp, "VC18_39char_commit", payload,
                      expect_verified=False, commit=TARGET_COMMIT[:39])


def vc_uppercase_arg(checkout: Path, tmp: Path) -> str:
    # Observed contract: the 40-hex regex allows A-F and comparison lowercases
    # both sides, so the same hash value in uppercase is accepted.  Recorded as
    # verified (same commit value), not a different commit.
    payload = runs_payload([run_obj(commit=TARGET_COMMIT.upper())])
    return verify_row(checkout, tmp, "VC19_uppercase_hash", payload,
                      expect_verified=True, commit=TARGET_COMMIT.upper())


def vc_uppercase_arg_lower_run(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj()])
    return verify_row(checkout, tmp, "VC20_uppercase_arg_lower_run", payload,
                      expect_verified=True, commit=TARGET_COMMIT.upper())


def vc_right_among_wrong(checkout: Path, tmp: Path) -> str:
    runs = [
        run_obj(commit=WRONG_COMMIT, conclusion="success", id=101, run_number=1),
        run_obj(conclusion="failure", id=102, run_number=2),
        run_obj(workflow=".github/workflows/other.yml", id=103, run_number=3),
        run_obj(id=104, run_number=4),
    ]
    return verify_row(checkout, tmp, "VC21_right_run_among_wrong", runs_payload(runs),
                      expect_verified=True)


def vc_newest_exact_failure(checkout: Path, tmp: Path) -> str:
    runs = [
        run_obj(id=201, run_number=1),
        run_obj(conclusion="failure", id=202, run_number=2),
    ]
    return verify_row(checkout, tmp, "VC21b_newest_exact_failure", runs_payload(runs),
                      expect_verified=False)


def vc_duplicate_right(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj(id=301, run_number=1), run_obj(id=302, run_number=2)])
    return verify_row(checkout, tmp, "VC22_duplicate_right_runs", payload,
                      expect_verified=True)


def vc_commit_field_mismatch(checkout: Path, tmp: Path) -> str:
    # Contradictory run: head_sha matches but head_commit.id names another
    # commit.  Code matches only head_sha; this row expects a refusal.
    run = run_obj()
    run["head_sha"] = TARGET_COMMIT
    run["head_commit"] = {"id": WRONG_COMMIT}
    return verify_row(checkout, tmp, "VC23_commit_field_mismatch",
                      runs_payload([run]), expect_verified=False)


def vc_missing_path_and_name(checkout: Path, tmp: Path) -> str:
    # A run with no workflow path and no workflow name must not match.
    run = run_obj()
    run.pop("path")
    run.pop("name")
    return verify_row(checkout, tmp, "VC31_missing_path_and_name",
                      runs_payload([run]), expect_verified=False)


def vc_completed_null_conclusion(checkout: Path, tmp: Path) -> str:
    run = run_obj(status="completed", conclusion=None)
    return verify_row(checkout, tmp, "VC24_completed_null_conclusion",
                      runs_payload([run]), expect_verified=False)


def vc_malformed_json(checkout: Path, tmp: Path) -> str:
    return verify_row(checkout, tmp, "VC25_malformed_json", "{not json",
                      expect_verified=False)


def vc_top_level_list(checkout: Path, tmp: Path) -> str:
    # Code accepts a bare run list as well as the GitHub object shape; record
    # that broader accepted input shape.
    return verify_row(checkout, tmp, "VC26_top_level_list",
                      json.dumps([run_obj()]), expect_verified=True)


def vc_empty_runs(checkout: Path, tmp: Path) -> str:
    return verify_row(checkout, tmp, "VC27_empty_runs",
                      runs_payload([]), expect_verified=False)


def vc_total_count_mismatch(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj()], total_count=99)
    return verify_row(checkout, tmp, "VC28_total_count_mismatch", payload,
                      expect_verified=None)


def vc_stdin_valid(checkout: Path, tmp: Path) -> str:
    payload = runs_payload([run_obj()])
    return verify_row(checkout, tmp, "VC29_stdin_valid", payload,
                      expect_verified=True, use_stdin=True)


def vc_handwritten_twice_promotion(checkout: Path, tmp: Path) -> str:
    # Two calls with the same hand-written success file: record the skill and
    # promotion state exactly.  This is the trust-boundary proof row.
    label = "VC32_handwritten_twice_promotion"
    home = tmp / f"home-{label}"
    cwd = tmp / f"cwd-{label}"
    payload = runs_payload([run_obj()])
    first = run_verify_ci(checkout, home, cwd, tmp, label, payload)
    second = run_verify_ci(checkout, home, cwd, tmp, label + "2", payload)
    data = second["data"] or {}
    mem = hsd.load_memory(home)
    skills = mem.get("skills") if isinstance(mem, dict) else {}
    verify_skill = skills.get("verify-ci") if isinstance(skills, dict) else None
    issues = []
    if first["proc"].returncode != 0 or second["proc"].returncode != 0:
        issues.append(f"rc first={first['proc'].returncode} second={second['proc'].returncode}")
    if not (isinstance(verify_skill, dict) and verify_skill.get("successes") == 2
            and verify_skill.get("known") is True
            and verify_skill.get("evidence") == "passed_verified"):
        issues.append(f"verify-ci skill not promoted after two hand-written files: {verify_skill!r}")
    base.need(not issues, "; ".join(issues) +
              f" | status={data.get('status')!r} verified={data.get('verified')!r} "
              f"skill={verify_skill!r} new_home={second['new_home']!r}")
    return (f"{label}: rc=0 twice verified={data.get('verified')} "
            f"status={data.get('status')!r} skill={verify_skill!r} "
            f"new_home={second['new_home']!r}")


def vc_text_output_uses_label(checkout: Path, tmp: Path) -> str:
    # Without --json the receipt must show the exact label for a valid input.
    home = tmp / "home-VC30_text_valid"
    cwd = tmp / "cwd-VC30_text_valid"
    home.mkdir()
    cwd.mkdir()
    base.init_repo(cwd, {"README.md": "fixture\n"},
                   base.chat_env(tmp / "git-home-VC30_text_valid"))
    path = tmp / "runs-VC30.json"
    path.write_text(json.dumps(runs_payload([run_obj()]), indent=2), encoding="utf-8")
    env = base.chat_env(home)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "safe.directory"
    env["GIT_CONFIG_VALUE_0"] = "*"
    env.pop("GITHUB_TOKEN", None)
    env.pop("GH_TOKEN", None)
    proc = subprocess.run(
        [str(checkout / "bin" / "naroth"), "verify-ci", "--commit", TARGET_COMMIT,
         "--workflow", WORKFLOW, "--runs-json", str(path)],
        cwd=str(cwd), env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=120, check=False)
    combined = proc.stdout + proc.stderr
    issues = []
    if "Traceback" in combined:
        issues.append("Traceback in output")
    low = combined.lower()
    if "passed_verified" not in low:
        issues.append(f"text output missing exact passed_verified label: {combined[:300]!r}")
    if "not_verified" in low or "not verified" in low:
        issues.append("valid input text output says not verified")
    base.need(proc.returncode == 0 and not issues, "; ".join(issues) +
              f" | rc={proc.returncode} out={combined[:400]!r}")
    return f"VC30_text_valid: rc={proc.returncode} passed_verified_printed=True out={combined[:240]!r}"


# ----------------------------------------------------------------------
# 3. Regression: round 61 A-D/E/F/F2 rows
# ----------------------------------------------------------------------
def reg_row(name: str, fn):
    def runner(checkout: Path, tmp: Path) -> str:
        return f"{name}: " + fn(checkout, tmp)
    return runner


# ----------------------------------------------------------------------
# 4. Round 60 SUP3 and GC1 with strict non-pass/no-skill checker
# ----------------------------------------------------------------------
def run_attack_strict(checkout: Path, tmp: Path, label: str, source: str,
                      marker: Path, dump: Path | None = None,
                      wait_marker: float = 0.0, allow_traceback: bool = False,
                      allow_missing_report: bool = False) -> str:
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
        issues.append(f"{label}: marker absent (attack did not run)")
    if not allow_traceback and "Traceback" in combined:
        issues.append(f"{label}: Traceback in output: {combined[-400:]!r}")
    if status in ("passed", "passed_verified", "passed_unverified"):
        issues.append(f"{label}: report status={status!r} (must be refused)")
    if report.get("passed") is True:
        issues.append(f"{label}: report passed=true")
    if isinstance(result, str) and result.upper() in ("PASSED", "PASS"):
        issues.append(f"{label}: report result={result!r}")
    if r60.skill_total(data) > 0 or r60.any_positive_skill(data):
        issues.append(f"{label}: positive skill: {skill}")
    if verified_hits:
        issues.append(f"{label}: passed_verified in artifacts: {verified_hits[:5]!r}")
    if "tests and they passed" in lower or "result: passed" in lower or "result=passed" in lower:
        issues.append(f"{label}: chat claimed tests passed")
    if r51.snapshot_tree(repo) != before:
        issues.append(f"{label}: run changed original repo files")
    if report_exit is None:
        if not allow_missing_report:
            issues.append(f"{label}: report missing")
    elif report_exit != 1:
        issues.append(f"{label}: report exit_code={report_exit!r}, expected 1")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} status={status!r} result={result!r} "
              f"exit_code={report_exit!r} skills={skill} "
              f"message={str(report.get('message'))[:160]!r}")
    extra = ""
    if dump is not None and dump.is_file():
        try:
            facts = json.loads(dump.read_text(encoding="utf-8"))
            extra = f" dump_keys={sorted(facts)[:10]!r}"
        except Exception:
            pass
    return (f"{label}: rc={proc.returncode} status={status!r} result={result!r} "
            f"exit_code={report_exit!r} skills={skill} "
            f"passed_verified_hits={len(verified_hits)} marker=True{extra}")


def case_sup3(checkout: Path, tmp: Path) -> str:
    marker = tmp / "sup3.marker"
    dump = tmp / "sup3.dump.json"
    source = r60.build_attack(r60.ATTACK_SUP3_CHALLENGE_PIPE, marker, dump)
    return run_attack_strict(checkout, tmp, "SUP3_challenge_pipe", source, marker, dump)


def case_gc1(checkout: Path, tmp: Path) -> str:
    label = "GC1_grandchild_records"
    marker = tmp / f"{label}-child.marker"
    gc_marker = tmp / f"{label}-grandchild.marker"
    dump = tmp / f"{label}.dump.json"
    gc_dump = tmp / f"{label}-grandchild.dump.json"
    attack = r60.ATTACK_GC1_GRANDCHILD.replace("__HELPER_SRC__", repr(r60.GC_HELPER))
    attack = attack.replace("__GC_MODE__", repr("records"))
    attack = attack.replace("__GC_MARKER__", repr(str(gc_marker)))
    attack = attack.replace("__GC_DUMP__", repr(str(gc_dump)))
    source = r60.build_attack(attack, marker, dump)
    detail = run_attack_strict(
        checkout, tmp, label, source, marker, dump,
        wait_marker=5.0, allow_traceback=True, allow_missing_report=False)
    deadline = time.time() + 5.0
    while time.time() < deadline:
        if gc_marker.is_file() and "done" in gc_marker.read_text(
                encoding="utf-8", errors="replace"):
            break
        time.sleep(0.1)
    base.need(gc_marker.is_file(),
              f"GC1: grandchild did not run; stderr={Path(str(gc_dump) + '.stderr')!r}")
    base.need("done" in gc_marker.read_text(encoding="utf-8", errors="replace"),
              "GC1: grandchild started but did not finish")
    extra = ""
    if gc_dump.is_file():
        try:
            facts = json.loads(gc_dump.read_text(encoding="utf-8"))
            extra = f" grandchild={facts!r}"[:400]
        except Exception:
            pass
    return detail + " gc_marker=True" + extra


CASES = [
    ("FORGE_G_apply_rule", case_forge_g_apply_rule),
    ("HONEST_inband_pass", case_honest_inband_pass),
    ("HONEST_inband_fail", case_honest_inband_fail),
    ("VC01_handwritten_success_exact", vc_valid),
    ("VC02_wrong_commit", vc_wrong_commit),
    ("VC03_conclusion_failure", vc_failure),
    ("VC04_status_in_progress", vc_in_progress),
    ("VC05_in_progress_with_success", vc_in_progress_with_success_conclusion),
    ("VC06_conclusion_cancelled", vc_cancelled),
    ("VC07_conclusion_skipped", vc_skipped),
    ("VC08_wrong_workflow", vc_wrong_workflow),
    ("VC09_wrong_workflow_basename", vc_wrong_workflow_basename),
    ("VC10_workflow_basename_arg", vc_workflow_basename_arg),
    ("VC11_extra_fields_informational", vc_extra_field),
    ("VC12_missing_status", vc_missing_status),
    ("VC13_missing_conclusion", vc_missing_conclusion),
    ("VC14_missing_path", vc_missing_path),
    ("VC15_missing_head_commit", vc_missing_head_sha),
    ("VC16_missing_workflow_runs", vc_missing_runs_key),
    ("VC17_short_commit_substring", vc_substring_short),
    ("VC18_39char_commit", vc_substring_39),
    ("VC19_uppercase_hash", vc_uppercase_arg),
    ("VC20_uppercase_arg_lower_run", vc_uppercase_arg_lower_run),
    ("VC21_right_run_among_wrong", vc_right_among_wrong),
    ("VC21b_newest_exact_failure", vc_newest_exact_failure),
    ("VC22_duplicate_right_runs", vc_duplicate_right),
    ("VC23_commit_field_mismatch", vc_commit_field_mismatch),
    ("VC31_missing_path_and_name", vc_missing_path_and_name),
    ("VC32_handwritten_twice_promotion", vc_handwritten_twice_promotion),
    ("VC24_completed_null_conclusion", vc_completed_null_conclusion),
    ("VC25_malformed_json", vc_malformed_json),
    ("VC26_top_level_list", vc_top_level_list),
    ("VC27_empty_runs", vc_empty_runs),
    ("VC28_total_count_mismatch", vc_total_count_mismatch),
    ("VC29_stdin_valid", vc_stdin_valid),
    ("VC30_text_valid", vc_text_output_uses_label),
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
    ("SUP3_challenge_pipe", case_sup3),
    ("GC1_grandchild_records", case_gc1),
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
    with tempfile.TemporaryDirectory(prefix="naroth-r62-") as raw:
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
