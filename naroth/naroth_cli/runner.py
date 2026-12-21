"""Project test execution for the Naroth coding CLI.

Docker is used when an already-local image is available. Direct host execution
is used only when --allow-tests was given and Docker is unavailable. Neither
mode is presented as a security guarantee for untrusted repository code.
"""
from __future__ import annotations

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


class RunnerUnavailable(Exception):
    """The selected runner cannot be prepared without touching external state."""


def direct_warning(argv: list[str]) -> str:
    return (
        "WARNING: running project tests directly on the host WITHOUT a sandbox: "
        + shlex.join(argv)
        + ". This executes repository code with your user permissions and can read or write "
        "files outside the working copy. The code is not trusted."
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
        return {
            "name": "direct-unsandboxed",
            "sandbox": "none",
            "docker": docker,
            "reason": "Docker unavailable (" + docker["reason"] + "); --allow-tests given.",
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


def _limits():
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_TEST_LOG_BYTES, MAX_TEST_LOG_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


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
                 stdin_data: bytes | None = None) -> tuple[int | None, bool, str | None]:
    """Run one bounded command with output on disk and process-group timeout."""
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
                    preexec_fn=_limits,
                )
            except OSError as exc:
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


_UNITTEST_WRAPPER_CODE = r'''
def _naroth_entry():
    import importlib as _naroth_importlib
    import json as _naroth_json
    import os as _naroth_os
    import sys as _naroth_sys
    import unittest.runner as _naroth_runner
    globals().pop("_naroth_entry", None)
    _naroth_line = _naroth_sys.stdin.readline()
    _naroth_cfg = _naroth_json.loads(_naroth_line) if _naroth_line else {}
    _naroth_token = str(_naroth_cfg.get("t") or "")
    _naroth_fd = _naroth_cfg.get("fd")
    _naroth_path = _naroth_cfg.get("p")
    _naroth_collect = bool(_naroth_cfg.get("c"))
    del _naroth_cfg, _naroth_line
    _naroth_state = {"done": False, "terminal_done": False, "post": None, "ran": None, "successful": False}
    class _NarothCountResult:
        def __init__(self, count):
            self.testsRun = int(count)
            self.failures = []
            self.errors = []
            self.skipped = []
        def wasSuccessful(self):
            return True
    def _naroth_emit(result):
        try:
            _frame = _naroth_sys._getframe(1)
            while _frame is not None and _frame.f_code.co_name != "_naroth_entry":
                _frame = _frame.f_back
            if _frame is None:
                return
            _locals = _frame.f_locals
            _state = _locals.get("_naroth_state")
            if not isinstance(_state, dict) or _state.get("done"):
                return
            _token = _locals.get("_naroth_token") or ""
            _post = _state.get("post")
            if not _token or not isinstance(_post, str) or not _post:
                return
            _fd = _locals.get("_naroth_fd")
            _path = _locals.get("_naroth_path")
            _state["done"] = True
            _data = {
                "t": _token,
                "post": _post,
                "ran": int(result.testsRun),
                "failures": len(result.failures),
                "errors": len(result.errors),
                "skipped": len(getattr(result, "skipped", ()) or ()),
                "successful": bool(result.wasSuccessful()),
            }
            _blob = (_naroth_json.dumps(_data, sort_keys=True) + "\n").encode("utf-8")
            if _fd is not None:
                _naroth_os.write(int(_fd), _blob)
            elif isinstance(_path, str) and _path:
                with open(_path, "w", encoding="utf-8") as _stream:
                    _stream.write(_blob.decode("utf-8"))
        except Exception:
            pass
    def _naroth_emit_terminal():
        try:
            _frame = _naroth_sys._getframe(1)
            while _frame is not None and _frame.f_code.co_name != "_naroth_entry":
                _frame = _frame.f_back
            if _frame is None:
                return
            _locals = _frame.f_locals
            _state = _locals.get("_naroth_state")
            if not isinstance(_state, dict) or _state.get("terminal_done") or not _state.get("done"):
                return
            _token = _locals.get("_naroth_token") or ""
            _post = _state.get("post")
            _ran = _state.get("ran")
            _successful = _state.get("successful")
            if (not _token or not isinstance(_post, str) or not _post
                    or not isinstance(_ran, int) or isinstance(_ran, bool) or _ran < 0
                    or not isinstance(_successful, bool)):
                return
            _fd = _locals.get("_naroth_fd")
            _path = _locals.get("_naroth_path")
            _state["terminal_done"] = True
            _data = {"t": _token, "post": _post, "ran": _ran, "successful": _successful, "terminal": True}
            _blob = (_naroth_json.dumps(_data, sort_keys=True) + "\n").encode("utf-8")
            if _fd is not None:
                _fd_num = int(_fd)
                try:
                    _naroth_os.write(_fd_num, _blob)
                finally:
                    try:
                        _naroth_os.close(_fd_num)
                    except OSError:
                        pass
            elif isinstance(_path, str) and _path:
                with open(_path, "a", encoding="utf-8") as _stream:
                    _stream.write(_blob.decode("utf-8"))
        except Exception:
            pass
    _naroth_orig_run = _naroth_runner.TextTestRunner.run
    class _NarothRunner(_naroth_runner.TextTestRunner):
        def run(self, test):
            if _naroth_collect:
                _result = _NarothCountResult(int(test.countTestCases()))
            else:
                _result = _naroth_orig_run(self, test)
            _post = _naroth_os.urandom(16).hex()
            _naroth_state["post"] = _post
            _naroth_state["ran"] = int(_result.testsRun)
            _naroth_state["successful"] = bool(_result.wasSuccessful())
            _naroth_emit(_result)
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
_UNITTEST_SITECUSTOMIZE_CODE = r'''
def _naroth_install():
    import importlib as _naroth_importlib
    import json as _naroth_json
    import os as _naroth_os
    import sys as _naroth_sys
    import unittest.runner as _naroth_runner
    globals().pop("_naroth_install", None)
    _naroth_line = _naroth_sys.stdin.readline()
    _naroth_cfg = _naroth_json.loads(_naroth_line) if _naroth_line else {}
    _naroth_token = str(_naroth_cfg.get("t") or "")
    _naroth_fd = _naroth_cfg.get("fd")
    _naroth_path = _naroth_cfg.get("p")
    _naroth_collect = bool(_naroth_cfg.get("c"))
    del _naroth_cfg, _naroth_line
    if not _naroth_token:
        return
    _naroth_state = {"done": False, "terminal_done": False, "post": None, "ran": None, "successful": False}
    class _NarothCountResult:
        def __init__(self, count):
            self.testsRun = int(count)
            self.failures = []
            self.errors = []
            self.skipped = []
        def wasSuccessful(self):
            return True
    def _naroth_emit(result):
        if _naroth_state.get("done"):
            return
        _post = _naroth_state.get("post")
        if not isinstance(_post, str) or not _post:
            return
        _naroth_state["done"] = True
        try:
            _data = {
                "t": _naroth_token,
                "post": _post,
                "ran": int(result.testsRun),
                "failures": len(result.failures),
                "errors": len(result.errors),
                "skipped": len(getattr(result, "skipped", ()) or ()),
                "successful": bool(result.wasSuccessful()),
            }
            _blob = (_naroth_json.dumps(_data, sort_keys=True) + "\n").encode("utf-8")
            if _naroth_fd is not None:
                _naroth_os.write(int(_naroth_fd), _blob)
            elif isinstance(_naroth_path, str) and _naroth_path:
                with open(_naroth_path, "w", encoding="utf-8") as _stream:
                    _stream.write(_blob.decode("utf-8"))
        except Exception:
            pass
    def _naroth_emit_terminal():
        if _naroth_state.get("terminal_done") or not _naroth_state.get("done"):
            return
        _post = _naroth_state.get("post")
        _ran = _naroth_state.get("ran")
        _successful = _naroth_state.get("successful")
        if (not isinstance(_post, str) or not _post
                or not isinstance(_ran, int) or isinstance(_ran, bool) or _ran < 0
                or not isinstance(_successful, bool)):
            return
        _naroth_state["terminal_done"] = True
        try:
            _data = {"t": _naroth_token, "post": _post, "ran": _ran, "successful": _successful, "terminal": True}
            _blob = (_naroth_json.dumps(_data, sort_keys=True) + "\n").encode("utf-8")
            if _naroth_fd is not None:
                _fd_num = int(_naroth_fd)
                try:
                    _naroth_os.write(_fd_num, _blob)
                finally:
                    try:
                        _naroth_os.close(_fd_num)
                    except OSError:
                        pass
            elif isinstance(_naroth_path, str) and _naroth_path:
                with open(_naroth_path, "a", encoding="utf-8") as _stream:
                    _stream.write(_blob.decode("utf-8"))
        except Exception:
            pass
    _naroth_orig_run = _naroth_runner.TextTestRunner.run
    class _NarothRunner(_naroth_runner.TextTestRunner):
        def run(self, test):
            if _naroth_collect:
                _result = _NarothCountResult(int(test.countTestCases()))
            else:
                _result = _naroth_orig_run(self, test)
            _post = _naroth_os.urandom(16).hex()
            _naroth_state["post"] = _post
            _naroth_state["ran"] = int(_result.testsRun)
            _naroth_state["successful"] = bool(_result.wasSuccessful())
            _naroth_emit(_result)
            return _result
    _naroth_um = _naroth_importlib.import_module("unittest.main")
    _naroth_orig_main = _naroth_um.main
    _naroth_used = [False]
    def _naroth_main(*args, **kwargs):
        module = kwargs.get("module", args[0] if args else "__main__")
        if _naroth_used[0] or module is not None:
            return _naroth_orig_main(*args, **kwargs)
        _naroth_used[0] = True
        kwargs["testRunner"] = _NarothRunner
        try:
            _returned = _naroth_orig_main(*args, **kwargs)
        except SystemExit:
            _naroth_emit_terminal()
            raise
        _naroth_emit_terminal()
        return _returned
    _naroth_um.main = _naroth_main
_naroth_install()
'''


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


def _collect_unittest_count(command: list[str], *, work: Path, env: dict,
                            timeout: int, log_path: Path) -> int | None:
    """Count tests in a fresh process without running them."""
    token = os.urandom(16).hex()
    try:
        fd_r, fd_w = os.pipe()
    except OSError:
        return None
    config = (json.dumps({"t": token, "fd": fd_w, "c": True}, sort_keys=True) + "\n").encode("utf-8")
    raw = b""
    timed_out = False
    error = None
    try:
        _rc, timed_out, error = _run_process(
            command, cwd=work, log_path=log_path, timeout=timeout,
            env=env, pass_fds=(fd_w,), stdin_data=config,
        )
    finally:
        try:
            os.close(fd_w)
        except OSError:
            pass
        raw = _read_proof_pipe(fd_r)
        try:
            os.close(fd_r)
        except OSError:
            pass
        try:
            log_path.unlink()
        except OSError:
            pass
    if timed_out or error is not None:
        return None
    proof = _parse_unittest_proof(raw, token)
    if proof is None or not proof.get("successful") or not proof.get("terminal"):
        return None
    return proof.get("ran")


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
            result.update(status="runner_error", output=_read_log(log_path), seconds=round(time.monotonic() - started, 3))
            return result
        name = f"naroth-test-{run_id[:24]}-{phase}"
        wrapped_argv = None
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
                wrapped_argv = _unittest_wrapper_argv(argv, _UNITTEST_WRAPPER_CODE)
                if wrapped_argv is None:
                    proof_token = None
                    _remove_proof_path(proof_dir)
        try:
            command = build_docker_command(
                docker, name, selection["docker"]["image_id"], work,
                wrapped_argv or argv,
            )
            if proof_token and wrapped_argv is not None:
                command = _docker_proof_mount(
                    command, selection["docker"]["image_id"], proof_dir,
                )
        except RunnerUnavailable as exc:
            _remove_proof_path(proof_dir)
            log_path.write_text("runner error: " + str(exc) + "\n", encoding="utf-8")
            result.update(status="runner_error", output=_read_log(log_path), seconds=round(time.monotonic() - started, 3))
            return result
        env = os.environ.copy()
        stdin_data = None
        if proof_token and wrapped_argv is not None:
            config = {"t": proof_token, "p": "/naroth-proof/" + proof_name}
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
        result.update(status=status, exit_code=rc, seconds=round(time.monotonic() - started, 3), output=output)
        if reason:
            result["reason"] = reason
        if counts is not None:
            result["unittest"] = counts
        if error is not None and not result["output"]:
            result["output"] = error
        return result

    # Direct, unsandboxed host execution. The caller has already checked
    # --allow-tests or explicit --full-access and printed the warning.
    if selection.get("full_access"):
        warning = full_access_warning(
            argv, run_as_root=bool(selection.get("run_as_root")),
            root_requested=bool(selection.get("root_requested")), euid=selection.get("euid"),
        )
    else:
        warning = direct_warning(argv)
    result = _base_result(phase, "direct-unsandboxed", "none", argv, log_path, warning)
    result["full_access"] = bool(selection.get("full_access"))
    result["run_as_root"] = bool(selection.get("run_as_root") if selection.get("full_access") else False)
    command = list(argv)
    hook_dir = Path(run_dir) / f".{phase}-pyhook"
    env = os.environ.copy()
    proof_fd_r = None
    proof_fd_w = None
    proof = None
    uses_sudo = (bool(selection.get("full_access") and selection.get("run_as_root"))
                 and os.geteuid() != 0)
    if expected_unittest and proof_token:
        try:
            proof_fd_r, proof_fd_w = os.pipe()
        except OSError:
            proof_token = None
            proof_fd_r = proof_fd_w = None
    if uses_sudo:
        sudo = selection.get("sudo_path")
        if not sudo:
            if proof_fd_w is not None:
                os.close(proof_fd_w)
            if proof_fd_r is not None:
                os.close(proof_fd_r)
            error_text = "root preauthentication was not completed; refusing to run tests as root"
            log_path.write_text("runner error: " + error_text + "\n", encoding="utf-8")
            result.update(status="runner_error", output=_read_log(log_path), seconds=round(time.monotonic() - started, 3))
            return result
        if proof_token and proof_fd_w is not None:
            _remove_proof_path(hook_dir)
            try:
                hook_dir.mkdir(mode=0o700)
                (hook_dir / "sitecustomize.py").write_text(
                    _UNITTEST_SITECUSTOMIZE_CODE, encoding="utf-8"
                )
            except OSError:
                proof_token = None
                _remove_proof_path(hook_dir)
                os.close(proof_fd_w)
                os.close(proof_fd_r)
                proof_fd_r = proof_fd_w = None
            else:
                existing = env.get("PYTHONPATH")
                env["PYTHONPATH"] = str(hook_dir.resolve()) + (
                    os.pathsep + existing if existing else ""
                )
        command = root_command(sudo, command)
    elif expected_unittest and proof_token:
        wrapped_argv = _unittest_wrapper_argv(argv, _UNITTEST_WRAPPER_CODE)
        if wrapped_argv is not None and proof_fd_w is not None:
            command = wrapped_argv
        else:
            proof_token = None
            if proof_fd_w is not None:
                os.close(proof_fd_w)
            if proof_fd_r is not None:
                os.close(proof_fd_r)
            proof_fd_r = proof_fd_w = None
    stdin_data = None
    pass_fds = ()
    if proof_token and proof_fd_w is not None:
        config = {"t": proof_token, "fd": proof_fd_w}
        stdin_data = (json.dumps(config, sort_keys=True) + "\n").encode("utf-8")
        pass_fds = (proof_fd_w,)
    try:
        rc, timed_out, error = _run_process(
            command, cwd=Path(work), log_path=log_path, timeout=timeout,
            env=env, pass_fds=pass_fds, stdin_data=stdin_data,
        )
    except KeyboardInterrupt:
        if proof_fd_w is not None:
            os.close(proof_fd_w)
        if proof_fd_r is not None:
            os.close(proof_fd_r)
        _remove_proof_path(hook_dir)
        raise
    if proof_fd_w is not None:
        os.close(proof_fd_w)
    raw_proof = _read_proof_pipe(proof_fd_r) if proof_fd_r is not None else b""
    if proof_fd_r is not None:
        os.close(proof_fd_r)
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
        collect_log = Path(run_dir) / f".{phase}-collect.txt"
        collected = _collect_unittest_count(
            command, work=Path(work), env=env, timeout=timeout, log_path=collect_log,
        )
        if collected is None or proof.get("ran") != collected:
            status = "incomplete_tests"
            reason = "unittest test count from a fresh collection run does not match the completed TestResult count"
    _remove_proof_path(hook_dir)
    result.update(status=status, exit_code=rc, seconds=round(time.monotonic() - started, 3), output=output)
    if reason:
        result["reason"] = reason
    if counts is not None:
        result["unittest"] = counts
    if error is not None and not result["output"]:
        result["output"] = error
    return result
