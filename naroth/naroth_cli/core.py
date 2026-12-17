"""Repository workspace, planning, patch recording, and reporting."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time

import seth_code91 as code

from . import FORMAT, runner as runner_mod
from .config import CONFIG_NAME, MAX_CONFIG_BYTES, CliError, load_config, load_task_plan

DEFAULT_MODEL = "qwen3.5:9b-codex-32k"
MAX_PATCH = 4 * 1024 * 1024
MAX_OVERLAY_BYTES = 8 * 1024 * 1024
EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_TESTS_NOT_RUN = 3


def _validate_task_text(task) -> str:
    if type(task) is not str or not task.strip():
        raise CliError("--task must be nonempty text")
    if len(task) > 4000 or "\0" in task:
        raise CliError("--task must be at most 4000 characters without NUL")
    return task.strip()


def resolve_repo(path) -> Path:
    """Resolve the target Git top-level directory and reject unsafe layouts."""
    candidate = Path(path).expanduser()
    try:
        candidate = candidate.resolve(strict=True)
    except OSError as exc:
        raise CliError("repository path is not accessible: " + str(exc)) from exc
    if not candidate.is_dir():
        raise CliError("repository path must be a directory: " + str(candidate))
    try:
        top = Path(code.git(candidate, "rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve(strict=True)
    except (ValueError, OSError, UnicodeError) as exc:
        raise CliError("target is not a Git repository: " + str(exc)) from exc
    gitdir = top / ".git"
    if gitdir.is_symlink() or not gitdir.is_dir():
        raise CliError("target repository must use a normal .git directory; linked worktrees are not supported")
    try:
        code.git(top, "rev-parse", "--verify", "HEAD")
    except ValueError as exc:
        raise CliError("target repository needs at least one commit: " + str(exc)) from exc
    return top


def _zlist(raw: bytes) -> list[str]:
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise CliError("repository contains a path that is not valid UTF-8") from exc
    return [item for item in text.split("\0") if item]


def _work_path(work: Path, rel: str) -> Path:
    try:
        clean = code.relpath(rel)
    except ValueError as exc:
        raise CliError(f"invalid or protected path {rel!r}: {exc}") from exc
    root = Path(work).resolve()
    current = root
    for part in clean.parts:
        current = current / part
        if current.is_symlink():
            raise CliError("symlink access refused: " + rel)
    try:
        resolved = current.resolve()
    except OSError as exc:
        raise CliError(f"cannot resolve {rel}: {exc}") from exc
    if not resolved.is_relative_to(root):
        raise CliError("path escapes working copy: " + rel)
    return current


def _atomic_write_bytes(path: Path, raw: bytes, mode: int = 0o600) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".naroth-write-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.chmod(tmp_name, mode & 0o777)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def _write_run_file(path: Path, raw: bytes) -> None:
    _atomic_write_bytes(path, raw, 0o600)


def _copy_source_file(src: Path, dst: Path) -> None:
    if src.is_symlink() or not src.is_file():
        raise CliError("only regular files can be copied into the working copy: " + str(src))
    info = src.stat()
    if info.st_size > MAX_OVERLAY_BYTES:
        raise CliError(f"dirty file is larger than {MAX_OVERLAY_BYTES} bytes: {src.name}")
    _atomic_write_bytes(dst, src.read_bytes(), stat.S_IMODE(info.st_mode))


def _new_run_dir(repo: Path, run_id: str) -> Path:
    gitdir = repo / ".git"
    if gitdir.is_symlink() or not gitdir.is_dir():
        raise CliError("target repository has no safe .git directory")
    runs = gitdir / "naroth-runs"
    if runs.is_symlink() or (runs.exists() and not runs.is_dir()):
        raise CliError("unsafe run storage path under .git")
    runs.mkdir(mode=0o700, parents=True, exist_ok=True)
    run_dir = runs / run_id
    if run_dir.exists() or run_dir.is_symlink():
        raise CliError("run directory already exists; retry")
    run_dir.mkdir(mode=0o700)
    return run_dir


def _prepare_work_copy(repo: Path, run_dir: Path, run_id: str) -> dict:
    """Clone committed HEAD into the target repo's .git and overlay current worktree edits."""
    work = run_dir / "repo"
    try:
        source, head, dirty = code.snapshot(repo, work)
    except (ValueError, OSError) as exc:
        raise CliError(str(exc)) from exc
    if source != repo:
        raise CliError("resolved target repository changed")
    try:
        code.git(work, "checkout", "-b", f"naroth/{run_id}")
        for remote in [line for line in code.git(work, "remote").decode("utf-8").splitlines() if line.strip()]:
            code.git(work, "remote", "remove", remote)
        tracked_changed = _zlist(code.git(repo, "diff", "--name-only", "-z", "HEAD", "--"))
        untracked = _zlist(code.git(repo, "ls-files", "--others", "--exclude-standard", "-z"))
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    skipped = []
    for name in tracked_changed:
        try:
            rel = code.relpath(name)
        except ValueError:
            skipped.append(name)
            continue
        src = repo / rel.as_posix()
        dst = _work_path(work, rel.as_posix())
        if src.is_symlink():
            skipped.append(name)
            continue
        if not src.exists():
            if dst.is_file() and not dst.is_symlink():
                dst.unlink()
            elif dst.exists():
                skipped.append(name)
            continue
        if not src.is_file():
            skipped.append(name)
            continue
        _copy_source_file(src, dst)
    copied_untracked = 0
    for name in untracked:
        try:
            rel = code.relpath(name)
        except ValueError:
            skipped.append(name)
            continue
        src = repo / rel.as_posix()
        dst = _work_path(work, rel.as_posix())
        if src.is_symlink():
            skipped.append(name)
            continue
        if not src.is_file():
            continue
        _copy_source_file(src, dst)
        copied_untracked += 1
    return {
        "work": work,
        "head": head,
        "original_dirty": bool(dirty or tracked_changed or untracked),
        "overlay": {
            "tracked_changed": len(tracked_changed),
            "untracked_copied": copied_untracked,
            "skipped": sorted(set(skipped))[:50],
        },
    }


def _tree_snapshot(work: Path, run_dir: Path, label: str) -> str:
    """Write a Git tree object for the current working copy without a commit."""
    index = Path(run_dir) / f".index-{label}"
    env = code.git_env()
    env["GIT_INDEX_FILE"] = str(index)

    def git_with_index(*args: str) -> bytes:
        command = [
            "git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
            "-c", "protocol.ext.allow=never", "-C", str(work), *args,
        ]
        proc = subprocess.run(
            command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=90, check=False,
        )
        if proc.returncode:
            raise CliError("Git: " + proc.stderr.decode("utf-8", "replace")[-2000:])
        if len(proc.stdout) > MAX_PATCH:
            raise CliError("Git output exceeds budget")
        return proc.stdout

    try:
        if index.exists() or index.is_symlink():
            if index.is_dir() and not index.is_symlink():
                raise CliError("unsafe temporary Git index path")
            index.unlink()
        # Seed from HEAD, then stage every current file even if .gitignore
        # matches it. This keeps tracked files and prevents a task from hiding
        # a created file behind an ignore pattern.
        git_with_index("read-tree", "HEAD")
        git_with_index("add", "-A", "-f", "--", ".")
        tree = git_with_index("write-tree").decode("ascii", "strict").strip()
    finally:
        if index.is_file() and not index.is_symlink():
            index.unlink()
        lock = Path(str(index) + ".lock")
        if lock.is_file() and not lock.is_symlink():
            lock.unlink()
    if not re.fullmatch(r"[0-9a-f]{40,64}", tree):
        raise CliError("invalid Git tree from snapshot")
    return tree


def _diff(work: Path, old: str, new: str) -> bytes:
    try:
        return code.git(
            work, "diff", "--binary", "--no-ext-diff", "--no-textconv", "--no-color",
            old, new, "--", limit=MAX_PATCH,
        )
    except ValueError as exc:
        raise CliError(str(exc)) from exc


def _changed_files(work: Path, old: str, new: str) -> list[str]:
    try:
        raw = code.git(work, "diff", "--name-only", "--no-renames", old, new, "--", limit=MAX_PATCH)
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    return sorted({line for line in raw.decode("utf-8", "replace").splitlines() if line})


def _list_tracked(work: Path) -> set[str]:
    try:
        return set(_zlist(code.git(work, "ls-files", "-z")))
    except ValueError as exc:
        raise CliError(str(exc)) from exc


def _config_matches(work: Path, config: dict) -> bool:
    path = Path(work) / CONFIG_NAME
    try:
        if path.is_symlink() or not path.is_file():
            return False
        with path.open("rb") as stream:
            raw = stream.read(MAX_CONFIG_BYTES + 1)
    except OSError:
        return False
    return len(raw) <= MAX_CONFIG_BYTES and hashlib.sha256(raw).hexdigest() == config["sha256"]


def _validate_plan_edits(work: Path, plan: dict) -> tuple[dict, list[str]]:
    tracked = _list_tracked(work)
    staged = {}
    for number, edit in enumerate(plan["edits"], 1):
        try:
            norm = code.relpath(edit["path"]).as_posix()
        except ValueError as exc:
            raise CliError(f"edit {number}: invalid or protected path: {exc}") from exc
        if norm == CONFIG_NAME:
            raise CliError(f"edit {number}: {CONFIG_NAME} is the test configuration and cannot be edited")
        if norm not in tracked:
            raise CliError(f"edit {number}: only tracked files can be edited: {norm}")
        path = _work_path(work, norm)
        if norm not in staged:
            try:
                raw, text = code.read_text(path)
            except (OSError, ValueError) as exc:
                raise CliError(f"edit {number}: {norm}: {exc}") from exc
            staged[norm] = {
                "path": path,
                "original": text,
                "text": text,
                "mode": stat.S_IMODE(path.stat().st_mode),
            }
        state = staged[norm]
        old, new = edit["old"], edit["new"]
        count = state["text"].count(old)
        if count != 1:
            raise CliError(f"edit {number}: old text must occur exactly once in {norm} (found {count})")
        state["text"] = state["text"].replace(old, new, 1)
    changed = sorted(name for name, state in staged.items() if state["text"] != state["original"])
    if not changed:
        raise CliError("no_patch: plan produced no file change")
    for name, state in staged.items():
        raw = state["text"].encode("utf-8")
        if len(raw) > code.MAX_FILE or b"\0" in raw:
            raise CliError(f"edited file is binary or exceeds {code.MAX_FILE} bytes: {name}")
    return staged, changed


def _write_plan_edits(work: Path, staged: dict, changed: list[str]) -> None:
    for name in changed:
        state = staged[name]
        path = _work_path(work, name)
        try:
            _raw, text_now = code.read_text(path)
        except (OSError, ValueError) as exc:
            raise CliError(f"{name}: {exc}") from exc
        if text_now != state["original"]:
            raise CliError("working copy changed during task: " + name)
    for name in changed:
        state = staged[name]
        try:
            code.write_atomic(state["path"], state["text"], state["mode"])
        except (OSError, ValueError) as exc:
            raise CliError(f"{name}: {exc}") from exc


def _run_phase_tests(work: Path, run_dir: Path, selection: dict, argv: list[str],
                     timeout: int, phase: str, run_id: str) -> dict:
    """Run tests in a disposable copy so test side effects cannot change the patch."""
    test_copy = Path(run_dir) / f"{phase}-test-repo"
    if test_copy.exists() or test_copy.is_symlink():
        raise CliError(f"unsafe test copy path: {test_copy}")
    shutil.copytree(work, test_copy, symlinks=True)
    try:
        return runner_mod.run_test_command(
            argv=list(argv), work=test_copy, run_dir=run_dir, selection=selection,
            timeout=timeout, phase=phase, run_id=run_id,
        )
    finally:
        shutil.rmtree(test_copy, ignore_errors=True)


def _run_ollama_planner(work: Path, goal: str, model_obj, rounds: int, emit) -> dict:
    workspace = code.Workspace(work, tests=[])
    try:
        _raw_patch, receipt = code.run_agent(workspace, goal, model_obj, rounds, emit=emit)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        return {
            "kind": "local-ollama",
            "model": model_obj.model,
            "native_naroth_model": False,
            "status": "model_error",
            "summary": code.clip(str(exc), 1000),
            "actions_count": 0,
        }
    return {
        "kind": "local-ollama",
        "model": model_obj.model,
        "native_naroth_model": False,
        "status": receipt.get("status", "error"),
        "summary": code.clip(str(receipt.get("summary", "")), 2000),
        "actions_count": len(receipt.get("actions", [])),
    }


def run_task(repo, *, task_file=None, task=None, allow_tests: bool = False,
             test_timeout: int = 120, model: str = DEFAULT_MODEL, rounds: int = 30,
             emit=None) -> dict:
    """Run one coding task in a working copy of the target repository.

    Returns a report dict. No commit or push is performed, and no file outside
    the target repository is written by this function.
    """
    if task_file is None and task is None:
        raise CliError("give exactly one of --task-file or --task")
    if task_file is not None and task is not None:
        raise CliError("give only one of --task-file or --task")
    if type(test_timeout) is not int or not 1 <= test_timeout <= 900:
        raise CliError("test timeout must be an integer from 1 to 900 seconds")
    if type(rounds) is not int or not 1 <= rounds <= code.MAX_ROUNDS:
        raise CliError(f"rounds must be an integer from 1 to {code.MAX_ROUNDS}")
    target = resolve_repo(repo)
    config = load_config(target)
    plan = load_task_plan(task_file) if task_file is not None else None
    if plan is not None:
        goal = plan["goal"]
        model_obj = None
    else:
        goal = _validate_task_text(task)
        try:
            model_obj = code.Ollama(model)
        except ValueError as exc:
            raise CliError("invalid local model name: " + str(exc)) from exc

    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(4)
    run_dir = _new_run_dir(target, run_id)
    report = {
        "format": FORMAT,
        "status": "running",
        "exit_code": None,
        "error": None,
        "goal": goal,
        "repo": str(target),
        "run_id": run_id,
        "run_dir": str(run_dir),
        "work_copy": str(run_dir / "repo"),
        "work_branch": f"naroth/{run_id}",
        "base_commit": None,
        "original_dirty": None,
        "dirty_overlay": None,
        "planner": None,
        "changed_files": [],
        "diff": "",
        "diff_sha256": None,
        "before_patch_sha256": None,
        "after_patch_sha256": None,
        "all_after_tests_passed": False,
        "artifacts": {
            "task": str(run_dir / ("task.json" if plan is not None else "task.txt")),
            "before_patch": str(run_dir / "before.patch"),
            "changes_patch": str(run_dir / "changes.patch"),
            "after_patch": str(run_dir / "after.patch"),
            "report": str(run_dir / "report.json"),
        },
        "tests": {},
        "native_naroth_coding_model": False,
        "scope": (
            "No commit or push is made. Structured plans use no model. Free-text tasks use "
            "optional local Ollama, not native Naroth. Docker reduces risk but is not a "
            "security guarantee."
        ),
    }
    tests_report = {
        "configured_command": list(config["test"]),
        "allow_tests_flag": bool(allow_tests),
        "runner": "not_selected",
        "sandbox": "none",
        "docker": None,
        "reason": None,
        "warning": None,
        "baseline": {"status": "not_run"},
        "after": {"status": "not_run"},
    }
    planner_report = {
        "kind": "explicit-edit-plan" if plan is not None else "local-ollama",
        "model": None if plan is not None else model_obj.model,
        "native_naroth_model": False,
        "status": "not_started",
        "summary": goal,
        "edit_count": len(plan["edits"]) if plan is not None else None,
    }
    patches = {"before": b"", "changes": b"", "after": b""}
    changed_files: list[str] = []
    after_ready = False

    def finish(status: str, *, error=None, exit_code=None, write_patches=True) -> dict:
        if write_patches:
            _write_run_file(run_dir / "before.patch", patches["before"])
            _write_run_file(run_dir / "changes.patch", patches["changes"])
            _write_run_file(run_dir / "after.patch", patches["after"])
            report["changed_files"] = list(changed_files)
            report["diff"] = patches["changes"].decode("utf-8", "replace")
            report["before_patch_sha256"] = hashlib.sha256(patches["before"]).hexdigest()
            report["after_patch_sha256"] = hashlib.sha256(patches["after"]).hexdigest()
            report["diff_sha256"] = hashlib.sha256(patches["changes"]).hexdigest()
        if exit_code is None:
            exit_code = EXIT_PASSED if status == "passed" else EXIT_TESTS_NOT_RUN if status == "tests_not_run" else EXIT_FAILED
        report["status"] = status
        report["exit_code"] = exit_code
        report["error"] = error
        report["planner"] = planner_report
        report["tests"] = tests_report
        report["all_after_tests_passed"] = tests_report.get("after", {}).get("status") == "passed"
        _write_run_file(run_dir / "report.json", (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        return report

    try:
        if plan is not None:
            (run_dir / "task.json").write_bytes(plan["raw"])
        else:
            (run_dir / "task.txt").write_text(goal + "\n", encoding="utf-8")
        prepared = _prepare_work_copy(target, run_dir, run_id)
        work = prepared["work"]
        head = prepared["head"]
        report["base_commit"] = head
        report["original_dirty"] = prepared["original_dirty"]
        report["dirty_overlay"] = prepared["overlay"]

        config_in_work = _work_path(work, CONFIG_NAME)
        if config_in_work.is_dir():
            raise CliError("working copy .naroth.json is a directory")
        if config_in_work.is_symlink() or not config_in_work.is_file() or config_in_work.read_bytes() != config["raw"]:
            if config_in_work.is_symlink():
                raise CliError("working copy .naroth.json is a symlink")
            _atomic_write_bytes(config_in_work, config["raw"], stat.S_IMODE((target / CONFIG_NAME).stat().st_mode))
        if not _config_matches(work, config):
            raise CliError("working copy .naroth.json does not match the target repository")

        before_tree = _tree_snapshot(work, run_dir, "before")
        patches["before"] = _diff(work, head, before_tree)

        selection = runner_mod.choose_runner(allow_tests, config["docker_image"])
        tests_report.update({
            "runner": selection["name"],
            "sandbox": selection["sandbox"],
            "docker": selection["docker"],
            "reason": selection["reason"],
        })

        staged = None
        plan_changed: list[str] = []
        if plan is not None:
            try:
                staged, plan_changed = _validate_plan_edits(work, plan)
            except CliError as exc:
                planner_report["status"] = "rejected"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                status = "no_patch" if str(exc).startswith("no_patch:") else "task_rejected"
                return finish(status, error=str(exc))
            planner_report["status"] = "validated"

        if selection["name"] != "skipped":
            warning = (
                runner_mod.docker_warning(selection["docker"]["image_id"], config["test"])
                if selection["name"] == "docker"
                else runner_mod.direct_warning(config["test"])
            )
            tests_report["warning"] = warning
            print(warning, file=sys.stderr, flush=True)
            baseline = _run_phase_tests(work, run_dir, selection, config["test"], test_timeout, "baseline", run_id)
            tests_report["baseline"] = baseline
            if baseline["status"] in ("timeout", "runner_error"):
                planner_report["status"] = "not_applied" if plan is not None else "not_started"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish("baseline_test_error", error="baseline test runner " + baseline["status"] + "; no patch was applied")

        if plan is not None:
            try:
                _write_plan_edits(work, staged, plan_changed)
            except CliError as exc:
                planner_report["status"] = "rejected"
                patches["changes"] = b""
                patches["after"] = patches["before"]
                return finish("task_rejected", error=str(exc))
            planner_report["status"] = "applied"
        else:
            planner_report = _run_ollama_planner(work, goal, model_obj, rounds, emit)
            planner_report["note"] = "Local Ollama is an external model, not native Naroth; loopback only."

        config_unchanged = _config_matches(work, config)
        after_tree = _tree_snapshot(work, run_dir, "after")
        patches["changes"] = _diff(work, before_tree, after_tree)
        patches["after"] = _diff(work, head, after_tree)
        changed_files = _changed_files(work, before_tree, after_tree)
        after_ready = True

        if not config_unchanged:
            return finish("task_rejected", error="the task changed .naroth.json; tests were not run")
        if plan is None and planner_report.get("status") != "finished":
            return finish("planner_failed", error=planner_report.get("summary") or "planner did not finish")
        if not patches["changes"] or not changed_files:
            return finish("no_patch", error="planner produced no file change")
        if selection["name"] == "skipped":
            print("naroth: " + selection["reason"], file=sys.stderr, flush=True)
            return finish("tests_not_run", error=None)

        after = _run_phase_tests(work, run_dir, selection, config["test"], test_timeout, "after", run_id)
        tests_report["after"] = after
        if after["status"] == "passed":
            status, error = "passed", None
        elif after["status"] == "failed":
            status, error = "tests_failed", "configured tests ended with status failed"
        elif after["status"] == "timeout":
            status, error = "test_timeout", "configured tests timed out"
        else:
            status, error = "test_runner_error", "test runner reported " + after["status"]
        return finish(status, error=error)
    except (CliError, ValueError, OSError, subprocess.SubprocessError, UnicodeError, KeyError, TypeError) as exc:
        if not after_ready:
            patches["changes"] = b""
            patches["after"] = patches["before"]
        return finish("error", error=str(exc), write_patches=True)


def format_human(report: dict) -> str:
    tests = report.get("tests") or {}
    baseline = tests.get("baseline") or {}
    after = tests.get("after") or {}
    planner = report.get("planner") or {}
    lines = [
        "Naroth coding CLI",
        "status: " + str(report.get("status")),
        "goal: " + str(report.get("goal")),
        "repo: " + str(report.get("repo")),
        "run dir: " + str(report.get("run_dir")),
        "work copy: " + str(report.get("work_copy")),
        "work branch: " + str(report.get("work_branch")),
        "planner: " + str(planner.get("kind")) + (
            " (local model: " + str(planner.get("model")) + ", not native Naroth)" if planner.get("model") else " (no model)"
        ),
    ]
    if report.get("error"):
        lines.append("error: " + str(report.get("error")))
    changed = report.get("changed_files") or []
    lines.append("changed files: " + (", ".join(changed) if changed else "(none)"))
    diff = report.get("diff") or ""
    if diff:
        lines.append("diff:")
        lines.append(diff.rstrip("\n"))
    else:
        lines.append("diff: (empty)")
    lines.append(
        "tests: runner={} sandbox={} baseline={} after={}".format(
            tests.get("runner", "not_selected"), tests.get("sandbox", "none"),
            baseline.get("status", "not_run"), after.get("status", "not_run"),
        )
    )
    if tests.get("reason"):
        lines.append("tests note: " + str(tests["reason"]))
    if tests.get("warning"):
        lines.append("warning: " + str(tests["warning"]))
    artifacts = report.get("artifacts") or {}
    lines.append("patch: " + str(artifacts.get("changes_patch")))
    lines.append("report: " + str(artifacts.get("report")))
    lines.append("result: " + str(report.get("status", "error")).upper())
    return "\n".join(lines)
