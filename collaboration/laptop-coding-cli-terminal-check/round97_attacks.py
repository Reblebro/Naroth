#!/usr/bin/env python3
"""Round 97 attacks: nested-tree prune, symlink retarget prune, all callers.

Uses the R97 checkout at /tmp/naroth-cli-head-r97-24405f95, the R96 parent at
/tmp/naroth-cli-head-r96-24405f95, and small temp fixtures. Does not change
product code. Writes round97_attacks.json.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "2ceb8aefaccc010dc16660b45298a90bf93007c4"
PARENT_HEAD = "5a0784cd844321ac2d0064843155ae84214dd4dc"
TARGET = Path("/tmp/naroth-cli-head-r97-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r96-24405f95")
GAP_SHA256 = "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5"

ALLOWED_STDLIB = set(sys.stdlib_module_names)

ALPHA_SRC = "def one():\n    return 1\n\ndef two():\n    return 2\n"
SIMPLE_TEST = (
    "import unittest\n"
    "from naroth_cli import alpha\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_one(self):\n"
    "        self.assertEqual(alpha.one(), 1)\n"
)
TEST_TWO = (
    "import unittest\n"
    "from naroth_cli import alpha\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_two(self):\n"
    "        self.assertEqual(alpha.two(), 2)\n"
)


def git(args: list[str], cwd: Path = TARGET) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={cwd}", "-C", str(cwd), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {args} failed: {proc.stderr.strip()}")
    return proc.stdout


def function_dumps(tree) -> dict[str, str]:
    out: dict[str, str] = {}

    def visit(node, classes):
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                visit(child, classes + [node.name])
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            key = ".".join(classes + [node.name])
            out[key] = ast.dump(node, include_attributes=False)
        for child in ast.iter_child_nodes(node):
            visit(child, classes)

    visit(tree, [])
    return out


def make_base(root: Path, name: str, tests: dict[str, str],
              modules: dict[str, str]) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    for rel, text in modules.items():
        path = base / "naroth_cli" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    for rel, text in tests.items():
        path = base / "tests" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return base


def make_plain_base(root: Path, name: str) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
    return base


def inspect_loader(naroth_dir: Path, home: Path) -> dict:
    code = (
        "import json, sys, unittest\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import tests.test_naroth_cli as main_mod\n"
        "mods = {}\n"
        "for name in ('cli_phase2_round92_tests', 'cli_phase2_round93_tests',\n"
        "             'cli_phase2_round94_tests', 'cli_phase2_round95_tests',\n"
        "             'cli_phase2_round96_tests', 'cli_phase2_round97_tests'):\n"
        "    try:\n"
        "        mods[name] = __import__('tests.' + name, fromlist=['*'])\n"
        "    except Exception:\n"
        "        mods[name] = None\n"
        "suite = unittest.TestLoader().loadTestsFromName('tests.test_naroth_cli')\n"
        "def walk(s):\n"
        "    for t in s:\n"
        "        if isinstance(t, unittest.TestSuite):\n"
        "            yield from walk(t)\n"
        "        else:\n"
        "            yield t.id()\n"
        "ids = sorted(walk(suite))\n"
        "def bases(obj):\n"
        "    return [b.__name__ for b in obj.__bases__] if obj else None\n"
        "def tests(mod, cls):\n"
        "    if mod is None:\n"
        "        return None\n"
        "    obj = getattr(mod, cls)\n"
        "    return sorted(n for n in vars(obj) if n.startswith('test_'))\n"
        "r92 = mods['cli_phase2_round92_tests']\n"
        "r93 = mods['cli_phase2_round93_tests']\n"
        "r94 = mods['cli_phase2_round94_tests']\n"
        "r95 = mods['cli_phase2_round95_tests']\n"
        "r96 = mods['cli_phase2_round96_tests']\n"
        "r97 = mods['cli_phase2_round97_tests']\n"
        "print(json.dumps({\n"
        "  'count': suite.countTestCases(),\n"
        "  'ids': ids,\n"
        "  'expected_count': getattr(main_mod, 'EXPECTED_CLI_TEST_COUNT', None),\n"
        "  'mro': [c.__name__ for c in main_mod.NarothCliTests.__mro__],\n"
        "  'r92_bases': bases(getattr(r92, 'R92Mixin', None)),\n"
        "  'r93_bases': bases(getattr(r93, 'R93Mixin', None)),\n"
        "  'r94_bases': bases(getattr(r94, 'R94Mixin', None)),\n"
        "  'r95_bases': bases(getattr(r95, 'R95Mixin', None)),\n"
        "  'r96_bases': bases(getattr(r96, 'R96Mixin', None)),\n"
        "  'r97_bases': bases(getattr(r97, 'R97Mixin', None)),\n"
        "  'r92_tests': tests(r92, 'R92Mixin'),\n"
        "  'r93_tests': tests(r93, 'R93Mixin'),\n"
        "  'r94_tests': tests(r94, 'R94Mixin'),\n"
        "  'r95_tests': tests(r95, 'R95Mixin'),\n"
        "  'r96_tests': tests(r96, 'R96Mixin'),\n"
        "  'r97_tests': tests(r97, 'R97Mixin'),\n"
        "}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code, str(naroth_dir)],
        cwd=str(naroth_dir), capture_output=True, text=True, timeout=300,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home)},
        check=False,
    )
    if proc.returncode != 0:
        return {"count": None, "ids": [], "error": proc.stderr.strip()[-1200:]}
    data = json.loads(proc.stdout)
    data["error"] = ""
    return data


def main() -> int:
    head = git(["rev-parse", "HEAD"]).strip()
    parent = git(["rev-parse", "HEAD^"]).strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402,F401
    from naroth_cli import (  # noqa: E402
        gap_discovery, repo as repo_mod, selfdev, symbol_graph, theme,
    )
    from tests.cli_memory_fixtures import MISSING_IMAGE  # noqa: E402

    checks: list[dict] = []
    detail: dict = {}

    def add(check_id, requirement, passed, detail_text, outcome=None):
        if outcome is None:
            outcome = "PASS" if passed else "FAIL"
        checks.append({
            "id": check_id, "requirement": requirement,
            "passed": bool(passed), "outcome": outcome,
            "detail": detail_text,
        })
        print(f"{outcome} {check_id}", flush=True)

    cache_entries = lambda: list(symbol_graph._SCAN_CACHE)

    def keys_under(root: Path) -> list[str]:
        resolved = root.resolve()
        return sorted(
            key[0] for key in symbol_graph._SCAN_CACHE
            if Path(key[0]).is_relative_to(resolved)
        )

    def key_names_under(root: Path) -> list[str]:
        return sorted(Path(path).name for path in keys_under(root))

    real_parse = ast.parse
    parse_calls: list[str] = []

    def counting_parse(source, filename="<unknown>", mode="exec", *args, **kwargs):
        parse_calls.append(str(filename))
        return real_parse(source, filename=filename, mode=mode, *args, **kwargs)

    def counting_build(base: Path):
        parse_calls.clear()
        started = time.perf_counter()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            graph = symbol_graph.build(base)
        elapsed = time.perf_counter() - started
        calls = list(parse_calls)
        parse_calls.clear()
        return graph, calls, elapsed

    def make_full_copy(root: Path, name: str) -> Path:
        copy = root / name
        base = copy / "naroth"
        shutil.copytree(
            TARGET / "naroth", base,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (base / "tests" / "test_round95_theme_fg.py").write_text(
            "import unittest\n"
            "from naroth_cli import theme\n\n"
            "class Round95ThemeTests(unittest.TestCase):\n"
            "    def test_fg_combines_prefix(self):\n"
            "        self.assertEqual(theme._fg((236, 188, 72)), '\\x1b[38;2;236;188;72m')\n"
            "        self.assertEqual(theme._fg((58, 16, 92), True), '\\x1b[1m\\x1b[38;2;58;16;92m')\n",
            encoding="utf-8",
        )
        edits = selfdev._clip_gap_edits(base, copy)
        if not edits:
            raise RuntimeError("no full clip gap edits")
        repo_path = base / "naroth_cli" / "repo.py"
        repo_path.write_text(
            repo_path.read_text(encoding="utf-8").replace(edits[0]["old"], edits[0]["new"], 1),
            encoding="utf-8",
        )
        theme_path = base / "naroth_cli" / "theme.py"
        theme_text = theme_path.read_text(encoding="utf-8")
        old_fg = (
            "def _fg(rgb, bright=False):\n"
            "    prefix = \"\\x1b[1m\" if bright else \"\"\n"
            "    return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"\n"
        )
        if old_fg not in theme_text:
            raise RuntimeError("full theme fixture text missing")
        theme_path.write_text(
            theme_text.replace(
                old_fg, old_fg.replace("return prefix + f", "return prefix - f"), 1,
            ),
            encoding="utf-8",
        )
        config = {
            "test": [
                "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
                "discover", "-s", "naroth/tests", "-p", "test_round95_theme_fg.py", "-q",
            ],
            "docker_image": MISSING_IMAGE,
        }
        (copy / ".naroth.json").write_text(json.dumps(config) + "\n", encoding="utf-8")
        repo_mod.git(copy, "init")
        repo_mod.git(copy, "add", ".")
        repo_mod.git(copy, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "round 97 full clean-repo copy")
        return copy

    with tempfile.TemporaryDirectory(prefix="naroth-r97-attacks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ================= HYGIENE / CLAIMS =================
            status = git(["status", "--porcelain"]).strip()
            commit_info = git(["log", "-1", "--format=%H|%P|%s"]).strip()
            head_ok = (
                commit_info.startswith(EXPECTED_HEAD + "|" + PARENT_HEAD + "|")
                and head == EXPECTED_HEAD and parent == PARENT_HEAD
                and "Round 97" in commit_info and status == ""
            )
            add("H0-HEAD-PARENT-CLEAN",
                "Head is 2ceb8aef with parent 5a0784cd, subject names Round 97, and the worktree is clean",
                head_ok,
                f"head={head}; parent={parent}; subject_line={commit_info!r}; status={status!r}.")
            detail["HEAD"] = {"head": head, "parent": parent, "commit_info": commit_info,
                              "status": status}

            changed = [line for line in
                       git(["diff", "--name-status", f"{PARENT_HEAD}..{head}"]).splitlines()
                       if line.strip()]
            expected_changed = sorted([
                "M\tcollaboration/laptop-coding-cli.md",
                "M\tnaroth/naroth_cli/selfdev.py",
                "M\tnaroth/naroth_cli/symbol_graph.py",
                "M\tnaroth/tests/cli_phase2_round95_tests.py",
                "A\tnaroth/tests/cli_phase2_round97_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            product_changed = sorted(
                line for line in
                git(["diff", "--name-only", f"{PARENT_HEAD}..{head}", "--", "naroth/naroth_cli"]).splitlines()
                if line.strip()
            )
            import hashlib
            gap_sha = hashlib.sha256(
                (TARGET / "naroth" / "naroth_cli" / "gap_discovery.py").read_bytes()
            ).hexdigest()
            gap_old_sha = hashlib.sha256(
                (OLD_TARGET / "naroth" / "naroth_cli" / "gap_discovery.py").read_bytes()
            ).hexdigest()
            gap_diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/naroth_cli/gap_discovery.py"]).strip()
            changed_ok = (
                sorted(changed) == expected_changed
                and product_changed == ["naroth/naroth_cli/selfdev.py", "naroth/naroth_cli/symbol_graph.py"]
                and gap_sha == GAP_SHA256 and gap_old_sha == GAP_SHA256 and gap_diff == ""
            )
            add("H1-CLAIMED-FILES-ONLY",
                "Only the claimed 6 files changed; product Python changes are selfdev.py and symbol_graph.py only; gap_discovery.py stays byte-identical with the expected SHA-256",
                changed_ok,
                f"changed={changed!r}; product_changed={product_changed}; gap_sha={gap_sha}; "
                f"gap_parent_sha={gap_old_sha}; expected={GAP_SHA256}; gap_diff_empty={gap_diff == ''}.")
            detail["CHANGED"] = {"changed": changed, "product_changed": product_changed,
                                 "gap_sha": gap_sha, "gap_parent_sha": gap_old_sha}

            # Unchanged historical test files.
            unchanged = {}
            for rel in (
                "naroth/tests/cli_phase2_round92_tests.py",
                "naroth/tests/cli_phase2_round93_tests.py",
                "naroth/tests/cli_phase2_round94_tests.py",
                "naroth/tests/cli_phase2_round96_tests.py",
            ):
                unchanged[rel] = git(["diff", f"{PARENT_HEAD}..{head}", "--", rel]) == ""
            add("H2-HISTORICAL-TESTS-IDENTICAL",
                "Round 92, 93, 94 and 96 test files are byte-identical to the parent",
                all(unchanged.values()),
                f"byte_identical={unchanged}.")
            detail["UNCHANGED_TESTS"] = unchanged

            # test_naroth_cli.py size and bodies.
            test_path = TARGET / "naroth" / "tests" / "test_naroth_cli.py"
            old_test_text = git(["show", f"{PARENT_HEAD}:naroth/tests/test_naroth_cli.py"])
            new_test_text = test_path.read_text(encoding="utf-8")
            size = test_path.stat().st_size
            cap = 1024 * 1024
            old_funcs = function_dumps(ast.parse(old_test_text, filename="test_naroth_cli.py"))
            new_funcs = function_dumps(ast.parse(new_test_text, filename="test_naroth_cli.py"))
            missing = sorted(set(old_funcs) - set(new_funcs))
            added_funcs = sorted(set(new_funcs) - set(old_funcs))
            altered = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            test_diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/tests/test_naroth_cli.py"])
            added_lines = [line for line in test_diff.splitlines()
                           if line.startswith("+") and not line.startswith("+++")]
            removed_lines = [line for line in test_diff.splitlines()
                             if line.startswith("-") and not line.startswith("---")]
            new_expected = None
            for node in ast.walk(ast.parse(new_test_text)):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            f2_ok = (
                size < cap and not missing and not altered and not added_funcs
                and new_expected == 577 and len(old_funcs) == len(new_funcs)
                and "-EXPECTED_CLI_TEST_COUNT = 571" in removed_lines
                and "+EXPECTED_CLI_TEST_COUNT = 577" in added_lines
                and len(added_lines) == 1 and len(removed_lines) == 1
            )
            add("F2-TEST-FILE-SIZE-BODIES",
                "test_naroth_cli.py is under 1 MiB; no test body changed; only EXPECTED_CLI_TEST_COUNT 571 -> 577",
                f2_ok,
                f"size={size} B cap={cap} B margin={cap - size} B; old/new funcs={len(old_funcs)}/{len(new_funcs)}; "
                f"missing={missing}; added={added_funcs}; altered={altered}; EXPECTED={new_expected}; "
                f"added/removed lines={len(added_lines)}/{len(removed_lines)}.")
            detail["F2"] = {"size": size, "margin": cap - size, "missing": missing,
                            "added": added_funcs, "altered": altered,
                            "new_expected": new_expected,
                            "added_lines": added_lines, "removed_lines": removed_lines}

            # round95 file change is only import + base.
            r95_old_text = git(["show", f"{PARENT_HEAD}:naroth/tests/cli_phase2_round95_tests.py"])
            r95_new_text = (TARGET / "naroth" / "tests" / "cli_phase2_round95_tests.py").read_text(encoding="utf-8")
            r95_old_funcs = function_dumps(ast.parse(r95_old_text))
            r95_new_funcs = function_dumps(ast.parse(r95_new_text))
            r95_missing = sorted(set(r95_old_funcs) - set(r95_new_funcs))
            r95_added = sorted(set(r95_new_funcs) - set(r95_old_funcs))
            r95_altered = sorted(k for k in r95_old_funcs
                                 if k in r95_new_funcs and r95_old_funcs[k] != r95_new_funcs[k])
            r95_diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/tests/cli_phase2_round95_tests.py"])
            r95_added_lines = [line for line in r95_diff.splitlines()
                               if line.startswith("+") and not line.startswith("+++")]
            r95_removed_lines = [line for line in r95_diff.splitlines()
                                 if line.startswith("-") and not line.startswith("---")]
            r95_ok = (
                not r95_missing and not r95_added and not r95_altered
                and len(r95_added_lines) == 2 and len(r95_removed_lines) == 2
                and any("from tests.cli_phase2_round97_tests import R97Mixin" in line
                        for line in r95_added_lines)
                and any("class R95Mixin(R97Mixin):" in line for line in r95_added_lines)
                and any(line.lstrip("-").strip() == "from tests.cli_phase2_round96_tests import R96Mixin"
                        for line in r95_removed_lines)
                and any(line.lstrip("-").strip() == "class R95Mixin(R96Mixin):" for line in r95_removed_lines)
            )
            add("F3-ROUND95-BODIES-UNCHANGED",
                "Round 95 test bodies are unchanged; only the R97Mixin import and R95Mixin base changed",
                r95_ok,
                f"missing={r95_missing}; added={r95_added}; altered={r95_altered}; "
                f"added={r95_added_lines}; removed={r95_removed_lines}.")
            detail["F3"] = {"missing": r95_missing, "added": r95_added, "altered": r95_altered,
                            "added_lines": r95_added_lines, "removed_lines": r95_removed_lines}

            # New round97 test file shape.
            r97_text = (TARGET / "naroth" / "tests" / "cli_phase2_round97_tests.py").read_text(encoding="utf-8")
            r97_tree = ast.parse(r97_text)
            r97_funcs = function_dumps(r97_tree)
            r97_names = sorted(k.split(".", 1)[1] for k in r97_funcs if k.startswith("R97Mixin.test_"))
            r97_helpers = sorted(k for k in r97_funcs if k.startswith("_r97_"))
            r97_skips = re.findall(r"@unittest\.skip\w*|@mock\.patch.*skip", r97_text)
            local_module_names = {p.stem for p in (TARGET / "naroth" / "naroth_cli").glob("*.py")}
            r97_imports_ok = True
            r97_imports = []
            for node in ast.walk(r97_tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        name = alias.name.split(".")[0]
                        r97_imports.append(alias.name)
                        if name not in ALLOWED_STDLIB and name not in ("naroth_cli", "tests", "builtins"):
                            r97_imports_ok = False
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    name = (node.module or "").split(".")[0]
                    r97_imports.append(node.module or "")
                    if name == "__future__":
                        continue
                    if name not in ALLOWED_STDLIB and name not in ("naroth_cli", "tests", "builtins"):
                        r97_imports_ok = False
            r97_net_hits = sorted(set(re.findall(
                r"\b(requests|urllib|httpx|socket|curl|ollama|openai|https?://)\b",
                r97_text, re.I,
            )))
            r97_secret_hits = sorted(set(re.findall(
                r"(sk-[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{12,}|BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{10,})",
                r97_text,
            )))
            r97_file_ok = (
                len(r97_names) == 6 and all(n.startswith("test_round97_") for n in r97_names)
                and not r97_skips and r97_imports_ok and not r97_net_hits and not r97_secret_hits
                and "R97Mixin(R96Mixin)" in r97_text
            )
            add("F4-NEW-ROUND97-TESTS",
                "Round 97 test file has exactly 6 test_round97_* methods, no skips, only stdlib/local imports, and no network or secret tokens",
                r97_file_ok,
                f"R97Mixin tests={r97_names}; helpers={r97_helpers}; skips={r97_skips}; "
                f"imports_ok={r97_imports_ok}; imports={r97_imports}; net_hits={r97_net_hits}; "
                f"secret_hits={r97_secret_hits}; lines={len(r97_text.splitlines())}.")
            detail["F4"] = {"r97_tests": r97_names, "r97_helpers": r97_helpers,
                            "skips": r97_skips, "imports": r97_imports,
                            "net_hits": r97_net_hits, "secret_hits": r97_secret_hits}

            # Loader count, IDs, MRO on both heads.
            new_loader = inspect_loader(TARGET / "naroth", home)
            old_loader = inspect_loader(OLD_TARGET / "naroth", home)
            old_ids = set(old_loader.get("ids") or [])
            new_ids = set(new_loader.get("ids") or [])
            added_ids = sorted(new_ids - old_ids)
            removed_ids = sorted(old_ids - new_ids)
            expected_added = sorted(
                f"tests.test_naroth_cli.NarothCliTests.{name}" for name in r97_names
            )
            duplicate_ids = len(new_loader.get("ids") or []) != len(new_ids)
            loader_ok = (
                new_loader.get("count") == 577 and new_loader.get("expected_count") == 577
                and old_loader.get("count") == 571 and old_loader.get("expected_count") == 571
                and added_ids == expected_added and not removed_ids and not duplicate_ids
                and new_loader.get("r97_bases") == ["R96Mixin"]
                and new_loader.get("r95_bases") == ["R97Mixin"]
                and "R97Mixin" in (new_loader.get("mro") or [])
                and "R96Mixin" in (new_loader.get("mro") or [])
                and "R95Mixin" in (new_loader.get("mro") or [])
                and (new_loader.get("r96_tests") or []) == sorted(
                    k.split("R96Mixin.", 1)[1] for k in function_dumps(ast.parse(
                        (TARGET / "naroth" / "tests" / "cli_phase2_round96_tests.py").read_text(encoding="utf-8")
                    )) if k.startswith("R96Mixin.test_")
                )
                and len(new_loader.get("r96_tests") or []) == 5
                and len(new_loader.get("r95_tests") or []) == 5
                and len(new_loader.get("r97_tests") or []) == 6
            )
            add("F5-LOADER-COUNT-MRO",
                "Loader reports 577 tests on the new head (571 on the parent), adds exactly the 6 round97 IDs, removes none, and includes R97Mixin in the MRO",
                loader_ok,
                f"new count={new_loader.get('count')} expected={new_loader.get('expected_count')}; "
                f"old count={old_loader.get('count')} expected={old_loader.get('expected_count')}; "
                f"added_ids={added_ids}; removed_ids={removed_ids}; duplicates={duplicate_ids}; "
                f"R97 bases={new_loader.get('r97_bases')}; R95 bases={new_loader.get('r95_bases')}; "
                f"R96 bases={new_loader.get('r96_bases')}; MRO={new_loader.get('mro')}; "
                f"R97 tests={new_loader.get('r97_tests')}.")
            detail["LOADER"] = {
                "new_count": new_loader.get("count"),
                "new_expected": new_loader.get("expected_count"),
                "old_count": old_loader.get("count"),
                "old_expected": old_loader.get("expected_count"),
                "added_ids": added_ids, "removed_ids": removed_ids,
                "duplicates": duplicate_ids,
                "r97_bases": new_loader.get("r97_bases"),
                "r95_bases": new_loader.get("r95_bases"),
                "mro": new_loader.get("mro"),
                "r97_tests": new_loader.get("r97_tests"),
            }

            # Round 97 paragraph in the collaboration doc.
            doc_md = (TARGET / "collaboration" / "laptop-coding-cli.md").read_text(encoding="utf-8")
            round97_para = next(
                (p for p in doc_md.split("\n\n") if "round 97" in p.casefold()), ""
            )
            doc_tokens = [
                "round 97", "direct-child ownership", "outer/tests/inner/naroth",
                "external A to external B", "runs every caller test before it decides",
                "600-character detail clip", "gap_discovery.py` stays byte-identical",
                "(test count: see the loader)",
            ]
            numeric_doc = re.search(
                r"\(\d+\s+CLI tests total\)|\btest\s+count\s*:\s*\d+", doc_md, re.I,
            )
            doc_ok = (
                all(token in round97_para or token in doc_md for token in doc_tokens)
                and numeric_doc is None
                and doc_md.count("(test count: see the loader)") >= 1
            )
            add("DOC-ROUND97-PARAGRAPH",
                "The collaboration doc has a round 97 paragraph naming the three fixes and the loader test-count pointer, with no numeric CLI test total",
                doc_ok,
                f"round97 paragraph length={len(round97_para)}; missing tokens="
                f"{[t for t in doc_tokens if t not in round97_para and t not in doc_md]}; "
                f"numeric_count_match={numeric_doc.group(0) if numeric_doc else None}; "
                f"loader pointers={doc_md.count('(test count: see the loader)')}.")
            detail["DOC_MD"] = {"paragraph": round97_para,
                                "missing": [t for t in doc_tokens if t not in round97_para and t not in doc_md],
                                "numeric": numeric_doc.group(0) if numeric_doc else None}

            # ================= DOCSTRING / KNOWN LIMIT =================
            doc = symbol_graph.__doc__ or ""
            known_text = doc.split("Known limit:", 1)[-1].lower()
            new_doc_tokens = [
                "direct-child ownership", "parent directory is that scan root",
                "deeper nested tree with its own root",
                "last resolved ``tests`` root", "old resolved root", "retargeted",
                "deleted or renamed away", "``who_calls`` returns ``[]``",
            ]
            kind_doc_tokens = [
                "nested ``def``", "``lambda``", "reference-only",
                "embedded-string-only", "``who_calls`` returns ``[]``", "false negative",
            ]
            gate_doc = selfdev._call_count_gate.__doc__ or ""
            gate_doc_tokens = [
                "Run every caller test", "only a hard error can stop the run early",
                "counted pass", "not reached", "hard error",
            ]
            doc_norm = " ".join(doc.split())
            known_norm = " ".join(known_text.split())
            gate_doc_norm = " ".join(gate_doc.split())
            docstring_ok = (
                all(token in doc_norm for token in new_doc_tokens)
                and all(token in known_norm for token in kind_doc_tokens)
                and all(token in gate_doc_norm for token in gate_doc_tokens)
            )
            add("DOC-STRINGS-NAME-RULES-AND-LIMIT",
                "symbol_graph docstring names the direct-child and retarget prune rules plus the four-caller false negative; _call_count_gate docstring names counted pass, ignored, not reached, and hard error",
                docstring_ok,
                f"missing new doc tokens={[t for t in new_doc_tokens if t not in doc_norm]}; "
                f"missing known-limit tokens={[t for t in kind_doc_tokens if t not in known_norm]}; "
                f"missing gate doc tokens={[t for t in gate_doc_tokens if t not in gate_doc_norm]}; "
                f"symbol_graph.py:14-24 doc, :32-39 known limit; selfdev.py:1602-1611 gate doc.")
            detail["DOCSTRINGS"] = {
                "missing_new": [t for t in new_doc_tokens if t not in doc_norm],
                "missing_kinds": [t for t in kind_doc_tokens if t not in known_norm],
                "missing_gate": [t for t in gate_doc_tokens if t not in gate_doc_norm],
            }

            # Four-caller kinds false negative still pinned.
            four_base = make_base(root, "r97-four-kinds", {
                "test_four.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_plain(self):\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                    "    def test_nested(self):\n"
                    "        def inner():\n"
                    "            return alpha.two()\n"
                    "        self.assertTrue(callable(inner))\n"
                    "    def test_lambda(self):\n"
                    "        fn = lambda: alpha.two()\n"
                    "        self.assertTrue(callable(fn))\n"
                    "    def test_ref(self):\n"
                    "        fn = alpha.two\n"
                    "        self.assertTrue(callable(fn))\n"
                    "    def test_string(self):\n"
                    '        text = "from naroth_cli import alpha\\nalpha.two()"\n'
                    "        self.assertEqual(len(text.splitlines()), 2)\n"
                ),
            }, {"alpha.py": ALPHA_SRC})
            symbol_graph._SCAN_CACHE.clear()
            gfour, four_calls, _ = counting_build(four_base)
            four_fresh = sorted({
                site["test_id"] for site in gap_discovery.test_call_sites(four_base)
                if (site.get("module"), site.get("name")) == ("alpha", "two")
            })
            gfour_warm, four_warm_calls, _ = counting_build(four_base)
            four_ok = (
                gfour.pairs == [("alpha", "one")]
                and gfour.who_calls("alpha", "two") == []
                and gfour.caller_pairs("alpha", "two") == []
                and four_fresh == [
                    "tests.test_four.T.test_lambda",
                    "tests.test_four.T.test_nested",
                    "tests.test_four.T.test_ref",
                    "tests.test_four.T.test_string",
                ]
                and four_warm_calls == []
                and gfour_warm.who_calls("alpha", "two") == []
                and gfour_warm.who_calls("alpha", "one") == ["tests.test_four.T.test_plain"]
            )
            add("DOC-FOUR-KINDS-WHOCALLS-EMPTY",
                "Four-caller fixture still gives who_calls [] for nested def, lambda, reference-only, and embedded-string callers; full probe sites list all four",
                four_ok,
                f"cold pairs={gfour.pairs}; cold parse calls={len(four_calls)}; who_calls alpha.two={gfour.who_calls('alpha', 'two')}; "
                f"caller_pairs={gfour.caller_pairs('alpha', 'two')}; probe sites={four_fresh}; "
                f"warm calls={four_warm_calls}; warm who_calls alpha.one={gfour_warm.who_calls('alpha', 'one')}.")
            detail["FOUR_KINDS"] = {"pairs": gfour.pairs, "who_calls_two": gfour.who_calls("alpha", "two"),
                                    "caller_pairs": gfour.caller_pairs("alpha", "two"),
                                    "fresh_sites": four_fresh, "warm_calls": four_warm_calls}

            # ================= PRUNE: NESTED TREE UNDER OUTER TESTS =================
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            outer = make_base(root, "r97-nested-outer", {"test_outer.py": SIMPLE_TEST},
                              {"alpha.py": ALPHA_SRC})
            inner = outer / "tests" / "inner" / "naroth"
            (inner / "naroth_cli").mkdir(parents=True)
            (inner / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (inner / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (inner / "tests").mkdir()
            (inner / "tests" / "__init__.py").write_text("", encoding="utf-8")
            inner_test = inner / "tests" / "test_inner.py"
            inner_test.write_text(SIMPLE_TEST, encoding="utf-8")

            g_inner, inner_cold_calls, _ = counting_build(inner)
            inner_key = str(inner_test.resolve())
            inner_key_after_inner = inner_key in [k[0] for k in cache_entries()]
            g_outer, outer_cold_calls, _ = counting_build(outer)
            cache_names_after_outer = key_names_under(root / "r97-nested-outer")
            inner_key_after_outer = inner_key in keys_under(root / "r97-nested-outer")
            g_inner_warm, inner_warm_calls, _ = counting_build(inner)
            g_outer_warm, outer_warm_calls, _ = counting_build(outer)
            roots_map = {
                "outer": symbol_graph._SCAN_ROOT_BY_TREE.get(str(outer.resolve())),
                "inner": symbol_graph._SCAN_ROOT_BY_TREE.get(str(inner.resolve())),
                "expected_outer": str((outer / "tests").resolve()),
                "expected_inner": str((inner / "tests").resolve()),
            }
            nested_ok = (
                inner_key_after_inner and inner_key_after_outer
                and inner_cold_calls == ["test_inner.py"]
                and outer_cold_calls == ["test_outer.py"]
                and cache_names_after_outer == ["test_inner.py", "test_outer.py"]
                and inner_warm_calls == [] and outer_warm_calls == []
                and g_inner.who_calls("alpha", "one") == ["tests.test_inner.T.test_one"]
                and g_outer.who_calls("alpha", "one") == ["tests.test_outer.T.test_one"]
                and g_inner_warm.who_calls("alpha", "one") == ["tests.test_inner.T.test_one"]
                and len(g_outer.edges()) == 1
                and roots_map["outer"] == roots_map["expected_outer"]
                and roots_map["inner"] == roots_map["expected_inner"]
            )
            add("PRUNE-NESTED-TREE-UNDER-OUTER-TESTS",
                "A nested tree under outer/tests/inner/naroth keeps its live key and warm zero-parse build after the outer scan; outer cache holds only the two live keys",
                nested_ok,
                f"inner cold parses={[Path(c).name for c in inner_cold_calls]}; outer cold parses="
                f"{[Path(c).name for c in outer_cold_calls]}; inner key after inner={inner_key_after_inner}; "
                f"inner key after outer={inner_key_after_outer}; cache names after outer={cache_names_after_outer}; "
                f"inner warm parses={inner_warm_calls}; outer warm parses={outer_warm_calls}; "
                f"outer callers={g_outer.who_calls('alpha', 'one')}; inner callers={g_inner.who_calls('alpha', 'one')}; "
                f"scan root map={roots_map}.")
            detail["NESTED_UNDER_TESTS"] = {
                "cache_names_after_outer": cache_names_after_outer,
                "inner_key_after_outer": inner_key_after_outer,
                "inner_warm_calls": inner_warm_calls,
                "outer_warm_calls": outer_warm_calls,
                "scan_roots": roots_map,
            }

            # Build order: outer first, then inner, then outer again.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            ob = make_base(root, "r97-nested-order", {"test_outer.py": SIMPLE_TEST},
                           {"alpha.py": ALPHA_SRC})
            ib = ob / "tests" / "inner" / "naroth"
            (ib / "naroth_cli").mkdir(parents=True)
            (ib / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (ib / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (ib / "tests").mkdir()
            (ib / "tests" / "test_inner.py").write_text(SIMPLE_TEST, encoding="utf-8")
            ib_key = str((ib / "tests" / "test_inner.py").resolve())
            counting_build(ob)
            counting_build(ib)
            counting_build(ob)
            order_key_present = ib_key in keys_under(root / "r97-nested-order")
            order_warm_inner, order_inner_calls, _ = counting_build(ib)
            order_warm_outer, order_outer_calls, _ = counting_build(ob)
            order_ok = (
                order_key_present and order_inner_calls == [] and order_outer_calls == []
                and order_warm_inner.who_calls("alpha", "one") == ["tests.test_inner.T.test_one"]
                and order_warm_outer.who_calls("alpha", "one") == ["tests.test_outer.T.test_one"]
            )
            add("PRUNE-NESTED-OUTER-FIRST-INNER-LATER",
                "Building the outer tree before the nested tree, then scanning outer again, keeps the nested live key and both warm builds parse zero",
                order_ok,
                f"inner key present after outer-inner-outer={order_key_present}; inner warm parses={order_inner_calls}; "
                f"outer warm parses={order_outer_calls}; inner callers={order_warm_inner.who_calls('alpha', 'one')}; "
                f"outer callers={order_warm_outer.who_calls('alpha', 'one')}.")
            detail["NESTED_ORDER"] = {"key_present": order_key_present,
                                      "inner_warm_calls": order_inner_calls,
                                      "outer_warm_calls": order_outer_calls}

            # Sibling nested trees + two-level nesting.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            sib = make_base(root, "r97-nested-siblings", {"test_outer.py": SIMPLE_TEST},
                            {"alpha.py": ALPHA_SRC})
            deep = sib / "tests" / "a" / "b" / "naroth"
            (deep / "naroth_cli").mkdir(parents=True)
            (deep / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (deep / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (deep / "tests").mkdir()
            (deep / "tests" / "test_deep.py").write_text(SIMPLE_TEST, encoding="utf-8")
            sib2 = sib / "tests" / "inner2" / "naroth"
            (sib2 / "naroth_cli").mkdir(parents=True)
            (sib2 / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (sib2 / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (sib2 / "tests").mkdir()
            (sib2 / "tests" / "test_inner2.py").write_text(SIMPLE_TEST, encoding="utf-8")
            deep_key = str((deep / "tests" / "test_deep.py").resolve())
            sib2_key = str((sib2 / "tests" / "test_inner2.py").resolve())
            counting_build(deep)
            counting_build(sib2)
            counting_build(sib)
            siblings_ok = (
                deep_key in keys_under(root / "r97-nested-siblings")
                and sib2_key in keys_under(root / "r97-nested-siblings")
                and key_names_under(root / "r97-nested-siblings")
                == ["test_deep.py", "test_inner2.py", "test_outer.py"]
            )
            counting_build(deep)
            counting_build(sib2)
            deep_warm, deep_calls, _ = counting_build(deep)
            sib2_warm, sib2_calls, _ = counting_build(sib2)
            siblings_ok = (
                siblings_ok and deep_calls == [] and sib2_calls == []
                and deep_warm.who_calls("alpha", "one") == ["tests.test_deep.T.test_one"]
                and sib2_warm.who_calls("alpha", "one") == ["tests.test_inner2.T.test_one"]
            )
            add("PRUNE-NESTED-MULTIPLE-AND-DEEP",
                "Two nested trees (one two levels deep under outer tests) both keep their live keys and warm zero-parse builds after an outer scan",
                siblings_ok,
                f"cache names under fixture={key_names_under(root / 'r97-nested-siblings')}; "
                f"deep key present={deep_key in keys_under(root / 'r97-nested-siblings')}; "
                f"second inner key present={sib2_key in keys_under(root / 'r97-nested-siblings')}; "
                f"deep warm calls={deep_calls}; inner2 warm calls={sib2_calls}.")
            detail["NESTED_MULTIPLE"] = {"names": key_names_under(root / "r97-nested-siblings"),
                                         "deep_warm_calls": deep_calls,
                                         "inner2_warm_calls": sib2_calls}

            # Delete inner test: inner scan drops it, outer key stays; delete outer: outer drops, inner stays.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            del_outer = make_base(root, "r97-nested-delete", {"test_outer.py": SIMPLE_TEST},
                                  {"alpha.py": ALPHA_SRC})
            del_inner = del_outer / "tests" / "inner" / "naroth"
            (del_inner / "naroth_cli").mkdir(parents=True)
            (del_inner / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (del_inner / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (del_inner / "tests").mkdir()
            del_inner_test = del_inner / "tests" / "test_inner.py"
            del_inner_test.write_text(SIMPLE_TEST, encoding="utf-8")
            counting_build(del_inner)
            counting_build(del_outer)
            del_inner_test.unlink()
            del_inner_graph, del_inner_calls, _ = counting_build(del_inner)
            after_inner_del_names = key_names_under(root / "r97-nested-delete")
            outer_still_ok = str((del_outer / "tests" / "test_outer.py").resolve()) in keys_under(root / "r97-nested-delete")
            (del_outer / "tests" / "test_outer.py").unlink()
            del_outer_graph, del_outer_calls, _ = counting_build(del_outer)
            after_outer_del_names = key_names_under(root / "r97-nested-delete")
            final_cache_ok = (
                del_inner_graph.pairs == [] and del_outer_graph.pairs == []
                and after_inner_del_names == ["test_outer.py"]
                and after_outer_del_names == []
                and del_inner_calls == [] and del_outer_calls == []
                and outer_still_ok
            )
            add("PRUNE-NESTED-DELETES-ARE-OWNED",
                "Deleting the nested test drops only the nested direct-child key when the nested tree scans; deleting the outer test drops only the outer key; warm builds parse zero",
                final_cache_ok,
                f"after inner delete names={after_inner_del_names}; after outer delete names={after_outer_del_names}; "
                f"inner build parse calls={del_inner_calls}; outer build parse calls={del_outer_calls}; "
                f"inner pairs={del_inner_graph.pairs}; outer pairs={del_outer_graph.pairs}.")
            detail["NESTED_DELETES"] = {"after_inner_delete": after_inner_del_names,
                                        "after_outer_delete": after_outer_del_names,
                                        "inner_calls": del_inner_calls,
                                        "outer_calls": del_outer_calls}

            # ================= PRUNE: SYMLINK RETARGET BOTH WAYS =================
            def symlink_case(root_dir: Path, name: str, ext_a_files: dict[str, str],
                             ext_b_files: dict[str, str]):
                case_root = root_dir / name
                ext_a = case_root / "external-a"
                ext_b = case_root / "external-b"
                ext_a.mkdir(parents=True)
                ext_b.mkdir(parents=True)
                base = case_root / "naroth"
                (base / "naroth_cli").mkdir(parents=True)
                (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
                (base / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
                for file_name, text in ext_a_files.items():
                    (ext_a / file_name).write_text(text, encoding="utf-8")
                for file_name, text in ext_b_files.items():
                    (ext_b / file_name).write_text(text, encoding="utf-8")
                (base / "tests").symlink_to(ext_a, target_is_directory=True)
                return base, ext_a, ext_b

            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            ret_base, ret_a, ret_b = symlink_case(
                root, "r97-retarget", {"test_a.py": SIMPLE_TEST}, {"test_b.py": TEST_TWO},
            )
            g_a, calls_a, _ = counting_build(ret_base)
            keys_a_1 = key_names_under(ret_a)
            (ret_base / "tests").unlink()
            (ret_base / "tests").symlink_to(ret_b, target_is_directory=True)
            g_b, calls_b, _ = counting_build(ret_base)
            keys_a_2 = key_names_under(ret_a)
            keys_b_2 = key_names_under(ret_b)
            roots_after_b = symbol_graph._SCAN_ROOT_BY_TREE.get(str(ret_base.resolve()))
            g_b_warm, calls_b_warm, _ = counting_build(ret_base)
            (ret_base / "tests").unlink()
            (ret_base / "tests").symlink_to(ret_a, target_is_directory=True)
            g_a2, calls_a2, _ = counting_build(ret_base)
            keys_b_3 = key_names_under(ret_b)
            keys_a_3 = key_names_under(ret_a)
            g_a_warm, calls_a_warm, _ = counting_build(ret_base)
            retarget_ok = (
                g_a.pairs == [("alpha", "one")] and keys_a_1 == ["test_a.py"]
                and calls_a == ["test_a.py"]
                and g_a.who_calls("alpha", "one") == ["tests.test_a.T.test_one"]
                and g_b.pairs == [("alpha", "two")] and calls_b == ["test_b.py"]
                and keys_a_2 == [] and keys_b_2 == ["test_b.py"]
                and g_b.who_calls("alpha", "one") == []
                and g_b.who_calls("alpha", "two") == ["tests.test_b.T.test_two"]
                and roots_after_b == str(ret_b.resolve())
                and calls_b_warm == [] and g_b_warm.who_calls("alpha", "two") == ["tests.test_b.T.test_two"]
                and g_a2.pairs == [("alpha", "one")]
                and calls_a2 == ["test_a.py"]
                and keys_b_3 == [] and keys_a_3 == ["test_a.py"]
                and g_a2.who_calls("alpha", "two") == []
                and g_a2.who_calls("alpha", "one") == ["tests.test_a.T.test_one"]
                and calls_a_warm == [] and g_a_warm.who_calls("alpha", "one") == ["tests.test_a.T.test_one"]
            )
            add("PRUNE-SYMLINK-RETARGET-A-B-A",
                "Retargeting a tests symlink from external A to external B drops A's key and keeps only B's, then retargeting B back to A drops B's key and keeps only A's; warm builds at each step parse zero",
                retarget_ok,
                f"A keys={keys_a_1}; A build parse={[Path(c).name for c in calls_a]} pairs={g_a.pairs}; "
                f"after A->B: A keys={keys_a_2} B keys={keys_b_2} B parses={[Path(c).name for c in calls_b]} "
                f"pairs={g_b.pairs} callers_one={g_b.who_calls('alpha', 'one')} callers_two={g_b.who_calls('alpha', 'two')} "
                f"root={roots_after_b} warm_parses={calls_b_warm}; "
                f"after B->A: B keys={keys_b_3} A keys={keys_a_3} A parses={[Path(c).name for c in calls_a2]} "
                f"pairs={g_a2.pairs} callers_one={g_a2.who_calls('alpha', 'one')} warm_parses={calls_a_warm}.")
            detail["RETARGET_ABA"] = {
                "a_keys_1": keys_a_1, "a_keys_2": keys_a_2, "b_keys_2": keys_b_2,
                "b_keys_3": keys_b_3, "a_keys_3": keys_a_3,
                "roots_after_b": roots_after_b,
                "b_warm_calls": calls_b_warm, "a_warm_calls": calls_a_warm,
                "b_detail": g_b.pairs, "a2_detail": g_a2.pairs,
            }

            # Multi-key old root and same filename in both roots.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            ret_multi_base, ret_ma, ret_mb = symlink_case(
                root, "r97-retarget-multi",
                {"test_a1.py": SIMPLE_TEST, "test_a2.py": TEST_TWO},
                {"test_b1.py": SIMPLE_TEST, "test_a1.py": TEST_TWO},
            )
            counting_build(ret_multi_base)
            multi_keys_a = key_names_under(ret_ma)
            (ret_multi_base / "tests").unlink()
            (ret_multi_base / "tests").symlink_to(ret_mb, target_is_directory=True)
            g_mb, multi_calls_b, _ = counting_build(ret_multi_base)
            multi_keys_a_after = key_names_under(ret_ma)
            multi_keys_b_after = key_names_under(ret_mb)
            multi_ok = (
                multi_keys_a == ["test_a1.py", "test_a2.py"]
                and multi_keys_a_after == []
                and multi_keys_b_after == ["test_a1.py", "test_b1.py"]
                and sorted(Path(c).name for c in multi_calls_b) == ["test_a1.py", "test_b1.py"]
                and g_mb.who_calls("alpha", "one") == ["tests.test_b1.T.test_one"]
                and g_mb.who_calls("alpha", "two") == ["tests.test_a1.T.test_two"]
            )
            add("PRUNE-RETARGET-MULTI-AND-SAME-NAME",
                "Retargeting from an old root with two keys drops both; a same-named file in the new root gets its own new key and caller",
                multi_ok,
                f"old keys before={multi_keys_a}; old keys after={multi_keys_a_after}; "
                f"new keys after={multi_keys_b_after}; new parses={sorted(Path(c).name for c in multi_calls_b)}; "
                f"who_calls one={g_mb.who_calls('alpha', 'one')}; two={g_mb.who_calls('alpha', 'two')}.")
            detail["RETARGET_MULTI"] = {"old_before": multi_keys_a, "old_after": multi_keys_a_after,
                                        "new_after": multi_keys_b_after,
                                        "new_calls": sorted(Path(c).name for c in multi_calls_b)}

            # Missing target, then real dir, then symlink again.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            miss_root = root / "r97-retarget-missing"
            miss_ext = miss_root / "external-a"
            miss_ext.mkdir(parents=True)
            (miss_ext / "test_a.py").write_text(SIMPLE_TEST, encoding="utf-8")
            miss_base = miss_root / "naroth"
            (miss_base / "naroth_cli").mkdir(parents=True)
            (miss_base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (miss_base / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (miss_base / "tests").symlink_to(miss_ext, target_is_directory=True)
            counting_build(miss_base)
            miss_keys_a = key_names_under(miss_ext)
            missing_target = miss_root / "does-not-exist"
            (miss_base / "tests").unlink()
            (miss_base / "tests").symlink_to(missing_target, target_is_directory=True)
            g_missing, missing_calls, _ = counting_build(miss_base)
            miss_keys_a_after = key_names_under(miss_ext)
            (miss_base / "tests").unlink()
            (miss_base / "tests").mkdir()
            (miss_base / "tests" / "test_real.py").write_text(SIMPLE_TEST, encoding="utf-8")
            g_real, real_calls, _ = counting_build(miss_base)
            real_keys = key_names_under(miss_base / "tests")
            real_test_resolved = str((miss_base / "tests" / "test_real.py").resolve())
            (miss_base / "tests" / "test_real.py").unlink()
            (miss_base / "tests").rmdir()
            (miss_base / "tests").symlink_to(miss_ext, target_is_directory=True)
            g_back, back_calls, _ = counting_build(miss_base)
            back_keys = key_names_under(miss_ext)
            real_key_present_after_back = real_test_resolved in [
                k[0] for k in cache_entries()
            ]
            missing_ok = (
                miss_keys_a == ["test_a.py"]
                and g_missing.pairs == [] and missing_calls == []
                and miss_keys_a_after == []
                and g_real.pairs == [("alpha", "one")] and real_keys == ["test_real.py"]
                and g_back.pairs == [("alpha", "one")] and back_keys == ["test_a.py"]
                and not real_key_present_after_back
                and len(back_calls) == 1
            )
            add("PRUNE-RETARGET-MISSING-REAL-SYMLINK",
                "Retargeting to a missing directory drops the old key, a real tests directory adds its own key, and replacing it with the old symlink target drops the real key and restores the external key",
                missing_ok,
                f"A keys={miss_keys_a}; missing target pairs={g_missing.pairs} parses={missing_calls} A keys after={miss_keys_a_after}; "
                f"real dir pairs={g_real.pairs} parses={[Path(c).name for c in real_calls]} keys={real_keys}; "
                f"back to A pairs={g_back.pairs} parses={[Path(c).name for c in back_calls]} A keys={back_keys} "
                f"old real-dir key still present={real_key_present_after_back}.")
            detail["RETARGET_MISSING"] = {"a_keys": miss_keys_a, "a_after_missing": miss_keys_a_after,
                                          "real_keys": real_keys, "back_keys": back_keys,
                                          "old_real_key_present_after_back": real_key_present_after_back,
                                          "back_calls": len(back_calls)}

            # Two trees do not interfere with each other's map entry.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            one_root = root / "r97-two-trees-1"
            two_root = root / "r97-two-trees-2"
            one_ext_a = one_root / "ext-a"
            one_ext_b = one_root / "ext-b"
            two_ext = two_root / "ext"
            for path in (one_ext_a, one_ext_b, two_ext):
                path.mkdir(parents=True)
            (one_ext_a / "test_one_a.py").write_text(SIMPLE_TEST, encoding="utf-8")
            (one_ext_b / "test_one_b.py").write_text(TEST_TWO, encoding="utf-8")
            (two_ext / "test_two.py").write_text(SIMPLE_TEST, encoding="utf-8")
            one_base = one_root / "naroth"
            two_base = two_root / "naroth"
            for base_path in (one_base, two_base):
                (base_path / "naroth_cli").mkdir(parents=True)
                (base_path / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
                (base_path / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (one_base / "tests").symlink_to(one_ext_a, target_is_directory=True)
            (two_base / "tests").symlink_to(two_ext, target_is_directory=True)
            counting_build(one_base)
            counting_build(two_base)
            (one_base / "tests").unlink()
            (one_base / "tests").symlink_to(one_ext_b, target_is_directory=True)
            counting_build(one_base)
            two_warm, two_warm_calls, _ = counting_build(two_base)
            two_keys = key_names_under(two_ext)
            two_map = symbol_graph._SCAN_ROOT_BY_TREE.get(str(two_base.resolve()))
            one_map = symbol_graph._SCAN_ROOT_BY_TREE.get(str(one_base.resolve()))
            two_ok = (
                key_names_under(one_ext_a) == [] and key_names_under(one_ext_b) == ["test_one_b.py"]
                and two_keys == ["test_two.py"] and two_warm_calls == []
                and two_warm.who_calls("alpha", "one") == ["tests.test_two.T.test_one"]
                and two_map == str(two_ext.resolve()) and one_map == str(one_ext_b.resolve())
            )
            add("PRUNE-RETARGET-TWO-TREES-ISOLATED",
                "Retargeting one tree's tests symlink does not drop another tree's key and each tree's remembered root is tracked separately",
                two_ok,
                f"tree1 old keys={key_names_under(one_ext_a)} new keys={key_names_under(one_ext_b)} map={one_map}; "
                f"tree2 keys={two_keys} warm parses={two_warm_calls} map={two_map}.")
            detail["RETARGET_TWO_TREES"] = {"tree1_map": one_map, "tree2_map": two_map,
                                            "tree2_keys": two_keys, "tree2_warm": two_warm_calls}

            # Nested tree under old external root survives retarget by design, then its own scan prunes.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            old_ext_root = root / "r97-retarget-nested"
            old_ext = old_ext_root / "ext-a"
            new_ext = old_ext_root / "ext-b"
            old_ext.mkdir(parents=True)
            new_ext.mkdir(parents=True)
            (old_ext / "test_a.py").write_text(SIMPLE_TEST, encoding="utf-8")
            (new_ext / "test_b.py").write_text(TEST_TWO, encoding="utf-8")
            old_nested = old_ext / "inner" / "naroth"
            (old_nested / "naroth_cli").mkdir(parents=True)
            (old_nested / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (old_nested / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (old_nested / "tests").mkdir()
            old_nested_test = old_nested / "tests" / "test_nested.py"
            old_nested_test.write_text(SIMPLE_TEST, encoding="utf-8")
            nested_base = old_ext_root / "naroth"
            (nested_base / "naroth_cli").mkdir(parents=True)
            (nested_base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (nested_base / "naroth_cli" / "alpha.py").write_text(ALPHA_SRC, encoding="utf-8")
            (nested_base / "tests").symlink_to(old_ext, target_is_directory=True)
            counting_build(old_nested)
            counting_build(nested_base)
            (nested_base / "tests").unlink()
            (nested_base / "tests").symlink_to(new_ext, target_is_directory=True)
            counting_build(nested_base)
            nested_key_present = str(old_nested_test.resolve()) in keys_under(old_ext)
            nested_warm, nested_warm_calls, _ = counting_build(old_nested)
            nested_retarget_ok = (
                nested_key_present
                and key_names_under(old_ext) == ["test_nested.py"]
                and key_names_under(new_ext) == ["test_b.py"]
                and nested_warm_calls == []
                and nested_warm.who_calls("alpha", "one") == ["tests.test_nested.T.test_one"]
            )
            add("PRUNE-RETARGET-KEEPS-NESTED-TREE-UNDER-OLD-ROOT",
                "Retargeting the outer symlink keeps a deeper nested tree's live key under the old external root (direct-child ownership), and that nested tree still has a warm zero-parse build",
                nested_retarget_ok,
                f"old external direct keys={key_names_under(old_ext)} (expected only nested key); "
                f"new external keys={key_names_under(new_ext)}; nested warm parses={nested_warm_calls}; "
                f"nested callers={nested_warm.who_calls('alpha', 'one')}. Keys whose parent is the old resolved "
                f"root are dropped; a nested tree's key has a different parent and stays.")
            detail["RETARGET_NESTED"] = {
                "old_external_keys": key_names_under(old_ext),
                "new_external_keys": key_names_under(new_ext),
                "nested_warm_calls": nested_warm_calls,
            }

            # Residual edge: a deleted nested tree under an old external root leaves its stale key.
            shutil.rmtree(old_ext)
            counting_build(nested_base)  # symlink now points to new_ext; old_ext is gone
            stale_after_rmtree = [k[0] for k in cache_entries()
                                  if str(old_nested_test.resolve()) == k[0]]
            stale_present = bool(stale_after_rmtree)
            add("PRUNE-DELETED-OLD-NESTED-TREE-STALE-KEY",
                "Record whether a nested tree key under a deleted old external root stays in the cache after the outer retarget scan; direct-child ownership drops only keys whose parent is the old resolved root",
                not stale_present,
                f"after deleting {old_ext} and scanning the retargeted outer base, stale nested key present="
                f"{stale_present}; stale keys={stale_after_rmtree}. The cache is in-memory per run and the stale "
                f"key is never returned by a scan of any live tree; it would only be dropped by scanning the "
                f"nested tree, whose directory no longer exists.",
                outcome="LIMIT" if stale_present else "PASS")
            detail["STALE_DELETED_NESTED"] = {"stale_present": stale_present,
                                              "stale_keys": stale_after_rmtree}

            # R96 symlink delete through the symlink still prunes.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            del_sym_base, del_ext, _ = symlink_case(
                root, "r97-symlink-delete", {"test_a.py": SIMPLE_TEST}, {},
            )
            counting_build(del_sym_base)
            before_delete_keys = key_names_under(del_ext)
            (del_sym_base / "tests" / "test_a.py").unlink()
            g_symdel, symdel_calls, _ = counting_build(del_sym_base)
            symdel_ok = (
                before_delete_keys == ["test_a.py"]
                and key_names_under(del_ext) == []
                and symdel_calls == [] and g_symdel.pairs == [] and g_symdel.edges() == []
            )
            add("R96-SYMLINK-DELETE-STILL-PRUNES",
                "Round 96 behavior: deleting a test file through a symlinked tests directory drops its external key and the warm build parses zero",
                symdel_ok,
                f"keys before delete={before_delete_keys}; keys after delete={key_names_under(del_ext)}; "
                f"delete build parses={symdel_calls}; pairs={g_symdel.pairs}; edges={g_symdel.edges()}.")
            detail["SYMLINK_DELETE"] = {"before": before_delete_keys,
                                        "after": key_names_under(del_ext),
                                        "calls": symdel_calls}

            # R95/R94 large-tree regression.
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            base_ren = make_base(root, "r97-renames", {"test_r000.py": SIMPLE_TEST},
                                 {"alpha.py": ALPHA_SRC})
            g_ren_cold, ren_cold_calls, _ = counting_build(base_ren)
            current = "test_r000.py"
            ren_entries = []
            ren_caller_ok = True
            for number in range(1, 21):
                nxt = f"test_r{number:03d}.py"
                (base_ren / "tests" / current).rename(base_ren / "tests" / nxt)
                current = nxt
                g_ren, calls, _ = counting_build(base_ren)
                ren_entries.append(len(keys_under(root / "r97-renames")))
                if g_ren.who_calls("alpha", "one") != [f"tests.{Path(current).stem}.T.test_one"]:
                    ren_caller_ok = False
                if [Path(c).name for c in calls] != [current]:
                    ren_caller_ok = False
            g_ren_warm, ren_warm_calls, _ = counting_build(base_ren)
            final_keys = key_names_under(root / "r97-renames")
            ren_ok = (
                ren_cold_calls == ["test_r000.py"]
                and ren_entries == [1] * 20
                and final_keys == ["test_r020.py"]
                and ren_warm_calls == [] and ren_caller_ok
                and g_ren_warm.who_calls("alpha", "one") == ["tests.test_r020.T.test_one"]
            )
            add("PRUNE-20-RENAMES-KEEP-ONE",
                "20 renames with one live test file keep one cache entry at every step and a warm build parses zero",
                ren_ok,
                f"entries after each rename={ren_entries}; final keys={final_keys}; "
                f"warm parses={ren_warm_calls}; caller/parse correctness={ren_caller_ok}.")
            detail["RENAMES"] = {"entries": ren_entries, "final": final_keys,
                                 "warm": ren_warm_calls}

            base_300 = make_base(root, "r97-300", {}, {"alpha.py": ALPHA_SRC})
            for number in range(300):
                (base_300 / "tests" / f"test_m{number:04d}.py").write_text(SIMPLE_TEST, encoding="utf-8")
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            g300_cold, calls300_cold, t300_cold = counting_build(base_300)
            k300_cold = len(keys_under(root / "r97-300"))
            g300_warm, calls300_warm, t300_warm = counting_build(base_300)
            k300_warm = len(keys_under(root / "r97-300"))
            (base_300 / "tests" / "test_m0000.py").unlink()
            g300_del, calls300_del, t300_del = counting_build(base_300)
            k300_del = len(keys_under(root / "r97-300"))
            g300_after, calls300_after, _ = counting_build(base_300)
            ok_300 = (
                len(calls300_cold) == 300 and k300_cold == 300
                and calls300_warm == [] and k300_warm == 300
                and len(g300_warm.edges()) == 300
                and calls300_del == [] and k300_del == 299
                and calls300_after == [] and len(g300_after.edges()) == 299
            )
            add("PRUNE-300-FILES-WARM-THEN-DELETE",
                "300 test files: cold parses 300, warm parses zero, cache matches live count; deleting one leaves 299 and parses zero",
                ok_300,
                f"cold parses={len(calls300_cold)} cache={k300_cold} time={t300_cold:.3f}s; "
                f"warm parses={len(calls300_warm)} cache={k300_warm} time={t300_warm:.3f}s edges={len(g300_warm.edges())}; "
                f"delete build parses={len(calls300_del)} cache={k300_del} time={t300_del:.3f}s; "
                f"next warm parses={len(calls300_after)} edges={len(g300_after.edges())}.")
            detail["TREE_300"] = {"cold_calls": len(calls300_cold), "warm_calls": len(calls300_warm),
                                  "after_delete_cache": k300_del,
                                  "cold_seconds": t300_cold, "warm_seconds": t300_warm}

            base_2000 = make_base(root, "r97-2000", {}, {"alpha.py": ALPHA_SRC})
            for number in range(2000):
                (base_2000 / "tests" / f"test_m{number:04d}.py").write_text(SIMPLE_TEST, encoding="utf-8")
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            g2000_cold, calls2000_cold, t2000_cold = counting_build(base_2000)
            k2000_cold = len(keys_under(root / "r97-2000"))
            g2000_warm, calls2000_warm, t2000_warm = counting_build(base_2000)
            k2000_warm = len(keys_under(root / "r97-2000"))
            (base_2000 / "tests" / "test_m0000.py").unlink()
            g2000_del, calls2000_del, t2000_del = counting_build(base_2000)
            k2000_del = len(keys_under(root / "r97-2000"))
            ok_2000 = (
                len(calls2000_cold) == 2000 and k2000_cold == 2000
                and calls2000_warm == [] and k2000_warm == 2000
                and len(g2000_warm.edges()) == 2000
                and calls2000_del == [] and k2000_del == 1999
            )
            add("PRUNE-2000-FILES-WARM-THEN-DELETE",
                "2000 test files: cold parses 2000, warm parses zero, cache matches live count; deleting one leaves 1999 and parses zero",
                ok_2000,
                f"cold parses={len(calls2000_cold)} cache={k2000_cold} time={t2000_cold:.3f}s; "
                f"warm parses={len(calls2000_warm)} cache={k2000_warm} time={t2000_warm:.3f}s edges={len(g2000_warm.edges())}; "
                f"delete build parses={len(calls2000_del)} cache={k2000_del} time={t2000_del:.3f}s.")
            detail["TREE_2000"] = {"cold_calls": len(calls2000_cold), "warm_calls": len(calls2000_warm),
                                   "after_delete_cache": k2000_del,
                                   "cold_seconds": t2000_cold, "warm_seconds": t2000_warm}

            # ================= CALL GATE =================
            def gate_test_module(name: str, body: str) -> str:
                return (
                    "import time\n"
                    "import unittest\n"
                    "from pathlib import Path\n"
                    "from naroth_cli import alpha\n\n"
                    "def _mark():\n"
                    "    with Path(__file__).with_suffix('.ran').open('a', encoding='utf-8') as fh:\n"
                    "        fh.write('x')\n\n"
                    "class T(unittest.TestCase):\n"
                    f"    def test_{name}(self):\n"
                    "        _mark()\n"
                    + body
                )

            gate_base = make_base(root, "r97-gate", {
                "test_p1.py": gate_test_module(
                    "p1", "        self.assertEqual(alpha.one(), 1)\n",
                ),
                "test_p2.py": gate_test_module(
                    "p2",
                    "        self.assertEqual(alpha.one(), 1)\n"
                    "        self.assertEqual(alpha.one(), 1)\n",
                ),
                "test_fail.py": gate_test_module(
                    "fail", "        self.assertEqual(alpha.one(), 2)\n",
                ),
                "test_nocall.py": gate_test_module(
                    "nocall", "        self.assertIs(alpha.one, alpha.one)\n",
                ),
                "test_err.py": gate_test_module(
                    "err", "        raise RuntimeError('boom in caller test')\n",
                ),
                "test_wrapped.py": gate_test_module(
                    "wrapped_fail",
                    "        self.assertIsNone(getattr(alpha.one, '__wrapped__', None))\n"
                    "        self.assertEqual(alpha.one(), 1)\n",
                ),
                "test_hang.py": gate_test_module(
                    "hang", "        time.sleep(120)\n",
                ),
            }, {"alpha.py": ALPHA_SRC})
            p1 = "tests.test_p1.T.test_p1"
            p2 = "tests.test_p2.T.test_p2"
            fail = "tests.test_fail.T.test_fail"
            nocall = "tests.test_nocall.T.test_nocall"
            err = "tests.test_err.T.test_err"
            wrapped = "tests.test_wrapped.T.test_wrapped_fail"
            hang = "tests.test_hang.T.test_hang"
            real_targets = gap_discovery._run_unittest_targets
            real_count = gap_discovery._run_unittest_count

            def markers() -> dict[str, int]:
                return {
                    path.stem: path.stat().st_size
                    for path in (gate_base / "tests").glob("*.ran")
                }

            def delta_markers(before: dict[str, int]) -> dict[str, int]:
                after = markers()
                names = sorted(set(before) | set(after))
                return {name: after.get(name, 0) - before.get(name, 0) for name in names}

            # All callers run and are named: pass 1 call, fail, no call, pass 2 calls.
            before = markers()
            seen = []

            def recording_targets(base_arg, targets):
                seen.append(list(targets))
                return real_targets(base_arg, targets)

            with mock.patch.object(gap_discovery, "_run_unittest_targets",
                                   side_effect=recording_targets):
                open_all, detail_all = selfdev._call_count_gate(
                    gate_base, [p1, fail, nocall, p2], ("alpha", "one"),
                )
            deltas = delta_markers(before)
            all_named = all(detail_all.count(caller) >= 1
                            for caller in (p1, fail, nocall, p2))
            all_ok = (
                open_all is False
                and seen == [[p1], [fail], [nocall], [p2]]
                and all_named
                and f"is called by {p1} " in detail_all
                and f"is called by {p2} " in detail_all
                and f"{fail} ignored: did not pass" in detail_all
                and f"{nocall} ignored: the call-count wrapper saw no call" in detail_all
                and "1 counted call" in detail_all and "2 counted calls" in detail_all
                and "ignored: did not pass" in detail_all
                and "ignored: the call-count wrapper saw no call" in detail_all
                and "not reached" not in detail_all
                and deltas.get("test_p1") == 2 and deltas.get("test_p2") == 2
                and deltas.get("test_fail") == 1 and deltas.get("test_nocall") == 2
            )
            add("GATE-RUNS-EVERY-CALLER-AND-NAMES-ALL",
                "Gate runs every caller in order (pass, fail, no call, second pass), closes, names each caller once as counted pass or ignored with reason, and the no-call/fail callers really ran",
                all_ok,
                f"open={open_all}; seen targets={seen}; detail={detail_all!r}; "
                f"marker deltas={deltas}; each caller named={all_named}; markers=p1/p2=2 fail=1 nocall=2.")
            detail["GATE_ALL"] = {"open": open_all, "seen": seen, "detail": detail_all,
                                  "marker_deltas": deltas, "detail_len": len(detail_all)}

            # Pass first: old behavior stopped here; new behavior must still run later callers.
            before = markers()
            seen_pass_first = []

            def recording_targets_pass_first(base_arg, targets):
                seen_pass_first.append(list(targets))
                return real_targets(base_arg, targets)

            with mock.patch.object(gap_discovery, "_run_unittest_targets",
                                   side_effect=recording_targets_pass_first):
                open_pf, detail_pf = selfdev._call_count_gate(
                    gate_base, [p1, fail, nocall], ("alpha", "one"),
                )
            deltas_pf = delta_markers(before)
            pass_first_ok = (
                open_pf is False
                and seen_pass_first == [[p1], [fail], [nocall]]
                and all(detail_pf.count(caller) >= 1 for caller in (p1, fail, nocall))
                and f"is called by {p1} " in detail_pf
                and f"{fail} ignored: did not pass" in detail_pf
                and f"{nocall} ignored: the call-count wrapper saw no call" in detail_pf
                and "passes with 1 counted call" in detail_pf
                and "ignored: did not pass" in detail_pf
                and "ignored: the call-count wrapper saw no call" in detail_pf
                and "not reached" not in detail_pf
                and deltas_pf.get("test_fail", 0) >= 1
                and deltas_pf.get("test_nocall", 0) >= 1
            )
            add("GATE-PASS-FIRST-STILL-RUNS-AND-NAMES-REST",
                "When the counted passing caller comes first, the gate still runs the later failing and no-call callers and names both with their reasons",
                pass_first_ok,
                f"open={open_pf}; seen={seen_pass_first}; markers={deltas_pf}; detail={detail_pf!r}.")
            detail["GATE_PASS_FIRST"] = {"open": open_pf, "seen": seen_pass_first,
                                         "markers": deltas_pf, "detail": detail_pf}

            # No counted pass stays open; all ignored named in either order.
            before = markers()
            open_fne, detail_fne = selfdev._call_count_gate(
                gate_base, [fail, nocall, err], ("alpha", "one"),
            )
            open_enf, detail_enf = selfdev._call_count_gate(
                gate_base, [err, nocall, fail], ("alpha", "one"),
            )
            deltas_fne = delta_markers(before)
            no_pass_ok = (
                open_fne is True and open_enf is True
                and all(caller in detail_fne for caller in (fail, nocall, err))
                and all(caller in detail_enf for caller in (fail, nocall, err))
                and "passes with" not in detail_fne and "passes with" not in detail_enf
                and f"{fail} ignored: did not pass" in detail_fne
                and f"{nocall} ignored: the call-count wrapper saw no call" in detail_fne
                and f"{err} ignored: did not pass" in detail_fne
                and f"{fail} ignored: did not pass" in detail_enf
                and f"{nocall} ignored: the call-count wrapper saw no call" in detail_enf
                and f"{err} ignored: did not pass" in detail_enf
                and "saw no call" in detail_fne and "saw no call" in detail_enf
                and "ignored: did not pass" in detail_fne and "ignored: did not pass" in detail_enf
                and "not reached" not in detail_fne and "not reached" not in detail_enf
                and deltas_fne.get("test_err", 0) >= 1
            )
            add("GATE-NO-PASS-STAYS-OPEN-NAMES-ALL",
                "With only failing, no-call, and error callers (both orders), the gap stays open and all three are named as ignored with reasons",
                no_pass_ok,
                f"[fail,nocall,err] open={open_fne} detail={detail_fne!r}; "
                f"[err,nocall,fail] open={open_enf} detail={detail_enf!r}; markers={deltas_fne}.")
            detail["GATE_NO_PASS"] = {"fne": [open_fne, detail_fne],
                                      "enf": [open_enf, detail_enf], "markers": deltas_fne}

            # Pass after ignored callers: closes and names both counted passes and both ignored.
            seen_mid = []

            def recording_targets_mid(base_arg, targets):
                seen_mid.append(list(targets))
                return real_targets(base_arg, targets)

            with mock.patch.object(gap_discovery, "_run_unittest_targets",
                                   side_effect=recording_targets_mid):
                open_mid, detail_mid = selfdev._call_count_gate(
                    gate_base, [fail, p1, nocall, p2], ("alpha", "one"),
                )
            mid_ok = (
                open_mid is False and seen_mid == [[fail], [p1], [nocall], [p2]]
                and all(detail_mid.count(caller) >= 1 for caller in (fail, p1, nocall, p2))
                and f"{fail} ignored: did not pass" in detail_mid
                and f"is called by {p1} " in detail_mid
                and f"{nocall} ignored: the call-count wrapper saw no call" in detail_mid
                and f"is called by {p2} " in detail_mid
                and "1 counted call" in detail_mid and "2 counted calls" in detail_mid
                and "ignored: did not pass" in detail_mid
                and "ignored: the call-count wrapper saw no call" in detail_mid
                and "not reached" not in detail_mid
            )
            add("GATE-PASS-AFTER-IGNORED-CLOSES-NAMES-ALL",
                "With ignored callers before, between, and after two counted passing callers, the gate closes and names all four callers",
                mid_ok,
                f"open={open_mid}; seen={seen_mid}; detail={detail_mid!r}.")
            detail["GATE_MID"] = {"open": open_mid, "seen": seen_mid, "detail": detail_mid}

            # Wrapped-fail caller: normal pass, count wrapper fails; keep open when alone with others.
            before = markers()
            open_wrap, detail_wrap = selfdev._call_count_gate(
                gate_base, [wrapped, fail, nocall], ("alpha", "one"),
            )
            deltas_wrap = delta_markers(before)
            wrap_ok = (
                open_wrap is True
                and all(caller in detail_wrap for caller in (wrapped, fail, nocall))
                and "ignored" in detail_wrap
                and "not reached" not in detail_wrap
                and deltas_wrap.get("test_wrapped", 0) >= 2
                and deltas_wrap.get("test_fail", 0) >= 1
                and deltas_wrap.get("test_nocall", 0) >= 1
            )
            add("GATE-WRAPPED-FAIL-IGNORED-CONTINUES",
                "A caller that passes normally but fails under the call-count wrapper is ignored with a reason, and later callers still run and are named",
                wrap_ok,
                f"open={open_wrap}; detail={detail_wrap!r}; marker deltas={deltas_wrap}.")
            detail["GATE_WRAPPED"] = {"open": open_wrap, "detail": detail_wrap,
                                      "markers": deltas_wrap}

            # Hard error with no counted pass: first caller ignored hard error, rest not reached.
            hard_a, hard_b, hard_c, hard_d = (
                "tests.test_a.T.test_a", "tests.test_b.T.test_b",
                "tests.test_c.T.test_c", "tests.test_d.T.test_d",
            )
            hard_seen = []

            def hard_boom(base_arg, targets):
                hard_seen.append(list(targets))
                raise RuntimeError("hard boom")

            with mock.patch.object(gap_discovery, "_run_unittest_targets",
                                   side_effect=hard_boom):
                open_hard, detail_hard = selfdev._call_count_gate(
                    gate_base, [hard_a, hard_b, hard_c, hard_d], ("alpha", "one"),
                )
            tail_hard = detail_hard.split(hard_b, 1)[1] if hard_b in detail_hard else ""
            hard_ok = (
                open_hard is True and hard_seen == [[hard_a]]
                and hard_a in detail_hard
                and "ignored: hard error: hard boom" in detail_hard
                and all(caller in detail_hard for caller in (hard_b, hard_c, hard_d))
                and all(f"{caller} not reached: hard error stopped the call-count run" in detail_hard
                        for caller in (hard_b, hard_c, hard_d))
                and "ignored" not in tail_hard
            )
            add("GATE-HARD-ERROR-NO-PASS-NAMES-NOT-REACHED",
                "A hard error on the first caller keeps the gap open, names that caller as ignored with the hard error, and names every later caller as not reached",
                hard_ok,
                f"open={open_hard}; calls={hard_seen}; detail={detail_hard!r}; "
                f"tail_after_first_not_reached_has_ignored={'ignored' in tail_hard}.")
            detail["GATE_HARD"] = {"open": open_hard, "calls": hard_seen, "detail": detail_hard}

            # Hard error after a counted pass: still closes, names hard error and not reached.
            after_pass_seen = []

            def hard_after_pass(base_arg, targets):
                after_pass_seen.append(list(targets))
                if targets == [p1]:
                    return real_targets(base_arg, targets)
                raise RuntimeError("hard boom after pass")

            with mock.patch.object(gap_discovery, "_run_unittest_targets",
                                   side_effect=hard_after_pass):
                open_hap, detail_hap = selfdev._call_count_gate(
                    gate_base, [p1, hard_b, hard_c], ("alpha", "one"),
                )
            hap_ok = (
                open_hap is False and after_pass_seen == [[p1], [hard_b]]
                and p1 in detail_hap and "passes with 1 counted call" in detail_hap
                and hard_b in detail_hap and "ignored: hard error: hard boom after pass" in detail_hap
                and hard_c in detail_hap
                and f"{hard_c} not reached: hard error stopped the call-count run" in detail_hap
            )
            add("GATE-HARD-ERROR-AFTER-PASS-CLOSES-NAMES-REST",
                "A hard error after a counted pass still closes the gap and names the counted pass, the hard-error caller, and the later caller as not reached",
                hap_ok,
                f"open={open_hap}; calls={after_pass_seen}; detail={detail_hap!r}.")
            detail["GATE_HARD_AFTER_PASS"] = {"open": open_hap, "calls": after_pass_seen,
                                              "detail": detail_hap}

            # Hard error inside the count wrapper is caught and named.
            count_seen = []

            def count_boom(base_arg, targets, module_name, function_name):
                count_seen.append(list(targets))
                raise RuntimeError("count boom")

            target_seen_count_boom = []

            def recording_targets_count_boom(base_arg, targets):
                target_seen_count_boom.append(list(targets))
                return real_targets(base_arg, targets)

            with mock.patch.object(gap_discovery, "_run_unittest_targets",
                                   side_effect=recording_targets_count_boom), \
                 mock.patch.object(gap_discovery, "_run_unittest_count",
                                   side_effect=count_boom):
                open_cb, detail_cb = selfdev._call_count_gate(
                    gate_base, [p1, p2], ("alpha", "one"),
                )
            cb_ok = (
                open_cb is True and target_seen_count_boom == [[p1]]
                and count_seen == [[p1]]
                and p1 in detail_cb
                and "ignored: hard error: count boom" in detail_cb
                and p2 in detail_cb
                and f"{p2} not reached: hard error stopped the call-count run" in detail_cb
            )
            add("GATE-HARD-ERROR-IN-COUNT-WRAPPER",
                "A hard error raised by the call-count wrapper is caught, names the caller as ignored with the error, and names later callers as not reached",
                cb_ok,
                f"open={open_cb}; target calls={target_seen_count_boom}; count calls={count_seen}; "
                f"detail={detail_cb!r}.")
            detail["GATE_COUNT_ERROR"] = {"open": open_cb, "targets": target_seen_count_boom,
                                          "count": count_seen, "detail": detail_cb}

            # Invalid, empty, and duplicate callers.
            open_empty, detail_empty = selfdev._call_count_gate(gate_base, [], ("alpha", "one"))
            open_blanks, detail_blanks = selfdev._call_count_gate(
                gate_base, [None, ""], ("alpha", "one"),
            )
            invalid = "tests.no_such_module.T.test_x"
            open_inv, detail_inv = selfdev._call_count_gate(
                gate_base, [invalid], ("alpha", "one"),
            )
            open_inv_real, detail_inv_real = selfdev._call_count_gate(
                gate_base, [invalid, p1], ("alpha", "one"),
            )
            open_dup, detail_dup = selfdev._call_count_gate(
                gate_base, [p1, p1], ("alpha", "one"),
            )
            edge_gate_ok = (
                open_empty is True and detail_empty == "no unittest caller was found"
                and open_blanks is True and detail_blanks == "no unittest caller was found"
                and open_inv is True and invalid in detail_inv
                and "ignored: did not pass" in detail_inv
                and open_inv_real is False and invalid in detail_inv_real
                and p1 in detail_inv_real and "1 counted call" in detail_inv_real
                and open_dup is False
                and detail_dup.count(f"is called by {p1} ") == 2
            )
            add("GATE-EMPTY-INVALID-DUPLICATE-CALLERS",
                "Empty and blank caller lists stay open with the no-caller detail; invalid caller ids are ignored and named; duplicate counted callers close and are both named",
                edge_gate_ok,
                f"empty={[open_empty, detail_empty]}; blanks={[open_blanks, detail_blanks]}; "
                f"invalid only={[open_inv, detail_inv]}; invalid+p1={[open_inv_real, detail_inv_real]}; "
                f"duplicate={[open_dup, detail_dup]}.")
            detail["GATE_EDGES"] = {"empty": [open_empty, detail_empty],
                                    "blanks": [open_blanks, detail_blanks],
                                    "invalid": [open_inv, detail_inv],
                                    "invalid_real": [open_inv_real, detail_inv_real],
                                    "duplicate": [open_dup, detail_dup]}

            # Clip 600: source hits, long direct detail, and formatter clip.
            selfdev_src = (TARGET / "naroth" / "naroth_cli" / "selfdev.py").read_text(encoding="utf-8")
            clip_600_hits = selfdev_src.count("call_count_detail, 600")
            fmt_600_hits = selfdev_src.count("_clean_text(data.get('call_count_detail'), 600)")
            fake_callers = [f"tests.test_m{i:02d}.T.test_x" for i in range(12)]
            with mock.patch.object(
                gap_discovery, "_run_unittest_targets",
                return_value=(False, "x" * 80),
            ):
                open_long, detail_long = selfdev._call_count_gate(
                    gate_base, fake_callers, ("alpha", "one"),
                )
            clipped_long = selfdev._clean_text(detail_long, 600)
            long_result = {
                "status": "gap_remains", "gap": "g", "strategy": "s",
                "error": "e", "call_count_detail": detail_long,
                "known_gaps": [], "known": [], "callers": fake_callers,
            }
            rendered_long = selfdev.format_self_develop(long_result, "Smart")
            formatter_has_clipped = (
                clipped_long in rendered_long and detail_long[:601] not in rendered_long
            )
            clip_ok = (
                open_long is True and len(detail_long) > 600
                and clip_600_hits == 1 and fmt_600_hits == 1
                and len(clipped_long) == 600 and clipped_long.endswith("...")
                and formatter_has_clipped
            )
            add("CALL-COUNT-DETAIL-CLIP-600",
                "call_count_detail is clipped to 600 characters in the self_develop result and in format_self_develop; a long multi-caller detail clips to 600 and ends with ellipsis",
                clip_ok,
                f"source clip hits={clip_600_hits} format hits={fmt_600_hits}; long detail length={len(detail_long)}; "
                f"clipped length={len(clipped_long)} ends_with_ellipsis={clipped_long.endswith('...')}; "
                f"formatter contains clipped={formatter_has_clipped}.")
            detail["CLIP_600"] = {"source_hits": clip_600_hits, "format_hits": fmt_600_hits,
                                  "long_len": len(detail_long), "clipped_len": len(clipped_long),
                                  "formatter_clipped": formatter_has_clipped}

            # Hang: one caller sleeps 120s; the 60s probe timeout ignores it and the next caller runs.
            before = markers()
            t0 = time.perf_counter()
            open_hang, detail_hang = selfdev._call_count_gate(
                gate_base, [hang, p1], ("alpha", "one"),
            )
            hang_seconds = time.perf_counter() - t0
            deltas_hang = delta_markers(before)
            hang_ok = (
                open_hang is False
                and 59 <= hang_seconds <= 110
                and hang in detail_hang and "ignored: did not pass" in detail_hang
                and ("timed out" in detail_hang.lower() or "timeout" in detail_hang.lower())
                and p1 in detail_hang and "passes with 1 counted call" in detail_hang
                and "not reached" not in detail_hang
                and deltas_hang.get("test_hang", 0) >= 1
                and deltas_hang.get("test_p1", 0) >= 1
            )
            add("GATE-HANG-TIMEOUT-IGNORED-NEXT-RUNS",
                "A hanging caller times out at the 60s probe limit, is ignored and named with the timeout reason, and the next counted caller still runs and closes the gap",
                hang_ok,
                f"open={open_hang}; seconds={hang_seconds:.2f}; markers={deltas_hang}; detail={detail_hang!r}.")
            detail["GATE_HANG"] = {"open": open_hang, "seconds": hang_seconds,
                                   "markers": deltas_hang, "detail": detail_hang}

            # ================= FULL-TREE SELFDEV REGRESSION =================
            copy_full = make_full_copy(root, "r97-full-tree-run")
            base_full = copy_full / "naroth"
            symbol_graph._SCAN_CACHE.clear()
            symbol_graph._SCAN_ROOT_BY_TREE.clear()
            gfull, full_cold_calls, full_cold_time = counting_build(base_full)
            full_callers = gfull.who_calls("theme", "_fg")
            full_fresh_callers = sorted({
                site["test_id"] for site in gap_discovery.test_call_sites(base_full)
                if site.get("module") == "theme" and site.get("name") == "_fg"
            })
            full_fixture_callers = [c for c in full_callers if "test_naroth_cli" in c]
            gfull_warm, full_warm_calls, full_warm_time = counting_build(base_full)
            real_callers = [c for c in full_callers if "test_round95_theme_fg" in c]
            # Repair theme._fg to passing state before running the gate.
            theme_full_path = base_full / "naroth_cli" / "theme.py"
            theme_full_text = theme_full_path.read_text(encoding="utf-8")
            theme_full_path.write_text(
                theme_full_text.replace(
                    "return prefix - f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"",
                    "return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"",
                    1,
                ),
                encoding="utf-8",
            )
            t0 = time.perf_counter()
            gate_full_open, gate_full_detail = selfdev._call_count_gate(
                base_full, full_callers, ("theme", "_fg"),
            )
            gate_full_seconds = time.perf_counter() - t0
            fixture_ok, fixture_output = gap_discovery._run_unittest_targets(
                base_full, full_fixture_callers,
            )
            fixture_failure_tail = "\n".join((fixture_output or "").splitlines()[-12:])
            t0 = time.perf_counter()
            gate_real_open, gate_real_detail = selfdev._call_count_gate(
                base_full, real_callers, ("theme", "_fg"),
            )
            gate_real_seconds = time.perf_counter() - t0

            copy_full_run = make_full_copy(root, "r97-full-tree-run2")
            base_full_run = copy_full_run / "naroth"
            home_full = root / "r97-full-tree-home"
            home_full.mkdir()
            t0 = time.perf_counter()
            result_full = selfdev.self_develop(
                naroth_dir=base_full_run, home=home_full, level="Smart",
            )
            full_run_seconds = time.perf_counter() - t0
            runs_full = sorted((copy_full_run / ".git" / "naroth-runs").iterdir())
            report_full = json.loads(
                (runs_full[-1] / "report.json").read_text(encoding="utf-8")
            )
            planner_full = report_full.get("planner") or {}
            rows_full = dict(theme.step_rows(report_full))
            rendered_full = theme.render_task_report(
                report_full, level=report_full.get("level") or "Smart",
                color=False, width=80,
            )
            full_detail_text = str(result_full.get("call_count_detail") or "")
            full_callers_result = list(result_full.get("callers") or [])
            full_run_ok = (
                result_full.get("status") == "passed_unverified"
                and result_full.get("real_pass") is True
                and result_full.get("gap_closed") is True
                and result_full.get("applied") is True
                and result_full.get("changed_files") == ["naroth/naroth_cli/theme.py"]
                and len(full_callers) == 2
                and set(full_callers) == set(full_fresh_callers)
                and len(real_callers) == 1 and len(full_fixture_callers) >= 1
                and set(full_callers_result) == set(full_callers)
                and gate_full_open is False and gate_real_open is False
                and fixture_ok is False
                and all(caller in gate_full_detail for caller in full_callers)
                and "ignored" in gate_full_detail and "did not pass" in gate_full_detail
                and "2 counted calls" in gate_full_detail
                and "not reached" not in gate_full_detail
                and len(full_detail_text) <= 600
                and real_callers[0] in full_detail_text
                and "2 counted calls" in full_detail_text
                and all(caller in full_detail_text for caller in full_fixture_callers)
                and "ignored" in full_detail_text and "did not pass" in full_detail_text
                and "not reached" not in full_detail_text
                and planner_full.get("step_cap") == 4
                and all(caller in (rows_full.get("plan") or "") for caller in full_callers)
                and "step cap=4" in (rows_full.get("plan") or "")
                and "Tests reported success, but this run is not verified." in str(result_full.get("error") or "")
                and "test_naroth_cli.py" in fixture_failure_tail
                and "repo-clip-nonpositive-limit" in fixture_failure_tail
            )
            add("FULL-TREE-SELFDEV-STILL-CLOSES-ALL-NAMED",
                "Full clean-repo copy self_develop closes via the real counted caller, names the failing fixture caller as ignored, keeps the 600-char clip and 4-step cap, and stays passed_unverified",
                full_run_ok,
                f"full callers={full_callers} fresh={full_fresh_callers}; cold parses={len(full_cold_calls)} "
                f"time={full_cold_time:.3f}s; warm parses={full_warm_calls} time={full_warm_time:.3f}s; "
                f"gate all callers open={gate_full_open} time={gate_full_seconds:.2f}s detail={gate_full_detail!r}; "
                f"gate real only open={gate_real_open} time={gate_real_seconds:.2f}s; fixture alone passes={fixture_ok} "
                f"tail={fixture_failure_tail!r}; result status={result_full.get('status')} "
                f"real_pass/gap_closed/applied={result_full.get('real_pass')}/{result_full.get('gap_closed')}/"
                f"{result_full.get('applied')} changed={result_full.get('changed_files')} "
                f"error={result_full.get('error')!r} detail={full_detail_text!r} len={len(full_detail_text)} "
                f"seconds={full_run_seconds:.2f}s planner callers={planner_full.get('callers')} "
                f"step_cap={planner_full.get('step_cap')} steps={planner_full.get('steps')} "
                f"plan_row={rows_full.get('plan', '')!r}.")
            detail["FULL_TREE"] = {
                "full_callers": full_callers,
                "fresh_callers": full_fresh_callers,
                "callers_result": full_callers_result,
                "cold_parse_calls": len(full_cold_calls),
                "cold_seconds": full_cold_time,
                "warm_calls": full_warm_calls,
                "warm_seconds": full_warm_time,
                "gate_full_open": gate_full_open,
                "gate_full_detail": gate_full_detail,
                "gate_full_seconds": gate_full_seconds,
                "gate_real_open": gate_real_open,
                "gate_real_detail": gate_real_detail,
                "gate_real_seconds": gate_real_seconds,
                "fixture_test_passed": fixture_ok,
                "fixture_failure_tail": fixture_failure_tail,
                "full_run_seconds": full_run_seconds,
                "detail_len": len(full_detail_text),
                "result": {k: result_full.get(k) for k in (
                    "status", "gap", "strategy", "callers", "real_pass", "gap_closed",
                    "applied", "changed_files", "error", "probe_detail",
                    "call_count_detail", "recorded_skills",
                )},
                "planner": {k: planner_full.get(k) for k in (
                    "callers", "step_cap", "steps", "attempts", "strategy", "status",
                )},
                "plan_row": rows_full.get("plan", ""),
                "rendered": rendered_full,
                "report": report_full,
            }

            # ================= IMPORTS / NETWORK / CLEAN =================
            product_imports = {}
            imports_ok = True
            local_names = {p.stem for p in (TARGET / "naroth" / "naroth_cli").glob("*.py")}
            for rel in (
                "naroth/naroth_cli/selfdev.py",
                "naroth/naroth_cli/symbol_graph.py",
                "naroth/tests/cli_phase2_round97_tests.py",
            ):
                text = (TARGET / rel).read_text(encoding="utf-8")
                names = set()
                for node in ast.walk(ast.parse(text)):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            names.add(alias.name.split(".")[0])
                    elif isinstance(node, ast.ImportFrom):
                        if node.level:
                            continue
                        if node.module:
                            names.add(node.module.split(".")[0])
                names.discard("__future__")
                product_imports[rel] = sorted(names)
                for name in names:
                    if (name not in ALLOWED_STDLIB and name not in ("naroth_cli", "tests", "builtins")
                            and name not in local_names):
                        imports_ok = False
            diff_text = git(["diff", f"{PARENT_HEAD}..{head}", "--",
                             "naroth/naroth_cli/selfdev.py", "naroth/naroth_cli/symbol_graph.py",
                             "naroth/tests/cli_phase2_round97_tests.py"])
            added_text = "\n".join(line for line in diff_text.splitlines()
                                   if line.startswith("+") and not line.startswith("+++"))
            net_re = re.compile(r"\b(requests|urllib|httpx|socket|curl|ollama|openai|https?://)\b", re.I)
            secret_re = re.compile(
                r"(sk-[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{12,}|BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{10,})"
            )
            product_net_hits = sorted(set(net_re.findall(added_text)))
            secret_hits = sorted(set(secret_re.findall(added_text)))
            final_status = git(["status", "--porcelain"]).strip()
            clean_ok = (
                imports_ok and not product_net_hits and not secret_hits and final_status == ""
            )
            add("H3-IMPORTS-NETWORK-CLEAN",
                "Changed product and new test modules use only stdlib/local imports; added lines have no network, Ollama, or secret tokens; the worktree stays clean",
                clean_ok,
                f"imports_ok={imports_ok}; imports={product_imports}; "
                f"added-line network tokens={product_net_hits}; secret hits={secret_hits}; "
                f"final status={final_status!r}.")
            detail["H3"] = {"imports_ok": imports_ok, "product_imports": product_imports,
                            "product_net_hits": product_net_hits, "secret_hits": secret_hits,
                            "status": final_status}
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    failed = [c["id"] for c in checks if not c["passed"] and c["outcome"] != "LIMIT"]
    limits = [c["id"] for c in checks if c["outcome"] == "LIMIT"]
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "parent_head": parent,
        "expected_parent": PARENT_HEAD,
        "passed": not failed,
        "failed": failed,
        "limits": limits,
        "counts": {
            "total": len(checks),
            "pass": sum(1 for c in checks if c["outcome"] == "PASS"),
            "fail": sum(1 for c in checks if c["outcome"] == "FAIL"),
            "limit": sum(1 for c in checks if c["outcome"] == "LIMIT"),
        },
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round97_attacks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], "FAILED", failed,
          "LIMITS", limits, "COUNTS", payload["counts"], flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
