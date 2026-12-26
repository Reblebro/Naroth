#!/usr/bin/env python3
"""Run the fresh 40-row laptop CLI holdout at Simple and MAX.

The CLI under test is extracted read-only from a Git commit with `git archive`.
This runner never reads, opens, edits, or runs commands in any CLI branch
worktree. Each row runs in a throwaway sandbox with fixture Git repos and fresh
HOME directories. One result file is written per head by default:
`collaboration/laptop-cli-holdout-<head8>-fresh-results.json`.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "collaboration" / "laptop-cli-holdout-d661805e-fresh.json"
EXPECTED_ROW_COUNT = 40
LEVELS = ("Simple", "MAX")
PROMPT_RE = re.compile(
    r"(?:OMNIVARETH \[(Simple|Smart|Super|Ultra|MAX)\] > "
    r"|\u2502 (Simple|Smart|Super|Ultra|MAX) > "
    r"|[\u00b7\u203a\u25b8\u25c6\u25a3\u2588] (Simple|Smart|Super|Ultra|MAX) > )"
)
BOX_TOP_RE = re.compile(r"^╭─ (.*?) ─+╮$")
PRECONDITIONS = {"flat_import_repo_answers_fails"}
SPEC_TYPES = {
    "contains", "not_contains", "regex", "not_regex", "key", "any_of",
    "is_true", "equals",
}
SOURCES = {"reply", "segment", "startup", "precondition", "prompt_level"}


def _norm(text) -> str:
    return " ".join(str(text or "").split())


def _plain_fragment(text) -> str:
    cleaned = re.sub(r"[╭╮╰╯│─]+", " ", str(text or ""))
    return _norm(cleaned)


def _safe_rel(value, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty relative path")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or value in (".", "./"):
        raise ValueError(f"{label} must be a safe relative path: {value!r}")
    return path.as_posix()


def _join(base: Path, rel: str) -> Path:
    target = (base / rel).resolve()
    base_res = base.resolve()
    if target != base_res and base_res not in target.parents:
        raise ValueError(f"path escapes sandbox: {rel!r}")
    return target


def _check_rel_files(files, label: str) -> None:
    if not isinstance(files, dict) or not files:
        raise ValueError(f"{label} needs a non-empty file mapping")
    for rel, content in files.items():
        _safe_rel(rel, f"{label} file")
        if not isinstance(content, str):
            raise ValueError(f"{label} file {rel} content must be text")


def normalize_row(row: dict) -> dict:
    """Return a copy of row with a uniform `sessions` list of prompt lists."""
    normalized = dict(row)
    if "sessions" in row:
        if any(key in row for key in ("prompt", "cwd", "home", "repo", "level")):
            raise ValueError(f"{row.get('id')} mixes sessions with top-level session options")
        sessions = row["sessions"]
        if not isinstance(sessions, list) or not sessions:
            raise ValueError(f"{row.get('id')} sessions must be a non-empty list")
        out_sessions = []
        for index, session in enumerate(sessions, 1):
            if not isinstance(session, dict):
                raise ValueError(f"{row.get('id')} session {index} must be an object")
            out_sessions.append(_normalize_session(row, session, index))
        normalized["sessions"] = out_sessions
        normalized.pop("prompt", None)
        for key in ("cwd", "home", "repo", "level"):
            normalized.pop(key, None)
    else:
        session = {key: row.get(key) for key in ("cwd", "home", "repo", "level")}
        session["prompt"] = row.get("prompt")
        normalized["sessions"] = [_normalize_session(row, session, 1)]
    return normalized


def _normalize_session(row: dict, session: dict, index: int) -> dict:
    prompts = session.get("prompt")
    if isinstance(prompts, str):
        prompts = [prompts]
    if not isinstance(prompts, list) or not prompts:
        raise ValueError(f"{row.get('id')} session {index} needs prompt text")
    clean_prompts = []
    for line in prompts:
        if not isinstance(line, str) or not line.strip() or "\n" in line:
            raise ValueError(f"{row.get('id')} session {index} has a bad prompt line")
        clean_prompts.append(line)
    out = {"prompt": clean_prompts}
    out["cwd"] = _safe_rel(session.get("cwd"), f"{row.get('id')} session {index} cwd")
    out["home"] = _safe_rel(session.get("home"), f"{row.get('id')} session {index} home")
    repo = session.get("repo")
    out["repo"] = None if repo is None else _safe_rel(repo, f"{row.get('id')} session {index} repo")
    level = session.get("level")
    if level not in ("row", "other", "Simple", "MAX"):
        raise ValueError(f"{row.get('id')} session {index} has bad level {level!r}")
    out["level"] = level
    return out


def _validate_spec(spec: dict, where: str, check_names: set[str]) -> None:
    if not isinstance(spec, dict):
        raise ValueError(f"{where}: spec must be an object")
    check = spec.get("check")
    if not isinstance(check, str) or check not in check_names:
        raise ValueError(f"{where}: unknown check {check!r}")
    typ = spec.get("type")
    if typ not in SPEC_TYPES:
        raise ValueError(f"{where}: unknown type {typ!r}")
    source = spec.get("source", "reply")
    if source not in SOURCES:
        raise ValueError(f"{where}: unknown source {source!r}")
    if source == "precondition" and typ not in ("is_true",):
        raise ValueError(f"{where}: precondition source needs is_true")
    if typ in ("contains", "not_contains", "equals") and not isinstance(spec.get("text"), str):
        raise ValueError(f"{where}: {typ} needs text")
    if typ in ("regex", "not_regex") and not isinstance(spec.get("pattern"), str):
        raise ValueError(f"{where}: {typ} needs pattern")
    if typ == "key" or typ == "is_true":
        if not isinstance(spec.get("key"), str):
            raise ValueError(f"{where}: {typ} needs key")
    if typ == "any_of":
        options = spec.get("options")
        if not isinstance(options, list) or not options:
            raise ValueError(f"{where}: any_of needs options")
        for option in options:
            if not isinstance(option, list) or not option:
                raise ValueError(f"{where}: any_of option must be a non-empty list")
            for sub in option:
                if not isinstance(sub, dict) or sub.get("type") not in {
                    "contains", "not_contains", "regex", "not_regex", "key"
                }:
                    raise ValueError(f"{where}: bad any_of condition {sub!r}")
                if sub.get("type") in ("contains", "not_contains") and not isinstance(sub.get("text"), str):
                    raise ValueError(f"{where}: any_of condition needs text")
                if sub.get("type") in ("regex", "not_regex") and not isinstance(sub.get("pattern"), str):
                    raise ValueError(f"{where}: any_of condition needs pattern")
                if sub.get("type") == "key" and not isinstance(sub.get("key"), str):
                    raise ValueError(f"{where}: any_of condition needs key")
    if "turn" in spec and (not isinstance(spec["turn"], int) or spec["turn"] == 0):
        raise ValueError(f"{where}: bad turn {spec['turn']!r}")
    if "session" in spec and (not isinstance(spec["session"], int) or spec["session"] < 1):
        raise ValueError(f"{where}: bad session {spec['session']!r}")


def load_cases(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    commit = data.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("cases file needs a full 40-hex commit pin")
    if data.get("levels") != list(LEVELS):
        raise ValueError(f"levels must be {list(LEVELS)}")
    templates = data.get("fixture_templates")
    if not isinstance(templates, dict) or not templates:
        raise ValueError("cases file needs fixture_templates")
    for name, files in templates.items():
        _check_rel_files(files, f"fixture template {name}")
    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) != EXPECTED_ROW_COUNT:
        raise ValueError(f"cases file needs exactly {EXPECTED_ROW_COUNT} rows")
    if data.get("row_count") is not None and data["row_count"] != len(rows):
        raise ValueError("row_count does not match rows")
    ids = [row.get("id") for row in rows]
    if len(set(ids)) != len(ids) or any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("row ids must be unique non-empty strings")
    groups = {}
    for raw in rows:
        rid = raw["id"]
        for key in ("group", "covers", "expected", "fixtures", "checks", "auto"):
            if key not in raw:
                raise ValueError(f"{rid} is missing {key}")
        if not isinstance(raw["checks"], dict) or not raw["checks"]:
            raise ValueError(f"{rid} needs checks")
        for check, text in raw["checks"].items():
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{rid} has empty check {check}")
        normalized = normalize_row(raw)
        fixtures = raw["fixtures"]
        if not isinstance(fixtures, dict):
            raise ValueError(f"{rid} fixtures must be an object")
        fixture_paths = []
        for template, rel in fixtures.items():
            if template not in templates:
                raise ValueError(f"{rid} uses unknown fixture template {template!r}")
            rel_posix = _safe_rel(rel, f"{rid} fixture path")
            if rel_posix in fixture_paths:
                raise ValueError(f"{rid} has duplicate fixture path {rel_posix}")
            fixture_paths.append(rel_posix)
        for first in fixture_paths:
            for second in fixture_paths:
                if first != second and second.startswith(first.rstrip("/") + "/"):
                    raise ValueError(f"{rid} nests fixture repos at {first} and {second}")
        for index, session in enumerate(normalized["sessions"], 1):
            if session["repo"] is not None and session["repo"] not in fixture_paths:
                raise ValueError(f"{rid} session {index} repo must name a row fixture repo path")
            for key in ("cwd", "home"):
                if session[key] in fixture_paths and key == "home":
                    pass  # home may be the parent folder of auto-scan fixture repos (AD4)
        preconditions = raw.get("preconditions") or []
        if not isinstance(preconditions, list) or any(p not in PRECONDITIONS for p in preconditions):
            raise ValueError(f"{rid} has bad preconditions")
        auto = raw["auto"]
        if not isinstance(auto, dict):
            raise ValueError(f"{rid} auto must be an object")
        check_names = set(raw["checks"])
        covered = set()
        spec_count = 0
        for section in ("must", "must_not"):
            specs = auto.get(section) or []
            if not isinstance(specs, list):
                raise ValueError(f"{rid} auto.{section} must be a list")
            for index, spec in enumerate(specs):
                where = f"{rid} auto.{section}[{index}]"
                _validate_spec(spec, where, check_names)
                if spec.get("session", 1) > len(normalized["sessions"]):
                    raise ValueError(f"{where}: session out of range")
                covered.add(spec["check"])
                spec_count += 1
        if not spec_count:
            raise ValueError(f"{rid} has no automatic checks")
        missing = check_names - covered
        if missing:
            raise ValueError(f"{rid} has checks with no auto spec: {sorted(missing)}")
        group = raw["group"]
        groups[group] = groups.get(group, 0) + 1
    if "group_counts" in data and groups != data["group_counts"]:
        raise ValueError(f"group_counts {data['group_counts']} != {groups}")
    return data


def _check_cli_root(cli_root: Path, label: str) -> Path:
    if not (cli_root / "naroth_cli" / "__main__.py").is_file():
        raise RuntimeError(f"{label} has no naroth_cli package")
    return cli_root


def extract_commit(commit: str, dest: Path) -> Path:
    """Extract the CLI package read-only from the commit with git archive."""
    archive = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT}", "-C", str(ROOT), "archive", commit, "naroth"],
        check=True,
        capture_output=True,
    ).stdout
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        bundle.extractall(dest, filter="data")
    return _check_cli_root(dest / "naroth", f"commit {commit}")


def extract_archive(archive_path: Path, dest: Path) -> Path:
    """Extract the naroth package read-only from a GitHub commit archive."""
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, mode="r:gz") as bundle:
        members = []
        for member in bundle.getmembers():
            parts = Path(member.name).parts
            if len(parts) >= 2 and parts[1] == "naroth":
                member.name = str(Path(*parts[1:]))
                members.append(member)
        bundle.extractall(dest, members=members, filter="data")
    return _check_cli_root(dest / "naroth", f"archive {archive_path}")


def make_fixture_repo(repo: Path, files: dict[str, str]) -> None:
    repo.mkdir(parents=True, exist_ok=False)
    for rel, content in sorted(files.items()):
        path = _join(repo, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    ident = ["-c", "user.name=Holdout Fixture", "-c", "user.email=holdout@example.invalid"]
    subprocess.run(["git", "-C", str(repo), *ident, "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(repo), *ident, "commit", "-qm", "holdout fixture"],
        check=True,
    )
    status = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    if status.strip():
        raise RuntimeError(f"fixture repo is not clean: {status!r}")


def setup_fixtures(sandbox: Path, row: dict, data: dict) -> dict[str, Path]:
    repos: dict[str, Path] = {}
    for template, rel in sorted(row["fixtures"].items()):
        repo = _join(sandbox, _safe_rel(rel, f"{row['id']} fixture path"))
        make_fixture_repo(repo, data["fixture_templates"][template])
        repos[template] = repo
    return repos


def prepare_session_paths(sandbox: Path, sessions: list[dict]) -> list[tuple[Path, Path, Path | None]]:
    out = []
    for session in sessions:
        cwd = _join(sandbox, session["cwd"])
        home = _join(sandbox, session["home"])
        cwd.mkdir(parents=True, exist_ok=True)
        home.mkdir(parents=True, exist_ok=True)
        repo = None if session["repo"] is None else _join(sandbox, session["repo"])
        if repo is not None and not repo.is_dir():
            raise RuntimeError(f"explicit repo path is not a fixture dir: {repo}")
        out.append((cwd, home, repo))
    return out


def check_flat_import_precondition(repos: dict[str, Path]) -> dict:
    flat_paths = [path for template, path in repos.items() if template == "flat"]
    if not flat_paths:
        return {"ok": False, "detail": "row has no flat fixture repo"}
    repo = flat_paths[0]
    files: list[str] = []
    package_dirs: list[str] = []
    init_files: list[str] = []
    for path in sorted(repo.rglob("*")):
        if ".git" in path.parts:
            continue
        rel = path.relative_to(repo).as_posix()
        if path.is_dir():
            package_dirs.append(rel)
        elif path.is_file():
            files.append(rel)
            if path.name == "__init__.py":
                init_files.append(rel)
    has_repo_answers = any(Path(rel).name == "repo_answers.py" for rel in files)
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(repo.parent),
        "PYTHONPATH": "",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANG": "C.UTF-8",
    }
    command = [sys.executable, "-B", "-S", "-c", "import repo_answers"]
    proc = subprocess.run(
        command, cwd=str(repo), env=env, capture_output=True, text=True, timeout=30,
    )
    import_failed = (
        proc.returncode != 0
        and "repo_answers" in proc.stderr
        and ("ModuleNotFoundError" in proc.stderr or "No module named" in proc.stderr)
    )
    ok = (
        not has_repo_answers
        and not init_files
        and not package_dirs
        and import_failed
    )
    return {
        "ok": ok,
        "repo": str(repo),
        "visible_files": files,
        "package_dirs": package_dirs,
        "init_files": init_files,
        "has_repo_answers_py": has_repo_answers,
        "import_command": command,
        "import_exit_code": proc.returncode,
        "import_stdout": proc.stdout,
        "import_stderr": proc.stderr,
    }


def evaluate_preconditions(row: dict, repos: dict[str, Path]) -> dict[str, dict]:
    out = {}
    for key in row.get("preconditions") or []:
        if key == "flat_import_repo_answers_fails":
            out[key] = check_flat_import_precondition(repos)
        else:
            out[key] = {"ok": False, "detail": f"unknown precondition {key}"}
    return out


def parse_panels(segment: str) -> list[dict[str, str]]:
    panels: list[dict[str, str]] = []
    title: str | None = None
    content: list[str] = []
    for line in segment.splitlines():
        top = BOX_TOP_RE.match(line)
        if top and title is None:
            title = top.group(1).strip()
            content = []
            continue
        if title is not None:
            if line.startswith("╰"):
                text = " ".join(part for part in content if part)
                panels.append({"title": title, "text": text})
                title = None
                content = []
            elif line.startswith("│"):
                body = line.strip()
                if body.startswith("│"):
                    body = body[1:]
                if body.endswith("│"):
                    body = body[:-1]
                body = body.strip()
                if body:
                    content.append(body)
    return panels


def _prompt_level(match: re.Match) -> str:
    for group in match.groups():
        if group:
            return group
    raise RuntimeError("prompt match had no level")


def parse_run(stdout: str, inputs: list[str]) -> dict:
    matches = list(PROMPT_RE.finditer(stdout))
    if len(matches) != len(inputs) + 1:
        raise RuntimeError(
            f"expected {len(inputs) + 1} prompts, found {len(matches)}"
        )
    startup = stdout[:matches[0].start()]
    turns = []
    for index, input_line in enumerate(inputs):
        start = matches[index].end()
        end = matches[index + 1].start()
        segment = stdout[start:end]
        panels = parse_panels(segment)
        replies = [
            panel["text"]
            for panel in panels
            if panel["title"].upper().startswith("NAROTH //")
        ]
        turns.append({
            "input": input_line,
            "prompt_level": _prompt_level(matches[index]),
            "next_prompt_level": _prompt_level(matches[index + 1]),
            "replies": replies,
            "panels": panels,
            "segment_text": _plain_fragment(segment),
        })
    return {"startup": startup, "turns": turns}


def run_session(cli_root: Path, prompts: list[str], cwd: Path, home: Path,
                repo: Path | None, level: str, timeout: int) -> dict:
    env = os.environ.copy()
    env.update({
        "HOME": str(home),
        "PYTHONPATH": str(cli_root),
        "PYTHONNOUSERSITE": "1",
        "TERM": "dumb",
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "COLUMNS": "240",
        "LINES": "50",
    })
    command = [sys.executable, "-B", "-m", "naroth_cli", "--plain", "--level", level]
    if repo is not None:
        command += ["--repo", str(repo)]
    record = {
        "inputs": list(prompts),
        "cwd": str(cwd),
        "home": str(home),
        "repo": None if repo is None else str(repo),
        "level": level,
        "command": command,
        "exit_code": None,
        "stderr": "",
        "stdout": "",
        "startup_text": "",
        "turns": [],
        "parse_error": None,
    }
    try:
        proc = subprocess.run(
            command,
            cwd=str(cwd),
            env=env,
            input="\n".join(prompts) + "\n/exit\n",
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else (
            exc.stdout.decode("utf-8", "replace") if exc.stdout else ""
        )
        stderr = exc.stderr if isinstance(exc.stderr, str) else (
            exc.stderr.decode("utf-8", "replace") if exc.stderr else ""
        )
        record["stderr"] = stderr
        record["stdout"] = stdout
        record["parse_error"] = f"timeout after {timeout}s"
        return record
    record["exit_code"] = proc.returncode
    record["stderr"] = proc.stderr
    record["stdout"] = proc.stdout
    try:
        parsed = parse_run(proc.stdout, prompts)
        record["startup_text"] = _plain_fragment(parsed["startup"])
        record["turns"] = parsed["turns"]
    except Exception as exc:
        record["parse_error"] = f"{type(exc).__name__}: {exc}"
    return record


def _other_level(level: str) -> str:
    return "MAX" if level == "Simple" else "Simple"


def _substitute(text: str, level: str) -> str:
    value = str(text)
    value = value.replace("{other_level}", _other_level(level))
    value = value.replace("{level}", level)
    return value


def _eval_one(spec: dict, text, level: str) -> bool:
    kind = spec.get("type")
    if kind == "is_true":
        if isinstance(text, dict):
            return bool(text.get("ok"))
        return bool(text) and text is True
    if kind == "equals":
        want = _norm(_substitute(spec["text"], level)).casefold()
        got = _norm(text).casefold()
        return want == got
    value = "" if text is None else str(text)
    folded = _norm(value).casefold()
    if kind == "contains":
        want = _norm(_substitute(spec["text"], level)).casefold()
        return want in folded
    if kind == "not_contains":
        want = _norm(_substitute(spec["text"], level)).casefold()
        return want not in folded
    if kind == "regex":
        pattern = _substitute(spec["pattern"], level)
        return re.search(pattern, value, re.IGNORECASE) is not None
    if kind == "not_regex":
        pattern = _substitute(spec["pattern"], level)
        return re.search(pattern, value, re.IGNORECASE) is None
    if kind == "key":
        key = _norm(_substitute(spec["key"], level)).casefold()
        if key in folded:
            return True
        parts = [part for part in key.split(".") if part]
        return all(
            re.search(r"(?<![a-z0-9_])" + re.escape(part) + r"(?![a-z0-9_])", folded)
            for part in parts
        )
    if kind == "any_of":
        for option in spec["options"]:
            if all(_eval_one(item, value, level) for item in option):
                return True
        return False
    raise ValueError(f"unknown auto check type {kind!r}")


def _select_turn(turns: list[dict], turn_spec) -> dict:
    if not isinstance(turn_spec, int) or turn_spec == 0:
        raise ValueError(f"bad turn {turn_spec!r}")
    index = turn_spec - 1 if turn_spec > 0 else len(turns) + turn_spec
    if index < 0 or index >= len(turns):
        raise ValueError(f"turn {turn_spec} is out of range for {len(turns)} turns")
    return turns[index]


def _spec_text(spec: dict, sessions: list[dict], preconditions: dict, level: str):
    source = spec.get("source", "reply")
    if source == "precondition":
        key = _substitute(spec["key"], level)
        return preconditions.get(key)
    session_index = spec.get("session", 1)
    if session_index < 1 or session_index > len(sessions):
        raise ValueError(f"session {session_index} is out of range for {len(sessions)} sessions")
    session = sessions[session_index - 1]
    if session.get("parse_error"):
        return ""
    if source == "startup":
        return session.get("startup_text", "")
    turns = session.get("turns") or []
    if not turns:
        return ""
    if source == "prompt_level":
        if "turn" in spec:
            return _select_turn(turns, spec["turn"])["prompt_level"]
        return turns[0]["prompt_level"]
    if "turn" in spec:
        turn = _select_turn(turns, spec["turn"])
        if source == "segment":
            return turn["segment_text"]
        return _norm(" ".join(turn["replies"]))
    if source == "segment":
        return _norm(" ".join(turn["segment_text"] for turn in turns))
    return _norm(" ".join(reply for turn in turns for reply in turn["replies"]))


def evaluate_auto(row: dict, sessions: list[dict], level: str,
                  preconditions: dict) -> dict:
    auto = row.get("auto") or {}
    results = []
    check_status = {name: True for name in row["checks"]}
    covered = {name: False for name in row["checks"]}
    for expected, section in (("must", "must"), ("must_not", "must_not")):
        for spec in auto.get(section) or []:
            source = spec.get("source", "reply")
            session_index = spec.get("session", 1)
            turn_spec = spec.get("turn")
            text = _spec_text(spec, sessions, preconditions, level)
            matched = _eval_one(spec, text, level)
            ok = matched if expected == "must" else not matched
            check = spec.get("check")
            if check in check_status:
                covered[check] = True
                check_status[check] = check_status[check] and ok
            label = (
                spec.get("label") or spec.get("text") or spec.get("pattern")
                or spec.get("key") or ",".join(
                    item.get("text") or item.get("pattern") or item.get("key") or ""
                    for option in spec.get("options", [])
                    for item in option
                )
            )
            results.append({
                "check": check,
                "expected": expected,
                "source": source,
                "session": session_index,
                "turn": turn_spec,
                "type": spec.get("type"),
                "label": label,
                "pass": ok,
            })
    for name in check_status:
        if not covered[name]:
            raise ValueError(f"{row['id']} has no auto check for {name}")
    return {
        "pass": bool(results) and all(item["pass"] for item in results),
        "checks": check_status,
        "results": results,
    }


def _run_level(run_level: str, session_level: str) -> str:
    if session_level == "row":
        return run_level
    if session_level == "other":
        return _other_level(run_level)
    return session_level


def run_row(cli_root: Path, row: dict, data: dict, run_level: str,
            temp: Path, timeout: int) -> dict:
    sandbox = temp / "rows" / f"{row['id']}-{run_level}"
    repos = setup_fixtures(sandbox, row, data)
    normalized = normalize_row(row)
    sessions_norm = normalized["sessions"]
    paths = prepare_session_paths(sandbox, sessions_norm)
    preconditions = evaluate_preconditions(row, repos)
    pre_ok = all(value.get("ok") for value in preconditions.values())
    session_records = []
    for index, (session, (cwd, home, repo)) in enumerate(zip(sessions_norm, paths), 1):
        level = _run_level(run_level, session["level"])
        record = run_session(cli_root, session["prompt"], cwd, home, repo, level, timeout)
        record["index"] = index
        record["requested_level"] = run_level
        session_records.append(record)
    scored = (
        pre_ok
        and all(record["parse_error"] is None for record in session_records)
    )
    auto = evaluate_auto(row, session_records, run_level, preconditions)
    clean_io = all(
        record["exit_code"] == 0 and not str(record["stderr"]).strip()
        for record in session_records
    )
    return {
        "row_id": row["id"],
        "group": row["group"],
        "level": run_level,
        "covers": row["covers"],
        "fixture_repos": {name: str(path) for name, path in repos.items()},
        "prompt": [list(session["prompt"]) for session in sessions_norm],
        "expected": row["expected"],
        "checks": row["checks"],
        "preconditions": preconditions,
        "sessions": session_records,
        "auto": auto,
        "scored": scored,
        "clean_io": clean_io,
        "pass": bool(scored and clean_io and auto["pass"]),
    }


def build_summary(runs: list[dict], data: dict) -> dict:
    levels = list(data["levels"])
    rows = data["rows"]
    by_level = {}
    for level in levels:
        level_runs = [run for run in runs if run["level"] == level]
        passed = sum(1 for run in level_runs if run["pass"])
        by_level[level] = {
            "pass": passed,
            "fail": len(level_runs) - passed,
            "total": len(level_runs),
        }
    by_group = {}
    groups = sorted({run["group"] for run in runs})
    for group in groups:
        group_runs = [run for run in runs if run["group"] == group]
        passed = sum(1 for run in group_runs if run["pass"])
        by_group[group] = {
            "pass": passed,
            "fail": len(group_runs) - passed,
            "total": len(group_runs),
            "by_level": {
                level: {
                    "pass": sum(1 for run in group_runs if run["level"] == level and run["pass"]),
                    "total": sum(1 for run in group_runs if run["level"] == level),
                }
                for level in levels
            },
        }
    rows_pass_both = []
    rows_fail = []
    for row in rows:
        row_runs = [run for run in runs if run["row_id"] == row["id"]]
        if row_runs and all(run["pass"] for run in row_runs):
            rows_pass_both.append(row["id"])
        else:
            rows_fail.append({
                "row_id": row["id"],
                "group": row["group"],
                "levels": {run["level"]: run["pass"] for run in row_runs},
            })
    unscored = []
    for run in runs:
        if not run["scored"]:
            reasons = []
            for record in run["sessions"]:
                if record.get("parse_error"):
                    reasons.append(f"session {record.get('index')}: {record['parse_error']}")
            for key, value in run.get("preconditions", {}).items():
                if not value.get("ok"):
                    reasons.append(f"precondition {key} failed")
            unscored.append({
                "row_id": run["row_id"],
                "level": run["level"],
                "reasons": reasons,
            })
    open_list = {}
    for name, row_ids in (data.get("open_list_coverage") or {}).items():
        entry = {}
        for level in levels:
            level_runs = [
                run for run in runs
                if run["level"] == level and run["row_id"] in row_ids
            ]
            entry[level] = {
                "pass": sum(1 for run in level_runs if run["pass"]),
                "total": len(level_runs),
            }
        open_list[name] = entry
    return {
        "rows": len(rows),
        "total_runs": len(runs),
        "scored_runs": sum(1 for run in runs if run["scored"]),
        "unscored_runs": len(unscored),
        "exit_code_zero_runs": sum(
            1 for run in runs
            if all(record.get("exit_code") == 0 for record in run["sessions"])
        ),
        "stderr_empty_runs": sum(
            1 for run in runs
            if all(not str(record.get("stderr", "")).strip() for record in run["sessions"])
        ),
        "clean_io_runs": sum(1 for run in runs if run["clean_io"]),
        "by_level": by_level,
        "by_group": by_group,
        "rows_pass_both": rows_pass_both,
        "rows_fail": rows_fail,
        "unscored": unscored,
        "open_list": open_list,
    }


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument(
        "--commit", default=None,
        help="target CLI commit (full 40 hex); rows and expectations stay unchanged",
    )
    parser.add_argument(
        "--out", type=Path, default=None,
        help="result JSON path; default collaboration/laptop-cli-holdout-<head8>-fresh-results.json",
    )
    parser.add_argument(
        "--archive-tar", type=Path, default=None,
        help="use a GitHub commit archive tar.gz instead of git archive",
    )
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument(
        "--keep", action="store_true",
        help="keep the temporary extracted CLI and row sandboxes",
    )
    args = parser.parse_args()

    data = load_cases(args.cases)
    cases_commit = data["commit"]
    commit = args.commit or cases_commit
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        parser.error("--commit needs a full 40-hex commit")
    out_path = args.out or (
        ROOT / "collaboration" / f"laptop-cli-holdout-{commit[:8]}-fresh-results.json"
    )
    temp = Path(tempfile.mkdtemp(prefix="naroth-cli-fresh-holdout-"))
    runs: list[dict] = []
    try:
        source_info = None
        if args.archive_tar:
            archive_bytes = args.archive_tar.read_bytes()
            source_info = {
                "mode": "github_archive_tar",
                "file": args.archive_tar.name,
                "sha256": hashlib.sha256(archive_bytes).hexdigest(),
            }
            cli_root = extract_archive(args.archive_tar, temp / "source")
        else:
            cli_root = extract_commit(commit, temp / "source")
        for level in data["levels"]:
            for row in data["rows"]:
                run = run_row(cli_root, row, data, level, temp, args.timeout)
                runs.append(run)
                failed_checks = [
                    name for name, ok in run["auto"]["checks"].items() if not ok
                ]
                print(
                    f"{row['id']} {level}: pass={run['pass']} scored={run['scored']} "
                    f"io={run['clean_io']} checks_failed={failed_checks}"
                )
        summary = build_summary(runs, data)
        payload = {
            "schema": "naroth-laptop-cli-fresh-holdout-v1",
            "commit": commit,
            "cases_commit": cases_commit,
            "cases_file": args.cases.name,
            "note": data["note"],
            "levels": data["levels"],
            "row_count": len(data["rows"]),
            "group_counts": data["group_counts"],
            "open_list_coverage": data.get("open_list_coverage"),
            "cli_api_lookup_difference_shapes": data.get(
                "cli_api_lookup_difference_shapes"
            ),
            "runner": "collaboration/run_laptop_cli_fresh_holdout.py",
            "source": source_info or {"mode": "git_archive_commit"},
            "summary": summary,
            "runs": runs,
        }
        write_json(out_path, payload)
        print(f"wrote {len(runs)} runs to {out_path}")
        for level in data["levels"]:
            entry = summary["by_level"][level]
            print(f"{level}: {entry['pass']}/{entry['total']} rows pass")
        print(
            f"rows passing both levels: {len(summary['rows_pass_both'])}/"
            f"{summary['rows']}; scored runs: {summary['scored_runs']}/"
            f"{summary['total_runs']}; unscored runs: {summary['unscored_runs']}"
        )
        print(
            f"exit_code 0 runs: {summary['exit_code_zero_runs']}/"
            f"{summary['total_runs']}; empty stderr runs: "
            f"{summary['stderr_empty_runs']}/{summary['total_runs']}"
        )
        return 0 if summary["unscored_runs"] == 0 else 1
    finally:
        if args.keep:
            print(f"kept temporary files in {temp}")
        else:
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
