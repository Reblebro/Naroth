"""Interactive Omnivareth chat loop for the Naroth local coding CLI.

The chat uses only Naroth code and the Python standard library. It runs the
real CLI task flow with the same guards and opt-in flags, keeps the chosen
level for the session, and makes no network or external model calls.
"""
from __future__ import annotations

from pathlib import Path
import sys

from . import core, levels, theme, voice
from .config import CliError, load_config

PROMPT_NAME = "OMNIVARETH"


class ChatSession:
    """Interactive task and command loop around the real CLI task flow."""

    def __init__(
        self,
        *,
        repo=None,
        level: str = levels.DEFAULT_LEVEL,
        allow_tests: bool = False,
        full_access: bool = False,
        root: bool = False,
        apply_patch: bool = False,
        test_timeout=None,
        rounds=None,
        plain: bool = False,
        color: bool = False,
        stream=None,
        err=None,
        input_fn=None,
        emit=None,
        run_task_fn=None,
    ):
        try:
            spec = levels.get_level(level)
        except (ValueError, TypeError) as exc:
            raise CliError("level must be one of: " + ", ".join(levels.LEVEL_NAMES)) from exc
        if root and not full_access:
            raise CliError("--root requires --full-access; default mode stays limited")
        self.level = spec.name
        self.allow_tests = bool(allow_tests)
        self.full_access = bool(full_access)
        self.root = bool(root)
        self.apply_patch = bool(apply_patch)
        self.test_timeout = test_timeout
        self.rounds = rounds
        self.plain = bool(plain)
        self.color = bool(color)
        self.stream = sys.stdout if stream is None else stream
        self.err = sys.stderr if err is None else err
        self.input_fn = input_fn
        self.emit = emit
        self.run_task_fn = core.run_task if run_task_fn is None else run_task_fn
        if repo is not None:
            try:
                self.repo = core.resolve_repo(Path(repo))
            except CliError:
                raise
            except (ValueError, RuntimeError, OSError, TypeError) as exc:
                raise CliError("repository path is not accessible: " + str(exc)) from exc
        else:
            try:
                self.repo = core.resolve_repo(Path.cwd())
            except CliError as exc:
                cwd = Path.cwd()
                has_git_marker = any(
                    (parent / ".git").exists() or (parent / ".git").is_symlink()
                    for parent in (cwd, *cwd.parents)
                )
                if "not a git repository" in str(exc).lower() and not has_git_marker:
                    self.repo = None
                else:
                    raise CliError(
                        "chat repository-probe step resolve failed for "
                        f"{cwd}: {type(exc).__name__}: {exc}"
                    ) from exc
            except (ValueError, RuntimeError, OSError, TypeError) as exc:
                raise CliError(
                    "chat repository-probe step resolve failed for "
                    f"{Path.cwd()}: {type(exc).__name__}: {exc}"
                ) from exc
        self.state = "unknown"

    def _out(self, text: str = "") -> None:
        self.stream.write(str(text) + "\n")
        self.stream.flush()

    def _color(self) -> bool:
        return theme.color_enabled(self.stream, force_color=self.color, plain=self.plain)

    def _out_panel(self, title: str, lines: list[str]) -> None:
        safe_lines = [theme.sanitize_text(line) for line in lines]
        panel = theme.render_panel(title, safe_lines, color=self._color(), level=self.level)
        self._out("\n".join(panel))

    def _show_status(self, state: str = "ready") -> None:
        repo_text = str(self.repo) if self.repo is not None else "(none)"
        self._out(theme.render_status_bar(self.level, repo_text, state, color=self._color()))

    def _show_error(self, message: str) -> None:
        self._out("naroth: error: " + theme.sanitize_text(message))

    def _config_state(self) -> tuple[str, str | None]:
        if self.repo is None:
            return "needs-repo", None
        try:
            load_config(self.repo)
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            return "needs-config", str(exc)
        return "ready", None

    def _show_hint(self) -> None:
        self._out("hint: type a task, /help for commands, /level to switch voice.")

    def _show_banner(self, *, animate: bool = True) -> None:
        theme.emit_banner(
            self.stream,
            level=self.level,
            force_color=self.color,
            plain=self.plain,
            animate=animate,
        )

    def _prompt(self) -> str:
        return f"{PROMPT_NAME} [{self.level}] > "

    def _read(self, prompt: str) -> str:
        if self.input_fn is not None:
            return self.input_fn(prompt)
        if self.stream is sys.stdout:
            return input(prompt)
        self.stream.write(prompt)
        self.stream.flush()
        line = sys.stdin.readline()
        if line == "":
            raise EOFError
        return line.rstrip("\n")

    def _startup(self) -> None:
        self._show_banner(animate=True)
        repo_text = str(self.repo) if self.repo is not None else "(none; use /repo <path>)"
        state, error = self._config_state()
        self.state = state
        if state == "ready":
            state_help = "Type /help for commands, or enter a task. Ctrl+D or /exit leaves."
        elif state == "needs-config":
            state_help = "Fix the repo config below or use /repo <path>. /help lists commands; Ctrl+D or /exit leaves."
        else:
            state_help = "Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves."
        self._out_panel("OMNIVARETH CHAT", [
            f"Omnivareth chat | level: {self.level} | repo: {repo_text}",
            f"state: {state} | {state_help}",
            "hint: type a task, /help for commands, /level to switch voice.",
        ])
        self._show_status(state)
        if error is not None:
            self._show_error(error)

    def _show_repo(self) -> None:
        repo_text = str(self.repo) if self.repo is not None else "(none)"
        self._out("repo: " + theme.sanitize_text(repo_text))

    def _set_repo(self, value: str) -> None:
        raw = value.strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
            raw = raw[1:-1]
        if not raw:
            self._out("naroth: /repo needs a path")
            return
        try:
            target = core.resolve_repo(Path(raw))
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            self._out("naroth: invalid repo: " + theme.sanitize_text(str(exc)))
            return
        self.repo = target
        self._out("repo: " + theme.sanitize_text(str(target)))
        state, error = self._config_state()
        self.state = state
        self._show_status(state)
        if error is not None:
            self._show_error(error)

    def _show_help(self) -> None:
        self._out_panel("COMMANDS", [
            "Commands:",
            "  /repo [PATH]   show or change the target Git repository",
            "  /level [NAME]  show or change the level: " + ", ".join(levels.LEVEL_NAMES),
            "  /help          show this help",
            "  /              show this command menu",
            "  /exit          leave the chat (Ctrl+D also leaves)",
            "Enter a task line to run the native Naroth CLI task flow.",
            "Full access, root, apply-patch, and allow-tests are off unless set at startup.",
        ])

    def _set_level(self, value: str) -> None:
        if not value:
            self._out("level: " + self.level)
            return
        try:
            spec = levels.get_level(value)
        except CliError:
            self._out(
                "invalid level: " + theme.sanitize_text(value) + ". Use one of: " + ", ".join(levels.LEVEL_NAMES)
            )
            return
        self.level = spec.name
        self._show_banner(animate=True)
        self._out("level: " + self.level)
        state, error = self._config_state()
        self.state = state
        self._show_status(state)
        if error is not None:
            self._show_error(error)

    def _command(self, line: str) -> bool:
        name, _, value = line.partition(" ")
        name = name.lower()
        value = value.strip()
        if name in ("/exit", "/quit"):
            self._out("naroth: goodbye.")
            return True
        if name == "/help" or name == "/":
            self._show_help()
            return False
        if name == "/repo":
            if value:
                self._set_repo(value)
            else:
                self._show_repo()
            return False
        if name == "/level":
            self._set_level(value)
            return False
        self._out("unknown command: " + theme.sanitize_text(name) + ". Use /help.")
        return False

    def _run_task(self, goal: str) -> None:
        if self.repo is None:
            self._out("naroth: no target repository. Use /repo <path> first.")
            return
        state, error = self._config_state()
        if error is not None:
            if self.state != state:
                self.state = state
                self._show_status(state)
            self._show_error(error)
            return
        if self.state != "ready":
            self.state = "ready"
            self._show_status("ready")
        label = f"running task at level {self.level} in {self.repo}"
        color = self._color()
        kwargs = dict(
            task=goal,
            allow_tests=self.allow_tests,
            test_timeout=self.test_timeout,
            rounds=self.rounds,
            level=self.level,
            full_access=self.full_access,
            root=self.root,
            apply_patch=self.apply_patch,
            emit=self.emit,
        )
        try:
            if theme.spinner_enabled(self.stream, color=color, plain=self.plain):
                with theme.Spinner(self.stream, label, color=True):
                    report = self.run_task_fn(self.repo, **kwargs)
            else:
                self._out("naroth: " + theme.sanitize_text(label))
                report = self.run_task_fn(self.repo, **kwargs)
        except KeyboardInterrupt:
            self._out("")
            self._out("naroth: task interrupted; chat is still open.")
            return
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            self._show_error(str(exc))
            return
        if not isinstance(report, dict):
            self._out("naroth: error: task returned no report")
            return
        theme.emit_human(
            report,
            self.stream,
            force_color=self.color,
            plain=self.plain,
        )

    def run(self) -> int:
        try:
            self._startup()
            while True:
                try:
                    raw = self._read(self._prompt())
                except (EOFError, StopIteration):
                    self._out("")
                    self._out("naroth: chat closed.")
                    return 0
                except KeyboardInterrupt:
                    self._out("")
                    self._out("naroth: interrupted. Type /exit or press Ctrl+D to leave.")
                    continue
                if raw is None:
                    continue
                text = str(raw).strip()
                if not text:
                    self._show_hint()
                    continue
                if text.startswith("/"):
                    if self._command(text):
                        return 0
                else:
                    reply = voice.reply(text, self.level)
                    if reply is not None:
                        self._out_panel(f"NAROTH // {self.level}", [reply])
                        continue
                    self._run_task(text)
        except KeyboardInterrupt:
            self._out("")
            self._out("naroth: interrupted; chat closed.")
            return 130
        except BrokenPipeError:
            return 0
