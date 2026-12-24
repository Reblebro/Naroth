#!/usr/bin/env python3
"""Independent Round 98/99 attacks on call-site answers and pronoun memory.

Runs only read-only probes against the exact head worktree
/tmp/naroth-cli-head-r98-24405f95 (1c64efd22d09567d406cbcfe2d991a13e36972be).
Writes round98_99_attacks.json. Does not modify either worktree.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
NEW_ROOT = Path("/tmp/naroth-cli-head-r98-24405f95")
OLD_ROOT = Path("/tmp/naroth-cli-old-r97-24405f95")
NEW_HEAD = "1c64efd22d09567d406cbcfe2d991a13e36972be"
OLD_HEAD = "2ceb8aefaccc010dc16660b45298a90bf93007c4"

sys.path.insert(0, str(NEW_ROOT / "naroth"))
from naroth_cli import repo_answers, symbol_graph, talk  # noqa: E402

DEFAULT_CONFIG = {
    "test": ["python3", "-m", "unittest", "-q"],
    "docker_image": "naroth-test-image-not-present:0",
}

CHECKS: list[dict] = []
RAW: dict = {}


def record(name: str, ok: bool, detail: str = "", *, status: str | None = None) -> None:
    if status is None:
        status = "PASS" if ok else "FAIL"
    CHECKS.append({"name": name, "status": status, "detail": str(detail)[:3000]})
    print(f"{status} {name}: {str(detail)[:300]}")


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
        subprocess.run(
            ["git", "-c", "safe.directory=*", "-C", str(repo), *args],
            capture_output=True, text=True, check=not (args[0] == "commit" and False),
        )
    return repo


def flat(text: str) -> str:
    for char in ("│", "╭", "╮", "╰", "╯", "─"):
        text = text.replace(char, " ")
    return " ".join(text.split())


def run_cli(repo: Path | None, level: str, prompts: list[str], home: Path,
            *, cwd: Path | None = None, extra_args: list[str] | None = None) -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(NEW_ROOT / "naroth")
    env["HOME"] = str(home)
    home.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-B", "-m", "naroth_cli"]
    if repo is not None:
        cmd += ["--repo", str(repo)]
    cmd += ["--plain", "--level", level, *(extra_args or [])]
    proc = subprocess.run(
        cmd,
        input="\n".join(prompts) + "\n/exit\n",
        cwd=str(cwd or repo or NEW_ROOT / "naroth"),
        env=env, capture_output=True, text=True, timeout=180, check=False,
    )
    text = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    return {
        "returncode": proc.returncode,
        "flat": flat(text),
        "raw": text,
    }


def old_answer(repo: Path, question: str, level: str = "Smart") -> str:
    code = (
        "import json, sys\n"
        "from naroth_cli import repo_answers\n"
        "print(json.dumps(repo_answers.answer_question(sys.argv[1], sys.argv[2], sys.argv[3])))\n"
    )
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(OLD_ROOT / "naroth")
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code, str(repo), question, level],
        env=env, capture_output=True, text=True, timeout=120, check=False,
    )
    if proc.returncode != 0:
        return "OLD_ERROR: " + proc.stderr.strip()[-500:]
    return json.loads(proc.stdout)


def line_of(text: str, marker: str) -> int:
    for index, line in enumerate(text.splitlines(), 1):
        if marker in line:
            return index
    raise AssertionError(f"marker not found: {marker!r}")


def exact_line_of(text: str, wanted: str) -> int:
    for index, line in enumerate(text.splitlines(), 1):
        if line == wanted:
            return index
    raise AssertionError(f"exact line not found: {wanted!r}")


def main() -> int:
    temp = tempfile.TemporaryDirectory(prefix="naroth-r98-attacks-")
    root = Path(temp.name)
    try:
        # ------------------------------------------------------------------
        # Round 98: call-site scanner shapes
        # ------------------------------------------------------------------
        corelib = (
            "def zephyr(value):\n"
            "    return value + 1\n"
        )
        uses = (
            "from corelib import zephyr as zz\n"
            "\n"
            "\n"
            "class Holder:\n"
            "    def invoke(self):\n"
            "        return zz(1)\n"
            "\n"
            "\n"
            "def outer():\n"
            "    def inner():\n"
            "        return zz(2)\n"
            "    return inner()\n"
            "\n"
            "\n"
            "def in_try():\n"
            "    try:\n"
            "        return zz(3)\n"
            "    except ValueError:\n"
            "        return zz(4)\n"
            "    finally:\n"
            "        pass\n"
            "\n"
            "\n"
            "def in_handler():\n"
            "    try:\n"
            "        raise ValueError\n"
            "    except Exception:\n"
            "        return zz(5)\n"
            "\n"
            "\n"
            "def via_getattr(mod):\n"
            "    return getattr(mod, \"zephyr\")(6)\n"
            "\n"
            "\n"
            "def split_getattr(mod):\n"
            "    fn = getattr(mod, \"zephyr\")\n"
            "    return fn(7)\n"
            "\n"
            "\n"
            "def ref_only():\n"
            "    return zz\n"
            "\n"
            "\n"
            "CODE_TEXT = \"from corelib import zephyr\\nzephyr(8)\"\n"
            "BUILD = \"zz(9)\"\n"
            "SPRINT = lambda: zz(10)\n"
            "\n"
            "zz(11)\n"
        )
        via_module = (
            "import corelib\n"
            "\n"
            "\n"
            "def indirect_ns():\n"
            "    return corelib.zephyr(12)\n"
        )
        call_repo = make_repo(root, "call-shapes", {
            "corelib.py": corelib,
            "uses.py": uses,
            "via_module.py": via_module,
        })
        result = symbol_graph.repo_call_sites(call_repo, "zephyr")
        RAW["call_sites_zephyr"] = result
        direct_expected = {
            ("uses.py", line_of(uses, "zz(1)"), "Holder.invoke"),
            ("uses.py", line_of(uses, "zz(2)"), "outer.inner"),
            ("uses.py", line_of(uses, "zz(3)"), "in_try"),
            ("uses.py", line_of(uses, "zz(4)"), "in_try"),
            ("uses.py", line_of(uses, "zz(5)"), "in_handler"),
            ("uses.py", line_of(uses, "zz(11)"), "<module>"),
            ("uses.py", line_of(uses, "zz(10)"), "<module>.<lambda>"),
            ("via_module.py", line_of(via_module, "corelib.zephyr(12)"), "indirect_ns"),
        }
        direct_got = {
            (item["file"], item["line"], item["caller"])
            for item in result["callers"] if item["kind"] == "direct call"
        }
        record(
            "R98 method/nested/try/alias/module/lambda/namespace direct callers",
            direct_got == direct_expected,
            f"got={sorted(direct_got)} expected={sorted(direct_expected)}",
        )
        ref_got = {
            (item["file"], item["line"], item["caller"])
            for item in result["callers"] if item["kind"] == "reference-only use"
        }
        record(
            "R98 reference-only use named",
            ref_got == {("uses.py", exact_line_of(uses, "    return zz"), "ref_only")},
            f"got={sorted(ref_got)}",
        )
        str_got = {
            (item["file"], item["line"], item["caller"])
            for item in result["callers"] if item["kind"] == "string-only use"
        }
        record(
            "R98 string-only use named for parseable embedded code",
            str_got == {("uses.py", line_of(uses, "CODE_TEXT"), "<module>")},
            f"got={sorted(str_got)}",
        )
        unresolved_got = {
            (item["file"], item["line"], item["caller"], item["kind"])
            for item in result["unresolved"]
        }
        unresolved_expected = {
            ("uses.py", line_of(uses, 'getattr(mod, "zephyr")(6)'), "via_getattr",
             "unresolved indirect use"),
            ("uses.py", line_of(uses, 'fn = getattr(mod, "zephyr")'), "split_getattr",
             "unresolved indirect use"),
        }
        record(
            "R98 getattr call and split getattr call are unresolved only",
            unresolved_got == unresolved_expected,
            f"got={sorted(unresolved_got)} expected={sorted(unresolved_expected)}",
        )
        # Answer text for all four kinds.
        answer = repo_answers.answer_question(call_repo, "who calls `zephyr`?", "Smart")
        RAW["answer_zephyr"] = answer
        low = answer.lower()
        record(
            "R98 answer names file/line/caller/kind for all callers",
            all(token in low for token in (
                "uses.py line", "in holder.invoke calls zephyr (direct call)",
                "in outer.inner calls zephyr (direct call)",
                "in in_try calls zephyr (direct call)",
                "in in_handler calls zephyr (direct call)",
                "in <module> calls zephyr (direct call)",
                "reference-only use", "string-only use", "unresolved indirect use",
                "in indirect_ns calls zephyr (direct call)",
            )),
            answer,
        )
        record(
            "R98 unresolved getattr is not counted as a confirmed caller",
            "in via_getattr calls zephyr" not in low
            and "in split_getattr calls zephyr" not in low
            and "via_getattr cannot be resolved (unresolved indirect use)" in low
            and "split_getattr cannot be resolved (unresolved indirect use)" in low,
            answer,
        )
        # CLI chat route for a call-site question.
        cli_call = run_cli(call_repo, "Simple", ["Who calls `zephyr`?"], root / "home-call")
        RAW["cli_call"] = cli_call["flat"]
        cli_low = cli_call["flat"].lower()
        record(
            "R98 CLI chat answers call sites with caller kinds",
            cli_call["returncode"] == 0
            and "call sites for zephyr:" in cli_low
            and "uses.py line" in cli_low
            and "in holder.invoke calls zephyr (direct call)" in cli_low
            and "unresolved indirect use" in cli_low,
            cli_call["flat"][:2000],
        )

        # Zero callers.
        zero_repo = make_repo(root, "zero-callers", {
            "solo.py": "def lonesome():\n    return 1\n",
        })
        zero = repo_answers.answer_question(zero_repo, "who calls `lonesome`?", "Smart")
        RAW["answer_zero"] = zero
        record(
            "R98 zero callers is answered as zero, not refused",
            "zero callers" in zero.lower()
            and "won't guess" not in zero.lower()
            and "don't know" not in zero.lower()
            and "call sites for" not in zero.lower(),
            zero,
        )
        zero2 = repo_answers.answer_question(zero_repo, "which file calls `lonesome`?", "Simple")
        record(
            "R98 zero callers for which-file phrasing",
            "zero callers" in zero2.lower() and "call sites for" not in zero2.lower(),
            zero2,
        )

        # Same name in two files: ambiguous ask, then file scope, then qualifier.
        dup_repo = make_repo(root, "dup-names", {
            "mod_a.py": "def pulse(x):\n    return x + 1\n",
            "use_a.py": "from mod_a import pulse\n\n\ndef launch_a():\n    return pulse(1)\n",
            "mod_b.py": "def pulse(x):\n    return x + 2\n",
            "use_b.py": "from mod_b import pulse\n\n\ndef launch_b():\n    return pulse(2)\n",
        })
        dup = symbol_graph.repo_call_sites(dup_repo, "pulse")
        RAW["dup_call_sites"] = dup
        record(
            "R98 same-name definitions in two files are ambiguous and guess nothing",
            dup["ambiguous"] is True and len(dup["definitions"]) == 2 and dup["callers"] == [],
            f"ambiguous={dup['ambiguous']} defs={len(dup['definitions'])} callers={len(dup['callers'])}",
        )
        dup_answer = repo_answers.answer_question(dup_repo, "who calls `pulse`?", "Smart")
        RAW["dup_answer"] = dup_answer
        record(
            "R98 ambiguous call-site answer names both definitions and asks to name file/class",
            "pulse matches 2 function definitions" in dup_answer
            and "mod_a.py" in dup_answer and "mod_b.py" in dup_answer
            and "name the file or class" in dup_answer
            and "launch_a calls pulse" not in dup_answer
            and "launch_b calls pulse" not in dup_answer
            and "call sites for pulse" not in dup_answer,
            dup_answer,
        )
        for scope_file, expect_caller, other_file, other_caller in (
            ("mod_a.py", "launch_a", "use_b.py", "launch_b"),
            ("mod_b.py", "launch_b", "use_a.py", "launch_a"),
        ):
            scoped = symbol_graph.repo_call_sites(dup_repo, "pulse", scope_files=[scope_file])
            scoped_answer = repo_answers.answer_question(
                dup_repo, f"who calls `pulse` in `{scope_file}`?", "Smart"
            )
            RAW[f"scoped_{scope_file}"] = scoped_answer
            record(
                f"R98 file scope picks {scope_file} definition and {expect_caller} only",
                scoped["ambiguous"] is False
                and [(c["file"], c["caller"]) for c in scoped["callers"]]
                    == [(f"use_{expect_caller[-1]}.py", expect_caller)]
                and f"{expect_caller} calls pulse (direct call)" in scoped_answer
                and f"{other_caller} calls pulse" not in scoped_answer
                and other_file not in scoped_answer,
                scoped_answer,
            )
        qual_answer = repo_answers.answer_question(dup_repo, "who calls `mod_a.pulse`?", "Smart")
        RAW["qual_answer"] = qual_answer
        record(
            "R98 dotted module qualifier picks one same-name definition",
            "launch_a calls pulse (direct call)" in qual_answer
            and "launch_b" not in qual_answer
            and "mod_b.py" not in qual_answer,
            qual_answer,
        )

        # Doctest-only string use.
        doctest_repo = make_repo(root, "doctest-only", {
            "docs.py": (
                "def eclipse(x):\n"
                "    \"\"\"Eclipse helper.\n"
                "\n"
                "    >>> eclipse(3)\n"
                "    4\n"
                "    \"\"\"\n"
                "    return x + 1\n"
            ),
        })
        eclipse_sites = symbol_graph.repo_call_sites(doctest_repo, "eclipse")
        eclipse_answer = repo_answers.answer_question(doctest_repo, "who calls `eclipse`?", "Smart")
        RAW["eclipse_sites"] = eclipse_sites
        RAW["eclipse_answer"] = eclipse_answer
        eclipse_low = eclipse_answer.lower()
        if eclipse_sites["callers"] == [] and "zero callers" in eclipse_low:
            record(
                "R98 doctest-only string use is reported as string-only (not zero callers)",
                False,
                "zero callers answer; doctest string not named as string-only use: "
                + eclipse_answer,
                status="LIMIT",
            )
        else:
            record(
                "R98 doctest-only string use is reported as string-only (not zero callers)",
                "string-only use" in eclipse_low,
                eclipse_answer,
            )

        # Call-site phrasing forms.
        for phrase, expect_route in (
            ("who calls zephyr", True),
            ("which file calls zephyr", True),
            ("where is zephyr called", True),
            ("callers of zephyr?", True),
            ("calls to zephyr?", True),
            ("list callers of zephyr", True),
            ("callers of zephyr", None),
            ("calls to zephyr", None),
        ):
            routed = repo_answers.is_repo_question(phrase, repo=call_repo)
            classified = talk.classify_intent(phrase, repo=call_repo)
            ans = repo_answers.answer_question(call_repo, phrase, "Smart")
            RAW[f"phrase_{phrase}"] = ans
            answered_calls = "call sites for zephyr" in ans.lower()
            if expect_route is None:
                chat_routed = bool(routed) and classified == "repo_question"
                record(
                    f"R98 bare phrase route ({phrase!r})",
                    chat_routed and answered_calls,
                    f"is_repo_question={routed} classify_intent={classified} "
                    f"answer_question_has_calls={answered_calls} answer={ans[:300]}",
                    status=None if chat_routed else "LIMIT",
                )
            else:
                record(
                    f"R98 call-site phrase routed ({phrase!r})",
                    bool(routed) and classified == "repo_question" and answered_calls,
                    f"is_repo_question={routed} classify_intent={classified} answer={ans[:300]}",
                )

        # Non-call-site old path must stay equal to 2ceb8aef.
        old_repo = make_repo(root, "old-path", {
            "names.py": (
                "def load():\n"
                "    return \"alice\"\n"
                "\n"
                "\n"
                "def reload_data():\n"
                "    return [1, 2]\n"
            ),
            "use_names.py": (
                "from names import load\n"
                "\n"
                "\n"
                "def show():\n"
                "    return load()\n"
            ),
            "scopes.py": (
                "class Alpha:\n"
                "    def label(self):\n"
                "        return \"alpha\"\n"
                "\n"
                "\n"
                "class Beta:\n"
                "    def label(self):\n"
                "        return \"beta\"\n"
            ),
        })
        non_call_questions = [
            "What does load return in names.py?",
            "Where is load defined?",
            "What does load take as arguments?",
            "Which file defines class Alpha?",
            "How many functions are in names.py?",
            "How many lines are in names.py?",
        ]
        comparisons = {}
        same = True
        for question in non_call_questions:
            new_a = repo_answers.answer_question(old_repo, question, "Smart")
            old_a = old_answer(old_repo, question, "Smart")
            comparisons[question] = {"new": new_a, "old": old_a}
            if new_a != old_a:
                same = False
        RAW["old_path_compare"] = comparisons
        record(
            "R98 non-call-site answers byte-identical to 2ceb8aef",
            same,
            json.dumps(comparisons),
        )
        old_call = old_answer(old_repo, "who calls `load`?", "Smart")
        new_call = repo_answers.answer_question(old_repo, "who calls `load`?", "Smart")
        RAW["old_call"] = old_call
        RAW["new_call"] = new_call
        record(
            "R98 call-site question is new behavior (old head does not answer call sites)",
            "call sites for load" in new_call.lower()
            and "call sites for load" not in old_call.lower(),
            f"old={old_call[:200]} new={new_call[:200]}",
        )

        # ------------------------------------------------------------------
        # Round 99: pronoun memory attacks (API + real CLI chat)
        # ------------------------------------------------------------------
        repo_p = make_repo(root, "pronoun-p", {
            "calc.py": (
                "def ember(x):\n"
                "    return x + 2\n"
                "\n"
                "\n"
                "def frost(y):\n"
                "    return y * 2\n"
                "\n"
                "\n"
                "def quiet():\n"
                "    return 0\n"
            ),
            "helpers.py": (
                "from calc import ember, frost\n"
                "\n"
                "\n"
                "def first_user():\n"
                "    return ember(1)\n"
                "\n"
                "\n"
                "def second_user():\n"
                "    return frost(2)\n"
            ),
            "widgets.py": (
                "class Beacon:\n"
                "    def glow(self):\n"
                "        return ember(3)\n"
                "\n"
                "\n"
                "class Lantern:\n"
                "    pass\n"
            ),
        })
        refusal_simple = "I don't know that from the repo or a real run, and I won't guess."
        refusal_max = "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS."

        # C1: function A answer, then class B answer, then pronoun.
        c1 = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "Which file defines class Beacon?",
            "Where is it called?",
        ], root / "home-c1")
        RAW["c1_class_between"] = c1["flat"]
        c1_low = c1["flat"].lower()
        record(
            "R99 function A -> class B -> pronoun does not name A caller",
            c1["returncode"] == 0
            and "ember in calc.py at line 1 returns x + 2" in c1_low
            and "beacon is defined in widgets.py at line 1" in c1_low
            and refusal_simple in c1["flat"]
            and "call sites for ember" not in c1_low
            and "first_user" not in c1_low
            and "calls ember" not in c1_low,
            c1["flat"][:2500],
        )
        # Direct API with the same two-turn context.
        ctx_class = {
            "turns": [
                {
                    "kind": "chat",
                    "text": "What does ember return in calc.py?",
                    "reply": "Repo check: ember in calc.py at line 1 returns x + 2.",
                    "resolved_question": "What does ember return in calc.py?",
                },
                {
                    "kind": "chat",
                    "text": "Which file defines class Beacon?",
                    "reply": "Repo check: Beacon is defined in widgets.py at line 1: class Beacon:.",
                    "resolved_question": "Which file defines class Beacon?",
                },
            ],
            "pending_choice": None,
        }
        api_class_repo_q = repo_answers.is_repo_question(
            "Where is it called?", repo=repo_p, context=ctx_class
        )
        api_class_answer = repo_answers.answer_question(
            repo_p, "Where is it called?", "Smart", context=ctx_class
        )
        RAW["api_class_between"] = {
            "is_repo_question": api_class_repo_q,
            "answer": api_class_answer,
        }
        record(
            "R99 API class turn keeps honest refusal and no caller of A",
            api_class_repo_q is False
            and "which function do you mean?" in api_class_answer.lower()
            and "call sites for" not in api_class_answer.lower()
            and "first_user" not in api_class_answer.lower(),
            f"is_repo_question={api_class_repo_q} answer={api_class_answer}",
        )

        # Class constructor-arguments answer: names __init__, pronoun behavior.
        ctor_repo = make_repo(root, "ctor-class", {
            "widgets.py": (
                "class Beacon:\n"
                "    def __init__(self, color):\n"
                "        self.color = color\n"
                "\n"
                "\n"
                "def build():\n"
                "    return Beacon(\"red\")\n"
            ),
        })
        ctor_ctx = {
            "turns": [{
                "kind": "chat",
                "text": "What does class Beacon take as arguments?",
                "reply": (
                    "I checked the repo: Beacon.__init__ in widgets.py at line 2 "
                    "takes 1 argument (1 argument). Signature: def __init__(self, color):"
                ),
                "resolved_question": "What does Beacon.__init__ take as arguments?",
            }],
            "pending_choice": None,
        }
        ctor_repo_q = repo_answers.is_repo_question(
            "Where is it called?", repo=ctor_repo, context=ctor_ctx
        )
        ctor_answer = repo_answers.answer_question(
            ctor_repo, "Where is it called?", "Smart", context=ctor_ctx
        )
        RAW["ctor_class_pronoun"] = {
            "is_repo_question": ctor_repo_q,
            "answer": ctor_answer,
        }
        ctor_answered_calls = (
            ctor_answer.lower().startswith("i checked the repo: ")
            and "__init__" in ctor_answer.lower()
        )
        record(
            "R99 class topic that named __init__ keeps refusal instead of answering __init__",
            not ctor_answered_calls
            or "which function do you mean?" in ctor_answer.lower(),
            f"is_repo_question={ctor_repo_q} answer={ctor_answer}",
            status="LIMIT" if ctor_answered_calls else "PASS",
        )

        # C2: two function answers, then pronoun uses the newer function.
        c2 = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "What does frost return in calc.py?",
            "Where is it called?",
        ], root / "home-c2")
        RAW["c2_two_answers"] = c2["flat"]
        c2_low = c2["flat"].lower()
        record(
            "R99 two answers then pronoun uses the newer function (frost not ember)",
            c2["returncode"] == 0
            and "call sites for frost:" in c2_low
            and "second_user calls frost (direct call)" in c2_low
            and "call sites for ember" not in c2_low
            and "first_user calls ember" not in c2_low,
            c2["flat"][:2500],
        )
        c2b = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "What does frost return in calc.py?",
            "What are their callers?",
        ], root / "home-c2b")
        RAW["c2_their_callers"] = c2b["flat"]
        c2b_low = c2b["flat"].lower()
        record(
            "R99 its/their callers resolves the newer function (their callers)",
            c2b["returncode"] == 0
            and "call sites for frost:" in c2b_low
            and "second_user calls frost (direct call)" in c2b_low,
            c2b["flat"][:2500],
        )
        # Retarget back after a pronoun answer.
        c2c = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "What does frost return in calc.py?",
            "Where is it called?",
            "What does ember return in calc.py?",
            "Where is it called?",
        ], root / "home-c2c")
        RAW["c2_retarget_back"] = c2c["flat"]
        c2c_low = c2c["flat"].lower()
        record(
            "R99 pronoun after a pronoun answer and a newer function retargets back",
            c2c["returncode"] == 0
            and c2c_low.count("call sites for frost:") == 1
            and c2c_low.count("call sites for ember:") == 1
            and c2c_low.count("second_user calls frost (direct call)") == 1
            and c2c_low.count("first_user calls ember (direct call)") == 1,
            c2c["flat"][:3000],
        )

        # C3: same-name pair asks which one.
        same_repo = make_repo(root, "same-name-pronoun", {
            "alpha_mod.py": "def pulse():\n    return 1\n",
            "beta_mod.py": "def pulse():\n    return 2\n",
            "use_alpha.py": (
                "from alpha_mod import pulse\n"
                "\n"
                "\n"
                "def call_a():\n"
                "    return pulse()\n"
            ),
            "use_beta.py": (
                "from beta_mod import pulse\n"
                "\n"
                "\n"
                "def call_b():\n"
                "    return pulse()\n"
            ),
        })
        c3 = run_cli(same_repo, "Simple", [
            "Where is pulse defined?",
            "Where is it called?",
        ], root / "home-c3")
        RAW["c3_same_name_cli"] = c3["flat"]
        c3_low = c3["flat"].lower()
        record(
            "R99 same-name pair asks which one and names no caller",
            c3["returncode"] == 0
            and c3_low.count("which one do you mean") >= 2
            and "alpha_mod.py" in c3_low and "beta_mod.py" in c3_low
            and "call sites for pulse" not in c3_low
            and "call_a calls pulse" not in c3_low
            and "call_b calls pulse" not in c3_low,
            c3["flat"][:2500],
        )
        ctx_two_same = {
            "turns": [
                {
                    "kind": "chat",
                    "text": "What does pulse return in alpha_mod.py?",
                    "reply": "I checked the repo: pulse in alpha_mod.py at line 1 returns 1.",
                    "resolved_question": "What does pulse return in alpha_mod.py?",
                },
                {
                    "kind": "chat",
                    "text": "What does pulse return in beta_mod.py?",
                    "reply": "I checked the repo: pulse in beta_mod.py at line 1 returns 2.",
                    "resolved_question": "What does pulse return in beta_mod.py?",
                },
            ],
            "pending_choice": None,
        }
        two_same_q = repo_answers.is_repo_question(
            "Where is it called?", repo=same_repo, context=ctx_two_same
        )
        two_same_a = repo_answers.answer_question(
            same_repo, "Where is it called?", "Smart", context=ctx_two_same
        )
        RAW["two_same_answers_pronoun"] = {
            "is_repo_question": two_same_q,
            "answer": two_same_a,
        }
        record(
            "R99 two same-name answers in different files ask which one",
            two_same_q is True
            and "which one do you mean" in two_same_a.lower()
            and "alpha_mod.py" in two_same_a and "beta_mod.py" in two_same_a
            and "call sites for" not in two_same_a.lower()
            and "call_a" not in two_same_a and "call_b" not in two_same_a,
            f"is_repo_question={two_same_q} answer={two_same_a}",
        )

        # C4: level change clears memory.
        c4 = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "Where is it called?",
            "/level MAX",
            "Where is it called?",
        ], root / "home-c4")
        RAW["c4_level_change"] = c4["flat"]
        c4_low = c4["flat"].lower()
        record(
            "R99 /level Simple -> MAX clears pronoun memory",
            c4["returncode"] == 0
            and c4_low.count("call sites for ember") == 1
            and refusal_max in c4["flat"]
            and "first_user calls ember" in c4_low,
            c4["flat"][:3000],
        )
        c4b = run_cli(repo_p, "MAX", [
            "What does ember return in calc.py?",
            "Where is it called?",
            "/level Simple",
            "Where is it called?",
        ], root / "home-c4b")
        RAW["c4_level_change_back"] = c4b["flat"]
        c4b_low = c4b["flat"].lower()
        record(
            "R99 /level MAX -> Simple clears pronoun memory",
            c4b["returncode"] == 0
            and c4b_low.count("call sites for ember") == 1
            and refusal_simple in c4b["flat"],
            c4b["flat"][:3000],
        )

        # Same-name pair across level change: older turn must not leak into choice list.
        two_repo = make_repo(root, "two-files", {
            "one.py": "def ember():\n    return 1\n",
            "two.py": "def ember():\n    return 2\n",
            "call_one.py": "from one import ember\n\n\ndef call_one():\n    return ember()\n",
            "call_two.py": "from two import ember\n\n\ndef call_two():\n    return ember()\n",
        })
        c4c = run_cli(two_repo, "Simple", [
            "What does ember return in one.py?",
            "/level MAX",
            "What does ember return in two.py?",
            "Where is it called?",
        ], root / "home-c4c")
        RAW["c4_same_name_cross_level"] = c4c["flat"]
        c4c_low = c4c["flat"].lower()
        level_clean = (
            c4c["returncode"] == 0
            and "call sites for ember:" in c4c_low
            and "call_two.py line 5 in call_two calls ember (direct call)" in c4c_low
            and "one.py" not in c4c_low
        )
        record(
            "R99 older same-name turn before /level does not leak into pronoun choice",
            level_clean,
            c4c["flat"][:3000],
        )

        # C5: repo change clears memory.
        repo_p2 = make_repo(root, "pronoun-p2", {
            "calc.py": "def ember(x):\n    return x + 9\n",
            "other.py": (
                "from calc import ember\n"
                "\n"
                "\n"
                "def other_user():\n"
                "    return ember(5)\n"
            ),
        })
        c5 = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "Where is it called?",
            "/repo " + str(repo_p2),
            "Where is it called?",
        ], root / "home-c5")
        RAW["c5_repo_change"] = c5["flat"]
        c5_low = c5["flat"].lower()
        record(
            "R99 /repo change clears pronoun memory",
            c5["returncode"] == 0
            and c5_low.count("call sites for ember") == 1
            and "first_user calls ember" in c5_low
            and "other_user" not in c5_low
            and refusal_simple in c5["flat"],
            c5["flat"][:3000],
        )
        # Same-name older turn across /repo: P2 has two ember definitions.
        repo_p3 = make_repo(root, "pronoun-p3", {
            "calc.py": "def ember():\n    return 8\n",
            "other.py": "def ember():\n    return 9\n",
            "call_other.py": (
                "from other import ember\n"
                "\n"
                "\n"
                "def call_other():\n"
                "    return ember()\n"
            ),
        })
        c5b = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "/repo " + str(repo_p3),
            "What does ember return in other.py?",
            "Where is it called?",
        ], root / "home-c5b")
        RAW["c5_same_name_cross_repo"] = c5b["flat"]
        c5b_low = c5b["flat"].lower()
        repo_clean = (
            c5b["returncode"] == 0
            and "call sites for ember:" in c5b_low
            and "call_other.py line 5 in call_other calls ember (direct call)" in c5b_low
            and "which one do you mean" not in c5b_low
        )
        record(
            "R99 older same-name turn before /repo does not leak into pronoun choice",
            repo_clean,
            c5b["flat"][:3000],
        )

        # C6: greeting and /new clear memory.
        c6 = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "Where is it called?",
            "hello",
            "Where is it called?",
        ], root / "home-c6")
        RAW["c6_greeting"] = c6["flat"]
        c6_low = c6["flat"].lower()
        record(
            "R99 greeting clears pronoun memory",
            c6["returncode"] == 0
            and c6_low.count("call sites for ember") == 1
            and refusal_simple in c6["flat"],
            c6["flat"][:2500],
        )
        c6b = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
            "Where is it called?",
            "/new",
            "Where is it called?",
        ], root / "home-c6b")
        RAW["c6_new"] = c6b["flat"]
        c6b_low = c6b["flat"].lower()
        record(
            "R99 /new clears pronoun memory",
            c6b["returncode"] == 0
            and c6b_low.count("call sites for ember") == 1
            and refusal_simple in c6b["flat"],
            c6b["flat"][:2500],
        )

        # C7: /resume clears memory.
        resume_home = root / "home-resume"
        run1 = run_cli(repo_p, "Simple", [
            "What does ember return in calc.py?",
        ], resume_home)
        RAW["resume_first_run"] = run1["flat"]
        c7 = run_cli(repo_p, "Simple", [
            "What does frost return in calc.py?",
            "/resume",
            "Where is it called?",
        ], resume_home)
        RAW["c7_resume"] = c7["flat"]
        c7_low = c7["flat"].lower()
        resume_happened = "resumed" in c7_low
        resume_clean = (
            c7["returncode"] == 0
            and resume_happened
            and "call sites for ember" not in c7_low
            and "call sites for frost" not in c7_low
            and "first_user" not in c7_low
            and "second_user" not in c7_low
            and refusal_simple in c7["flat"]
        )
        record(
            "R99 /resume clears pronoun memory from restored history",
            resume_clean,
            f"resume_happened={resume_happened} " + c7["flat"][:2500],
        )

        # Extra: file topic whose reply text looks like a symbol statement.
        file_topic_repo = make_repo(root, "file-topic-memory", {
            "calc.py": "def ember(x):\n    return x + 2\n",
            "helpers.py": (
                "from calc import ember\n"
                "\n"
                "\n"
                "def first_user():\n"
                "    return ember(1)\n"
            ),
            "notes.txt": "ember returns 2\n",
            "README.md": "# Project Guide\n\n## ember returns a value\n",
        })
        ft1 = run_cli(file_topic_repo, "Simple", [
            "What is in notes.txt?",
            "Where is it called?",
        ], root / "home-ft1")
        RAW["file_topic_txt"] = ft1["flat"]
        ft1_low = ft1["flat"].lower()
        txt_leak = "call sites for ember" in ft1_low or "first_user" in ft1_low
        record(
            "R99 text-file answer does not create a function topic for the pronoun",
            not txt_leak and refusal_simple in ft1["flat"],
            ft1["flat"][:2500],
            status="LIMIT" if txt_leak else "PASS",
        )
        ft2 = run_cli(file_topic_repo, "Simple", [
            "Which headings are in README.md?",
            "Where is it called?",
        ], root / "home-ft2")
        RAW["file_topic_readme"] = ft2["flat"]
        ft2_low = ft2["flat"].lower()
        md_leak = "call sites for ember" in ft2_low or "first_user" in ft2_low
        record(
            "R99 README heading answer does not create a function topic for the pronoun",
            not md_leak and refusal_simple in ft2["flat"],
            ft2["flat"][:2500],
            status="LIMIT" if md_leak else "PASS",
        )

        # Extra: no topic and module/file topic honest refusal via API.
        empty_ctx_ans = repo_answers.answer_question(
            repo_p, "Where is it called?", "Smart", context={"turns": [], "pending_choice": None}
        )
        record(
            "R99 no topic pronoun asks which function and names no caller",
            "which function do you mean?" in empty_ctx_ans.lower()
            and "call sites for" not in empty_ctx_ans.lower(),
            empty_ctx_ans,
        )

        # ------------------------------------------------------------------
        # Node ceiling measurements
        # ------------------------------------------------------------------
        import ast as _ast
        rows = []
        for path in sorted((NEW_ROOT / "naroth").rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            source = path.read_text(encoding="utf-8")
            nodes = sum(1 for _ in _ast.walk(_ast.parse(source)))
            rows.append({
                "file": path.relative_to(NEW_ROOT).as_posix(),
                "nodes": nodes,
                "bytes": path.stat().st_size,
            })
        rows.sort(key=lambda item: (-item["nodes"], item["file"]))
        RAW["ast_nodes_top"] = rows[:25]
        chat_row = next(row for row in rows if row["file"] == "naroth/naroth_cli/chat.py")
        RAW["chat_ast_nodes"] = chat_row
        record(
            "Node ceiling: chat.py measured 15,988 of 16,000 AST nodes",
            chat_row["nodes"] == 15988,
            json.dumps(chat_row),
        )
        # project_structure probe on chat.py and the new/edited product files.
        ps_code = (
            "import json, pathlib\n"
            "import project_structure\n"
            "out = {}\n"
            "for rel in ['naroth_cli/chat.py','naroth_cli/repo_answers.py',"
            "'naroth_cli/symbol_graph.py','naroth_cli/talk.py',"
            "'naroth_cli/session_resume.py']:\n"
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
        if ps_proc.returncode == 0:
            ps_out = json.loads(ps_proc.stdout)
        else:
            ps_out = {"error": ps_proc.stderr[-1000:]}
        RAW["project_structure_inventory"] = ps_out
        record(
            "Node ceiling: project_structure accepts chat.py and rejects repo_answers.py",
            ps_out.get("naroth_cli/chat.py", {}).get("status") == "ok"
            and ps_out.get("naroth_cli/repo_answers.py", {}).get("status") == "unsupported"
            and "AST node limit exceeded"
                in str(ps_out.get("naroth_cli/repo_answers.py", {}).get("message")),
            json.dumps(ps_out),
        )
        over = [row for row in rows if row["nodes"] > 16000]
        RAW["files_over_16000"] = over
        record(
            "Node ceiling: list every file over 16,000 AST nodes",
            True,
            json.dumps([(row["file"], row["nodes"]) for row in over]),
        )
        old_repo = OLD_ROOT / "naroth/naroth_cli/repo_answers.py"
        old_nodes = sum(1 for _ in _ast.walk(_ast.parse(
            old_repo.read_text(encoding="utf-8"))))
        RAW["old_repo_answers_ast_nodes"] = old_nodes
        new_repo_nodes = next(
            row["nodes"] for row in rows
            if row["file"] == "naroth/naroth_cli/repo_answers.py"
        )
        record(
            "Node ceiling: repo_answers.py is over 16,000 AST nodes (new vs old)",
            False,
            f"new={new_repo_nodes} old={old_nodes} limit=16000; "
            "project_structure rejects this file as unsupported",
            status="LIMIT",
        )
        test_bytes = (NEW_ROOT / "naroth/tests/test_naroth_cli.py").stat().st_size
        RAW["test_naroth_cli_bytes"] = test_bytes
        record(
            "Size ceiling: test_naroth_cli.py is 20 bytes below the 1 MiB test-file limit",
            test_bytes == 1048556 and 1024 * 1024 - test_bytes == 20,
            f"bytes={test_bytes} limit={1024 * 1024} margin={1024 * 1024 - test_bytes}",
            status="LIMIT",
        )

    finally:
        temp.cleanup()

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
    (HERE / "round98_99_attacks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("SUMMARY", passed, "PASS", failed, "FAIL", limits, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
