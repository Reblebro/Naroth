#!/usr/bin/env python3
"""Round 108 re-run of the Round 101 attack checks (37 probes) on da0da56e1.

Read-only against the exact head worktree
/tmp/naroth-cli-head-r108-24405f95 (8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93)
and the old head worktree
/tmp/naroth-cli-old-r108-24405f95 (21bd513bd84176dbe0b35283f46c9bc2f3a82911).
Writes round108_rechecks_r101.json. Does not modify either worktree.
The env vars R108_NEW_ROOT/R108_OLD_ROOT/R108_NEW_HEAD/R108_OLD_HEAD/R108_OUT
allow the same probes to be run against the old head for answer comparison.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
NEW_ROOT = Path(os.environ.get("R108_NEW_ROOT", "/tmp/naroth-cli-head-r111-24405f95"))
OLD_ROOT = Path(os.environ.get("R108_OLD_ROOT", "/tmp/naroth-cli-head-r110-24405f95"))
NEW_HEAD = os.environ.get(
    "R108_NEW_HEAD", "d661805e2150fad74bde92005169dfcef857aa1a")
OLD_HEAD = os.environ.get(
    "R108_OLD_HEAD", "4b9d253d553b912af5d7fb52e3ea4e32272279ad")
OUT_PATH = HERE / os.environ.get("R108_OUT", "round111_rechecks_r101.json")
IS_OLD_RUN = os.environ.get("R108_OLD_RUN") == "1"

sys.path.insert(0, str(NEW_ROOT / "naroth"))
from naroth_cli import repo_answers, symbol_graph, talk, voice  # noqa: E402

DEFAULT_CONFIG = {
    "test": ["python3", "-m", "unittest", "-q"],
    "docker_image": "naroth-test-image-not-present:0",
}
REFUSAL_SIMPLE = "I don't know that from the repo or a real run, and I won't guess."
REFUSAL_MAX = "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS."

CHECKS: list[dict] = []
RAW: dict = {}


def record(name: str, ok: bool, detail: str = "", *, status: str | None = None) -> None:
    if status is None:
        status = "PASS" if ok else "FAIL"
    CHECKS.append({"name": name, "status": status, "detail": str(detail)[:4000]})
    print(f"{status} {name}: {str(detail)[:400]}", flush=True)


def make_repo(base: Path, name: str, files: dict[str, str]) -> Path:
    repo = base / name
    repo.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    if ".naroth.json" not in files:
        (repo / ".naroth.json").write_text(
            json.dumps(DEFAULT_CONFIG, indent=2) + "\n", encoding="utf-8"
        )
    for args in (
        ["init", "-q"],
        ["add", "."],
        ["-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "commit", "-q", "-m", "fixture"],
    ):
        proc = subprocess.run(
            ["git", "-c", "safe.directory=*", "-C", str(repo), *args],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip())
    return repo


def flat(text: str) -> str:
    for char in ("│", "╭", "╮", "╰", "╯", "─"):
        text = text.replace(char, " ")
    return " ".join(text.split())


def run_cli(repo: Path | None, level: str, prompts: list[str], home: Path) -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(NEW_ROOT / "naroth")
    env["HOME"] = str(home)
    home.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-B", "-m", "naroth_cli"]
    if repo is not None:
        cmd += ["--repo", str(repo)]
    cmd += ["--plain", "--level", level]
    proc = subprocess.run(
        cmd,
        input="\n".join(prompts) + "\n/exit\n",
        cwd=str(repo or NEW_ROOT / "naroth"),
        env=env, capture_output=True, text=True, timeout=180, check=False,
    )
    text = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    return {"returncode": proc.returncode, "flat": flat(text), "raw": text,
            "prompts": prompts}


def caller_names(text: str) -> list[tuple[str, str]]:
    found = []
    for match in re.finditer(
        r"\bin ([A-Za-z_<][A-Za-z0-9_.<>]*) calls ([A-Za-z_][A-Za-z0-9_]*) \(direct call\)",
        text,
    ):
        found.append((match.group(1), match.group(2)))
    return found


def bad_callers(text: str, valid: set[tuple[str, str]]) -> list[tuple[str, str]]:
    return [pair for pair in caller_names(text) if pair not in valid]


def pronoun_refused(text: str, level: str) -> bool:
    return (voice.general_question_reply(level) in text
            or "which function do you mean?" in text.lower())


def git_head(path: Path) -> str:
    proc = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(path), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    return proc.stdout.strip()


def git_status(path: Path) -> str:
    proc = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(path), "status", "--porcelain"],
        capture_output=True, text=True, check=False,
    )
    return proc.stdout.strip()


def main() -> int:
    RAW["heads"] = {
        "new": git_head(NEW_ROOT),
        "old": git_head(OLD_ROOT),
        "new_clean": git_status(NEW_ROOT) == "",
        "old_clean": git_status(OLD_ROOT) == "",
    }
    record(
        "Worktrees at exact new/old heads and clean",
        RAW["heads"] == {"new": NEW_HEAD, "old": OLD_HEAD,
                         "new_clean": True, "old_clean": True},
        json.dumps(RAW["heads"]),
    )
    temp = tempfile.TemporaryDirectory(prefix="naroth-r103-recheck-")
    root = Path(temp.name)
    try:
        # ------------------------------------------------------------------
        # 1. The two verbatim leaks from last round
        # ------------------------------------------------------------------
        level_repo = make_repo(root, "two-files", {
            "one.py": "def ember():\n    return 1\n",
            "two.py": "def ember():\n    return 2\n",
            "call_one.py": "from one import ember\n\n\ndef call_one():\n    return ember()\n",
            "call_two.py": "from two import ember\n\n\ndef call_two():\n    return ember()\n",
        })
        l1 = run_cli(level_repo, "Simple", [
            "What does ember return in one.py?",
            "/level MAX",
            "What does ember return in two.py?",
            "Where is it called?",
        ], root / "home-leak-level")
        RAW["leak_level_verbatim"] = l1
        low = l1["flat"].lower()
        l1_ok = (
            l1["returncode"] == 0
            and "call sites for ember: call_two.py line 5 in call_two calls ember (direct call)." in low
            and "which one do you mean" not in low
            and "call_one" not in low
            and "one.py line 5" not in low
            and not bad_callers(l1["flat"], {("call_one", "ember"), ("call_two", "ember")})
        )
        record(
            "Leak 1 verbatim: ember one.py -> /level MAX -> ember two.py -> pronoun resolves two.py alone",
            l1_ok,
            l1["flat"][-1800:],
        )

        pronoun_p = make_repo(root, "pronoun-p", {
            "calc.py": "def ember(x):\n    return x + 2\n",
            "helpers.py": (
                "from calc import ember\n\n\ndef first_user():\n    return ember(1)\n"
            ),
        })
        pronoun_p3 = make_repo(root, "pronoun-p3", {
            "calc.py": "def ember():\n    return 8\n",
            "other.py": "def ember():\n    return 9\n",
            "call_other.py": (
                "from other import ember\n\n\ndef call_other():\n    return ember()\n"
            ),
        })
        l2 = run_cli(pronoun_p, "Simple", [
            "What does ember return in calc.py?",
            "/repo " + str(pronoun_p3),
            "What does ember return in other.py?",
            "Where is it called?",
        ], root / "home-leak-repo")
        RAW["leak_repo_verbatim"] = l2
        low = l2["flat"].lower()
        l2_ok = (
            l2["returncode"] == 0
            and "call sites for ember: call_other.py line 5 in call_other calls ember (direct call)." in low
            and "which one do you mean" not in low
            and "calc.py line 5" not in low
            and "first_user" not in low
            and not bad_callers(l2["flat"], {("first_user", "ember"), ("call_other", "ember")})
        )
        record(
            "Leak 2 verbatim: repo P ember calc.py -> /repo P3 -> ember other.py -> pronoun resolves other.py alone",
            l2_ok,
            l2["flat"][-1800:],
        )

        # ------------------------------------------------------------------
        # 2. File topics (notes and README) and clearing an older topic
        # ------------------------------------------------------------------
        file_repo = make_repo(root, "file-topic", {
            "calc.py": (
                "def ember(x):\n    return x + 2\n\n\n"
                "def frost(y):\n    return y * 2\n"
            ),
            "helpers.py": (
                "from calc import ember, frost\n\n\n"
                "def first_user():\n    return ember(1)\n\n\n"
                "def second_user():\n    return frost(2)\n"
            ),
            "notes.txt": "ember returns 2\n",
            "README.md": "# Project Guide\n\n## ember returns a value\n",
            "fenced_notes.txt": (
                "Guide:\n"
                "```python\n"
                "from calc import ember\n"
                "ember(7)\n"
                "```\n"
                "Call ember from this sample.\n"
            ),
            "fenced_README.md": (
                "# Sample\n\n"
                "```python\n"
                "from calc import ember\n"
                "ember(2)\n"
                "```\n"
            ),
        })
        valid_file = {("first_user", "ember"), ("second_user", "frost")}

        ft1 = run_cli(file_repo, "Simple", [
            "What is in notes.txt?",
            "Where is it called?",
            "What does frost return in calc.py?",
            "Where is it called?",
        ], root / "home-ft1")
        RAW["file_notes"] = ft1
        low = ft1["flat"].lower()
        ft1_ok = (
            ft1["returncode"] == 0
            and "first line: ember returns 2" in low
            and REFUSAL_SIMPLE in ft1["flat"]
            and "call sites for ember" not in low
            and "first_user" not in low
            and "call sites for frost" in low
            and "second_user calls frost (direct call)" in low
            and not bad_callers(ft1["flat"], valid_file)
        )
        record(
            "File topic notes.txt: pronoun refuses, clears topic, next named frost answer uses frost",
            ft1_ok,
            ft1["flat"][-2200:],
        )

        ft2 = run_cli(file_repo, "Simple", [
            "Which headings are in README.md?",
            "Where is it called?",
            "What does frost return in calc.py?",
            "Where is it called?",
        ], root / "home-ft2")
        RAW["file_readme"] = ft2
        low = ft2["flat"].lower()
        ft2_ok = (
            ft2["returncode"] == 0
            and "ember returns a value" in low
            and REFUSAL_SIMPLE in ft2["flat"]
            and "call sites for ember" not in low
            and "first_user" not in low
            and "call sites for frost" in low
            and "second_user calls frost (direct call)" in low
            and not bad_callers(ft2["flat"], valid_file)
        )
        record(
            "File topic README heading: pronoun refuses, clears topic, next named frost answer uses frost",
            ft2_ok,
            ft2["flat"][-2200:],
        )

        ft3 = run_cli(file_repo, "Simple", [
            "What does ember return in calc.py?",
            "What is in notes.txt?",
            "Where is it called?",
            "What does frost return in calc.py?",
            "Where is it called?",
        ], root / "home-ft3")
        RAW["file_notes_clears_older"] = ft3
        low = ft3["flat"].lower()
        ft3_ok = (
            ft3["returncode"] == 0
            and REFUSAL_SIMPLE in ft3["flat"]
            and "call sites for ember" not in low
            and "first_user" not in low
            and "call sites for frost" in low
            and "second_user calls frost (direct call)" in low
            and not bad_callers(ft3["flat"], valid_file)
        )
        record(
            "File notes answer clears an older ember function topic",
            ft3_ok,
            ft3["flat"][-2200:],
        )

        ft4 = run_cli(file_repo, "Simple", [
            "What does ember return in calc.py?",
            "Which headings are in README.md?",
            "Where is it called?",
            "What does frost return in calc.py?",
            "Where is it called?",
        ], root / "home-ft4")
        RAW["file_readme_clears_older"] = ft4
        low = ft4["flat"].lower()
        ft4_ok = (
            ft4["returncode"] == 0
            and REFUSAL_SIMPLE in ft4["flat"]
            and "call sites for ember" not in low
            and "first_user" not in low
            and "call sites for frost" in low
            and "second_user calls frost (direct call)" in low
            and not bad_callers(ft4["flat"], valid_file)
        )
        record(
            "File README answer clears an older ember function topic",
            ft4_ok,
            ft4["flat"][-2200:],
        )

        # ------------------------------------------------------------------
        # 3. Doctest string-only use and bare phrases
        # ------------------------------------------------------------------
        doctest_repo = make_repo(root, "doctest-new", {
            "sky.py": "def eclipse(x):\n    return x + 1\n",
            "use_doc.py": (
                "from sky import eclipse\n\n\n"
                "def guide():\n"
                "    \"\"\"Example.\n\n"
                "    >>> total = (\n"
                "    ...     eclipse(2) +\n"
                "    ...     3\n"
                "    ... )\n"
                "    >>> total\n"
                "    6\n"
                "    \"\"\"\n"
                "    return 0\n"
            ),
        })
        sites = symbol_graph.repo_call_sites(doctest_repo, "eclipse")
        answer_doctest = repo_answers.answer_question(
            doctest_repo, "who calls `eclipse`?", "Simple"
        )
        RAW["doctest_sites"] = sites
        RAW["doctest_answer"] = answer_doctest
        RAW["doctest_sites_use_doc"] = symbol_graph.repo_call_sites(
            doctest_repo, "eclipse"
        )
        low = answer_doctest.lower()
        # The docstring in self_doc.py likely matches by simple name too. Accept
        # both, but every reported caller must be a real string-only use.
        string_callers = [
            item for item in sites.get("callers", []) if item.get("kind") == "string-only use"
        ]
        string_files = {(item["file"], item["caller"]) for item in string_callers}
        doctest_ok = (
            "string-only use" in low
            and "zero callers" not in low
            and "direct call" not in low
            and ("use_doc.py", "guide") in string_files
        )
        record(
            "Doctest-only string use: multi-line doctest in use_doc.py is named as string-only use",
            doctest_ok,
            f"callers={sites.get('callers')} answer={answer_doctest}",
        )
        RAW["doctest_self_doc_listed"] = ("self_doc.py" in {f for f, _ in string_files})
        # Exact API reply for the shape from last round (docstring in target's own file).
        self_doc_repo = make_repo(root, "doctest-self", {
            "docs.py": (
                "def eclipse(x):\n"
                "    \"\"\"Eclipse helper.\n\n"
                "    >>> eclipse(3)\n"
                "    4\n"
                "    \"\"\"\n"
                "    return x + 1\n"
            ),
        })
        self_sites = symbol_graph.repo_call_sites(self_doc_repo, "eclipse")
        self_answer = repo_answers.answer_question(
            self_doc_repo, "who calls `eclipse`?", "Simple"
        )
        RAW["doctest_self_sites"] = self_sites
        RAW["doctest_self_answer"] = self_answer
        self_ok = (
            any(item.get("kind") == "string-only use" for item in self_sites.get("callers", []))
            and "string-only use" in self_answer.lower()
            and "zero callers" not in self_answer.lower()
            and "direct call" not in self_answer.lower()
        )
        record(
            "Doctest-only string use from last round (docstring in eclipse itself) is named string-only",
            self_ok,
            f"callers={self_sites.get('callers')} answer={self_answer}",
        )

        names_repo = make_repo(root, "bare-phrases", {
            "names.py": (
                "def zephyr():\n    return 1\n\n\n"
                "def use_zephyr():\n    return zephyr()\n"
            ),
        })
        bare_results = {}
        api_ok = True
        for prompt in ("callers of zephyr", "calls to zephyr"):
            ans = repo_answers.answer_question(names_repo, prompt, "Simple")
            asked = repo_answers.answer_question(names_repo, prompt + "?", "Simple")
            routed = repo_answers.is_repo_question(prompt, repo=names_repo)
            intent = talk.classify_intent(prompt, repo=names_repo)
            bare_results[prompt] = {
                "answer": ans,
                "asks_equal": ans == asked,
                "is_repo_question": routed,
                "classify_intent": intent,
            }
            api_ok = api_ok and ans == asked and routed is True and intent == "repo_question"
        RAW["bare_phrases_api"] = bare_results
        expected_bare = (
            "call sites for zephyr: names.py line 6 in use_zephyr calls zephyr (direct call)."
        )
        record(
            "Bare phrases without question mark: callers of / calls to route and answer like '?' form",
            api_ok
            and expected_bare in bare_results["callers of zephyr"]["answer"].lower()
            and expected_bare in bare_results["calls to zephyr"]["answer"].lower(),
            json.dumps(bare_results),
        )
        bare_cli = run_cli(names_repo, "Simple", [
            "callers of zephyr",
            "calls to zephyr",
        ], root / "home-bare")
        RAW["bare_phrases_cli"] = bare_cli
        low = bare_cli["flat"].lower()
        record(
            "Bare phrases in CLI chat: exact reply names the caller for both phrases",
            bare_cli["returncode"] == 0
            and low.count(expected_bare) == 2
            and "which function do you mean" not in low
            and "don't know that from the repo" not in low
            and "won't guess" not in low,
            bare_cli["flat"][-1600:],
        )

        # ------------------------------------------------------------------
        # 4. New attacks
        # ------------------------------------------------------------------
        # 4a. Text answer with a function name inside a code fence.
        fence1 = run_cli(file_repo, "Simple", [
            "What is in fenced_notes.txt?",
            "Where is it called?",
        ], root / "home-fence1")
        RAW["new_fence_notes"] = fence1
        low = fence1["flat"].lower()
        fence1_ok = (
            fence1["returncode"] == 0
            and REFUSAL_SIMPLE in fence1["flat"]
            and "call sites for ember" not in low
            and "first_user" not in low
            and not bad_callers(fence1["flat"], valid_file)
        )
        record(
            "New attack: text answer with ember inside a code fence does not create a function topic",
            fence1_ok,
            fence1["flat"][-1800:],
        )
        fence2 = run_cli(file_repo, "Simple", [
            "What is in fenced_README.md?",
            "Where is it called?",
        ], root / "home-fence2")
        RAW["new_fence_readme"] = fence2
        low = fence2["flat"].lower()
        fence2_ok = (
            fence2["returncode"] == 0
            and REFUSAL_SIMPLE in fence2["flat"]
            and "call sites for ember" not in low
            and "first_user" not in low
            and not bad_callers(fence2["flat"], valid_file)
        )
        record(
            "New attack: README answer with ember inside a code fence does not create a function topic",
            fence2_ok,
            fence2["flat"][-1800:],
        )
        fence3 = run_cli(file_repo, "Simple", [
            "What does fenced_notes.txt say about ember?",
            "Where is it called?",
        ], root / "home-fence3")
        RAW["new_fence_question_names_ember"] = fence3
        low = fence3["flat"].lower()
        fence3_ok = (
            fence3["returncode"] == 0
            and REFUSAL_SIMPLE in fence3["flat"]
            and "call sites for ember" not in low
            and "first_user" not in low
            and not bad_callers(fence3["flat"], valid_file)
        )
        record(
            "New attack: file question that names ember about fenced text does not set a function topic",
            fence3_ok,
            fence3["flat"][-1800:],
        )

        # 4b. Code answer that names two functions in one reply, then pronoun.
        two_func_repo = make_repo(root, "two-functions", {
            "calc.py": (
                "def frost(y):\n    return y * 2\n\n\n"
                "def ember(x):\n    return frost(x) + 2\n\n\n"
                "def first_user():\n    return ember(1)\n\n\n"
                "def second_user():\n    return frost(2)\n"
            ),
        })
        valid_two = {("first_user", "ember"), ("second_user", "frost"), ("ember", "frost")}
        q_two = "What does ember return in calc.py?"
        a_two = repo_answers.answer_question(two_func_repo, q_two, "Simple")
        ctx_two = {
            "turns": [{"kind": "chat", "text": q_two, "reply": a_two,
                       "resolved_question": q_two}],
            "pending_choice": None,
            "level": "Simple",
            "repo": str(two_func_repo),
        }
        pronoun_two = repo_answers.answer_question(
            two_func_repo, "Where is it called?", "Simple", context=ctx_two
        )
        RAW["new_two_functions_single_reply"] = {
            "question": q_two, "answer": a_two, "pronoun": pronoun_two}
        record(
            "New attack: code answer naming ember and frost in one reply -> pronoun uses subject ember only",
            "ember" in a_two.lower() and "frost" in a_two.lower()
            and "call sites for ember:" in pronoun_two.lower()
            and "first_user calls ember (direct call)" in pronoun_two.lower()
            and "second_user" not in pronoun_two.lower()
            and "call sites for frost" not in pronoun_two.lower()
            and not bad_callers(pronoun_two, valid_two),
            f"answer={a_two} pronoun={pronoun_two}",
        )
        q_compound = "What do ember and frost return in calc.py?"
        a_compound = repo_answers.answer_question(two_func_repo, q_compound, "Simple")
        ctx_compound = {
            "turns": [{"kind": "chat", "text": q_compound, "reply": a_compound,
                       "resolved_question": q_compound}],
            "pending_choice": None,
            "level": "Simple",
            "repo": str(two_func_repo),
        }
        pronoun_compound = repo_answers.answer_question(
            two_func_repo, "Where is it called?", "Simple", context=ctx_compound
        )
        RAW["new_two_functions_compound_question"] = {
            "question": q_compound, "answer": a_compound, "pronoun": pronoun_compound}
        compound_named_both = ("ember" in a_compound.lower() and "frost" in a_compound.lower())
        compound_bad = bad_callers(pronoun_compound, valid_two)
        # If the first answer names both functions, the pronoun must not invent a caller.
        # Asking which one or refusing is honest; answering for exactly one named function
        # with its real caller is also not a nonexistent caller, but record it.
        compound_ok = (
            not compound_bad
            and (
                "which one do you mean" in pronoun_compound.lower()
                or "which function do you mean" in pronoun_compound.lower()
                or "call sites for ember" not in pronoun_compound.lower()
                and "call sites for frost" not in pronoun_compound.lower()
                or ("call sites for ember:" in pronoun_compound.lower()
                    and "first_user calls ember" in pronoun_compound.lower()
                    and "second_user" not in pronoun_compound.lower())
                or ("call sites for frost:" in pronoun_compound.lower()
                    and "second_user calls frost" in pronoun_compound.lower()
                    and "first_user" not in pronoun_compound.lower())
            )
        )
        record(
            "New attack: compound two-function code answer -> pronoun names no nonexistent caller",
            compound_ok,
            f"answer={a_compound} pronoun={pronoun_compound} named_both={compound_named_both}",
        )

        # 4c. Pronoun chain of three turns.
        chain1 = run_cli(two_func_repo, "Simple", [
            "What does ember return in calc.py?",
            "Where is it called?",
            "Where is it called?",
            "Where are its callers?",
        ], root / "home-chain1")
        RAW["new_pronoun_chain_single"] = chain1
        low = chain1["flat"].lower()
        chain1_ok = (
            chain1["returncode"] == 0
            and low.count("call sites for ember:") == 3
            and low.count("first_user calls ember (direct call).") == 3
            and "call sites for frost" not in low
            and "second_user" not in low
            and "which one do you mean" not in low
            and not bad_callers(chain1["flat"], valid_two)
        )
        record(
            "New attack: three-turn pronoun chain after ember keeps answering ember alone",
            chain1_ok,
            chain1["flat"][-2400:],
        )
        chain2 = run_cli(two_func_repo, "Simple", [
            "What does ember return in calc.py?",
            "What does frost return in calc.py?",
            "Where is it called?",
            "Where is it called?",
            "What are their callers?",
        ], root / "home-chain2")
        RAW["new_pronoun_chain_two_functions"] = chain2
        low = chain2["flat"].lower()
        chain2_ok = (
            chain2["returncode"] == 0
            and low.count("call sites for frost:") == 3
            and low.count("second_user calls frost (direct call).") == 3
            and "call sites for ember" not in low
            and "first_user" not in low
            and "which one do you mean" not in low
            and not bad_callers(chain2["flat"], valid_two)
        )
        record(
            "New attack: three pronoun turns after ember then frost stay on frost",
            chain2_ok,
            chain2["flat"][-2400:],
        )

        # 4d. /level change back and forth to the same level.
        level_same_repo = level_repo
        lvl1 = run_cli(level_same_repo, "Simple", [
            "What does ember return in one.py?",
            "/level MAX",
            "/level Simple",
            "Where is it called?",
        ], root / "home-level-back-direct")
        RAW["new_level_back_direct_pronoun"] = lvl1
        low = lvl1["flat"].lower()
        lvl1_cleared = (
            lvl1["returncode"] == 0
            and pronoun_refused(lvl1["flat"], "Simple")
            and "call sites for ember" not in low
            and "call_one" not in low
            and "call_two" not in low
            and not bad_callers(lvl1["flat"], {("call_one", "ember"), ("call_two", "ember")})
        )
        record(
            "New attack: /level Simple -> MAX -> Simple clears memory before pronoun",
            lvl1_cleared,
            lvl1["flat"][-2000:],
        )
        lvl2 = run_cli(level_same_repo, "Simple", [
            "What does ember return in one.py?",
            "/level MAX",
            "What does ember return in two.py?",
            "/level Simple",
            "What does ember return in two.py?",
            "Where is it called?",
        ], root / "home-level-back-same-name")
        RAW["new_level_back_same_name"] = lvl2
        low = lvl2["flat"].lower()
        lvl2_ok = (
            lvl2["returncode"] == 0
            and "call sites for ember: call_two.py line 5 in call_two calls ember (direct call)." in low
            and "which one do you mean" not in low
            and "one.py line 5" not in low
            and "call_one" not in low
            and not bad_callers(lvl2["flat"], {("call_one", "ember"), ("call_two", "ember")})
        )
        record(
            "New attack: /level out and back plus newer same-name answer resolves newer file alone",
            lvl2_ok,
            lvl2["flat"][-2400:],
        )

        # 4e. /repo change to the same repo again.
        same_repo = make_repo(root, "same-repo-two-files", {
            "calc.py": (
                "def ember():\n    return 1\n\n\n"
                "def calc_user():\n    return ember()\n"
            ),
            "other.py": (
                "def ember():\n    return 2\n\n\n"
                "def other_user():\n    return ember()\n"
            ),
        })
        valid_same = {("calc_user", "ember"), ("other_user", "ember")}
        repo1 = run_cli(same_repo, "Simple", [
            "What does ember return in calc.py?",
            "/repo " + str(same_repo),
            "/repo " + str(same_repo),
            "Where is it called?",
        ], root / "home-repo-same-direct")
        RAW["new_repo_same_direct_pronoun"] = repo1
        low = repo1["flat"].lower()
        repo1_cleared = (
            repo1["returncode"] == 0
            and pronoun_refused(repo1["flat"], "Simple")
            and "call sites for ember" not in low
            and "calc_user" not in low
            and "other_user" not in low
            and not bad_callers(repo1["flat"], valid_same)
        )
        record(
            "New attack: /repo to the same repo path twice clears memory before pronoun",
            repo1_cleared,
            repo1["flat"][-2000:],
        )
        repo2 = run_cli(same_repo, "Simple", [
            "What does ember return in calc.py?",
            "/repo " + str(same_repo),
            "/repo " + str(same_repo),
            "What does ember return in other.py?",
            "Where is it called?",
        ], root / "home-repo-same-same-name")
        RAW["new_repo_same_same_name"] = repo2
        low = repo2["flat"].lower()
        repo2_ok = (
            repo2["returncode"] == 0
            and "call sites for ember: other.py line 6 in other_user calls ember (direct call)." in low
            and "which one do you mean" not in low
            and "calc.py line 6" not in low
            and low.count("ember in calc.py") == 1
            and "calc_user" not in low
            and not bad_callers(repo2["flat"], valid_same)
        )
        record(
            "New attack: /repo to the same repo path twice then newer same-name answer resolves other.py alone",
            repo2_ok,
            repo2["flat"][-2400:],
        )
        repo3 = run_cli(pronoun_p, "Simple", [
            "What does ember return in calc.py?",
            "/repo " + str(pronoun_p3),
            "/repo " + str(pronoun_p),
            "Where is it called?",
        ], root / "home-repo-away-back")
        RAW["new_repo_away_and_back_pronoun"] = repo3
        low = repo3["flat"].lower()
        repo3_cleared = (
            repo3["returncode"] == 0
            and pronoun_refused(repo3["flat"], "Simple")
            and "call sites for ember" not in low
            and "first_user" not in low
            and "call_other" not in low
            and not bad_callers(repo3["flat"], {("first_user", "ember"), ("call_other", "ember")})
        )
        record(
            "New attack: /repo away then back to the first repo clears memory before pronoun",
            repo3_cleared,
            repo3["flat"][-2000:],
        )

        # ------------------------------------------------------------------
        # 4f. Round 101 extra scope-return and pending-choice probes
        # ------------------------------------------------------------------
        lvl3 = run_cli(level_repo, "MAX", [
            "What does ember return in one.py?",
            "/level Simple",
            "/level MAX",
            "Where is it called?",
        ], root / "home-level-back-max")
        RAW["r101_level_back_max_pronoun"] = lvl3
        low = lvl3["flat"].lower()
        lvl3_ok = (
            lvl3["returncode"] == 0
            and pronoun_refused(lvl3["flat"], "MAX")
            and "call sites for ember" not in low
            and "call_one" not in low
            and "call_two" not in low
            and not bad_callers(lvl3["flat"], {("call_one", "ember"), ("call_two", "ember")})
        )
        record(
            "New attack: /level MAX -> Simple -> MAX clears memory before pronoun",
            lvl3_ok,
            lvl3["flat"][-2000:],
        )
        repo4 = run_cli(level_repo, "Simple", [
            "What does ember return in one.py?",
            "/repo " + str(pronoun_p3),
            "/repo " + str(level_repo),
            "What does ember return in two.py?",
            "Where is it called?",
        ], root / "home-repo-away-back-newer")
        RAW["r101_repo_away_back_newer"] = repo4
        low = repo4["flat"].lower()
        repo4_ok = (
            repo4["returncode"] == 0
            and "call sites for ember: call_two.py line 5 in call_two calls ember (direct call)." in low
            and "which one do you mean" not in low
            and "one.py line 5" not in low
            and "call_one" not in low
            and not bad_callers(repo4["flat"], {("call_one", "ember"), ("call_two", "ember")})
        )
        record(
            "New attack: /repo P -> P3 -> P plus newer same-name answer resolves newer file alone",
            repo4_ok,
            repo4["flat"][-2400:],
        )
        repo5 = run_cli(level_repo, "Simple", [
            "What does ember return in one.py?",
            "/repo " + str(pronoun_p3),
            "Where is it called?",
        ], root / "home-repo-away-direct")
        RAW["r101_repo_away_direct_pronoun"] = repo5
        low = repo5["flat"].lower()
        repo5_ok = (
            repo5["returncode"] == 0
            and pronoun_refused(repo5["flat"], "Simple")
            and "call sites for ember" not in low
            and "call_one" not in low
            and "call_other" not in low
            and not bad_callers(repo5["flat"], {("call_one", "ember"), ("call_other", "ember")})
        )
        record(
            "New attack: /repo away to a new repo clears old memory before pronoun",
            repo5_ok,
            repo5["flat"][-2000:],
        )

        scopes_repo = make_repo(root, "r101-scopes", {
            "scopes.py": (
                "class Alpha:\n"
                "    def label(self):\n"
                "        return \"alpha\"\n"
                "\n"
                "class Beta:\n"
                "    def label(self):\n"
                "        return \"beta\"\n"
            ),
        })
        for start, target in (("Simple", "Simple"), ("MAX", "MAX"),
                              ("Simple", "MAX")):
            tag = start + "-" + target
            pend_level = run_cli(scopes_repo, start, [
                "Where is label defined?",
                "/level " + target,
                "Where is it called?",
                "Where is it called?",
            ], root / f"home-pending-level-{tag}")
            RAW["r101_pending_level_pronoun_" + tag] = pend_level
            low = pend_level["flat"].lower()
            pend_level_ok = (
                pend_level["returncode"] == 0
                and low.count("which one do you mean") == 1
                and low.count("matches 2 symbols") == 1
                and low.count("alpha.label in scopes.py at line 2") == 1
                and low.count("beta.label in scopes.py at line 6") == 1
                and "call sites for label" not in low
                and pronoun_refused(pend_level["flat"], target)
            )
            record(
                f"New attack: stale pending label choice ignored for pronoun after /level ({tag})",
                pend_level_ok,
                pend_level["flat"][-2200:],
            )
        pend_repo = run_cli(scopes_repo, "Simple", [
            "Where is label defined?",
            "/repo " + str(scopes_repo),
            "Where is it called?",
        ], root / "home-pending-repo-pronoun")
        RAW["r101_pending_repo_pronoun"] = pend_repo
        low = pend_repo["flat"].lower()
        pend_repo_ok = (
            pend_repo["returncode"] == 0
            and low.count("which one do you mean") == 1
            and low.count("matches 2 symbols") == 1
            and low.count("alpha.label in scopes.py at line 2") == 1
            and low.count("beta.label in scopes.py at line 6") == 1
            and "call sites for label" not in low
            and pronoun_refused(pend_repo["flat"], "Simple")
        )
        record(
            "New attack: stale pending label choice ignored for pronoun after /repo same path",
            pend_repo_ok,
            pend_repo["flat"][-2200:],
        )
        for start, target in (("Simple", "Simple"), ("MAX", "MAX"),
                              ("Simple", "MAX"), ("MAX", "Simple")):
            tag = start + "-" + target
            choice = run_cli(scopes_repo, start, [
                "Where is label defined?",
                "/level " + target,
                "the second one",
            ], root / f"home-pending-choice-{tag}")
            RAW["r101_pending_choice_after_level_" + tag] = choice
            low = choice["flat"].lower()
            choice_ok = (
                choice["returncode"] == 0
                and "beta.label is defined in scopes.py at line 6" in low
                and low.count("which one do you mean") == 1
                and "call sites for label" not in low
            )
            record(
                f"New attack: /level keeps pending choice for a normal choice reply ({tag})",
                choice_ok,
                choice["flat"][-2200:],
            )

        # ------------------------------------------------------------------
        # 5. Node measurements
        # ------------------------------------------------------------------
        rows = []
        for path in sorted((NEW_ROOT / "naroth").rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            source = path.read_text(encoding="utf-8")
            rows.append({
                "file": path.relative_to(NEW_ROOT).as_posix(),
                "nodes": sum(1 for _ in ast.walk(ast.parse(source))),
                "bytes": path.stat().st_size,
            })
        rows.sort(key=lambda item: (-item["nodes"], item["file"]))
        RAW["ast_nodes_top"] = rows[:25]
        chat_row = next(row for row in rows if row["file"] == "naroth/naroth_cli/chat.py")
        repo_row = next(row for row in rows if row["file"] == "naroth/naroth_cli/repo_answers.py")
        old_chat = sum(1 for _ in ast.walk(ast.parse(
            (OLD_ROOT / "naroth/naroth_cli/chat.py").read_text(encoding="utf-8"))))
        old_repo = sum(1 for _ in ast.walk(ast.parse(
            (OLD_ROOT / "naroth/naroth_cli/repo_answers.py").read_text(encoding="utf-8"))))
        RAW["node_counts"] = {
            "chat": chat_row, "chat_old": old_chat,
            "repo_answers": repo_row, "repo_answers_old": old_repo,
            "repo_scan": next(row for row in rows
                              if row["file"] == "naroth/naroth_cli/repo_scan.py"),
            "repo_format": next(row for row in rows
                                if row["file"] == "naroth/naroth_cli/repo_format.py"),
            "chat_limit": 16000, "chat_margin": 16000 - chat_row["nodes"],
            "repo_limit": 16000, "repo_over": repo_row["nodes"] - 16000,
            "repo_delta": repo_row["nodes"] - old_repo,
            "test_naroth_cli_bytes": (NEW_ROOT / "naroth/tests/test_naroth_cli.py").stat().st_size,
            "files_over_16000": [(row["file"], row["nodes"]) for row in rows if row["nodes"] > 16000],
        }
        if IS_OLD_RUN:
            record(
                "Node measurement skipped in old-tree comparison run",
                True, json.dumps(RAW["node_counts"]), status="LIMIT",
            )
        else:
            record(
                "Node measurement: chat.py 15,995; repo_answers.py 15,264 (from 15,144, +120); repo_scan 5,886 and repo_format 8,755 under 16,000",
                chat_row["nodes"] == 15995 and old_chat == 15995
                and repo_row["nodes"] == 15264 and old_repo == 15144
                and repo_row["nodes"] - old_repo == 120
                and repo_row["nodes"] < 16000
                and RAW["node_counts"].get("repo_scan", {}).get("nodes") == 5886
                and RAW["node_counts"].get("repo_format", {}).get("nodes") == 8755,
                json.dumps(RAW["node_counts"]),
            )
        ps_code = (
            "import json, pathlib\n"
            "import project_structure\n"
            "out = {}\n"
            "for rel in ['naroth_cli/chat.py','naroth_cli/repo_answers.py',"
            "'naroth_cli/repo_scan.py','naroth_cli/repo_format.py',"
            "'naroth_cli/symbol_graph.py','naroth_cli/talk.py',"
            "'naroth_cli/session_resume.py','naroth_cli/native_planner.py']:\n"
            "    data = pathlib.Path(rel).read_bytes()\n"
            "    row = project_structure.inventory(data, rel.rsplit('/', 1)[-1])\n"
            "    out[rel] = {'status': row.get('status'), 'message': row.get('message'),"
            " 'bytes': len(data)}\n"
            "print(json.dumps(out))\n"
        )
        ps_proc = subprocess.run(
            [sys.executable, "-B", "-c", ps_code],
            cwd=str(NEW_ROOT / "naroth"),
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True, text=True, timeout=120, check=False,
        )
        ps_out = json.loads(ps_proc.stdout) if ps_proc.returncode == 0 else {
            "error": ps_proc.stderr[-1000:]}
        RAW["project_structure_inventory"] = ps_out
        record(
            "Node measurement: project_structure accepts chat.py and the 3 repo_answ* modules; native_planner.py still rejected",
            all(ps_out.get(rel, {}).get("status") == "ok" for rel in (
                "naroth_cli/chat.py", "naroth_cli/repo_answers.py",
                "naroth_cli/repo_scan.py", "naroth_cli/repo_format.py",
                "naroth_cli/symbol_graph.py", "naroth_cli/talk.py",
                "naroth_cli/session_resume.py"))
            and ps_out.get("naroth_cli/native_planner.py", {}).get("status") == "unsupported"
            and "AST node limit exceeded"
                in str(ps_out.get("naroth_cli/native_planner.py", {}).get("message")),
            json.dumps(ps_out),
        )
    finally:
        temp.cleanup()

    RAW["heads_after"] = {
        "new": git_head(NEW_ROOT),
        "old": git_head(OLD_ROOT),
        "new_clean": git_status(NEW_ROOT) == "",
        "old_clean": git_status(OLD_ROOT) == "",
    }
    record(
        "Worktrees still at exact heads and clean after probes",
        RAW["heads_after"] == RAW["heads"],
        json.dumps(RAW["heads_after"]),
    )

    passed = sum(1 for item in CHECKS if item["status"] == "PASS")
    failed = sum(1 for item in CHECKS if item["status"] == "FAIL")
    limits = sum(1 for item in CHECKS if item["status"] == "LIMIT")
    payload = {
        "head": NEW_HEAD,
        "old_head": OLD_HEAD,
        "summary": {"total": len(CHECKS), "pass": passed, "fail": failed,
                    "limit": limits},
        "checks": CHECKS,
        "raw": RAW,
    }
    OUT_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("SUMMARY", passed, "PASS", failed, "FAIL", limits, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
