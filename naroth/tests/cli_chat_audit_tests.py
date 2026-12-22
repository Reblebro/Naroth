"""Chat-mode voice tests for missing config and missing file questions."""
from naroth_cli import levels, repo as repo_mod, repo_answers, voice


class CliChatAuditTestsMixin:
    def test_chat_change_without_config_level_voice_keeps_file(self):
        lines = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                repo = self.root / ("chat-change-noconfig-" + level.lower())
                repo.mkdir()
                original = "def greet():\n    return 'hello'\n"
                (repo / "hello.py").write_text(original, encoding="utf-8")
                repo_mod.git(repo, "init")
                repo_mod.git(repo, "add", ".")
                repo_mod.git(repo, "-c", "user.name=Test",
                             "-c", "user.email=test@example.invalid",
                             "commit", "-m", "initial fixture")
                proc = self.run_cli(
                    "--plain", "--level", level, cwd=repo,
                    input_text="Change hello.py to print hello world.\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                flat = self._flat_panel_text(proc.stdout)
                expected = voice.config_required_reply(
                    level, repo / ".naroth.json")
                lines.add(expected)
                self.assertIn(expected, flat)
                self.assertIn(str(repo / ".naroth.json"), expected)
                self.assertNotIn("repo root config is missing", flat)
                self.assertNotIn("this repo has no usable", flat)
                self.assertIn("naroth: goodbye.", flat)
                if level == "MAX":
                    self.assertTrue(expected.startswith(
                        "MAX NEEDS A USABLE .NAROTH.JSON"))
                self.assertEqual(
                    (repo / "hello.py").read_text(encoding="utf-8"), original)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertFalse((repo / ".naroth.json").exists())
        self.assertEqual(len(lines), 5)

    def test_chat_missing_file_question_names_missing_path_all_levels(self):
        repo = self.make_repo(
            files={"hello.py": "def greet():\n    return 'hello'\n"},
            name="chat-missing-file",
        )
        replies = set()
        for level in levels.LEVEL_NAMES:
            with self.subTest(level=level):
                proc = self.run_cli(
                    "--repo", repo, "--level", level, "--plain", cwd=self.root,
                    input_text="What is in missing-plan.md?\n/exit\n",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                flat = self._flat_panel_text(proc.stdout)
                answer = repo_answers.answer_question(
                    repo, "What is in missing-plan.md?", level)
                self.assertIn(answer, flat)
                self.assertIn("missing-plan.md", answer.lower())
                self.assertIn("missing", answer.lower())
                self.assertNotIn("Top-level entries", flat)
                self.assertNotIn("file(s):", flat)
                self.assertNotIn("def greet", flat)
                if level == "MAX":
                    self.assertEqual(answer, answer.upper())
                    self.assertTrue(answer.startswith(
                        "MAX INSPECTED THE REPO: "))
                self.assertFalse((repo / "missing-plan.md").exists())
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                replies.add(answer)
        self.assertEqual(len(replies), 5)
