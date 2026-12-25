"""Real end-to-end self-test using a temporary toy Git repository."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from . import repo as repo_lib
from .config import CliError

PACKAGE_PARENT = Path(__file__).resolve().parent.parent


def _cli_env() -> dict:
    env = os.environ.copy()
    current = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(PACKAGE_PARENT) + ((os.pathsep + current) if current else "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _git(repo: Path, *args: str) -> str:
    return repo_lib.git(repo, *args).decode("utf-8").strip()


def _make_toy_repo(root: Path) -> tuple[Path, dict]:
    repo = root / "toy-repo"
    repo.mkdir()
    (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (repo / "test_calc.py").write_text(
        "import unittest\n"
        "from calc import add\n\n"
        "class CalcTests(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n",
        encoding="utf-8",
    )
    (repo / ".naroth.json").write_text('{"test": ["python3", "-m", "unittest", "-q"]}\n', encoding="utf-8")
    plan = {
        "goal": "Fix add() so 2 + 3 = 5.",
        "edits": [
            {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"}
        ],
    }
    (repo / "task.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    _git(repo, "init")
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=Naroth Self Test", "-c", "user.email=naroth@example.invalid",
         "commit", "-m", "initial toy repo")
    return repo, plan


def run_self_test(keep: bool = False) -> int:
    temp_root = Path(tempfile.mkdtemp(prefix="naroth-cli-selftest-")) if keep else None
    context = None if keep else tempfile.TemporaryDirectory(prefix="naroth-cli-selftest-")
    root = temp_root if keep else Path(context.name)
    try:
        repo, _plan = _make_toy_repo(root)
        before_head = _git(repo, "rev-parse", "HEAD")
        before_calc = (repo / "calc.py").read_text(encoding="utf-8")
        proc = subprocess.run(
            [
                sys.executable, "-B", "-m", "naroth_cli", "run",
                "--repo", str(repo), "--task-file", str(repo / "task.json"),
                "--allow-tests", "--json",
            ],
            cwd=str(PACKAGE_PARENT),
            env=_cli_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        checks = []

        def check(name: str, ok: bool, detail: str = "") -> None:
            checks.append({"name": name, "ok": bool(ok), "detail": detail})

        try:
            report = json.loads(proc.stdout)
        except (ValueError, TypeError) as exc:
            raise CliError(
                "selftest step report-parse failed: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        check("CLI returned exit code 0", proc.returncode == 0, f"exit={proc.returncode}")
        check("CLI printed valid JSON report", isinstance(report, dict))
        if isinstance(report, dict):
            tests = report.get("tests") or {}
            check("report status is passed", report.get("status") == "passed", str(report.get("status")))
            check("report has a valid level", report.get("level") in ("Simple", "Smart", "Super", "Ultra", "MAX"),
                  str(report.get("level")))
            check("full access is off by default", (report.get("full_access") or {}).get("enabled") is False)
            check("apply patch is off by default", (report.get("apply") or {}).get("requested") is False)
            check("baseline test failed before the edit", (tests.get("baseline") or {}).get("status") == "failed",
                  str((tests.get("baseline") or {}).get("status")))
            check("test passed after the edit", (tests.get("after") or {}).get("status") == "passed",
                  str((tests.get("after") or {}).get("status")))
            diff = report.get("diff") or ""
            check("diff shows the edit", "-    return a - b" in diff and "+    return a + b" in diff)
            check("changed_files is calc.py", report.get("changed_files") == ["calc.py"], str(report.get("changed_files")))
            artifacts = report.get("artifacts") or {}
            patch_path = Path(str(artifacts.get("changes_patch")))
            check("changes.patch contains the edit", patch_path.is_file() and "+    return a + b" in patch_path.read_text(encoding="utf-8"))
            try:
                repo_lib.git(repo, "apply", "--check", str(patch_path))
            except (OSError, ValueError) as exc:
                raise CliError(
                    "selftest step patch-check failed: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
            check("changes.patch passes git apply --check against the toy repo", True)
            work = Path(str(report.get("work_copy")))
            check("working copy contains the edit", work.is_dir() and "return a + b" in (work / "calc.py").read_text(encoding="utf-8"))
            try:
                branch = _git(work, "branch", "--show-current")
            except (OSError, ValueError) as exc:
                raise CliError(
                    "selftest step branch-read failed: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
            check("working copy is on a naroth/ branch",
                  branch == report.get("work_branch") and branch.startswith("naroth/"), branch)
            check("work copy has no remote", work.is_dir() and _git(work, "remote") == "")
            run_dir = Path(str(report.get("run_dir")))
            check("run directory is inside the target repo .git", run_dir.is_relative_to(repo / ".git"))
            original_unchanged = (repo / "calc.py").read_text(encoding="utf-8") == before_calc
            check("original calc.py is unchanged", original_unchanged)
            check("no commit was created in the target repo", _git(repo, "rev-parse", "HEAD") == before_head)
            check("target working tree is still clean", _git(repo, "status", "--porcelain") == "")
            check("clear test warning was printed", "WARNING" in proc.stderr and "unittest" in proc.stderr)
        check("warning names direct or Docker execution",
              "WITHOUT a sandbox" in proc.stderr or "Docker container" in proc.stderr)

        # Also exercise the real native free-text planner through the CLI.
        native_proc = subprocess.run(
            [
                sys.executable, "-B", "-m", "naroth_cli", "run",
                "--repo", str(repo), "--task", "Fix add() so 2 + 3 = 5.",
                "--allow-tests", "--json",
            ],
            cwd=str(PACKAGE_PARENT),
            env=_cli_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        try:
            native_report = json.loads(native_proc.stdout)
        except (ValueError, TypeError) as exc:
            raise CliError(
                "selftest step native-report-parse failed: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        check("native free-text CLI returned exit code 0", native_proc.returncode == 0, f"exit={native_proc.returncode}")
        check("native planner report is a JSON object", isinstance(native_report, dict),
              type(native_report).__name__)
        if isinstance(native_report, dict):
            check("native planner report is passed", native_report.get("status") == "passed",
                  str(native_report.get("status")))
            check("native planner kind is native-naroth-planner",
                  (native_report.get("planner") or {}).get("kind") == "native-naroth-planner",
                  str((native_report.get("planner") or {}).get("kind")))
            check("native planner made the calc.py edit",
                  "+    return a + b" in (native_report.get("diff") or ""),
                  str(native_report.get("changed_files")))
            check("native run left original checkout clean",
                  (repo / "calc.py").read_text(encoding="utf-8") == before_calc and
                  _git(repo, "rev-parse", "HEAD") == before_head and
                  _git(repo, "status", "--porcelain") == "")
        check("native free-text warning was printed",
              "WITHOUT a sandbox" in native_proc.stderr or "Docker container" in native_proc.stderr)

        failed = [item for item in checks if not item["ok"]]
        if failed:
            print("NAROTH SELF-TEST FAILED")
            for item in failed:
                print("  FAIL: " + item["name"] + (": " + item["detail"] if item["detail"] else ""))
            print("--- CLI stdout ---")
            print(proc.stdout[-4000:])
            print("--- CLI stderr ---")
            print(proc.stderr[-4000:])
            return 1
        print("NAROTH SELF-TEST PASSED")
        print("  toy repo: " + str(repo))
        print("  baseline tests: failed")
        print("  after tests: passed")
        print("  result: the real CLI made the edit, ran the test, recorded the diff, and left the original repo unchanged.")
        if isinstance(report, dict):
            print("  patch: " + str((report.get("artifacts") or {}).get("changes_patch")))
            print("  report: " + str((report.get("artifacts") or {}).get("report")))
        if keep:
            print("  kept temporary repo: " + str(root))
        return 0
    finally:
        if context is not None:
            context.cleanup()
        elif temp_root is not None and not keep:
            shutil.rmtree(temp_root, ignore_errors=True)
