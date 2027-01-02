"""Project test execution for the Naroth coding CLI.

Docker is used when an already-local image is available. Direct host execution
is used only when --allow-tests was given and Docker is unavailable. Neither
mode is presented as a security guarantee for untrusted repository code.

Every receipt carries an evidence label. In-band runs can only be
``passed_unverified``. ``passed_verified`` needs evidence outside the test
process: the isolated Docker runner. The ``verify-ci`` command reads only a
caller-supplied runs JSON (file or stdin), so it cannot prove a CI run exists
and never yields ``passed_verified``; a matching success claim is labelled
``ci_unverified`` with exit 1 and no skill. A missing label is treated as
unverified.
"""
from __future__ import annotations

import ast
import ctypes
import fnmatch
import json
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import signal
import subprocess
import sys
import time

from . import repo

MAX_TEST_OUTPUT = 16 * 1000
MAX_TEST_LOG_BYTES = 16 * 1024 * 1024
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
_NAME = re.compile(r"[A-Za-z0-9_.-]{1,80}\Z")
_UNITTEST_RAN = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s[ \t]*\r?$")
_UNITTEST_SUMMARY = re.compile(r"(?m)^(OK|FAILED|NO TESTS RAN)(?: \(([^)\n]*)\))?[ \t]*\r?$")
_UNITTEST_DETAIL = re.compile(r"([a-z][a-z ]*?)=(\d+)")
PASS_VERIFIED = "passed_verified"
PASS_UNVERIFIED = "passed_unverified"
CI_UNVERIFIED = "ci_unverified"
PASS_STATUSES = (PASS_VERIFIED, PASS_UNVERIFIED)
ISOLATION_KIND = "landlock+netns"
ISOLATION_DISABLE_ENV = "NAROTH_DISABLE_ISOLATION"
IN_BAND_NO_SKILL_LINE = (
    "Tests reported success, but this run is not verified."
)
CI_UNTRUSTED_NOTE = (
    "Caller-supplied runs JSON is untrusted: no network call is made and no token "
    "is read, so this command cannot authenticate GitHub or verify a CI run, and "
    "it awards no skill."
)


def _landlock_abi() -> int:
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        return int(libc.syscall(444, 0, 0, 1))
    except (OSError, AttributeError):
        return -1


def _apply_landlock(root: Path) -> None:
    """Restrict this process to read/execute everywhere and writes under root."""
    if not sys.platform.startswith("linux"):
        raise OSError("Landlock requires Linux")
    libc = ctypes.CDLL(None, use_errno=True)
    abi = int(libc.syscall(444, 0, 0, 1))
    if abi < 1:
        raise OSError(ctypes.get_errno(), "Landlock unavailable")

    class RulesetAttr(ctypes.Structure):
        _fields_ = [("handled_access_fs", ctypes.c_uint64),
                    ("handled_access_net", ctypes.c_uint64)]

    class PathBeneath(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("allowed_access", ctypes.c_uint64),
                    ("parent_fd", ctypes.c_int32)]

    fs_exec, fs_write, fs_read, fs_readdir = 1 << 0, 1 << 1, 1 << 2, 1 << 3
    handled = sum(1 << bit for bit in range(13))
    if abi >= 2:
        handled |= 1 << 13
    if abi >= 3:
        handled |= 1 << 14
    net = 3 if abi >= 4 else 0
    attr = RulesetAttr(handled, net)
    fd = libc.syscall(444, ctypes.byref(attr), ctypes.sizeof(attr), 0)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "landlock_create_ruleset failed")
    try:
        def add(path: str, access: int) -> None:
            parent = os.open(path, os.O_PATH | os.O_CLOEXEC)
            try:
                rule = PathBeneath(access, parent)
                if libc.syscall(445, fd, 1, ctypes.byref(rule), 0) < 0:
                    raise OSError(ctypes.get_errno(), "landlock_add_rule failed: " + path)
            finally:
                os.close(parent)
        add("/", fs_exec | fs_read | fs_readdir)
        add("/dev/null", fs_read | fs_write)
        add(str(Path(root).resolve()), handled)
        for extra in ("/proc/self/uid_map", "/proc/self/gid_map", "/proc/self/setgroups"):
            try:
                add(extra, fs_write)
            except OSError:
                pass
        if libc.prctl(38, 1, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "no_new_privs failed")
        if libc.syscall(446, fd, 0) < 0:
            raise OSError(ctypes.get_errno(), "landlock_restrict_self failed")
    finally:
        os.close(fd)


def local_isolation_status() -> dict:
    """Check Landlock and an unprivileged user/network namespace for test runs."""
    if os.environ.get(ISOLATION_DISABLE_ENV, "").strip().lower() not in ("", "0", "false", "no"):
        return {"kind": ISOLATION_KIND, "available": False,
                "reason": "isolation disabled by " + ISOLATION_DISABLE_ENV}
    if not sys.platform.startswith("linux"):
        return {"kind": ISOLATION_KIND, "available": False,
                "reason": "Landlock requires Linux"}
    abi = _landlock_abi()
    if abi < 1:
        return {"kind": ISOLATION_KIND, "available": False,
                "reason": "Landlock is unavailable on this kernel"}
    unshare = shutil.which("unshare")
    if not unshare:
        return {"kind": ISOLATION_KIND, "available": False,
                "reason": "unshare command not found"}
    try:
        probe = subprocess.run(
            [unshare, "--user", "--map-current-user", "--net", "--",
             shutil.which("true") or "/bin/true"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"kind": ISOLATION_KIND, "available": False,
                "reason": "unshare probe failed: " + str(exc)}
    if probe.returncode != 0:
        lines = [line.strip() for line in (probe.stderr or "").splitlines() if line.strip()]
        detail = lines[-1] if lines else "exit code " + str(probe.returncode)
        return {"kind": ISOLATION_KIND, "available": False,
                "reason": "unshare user/network namespace unavailable: " + detail[:240]}
    return {"kind": ISOLATION_KIND, "available": True, "landlock_abi": abi,
            "unshare": unshare, "reason": None}


def _pass_status_for_selection(selection: dict, result: dict | None = None) -> str:
    """Return the pass label for one runner selection.

    Docker and a local isolation run are verified only when they really ran.
    Direct host runs, including full-access root or sudo runs, stay in-band.
    """
    if (isinstance(selection, dict) and selection.get("name") == "docker"
            and selection.get("sandbox") == "docker"):
        return PASS_VERIFIED
    if (isinstance(selection, dict) and selection.get("name") == "isolated-local"
            and selection.get("sandbox") == ISOLATION_KIND
            and isinstance(result, dict)
            and isinstance(result.get("isolation"), dict)
            and result["isolation"].get("kind") == ISOLATION_KIND
            and result["isolation"].get("applied") is True):
        return PASS_VERIFIED
    return PASS_UNVERIFIED


def evidence_label(record) -> str:
    """Return the evidence label carried by a receipt, report, or record.

    Only an explicit ``passed_verified`` label counts as verified. A missing or
    unknown label is treated as ``passed_unverified``. Carrying the label is
    required for every receipt, report, history entry, and derived record.
    """
    if isinstance(record, dict):
        label = record.get("evidence_label") or record.get("evidence")
        if isinstance(label, str) and label.strip():
            return label.strip()
    return PASS_UNVERIFIED


def is_verified_evidence(record, *, require_status: bool = True) -> bool:
    """Return True only for a record explicitly labelled passed_verified."""
    if evidence_label(record) != PASS_VERIFIED:
        return False
    if require_status and (not isinstance(record, dict)
                           or record.get("status") != PASS_VERIFIED):
        return False
    return False


class CiUnavailable(Exception):
    """CI evidence cannot be read for the requested commit or workflow."""


_CI_COMMIT_RE = re.compile(r"[0-9a-fA-F]{40}\Z")
_CI_MAX_RUNS = 500
_CI_FAILED_CONCLUSIONS = frozenset({"failure", "timed_out", "startup_failure"})


def load_ci_runs_document(document):
    """Return workflow run records from a GitHub API response or a list."""
    if isinstance(document, (str, bytes, bytearray)):
        try:
            data = json.loads(document)
        except (ValueError, TypeError, UnicodeError) as exc:
            raise CiUnavailable("CI runs document is not valid JSON") from exc
    else:
        data = document
    if isinstance(data, dict):
        if "workflow_runs" in data:
            runs = data.get("workflow_runs")
        elif "runs" in data:
            runs = data.get("runs")
        else:
            runs = None
    elif isinstance(data, (list, tuple)):
        runs = data
    else:
        runs = None
    if not isinstance(runs, (list, tuple)):
        raise CiUnavailable("CI runs document has no workflow_runs list")
    return [run for run in runs[:_CI_MAX_RUNS] if isinstance(run, dict)]


class JsonCiClient:
    """Offline CI client over a workflow-run document supplied by the caller.

    This client never reads a token and makes no network call. The document can
    be written by anyone, so its runs are untrusted input: they can never earn
    ``passed_verified`` or a skill. Tests use a fake client for the same rules.
    """

    def __init__(self, document):
        self._runs = load_ci_runs_document(document)

    def list_workflow_runs(self, workflow):
        return list(self._runs)


_CI_WORKFLOW_BASENAME = re.compile(r"[^/\\]+\.(?:ya?ml)\Z", re.IGNORECASE)


def _ci_workflow_kind(workflow: str) -> str | None:
    """Return 'path' or 'name'; refuse basenames and malformed paths."""
    wanted = str(workflow or "").strip()
    if not wanted:
        return None
    if "/" in wanted:
        if (wanted.startswith("/") or wanted.endswith("/")
                or any(part in ("", ".", "..") for part in wanted.split("/"))):
            return None
        return "path"
    if _CI_WORKFLOW_BASENAME.fullmatch(wanted):
        return None
    return "name"


def _ci_run_workflow_matches(run: dict, workflow: str) -> bool:
    """Require a present workflow path (or name) that matches exactly."""
    wanted = str(workflow or "").strip()
    kind = _ci_workflow_kind(wanted)
    if kind == "path":
        path = run.get("path") or run.get("workflow_path")
        if not isinstance(path, str) or not path.strip():
            return False
        return path.strip() == wanted
    if kind == "name":
        name = run.get("workflow_name") or run.get("name")
        if not isinstance(name, str) or not name.strip():
            return False
        return name.strip() == wanted
    return False


def _ci_head_commit_matches(run: dict, wanted_commit: str) -> bool:
    """If head_commit is present, its id must equal the exact 40-hex commit."""
    if "head_commit" not in run:
        return True
    head_commit = run.get("head_commit")
    if not isinstance(head_commit, dict):
        return False
    head_id = head_commit.get("id")
    if not isinstance(head_id, str):
        return False
    return head_id.lower() == wanted_commit


def _ci_receipt(status: str, *, commit, workflow, reason=None, **extra) -> dict:
    receipt = {
        "kind": "verify-ci",
        "status": status,
        "evidence": status,
        "verified": False,
        "authenticated": False,
        "note": CI_UNTRUSTED_NOTE,
        "commit": commit,
        "workflow": workflow,
        "run_id": None,
        "run_commit": None,
        "run_status": None,
        "conclusion": None,
        "other_commit_runs_refused": 0,
        "head_commit_runs_refused": 0,
        "reason": reason,
    }
    receipt.update(extra)
    receipt["evidence"] = receipt["status"]
    receipt["verified"] = False
    receipt["authenticated"] = False
    return receipt


def ci_receipt_verified(receipt) -> bool:
    """Return False: verify-ci has no authenticated evidence source.

    The command reads only a runs JSON file or stdin supplied by the caller.
    A file anyone can write proves nothing, so no verify-ci receipt is a
    verified pass and none may award a skill. A real authenticated GitHub read
    needs network access or a stored token; this command has neither.
    """
    return False


def verify_ci(commit: str, workflow: str, client) -> dict:
    """Inspect caller-supplied CI run records for one exact commit.

    The runs come from a caller-supplied file or stdin, so they cannot prove a
    CI run exists. Exactness checks still reject bad input: another commit, a
    mismatched ``head_commit.id``, a missing or non-exact workflow, an
    unfinished run, or any conclusion other than ``success``. A valid-looking
    success is labelled ``ci_unverified`` with exit 1 and no skill because no
    authenticated GitHub read is available (no network call, no token).
    """
    commit_text = commit if isinstance(commit, str) else ""
    workflow_text = workflow.strip() if isinstance(workflow, str) else ""
    if not _CI_COMMIT_RE.fullmatch(commit_text):
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason="commit must be a full 40-character hex SHA for an exact match",
        )
    if not workflow_text:
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason="workflow is required",
        )
    if _ci_workflow_kind(workflow_text) is None:
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason=(
                "workflow must be an exact full path such as "
                ".github/workflows/naroth-cli.yml, or an exact workflow name; "
                "a basename-only argument is refused and no basename match is accepted"
            ),
        )
    lister = getattr(client, "list_workflow_runs", None) if client is not None else None
    if not callable(lister):
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason="no CI workflow-run client is available",
        )
    try:
        raw_runs = lister(workflow_text)
    except Exception as exc:  # CI errors are refusals, never a pass
        reason = "CI evidence unavailable: " + (str(exc).strip() or type(exc).__name__)
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason=reason[:300],
        )
    try:
        if isinstance(raw_runs, dict):
            runs = load_ci_runs_document(raw_runs)
        elif isinstance(raw_runs, (list, tuple)):
            runs = [run for run in raw_runs[:_CI_MAX_RUNS] if isinstance(run, dict)]
        else:
            raise CiUnavailable("CI client returned no workflow runs list")
    except CiUnavailable as exc:
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason=str(exc)[:300],
        )
    if not runs:
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason="no CI workflow run found for this workflow",
        )
    wanted_commit = commit_text.lower()
    exact = []
    other_commit_refused = 0
    head_commit_refused = 0
    workflow_refused = 0
    for run in runs:
        run_commit = str(run.get("head_sha") or "")
        if run_commit.lower() != wanted_commit:
            other_commit_refused += 1
            continue
        if not _ci_head_commit_matches(run, wanted_commit):
            head_commit_refused += 1
            continue
        if not _ci_run_workflow_matches(run, workflow_text):
            workflow_refused += 1
            continue
        exact.append(run)
    if not exact:
        if head_commit_refused:
            reason = (
                f"no workflow run for commit {commit_text}; refused "
                f"{head_commit_refused} run(s) whose head_commit.id did not match "
                "the exact commit"
            )
        elif other_commit_refused:
            reason = (
                f"no workflow run for commit {commit_text}; refused "
                f"{other_commit_refused} run(s) for other commits"
            )
        elif workflow_refused:
            reason = (
                f"no workflow run for workflow {workflow_text} at commit {commit_text}; "
                f"refused {workflow_refused} run(s) for other or missing workflows"
            )
        else:
            reason = f"no workflow run for commit {commit_text}"
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason=reason, other_commit_runs_refused=other_commit_refused,
            head_commit_runs_refused=head_commit_refused,
        )

    def sort_key(run):
        number = run.get("run_number")
        run_id = run.get("id")
        return (
            number if isinstance(number, int) and not isinstance(number, bool) else 0,
            run_id if isinstance(run_id, int) and not isinstance(run_id, bool) else 0,
            str(run.get("created_at") or ""),
        )

    selected = max(exact, key=sort_key)
    run_commit = str(selected.get("head_sha") or "")
    run_id = selected.get("id")
    run_status = str(selected.get("status") or "")
    conclusion = selected.get("conclusion")
    conclusion_text = str(conclusion) if conclusion is not None else None
    base_extra = {
        "run_id": run_id if isinstance(run_id, int) and not isinstance(run_id, bool) else None,
        "run_commit": run_commit,
        "run_status": run_status or None,
        "conclusion": conclusion_text,
        "other_commit_runs_refused": other_commit_refused,
        "head_commit_runs_refused": head_commit_refused,
    }
    if run_commit.lower() != wanted_commit:
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason=f"refused run for another commit: {run_commit}", **base_extra,
        )
    if not _ci_head_commit_matches(selected, wanted_commit):
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason="refused run whose head_commit.id did not match the exact commit",
            **base_extra,
        )
    if run_status != "completed":
        return _ci_receipt(
            "incomplete_tests", commit=commit_text, workflow=workflow_text,
            reason=(
                f"workflow run {run_id} is not finished (status: "
                f"{run_status or 'missing'})"
            ),
            **base_extra,
        )
    if conclusion_text != "success":
        failed = conclusion_text in _CI_FAILED_CONCLUSIONS
        status = "tests_failed" if failed else "incomplete_tests"
        return _ci_receipt(
            status, commit=commit_text, workflow=workflow_text,
            reason=(
                f"workflow run {run_id} conclusion is "
                f"{conclusion_text or 'missing'}, not success"
            ),
            **base_extra,
        )
    return _ci_receipt(
        CI_UNVERIFIED, commit=commit_text, workflow=workflow_text,
        reason=(
            "caller-supplied runs JSON cannot prove a CI run: no authenticated "
            "GitHub read is available (no network call, no token), so no verified "
            "label or skill is awarded"
        ),
        **base_extra,
    )


class RunnerUnavailable(Exception):
    """The selected runner cannot be prepared without touching external state."""


def direct_warning(argv: list[str]) -> str:
    return (
        "WARNING: running project tests directly on the host WITHOUT a sandbox: "
        + shlex.join(argv)
        + ". This executes repository code with your user permissions and can read or write "
        "files outside the working copy. The code is not trusted."
    )


def isolated_warning(argv: list[str]) -> str:
    return (
        "WARNING: running project tests under local isolation (Landlock filesystem restrictions "
        "and a network namespace, without Docker): " + shlex.join(argv)
        + ". Writes are limited to the temporary test copy, and external network is blocked. "
        "This is not a Docker container."
    )


def full_access_warning(argv: list[str], *, run_as_root: bool = False, root_requested: bool = False,
                        euid: int | None = None) -> str:
    mode = "AS ROOT (uid 0)" if run_as_root else "as your user"
    text = (
        "WARNING: FULL ACCESS mode: running project tests directly on the host WITHOUT a container or sandbox, "
        + mode + ": " + shlex.join(argv) + ". This command can read or write files outside the target repository, "
        "and full-access edits can change files outside the target repository too. Docker isolation is bypassed."
    )
    if run_as_root and root_requested and euid not in (0, None):
        text += " Naroth asks for root with a normal sudo prompt; the password is handled by sudo and never stored."
    elif run_as_root:
        text += " The command runs as root because this CLI is running as root or sudo was requested."
    text += " Review changes before continuing."
    return text


def docker_warning(image_id: str, argv: list[str]) -> str:
    return (
        "WARNING: running project tests in a Docker container (image "
        + image_id
        + "): "
        + shlex.join(argv)
        + ". The container has no network, a read-only root, and a read-only test copy. "
        "Docker reduces risk but does not prove the code is safe."
    )


def docker_image_id(image: str) -> str:
    """Resolve an already-local Docker image to an exact ID. Never pulls."""
    docker = shutil.which("docker")
    if not docker:
        raise RunnerUnavailable("docker command not found")
    try:
        proc = subprocess.run(
            [docker, "image", "inspect", "--format", "{{.Id}}", image],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RunnerUnavailable(f"docker image inspection failed: {exc}") from exc
    if proc.returncode != 0:
        lines = [line.strip() for line in (proc.stderr or "").splitlines() if line.strip()]
        detail = lines[-1] if lines else f"exit code {proc.returncode}"
        raise RunnerUnavailable(f"docker image is not available locally (no pull attempted): {image} ({detail[:240]})")
    image_id = (proc.stdout or "").strip()
    if not _DIGEST.fullmatch(image_id):
        raise RunnerUnavailable(f"docker image did not resolve to a digest: {image}")
    return image_id


def choose_runner(allow_tests: bool, docker_image: str, *, full_access: bool = False,
                  root_requested: bool = False, euid: int | None = None) -> dict:
    """Pick Docker when usable, direct only with explicit approval, else skip.

    Full access is an explicit opt-in launch mode. It selects direct host
    execution so tests and edits can reach outside the target repository.
    """
    if root_requested and not full_access:
        raise RunnerUnavailable("--root requires --full-access; default mode stays limited")
    actual_euid = os.geteuid() if euid is None else euid
    if full_access:
        return {
            "name": "direct-unsandboxed",
            "sandbox": "none",
            "docker": {"available": False, "image": docker_image, "image_id": None,
                       "reason": "full-access bypasses Docker and container isolation"},
            "reason": "full-access: direct host execution; commands and edits can reach outside the target repository.",
            "isolation": {"kind": ISOLATION_KIND, "available": False,
                          "reason": "full-access bypasses local isolation"},
            "full_access": True,
            "root_requested": bool(root_requested),
            "run_as_root": bool(root_requested or actual_euid == 0),
            "euid": actual_euid,
        }
    try:
        image_id = docker_image_id(docker_image)
    except RunnerUnavailable as exc:
        docker = {"available": False, "image": docker_image, "image_id": None, "reason": str(exc)}
    else:
        docker = {"available": True, "image": docker_image, "image_id": image_id, "reason": None}
    if docker["available"]:
        return {"name": "docker", "sandbox": "docker", "docker": docker, "reason": None,
                "full_access": False, "root_requested": False, "run_as_root": False, "euid": actual_euid}
    if allow_tests:
        isolation = local_isolation_status()
        if isolation["available"]:
            return {
                "name": "isolated-local",
                "sandbox": ISOLATION_KIND,
                "isolation": isolation,
                "docker": docker,
                "reason": "Docker unavailable (" + docker["reason"] + "); --allow-tests given; local isolation selected (" + ISOLATION_KIND + ").",
                "full_access": False,
                "root_requested": False,
                "run_as_root": False,
                "euid": actual_euid,
            }
        return {
            "name": "direct-unsandboxed",
            "sandbox": "none",
            "isolation": isolation,
            "docker": docker,
            "reason": "Docker unavailable (" + docker["reason"] + "); --allow-tests given; local isolation unavailable: " + str(isolation.get("reason") or "unknown reason") + ".",
            "full_access": False,
            "root_requested": False,
            "run_as_root": bool(actual_euid == 0),
            "euid": actual_euid,
        }
    return {
        "name": "skipped",
        "sandbox": "none",
        "docker": docker,
        "reason": (
            "tests not run: " + docker["reason"]
            + ". Pass --allow-tests to run them directly on the host, or install Docker "
            "and preload the image (" + docker_image + ")."
        ),
        "full_access": False, "root_requested": False, "run_as_root": False, "euid": actual_euid,
    }


def preauthenticate_sudo() -> str:
    """Use a normal sudo prompt to authorize root tests, without storing a password.

    sudo handles the prompt on the owner's terminal. Naroth only checks that
    authentication succeeded and then runs the configured test argv with sudo.
    """
    sudo = shutil.which("sudo")
    if not sudo:
        raise RunnerUnavailable("sudo command not found; cannot run tests as root")
    try:
        proc = subprocess.run([sudo, "-v"], check=False, env=os.environ.copy())
    except (OSError, subprocess.SubprocessError) as exc:
        raise RunnerUnavailable(f"sudo authentication could not start: {exc}") from exc
    if proc.returncode != 0:
        raise RunnerUnavailable("sudo authentication failed or was cancelled; tests were not run")
    return sudo


def root_command(sudo: str, argv: list[str]) -> list[str]:
    """Build an explicit sudo command for the configured test argv."""
    return [sudo, "--", *argv]


def build_docker_command(docker: str, name: str, image_id: str, work: Path, argv: list[str]) -> list[str]:
    """Build a bounded, networkless, read-only container command."""
    if not _DIGEST.fullmatch(image_id):
        raise RunnerUnavailable("Docker image must be resolved to an exact digest")
    if not _NAME.fullmatch(name):
        raise RunnerUnavailable("invalid Docker container name")
    source = str(Path(work).resolve())
    if "," in source or any(ord(c) < 32 for c in source):
        raise RunnerUnavailable("working copy path contains a character that Docker mount syntax cannot carry")
    return [
        docker,
        "run", "--rm", "--pull", "never", "--name", name,
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--pids-limit", "128",
        "--memory", "512m", "--memory-swap", "512m", "--cpus", "1",
        "--user", "65534:65534", "--ipc", "none", "--log-driver", "none",
        "--ulimit", "nofile=256:256", "--ulimit", "core=0:0",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m",
        "--mount", f"type=bind,source={source},target=/work,readonly",
        "--workdir", "/work",
        "--env", "PYTHONDONTWRITEBYTECODE=1", "--env", "HOME=/tmp", "--env", "LANG=C.UTF-8",
        image_id,
        *argv,
    ]


def _docker_proof_mount(command: list[str], image_id: str, proof_dir: Path) -> list[str]:
    """Attach stdin and a writable proof mount just before the image id."""
    try:
        index = command.index(image_id)
    except ValueError:
        return command
    mount = [
        "-i",
        "--mount",
        f"type=bind,source={proof_dir.resolve()},target=/naroth-proof",
    ]
    return [*command[:index], *mount, *command[index:]]


def _limits(isolate_root: Path | None = None):
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_TEST_LOG_BYTES, MAX_TEST_LOG_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if isolate_root is not None:
        _apply_landlock(isolate_root)


def _read_log(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_TEST_LOG_BYTES)
    except OSError:
        return ""
    return repo.clip(raw.decode("utf-8", "replace"), MAX_TEST_OUTPUT)


def _base_result(phase: str, runner: str, sandbox: str, argv: list[str], log_path: Path, warning: str) -> dict:
    return {
        "phase": phase,
        "runner": runner,
        "sandbox": sandbox,
        "command": list(argv),
        "status": "error",
        "evidence": "not_run",
        "exit_code": None,
        "seconds": 0.0,
        "output": "",
        "log_path": str(log_path),
        "warning": warning,
    }


def _terminate_process_group(proc: subprocess.Popen, *, grace: float = 2.0) -> None:
    """Terminate the whole test process group and wait until it is gone."""
    pgid = proc.pid
    try:
        os.killpg(pgid, signal.SIGTERM)
    except OSError:
        pass
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        try:
            proc.poll()
            os.killpg(pgid, 0)
        except ProcessLookupError:
            break
        except OSError:
            break
        except KeyboardInterrupt:
            continue
        try:
            time.sleep(0.05)
        except KeyboardInterrupt:
            continue
    try:
        os.killpg(pgid, signal.SIGKILL)
    except OSError:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    except KeyboardInterrupt:
        try:
            proc.wait(timeout=5)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            pass
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            break
        except OSError:
            break
        except KeyboardInterrupt:
            continue
        try:
            time.sleep(0.05)
        except KeyboardInterrupt:
            continue


def _run_process(executable: list[str], *, cwd: Path, log_path: Path, timeout: int,
                 env: dict | None = None, pass_fds: tuple[int, ...] = (),
                 stdin_data: bytes | None = None, isolate_root: Path | None = None) -> tuple[int | None, bool, str | None]:
    """Run one bounded command with output on disk and process-group timeout."""
    preexec = _limits if isolate_root is None else (lambda: _limits(isolate_root))
    try:
        with log_path.open("wb") as log:
            try:
                proc = subprocess.Popen(
                    executable,
                    cwd=str(cwd),
                    stdin=subprocess.PIPE if stdin_data is not None else subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env=env,
                    pass_fds=tuple(pass_fds),
                    start_new_session=True,
                    preexec_fn=preexec,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                log.write(("runner error: " + str(exc) + "\n").encode("utf-8", "replace"))
                return None, False, str(exc)
            if stdin_data is not None and proc.stdin is not None:
                try:
                    proc.stdin.write(stdin_data)
                    proc.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass
                finally:
                    try:
                        proc.stdin.close()
                    except OSError:
                        pass
            timed_out = False
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                try:
                    proc.wait(timeout=5)
                except KeyboardInterrupt:
                    _terminate_process_group(proc)
                    raise
            except KeyboardInterrupt:
                _terminate_process_group(proc)
                raise
            return proc.returncode, timed_out, None
    except OSError as exc:
        return None, False, str(exc)


_SHELL_EXECUTABLES = frozenset({
    "sh", "bash", "dash", "zsh", "ksh", "mksh", "fish", "csh", "tcsh",
    "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe",
})
_PYTHON_EXE = re.compile(r"python(?:\d+(?:\.\d+)*)?(?:\.exe)?\Z")


def _base_token(token: str) -> str:
    return os.path.basename(str(token).replace("\\", "/")).lower()


def _is_python_executable(token: str) -> bool:
    return _PYTHON_EXE.fullmatch(_base_token(token)) is not None


def _strip_env_prefix(texts: list[str]) -> list[str]:
    if not texts or _base_token(texts[0]) not in ("env", "env.exe"):
        return texts
    index = 1
    while index < len(texts):
        token = texts[index]
        if token == "--":
            return texts[index + 1:]
        if token in ("-u", "--unset", "-C", "--chdir", "-P") and index + 1 < len(texts):
            index += 2
            continue
        if token.startswith("-"):
            index += 1
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", token):
            index += 1
            continue
        return texts[index:]
    return []


def _is_unittest_command(argv: list[str]) -> bool:
    texts = [str(part) for part in argv]
    if not texts:
        return False
    first = _base_token(texts[0])
    if first in _SHELL_EXECUTABLES:
        return False
    if first in ("unittest", "unittest.py"):
        return True
    rest = _strip_env_prefix(texts)
    if not rest or _base_token(rest[0]) in _SHELL_EXECUTABLES:
        return False
    if not _is_python_executable(rest[0]):
        return False
    index = 1
    while index < len(rest):
        token = rest[index]
        low = token.lower()
        if low == "-m":
            if index + 1 >= len(rest):
                return False
            module = rest[index + 1].lower()
            return module in ("unittest", "unittest.py")
        if low in ("-c", "-"):
            return False
        if low == "--":
            return False
        if low.startswith("-"):
            if low in ("-w", "-x", "--check-hash-based-pycs") and index + 1 < len(rest):
                index += 2
                continue
            index += 1
            continue
        return False
    return False


def _is_test_script_command(argv: list[str]) -> bool:
    texts = [str(part) for part in argv]
    if not texts or _base_token(texts[0]) in _SHELL_EXECUTABLES:
        return False
    rest = _strip_env_prefix(texts)
    if not rest or not _is_python_executable(rest[0]):
        return False
    index = 1
    while index < len(rest):
        token = rest[index]
        low = token.lower()
        if low in ("-c", "-m", "-"):
            return False
        if low in ("-w", "-x") and index + 1 < len(rest):
            index += 2
            continue
        if low.startswith("-"):
            index += 1
            continue
        base = _base_token(token)
        return base.endswith(".py") and (
            base.startswith("test_") or base.endswith("_test.py") or base in ("tests.py", "test.py"))
    return False


_UNITTEST_RECORD_PREFIX = "NAROTH-UNITTEST-RECORD "
_UNITTEST_WRAPPER_CODE = r'''
def _naroth_entry():
    import importlib as _naroth_importlib
    import json as _naroth_json
    import os as _naroth_os
    import sys as _naroth_sys
    import unittest.runner as _naroth_runner
    globals().pop("_naroth_entry", None)
    _naroth_state = {"first": False, "ran": None, "successful": None, "tamper": False}
    def _naroth_audit(event, args):
        try:
            if event in ("open", "os.listdir", "os.scandir") and args:
                target = args[0]
                if isinstance(target, bytes):
                    target = target.decode("utf-8", "replace")
                if isinstance(target, str) and "/proc/" in target:
                    _naroth_state["tamper"] = True
        except Exception:
            pass
    _naroth_sys.addaudithook(_naroth_audit)
    def _naroth_write(data):
        try:
            _line = "NAROTH-UNITTEST-RECORD " + _naroth_json.dumps(data, sort_keys=True) + "\n"
            _naroth_sys.stdout.flush()
            _naroth_sys.stderr.flush()
            _naroth_os.write(1, _line.encode("utf-8"))
        except Exception:
            pass
    def _naroth_emit_result(result):
        try:
            _ok = bool(result.wasSuccessful())
            _ran = int(result.testsRun)
            _naroth_state["ran"] = _ran
            _naroth_state["successful"] = _ok
            _naroth_state["first"] = True
            _naroth_write({
                "marker": "naroth-unittest",
                "kind": "result",
                "ran": _ran,
                "failures": len(result.failures),
                "errors": len(result.errors),
                "skipped": len(getattr(result, "skipped", ()) or ()),
                "successful": _ok,
                "tamper": bool(_naroth_state.get("tamper")),
            })
        except Exception:
            pass
    def _naroth_emit_terminal():
        if not _naroth_state.get("first"):
            return
        _naroth_write({
            "marker": "naroth-unittest",
            "kind": "terminal",
            "ran": _naroth_state.get("ran"),
            "successful": _naroth_state.get("successful"),
            "tamper": bool(_naroth_state.get("tamper")),
        })
    _naroth_orig_run = _naroth_runner.TextTestRunner.run
    class _NarothRunner(_naroth_runner.TextTestRunner):
        def run(self, test):
            _result = _naroth_orig_run(self, test)
            _naroth_emit_result(_result)
            return _result
    _naroth_um = _naroth_importlib.import_module("unittest.main")
    _naroth_sys.argv[0] = "python -m unittest"
    try:
        _naroth_um.main(module=None, testRunner=_NarothRunner)
    except SystemExit:
        _naroth_emit_terminal()
        raise
    _naroth_emit_terminal()
_naroth_entry()
'''
_UNITTEST_SUPERVISOR_FUNCTION = r'''def _naroth_supervise():
    import ctypes as _ns_ctypes
    import json as _ns_json
    import os as _ns_os
    import signal as _ns_signal
    import subprocess as _ns_subprocess
    import sys as _ns_sys

    try:
        _ns_libc = _ns_ctypes.CDLL("libc.so.6", use_errno=True)
        _ns_libc.prctl(4, 0, 0, 0, 0)
    except Exception:
        pass

    def _ns_write_all(fd, blob):
        view = memoryview(blob)
        while view:
            count = _ns_os.write(fd, view)
            if count <= 0:
                raise OSError("short write")
            view = view[count:]

    def _ns_counts(data, *, terminal=False):
        if not isinstance(data, dict) or data.get("marker") != "naroth-unittest":
            return None
        if terminal:
            if data.get("kind") != "terminal":
                return None
        elif data.get("kind") != "result":
            return None
        if data.get("tamper") not in (False, None):
            return None
        if not isinstance(data.get("successful"), bool):
            return None
        ran = data.get("ran")
        if not isinstance(ran, int) or isinstance(ran, bool) or ran < 0:
            return None
        counts = {"ran": ran, "successful": data["successful"]}
        if terminal:
            return counts
        for key in ("failures", "errors", "skipped"):
            value = data.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return None
            counts[key] = value
        return counts

    def _ns_report(token, fd, path, counts, complete):
        if not token:
            return
        try:
            if complete:
                post = _ns_os.urandom(16).hex()
                first = {
                    "t": token,
                    "post": post,
                    "ran": counts["ran"],
                    "failures": counts["failures"],
                    "errors": counts["errors"],
                    "skipped": counts["skipped"],
                    "successful": counts["successful"],
                }
                terminal = {
                    "t": token,
                    "post": post,
                    "ran": counts["ran"],
                    "successful": counts["successful"],
                    "terminal": True,
                }
                blob = (_ns_json.dumps(first, sort_keys=True) + "\n"
                        + _ns_json.dumps(terminal, sort_keys=True) + "\n")
            else:
                incomplete = {
                    "t": token,
                    "ran": counts["ran"],
                    "failures": counts["failures"],
                    "errors": counts["errors"],
                    "skipped": counts["skipped"],
                    "successful": counts["successful"],
                }
                blob = _ns_json.dumps(incomplete, sort_keys=True) + "\n"
            raw = blob.encode("utf-8")
            if fd is not None:
                try:
                    _ns_write_all(int(fd), raw)
                    return
                except OSError:
                    pass
            if isinstance(path, str) and path:
                with open(path, "w", encoding="utf-8") as stream:
                    stream.write(blob)
        except Exception:
            pass

    line = _ns_sys.stdin.readline()
    try:
        cfg = _ns_json.loads(line) if line else {}
    except Exception:
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    token = str(cfg.get("t") or "")
    parent_fd = cfg.get("fd")
    parent_path = cfg.get("p")
    child_argv = cfg.get("argv")
    del cfg, line
    first = None
    terminal_counts = None
    terminal_matched = False
    bad = False
    rc = 127
    proc = None
    try:
        if (not isinstance(child_argv, list) or not child_argv or not token
                or (parent_fd is None and not parent_path)):
            raise ValueError("missing supervisor configuration")
        child_env = _ns_os.environ.copy()
        child_env.pop("NAROTH_UNITTEST_SUPERVISOR", None)
        child_env.pop("NAROTH_UNITTEST_CHILD", None)
        proc = _ns_subprocess.Popen(
            [str(part) for part in child_argv],
            stdin=_ns_subprocess.DEVNULL,
            stdout=_ns_subprocess.PIPE,
            stderr=_ns_subprocess.STDOUT,
            env=child_env,
            close_fds=True,
            pass_fds=(),
        )
        prefix = b"NAROTH-UNITTEST-RECORD "
        out_fd = 1
        buffer = b""
        records = 0
        stream = proc.stdout
        while True:
            chunk = _ns_os.read(stream.fileno(), 65536)
            if not chunk:
                break
            buffer += chunk
            while b"\n" in buffer:
                line_bytes, buffer = buffer.split(b"\n", 1)
                line_bytes += b"\n"
                if line_bytes.startswith(prefix):
                    records += 1
                    try:
                        parsed = _ns_json.loads(
                            line_bytes[len(prefix):].decode("utf-8", "replace")
                        )
                    except Exception:
                        parsed = None
                    if isinstance(parsed, dict) and parsed.get("kind") == "result":
                        counts = _ns_counts(parsed)
                        if first is None and counts is not None:
                            first = counts
                        else:
                            bad = True
                    elif isinstance(parsed, dict) and parsed.get("kind") == "terminal":
                        counts = _ns_counts(parsed, terminal=True)
                        if terminal_counts is None and counts is not None:
                            terminal_counts = counts
                        else:
                            bad = True
                    else:
                        bad = True
                    if records > 2:
                        bad = True
                else:
                    try:
                        _ns_write_all(out_fd, line_bytes)
                    except OSError:
                        pass
        if buffer:
            if buffer.startswith(prefix):
                bad = True
            else:
                try:
                    _ns_write_all(out_fd, buffer)
                except OSError:
                    pass
        try:
            stream.close()
        except OSError:
            pass
        if (terminal_counts is not None and first is not None
                and terminal_counts.get("ran") == first.get("ran")
                and terminal_counts.get("successful") == first.get("successful")):
            terminal_matched = True
        rc = proc.wait()
        proc = None
    except Exception as exc:
        try:
            _ns_sys.stderr.write("supervisor error: " + str(exc) + "\n")
            _ns_sys.stderr.flush()
        except Exception:
            pass
        bad = True
        if proc is not None:
            try:
                rc = proc.wait()
            except Exception:
                rc = 127
    finally:
        if first is not None and not bad:
            _ns_report(token, parent_fd, parent_path, first, terminal_matched)
        if parent_fd is not None:
            try:
                _ns_os.close(int(parent_fd))
            except OSError:
                pass
    if rc < 0:
        try:
            _ns_sys.stdout.flush()
            _ns_sys.stderr.flush()
            _ns_signal.signal(-rc, _ns_signal.SIG_DFL)
            _ns_os.kill(_ns_os.getpid(), -rc)
        except Exception:
            _ns_os._exit(128 - rc)
    try:
        _ns_sys.stdout.flush()
        _ns_sys.stderr.flush()
    except Exception:
        pass
    _ns_os._exit(rc if 0 <= rc <= 255 else 1)
'''
_UNITTEST_SUPERVISOR_CODE = _UNITTEST_SUPERVISOR_FUNCTION + "\n_naroth_supervise()\n"
_UNITTEST_SITECUSTOMIZE_CODE = (
    "import os as _naroth_marker_os\n"
    + _UNITTEST_SUPERVISOR_FUNCTION
    + "if (_naroth_marker_os.environ.get('NAROTH_UNITTEST_SUPERVISOR') == '1'\n"
    "        and _naroth_marker_os.environ.get('NAROTH_UNITTEST_CHILD') != '1'):\n"
    "    _naroth_supervise()\n"
)


def _unittest_wrapper_argv(argv: list[str], code: str) -> list[str] | None:
    """Replace python -m unittest with a wrapper that records real completion."""
    texts = [str(part) for part in argv]
    if not _is_unittest_command(texts):
        return None
    start = 0
    if texts and _base_token(texts[0]) in ("env", "env.exe"):
        index = 1
        while index < len(texts):
            token_text = texts[index]
            if token_text == "--":
                index += 1
                break
            if token_text in ("-u", "--unset", "-C", "--chdir", "-P") and index + 1 < len(texts):
                index += 2
                continue
            if token_text.startswith("-"):
                index += 1
                continue
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", token_text):
                index += 1
                continue
            break
        start = index
    rest = texts[start:]
    if not rest:
        return None
    if _base_token(rest[0]) in ("unittest", "unittest.py"):
        return [*texts[:start], sys.executable, "-c", code, *rest[1:]]
    if not _is_python_executable(rest[0]):
        return None
    index = 1
    while index < len(rest):
        low = rest[index].lower()
        if low == "-m":
            if index + 1 >= len(rest):
                return None
            if rest[index + 1].lower() not in ("unittest", "unittest.py"):
                return None
            prefix = texts[:start] + rest[:index]
            return [*prefix, "-c", code, *rest[index + 2:]]
        if low in ("-c", "-", "--"):
            return None
        if low in ("-w", "-x", "--check-hash-based-pycs") and index + 1 < len(rest):
            index += 2
            continue
        if low.startswith("-"):
            index += 1
            continue
        return None
    return None


def _read_proof_pipe(fd) -> bytes:
    if fd is None:
        return b""
    chunks = []
    total = 0
    try:
        os.set_blocking(fd, False)
    except OSError:
        pass
    while total < 4096:
        try:
            chunk = os.read(fd, 4096 - total)
        except (BlockingIOError, InterruptedError):
            break
        except OSError:
            break
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


def _read_proof_file(path) -> bytes:
    try:
        raw = Path(path).read_bytes()
    except (OSError, ValueError, TypeError):
        return b""
    return raw if len(raw) <= 4096 else b""


def _parse_unittest_proof(raw, token: str) -> dict | None:
    if not token or raw is None:
        return None
    if isinstance(raw, bytes):
        if len(raw) > 4096:
            return None
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if not isinstance(raw, str) or len(raw) > 4096:
        return None
    lines = [line for line in raw.splitlines() if line.strip()]
    if not lines or len(lines) > 2:
        return None
    try:
        data = json.loads(lines[0])
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("t") != token:
        return None
    if not isinstance(data.get("successful"), bool):
        return None
    proof = {"successful": data["successful"], "terminal": False}
    for key in ("ran", "failures", "errors", "skipped"):
        value = data.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return None
        proof[key] = value
    post = data.get("post")
    if not isinstance(post, str) or not post or len(post) > 128:
        post = ""
    proof["post"] = post
    if len(lines) == 2 and post:
        try:
            terminal = json.loads(lines[1])
        except (ValueError, TypeError):
            terminal = None
        if (isinstance(terminal, dict)
                and terminal.get("t") == token
                and terminal.get("terminal") is True
                and terminal.get("post") == post
                and terminal.get("ran") == proof["ran"]
                and isinstance(terminal.get("ran"), int)
                and not isinstance(terminal.get("ran"), bool)
                and isinstance(terminal.get("successful"), bool)
                and terminal.get("successful") == proof["successful"]):
            proof["terminal"] = True
    return proof


def _proof_counts_match(proof: dict, counts: dict) -> bool:
    return all(proof.get(key) == counts.get(key)
               for key in ("ran", "failures", "errors", "skipped"))


def _remove_proof_path(path) -> None:
    try:
        candidate = Path(path)
        if candidate.is_dir() and not candidate.is_symlink():
            shutil.rmtree(candidate, ignore_errors=True)
        else:
            candidate.unlink()
    except (OSError, ValueError, TypeError):
        pass


def _parse_unittest_output(output: str):
    """Parse unittest summary counts. Return None when output is not unittest."""
    ran_matches = list(_UNITTEST_RAN.finditer(output))
    summary_matches = list(_UNITTEST_SUMMARY.finditer(output))
    if not ran_matches and not summary_matches:
        return None
    if len(ran_matches) > 1 or len(summary_matches) > 1:
        return {"status": "incomplete_tests",
                "reason": "unittest output contains more than one summary; printed summaries are not trusted",
                "counts": None}
    if not ran_matches:
        return {"status": "incomplete_tests",
                "reason": "unittest summary is missing the Ran N tests line", "counts": None}
    ran_match = ran_matches[0]
    ran = int(ran_match.group(1))
    counts = {"ran": ran, "failures": 0, "errors": 0, "skipped": 0}
    if not summary_matches:
        return {"status": "incomplete_tests",
                "reason": "unittest output has no final OK/FAILED summary (possible early exit)",
                "counts": counts}
    summary = summary_matches[0]
    if summary.start() < ran_match.end():
        return {"status": "incomplete_tests",
                "reason": "unittest final summary appears before the Ran tests line", "counts": None}
    trailing = output[summary.end():]
    if trailing not in ("", "\n", "\r\n"):
        return {"status": "incomplete_tests",
                "reason": "unittest wrote output after the final summary", "counts": counts}
    word = summary.group(1)
    detail = (summary.group(2) or "").strip()
    for name, value in _UNITTEST_DETAIL.findall(detail):
        key = name.strip().lower()
        if key in counts:
            counts[key] = int(value)
    if word == "NO TESTS RAN" or ran == 0:
        return {"status": "no_tests", "reason": "unittest reported 0 tests", "counts": counts}
    if word == "FAILED" or counts["failures"] or counts["errors"]:
        return {"status": "failed",
                "reason": f"unittest reported failures={counts['failures']} errors={counts['errors']}",
                "counts": counts}
    if counts["skipped"]:
        return {"status": "tests_skipped",
                "reason": f"unittest reported skipped={counts['skipped']}; skipped tests are not a pass",
                "counts": counts}
    if word == "OK" and not detail:
        return {"status": "passed", "reason": None, "counts": counts}
    return {"status": "incomplete_tests",
            "reason": "unittest summary has non-pass details: " + (word + (" (" + detail + ")" if detail else "")).strip(),
            "counts": counts}


def _signal_name(rc: int) -> str | None:
    if not isinstance(rc, int) or isinstance(rc, bool) or rc >= 0:
        return None
    try:
        return signal.Signals(-rc).name
    except (ValueError, TypeError):
        return f"signal {-rc}"


def _classify_exit(argv: list[str], rc: int, output: str, *, require_test_evidence: bool = False,
                   unittest_proof=False):
    parsed = _parse_unittest_output(output)
    expected = _is_unittest_command(argv)
    killed_by = _signal_name(rc)
    if killed_by:
        if expected:
            return (
                "failed",
                f"unittest command killed by {killed_by} (exit code {rc}) without a complete unittest summary",
                None,
            )
        return "failed", f"test process killed by {killed_by} (exit code {rc})", None
    untrusted_summary = (parsed is not None and not expected
                         and not _is_test_script_command(argv))
    if require_test_evidence and not expected:
        if rc == 0:
            if untrusted_summary:
                return (
                    "no_tests",
                    "non-unittest command printed a unittest-looking summary; a pass requires a real unittest command",
                    None,
                )
            return (
                "no_tests",
                "configured test command is not a unittest command; no real test run was verified",
                None,
            )
        return "failed", f"process exited with code {rc}", None
    if untrusted_summary:
        if rc != 0:
            return "failed", f"process exited with code {rc}", None
        return (
            "no_tests",
            "non-unittest command printed unittest-looking output; a pass requires a real unittest command",
            None,
        )
    if (parsed is not None and not expected
            and parsed["status"] == "incomplete_tests" and parsed.get("counts") is None):
        # A bare OK/FAILED word without a Ran line is not a real unittest run.
        parsed = None
    if parsed is None:
        if expected:
            if rc == 0:
                return "incomplete_tests", "unittest command produced no complete unittest summary: no final OK/FAILED summary (possible early exit)", None
            return "failed", f"unittest command exited with code {rc} without a complete unittest summary", None
        if rc != 0:
            return "failed", f"process exited with code {rc}", None
        if not output.strip():
            return "no_tests", "process exited with code 0 without test output; no tests were verified", None
        return "passed", None, None
    status = parsed["status"]
    reason = parsed["reason"]
    counts = parsed["counts"]
    proof = unittest_proof if isinstance(unittest_proof, dict) else None
    if rc != 0 and status == "passed":
        return "failed", f"unittest reported OK but process exited with code {rc}", counts
    if expected and status != "incomplete_tests" and counts is not None and proof is not None:
        if not _proof_counts_match(proof, counts):
            return (
                "incomplete_tests",
                "unittest summary counts do not match the completed TestResult counts",
                counts,
            )
    if status == "passed" and expected:
        if proof is None:
            return (
                "incomplete_tests",
                "unittest command exited before unittest reported its own result; "
                "printed summaries are not trusted without completion proof",
                counts,
            )
        if not proof.get("successful"):
            return (
                "incomplete_tests",
                "unittest completed TestResult was not successful",
                counts,
            )
        if not proof.get("terminal"):
            return (
                "passed_untrusted",
                "unittest reported OK but the wrapper did not return normally to write the terminal proof record",
                counts,
            )
    return status, reason, counts


def _cleanup_container(docker: str, name: str) -> None:
    try:
        subprocess.run(
            [docker, "rm", "-f", name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _unittest_argv_args(argv: list[str]) -> list[str] | None:
    texts = [str(part) for part in argv]
    if not texts:
        return None
    if _base_token(texts[0]) in ("unittest", "unittest.py"):
        return texts[1:]
    rest = _strip_env_prefix(texts)
    if not rest or not _is_python_executable(rest[0]):
        return None
    index = 1
    while index < len(rest):
        low = rest[index].lower()
        if low == "-m":
            if index + 1 < len(rest) and rest[index + 1].lower() in ("unittest", "unittest.py"):
                return rest[index + 2:]
            return None
        if low in ("-c", "-"):
            return None
        if low in ("-w", "-x", "--check-hash-based-pycs") and index + 1 < len(rest):
            index += 2
            continue
        if low.startswith("-"):
            index += 1
            continue
        return None
    return None


def _unittest_class_data(tree: ast.AST):
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    memo = {}

    def is_testcase(name: str, stack: set[str]) -> bool:
        if name in memo:
            return memo[name]
        node = classes.get(name)
        if node is None or name in stack:
            return False
        result = False
        for base in node.bases:
            if isinstance(base, ast.Name):
                base_name = base.id
            elif isinstance(base, ast.Attribute):
                base_name = base.attr
            else:
                continue
            if base_name.endswith("TestCase"):
                result = True
                break
            if base_name in classes and is_testcase(base_name, stack | {name}):
                result = True
                break
        memo[name] = result
        return result

    method_cache = {}

    def methods_for(name: str, stack: set[str]) -> dict:
        if name in method_cache:
            return method_cache[name]
        node = classes.get(name)
        if node is None or name in stack:
            return {}
        merged = {}
        for base in node.bases:
            if isinstance(base, ast.Name):
                base_name = base.id
            elif isinstance(base, ast.Attribute):
                base_name = base.attr
            else:
                continue
            if base_name in classes:
                merged.update(methods_for(base_name, stack | {name}))
        for item in node.body:
            if (isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and item.name.startswith("test")):
                merged[item.name] = item
        method_cache[name] = merged
        return merged

    return classes, is_testcase, methods_for


def _count_test_methods_in_file(path: Path, *, class_name: str | None = None,
                                method_name: str | None = None) -> int | None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(tree, ast.Module):
        return None
    classes, is_testcase, methods_for = _unittest_class_data(tree)
    testcase_names = [name for name in classes if is_testcase(name, set())]
    if class_name is not None:
        if class_name not in classes or class_name not in testcase_names:
            return 0
        methods = methods_for(class_name, set())
        if method_name is not None:
            return 1 if method_name.startswith("test") and method_name in methods else 0
        return len(methods)
    return sum(len(methods_for(name, set())) for name in testcase_names)


def _resolve_unittest_target(target: str, work: Path) -> tuple[Path, str | None, str | None] | None:
    text = str(target)
    while text.startswith("./"):
        text = text[2:]
    if not text:
        return None
    root = work.resolve()
    if text.endswith(".py") or "/" in text or "\\" in text:
        candidate = (work / text).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            return None
        if candidate.is_file():
            return candidate, None, None
        return None
    parts = [part for part in text.split(".") if part]
    if not parts:
        return None
    for split in range(len(parts), 0, -1):
        module_parts = parts[:split]
        candidate = work.joinpath(*module_parts).with_suffix(".py")
        if candidate.is_file():
            rest = parts[split:]
            if len(rest) > 2:
                return None
            class_name = rest[0] if rest else None
            method_name = rest[1] if len(rest) > 1 else None
            return candidate.resolve(), class_name, method_name
    return None


def _count_discovery_methods(start: Path, pattern: str) -> int | None:
    if not start.is_dir():
        return None
    total = 0
    for root, dirs, files in os.walk(start):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith("."))
        for name in sorted(files):
            if not fnmatch.fnmatchcase(name, pattern):
                continue
            count = _count_test_methods_in_file(Path(root) / name)
            if count is None:
                return None
            total += count
    return total


def _count_unittest_methods(argv: list[str], work: Path) -> int | None:
    """Count test methods in the configured unittest sources without running them."""
    args = _unittest_argv_args(argv)
    if args is None:
        return None
    boolean_flags = {
        "-v", "--verbose", "-q", "--quiet", "-f", "--failfast",
        "-c", "--catch", "-b", "--buffer", "--locals",
    }
    value_flags = {"-k", "--durations", "--durations-test"}
    index = 0
    while index < len(args):
        token = args[index]
        low = token.lower()
        if token == "--":
            index += 1
            break
        if low in ("-h", "--help"):
            return None
        if low in boolean_flags:
            index += 1
            continue
        if low in value_flags:
            index += 2
            continue
        if low.startswith("--") and "=" in token and token.split("=", 1)[0].lower() in value_flags:
            index += 1
            continue
        if low.startswith("-"):
            index += 1
            continue
        break
    rest = args[index:]
    root = work.resolve()
    if not rest:
        return _count_discovery_methods(root, "test*.py")
    if rest[0].lower() == "discover":
        start = "."
        pattern = "test*.py"
        positionals = []
        index = 1
        while index < len(rest):
            token = rest[index]
            low = token.lower()
            if token == "--":
                positionals.extend(rest[index + 1:])
                break
            if low in boolean_flags:
                index += 1
                continue
            if low in value_flags:
                index += 2
                continue
            if low in ("-s", "--start-directory", "-p", "--pattern", "-t", "--top-level-directory"):
                if index + 1 >= len(rest):
                    return None
                value = rest[index + 1]
                if low in ("-s", "--start-directory"):
                    start = value
                elif low in ("-p", "--pattern"):
                    pattern = value
                index += 2
                continue
            if low.startswith("--") and "=" in token:
                key, value = token.split("=", 1)
                if key == "--start-directory":
                    start = value
                elif key == "--pattern":
                    pattern = value
                index += 1
                continue
            if low.startswith("-") and len(token) > 2 and not low.startswith("--") and token[1] in "spt":
                value = token[2:]
                if token[1] == "s":
                    start = value
                elif token[1] == "p":
                    pattern = value
                index += 1
                continue
            if low.startswith("-"):
                index += 1
                continue
            positionals.append(token)
            index += 1
        if positionals:
            start = positionals[0]
            if len(positionals) > 1:
                pattern = positionals[1]
        start_path = Path(start)
        if not start_path.is_absolute():
            start_path = work / start_path
        try:
            start_path.resolve().relative_to(root)
        except ValueError:
            return None
        return _count_discovery_methods(start_path.resolve(), pattern)
    names = []
    for token in rest:
        if token == "--":
            continue
        if token.startswith("-"):
            continue
        names.append(token)
    if not names:
        return _count_discovery_methods(root, "test*.py")
    total = 0
    for name in names:
        resolved = _resolve_unittest_target(name, work)
        if resolved is None:
            return None
        path, class_name, method_name = resolved
        count = _count_test_methods_in_file(path, class_name=class_name, method_name=method_name)
        if count is None:
            return None
        total += count
    return total


def _verify_unittest_source_count(argv: list[str], work: Path, proof: dict) -> tuple[bool, str | None]:
    expected = _count_unittest_methods(argv, work)
    reported = proof.get("ran")
    if expected is None:
        return False, "could not count test methods in the test sources for the unittest command"
    if reported != expected:
        return False, (
            "unittest reported " + str(reported) + " tests but the test sources contain "
            + str(expected) + " test methods"
        )
    return True, None


def _scrub_shadowing_pythonpath(env: dict, work: Path) -> None:
    """Remove PYTHONPATH entries that shadow the repository's ``tests`` package.

    Naroth's own installation directory contains a regular ``tests`` package
    (with ``__init__.py``). When a repository uses a ``tests`` directory
    without ``__init__.py`` (a namespace package), that regular package
    shadows the repository's tests and breaks ``tests.test_*`` imports.
    Drop entries that would cause this shadowing so the repository's own
    ``tests`` package resolves.
    """
    try:
        naroth_root = Path(__file__).resolve().parents[1]
    except (OSError, ValueError, RuntimeError):
        naroth_root = None
    work_path = Path(work)
    work_tests = work_path / "tests"
    work_has_namespace_tests = (
        work_tests.is_dir() and not (work_tests / "__init__.py").is_file()
    )
    entries = [item for item in str(env.get("PYTHONPATH") or "").split(os.pathsep) if item]
    kept = []
    for entry in entries:
        try:
            resolved = Path(entry).resolve()
        except (OSError, ValueError, RuntimeError):
            kept.append(entry)
            continue
        if naroth_root is not None and resolved == naroth_root:
            continue
        if work_has_namespace_tests and (resolved / "tests" / "__init__.py").is_file():
            continue
        kept.append(entry)
    if kept:
        env["PYTHONPATH"] = os.pathsep.join(kept)
    else:
        env.pop("PYTHONPATH", None)


def run_test_command(*, argv: list[str], work: Path, run_dir: Path, selection: dict,
                     timeout: int, phase: str, run_id: str,
                     require_test_evidence: bool = False) -> dict:
    """Run the configured test argv and return a pass/fail/timeout/error receipt."""
    runner = selection["name"]
    log_path = Path(run_dir) / f"{phase}-tests.txt"
    started = time.monotonic()
    expected_unittest = _is_unittest_command([str(part) for part in argv])
    proof_token = os.urandom(16).hex() if expected_unittest else None
    proof_dir = Path(run_dir) / f".{phase}-unittest-proof"
    if runner == "docker":
        docker = shutil.which("docker")
        warning = docker_warning(selection["docker"]["image_id"], argv)
        result = _base_result(phase, "docker", "docker", argv, log_path, warning)
        if not docker:
            log_path.write_text("runner error: docker command not found\n", encoding="utf-8")
            result.update(status="runner_error", evidence="runner_error", output=_read_log(log_path), seconds=round(time.monotonic() - started, 3))
            return result
        name = f"naroth-test-{run_id[:24]}-{phase}"
        child_argv = None
        supervisor_argv = None
        proof_name = f"{os.urandom(8).hex()}.json"
        proof_file = proof_dir / proof_name
        if proof_token:
            _remove_proof_path(proof_dir)
            try:
                proof_dir.mkdir(mode=0o777)
                os.chmod(proof_dir, 0o777)
            except OSError:
                proof_token = None
            else:
                child_argv = _unittest_wrapper_argv(argv, _UNITTEST_WRAPPER_CODE)
                supervisor_argv = _unittest_wrapper_argv(argv, _UNITTEST_SUPERVISOR_CODE)
                if child_argv is None or supervisor_argv is None:
                    proof_token = None
                    child_argv = supervisor_argv = None
                    _remove_proof_path(proof_dir)
        try:
            command = build_docker_command(
                docker, name, selection["docker"]["image_id"], work,
                supervisor_argv or argv,
            )
            if proof_token and supervisor_argv is not None:
                command = _docker_proof_mount(
                    command, selection["docker"]["image_id"], proof_dir,
                )
        except RunnerUnavailable as exc:
            _remove_proof_path(proof_dir)
            log_path.write_text("runner error: " + str(exc) + "\n", encoding="utf-8")
            result.update(status="runner_error", evidence="runner_error", output=_read_log(log_path), seconds=round(time.monotonic() - started, 3))
            return result
        env = os.environ.copy()
        _scrub_shadowing_pythonpath(env, work)
        stdin_data = None
        if proof_token and child_argv is not None:
            config = {"t": proof_token, "p": "/naroth-proof/" + proof_name, "argv": child_argv}
            stdin_data = (json.dumps(config, sort_keys=True) + "\n").encode("utf-8")
        try:
            rc, timed_out, error = _run_process(
                command, cwd=Path(work), log_path=log_path, timeout=timeout,
                env=env, stdin_data=stdin_data,
            )
        except KeyboardInterrupt:
            _cleanup_container(docker, name)
            _remove_proof_path(proof_dir)
            raise
        if timed_out:
            _cleanup_container(docker, name)
        output = _read_log(log_path)
        proof = (_parse_unittest_proof(_read_proof_file(proof_file), proof_token)
                 if proof_token and proof_file.exists() else None)
        _remove_proof_path(proof_dir)
        reason = None
        counts = None
        if error is not None:
            status = "runner_error"
        elif timed_out:
            status = "timeout"
        elif rc in (125, 126, 127):
            status = "runner_error"
        else:
            status, reason, counts = _classify_exit(
                argv, rc, output, require_test_evidence=require_test_evidence,
                unittest_proof=proof,
            )
        if status == "passed" and expected_unittest and proof is not None:
            count_ok, count_reason = _verify_unittest_source_count(argv, Path(work), proof)
            if not count_ok:
                status = "passed_untrusted"
                reason = count_reason
        if status == "passed":
            status = _pass_status_for_selection(selection)
        result.update(status=status, evidence=status, exit_code=rc, seconds=round(time.monotonic() - started, 3), output=output)
        if reason:
            result["reason"] = reason
        if counts is not None:
            result["unittest"] = counts
        if error is not None and not result["output"]:
            result["output"] = error
        return result

    # Direct execution, with local isolation when selected. The caller has
    # already checked --allow-tests or explicit --full-access and printed the warning.
    isolated = (
        selection.get("name") == "isolated-local"
        and selection.get("sandbox") == ISOLATION_KIND
        and not selection.get("full_access")
    )
    if selection.get("full_access"):
        warning = full_access_warning(
            argv, run_as_root=bool(selection.get("run_as_root")),
            root_requested=bool(selection.get("root_requested")), euid=selection.get("euid"),
        )
    elif isolated:
        warning = isolated_warning(argv)
    else:
        warning = direct_warning(argv)
    result = _base_result(phase, "isolated-local" if isolated else "direct-unsandboxed",
                          ISOLATION_KIND if isolated else "none", argv, log_path, warning)
    selected_isolation = selection.get("isolation") if isinstance(selection.get("isolation"), dict) else {}
    if isolated:
        result["isolation"] = {"kind": ISOLATION_KIND, "applied": False,
                               "landlock_abi": selected_isolation.get("landlock_abi")}
    else:
        isolation_reason = selected_isolation.get("reason") or (
            "full-access bypasses local isolation" if selection.get("full_access")
            else "local isolation not selected"
        )
        result["isolation"] = {"kind": ISOLATION_KIND, "applied": False,
                               "reason": isolation_reason}
    result["full_access"] = bool(selection.get("full_access"))
    result["run_as_root"] = bool(selection.get("run_as_root") if selection.get("full_access") else False)
    command = list(argv)
    hook_dir = Path(run_dir) / f".{phase}-pyhook"
    env = os.environ.copy()
    _scrub_shadowing_pythonpath(env, work)
    proof_fd_r = None
    proof_fd_w = None
    proof_file = None
    proof = None
    child_argv = None
    supervisor_argv = None
    uses_sudo = (bool(selection.get("full_access") and selection.get("run_as_root"))
                 and os.geteuid() != 0)
    if expected_unittest and proof_token:
        child_argv = _unittest_wrapper_argv(argv, _UNITTEST_WRAPPER_CODE)
        supervisor_argv = _unittest_wrapper_argv(argv, _UNITTEST_SUPERVISOR_CODE)
        if child_argv is None or supervisor_argv is None:
            proof_token = None
            child_argv = supervisor_argv = None
    stdin_data = None
    pass_fds = ()
    if uses_sudo:
        sudo = selection.get("sudo_path")
        if not sudo:
            error_text = "root preauthentication was not completed; refusing to run tests as root"
            log_path.write_text("runner error: " + error_text + "\n", encoding="utf-8")
            result.update(status="runner_error", evidence="runner_error", output=_read_log(log_path), seconds=round(time.monotonic() - started, 3))
            return result
        if expected_unittest and proof_token and child_argv is not None:
            _remove_proof_path(hook_dir)
            proof_file = Path(run_dir) / f".{phase}-unittest-proof-{os.urandom(8).hex()}.json"
            _remove_proof_path(proof_file)
            try:
                hook_dir.mkdir(mode=0o700)
                (hook_dir / "sitecustomize.py").write_text(
                    _UNITTEST_SITECUSTOMIZE_CODE, encoding="utf-8"
                )
            except OSError:
                proof_token = None
                proof_file = None
                _remove_proof_path(hook_dir)
            else:
                existing = env.get("PYTHONPATH")
                env["PYTHONPATH"] = str(hook_dir.resolve()) + (
                    os.pathsep + existing if existing else ""
                )
                env["NAROTH_UNITTEST_SUPERVISOR"] = "1"
                config = {"t": proof_token, "p": str(proof_file), "argv": child_argv}
                stdin_data = (json.dumps(config, sort_keys=True) + "\n").encode("utf-8")
        command = root_command(sudo, list(argv))
    elif expected_unittest and proof_token and supervisor_argv is not None:
        try:
            proof_fd_r, proof_fd_w = os.pipe()
        except OSError:
            proof_token = None
            proof_fd_r = proof_fd_w = None
        else:
            command = supervisor_argv
            config = {"t": proof_token, "fd": proof_fd_w, "argv": child_argv}
            stdin_data = (json.dumps(config, sort_keys=True) + "\n").encode("utf-8")
            pass_fds = (proof_fd_w,)
    isolate_root = None
    if isolated:
        isolate_root = Path(work).resolve().parent
        env["TMPDIR"] = str(isolate_root)
        unshare = selected_isolation.get("unshare") or shutil.which("unshare") or "unshare"
        command = [unshare, "--user", "--map-current-user", "--net", "--", *command]
    try:
        rc, timed_out, error = _run_process(
            command, cwd=Path(work), log_path=log_path, timeout=timeout,
            env=env, pass_fds=pass_fds, stdin_data=stdin_data,
            isolate_root=isolate_root,
        )
    except KeyboardInterrupt:
        if proof_fd_w is not None:
            os.close(proof_fd_w)
        if proof_fd_r is not None:
            os.close(proof_fd_r)
        _remove_proof_path(hook_dir)
        if proof_file is not None:
            _remove_proof_path(proof_file)
        raise
    if proof_fd_w is not None:
        os.close(proof_fd_w)
    if proof_fd_r is not None:
        raw_proof = _read_proof_pipe(proof_fd_r)
        try:
            os.close(proof_fd_r)
        except OSError:
            pass
    elif proof_file is not None:
        raw_proof = _read_proof_file(proof_file)
    else:
        raw_proof = b""
    output = _read_log(log_path)
    proof = _parse_unittest_proof(raw_proof, proof_token) if proof_token else None
    reason = None
    counts = None
    if error is not None:
        status = "runner_error"
    elif timed_out:
        status = "timeout"
    else:
        status, reason, counts = _classify_exit(
            argv, rc, output, require_test_evidence=require_test_evidence,
            unittest_proof=proof,
        )
    if status == "passed" and expected_unittest and proof is not None:
        count_ok, count_reason = _verify_unittest_source_count(argv, Path(work), proof)
        if not count_ok:
            status = "passed_untrusted"
            reason = count_reason
    if isolated and status == "passed":
        result["isolation"]["applied"] = True
    if isolated and error is not None:
        result["isolation"]["reason"] = "isolation launcher failed: " + str(error)[:200]
    if status == "passed":
        status = _pass_status_for_selection(selection, result)
    if (not isolated and status in PASS_STATUSES and reason is None
            and result.get("isolation", {}).get("reason")):
        reason = "not verified: " + str(result["isolation"]["reason"])
    _remove_proof_path(hook_dir)
    if proof_file is not None:
        _remove_proof_path(proof_file)
    result.update(status=status, evidence=status, exit_code=rc, seconds=round(time.monotonic() - started, 3), output=output)
    if reason:
        result["reason"] = reason
    if counts is not None:
        result["unittest"] = counts
    if error is not None and not result["output"]:
        result["output"] = error
    return result
