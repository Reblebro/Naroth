#!/usr/bin/env python3
"""Round 103 edge probes for new runtime/dead-code/test-coverage routes.

Runs the same fixture and prompts against old 72f54eb and new b2138d2.
Read-only: creates temporary fixture repos only. Writes round103_edge_probes.json.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
OLD_TREE = Path("/tmp/naroth-cli-old-r103-24405f95")
NEW_TREE = Path("/tmp/naroth-cli-head-r103-24405f95")

PROBE_CODE = r'''
import json, subprocess, tempfile
from pathlib import Path
from naroth_cli import repo_answers, talk

FILES = {
    ".naroth.json": json.dumps({
        "test": ["python3", "-B", "-m", "unittest", "-q"],
        "docker_image": "naroth-test-image-not-present:0"}) + "\n",
    "pricing.py": (
        '"""Price."""\n\n\n'
        "def apply_discount(amount, percent):\n"
        "    return amount - (amount * percent / 100)\n\n\n"
        "def line_total(price, qty):\n"
        "    return apply_discount(price * qty, 0)\n\n\n"
        "def tax_for(amount):\n"
        "    return round(amount * 0.2, 2)\n\n\n"
        "def legacy_price(amount):\n"
        "    return amount * 1.1\n"
    ),
    "utils.py": (
        '"""Small."""\n\n\n'
        "def slugify(name):\n"
        "    return name.strip()\n\n\n"
        "def unused_helper(value):\n"
        "    return value * 2\n"
    ),
    "memory.py": (
        '"""Memory helpers."""\n\n\n'
        "def keep_alive(x):\n"
        "    return x\n"
    ),
    "profile.py": (
        '"""Profile helpers."""\n\n\n'
        "def profile_name(x):\n"
        "    return x\n"
    ),
    "runtime.py": (
        '"""Runtime helpers."""\n\n\n'
        "def run_once(x):\n"
        "    return x\n"
    ),
    "benchmark.py": (
        '"""Benchmark helpers."""\n\n\n'
        "def bench(x):\n"
        "    return x\n"
    ),
    "test_pricing.py": (
        "import unittest\n"
        "from pricing import apply_discount, line_total, tax_for\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_a(self):\n"
        "        self.assertEqual(apply_discount(100,10),90)\n"
        "        self.assertEqual(line_total(10,3),30)\n"
    ),
    "test_memory.py": (
        "import unittest\n"
        "from memory import keep_alive\n\n"
        "class M(unittest.TestCase):\n"
        "    def test_a(self):\n"
        "        self.assertEqual(keep_alive(1),1)\n"
    ),
    "calc.py": (
        '"""Calc."""\n\n\n'
        "def ember():\n"
        "    return 1\n\n\n"
        "def frost():\n"
        "    return 2\n"
    ),
    "use_calc.py": (
        "from calc import ember, frost\n\n\n"
        "def use_ember():\n"
        "    return ember()\n\n\n"
        "def use_frost():\n"
        "    return frost()\n"
    ),
    "scopes.py": (
        "class Alpha:\n"
        "    def label(self):\n"
        '        return "alpha"\n\n\n'
        "class Beta:\n"
        "    def label(self):\n"
        '        return "beta"\n'
    ),
}
PROMPTS = [
    "What does memory.py contain?",
    "Which functions are in memory.py?",
    "Which functions in memory.py have tests?",
    "What does profile.py return?",
    "Which functions in profile.py have no tests?",
    "How many lines are in runtime.py?",
    "What does benchmark.py contain?",
    "Which functions in benchmark.py have tests?",
    "Where is profile defined?",
    "How long is pricing.py?",
    "Is unused_helper dead code?",
    "Is missing_func dead code?",
    "Remove dead code from utils.py",
    "Delete the unused function in utils.py",
    "Clean up dead code",
    "Refactor unused code in utils.py",
    "Which functions in pricing.py have tests?",
    "Which functions in pricing.py have no tests?",
    "Which functions in utils.py have no tests?",
    "Who calls apply_discount?",
    "Which files call pricing.py?",
]
with tempfile.TemporaryDirectory() as td:
    repo = Path(td)
    for rel, text in FILES.items():
        (repo / rel).write_text(text, encoding="utf-8")
    for args in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                  "commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True,
                       capture_output=True)
    out = {}
    for prompt in PROMPTS:
        try:
            intent = talk.classify_intent(prompt, repo=repo)
        except Exception as exc:
            intent = "ERR:" + str(exc)
        try:
            is_repo = repo_answers.is_repo_question(prompt, repo=repo)
        except Exception as exc:
            is_repo = "ERR:" + str(exc)
        try:
            answer = repo_answers.answer_question(repo, prompt, "Simple")
        except Exception as exc:
            answer = "ERR:" + type(exc).__name__ + ":" + str(exc)
        out[prompt] = {"intent": intent, "is_repo_question": is_repo,
                       "answer": answer}
    print(json.dumps({"repo": str(repo), "data": out}))
'''


def run_tree(tree: Path) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(tree / "naroth"),
    }
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=240, check=False,
    )
    if proc.returncode != 0:
        return {"error": proc.stderr[-3000:]}
    return json.loads(proc.stdout)


def run_cli(tree: Path, prompts: list[str], extra: list[str] | None = None) -> dict:
    """Run the CLI against a fresh shopkit-like fixture in the temp root."""
    fixture = {
        ".naroth.json": json.dumps({
            "test": ["python3", "-B", "-m", "unittest", "-q"],
            "docker_image": "naroth-test-image-not-present:0"}) + "\n",
        "pricing.py": (
            '"""Price."""\n\n\n'
            "def apply_discount(amount, percent):\n"
            "    return amount - (amount * percent / 100)\n\n\n"
            "def line_total(price, qty):\n"
            "    return apply_discount(price * qty, 0)\n"
        ),
        "utils.py": (
            '"""Small."""\n\n\n'
            "def slugify(name):\n"
            "    return name.strip()\n\n\n"
            "def unused_helper(value):\n"
            "    return value * 2\n"
        ),
        "memory.py": '"""Memory helpers."""\n\n\ndef keep_alive(x):\n    return x\n',
        "test_pricing.py": (
            "import unittest\n"
            "from pricing import apply_discount, line_total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_a(self):\n"
            "        self.assertEqual(apply_discount(100,10),90)\n"
            "        self.assertEqual(line_total(10,3),30)\n"
        ),
        "calc.py": '"""Calc."""\n\n\ndef ember():\n    return 1\n\n\ndef frost():\n    return 2\n',
        "use_calc.py": (
            "from calc import ember, frost\n\n\n"
            "def use_ember():\n"
            "    return ember()\n\n\n"
            "def use_frost():\n"
            "    return frost()\n"
        ),
        "scopes.py": (
            "class Alpha:\n"
            "    def label(self):\n"
            '        return "alpha"\n\n\n'
            "class Beta:\n"
            "    def label(self):\n"
            '        return "beta"\n'
        ),
    }
    with tempfile.TemporaryDirectory(prefix="naroth-r103-edge-cli-") as td:
        root = Path(td)
        repo = root / "repo"
        home = root / "home"
        repo.mkdir()
        home.mkdir()
        for rel, text in fixture.items():
            (repo / rel).write_text(text, encoding="utf-8")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                      "commit", "-qm", "init"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True,
                           capture_output=True)
        env = {
            **os.environ,
            "HOME": str(home),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(tree / "naroth"),
        }
        cmd = [
            sys.executable, "-B", "-m", "naroth_cli", "chat", "--repo", str(repo),
            "--plain", "--level", "Simple", *(extra or []),
        ]
        before = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        proc = subprocess.run(
            cmd, cwd=str(repo), env=env,
            input="\n".join(prompts) + "\n/exit\n",
            capture_output=True, text=True, timeout=180, check=False,
        )
        after = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                               capture_output=True, text=True).stdout
        return {
            "prompts": prompts,
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "checkout_before": before,
            "checkout_after": after,
        }


def main() -> int:
    old = run_tree(OLD_TREE)
    new = run_tree(NEW_TREE)
    if "error" in old or "error" in new:
        print(json.dumps({"old_error": old.get("error"),
                          "new_error": new.get("error")}, indent=2))
        return 1
    old_data = old["data"]
    new_data = new["data"]
    diffs = []
    for prompt in old_data:
        o = old_data[prompt]
        n = new_data[prompt]
        if o != n:
            diffs.append({"prompt": prompt, "old": o, "new": n})
    cli_runtime_topic = {
        "old": run_cli(OLD_TREE, [
            "What does ember return in calc.py?",
            "Which function in calc.py is the slowest at runtime?",
            "Where is it called?",
        ]),
        "new": run_cli(NEW_TREE, [
            "What does ember return in calc.py?",
            "Which function in calc.py is the slowest at runtime?",
            "Where is it called?",
        ]),
    }
    cli_pending = {
        "old": run_cli(OLD_TREE, [
            "Where is label defined?",
            "Which one is slowest?",
            "the second one",
        ]),
        "new": run_cli(NEW_TREE, [
            "Where is label defined?",
            "Which one is slowest?",
            "the second one",
        ]),
    }
    cli_memory_file = {
        "old": run_cli(OLD_TREE, ["What does memory.py contain?"]),
        "new": run_cli(NEW_TREE, ["What does memory.py contain?"]),
    }
    cli_dead_task = {
        "old": run_cli(OLD_TREE, ["Remove dead code from utils.py"]),
        "new": run_cli(NEW_TREE, ["Remove dead code from utils.py"]),
    }
    out = {
        "old_head": "72f54eb6a19657f41bd6862046f455714171566c",
        "new_head": "b2138d2bbab29ef20005490c2385e18dee0b719f",
        "prompts": len(old_data),
        "changed_prompts": len(diffs),
        "diffs": diffs,
        "cli_runtime_topic": cli_runtime_topic,
        "cli_pending": cli_pending,
        "cli_memory_file": cli_memory_file,
        "cli_dead_task": cli_dead_task,
    }
    (HERE / "round103_edge_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"EDGE PROBES: {len(diffs)} of {len(old_data)} prompts changed")
    for item in diffs:
        print("CHANGED", item["prompt"])
        print("  OLD", item["old"]["intent"], "|", item["old"]["answer"][:240].replace("\n", " "))
        print("  NEW", item["new"]["intent"], "|", item["new"]["answer"][:240].replace("\n", " "))
    for name, pair in (("CLI runtime/topic", cli_runtime_topic),
                       ("CLI pending", cli_pending),
                       ("CLI memory file", cli_memory_file),
                       ("CLI dead-code task", cli_dead_task)):
        print("==", name)
        for tag in ("old", "new"):
            r = pair[tag]
            print(f" {tag} rc={r['returncode']} clean_before={r['checkout_before']!r} "
                  f"clean_after={r['checkout_after']!r}")
            tail = " ".join(r["stdout"].split())[-700:]
            print("  ", tail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
