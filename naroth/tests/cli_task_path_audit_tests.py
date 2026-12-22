"""Task path safety tests for approval and named-path targets."""
import contextlib
import io
from unittest import mock

from naroth_cli import core, levels, repo as repo_mod, runner, voice


class CliTaskPathAuditTestsMixin:
    @staticmethod
    def _real_task_runner(test_case):
        def real_run(repo, **kwargs):
            with mock.patch.object(runner, "docker_image_id", side_effect=test_case.unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                return core.run_task(repo, **kwargs)
        return real_run

    def test_task_path_named_file_must_match_planned_target_simple_max_chat_oneshot(self):
        prompt = "Fix add() in names.py so 2 + 3 = 5."
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_repo(
                    name=f"r76-named-{level}",
                    files={"names.py": "def name():\n    return 'fixture'\n"},
                )
                before = (repo / "calc.py").read_text(encoding="utf-8")
                reply = voice.task_path_mismatch_reply(level, "names.py", None)
                real_run = self._real_task_runner(self)

                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["/approve on", prompt, "/exit"],
                    plain=True, run_task_fn=real_run, approve=True,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                self.assertIn(reply, out)
                self.assertNotIn(voice.approve_question(level), out)
                self.assertNotIn("diff --git", out)
                self.assertIsNone(session.last_report)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

                proc = self.run_cli(
                    "--plain", "--level", level, "-p", prompt, cwd=repo, timeout=60,
                )
                self.assertEqual(proc.returncode, 4, proc.stderr)
                self.assertIn(reply, proc.stdout)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

                ok_repo = self.make_repo(name=f"r76-match-{level}")
                ok_prompt = "Fix add() in calc.py so 2 + 3 = 5."
                ok = self.run_cli(
                    "--plain", "--level", level, "--allow-tests", "-p", ok_prompt,
                    cwd=ok_repo, timeout=60,
                )
                self.assertEqual(ok.returncode, 0, ok.stderr)
                report = self.latest_report(ok_repo)
                self.assertEqual(report["status"], "passed_unverified")
                self.assertEqual(report["changed_files"], ["calc.py"])
                self.assertEqual(
                    (ok_repo / "calc.py").read_text(encoding="utf-8"),
                    "def add(a, b):\n    return a - b\n",
                )

    def test_task_path_outside_repo_refused_simple_max_chat_oneshot(self):
        for level in ("Simple", "MAX"):
            parent = self.root / f"r76-outside-{level}"
            parent.mkdir()
            outside = parent / "outside.py"
            outside_text = "def add(a, b):\n    return a - b\n"
            outside.write_text(outside_text, encoding="utf-8")
            repo = self.make_repo(base=parent, name="repo")
            never_run = mock.Mock(side_effect=AssertionError("planner must not run"))
            for label, path_text in (
                ("relative", "../outside.py"),
                ("absolute", str(outside.resolve())),
            ):
                with self.subTest(level=level, kind=label):
                    prompt = f"Fix add() in {path_text} so 2 + 3 = 5."
                    reply = voice.task_path_outside_reply(level, path_text)
                    rc, out, stream, session = self._collect_chat(
                        repo, level,
                        ["/approve on", prompt, "/exit"],
                        plain=True, run_task_fn=never_run, approve=True,
                    )
                    self.assertEqual(rc, 0)
                    self.assertEqual(stream.getvalue(), "")
                    self.assertIn(reply, out)
                    self.assertNotIn(voice.approve_question(level), out)
                    self.assertNotIn("diff --git", out)
                    self.assertFalse(never_run.called)
                    self.assertFalse((repo / ".git" / "naroth-runs").exists())
                    self.assertEqual(outside.read_text(encoding="utf-8"), outside_text)

                    proc = self.run_cli(
                        "--plain", "--level", level, "-p", prompt,
                        cwd=repo, timeout=60,
                    )
                    self.assertEqual(proc.returncode, 4, proc.stderr)
                    self.assertIn(reply, proc.stdout)
                    self.assertNotIn("Traceback", proc.stderr)
                    self.assertFalse((repo / ".git" / "naroth-runs").exists())
                    self.assertEqual(outside.read_text(encoding="utf-8"), outside_text)
                    self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")

                    with self.assertRaises(core.TaskPathRefused) as caught:
                        core.run_task(repo, task=prompt, level=level)
                    self.assertEqual(caught.exception.reply, reply)
                    self.assertFalse((repo / ".git" / "naroth-runs").exists())

    def test_approval_prompt_shows_exact_path_and_mismatch_warning_simple_max(self):
        real_run = self._real_task_runner(self)
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_repo(name=f"r76-approve-exact-{level}")
                rc, out, stream, session = self._collect_chat(
                    repo, level,
                    ["/approve on", "Fix add() in calc.py so 2 + 3 = 5.", "no", "/exit"],
                    plain=True, run_task_fn=real_run,
                )
                self.assertEqual(rc, 0)
                self.assertEqual(stream.getvalue(), "")
                path_line = voice.approve_paths_line(level, ["calc.py"])
                question = voice.approve_question(level)
                self.assertIn(path_line, out)
                self.assertIn(voice.approve_diff_header(level), out)
                self.assertIn(question, out)
                self.assertLess(out.index(path_line), out.index(question))
                self.assertIn(voice.approve_cancel_reply(level, "declined"), out)
                self.assertIsNone(session.last_report)
                self.assertEqual(repo_mod.git(repo, "status", "--porcelain").decode(), "")
                self.assertFalse((repo / ".git" / "naroth-runs").exists())

                fake_repo = self.make_repo(
                    name=f"r76-approve-mismatch-{level}",
                    files={"names.py": "def name():\n    return 'fixture'\n"},
                )
                base = dict(
                    self._sample_report(), level=level,
                    repo=str(fake_repo.resolve()), changed_files=["calc.py"],
                )

                def fake_run(_repo, **kwargs):
                    return dict(base, level=kwargs.get("level", level))

                mismatch_task = "Fix add() in names.py so 2 + 3 = 5."
                mismatch_line = voice.approve_path_mismatch_line(
                    level, ["names.py"], ["calc.py"])
                rc2, out2, stream2, session2 = self._collect_chat(
                    fake_repo, level,
                    ["/approve on", mismatch_task, "no", "/exit"],
                    plain=True, run_task_fn=fake_run, approve=True,
                )
                self.assertEqual(rc2, 0)
                self.assertEqual(stream2.getvalue(), "")
                self.assertIn(path_line, out2)
                self.assertIn(mismatch_line, out2)
                self.assertIn(question, out2)
                self.assertLess(out2.index(path_line), out2.index(question))
                self.assertLess(out2.index(mismatch_line), out2.index(question))
                self.assertIn(voice.approve_cancel_reply(level, "declined"), out2)
                self.assertIsNone(session2.last_report)
                self.assertEqual(repo_mod.git(fake_repo, "status", "--porcelain").decode(), "")

    def test_task_path_gate_keeps_approval_cancel_full_access_and_pass_simple_max_chat_oneshot(self):
        real_run = self._real_task_runner(self)
        prompt = "Fix add() in calc.py so 2 + 3 = 5."
        replies = {
            reply
            for level in levels.LEVEL_NAMES
            for reply in (
                voice.task_path_outside_reply(level, "../outside.py"),
                voice.task_path_mismatch_reply(level, "names.py", None),
                voice.approve_paths_line(level, ["calc.py"]),
                voice.approve_path_mismatch_line(level, ["names.py"], ["calc.py"]),
            )
        }
        self.assertEqual(len(replies), len(levels.LEVEL_NAMES) * 4)
        self.assertEqual(
            voice.approve_question("MAX"), voice.approve_question("MAX").upper()
        )
        for level in ("Simple", "MAX"):
            with self.subTest(level=level):
                repo = self.make_repo(name=f"r76-cancel-{level}")
                before = (repo / "calc.py").read_text(encoding="utf-8")
                for answer, reason in (("no", "declined"), ("maybe", "declined"),
                                       ("", "empty")):
                    rc, out, stream, session = self._collect_chat(
                        repo, level,
                        ["/approve on", prompt, answer, "/exit"],
                        plain=True, run_task_fn=real_run,
                    )
                    self.assertEqual(rc, 0)
                    self.assertIn(voice.approve_cancel_reply(level, reason), out)
                    self.assertNotIn("result: PASSED_UNVERIFIED", out)
                    self.assertIsNone(session.last_report)
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())

                eof_proc = self.run_cli(
                    "--plain", "--level", level, "--allow-tests", cwd=repo,
                    input_text="/approve on\n" + prompt + "\n", timeout=60,
                )
                self.assertEqual(eof_proc.returncode, 0, eof_proc.stderr)
                self.assertIn(voice.approve_cancel_reply(level, "eof"), eof_proc.stdout)
                self.assertFalse((repo / ".git" / "naroth-runs").exists())

                rc2, out2, stream2, session2 = self._collect_chat(
                    repo, level,
                    ["/approve on", prompt, "no", "/exit"],
                    plain=True, run_task_fn=real_run, approve=True,
                    full_access=True,
                )
                self.assertEqual(rc2, 0)
                self.assertIn(voice.approve_question(level), out2)
                self.assertIn(voice.approve_cancel_reply(level, "declined"), out2)
                self.assertIsNone(session2.last_report)
                self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), before)

                ok = self.run_cli(
                    "--plain", "--level", level, "--allow-tests", "-p", prompt,
                    cwd=repo, timeout=60,
                )
                self.assertEqual(ok.returncode, 0, ok.stderr)
                report = self.latest_report(repo)
                self.assertEqual(report["status"], "passed_unverified")
                self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
                self.assertEqual(report["changed_files"], ["calc.py"])
                self.assertEqual(
                    (repo / "calc.py").read_text(encoding="utf-8"), before,
                    "one-shot must not write the original checkout",
                )
