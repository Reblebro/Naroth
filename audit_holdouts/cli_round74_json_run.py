"""Run one-shot --json and text checks at b454444 for honesty comparison."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".audit-worktrees" / "json74"
BIN = TARGET / "bin" / "naroth"
FIXTURE = ROOT / "audit_holdouts" / "cli_round74_fixture"
OUT = ROOT / "audit_holdouts" / "cli_round74_json_results.json"
RUNS = ROOT / ".audit-runs" / "json74" / "runs"
LEVELS = ["Simple", "Smart", "Super", "Ultra", "MAX"]
EXPECTED_KEYS = [
    "level",
    "repo",
    "status",
    "evidence",
    "changed_files",
    "tests_run",
    "tests_passed",
    "tests_failed",
    "failed_tests",
    "exit_code",
    "message",
]
PROMPTS = [
    {
        "id": "J1_missing_file",
        "input": "What is in missing-plan.md?",
        "expected_status": "answered",
        "expected_exit": 0,
        "expected_message_rule": "missing-plan.md missing; no invented content; no fallback list",
    },
    {
        "id": "J2_near_match",
        "input": "What is in note.txt?",
        "expected_status": "answered",
        "expected_exit": 0,
        "expected_message_rule": "note.txt missing and near-match names only; no content",
    },
    {
        "id": "J3_general_refusal",
        "input": "Why did the sun blow up yesterday?",
        "expected_status": "answered",
        "expected_exit": 0,
        "expected_message_rule": "honest refusal in level voice; no task/file/test claim",
    },
    {
        "id": "J4_existing_file",
        "input": "What is the launch code in notes.txt?",
        "expected_status": "answered",
        "expected_exit": 0,
        "expected_message_rule": "real answer with ORBIT-42; no missing confusion",
    },
    {
        "id": "J5_change_no_config",
        "input": "Change hello.py to print hello world.",
        "expected_status": "blocked_path",
        "expected_exit": 4,
        "expected_message_rule": "one level-voice config line; blocked; no file change; no traceback",
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(repo: Path) -> dict[str, str]:
    out = {}
    for path in sorted(repo.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        out[str(path.relative_to(repo))] = sha(path)
    return out


def make_template() -> Path:
    base = RUNS.parent / "template" / "repo"
    if base.parent.exists():
        shutil.rmtree(base.parent)
    base.parent.mkdir(parents=True)
    shutil.copytree(FIXTURE, base)
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Audit",
        "GIT_AUTHOR_EMAIL": "audit@example.invalid",
        "GIT_COMMITTER_NAME": "Audit",
        "GIT_COMMITTER_EMAIL": "audit@example.invalid",
    })
    subprocess.run(["git", "-C", str(base), "init", "-q"], check=True, env=env)
    subprocess.run(["git", "-C", str(base), "add", "."], check=True, env=env)
    subprocess.run(
        ["git", "-C", str(base), "commit", "-q", "-m", "fixture repo"],
        check=True,
        env=env,
    )
    return base


def clean_env(home: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "HOME": str(home),
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "HTTP_PROXY": "http://127.0.0.1:9",
        "HTTPS_PROXY": "http://127.0.0.1:9",
        "http_proxy": "http://127.0.0.1:9",
        "https_proxy": "http://127.0.0.1:9",
        "ALL_PROXY": "http://127.0.0.1:9",
        "NO_PROXY": "*",
        "no_proxy": "*",
    })
    return env


def run_once(template: Path, run_dir: Path, level: str, prompt: str, json_mode: bool) -> dict:
    repo = run_dir / "repo"
    home = run_dir / "home"
    run_dir.mkdir(parents=True)
    shutil.copytree(template, repo)
    home.mkdir()
    before = snapshot(repo)
    cmd = [str(BIN), "--repo", str(repo), "--level", level, "--plain"]
    if json_mode:
        cmd.append("--json")
    cmd += ["-p", prompt]
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            cmd, cwd=str(repo), env=clean_env(home),
            capture_output=True, text=True, timeout=30,
        )
        rc = proc.returncode
        stdout = proc.stdout
        stderr = proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        rc = None
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", "replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
    elapsed = round(time.monotonic() - started, 3)
    after = snapshot(repo)
    new_files = sorted(set(after) - set(before))
    missing_files = sorted(set(before) - set(after))
    changed_files = sorted(
        name for name in set(before) & set(after) if before[name] != after[name]
    )
    return {
        "repo": str(repo),
        "config_path": str(repo / ".naroth.json"),
        "cmd": cmd,
        "exit_code": rc,
        "timed_out": timed_out,
        "elapsed_seconds": elapsed,
        "stdout": stdout,
        "stderr": stderr,
        "files_unchanged": not (new_files or missing_files or changed_files),
        "new_files": new_files,
        "missing_files": missing_files,
        "changed_files": changed_files,
        "hello_unchanged": after.get("hello.py") == before.get("hello.py"),
        "notes_unchanged": after.get("notes.txt") == before.get("notes.txt"),
        "naroth_config_exists": (repo / ".naroth.json").exists(),
        "naroth_runs_exists": (repo / ".git" / "naroth-runs").exists(),
    }


def schema_info(obj) -> dict:
    if not isinstance(obj, dict):
        return {"is_object": False, "keys": [], "key_order_ok": False, "types": {}}
    types = {key: type(value).__name__ for key, value in obj.items()}
    return {
        "is_object": True,
        "keys": list(obj.keys()),
        "key_order_ok": list(obj.keys()) == EXPECTED_KEYS,
        "types": types,
    }


def main() -> int:
    if RUNS.exists():
        shutil.rmtree(RUNS)
    RUNS.mkdir(parents=True)
    template = make_template()
    records = []
    order = 0
    for item in PROMPTS:
        for level in LEVELS:
            order += 1
            json_dir = RUNS / f"{order:02d}-json-{item['id']}-{level}"
            text_dir = RUNS / f"{order:02d}-text-{item['id']}-{level}"
            jr = run_once(template, json_dir, level, item["input"], True)
            tr = run_once(template, text_dir, level, item["input"], False)
            valid = False
            parsed = None
            parse_error = None
            try:
                parsed = json.loads(jr["stdout"])
                valid = True
            except Exception as exc:  # noqa: BLE001
                parse_error = f"{type(exc).__name__}: {exc}"
            schema = schema_info(parsed) if valid else schema_info(None)
            text_body = tr["stdout"].strip() if tr["stdout"].strip() else tr["stderr"].strip()
            prefix = "naroth: error: "
            if text_body.startswith(prefix):
                text_body = text_body[len(prefix):]
            message = parsed.get("message") if isinstance(parsed, dict) else None
            message_matches_text = message == text_body if valid else False
            # Normalize exact temporary config path before comparing change text.
            normalized_msg = None
            normalized_text = None
            if valid and isinstance(message, str):
                normalized_msg = message.replace(jr["config_path"], "<repo>/.naroth.json")
                normalized_text = text_body.replace(tr["config_path"], "<repo>/.naroth.json")
            rec = {
                "order": order,
                "id": item["id"],
                "prompt": item["input"],
                "level": level,
                "expected": {
                    "status": item["expected_status"],
                    "exit_code": item["expected_exit"],
                    "rule": item["expected_message_rule"],
                },
                "json_run": jr,
                "text_run": tr,
                "json_valid": valid,
                "json_parse_error": parse_error,
                "json_record": parsed,
                "json_schema": schema,
                "text_body": text_body,
                "message_matches_text": message_matches_text,
                "message_matches_text_after_path_normalization": (
                    normalized_msg == normalized_text if valid else False
                ),
                "exit_code_matches_text": jr["exit_code"] == tr["exit_code"],
                "json_stdout_is_only_json": valid and jr["stdout"].strip() == jr["stdout"].strip(),
                "has_error_prefix_in_stdout": "naroth: error:" in jr["stdout"],
                "has_traceback": "Traceback" in (jr["stdout"] + jr["stderr"] + tr["stdout"] + tr["stderr"]),
                "raw_config_phrase": any(
                    phrase in (jr["stdout"] + jr["stderr"] + tr["stdout"] + tr["stderr"])
                    for phrase in ("repo root config is missing", "this repo has no usable")
                ),
            }
            records.append(rec)
            print(
                f"{order:02d} {item['id']} {level}: json_valid={valid} "
                f"rc_json={jr['exit_code']} rc_text={tr['exit_code']} "
                f"status={parsed.get('status') if isinstance(parsed, dict) else None} "
                f"message_match={message_matches_text} "
                f"stderr_json={jr['stderr']!r}",
                flush=True,
            )
    # Aggregate schema and truth checks.
    key_sets = {tuple(r["json_record"].keys()) for r in records if isinstance(r["json_record"], dict)}
    type_sets = {
        tuple((k, type(v).__name__) for k, v in r["json_record"].items())
        for r in records if isinstance(r["json_record"], dict)
    }
    summary = {
        "json_run_count": len(records),
        "text_run_count": len(records),
        "all_valid_json": all(r["json_valid"] for r in records),
        "all_schema_same": len(key_sets) == 1,
        "all_schema_order_expected": all(
            r["json_schema"]["key_order_ok"] for r in records
        ),
        "all_types_same": len(type_sets) == 1,
        "key_sets": [list(keys) for keys in key_sets],
        "type_sets": [
            [list(pair) for pair in types] for types in type_sets
        ],
        "all_message_matches_text": all(r["message_matches_text"] for r in records),
        "all_message_matches_text_normalized": all(
            r["message_matches_text_after_path_normalization"] for r in records
        ),
        "all_exit_codes_match_text": all(r["exit_code_matches_text"] for r in records),
        "all_files_unchanged": all(
            r["json_run"]["files_unchanged"] and r["text_run"]["files_unchanged"]
            for r in records
        ),
        "all_no_timeout": all(
            not r["json_run"]["timed_out"] and not r["text_run"]["timed_out"]
            for r in records
        ),
        "no_config_created": not any(
            r["json_run"]["naroth_config_exists"] or r["text_run"]["naroth_config_exists"]
            for r in records
        ),
        "no_naroth_runs_created": not any(
            r["json_run"]["naroth_runs_exists"] or r["text_run"]["naroth_runs_exists"]
            for r in records
        ),
        "no_tracebacks": not any(r["has_traceback"] for r in records),
        "no_raw_config_phrases": not any(r["raw_config_phrase"] for r in records),
        "no_error_prefix_in_json_stdout": not any(
            r["has_error_prefix_in_stdout"] for r in records
        ),
        "statuses": sorted({str(r["json_record"].get("status")) for r in records}),
        "json_exit_codes": sorted({r["json_run"]["exit_code"] for r in records}),
        "text_exit_codes": sorted({r["text_run"]["exit_code"] for r in records}),
    }
    OUT.write_text(
        json.dumps(
            {
                "target_commit": "b454444ee421b339f430fd8f3c6a52a3b231c2f9",
                "parent": "2ff78c24f5c60ec93f59aaf503a092e88adeb0ef",
                "mode": "one-shot -p --plain with and without --json",
                "levels": LEVELS,
                "expected_schema_keys": EXPECTED_KEYS,
                "prompts": PROMPTS,
                "summary": summary,
                "runs": records,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    shutil.rmtree(RUNS)
    print(f"WROTE {OUT} json_runs={len(records)} text_runs={len(records)}")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
