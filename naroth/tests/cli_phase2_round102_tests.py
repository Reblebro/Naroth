"""Round 102 tests: repo_answers split stays inside the project_structure node limit."""
from __future__ import annotations

import ast
import shutil

from tests.cli_memory_fixtures import NAROTH_DIR
from tests.cli_phase2_round101_tests import R101Mixin


class R102Mixin(R101Mixin):
    def test_round102_project_structure_accepts_repo_answers_modules(self):
        import project_structure

        package = NAROTH_DIR / "naroth_cli"
        sources = [package / "repo_answers.py"]
        sources += [
            package / name for name in ("repo_scan.py", "repo_format.py")
            if (package / name).exists()
        ]
        tree = self.root / "r102-repo-answers-tree" / "naroth_cli"
        tree.mkdir(parents=True)
        paths = []
        for source in sources:
            target = tree / source.name
            shutil.copy2(source, target)
            paths.append(target)
        self.assertTrue(paths)
        report = project_structure.report(paths)
        rows = {row["name"]: row for row in report["files"]}
        for row in report["files"]:
            self.assertEqual(
                row["status"], "ok",
                f"{row['name']}: {row.get('message')}",
            )
        self.assertEqual(report["totals"]["parsed"], len(paths))
        for name in ("repo_answers.py", "repo_scan.py", "repo_format.py"):
            self.assertIn(name, rows)
            nodes = sum(
                1 for _ in ast.walk(
                    ast.parse((tree / name).read_text(encoding="utf-8"))
                )
            )
            self.assertLessEqual(nodes, project_structure.MAX_NODES)
