"""Strict configuration and task-plan loading for the local coding CLI."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

CONFIG_NAME = ".naroth.json"
REFLOW_CONFIG_KEYS = ("NAROTH_TERMINAL_REFLOW", "terminal_reflow")
DEFAULT_DOCKER_IMAGE = "python:3.12-slim"
MAX_CONFIG_BYTES = 16 * 1024
MAX_TASK_BYTES = 256 * 1024
MAX_EDITS = 32
MAX_GOAL_CHARS = 4000
MAX_TEST_ARGS = 64
ROUND_WALL_CLOCK_CAP_SECONDS = 600
TEST_RUN_CAP_SECONDS = 15
_DOCKER_IMAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,199}\Z")
DEFAULT_CONFIG_TEST = [
    "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
    "discover", "-s", "naroth/tests", "-p", "test_naroth_cli.py", "-q",
]
DEFAULT_AUTO_TEST = ["python3", "-B", "-m", "unittest", "discover", "-q"]
CONFIG_TEST_JSON = json.dumps(DEFAULT_CONFIG_TEST, separators=(",", ":"))
AUTO_TEST_JSON = json.dumps(DEFAULT_AUTO_TEST, separators=(",", ":"))
DEFAULT_CONFIG_JSON = '{"test":' + CONFIG_TEST_JSON + "}"
DEFAULT_AUTO_CONFIG_JSON = '{"test":' + AUTO_TEST_JSON + "}"


def config_missing(repo) -> bool:
    """Return True when repo has no .naroth.json entry at all."""
    if not repo:
        return False
    try:
        path = Path(repo) / CONFIG_NAME
        return not path.exists() and not path.is_symlink()
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def suggested_test_argv(repo) -> list[str]:
    """Return the test command that fits this repo for a new .naroth.json."""
    repo_path = Path(repo)
    naroth_test = repo_path / "naroth" / "tests" / "test_naroth_cli.py"
    if naroth_test.is_file() and not naroth_test.is_symlink():
        return list(DEFAULT_CONFIG_TEST)
    return list(DEFAULT_AUTO_TEST)


def setup_command_for(argv) -> str:
    config_json = json.dumps({"test": list(argv)}, separators=(",", ":"))
    return (
        "if [ ! -e .naroth.json ] && [ ! -L .naroth.json ]; then "
        f"printf '%s\\n' '{config_json}' > .naroth.json; fi"
    )


SETUP_COMMAND = setup_command_for(DEFAULT_CONFIG_TEST)


def _missing_config_message(path: Path) -> str:
    argv = suggested_test_argv(path.parent)
    test_json = json.dumps(argv, separators=(",", ":"))
    setup = setup_command_for(argv)
    return (
        f"this repo has no usable {CONFIG_NAME}: repo root config is missing at {path}. "
        f"Create {CONFIG_NAME} at the repo root without overwriting an existing file. "
        f"Do not overwrite an existing {CONFIG_NAME}. From the repo root, run: {setup} "
        f"The config test list is {test_json}. "
        "Or use /repo <path> in chat to choose another repository, or add a valid "
        f"{CONFIG_NAME} with a test command, then retry."
    )


def _wrong_type_config_message(path: Path, detail: str) -> str:
    return (
        f"repo root {CONFIG_NAME} must be a regular file (found {detail}): {path}. "
        f"Replace it with one regular {CONFIG_NAME} JSON file; do not use a directory or symlink. "
        "Use /repo <path> in chat to choose another repository."
    )


def _empty_config_message(path: Path) -> str:
    return (
        f"repo root {CONFIG_NAME} is empty: {path}. "
        f"Add a JSON object with a test argv list, for example {DEFAULT_CONFIG_JSON}. "
        f"Fix or replace the file explicitly; Naroth never overwrites an existing {CONFIG_NAME}."
    )


class CliError(Exception):
    """A user-facing problem. The CLI reports it and exits without faking a result."""


def _read_regular(path: Path, limit: int, label: str) -> tuple[bytes, str]:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise CliError(f"{label} must be a regular file: {path}")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) >= limit:
        raise CliError(f"{label} is larger than {limit} bytes")
    if b"\0" in raw:
        raise CliError(f"{label} contains a NUL byte")
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise CliError(f"{label} is not valid UTF-8") from exc
    return raw, text


def _parse_json(text: str, label: str):
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise CliError(f"{label} is not valid JSON: {exc}") from exc


def implicit_config(repo: Path) -> dict:
    """Return a validated built-in test config for an auto-scanned repo.

    This never creates or overwrites .naroth.json. Naroth's own checkout uses
    its exact built-in test list; other repos use Python unittest discovery.
    """
    repo_path = Path(repo)
    argv = suggested_test_argv(repo_path)
    raw = (json.dumps({"test": argv}, separators=(",", ":")) + "\n").encode("utf-8")
    return {
        "test": argv,
        "docker_image": DEFAULT_DOCKER_IMAGE,
        "raw": raw,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "implicit": True,
    }


def load_config(repo: Path, *, allow_implicit: bool = False) -> dict:
    """Read the target repository's .naroth.json test configuration.

    The test command is an argv list. It is never passed through a shell by
    this CLI. With allow_implicit, an auto-scanned repo with no config file
    gets a validated built-in default without writing .naroth.json.
    """
    path = Path(repo) / CONFIG_NAME
    if path.is_symlink() or (path.exists() and not path.is_file()):
        if path.is_symlink():
            detail = "symlink"
        elif path.is_dir():
            detail = "directory"
        else:
            detail = "non-regular file"
        raise CliError(_wrong_type_config_message(path, detail))
    if not path.exists():
        if allow_implicit:
            return implicit_config(repo)
        raise CliError(_missing_config_message(path))
    try:
        raw, text = _read_regular(path, MAX_CONFIG_BYTES, CONFIG_NAME)
    except OSError as exc:
        raise CliError(f"repo root {CONFIG_NAME} cannot be read: {path}: {exc}") from exc
    if not raw.strip():
        raise CliError(_empty_config_message(path))
    try:
        data = _parse_json(text, CONFIG_NAME)
    except CliError as exc:
        raise CliError(f"repo root {exc}: {path}") from exc
    if type(data) is not dict:
        raise CliError(f"{CONFIG_NAME} must contain one JSON object")
    extra = set(data) - {"test", "docker_image", *REFLOW_CONFIG_KEYS}
    if extra:
        raise CliError(f"{CONFIG_NAME} has unsupported keys: {', '.join(sorted(extra))}")
    if "test" not in data:
        raise CliError(f"{CONFIG_NAME} requires a 'test' argv list")
    argv = data["test"]
    if type(argv) is not list or not 1 <= len(argv) <= MAX_TEST_ARGS:
        raise CliError(f"{CONFIG_NAME} 'test' must be a list of 1 to {MAX_TEST_ARGS} strings")
    for token in argv:
        if (type(token) is not str or not token or len(token) > 500
                or "\0" in token or any(ord(c) < 32 for c in token)):
            raise CliError(f"{CONFIG_NAME} 'test' contains an invalid argument")
    if sum(len(token.encode("utf-8")) for token in argv) > 8192:
        raise CliError(f"{CONFIG_NAME} 'test' command is larger than 8192 bytes")
    image = data.get("docker_image", DEFAULT_DOCKER_IMAGE)
    if type(image) is not str or not _DOCKER_IMAGE.fullmatch(image):
        raise CliError(f"{CONFIG_NAME} 'docker_image' must be a valid local Docker image reference")
    return {
        "test": list(argv),
        "docker_image": image,
        "raw": raw,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def load_task_plan(path: Path, *, edit_budget: int = MAX_EDITS) -> dict:
    """Read and validate an explicit edit plan.

    Schema:
      {"goal": "...", "edits": [{"path": "file.py", "old": "...", "new": "..."}]}

    ``edit_budget`` comes from the selected level. The schema default is the
    MAX budget so existing callers that do not select a level stay valid.
    """
    raw, text = _read_regular(path, MAX_TASK_BYTES, "task plan")
    data = _parse_json(text, "task plan")
    if type(data) is not dict or set(data) != {"goal", "edits"}:
        raise CliError("task plan must contain exactly 'goal' and 'edits'")
    goal = data["goal"]
    if type(goal) is not str or not goal.strip() or len(goal) > MAX_GOAL_CHARS or "\0" in goal:
        raise CliError(f"task plan 'goal' must be nonempty text of at most {MAX_GOAL_CHARS} characters")
    edits = data["edits"]
    if type(edit_budget) is not int or not 1 <= edit_budget <= MAX_EDITS:
        raise CliError("invalid edit budget")
    if type(edits) is not list or not 1 <= len(edits) <= edit_budget:
        raise CliError(f"task plan 'edits' must be a list of 1 to {edit_budget} edits")
    clean = []
    for index, edit in enumerate(edits, 1):
        if type(edit) is not dict or set(edit) != {"path", "old", "new"}:
            raise CliError(f"task plan edit {index} must contain exactly 'path', 'old', and 'new'")
        path_value, old, new = edit["path"], edit["old"], edit["new"]
        if type(path_value) is not str or not path_value or len(path_value) > 1000 or "\0" in path_value:
            raise CliError(f"task plan edit {index} has an invalid path")
        if type(old) is not str or not old or "\0" in old:
            raise CliError(f"task plan edit {index} 'old' must be nonempty text without NUL")
        if type(new) is not str or "\0" in new:
            raise CliError(f"task plan edit {index} 'new' must be text without NUL")
        if len(old.encode("utf-8")) > MAX_TASK_BYTES or len(new.encode("utf-8")) > MAX_TASK_BYTES:
            raise CliError(f"task plan edit {index} text is too large")
        clean.append({"path": path_value, "old": old, "new": new})
    return {"goal": goal.strip(), "edits": clean, "raw": raw, "source": str(Path(path))}


def terminal_reflow_values(repo) -> dict:
    """Return the terminal reflow entries from repo .naroth.json, else {}."""
    if not repo:
        return {}
    path = Path(repo) / CONFIG_NAME
    try:
        if path.is_symlink() or not path.is_file():
            return {}
        _raw, text = _read_regular(path, MAX_CONFIG_BYTES, CONFIG_NAME)
        data = json.loads(text)
    except (CliError, OSError, UnicodeError, ValueError, RecursionError):
        return {}
    if type(data) is not dict:
        return {}
    return {key: data[key] for key in REFLOW_CONFIG_KEYS if key in data}
