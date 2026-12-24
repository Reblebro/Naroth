#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 33 session resume.

Written before the batch 33 target commit exists. Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch33_resume_holdout.py --checkout <path>

Each case uses a fresh temporary HOME, a disposable Git repository outside HOME,
and plain CLI runs so output is deterministic. The expected state file is
``$HOME/Naroth/.naroth-session.json``.

Cases cover:
- ``naroth --continue`` with no state file starts clean and says so.
- ``naroth --continue`` restores level, repo, and the undo journal reference.
- ``/resume`` after a restart restores level, repo, undo journal reference, and
  the last prompts and replies in order.
- Refusals for corrupt JSON, an oversized file, missing required shape, and a
  saved repo path that is missing on disk. Each refusal names the reason, does
  not crash, and leaves the file bytes and mtime unchanged.
- A token-shaped string in a prompt is not written verbatim anywhere.
- The five levels still show ``/resume`` in help and slash completion.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
ORIGINAL_CALC = b"def add(a, b):\n    return a - b\n"
FIXED_CALC = b"def add(a, b):\n    return a + b\n"
TASK = "Fix add() so 2 + 3 = 5."
TOKEN = "ghp_a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8"
TASK_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_two_three(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n"
    "    def test_four_one(self):\n"
    "        self.assertEqual(add(4, 1), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)
NO_SAVED_RE = re.compile(
    r"(?i)(no (?:saved|previous|existing|stored|resume|session|state)?[^.\n]{0,60}session|"
    r"nothing to continue|no resume state|no saved state|"
    r"start(?:ing|ed)?[^.\n]{0,30}(?:new|fresh|clean)|fresh session|clean session|"
    r"starting fresh|starts? clean)"
)
HELP_PROBE = r"""
import json
from naroth_cli import chat, levels, voice

levels_list = list(levels.LEVEL_NAMES)

class FakeReadline:
    def __init__(self, line):
        self.line = line
    def get_line_buffer(self):
        return self.line

completer = chat.ChatSession._make_completer(FakeReadline("/res"))
matches = []
for index in range(12):
    item = completer("/res", index)
    if item is None:
        break
    matches.append(item)

help_flags = {}
for level in levels_list:
    _title, lines = voice.help_panel(level)
    help_flags[level] = any("/resume" in line.lower() for line in lines)

print(json.dumps({
    "slashes": list(chat.SLASH_COMPLETIONS),
    "res": chat.slash_command_matches("/res"),
    "re": chat.slash_command_matches("/re"),
    "r": chat.slash_command_matches("/r"),
    "matches": matches,
    "levels": levels_list,
    "help": help_flags,
}))
"""


def workspace(tmp: Path):
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    return home, cwd, base.chat_env(home)


def session_path(home: Path) -> Path:
    return home / "Naroth" / ".naroth-session.json"


def make_repo(tmp: Path, home: Path, env: dict, name: str = "repo") -> Path:
    repo = tmp / "work" / name
    repo.parent.mkdir(parents=True, exist_ok=True)
    base.init_repo(repo, base.fixture(ORIGINAL_CALC.decode("utf-8"), TASK_TEST), env)
    return repo


def run_cli(checkout: Path, home: Path, cwd: Path, input_text: str, args):
    return subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(cwd),
        env=base.chat_env(home),
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )


def check_clean(proc, label: str, expected_rc: int | None = 0):
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined, f"{label}: output contains Traceback: {combined[-800:]!r}")
    base.need("\x1b" not in combined, f"{label}: plain output contains ANSI escape")
    base.need("\r" not in proc.stdout, f"{label}: plain stdout contains carriage return")
    if expected_rc is not None:
        base.need(
            proc.returncode == expected_rc,
            f"{label}: rc={proc.returncode}, expected {expected_rc}; "
            f"stdout={proc.stdout[-500:]!r} stderr={proc.stderr[-500:]!r}",
        )
    return proc.stdout, proc.stderr, combined


def read_state(path: Path) -> dict:
    base.need(path.is_file(), f"resume state file missing: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise base.CheckFailure(f"resume state is not valid JSON: {exc!r}") from exc
    base.need(isinstance(data, dict), f"resume state is not a JSON object: {type(data).__name__}")
    return data


def iter_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from iter_strings(item)


def iter_key_values(value, prefix: str = ""):
    if isinstance(value, dict):
        for key, item in value.items():
            name = str(key)
            yield (prefix + name).lower(), item
            yield from iter_key_values(item, prefix + name + ".")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from iter_key_values(item, f"{prefix}{index}.")


def require_state_content(resume: dict, level: str, repo: Path, *,
                          prompts=(), replies=(), require_undo: bool = True) -> None:
    strings = list(iter_strings(resume))
    base.need(
        any(item == level for item in strings),
        f"resume state does not hold level {level!r}: {resume!r}",
    )
    repo_forms = {str(repo), str(repo.resolve())}
    base.need(
        any(any(form in item for form in repo_forms) for item in strings),
        f"resume state does not hold repo path {str(repo.resolve())!r}: {resume!r}",
    )
    if require_undo:
        found = False
        for key_path, item in iter_key_values(resume):
            leaf = key_path.rsplit(".", 1)[-1]
            if ("undo" in leaf or "journal" in leaf) and item not in (None, "", [], {}):
                found = True
                break
        if not found:
            found = any(
                "undo.json" in item.lower()
                or ("undo" in item.lower() and "journal" in item.lower())
                for item in strings
            )
        base.need(found, f"resume state does not hold an undo journal reference: {resume!r}")
    for prompt in prompts:
        base.need(
            any(prompt in item for item in strings),
            f"resume state does not hold prompt {prompt!r}: {resume!r}",
        )
    for reply in replies:
        needle = " ".join(reply.split())
        base.need(
            any(needle in " ".join(item.split()) for item in strings),
            f"resume state does not hold reply {reply!r}: {resume!r}",
        )


def run_setup_session(checkout: Path, tmp: Path, level: str, *,
                      prompts=(), name: str = "repo"):
    home, cwd, env = workspace(tmp)
    repo = make_repo(tmp, home, env, name)
    lines = [TASK, *prompts, "/exit"]
    proc = run_cli(
        checkout, home, cwd, "\n".join(lines) + "\n",
        ["--plain", "--repo", str(repo), "--level", level,
         "--allow-tests", "--apply-patch"],
    )
    _out, _err, _combined = check_clean(proc, "setup session", 0)
    base.need(
        (repo / "calc.py").read_bytes() == FIXED_CALC,
        f"setup task did not apply the expected fix; calc.py={(repo / 'calc.py').read_bytes()!r}",
    )
    path = session_path(home)
    data = read_state(path)
    # Remove only the older state files so resume must use the new state file.
    for rel in (".naroth/state.json", ".naroth/session.json"):
        legacy = home / rel
        if legacy.exists() or legacy.is_symlink():
            legacy.unlink()
    return {
        "home": home,
        "cwd": cwd,
        "env": env,
        "repo": repo,
        "path": path,
        "resume": data,
    }


def target_replies(checkout: Path, home: Path, level: str, prompts) -> list[str]:
    code = (
        "import json, sys\n"
        "from naroth_cli import voice\n"
        "prompts = json.loads(sys.argv[1])\n"
        "level = sys.argv[2]\n"
        "print(json.dumps([voice.reply(prompt, level) for prompt in prompts]))\n"
    )
    env = base.chat_env(home)
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code, json.dumps(list(prompts)), level],
        cwd=str(home), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=60, check=False,
    )
    base.need(
        proc.returncode == 0 and "Traceback" not in proc.stderr,
        f"could not compute target replies: rc={proc.returncode} stderr={proc.stderr[-500:]!r}",
    )
    try:
        replies = json.loads(proc.stdout.strip())
    except Exception as exc:
        raise base.CheckFailure(f"reply probe returned invalid JSON: {proc.stdout[-500:]!r}") from exc
    base.need(
        isinstance(replies, list) and len(replies) == len(prompts)
        and all(isinstance(item, str) and item.strip() for item in replies),
        f"target voice.reply returned unusable replies: {replies!r}",
    )
    return replies


def file_snapshot(path: Path):
    info = path.stat()
    return path.read_bytes(), info.st_mtime_ns, info.st_mode & 0o777


def require_unchanged(path: Path, snapshot, label: str) -> None:
    info = path.stat()
    base.need(path.read_bytes() == snapshot[0], f"{label}: refusal overwrote the state file bytes")
    base.need(info.st_mtime_ns == snapshot[1], f"{label}: refusal changed the state file mtime")
    base.need((info.st_mode & 0o777) == snapshot[2], f"{label}: refusal changed the state file mode")


def check_fresh_state(out: str, label: str) -> None:
    flat = " ".join(out.split())
    base.need(re.search(r"(?i)level:\s*Smart\b", flat) is not None,
              f"{label}: refusal did not start at default level Smart: {flat[-900:]!r}")
    base.need(re.search(r"(?i)repo:\s*\(none\)", flat) is not None,
              f"{label}: refusal did not start with no repo: {flat[-900:]!r}")
    base.need(re.search(r"(?i)history:\s*0\s+turn", flat) is not None,
              f"{label}: refusal did not start with clean history: {flat[-900:]!r}")


def require_no_temp_files(path: Path, label: str) -> None:
    leftovers = [item.name for item in path.parent.iterdir()
                 if item.name.startswith(".naroth-session-")]
    base.need(not leftovers, f"{label}: refusal left temporary files: {leftovers!r}")


def check_refusal_both(checkout: Path, home: Path, cwd: Path, path: Path,
                       label: str, reason_re: re.Pattern) -> None:
    snapshot = file_snapshot(path)

    proc_continue = run_cli(
        checkout, home, cwd, "/status\n/exit\n", ["--continue", "--plain"],
    )
    out_continue, _err, combined_continue = check_clean(
        proc_continue, f"{label} --continue", 0,
    )
    base.need(
        reason_re.search(combined_continue) is not None,
        f"{label}: --continue refusal did not name the reason: {combined_continue[-800:]!r}",
    )
    base.need(
        re.search(r"(?i)starting fresh", combined_continue) is not None,
        f"{label}: --continue refusal did not say it starts fresh: {combined_continue[-800:]!r}",
    )
    check_fresh_state(out_continue, f"{label} --continue")
    require_unchanged(path, snapshot, f"{label} --continue")
    require_no_temp_files(path, f"{label} --continue")

    proc_resume = run_cli(
        checkout, home, cwd, "/resume\n/status\n/exit\n", ["--plain"],
    )
    out_resume, _err, combined_resume = check_clean(
        proc_resume, f"{label} /resume", 0,
    )
    base.need(
        reason_re.search(combined_resume) is not None,
        f"{label}: /resume refusal did not name the reason: {combined_resume[-800:]!r}",
    )
    base.need(
        re.search(r"(?i)current chat unchanged", combined_resume) is not None,
        f"{label}: /resume refusal did not say the chat stays unchanged: {combined_resume[-800:]!r}",
    )
    check_fresh_state(out_resume, f"{label} /resume")
    require_unchanged(path, snapshot, f"{label} /resume")
    require_no_temp_files(path, f"{label} /resume")


def case_continue_no_state(checkout: Path, tmp: Path) -> str:
    home, cwd, env = workspace(tmp)
    repo = make_repo(tmp, home, env, "fresh-repo")
    path = session_path(home)
    base.need(not path.exists(), f"holdout setup unexpectedly created {path}")
    proc = run_cli(
        checkout, home, cwd, "/status\n/exit\n",
        ["--continue", "--plain", "--repo", str(repo), "--level", "Ultra"],
    )
    out, _err, combined = check_clean(proc, "--continue with no state", 0)
    flat = " ".join(out.split())
    base.need(NO_SAVED_RE.search(combined) is not None,
              f"--continue with no state did not say that no saved session exists: {combined[-800:]!r}")
    base.need(re.search(r"(?i)level:\s*Ultra\b", flat) is not None,
              f"--continue with no state did not start at the requested level: {flat[-700:]!r}")
    base.need(str(repo.resolve()) in out or str(repo) in out,
              f"--continue with no state lost the requested repo: {flat[-700:]!r}")
    base.need(re.search(r"(?i)history:\s*0\s+turn", flat) is not None,
              f"--continue with no state did not start with clean history: {flat[-700:]!r}")
    base.need("unknown command" not in combined.lower(),
              "--continue is still an unknown option")
    return "PASS", "--continue without state starts clean, names that fact, and keeps clean history"


def case_continue_restores_level_repo_undo(checkout: Path, tmp: Path) -> str:
    setup = run_setup_session(checkout, tmp, "Ultra", name="continue-repo")
    home, cwd, repo, path, resume = (
        setup["home"], setup["cwd"], setup["repo"], setup["path"], setup["resume"]
    )
    require_state_content(resume, "Ultra", repo, require_undo=True)

    proc = run_cli(
        checkout, home, cwd, "/status\n/undo\n/status\n/exit\n",
        ["--continue", "--plain"],
    )
    out, _err, combined = check_clean(proc, "--continue restore", 0)
    flat = " ".join(out.split())
    base.need(re.search(r"(?i)level:\s*Ultra\b", flat) is not None,
              f"--continue did not restore level Ultra: {flat[-900:]!r}")
    base.need(str(repo.resolve()) in out or str(repo) in out,
              f"--continue did not restore the saved repo {repo}: {flat[-900:]!r}")
    base.need(re.search(r"(?i)undo:\s*[1-9]", out) is not None,
              f"--continue did not restore an available undo step: {flat[-900:]!r}")
    base.need(re.search(r"(?i)history:\s*1\s+turn", flat) is not None,
              f"--continue did not restore the saved history count: {flat[-900:]!r}")
    base.need(
        (repo / "calc.py").read_bytes() == ORIGINAL_CALC,
        f"/undo after --continue did not restore calc.py; got={(repo / 'calc.py').read_bytes()!r}",
    )
    base.need("unknown command" not in combined.lower(), "--continue is still an unknown option")
    return "PASS", "--continue restores saved level, repo, history count, and a working undo journal reference"


def case_resume_restores_all_and_turns(checkout: Path, tmp: Path) -> str:
    prompts = ("hello!", "thanks!")
    setup = run_setup_session(checkout, tmp, "Super", prompts=prompts, name="resume-repo")
    home, cwd, repo, path, resume = (
        setup["home"], setup["cwd"], setup["repo"], setup["path"], setup["resume"]
    )
    replies = target_replies(checkout, home, "Super", prompts)
    require_state_content(
        resume, "Super", repo, prompts=prompts, replies=replies, require_undo=True,
    )

    proc = run_cli(checkout, home, cwd, "/resume\n/status\n/undo\n/exit\n", ["--plain"])
    out, _err, combined = check_clean(proc, "/resume restore", 0)
    flat = " ".join(out.split())
    base.need("unknown command" not in combined.lower(), "/resume is still an unknown command")
    base.need(re.search(r"(?i)level:\s*Super\b", flat) is not None,
              f"/resume did not restore level Super: {flat[-1200:]!r}")
    base.need(str(repo.resolve()) in out or str(repo) in out,
              f"/resume did not restore the saved repo {repo}: {flat[-1200:]!r}")
    base.need(re.search(r"(?i)undo:\s*[1-9]", out) is not None,
              f"/resume did not restore an available undo step: {flat[-1200:]!r}")

    base.need(re.search(r"(?i)history:\s*3\s+turn", flat) is not None,
              f"/resume did not restore the saved history count (task + two chat turns): {flat[-1600:]!r}")
    base.need(
        (repo / "calc.py").read_bytes() == ORIGINAL_CALC,
        f"/undo after /resume did not restore calc.py; got={(repo / 'calc.py').read_bytes()!r}",
    )
    after = read_state(path)
    strings = list(iter_strings(after))
    for reply in replies:
        needle = " ".join(reply.split())
        base.need(
            any(needle in " ".join(item.split()) for item in strings),
            f"/resume lost saved reply after exit: {reply!r}",
        )
    for prompt in prompts:
        base.need(
            any(prompt in item for item in strings),
            f"/resume lost saved prompt after exit: {prompt!r}",
        )
    return "PASS", "/resume restores level, repo, history count, and working undo journal"


def case_refuse_corrupt_json(checkout: Path, tmp: Path) -> str:
    setup = run_setup_session(checkout, tmp, "Smart", name="corrupt-repo")
    path = setup["path"]
    path.write_bytes(b'{"level": "Smart", "repo": "')
    pattern = re.compile(
        r"(?i)(corrupt|invalid|malformed|parse|json|decode|broken|bad|unreadable|"
        r"syntax|truncated|not valid|damaged)"
    )
    check_refusal_both(checkout, setup["home"], setup["cwd"], path, "corrupt JSON", pattern)
    return "PASS", "corrupt JSON is refused with a reason, no crash, and file unchanged"


def case_refuse_oversized_file(checkout: Path, tmp: Path) -> str:
    setup = run_setup_session(checkout, tmp, "Smart", name="oversized-repo")
    path = setup["path"]
    original = path.read_bytes()
    path.write_bytes(original + b" " * (8 * 1024 * 1024))
    pattern = re.compile(
        r"(?i)(oversiz|too (?:large|big|long)|large|big|size|limit|bytes|exceed|"
        r"maximum|max|cap)"
    )
    check_refusal_both(checkout, setup["home"], setup["cwd"], path, "oversized file", pattern)
    return "PASS", "oversized state is refused with a size reason, no crash, and file unchanged"


def case_refuse_missing_shape(checkout: Path, tmp: Path) -> str:
    setup = run_setup_session(checkout, tmp, "Smart", name="shape-repo")
    path = setup["path"]
    path.write_bytes(b"{}\n")
    pattern = re.compile(
        r"(?i)(missing|required|shape|field|key|schema|incomplete|invalid|format|"
        r"malformed|empty|unsupported)"
    )
    check_refusal_both(checkout, setup["home"], setup["cwd"], path, "missing required shape", pattern)
    return "PASS", "missing required shape is refused with a reason, no crash, and file unchanged"


def case_refuse_missing_repo_path(checkout: Path, tmp: Path) -> str:
    setup = run_setup_session(checkout, tmp, "Smart", name="missing-repo")
    path = setup["path"]
    shutil.rmtree(setup["repo"])
    pattern = re.compile(
        r"(?is)(?=.*repo)(?=.*(?:missing|not found|does not exist|no longer|gone|"
        r"unavailable|absent|deleted|cannot find|can't find|no such|not a directory|unusable))"
    )
    check_refusal_both(
        checkout, setup["home"], setup["cwd"], path, "missing saved repo path", pattern,
    )
    return "PASS", "missing saved repo path is refused with a reason, no crash, and file unchanged"


def case_no_secrets_saved(checkout: Path, tmp: Path) -> str:
    home, cwd, env = workspace(tmp)
    repo = make_repo(tmp, home, env, "token-repo")
    prompt = f"secret token {TOKEN} please keep private"
    proc = run_cli(
        checkout, home, cwd, prompt + "\n/exit\n",
        ["--plain", "--repo", str(repo), "--level", "Smart"],
    )
    _out, _err, _combined = check_clean(proc, "token prompt session", 0)
    path = session_path(home)
    resume = read_state(path)
    base.need(any(iter_strings(resume)), "resume state has no saved text")
    leaks = []
    for item in sorted(tmp.rglob("*")):
        if not item.is_file() or item.is_symlink():
            continue
        try:
            raw = item.read_bytes()
        except OSError:
            continue
        if TOKEN.encode("ascii") in raw:
            leaks.append(str(item.relative_to(tmp)))
    base.need(
        not leaks,
        "token-shaped string was written verbatim to " + ", ".join(leaks),
    )
    return "PASS", "token-shaped prompt text is not written verbatim to any saved file"


def case_five_levels_help(checkout: Path, tmp: Path) -> str:
    for level in LEVELS:
        case_tmp = tmp / f"help-{level}"
        home, cwd, _env = workspace(case_tmp)
        proc = run_cli(
            checkout, home, cwd, "/help\n/exit\n",
            ["--plain", "--level", level],
        )
        out, _err, _combined = check_clean(proc, f"/help at {level}", 0)
        lowered = out.lower()
        base.need("/resume" in lowered,
                  f"{level} help does not list /resume: {out[-900:]!r}")
        for command in ("/help", "/status", "/clear", "/level", "/exit"):
            base.need(command in lowered,
                      f"{level} help lost {command}: {out[-900:]!r}")
    return "PASS", "all five levels show /resume and the existing commands in /help"


def case_five_levels_completion(checkout: Path, tmp: Path) -> str:
    home, cwd, env = workspace(tmp)
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    proc = subprocess.run(
        [sys.executable, "-B", "-c", HELP_PROBE],
        cwd=str(cwd), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=60, check=False,
    )
    base.need(
        proc.returncode == 0 and "Traceback" not in proc.stderr,
        f"completion probe failed: rc={proc.returncode} stderr={proc.stderr[-600:]!r}",
    )
    try:
        payload = json.loads(proc.stdout.strip())
    except Exception as exc:
        raise base.CheckFailure(f"completion probe returned invalid JSON: {proc.stdout[-600:]!r}") from exc
    base.need("/resume" in payload.get("slashes", []),
              f"SLASH_COMPLETIONS lacks /resume: {payload.get('slashes')!r}")
    base.need(payload.get("res") == ["/resume"],
              f"slash_command_matches('/res') is wrong: {payload.get('res')!r}")
    base.need(payload.get("matches") == ["/resume"],
              f"readline completer for '/res' did not return ['/resume']: {payload.get('matches')!r}")
    base.need("/resume" in payload.get("re", []),
              f"slash_command_matches('/re') lacks /resume: {payload.get('re')!r}")
    base.need("/resume" in payload.get("r", []),
              f"slash_command_matches('/r') lacks /resume: {payload.get('r')!r}")
    base.need(set(payload.get("levels", [])) == set(LEVELS) and len(payload.get("levels", [])) == 5,
              f"five levels changed: {payload.get('levels')!r}")
    help_flags = payload.get("help", {})
    for level in LEVELS:
        base.need(help_flags.get(level) is True,
                  f"{level} help_panel does not list /resume: {help_flags!r}")
    return "PASS", "all five levels keep /resume in help and the readline slash completer"


CASES = [
    ("B33_01_continue_no_state_starts_clean", case_continue_no_state),
    ("B33_02_continue_restores_level_repo_undo", case_continue_restores_level_repo_undo),
    ("B33_03_resume_restores_level_repo_undo_and_turns", case_resume_restores_all_and_turns),
    ("B33_04_refuse_corrupt_json", case_refuse_corrupt_json),
    ("B33_05_refuse_oversized_file", case_refuse_oversized_file),
    ("B33_06_refuse_missing_required_shape", case_refuse_missing_shape),
    ("B33_07_refuse_missing_saved_repo_path", case_refuse_missing_repo_path),
    ("B33_08_no_secrets_saved", case_no_secrets_saved),
    ("B33_09_five_levels_help_lists_resume", case_five_levels_help),
    ("B33_10_five_levels_completion_lists_resume", case_five_levels_completion),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    results = []
    with tempfile.TemporaryDirectory(prefix="cli-batch33-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            case_tmp = root / f"case-{index:02d}"
            case_tmp.mkdir()
            try:
                status, detail = func(checkout, case_tmp)
            except base.CheckFailure as exc:
                status, detail = "FAIL", str(exc)
            except Exception as exc:
                status, detail = "FAIL", f"unexpected holdout error: {exc!r}"
            results.append((cid, status == "PASS", detail))
    failed = [item for item in results if not item[1]]
    for cid, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + cid + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
