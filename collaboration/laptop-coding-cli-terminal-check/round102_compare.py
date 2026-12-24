#!/usr/bin/env python3
"""Behavior parity checks for Round 102 (72f54eb6 vs a33dec3).

Compares answer_question replies and CLI transcripts across old and new code
on the same fixtures and on the same real repo tree, then probes real repo
questions on the head tree. Writes round102_compare.json. Read-only.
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
NEW_ROOT = Path("/tmp/naroth-cli-head-r102-24405f95")
OLD_ROOT = Path("/tmp/naroth-cli-old-r102-24405f95")
NEW_HEAD = "72f54eb6a19657f41bd6862046f455714171566c"
OLD_HEAD = "a33dec3927a8c30896c397029fea4cc7c12b9838"

DEFAULT_CONFIG = {
    "test": ["python3", "-m", "unittest", "-q"],
    "docker_image": "naroth-test-image-not-present:0",
}
CHECKS: list[dict] = []
RAW: dict = {}

PROBE_CODE = (
    "import json, sys\n"
    "from naroth_cli import repo_answers\n"
    "cases = json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
    "out = []\n"
    "for case in cases:\n"
    "    out.append(repo_answers.answer_question("
    "case['repo'], case['prompt'], case['level']))\n"
    "print(json.dumps(out))\n"
)


def record(name: str, ok: bool, detail: str = "", *, status: str | None = None) -> None:
    if status is None:
        status = "PASS" if ok else "FAIL"
    CHECKS.append({"name": name, "status": status, "detail": str(detail)[:4000]})
    print(f"{status} {name}: {str(detail)[:400]}", flush=True)


def write_evidence() -> None:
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
    (HERE / "round102_compare.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def flat(text: str) -> str:
    for char in ("│", "╭", "╮", "╰", "╯", "─"):
        text = text.replace(char, " ")
    return " ".join(text.split())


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


def run_api(root: Path, cases: list[dict], cases_file: Path, home: Path) -> list[str]:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(root / "naroth"),
        "HOME": str(home),
    }
    home.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE, str(cases_file)],
        cwd=str(root / "naroth"), env=env,
        capture_output=True, text=True, timeout=300, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"API probe failed for {root}: {proc.stderr[-1500:]}")
    return json.loads(proc.stdout)


def run_cli(root: Path, repo: Path | None, level: str, prompts: list[str],
            home: Path) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(root / "naroth"),
        "HOME": str(home),
    }
    home.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-B", "-m", "naroth_cli"]
    if repo is not None:
        cmd += ["--repo", str(repo)]
    cmd += ["--plain", "--level", level]
    proc = subprocess.run(
        cmd,
        input="\n".join(prompts) + "\n/exit\n",
        cwd=str(repo or root / "naroth"),
        env=env, capture_output=True, text=True, timeout=240, check=False,
    )
    text = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    return {"returncode": proc.returncode, "flat": flat(text), "raw": text,
            "prompts": prompts}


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
    record("Worktrees at exact heads and clean",
           RAW["heads"] == {"new": NEW_HEAD, "old": OLD_HEAD,
                            "new_clean": True, "old_clean": True},
           json.dumps(RAW["heads"]))

    with tempfile.TemporaryDirectory(prefix="naroth-r102-compare-") as temp_name:
        root = Path(temp_name)

        level_repo = make_repo(root, "two-files", {
            "one.py": "def ember():\n    return 1\n",
            "two.py": "def ember():\n    return 2\n",
            "call_one.py": "from one import ember\n\n\ndef call_one():\n    return ember()\n",
            "call_two.py": "from two import ember\n\n\ndef call_two():\n    return ember()\n",
        })
        pronoun_p3 = make_repo(root, "pronoun-p3", {
            "calc.py": "def ember():\n    return 8\n",
            "other.py": "def ember():\n    return 9\n",
            "call_other.py": (
                "from other import ember\n\n\ndef call_other():\n    return ember()\n"
            ),
        })
        scopes_repo = make_repo(root, "scopes", {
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
        mixed_repo = make_repo(root, "mixed", {
            "calc.py": (
                "\"\"\"Small math helpers.\"\"\"\n"
                "def ember(x):\n"
                "    return x + 2\n\n\n"
                "def frost(y):\n"
                "    return y * 2\n"
            ),
            "helpers.py": (
                "from calc import ember, frost\n\n\n"
                "def first_user():\n"
                "    return ember(1)\n\n\n"
                "def second_user():\n"
                "    return frost(2)\n"
            ),
            "notes.txt": "ember returns 2\n",
            "README.md": "# Project Guide\n\n## ember returns a value\n",
            "data.json": "{\"name\": \"demo\", \"items\": [1, 2]}\n",
            "docs.py": (
                "def eclipse(x):\n"
                "    \"\"\"Eclipse helper.\n\n"
                "    >>> eclipse(3)\n"
                "    4\n"
                "    \"\"\"\n"
                "    return x + 1\n"
            ),
            "names.py": (
                "def zephyr():\n    return 1\n\n\n"
                "def use_zephyr():\n    return zephyr()\n"
            ),
        })

        cases: list[dict] = []
        for level in ("Simple", "Smart", "Super", "Ultra", "MAX"):
            cases.append({"repo": str(level_repo), "prompt": "What does ember return in one.py?", "level": level})
            cases.append({"repo": str(level_repo), "prompt": "Where is ember defined in one.py?", "level": level})
            cases.append({"repo": str(scopes_repo), "prompt": "Where is label defined?", "level": level})
            cases.append({"repo": str(mixed_repo), "prompt": "Who calls `ember`?", "level": level})
        extras = [
            (level_repo, "What does ember do in two.py?"),
            (level_repo, "What does ember return in two.py?"),
            (level_repo, "what does ember take as arguments in one.py?"),
            (level_repo, "how many functions are in the repo?"),
            (level_repo, "how many python files are in the repo?"),
            (level_repo, "how many lines are in one.py?"),
            (level_repo, "list the files in the repo"),
            (level_repo, "what files are in the repo?"),
            (level_repo, "What is the test command?"),
            (level_repo, "what is in missing.txt?"),
            (level_repo, "What does unknown return in one.py?"),
            (level_repo, "where is unknown defined?"),
            (level_repo, "who calls `unknown`?"),
            (level_repo, "What does the project do?"),
            (mixed_repo, "What is in notes.txt?"),
            (mixed_repo, "Which headings are in README.md?"),
            (mixed_repo, "What is in data.json?"),
            (mixed_repo, "What does docs.py contain?"),
            (mixed_repo, "How many lines are in calc.py?"),
            (mixed_repo, "how many functions are in calc.py?"),
            (mixed_repo, "callers of zephyr"),
            (mixed_repo, "calls to zephyr"),
            (mixed_repo, "callers of zephyr?"),
            (mixed_repo, "who calls `zephyr`?"),
            (mixed_repo, "where is ember called?"),
            (mixed_repo, "Where is it called?"),
            (mixed_repo, "What does use_zephyr return in names.py?"),
            (mixed_repo, "What does ember return in calc.py?"),
            (mixed_repo, "What does frost return in calc.py?"),
            (mixed_repo, "What does ember take as arguments in calc.py?"),
            (mixed_repo, "what is the directory structure?"),
            (mixed_repo, "what files are in the repo?"),
            (mixed_repo, "how many classes are in the repo?"),
            (mixed_repo, "how many tests are in the repo?"),
            (mixed_repo, "Which functions are in helpers.py?"),
        ]
        for repo, prompt in extras:
            for level in ("Simple", "MAX"):
                cases.append({"repo": str(repo), "prompt": prompt, "level": level})

        cases_file = root / "cases.json"
        cases_file.write_text(json.dumps(cases), encoding="utf-8")
        old_answers = run_api(OLD_ROOT, cases, cases_file, root / "home-api-old")
        new_answers = run_api(NEW_ROOT, cases, cases_file, root / "home-api-new")
        diffs = [
            {"index": i, "case": cases[i],
             "old": old_answers[i], "new": new_answers[i]}
            for i in range(len(cases)) if old_answers[i] != new_answers[i]
        ]
        RAW["fixture_api"] = {
            "cases": len(cases),
            "old_answers": old_answers,
            "new_answers": new_answers,
            "diffs": diffs,
            "sample_answers": {
                "return_simple": cases[0],
                "return_simple_answer": new_answers[0],
                "define_simple_answer": new_answers[1],
                "ambiguity_simple": cases[2],
                "ambiguity_simple_answer": new_answers[2],
                "callers_simple_answer": new_answers[3],
            },
        }
        record("Old and new answer_question match exactly on all fixture questions across all 5 levels",
               not diffs,
               json.dumps({"cases": len(cases), "diffs": diffs[:5]}))
        write_evidence()

        # CLI transcript parity on key multi-turn sequences.
        cli_sequences = [
            ("leak_level", level_repo, [
                "What does ember return in one.py?",
                "/level MAX",
                "What does ember return in two.py?",
                "Where is it called?",
            ]),
            ("leak_repo", level_repo, [
                "What does ember return in one.py?",
                "/repo " + str(pronoun_p3),
                "What does ember return in other.py?",
                "Where is it called?",
            ]),
            ("pending_choice", scopes_repo, [
                "Where is label defined?",
                "/level MAX",
                "the second one",
                "Where is it called?",
            ]),
            ("file_topic", mixed_repo, [
                "What is in notes.txt?",
                "Where is it called?",
                "What does frost return in calc.py?",
                "Where is it called?",
            ]),
            ("bare_phrases", mixed_repo, [
                "callers of zephyr",
                "calls to zephyr",
            ]),
        ]
        cli_results = {}
        cli_diffs = []
        for tag, repo, prompts in cli_sequences:
            old_run = run_cli(OLD_ROOT, repo, "Simple", prompts, root / f"home-cli-old-{tag}")
            new_run = run_cli(NEW_ROOT, repo, "Simple", prompts, root / f"home-cli-new-{tag}")
            cli_results[tag] = {"old": old_run, "new": new_run}
            if old_run["flat"] != new_run["flat"] or old_run["returncode"] != new_run["returncode"]:
                cli_diffs.append(tag)
        RAW["fixture_cli"] = {"sequences": cli_results, "diffs": cli_diffs}
        record("Old and new CLI chat transcripts match on 5 multi-turn fixture sequences",
               not cli_diffs,
               json.dumps({"diffs": cli_diffs,
                           "flat_tails": {tag: cli_results[tag]["new"]["flat"][-700:]
                                          for tag in cli_results}}))
        write_evidence()

        # Real repo parity on the same tree, both trees.
        repo_questions = [
            "What does route_chat return in talk.py?",
            "Where is answer_question defined in repo_answers.py?",
            "Where is scan_repo defined in repo_scan.py?",
            "Who calls `answer_question`?",
            "How many functions are in the repo?",
            "How many python files are in the repo?",
            "How many lines are in repo_answers.py?",
            "What is the test command?",
            "What does this project do?",
        ]
        real_cases = []
        for tree in (NEW_ROOT, OLD_ROOT):
            for prompt in repo_questions:
                real_cases.append({"repo": str(tree), "prompt": prompt,
                                   "level": "Simple"})
        real_file = root / "real_cases.json"
        real_file.write_text(json.dumps(real_cases), encoding="utf-8")
        real_old = run_api(OLD_ROOT, real_cases, real_file, root / "home-real-old")
        real_new = run_api(NEW_ROOT, real_cases, real_file, root / "home-real-new")
        same_tree_diffs = [
            {"case": real_cases[i], "old_code": real_old[i], "new_code": real_new[i]}
            for i in range(len(real_cases)) if real_old[i] != real_new[i]
        ]
        RAW["real_same_tree"] = {
            "cases": len(real_cases),
            "diffs": same_tree_diffs,
            "answers_new_code": [
                {"tree": ("new" if real_cases[i]["repo"] == str(NEW_ROOT) else "old"),
                 "prompt": real_cases[i]["prompt"], "level": real_cases[i]["level"],
                 "answer": real_new[i]}
                for i in range(len(real_cases))
            ],
        }
        record("Old and new code give identical answers on the same real Naroth tree (new and old tree)",
               not same_tree_diffs,
               json.dumps({"cases": len(real_cases), "diffs": same_tree_diffs[:5]}))
        write_evidence()

        # New code on old tree vs new code on new tree: differences due to split tree.
        tree_diffs = []
        for i, case in enumerate(real_cases):
            if case["repo"] != str(NEW_ROOT):
                continue
            old_tree_case = dict(case, repo=str(OLD_ROOT))
            j = real_cases.index(old_tree_case)
            if real_new[i] != real_new[j]:
                tree_diffs.append({
                    "prompt": case["prompt"], "level": case["level"],
                    "old_tree_answer": real_new[j],
                    "new_tree_answer": real_new[i],
                })
        RAW["real_tree_change"] = {
            "questions": len(repo_questions),
            "diff_count": len(tree_diffs),
            "diffs": tree_diffs,
        }
        write_evidence()
        record("Real-repo answer differences between old and new tree are recorded for review",
               True,
               json.dumps({"diff_count": len(tree_diffs),
                           "prompts": sorted({d["prompt"] for d in tree_diffs})}))

        # CLI real-repo probe on a normal (non-worktree) copy of the head tree.
        real_repo = root / "naroth-real-repo"
        shutil.copytree(
            NEW_ROOT, real_repo,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        for args in (
            ["init", "-q"],
            ["add", "."],
            ["-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
             "commit", "-q", "-m", "round102 head tree"],
        ):
            proc = subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(real_repo), *args],
                capture_output=True, text=True, check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip())
        real_cli = run_cli(
            NEW_ROOT, real_repo, "Simple",
            [
                "What does route_chat return in talk.py?",
                "Where is answer_question defined in repo_answers.py?",
                "Who calls `answer_question`?",
                "How many python files are in the repo?",
                "What is the test command?",
                "What does this project do?",
            ],
            root / "home-real-cli",
        )
        RAW["real_cli_head"] = real_cli
        record("Real-repo CLI probe on a normal copy of the head tree returns answers and exits 0",
               real_cli["returncode"] == 0
               and "Repo check:" in real_cli["raw"]
               and "Traceback" not in real_cli["raw"],
               real_cli["flat"][-1600:])
        write_evidence()

        RAW["heads_after"] = {
            "new": git_head(NEW_ROOT),
            "old": git_head(OLD_ROOT),
            "new_clean": git_status(NEW_ROOT) == "",
            "old_clean": git_status(OLD_ROOT) == "",
        }
        record("Worktrees still at exact heads and clean after probes",
               RAW["heads_after"] == RAW["heads"],
               json.dumps(RAW["heads_after"]))

    write_evidence()
    passed = sum(1 for item in CHECKS if item["status"] == "PASS")
    failed = sum(1 for item in CHECKS if item["status"] == "FAIL")
    limits = sum(1 for item in CHECKS if item["status"] == "LIMIT")
    print("SUMMARY", passed, "PASS", failed, "FAIL", limits, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
