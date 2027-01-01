import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NAROTH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NAROTH_DIR))
BIN = Path("/workspace/chats/147123c55f72b1ba486b61d2/bin/naroth")

class TestAppliedTest(unittest.TestCase):
    def _make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (repo / "test_calc.py").write_text(
            "import unittest\nfrom calc import add\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n",
            encoding="utf-8",
        )
        (repo / ".naroth.json").write_text(
            json.dumps({"test": ["python3", "-m", "unittest", "-q"]}) + "\n",
            encoding="utf-8",
        )
        import subprocess as sp
        sp.run(["git", "init"], cwd=str(repo), capture_output=True)
        sp.run(["git", "add", "."], cwd=str(repo), capture_output=True)
        sp.run(["git", "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-m", "init"],
               cwd=str(repo), capture_output=True)
        plan = Path(temp.name) / "plan.json"
        plan.write_text(json.dumps({
            "goal": "fix add",
            "edits": [{"path": "calc.py", "old": "return a - b", "new": "return a + b"}],
        }), encoding="utf-8")
        return repo, plan

    def test_applied_repo_test_runs_and_is_recorded(self):
        repo, plan = self._make_repo()
        proc = subprocess.run(
            [str(BIN), "run", "--repo", str(repo), "--task-file", str(plan),
             "--allow-tests", "--apply-patch", "--json"],
            capture_output=True, text=True, env={**os.environ, "NAROTH_DISABLE_ISOLATION": "1"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertIn("applied_test", report["tests"])
        self.assertIn(report["tests"]["applied_test"].get("status"), ("passed_unverified", "passed_verified"))
        # target repo now has the fix
        self.assertIn("return a + b", (repo / "calc.py").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()