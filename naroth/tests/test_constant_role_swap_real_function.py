import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))

from naroth_cli import discovery_context, native_planner


class TestConstantRoleSwapRealFunction(unittest.TestCase):
    def _make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        shutil.copytree(NAROTH_DIR / "naroth_cli", repo / "naroth_cli")
        for _m in ("code_gate69.py", "project_structure.py", "synthesis65.py"):
            shutil.copy(NAROTH_DIR / _m, repo / _m)
        gd = repo / "naroth_cli" / "gap_discovery.py"
        text = gd.read_text(encoding="utf-8")
        text = text.replace("    if info.st_size > MAX_ABSTENTION_BYTES:\n",
                            "    if info.st_size > MAX_ABSTENTION_LINES:\n")
        gd.write_text(text, encoding="utf-8")
        (repo / ".naroth.json").write_text(
            json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"]}) + "\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=str(repo), check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-m", "initial"], cwd=str(repo), check=True, capture_output=True)
        lines = ['{"task": "do thing %d", "files": ["a.py"]}' % i for i in range(300)]
        (repo / "data.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        test = (
            "import unittest\n"
            "from pathlib import Path\n"
            "from naroth_cli.gap_discovery import _read_abstention_rows\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_read_abstention_rows_accepts_oversized_file(self):\n"
            "        rows = _read_abstention_rows(Path('data.jsonl'))\n"
            "        self.assertTrue(len(rows) > 0, 'expected rows, got %d' % len(rows))\n"
        )
        (repo / "test_gap.py").write_text(test, encoding="utf-8")
        return repo

    def test_constant_role_swap_gap_shape(self):
        repo = self._make_repo()
        tc = ["python3", "-B", "-m", "unittest", "-q"]
        proc = subprocess.run(tc, cwd=str(repo), capture_output=True, text=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        ctx = discovery_context.parse_failing_test_context(proc.stdout + proc.stderr, str(repo))
        self.assertIsNotNone(ctx)
        res = native_planner.plan(
            repo, "naroth_cli.gap_discovery._read_abstention_rows", step_budget=8, retry_budget=1,
            test_command=tc, test_failure_context=ctx, plan_deadline=300,
        )
        self.assertEqual(res.get("status"), "planned", res.get("summary"))
        self.assertEqual(res.get("strategy"), "constant-role-swap")
        edits = (res.get("plan") or {}).get("edits") or []
        self.assertEqual(len(edits), 1)
        old = edits[0]["old"]
        new = edits[0]["new"]
        self.assertEqual(new, old.replace("MAX_ABSTENTION_LINES", "MAX_ABSTENTION_BYTES"))


if __name__ == "__main__":
    unittest.main()
