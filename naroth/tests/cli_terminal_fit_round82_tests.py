"""Round 82 tests: real terminal sizes render exact rows that fit the screen."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
from types import SimpleNamespace
from unittest import mock

from naroth_cli import chat, config, levels, repo as repo_mod, theme, voice

NAROTH_DIR = Path(__file__).resolve().parents[1]
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class _Round82Screen:
    """Small deterministic terminal screen for exact rendered-row checks."""

    def __init__(self, cols: int, rows: int):
        self.cols = cols
        self.rows = rows
        self.grid = [[" "] * cols for _ in range(rows)]
        self.scroll: list[str] = []
        self.r = 0
        self.c = 0
        self.wrap_pending = False

    def _newline(self) -> None:
        self.wrap_pending = False
        self.r += 1
        if self.r >= self.rows:
            self.scroll.append("".join(self.grid[0]).rstrip())
            self.grid = self.grid[1:] + [[" "] * self.cols]
            self.r = self.rows - 1

    def _put(self, char: str) -> None:
        if self.wrap_pending:
            self.c = 0
            self._newline()
            self.wrap_pending = False
        if self.c >= self.cols:
            self.c = 0
            self._newline()
        self.grid[self.r][self.c] = char
        if self.c == self.cols - 1:
            self.wrap_pending = True
        else:
            self.c += 1

    def feed(self, text: str) -> None:
        index = 0
        length = len(text)
        while index < length:
            char = text[index]
            if char == "\x1b":
                match = re.match(r"\x1b\[([0-9;?]*)([A-Za-z])", text[index:])
                if match:
                    params, command = match.group(1), match.group(2)
                    index += match.end()
                    numbers = [
                        int(item) for item in params.replace("?", "").split(";")
                        if item.isdigit()
                    ]
                    number = numbers[0] if numbers else None
                    if command == "A":
                        self.r = max(0, self.r - (number or 1))
                        self.wrap_pending = False
                    elif command == "B":
                        self.r = min(self.rows - 1, self.r + (number or 1))
                        self.wrap_pending = False
                    elif command == "C":
                        self.c = min(self.cols - 1, self.c + (number or 1))
                        self.wrap_pending = False
                    elif command == "D":
                        self.c = max(0, self.c - (number or 1))
                        self.wrap_pending = False
                    elif command == "K":
                        if (number or 0) == 0:
                            self.grid[self.r][self.c:] = [" "] * (self.cols - self.c)
                        elif (number or 0) == 2:
                            self.grid[self.r] = [" "] * self.cols
                        self.wrap_pending = False
                    elif command == "J" and (number or 0) in (2, 3):
                        self.grid = [[" "] * self.cols for _ in range(self.rows)]
                    continue
                index += 1
                continue
            if char == "\r":
                self.c = 0
                self.wrap_pending = False
            elif char == "\n":
                self._newline()
            elif char == "\x08":
                self.c = max(0, self.c - 1)
                self.wrap_pending = False
            elif ord(char) >= 32 and char != "\x7f":
                self._put(char)
            index += 1

    def lines(self) -> list[str]:
        return self.scroll + ["".join(row).rstrip() for row in self.grid]


class _Round85ReflowScreen:
    """Terminal screen that reflows wrapped rows on column resize, like tmux."""

    def __init__(self, cols: int, rows: int):
        self.cols = cols
        self.rows = rows
        self.grid = [[" "] * cols for _ in range(rows)]
        self.wrapped = [False] * rows
        self.r = 0
        self.c = 0
        self.wrap_pending = False

    def _newline(self) -> None:
        self.wrap_pending = False
        self.r += 1
        if self.r >= self.rows:
            self.grid = self.grid[1:] + [[" "] * self.cols]
            self.wrapped = self.wrapped[1:] + [False]
            self.r = self.rows - 1

    def _put(self, char: str) -> None:
        if self.wrap_pending:
            self.wrapped[self.r] = True
            self.c = 0
            self._newline()
        if self.c >= self.cols:
            self.wrapped[self.r] = True
            self.c = 0
            self._newline()
        self.grid[self.r][self.c] = char
        if self.c == self.cols - 1:
            self.wrap_pending = True
        else:
            self.c += 1

    def feed(self, text: str) -> None:
        index = 0
        length = len(text)
        while index < length:
            char = text[index]
            if char == "\x1b":
                match = re.match(r"\x1b\[([0-9;?]*)([A-Za-z])", text[index:])
                if match:
                    params, command = match.group(1), match.group(2)
                    index += match.end()
                    numbers = [
                        int(item) for item in params.replace("?", "").split(";")
                        if item.isdigit()
                    ]
                    number = numbers[0] if numbers else None
                    if command == "A":
                        self.r = max(0, self.r - (number or 1))
                        self.wrap_pending = False
                    elif command == "B":
                        self.r = min(self.rows - 1, self.r + (number or 1))
                        self.wrap_pending = False
                    elif command == "C":
                        self.c = min(self.cols - 1, self.c + (number or 1))
                        self.wrap_pending = False
                    elif command == "D":
                        self.c = max(0, self.c - (number or 1))
                        self.wrap_pending = False
                    elif command == "K":
                        if (number or 0) == 0:
                            self.grid[self.r][self.c:] = [" "] * (
                                self.cols - self.c
                            )
                        elif (number or 0) == 2:
                            self.grid[self.r] = [" "] * self.cols
                            self.wrapped[self.r] = False
                        self.wrap_pending = False
                    elif command == "J" and (number or 0) in (2, 3):
                        self.grid = [[" "] * self.cols for _ in range(self.rows)]
                        self.wrapped = [False] * self.rows
                    continue
                index += 1
                continue
            if char == "\r":
                self.c = 0
                self.wrap_pending = False
            elif char == "\n":
                self._newline()
            elif char == "\x08":
                self.c = max(0, self.c - 1)
                self.wrap_pending = False
            elif ord(char) >= 32 and char != "\x7f":
                self._put(char)
            index += 1

    def resize(self, new_cols: int) -> None:
        new_cols = max(1, int(new_cols))
        if new_cols == self.cols:
            return
        logical: list[str] = []
        cursor_index = 0
        cursor_offset = 0
        row = 0
        while row < self.rows:
            start = row
            cells: list[str] = []
            while True:
                cells.extend(self.grid[row])
                if row < self.rows - 1 and self.wrapped[row]:
                    row += 1
                    continue
                break
            text = "".join(cells).rstrip(" ")
            if start <= self.r <= row:
                cursor_index = len(logical)
                cursor_offset = (
                    (self.r - start) * self.cols
                    + (self.cols if self.wrap_pending else self.c)
                )
            logical.append(text)
            row += 1
        grid: list[list[str]] = []
        wrapped: list[bool] = []
        cursor_row = 0
        cursor_col = 0
        for index, text in enumerate(logical):
            grid.append([" "] * new_cols)
            wrapped.append(False)
            first = len(grid) - 1
            r = first
            c = 0
            for char in text:
                if c >= new_cols:
                    wrapped[r] = True
                    grid.append([" "] * new_cols)
                    wrapped.append(False)
                    r = len(grid) - 1
                    c = 0
                grid[r][c] = char
                c += 1
            if index == cursor_index:
                extra, col = divmod(cursor_offset, new_cols)
                cursor_row = first + extra
                cursor_col = col
        drop = max(0, len(grid) - self.rows)
        self.grid = grid[drop:drop + self.rows]
        self.wrapped = wrapped[drop:drop + self.rows]
        while len(self.grid) < self.rows:
            self.grid.append([" "] * new_cols)
            self.wrapped.append(False)
        self.cols = new_cols
        self.r = max(0, min(self.rows - 1, cursor_row - drop))
        self.c = cursor_col
        self.wrap_pending = False

    def lines(self) -> list[str]:
        return ["".join(row).rstrip() for row in self.grid]


class _Round86NoReflowScreen(_Round82Screen):
    """Terminal screen that keeps rows in place and does not reflow on resize."""

    def resize(self, new_cols: int) -> None:
        new_cols = max(1, int(new_cols))
        if new_cols == self.cols:
            return
        for row in range(self.rows):
            old = self.grid[row]
            if new_cols <= self.cols:
                self.grid[row] = old[:new_cols]
            else:
                self.grid[row] = old + [" "] * (new_cols - self.cols)
        self.cols = new_cols
        self.c = min(self.c, max(0, new_cols - 1))
        self.wrap_pending = False


class R82Mixin:
    def make_round82_repo(
        self, *, long_path: bool = False, name: str = "repo", tag: str = "",
        base: Path | None = None,
    ) -> Path:
        if base is None:
            base = self.root
            if long_path:
                base = self.root / (
                    "naroth-r82-check-very-long-directory-name-0123456789" + tag
                )
        repo = Path(base) / name
        repo.mkdir(parents=True, exist_ok=True)
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (repo / "test_calc.py").write_text(
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n",
            encoding="utf-8",
        )
        (repo / ".naroth.json").write_text(
            '{"test": ["python3", "-m", "unittest", "-q"], '
            '"docker_image": "naroth-test-image-not-present:0"}\n',
            encoding="utf-8",
        )
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(
            repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-qm", "initial round 82 fixture",
        )
        return repo

    def _round82_start_pty(self, repo: Path, cols: int, rows: int, level: str = "Smart",
                           *, allow_tests: bool = False, controlling_tty: bool = False,
                           reflow=None):
        home = tempfile.mkdtemp(prefix="r82-home-")
        self.addCleanup(shutil.rmtree, home, True)
        master, slave = os.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        env = os.environ.copy()
        env.pop("NAROTH_TERMINAL_REFLOW", None)
        if reflow is not None:
            env["NAROTH_TERMINAL_REFLOW"] = str(reflow)
        env.update(
            HOME=home,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(NAROTH_DIR),
            TERM="xterm-256color",
        )
        env.pop("NO_COLOR", None)
        command = [sys.executable, "-B", "-m", "naroth_cli", "--repo", str(repo),
                   "--level", level]
        if allow_tests:
            command.append("--allow-tests")
        def _preexec():
            os.setsid()
            if controlling_tty:
                fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        process = subprocess.Popen(
            command,
            cwd=str(repo), env=env, stdin=slave, stdout=slave, stderr=slave,
            close_fds=True, preexec_fn=_preexec,
        )
        os.close(slave)
        self.addCleanup(self._round82_close, process, master)
        return process, master, home

    @staticmethod
    def _round82_close(process, master) -> None:
        try:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        try:
            os.close(master)
        except OSError:
            pass

    @staticmethod
    def _round82_read(fd, output: bytearray, timeout: float) -> bool:
        try:
            ready, _, _ = select.select([fd], [], [], timeout)
        except OSError:
            return False
        if not ready:
            return False
        try:
            chunk = os.read(fd, 65536)
        except OSError:
            return False
        if not chunk:
            return False
        output.extend(chunk)
        return True

    def _round82_wait_for(self, fd, output: bytearray, marker: bytes, *,
                           timeout: float = 20.0, start: int = 0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if marker in bytes(output[start:]):
                return True
            self._round82_read(fd, output, 0.05)
        return marker in bytes(output[start:])

    def _round82_pty_session(self, repo: Path, cols: int, rows: int, *,
                             level: str = "Smart",
                             commands: tuple[str, ...] = ("/exit",),
                             timeout: float = 25.0):
        process, master, _home = self._round82_start_pty(repo, cols, rows, level)
        prompt = theme.render_prompt(level, str(repo.resolve()), color=False, width=cols)
        marker = prompt.encode("utf-8")
        output = bytearray()
        self.assertTrue(
            self._round82_wait_for(master, output, marker, timeout=timeout),
            output.decode("utf-8", "replace"),
        )
        startup = bytes(output)
        for command in commands:
            offset = len(output)
            os.write(master, (command + "\n").encode("utf-8"))
            if command.strip() in ("/exit", "/quit"):
                break
            self.assertTrue(
                self._round82_wait_for(master, output, marker, timeout=timeout, start=offset),
                output.decode("utf-8", "replace"),
            )
        deadline = time.monotonic() + timeout
        while process.poll() is None and time.monotonic() < deadline:
            self._round82_read(master, output, 0.05)
            process.poll()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        while self._round82_read(master, output, 0.02):
            pass
        self.assertEqual(process.returncode, 0, output.decode("utf-8", "replace"))
        screen = _Round82Screen(cols, rows)
        screen.feed(output.decode("utf-8", "replace"))
        return startup, screen, bytes(output)

    def test_round82_rule1_spinner_stops_clears_and_long_task_fits_width(self):
        for cols, long_path in ((80, False), (80, True), (40, True)):
            with self.subTest(cols=cols, long_path=long_path):
                repo = self.make_round82_repo(
                    long_path=long_path,
                    name="repo" if long_path else f"r82-spin-{cols}",
                    tag=f"-c{cols}" if long_path else "",
                )
                _startup, screen, raw = self._round82_pty_session(
                    repo, cols, 24,
                    commands=("Fix add() so 2 + 3 = 5.", "/exit"),
                )
                rows = screen.lines()
                for row in rows:
                    self.assertLessEqual(len(row), cols, repr(row))
                work_labels = (
                    "running task", "thinking", "reading repository",
                    "editing files", "tests not run",
                )
                self.assertFalse(any(
                    row.startswith(theme.spinner_frames("Smart"))
                    and any(label in row for label in work_labels)
                    for row in rows
                ), "\n".join(rows))
                if cols == 80:
                    self.assertIn(
                        "naroth planner round 1 planned tool=native_planner path=calc.py",
                        rows,
                    )
                else:
                    self.assertIn("naroth planner round 1 planned", rows)
                    self.assertIn("tool=native_planner path=calc.py", rows)
                self.assertIn("reason=example-repair", rows)
                self.assertFalse(any(
                    "Smartnaroth planner" in row or "Smart•" in row or "Smart·" in row
                    for row in rows
                ), "\n".join(rows))
                if long_path:
                    expected_plain = (
                        "naroth: running task at level Smart in …/repo"
                        if cols == 80
                        else "naroth: task level Smart in …/repo"
                    )
                    self.assertIn(expected_plain, rows)
                    self.assertIn("› result  TESTS_NOT_RUN", rows)
                else:
                    raw_text = raw.decode("utf-8", "replace")
                    self.assertTrue(any(
                        frame in raw_text for frame in theme.spinner_frames("Smart")
                    ))

    def test_round82_rule2_prompt_width_and_typed_commands_fit_all_sizes(self):
        repo = self.make_round82_repo(long_path=True)
        resolved = str(repo.resolve())
        for cols in (20, 40, 80, 120, 200):
            with self.subTest(cols=cols):
                startup, screen, _raw = self._round82_pty_session(
                    repo, cols, 24, commands=("/help", "/exit"),
                )
                prompt = theme.render_prompt("Smart", resolved, color=False, width=cols)
                self.assertLessEqual(len(prompt), cols)
                plain_startup = _ANSI.sub("", startup.decode("utf-8", "replace"))
                startup_lines = [line.rstrip("\r") for line in plain_startup.splitlines()]
                self.assertEqual(startup_lines[-1], prompt)
                rows = screen.lines()
                for row in rows:
                    self.assertLessEqual(len(row), cols, repr(row))
                self.assertIn(prompt + "/help", rows)
                self.assertFalse(any("/he" == row.strip() or row.strip() == "lp" for row in rows))
                if cols == 40:
                    self.assertEqual(prompt, "› repo …/repo │ Smart > ")
                    self.assertEqual(prompt + "/help", "› repo …/repo │ Smart > /help")
                if cols == 80:
                    self.assertEqual(
                        prompt, "› repo …/repo │ OMNIVARETH [Smart] > "
                    )
                    self.assertEqual(
                        prompt + "/help",
                        "› repo …/repo │ OMNIVARETH [Smart] > /help",
                    )
                if cols in (120, 200):
                    self.assertEqual(prompt, f"› repo {resolved} │ OMNIVARETH [Smart] > ")

    def test_round82_rule3_max_startup_40x24_one_fitting_banner(self):
        repo = self.make_round82_repo(long_path=True, name="r82-max-start")
        startup, screen, raw = self._round82_pty_session(
            repo, 40, 24, level="MAX", commands=("/exit",),
        )
        rows = screen.lines()
        top = "╭─ OMNIVARETH // LEVEL MAX ────────────╮"
        bottom = "╰──────────────────────────────────────╯"
        self.assertEqual(rows[0], top)
        self.assertEqual(rows[18], bottom)
        self.assertEqual(sum(1 for row in rows if "OMNIVARETH // LEVEL MAX" in row), 1)
        expected_banner = [
            top,
            "│    .-~~~-.                           │",
            "│   (  (o)  )                          │",
            "│    `-...-'                           │",
            "│ OMNIVARETH // local coding eclipse   │",
            "│ local coding CLI v1.0.0              │",
            "│  ###   #   #  #   #   ###   #   #    │",
            "│ ###   ####   #####  #####  #   #     │",
            "│ #   #  ## ##  ##  #    #    #   #  # │",
            "│ #  #   #  #        #    #   #        │",
            "│ #   #  # # #  # # #    #    #   #    │",
            "│ #####  ####   ####     #    #####    │",
            "│ #   #  #   #  #  ##    #     # #   # │",
            "│ #  #  #   #        #    #   #        │",
            "│  ###   #   #  #   #   ###     #    # │",
            "│ #  #   #  #####    #    #   #        │",
            "│ #################################### │",
            "│ ############################         │",
            bottom,
        ]
        self.assertEqual(rows[:19], expected_banner)
        self.assertNotIn(b"\x1b[?25l", startup)
        self.assertNotIn(b"\x1b[1A", startup)
        self.assertEqual(raw.count(b"OMNIVARETH // LEVEL MAX"), 1)
        for row in rows:
            self.assertLessEqual(len(row), 40, repr(row))

    def test_round82_rule4_pipe_prompt_newline_and_no_escapes(self):
        repo = self.make_round82_repo(long_path=True, name="r82-pipe-repo")
        resolved = str(repo.resolve())
        home = tempfile.mkdtemp(prefix="r82-pipe-home-")
        self.addCleanup(shutil.rmtree, home, True)
        env = os.environ.copy()
        env.update(
            HOME=home,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(NAROTH_DIR),
            TERM="xterm-256color",
            COLUMNS="80",
            LINES="24",
        )
        env.pop("NO_COLOR", None)
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "naroth_cli", "--repo", str(repo),
             "--level", "Smart"],
            cwd=str(repo), env=env, input="/help\n/exit\n",
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("\x1b", proc.stdout)
        self.assertNotIn("\x1b", proc.stderr)
        self.assertNotIn("\r", proc.stdout)
        self.assertNotIn("\r", proc.stderr)
        lines = proc.stdout.splitlines()
        prompt = theme.render_prompt("Smart", resolved, color=False, width=80)
        indices = [index for index, line in enumerate(lines) if line == prompt]
        self.assertGreaterEqual(len(indices), 2, repr(lines))
        self.assertTrue(lines[indices[0] + 1].startswith("╭─ COMMANDS"))
        self.assertEqual(lines[indices[-1] + 1], "naroth: goodbye.")

    def test_round82_rule5_help_description_indent_and_typed_help_40_80(self):
        repo = self.make_round82_repo(long_path=True)
        for cols, expected_prompt, expected_line, expected_cont in (
            (
                40,
                "› repo …/repo │ Smart > /help",
                "│   /help, /       show this help and  │",
                "│                  command menu        │",
            ),
            (
                80,
                "› repo …/repo │ OMNIVARETH [Smart] > /help",
                "│   /help, /       show this help and command menu                             │",
                None,
            ),
        ):
            with self.subTest(cols=cols):
                _startup, screen, _raw = self._round82_pty_session(
                    repo, cols, 24, commands=("/help", "/exit"),
                )
                rows = screen.lines()
                self.assertIn(expected_prompt, rows)
                self.assertIn(expected_line, rows)
                index = rows.index(expected_line)
                if expected_cont is not None:
                    self.assertEqual(rows[index + 1], expected_cont)
                    self.assertGreater(
                        len(expected_cont[1:]) - len(expected_cont[1:].lstrip()),
                        0,
                    )
                else:
                    self.assertNotIn("/he", [row.strip() for row in rows])
                    self.assertNotIn("lp", [row.strip() for row in rows])

    def test_round82_rule6_no_padding_at_200_result_and_scan_at_80(self):
        repo = self.make_round82_repo(long_path=True)
        _startup, screen200, _raw200 = self._round82_pty_session(
            repo, 200, 24, commands=("Fix add() so 2 + 3 = 5.", "/exit"),
        )
        rows200 = screen200.lines()
        max_pad = 0
        for row in rows200:
            if row.startswith("│") and row.endswith("│"):
                inner = row[1:-1]
                max_pad = max(max_pad, len(inner) - len(inner.rstrip(" ")))
        self.assertLessEqual(max_pad, 4)
        self.assertFalse(any(row.endswith(" " * 50) for row in rows200))
        self.assertIn(
            "│ repo name: repo | repo path: "
            + str(repo.resolve())
            + " │",
            rows200,
        )
        _startup, screen80, _raw80 = self._round82_pty_session(
            repo, 80, 24, commands=("Fix add() so 2 + 3 = 5.", "/exit"),
        )
        rows80 = screen80.lines()
        for row in rows80:
            self.assertLessEqual(len(row), 80, repr(row))
        self.assertIn("› result  TESTS_NOT_RUN", rows80)
        self.assertIn("› scan    scanned 2 source files in", rows80)
        scan_index = rows80.index("› scan    scanned 2 source files in")
        continuation = rows80[scan_index + 1]
        self.assertTrue(continuation.startswith(" " * 10), repr(continuation))
        self.assertTrue(continuation.strip().endswith("repo"), repr(continuation))
        self.assertGreater(len(continuation.strip()), 1)
        report = {
            "status": "tests_not_run", "repo": str(repo.resolve()),
            "planner": {"kind": "native-naroth-planner",
                        "evidence": {"steps_scanned": 2}},
            "tests": {"runner": "skipped", "baseline": {"status": "not_run"},
                      "after": {"status": "not_run"}},
            "error": "docker command not found. Pass --allow-tests to run them "
                     "directly on the host, or install Docker and preload the image "
                     "(missing:0).",
        }
        result_lines = theme.render_step_lines(
            report, level="Smart", color=False, width=80
        )
        joined = " ".join(" ".join(line.split()) for line in result_lines)
        self.assertIn("TESTS_NOT_RUN - docker command not found.", joined)
        self.assertIn("(missing:0).", joined)
        self.assertNotIn("...", joined)

    def test_round82_rule7_voices_120_panels_and_resize_without_crash(self):
        repo = self.make_round82_repo(long_path=True, name="r82-keep-repo")
        process, master, _home = self._round82_start_pty(repo, 120, 30, "MAX")
        prompt120 = theme.render_prompt("MAX", str(repo.resolve()), color=False, width=120)
        marker = prompt120.encode("utf-8")
        output = bytearray()
        self.assertTrue(self._round82_wait_for(master, output, marker, timeout=25))
        screen120 = _Round82Screen(120, 30)
        screen120.feed(output.decode("utf-8", "replace"))
        rows = screen120.lines()
        self.assertEqual(sum(1 for row in rows if "OMNIVARETH // LEVEL MAX" in row), 1)
        self.assertTrue(any(
            row.startswith("╭─ OMNIVARETH CHAT // MAX ") and row.endswith("╮")
            and len(row) == 120 for row in rows
        ), "\n".join(rows[:25]))
        self.assertIn(prompt120.rstrip(), rows)
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 70, 0, 0))
        output.clear()
        os.write(master, b"/help\n")
        prompt70 = theme.render_prompt("MAX", str(repo.resolve()), color=False, width=70)
        self.assertTrue(
            self._round82_wait_for(
                master, output, prompt70.encode("utf-8"), timeout=15
            ),
            output.decode("utf-8", "replace"),
        )
        os.write(master, b"/exit\n")
        deadline = time.monotonic() + 10
        while process.poll() is None and time.monotonic() < deadline:
            self._round82_read(master, output, 0.05)
            process.poll()
        process.wait(timeout=5)
        self.assertEqual(process.returncode, 0, output.decode("utf-8", "replace"))
        text = output.decode("utf-8", "replace")
        self.assertNotIn("Traceback", text)
        self.assertNotIn("error:", text.lower())
        self.assertLessEqual(len(prompt70), 70)

    def make_round83_repo(self, directory: str) -> Path:
        root = Path(tempfile.mkdtemp(prefix="naroth-term-r83-"))
        self.addCleanup(shutil.rmtree, str(root), True)
        return self.make_round82_repo(base=root, name=f"runs/{directory}/repo")

    def test_round83_prompt_typed_line_exact_rows_at_20_40_80_and_wide(self):
        typed = "make it better"
        expected_by_width = {
            20: ["› Smart > make it", "  better"],
            40: ["› repo …/repo │ Smart > make it better"],
            80: ["› repo …/repo │ OMNIVARETH [Smart] > make it better"],
        }
        for cols in (20, 40, 80, 120, 200):
            with self.subTest(cols=cols):
                repo = self.make_round83_repo(f"widths-{cols}")
                process, master, _home = self._round82_start_pty(repo, cols, 24, "Smart")
                prompt = theme.render_prompt("Smart", str(repo.resolve()), color=False, width=cols)
                if cols in expected_by_width:
                    first_expected = expected_by_width[cols][0]
                    self.assertEqual(
                        prompt,
                        "› Smart > " if cols == 20 else
                        "› repo …/repo │ Smart > " if cols == 40 else
                        "› repo …/repo │ OMNIVARETH [Smart] > ",
                    )
                else:
                    self.assertEqual(
                        prompt,
                        f"› repo {repo.resolve()} │ OMNIVARETH [Smart] > ",
                    )
                    first_expected = prompt + typed
                output = bytearray()
                self.assertTrue(
                    self._round82_wait_for(master, output, prompt.encode("utf-8"), timeout=25),
                    output.decode("utf-8", "replace"),
                )
                os.write(master, typed.encode("utf-8"))
                self.assertTrue(
                    self._round82_wait_for(master, output, b"better", timeout=10),
                    output.decode("utf-8", "replace"),
                )
                screen = _Round82Screen(cols, 24)
                screen.feed(output.decode("utf-8", "replace"))
                rows = screen.lines()
                for row in rows:
                    self.assertLessEqual(len(row), cols, repr(row))
                expected_rows = expected_by_width.get(cols, [first_expected])
                match = [i for i in range(len(rows)) if rows[i:i + len(expected_rows)] == expected_rows]
                self.assertTrue(match, "\n".join(rows))
                os.write(master, b"\x7f" * len(typed) + b"/exit\n")
                deadline = time.monotonic() + 20
                while process.poll() is None and time.monotonic() < deadline:
                    self._round82_read(master, output, 0.05)
                    process.poll()
                process.wait(timeout=5)
                self.assertEqual(process.returncode, 0, output.decode("utf-8", "replace"))
                self.assertNotIn("Traceback", output.decode("utf-8", "replace"))

    def test_round83_plain_status_scrollback_clean_at_80(self):
        repo = self.make_round83_repo("long200-80")
        process, master, _home = self._round82_start_pty(
            repo, 80, 24, "Smart", allow_tests=True,
        )
        prompt = theme.render_prompt("Smart", str(repo.resolve()), color=False, width=80)
        output = bytearray()
        self.assertTrue(
            self._round82_wait_for(master, output, prompt.encode("utf-8"), timeout=25),
            output.decode("utf-8", "replace"),
        )
        os.write(master, b"Fix add() so 2 + 3 = 5.\n/exit\n")
        deadline = time.monotonic() + 45
        while process.poll() is None and time.monotonic() < deadline:
            self._round82_read(master, output, 0.05)
            process.poll()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        raw_text = output.decode("utf-8", "replace")
        self.assertEqual(process.returncode, 0, raw_text)
        self.assertNotIn("Traceback", raw_text)
        expected_plain = [
            "naroth: running task at level Smart in …/runs/long200-80/repo",
            "naroth: thinking at level Smart",
            "naroth: reading repository at level Smart",
            "naroth: running tests at level Smart",
            "naroth: editing files at level Smart",
            "naroth: running tests at level Smart",
        ]
        for line in expected_plain:
            occurrences = expected_plain.count(line)
            self.assertEqual(raw_text.count(line), occurrences, raw_text)
            search_from = 0
            for _ in range(occurrences):
                index = raw_text.index(line, search_from)
                before = raw_text[:index].rsplit("\n", 1)[-1].replace("\r", "")
                after = raw_text[index + len(line):]
                self.assertEqual(before, "", repr(raw_text[max(0, index - 60):index + len(line)]))
                self.assertTrue(after.startswith("\r\n") or after.startswith("\n"), repr(after[:20]))
                search_from = index + len(line)
        screen = _Round82Screen(80, 24)
        screen.feed(raw_text)
        rows = screen.lines()
        for row in rows:
            self.assertLessEqual(len(row), 80, repr(row))
        plain_set = set(expected_plain)
        plain_indices = [i for i, row in enumerate(rows) if row in plain_set]
        start = min(plain_indices)
        end = max(plain_indices) + 1
        saved_scrollback = rows[start:end]
        for line in expected_plain:
            self.assertIn(line, saved_scrollback)
        for row in saved_scrollback:
            if row.startswith("naroth: "):
                self.assertLessEqual(len(row), 80, repr(row))
                continue
            self.assertFalse(
                any(glyph in row for glyph in theme.spinner_frames("Smart")) and bool(row.strip()),
                f"spinner fragment in saved scrollback row: {row!r}",
            )

    def test_round84_prompt_redraw_on_resize_40_and_120(self):
        repo = self.make_round83_repo("resize-unit")
        resolved = str(repo.resolve())
        typed = "make it better now"
        for level in ("Smart", "MAX"):
            with self.subTest(level=level):
                marker = theme.prompt_marker(level)
                prompt80 = theme.render_prompt(level, resolved, color=False, width=80)
                prompt40 = theme.render_prompt(level, resolved, color=False, width=40)
                prompt120 = theme.render_prompt(level, resolved, color=False, width=120)
                self.assertEqual(
                    prompt80, f"{marker} repo …/repo │ OMNIVARETH [{level}] > "
                )
                self.assertEqual(prompt40, f"{marker} repo …/repo │ {level} > ")
                self.assertEqual(
                    prompt120, f"{marker} repo {resolved} │ OMNIVARETH [{level}] > "
                )
                expected40 = [
                    f"{marker} repo …/repo │ {level} > make it better",
                    "  now",
                ]
                expected120 = [prompt120 + typed]
                self.assertEqual(
                    theme._wrap_prompt_input_lines(prompt40, typed, 40), expected40
                )
                self.assertEqual(
                    theme._wrap_prompt_input_lines(prompt120, typed, 120), expected120
                )
                self.assertLessEqual(len(expected40[0]), 40)
                self.assertLessEqual(len(expected120[0]), 120)
                read_fd, write_fd = os.pipe()
                self.addCleanup(os.close, read_fd)
                self.addCleanup(os.close, write_fd)
                chunks: list[str] = []
                widths = {"cols": 80}
                result: dict[str, object] = {}

                class _Stream:
                    def write(self, text):
                        chunks.append(text)
                        return len(text)

                    def flush(self):
                        pass

                stream = _Stream()
                presenter = SimpleNamespace(
                    level=level, repo=resolved, write=stream.write, env={}
                )
                fake_stdin = SimpleNamespace(fileno=lambda: read_fd)
                fake_termios = [0, 0, 0, 0, 0, 0, [0] * 8]

                def written() -> str:
                    return "".join(chunks)

                def wait_for(marker_text: str, start: int = 0,
                             timeout: float = 5.0) -> bool:
                    deadline = time.monotonic() + timeout
                    while time.monotonic() < deadline:
                        if marker_text in written()[start:]:
                            return True
                        time.sleep(0.01)
                    return marker_text in written()[start:]

                def feed() -> None:
                    def stop() -> None:
                        try:
                            os.write(write_fd, b"\n")
                        except OSError:
                            pass

                    if not wait_for(prompt80):
                        result["error"] = "initial prompt not drawn"
                        stop()
                        return
                    handler = signal.getsignal(signal.SIGWINCH)
                    result["handler"] = callable(handler) and handler not in (
                        signal.SIG_DFL, signal.SIG_IGN,
                    )
                    os.write(write_fd, typed.encode("utf-8"))
                    if not wait_for("now"):
                        result["error"] = "typed text not echoed"
                        stop()
                        return
                    mark40 = len(written())
                    widths["cols"] = 40
                    os.kill(os.getpid(), signal.SIGWINCH)
                    rows40 = "\r\n".join(expected40)
                    if not wait_for(rows40, start=mark40):
                        result["error"] = "no 40-column redraw: " + repr(
                            written()[mark40:]
                        )
                        stop()
                        return
                    time.sleep(0.05)
                    result["raw40"] = written()[mark40:]
                    mark120 = len(written())
                    widths["cols"] = 120
                    os.kill(os.getpid(), signal.SIGWINCH)
                    if not wait_for(expected120[0], start=mark120):
                        result["error"] = "no 120-column redraw: " + repr(
                            written()[mark120:]
                        )
                        stop()
                        return
                    time.sleep(0.05)
                    result["raw120"] = written()[mark120:]
                    stop()

                thread = threading.Thread(target=feed, daemon=True)
                with (
                    mock.patch.dict(sys.modules, {"readline": None}),
                    mock.patch.object(sys, "stdin", fake_stdin),
                    mock.patch.object(
                        theme, "_terminal_width", lambda: widths["cols"]
                    ),
                    mock.patch.object(
                        termios, "tcgetattr", return_value=fake_termios
                    ),
                    mock.patch.object(termios, "tcsetattr", return_value=None),
                ):
                    thread.start()
                    answer = theme._read_tty_prompt_line(
                        presenter, stream, prompt80
                    )
                    thread.join(timeout=10)
                self.assertFalse(thread.is_alive())
                self.assertEqual(answer, typed)
                self.assertNotIn("error", result, result.get("error"))
                self.assertTrue(result.get("handler"))
                raw40 = str(result["raw40"])
                raw120 = str(result["raw120"])
                self.assertEqual(
                    raw40,
                    "\r\x1b[2K\x1b[1A\r\x1b[2K" + "\r\n".join(expected40),
                    repr(raw40),
                )
                self.assertNotIn("OMNIVARETH", raw40, repr(raw40))
                screen40 = _Round82Screen(40, 24)
                screen40.feed(raw40)
                rows40 = screen40.lines()
                self.assertEqual(rows40[:2], expected40)
                self.assertEqual(rows40[2].strip(), "")
                self.assertEqual(
                    raw120,
                    "\r\x1b[2K\x1b[1A\r\x1b[2K" + expected120[0],
                    repr(raw120),
                )
                self.assertNotIn("…/repo", raw120, repr(raw120))
                screen120 = _Round82Screen(120, 24)
                screen120.feed(raw120)
                rows120 = screen120.lines()
                self.assertEqual(rows120[0], expected120[0])
                self.assertEqual(rows120[1].strip(), "")
                self.assertIn("make it better", raw40)
                self.assertIn("make it better", raw120)
                self.assertNotIn("MAKE IT BETTER", raw40)
                self.assertNotIn("MAKE IT BETTER", raw120)
                self.assertNotIn("BETTER NOW", raw120)

    def test_round84_pty_resize_redraws_prompt_80_40_120(self):
        typed = "make it better"
        for level in ("Smart", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round83_repo(f"resize-pty-{level}")
                resolved = str(repo.resolve())
                process, master, _home = self._round82_start_pty(
                    repo, 80, 24, level, controlling_tty=True,
                )
                output = bytearray()
                prompt80 = theme.render_prompt(level, resolved, color=False, width=80)
                self.assertTrue(
                    self._round82_wait_for(
                        master, output, prompt80.encode("utf-8"), timeout=25
                    ),
                    output.decode("utf-8", "replace"),
                )
                os.write(master, typed.encode("utf-8"))
                self.assertTrue(
                    self._round82_wait_for(master, output, b"better", timeout=10),
                    output.decode("utf-8", "replace"),
                )
                seen: dict[int, bytes] = {}
                for cols in (40, 120):
                    prompt = theme.render_prompt(level, resolved, color=False, width=cols)
                    expected = prompt + typed
                    self.assertLessEqual(len(expected), cols)
                    offset = len(output)
                    fcntl.ioctl(
                        master, termios.TIOCSWINSZ, struct.pack("HHHH", 24, cols, 0, 0)
                    )
                    self.assertTrue(
                        self._round82_wait_for(
                            master, output, expected.encode("utf-8"),
                            timeout=10, start=offset,
                        ),
                        output.decode("utf-8", "replace"),
                    )
                    self._round82_read(master, output, 0.1)
                    raw = bytes(output[offset:])
                    seen[cols] = raw
                    clear = (
                        b"\r\x1b[2K\x1b[1A\r\x1b[2K" if cols == 40
                        else b"\r\x1b[2K"
                    )
                    self.assertEqual(raw, clear + expected.encode("utf-8"))
                    screen = _Round82Screen(cols, 24)
                    screen.feed(raw.decode("utf-8", "replace"))
                    rows = screen.lines()
                    self.assertEqual(rows[0], expected)
                    self.assertEqual(rows[1].strip(), "")
                    self.assertLessEqual(len(rows[0]), cols, repr(rows[0]))
                self.assertNotIn("OMNIVARETH", seen[40].decode("utf-8", "replace"))
                self.assertNotIn("…/repo", seen[120].decode("utf-8", "replace"))
                self.assertNotIn("MAKE IT BETTER", seen[120].decode("utf-8", "replace"))
                os.write(master, b"\x7f" * len(typed) + b"/exit\n")
                deadline = time.monotonic() + 20
                while process.poll() is None and time.monotonic() < deadline:
                    self._round82_read(master, output, 0.05)
                    process.poll()
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                text = output.decode("utf-8", "replace")
                self.assertEqual(process.returncode, 0, text)
                self.assertNotIn("Traceback", text)

    def test_round85_resize_clears_reflowed_old_rows(self):
        repo = self.make_round83_repo("resize-clear-unit")
        resolved = str(repo.resolve())
        typed = "make it better"
        for start_width, expected_old_rows in ((80, 2), (120, 3)):
            for level in ("Smart", "MAX"):
                with self.subTest(start_width=start_width, level=level):
                    prompt_start = theme.render_prompt(
                        level, resolved, color=False, width=start_width
                    )
                    prompt40 = theme.render_prompt(
                        level, resolved, color=False, width=40
                    )
                    old_line = prompt_start + typed
                    self.assertGreater(theme._display_width(old_line), 40)
                    self.assertEqual(
                        theme._prompt_screen_rows([old_line], 40),
                        expected_old_rows,
                    )
                    expected40 = theme._wrap_prompt_input_lines(
                        prompt40, typed, 40
                    )
                    self.assertEqual(expected40, [prompt40 + typed])
                    clear = "\r\x1b[2K" + "\x1b[1A\r\x1b[2K" * (
                        expected_old_rows - 1
                    )
                    read_fd, write_fd = os.pipe()
                    self.addCleanup(os.close, read_fd)
                    self.addCleanup(os.close, write_fd)
                    chunks: list[str] = []
                    widths = {"cols": start_width}
                    result: dict[str, object] = {}

                    class _Stream:
                        def write(self, text):
                            chunks.append(text)
                            return len(text)

                        def flush(self):
                            pass

                    stream = _Stream()
                    presenter = SimpleNamespace(
                        level=level, repo=resolved, write=stream.write, env={}
                    )
                    fake_stdin = SimpleNamespace(fileno=lambda: read_fd)
                    fake_termios = [0, 0, 0, 0, 0, 0, [0] * 8]

                    def written() -> str:
                        return "".join(chunks)

                    def wait_for(marker_text: str, start: int = 0,
                                 timeout: float = 5.0) -> bool:
                        deadline = time.monotonic() + timeout
                        while time.monotonic() < deadline:
                            if marker_text in written()[start:]:
                                return True
                            time.sleep(0.01)
                        return marker_text in written()[start:]

                    def feed() -> None:
                        def stop() -> None:
                            try:
                                os.write(write_fd, b"\n")
                            except OSError:
                                pass

                        if not wait_for(prompt_start):
                            result["error"] = "initial prompt not drawn"
                            stop()
                            return
                        os.write(write_fd, typed.encode("utf-8"))
                        if not wait_for("better"):
                            result["error"] = "typed text not echoed"
                            stop()
                            return
                        mark = len(written())
                        widths["cols"] = 40
                        os.kill(os.getpid(), signal.SIGWINCH)
                        if not wait_for(clear + expected40[0], start=mark):
                            result["error"] = "bad 40-column redraw: " + repr(
                                written()[mark:]
                            )
                            stop()
                            return
                        time.sleep(0.05)
                        result["raw"] = written()[mark:]
                        stop()

                    thread = threading.Thread(target=feed, daemon=True)
                    with (
                        mock.patch.dict(sys.modules, {"readline": None}),
                        mock.patch.object(sys, "stdin", fake_stdin),
                        mock.patch.object(
                            theme, "_terminal_width", lambda: widths["cols"]
                        ),
                        mock.patch.object(
                            termios, "tcgetattr", return_value=fake_termios
                        ),
                        mock.patch.object(termios, "tcsetattr", return_value=None),
                    ):
                        thread.start()
                        answer = theme._read_tty_prompt_line(
                            presenter, stream, prompt_start
                        )
                        thread.join(timeout=10)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(answer, typed)
                    self.assertNotIn("error", result, result.get("error"))
                    raw = str(result["raw"])
                    self.assertEqual(raw, clear + expected40[0], repr(raw))
                    self.assertEqual(raw.count("\x1b[1A"), expected_old_rows - 1)
                    self.assertNotIn("OMNIVARETH", raw, repr(raw))

    def test_round85_pty_resize_removes_reflowed_old_rows(self):
        typed = "make it better"
        for level in ("Smart", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round83_repo(f"resize-reflow-{level}")
                resolved = str(repo.resolve())
                process, master, _home = self._round82_start_pty(
                    repo, 80, 24, level, controlling_tty=True,
                )
                output = bytearray()
                prompt80 = theme.render_prompt(
                    level, resolved, color=False, width=80
                )
                self.assertTrue(
                    self._round82_wait_for(
                        master, output, prompt80.encode("utf-8"), timeout=25
                    ),
                    output.decode("utf-8", "replace"),
                )
                os.write(master, typed.encode("utf-8"))
                self.assertTrue(
                    self._round82_wait_for(master, output, b"better", timeout=10),
                    output.decode("utf-8", "replace"),
                )
                screen = _Round85ReflowScreen(80, 24)
                screen.feed(output.decode("utf-8", "replace"))
                self.assertIn(prompt80 + typed, screen.lines())
                prompt40 = theme.render_prompt(
                    level, resolved, color=False, width=40
                )
                expected40 = prompt40 + typed
                self.assertEqual(len(expected40), len(prompt40) + len(typed))
                self.assertLessEqual(theme._display_width(expected40), 40)
                offset = len(output)
                fcntl.ioctl(
                    master, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 40, 0, 0)
                )
                self.assertTrue(
                    self._round82_wait_for(
                        master, output, expected40.encode("utf-8"),
                        timeout=10, start=offset,
                    ),
                    output.decode("utf-8", "replace"),
                )
                self._round82_read(master, output, 0.1)
                raw40 = bytes(output[offset:])
                clear40 = b"\r\x1b[2K\x1b[1A\r\x1b[2K"
                self.assertEqual(raw40, clear40 + expected40.encode("utf-8"))
                screen.resize(40)
                screen.feed(raw40.decode("utf-8", "replace"))
                rows40 = screen.lines()
                self.assertIn(expected40, rows40)
                index40 = rows40.index(expected40)
                self.assertEqual(rows40[index40 + 1].strip(), "")
                old80 = prompt80 + typed
                stale80a = old80[:40].rstrip()
                stale80b = old80[40:].rstrip()
                self.assertNotIn(stale80a, rows40, "\n".join(rows40))
                self.assertTrue(stale80b)
                self.assertNotIn(stale80b, rows40, "\n".join(rows40))
                self.assertEqual(
                    sum(typed in row for row in rows40), 1, "\n".join(rows40)
                )
                prompt120 = theme.render_prompt(
                    level, resolved, color=False, width=120
                )
                expected120 = prompt120 + typed
                offset = len(output)
                fcntl.ioctl(
                    master, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 120, 0, 0)
                )
                self.assertTrue(
                    self._round82_wait_for(
                        master, output, expected120.encode("utf-8"),
                        timeout=10, start=offset,
                    ),
                    output.decode("utf-8", "replace"),
                )
                self._round82_read(master, output, 0.1)
                raw120 = bytes(output[offset:])
                self.assertEqual(
                    raw120, b"\r\x1b[2K" + expected120.encode("utf-8")
                )
                screen.resize(120)
                screen.feed(raw120.decode("utf-8", "replace"))
                rows120 = screen.lines()
                self.assertIn(expected120, rows120)
                index120 = rows120.index(expected120)
                self.assertEqual(rows120[index120 + 1].strip(), "")
                self.assertFalse(
                    any("…/repo" in row for row in rows120),
                    "\n".join(rows120),
                )
                self.assertNotIn(prompt40, rows120, "\n".join(rows120))
                self.assertEqual(
                    sum(typed in row for row in rows120), 1, "\n".join(rows120)
                )
                self.assertNotIn("MAKE IT BETTER", raw40.decode("utf-8", "replace"))
                self.assertNotIn("MAKE IT BETTER", raw120.decode("utf-8", "replace"))
                os.write(master, b"\x7f" * len(typed) + b"/exit\n")
                deadline = time.monotonic() + 20
                while process.poll() is None and time.monotonic() < deadline:
                    self._round82_read(master, output, 0.05)
                    process.poll()
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                text = output.decode("utf-8", "replace")
                self.assertEqual(process.returncode, 0, text)
                self.assertNotIn("Traceback", text)

    def test_round86_resize_clear_bytes_by_reflow_mode(self):
        repo = self.make_round83_repo("resize-clear-modes")
        resolved = str(repo.resolve())
        typed = "make it better"
        expected_rows = {
            ("1", 80): 2,
            ("1", 120): 3,
            ("0", 80): 1,
            ("0", 120): 1,
        }
        for reflow_value in ("1", "0"):
            for start_width in (80, 120):
                for level in ("Smart", "MAX"):
                    with self.subTest(reflow=reflow_value, start_width=start_width,
                                      level=level):
                        prompt_start = theme.render_prompt(
                            level, resolved, color=False, width=start_width
                        )
                        prompt40 = theme.render_prompt(
                            level, resolved, color=False, width=40
                        )
                        old_line = prompt_start + typed
                        rows = expected_rows[(reflow_value, start_width)]
                        if reflow_value == "1":
                            self.assertEqual(
                                theme._prompt_screen_rows([old_line], 40), rows
                            )
                        else:
                            self.assertGreater(
                                theme._prompt_screen_rows([old_line], 40), rows
                            )
                        expected40 = theme._wrap_prompt_input_lines(
                            prompt40, typed, 40
                        )
                        self.assertEqual(expected40, [prompt40 + typed])
                        clear = "\r\x1b[2K" + "\x1b[1A\r\x1b[2K" * (rows - 1)
                        read_fd, write_fd = os.pipe()
                        self.addCleanup(os.close, read_fd)
                        self.addCleanup(os.close, write_fd)
                        chunks: list[str] = []
                        widths = {"cols": start_width}
                        result: dict[str, object] = {}

                        class _Stream:
                            def write(self, text):
                                chunks.append(text)
                                return len(text)

                            def flush(self):
                                pass

                        stream = _Stream()
                        presenter = SimpleNamespace(
                            level=level, repo=resolved, write=stream.write,
                            env={"NAROTH_TERMINAL_REFLOW": reflow_value},
                        )
                        fake_stdin = SimpleNamespace(fileno=lambda: read_fd)
                        fake_termios = [0, 0, 0, 0, 0, 0, [0] * 8]

                        def written() -> str:
                            return "".join(chunks)

                        def wait_for(marker_text: str, start: int = 0,
                                     timeout: float = 5.0) -> bool:
                            deadline = time.monotonic() + timeout
                            while time.monotonic() < deadline:
                                if marker_text in written()[start:]:
                                    return True
                                time.sleep(0.01)
                            return marker_text in written()[start:]

                        def feed() -> None:
                            def stop() -> None:
                                try:
                                    os.write(write_fd, b"\n")
                                except OSError:
                                    pass

                            if not wait_for(prompt_start):
                                result["error"] = "initial prompt not drawn"
                                stop()
                                return
                            os.write(write_fd, typed.encode("utf-8"))
                            if not wait_for("better"):
                                result["error"] = "typed text not echoed"
                                stop()
                                return
                            mark = len(written())
                            widths["cols"] = 40
                            os.kill(os.getpid(), signal.SIGWINCH)
                            if not wait_for(clear + expected40[0], start=mark):
                                result["error"] = "bad 40-column redraw: " + repr(
                                    written()[mark:]
                                )
                                stop()
                                return
                            time.sleep(0.05)
                            result["raw"] = written()[mark:]
                            stop()

                        thread = threading.Thread(target=feed, daemon=True)
                        with (
                            mock.patch.dict(sys.modules, {"readline": None}),
                            mock.patch.object(sys, "stdin", fake_stdin),
                            mock.patch.object(
                                theme, "_terminal_width", lambda: widths["cols"]
                            ),
                            mock.patch.object(
                                termios, "tcgetattr", return_value=fake_termios
                            ),
                            mock.patch.object(termios, "tcsetattr", return_value=None),
                        ):
                            thread.start()
                            answer = theme._read_tty_prompt_line(
                                presenter, stream, prompt_start
                            )
                            thread.join(timeout=10)
                        self.assertFalse(thread.is_alive())
                        self.assertEqual(answer, typed)
                        self.assertNotIn("error", result, result.get("error"))
                        raw = str(result["raw"])
                        self.assertEqual(raw, clear + expected40[0], repr(raw))
                        self.assertEqual(raw.count("\x1b[1A"), rows - 1)
                        self.assertNotIn("OMNIVARETH", raw, repr(raw))

    def test_round86_reflow_off_pty_preserves_content_rows(self):
        typed = "make it better"
        for level in ("Smart", "MAX"):
            with self.subTest(level=level):
                repo = self.make_round83_repo(f"reflow-off-{level}")
                resolved = str(repo.resolve())
                process, master, _home = self._round82_start_pty(
                    repo, 80, 24, level, controlling_tty=True, reflow="0",
                )
                output = bytearray()
                prompt80 = theme.render_prompt(
                    level, resolved, color=False, width=80
                )
                self.assertTrue(
                    self._round82_wait_for(
                        master, output, prompt80.encode("utf-8"), timeout=25
                    ),
                    output.decode("utf-8", "replace"),
                )
                os.write(master, typed.encode("utf-8"))
                self.assertTrue(
                    self._round82_wait_for(master, output, b"better", timeout=10),
                    output.decode("utf-8", "replace"),
                )
                old_line = prompt80 + typed
                screen = _Round86NoReflowScreen(80, 24)
                screen.feed(output.decode("utf-8", "replace"))
                rows_before = screen.lines()
                prompt_index = len(screen.scroll) + screen.r
                self.assertEqual(rows_before[prompt_index], old_line)
                self.assertTrue(any(row.strip() for row in rows_before[:prompt_index]))
                prompt40 = theme.render_prompt(
                    level, resolved, color=False, width=40
                )
                expected40 = prompt40 + typed
                self.assertLessEqual(len(expected40), 40)
                offset = len(output)
                fcntl.ioctl(
                    master, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 40, 0, 0)
                )
                self.assertTrue(
                    self._round82_wait_for(
                        master, output, expected40.encode("utf-8"),
                        timeout=10, start=offset,
                    ),
                    output.decode("utf-8", "replace"),
                )
                self._round82_read(master, output, 0.1)
                raw40 = bytes(output[offset:])
                self.assertEqual(raw40, b"\r\x1b[2K" + expected40.encode("utf-8"))
                self.assertNotIn(b"\x1b[1A", raw40)
                screen.resize(40)
                content_at_40 = screen.lines()[:prompt_index]
                screen.feed(raw40.decode("utf-8", "replace"))
                rows_after = screen.lines()
                self.assertEqual(rows_after[:prompt_index], content_at_40)
                self.assertTrue(any(row.strip() for row in rows_after[:prompt_index]))
                self.assertTrue(
                    any("OMNIVARETH" in row for row in rows_after[:prompt_index]),
                    "\n".join(rows_after),
                )
                self.assertEqual(rows_after[prompt_index], expected40)
                stale = old_line[:40].rstrip()
                self.assertTrue(stale)
                self.assertNotIn(stale, rows_after, "\n".join(rows_after))
                self.assertNotIn("OMNIVARETH", rows_after[prompt_index])
                self.assertEqual(
                    sum(typed in row for row in rows_after), 1,
                    "\n".join(rows_after),
                )
                os.write(master, b"\x7f" * len(typed) + b"/exit\n")
                deadline = time.monotonic() + 20
                while process.poll() is None and time.monotonic() < deadline:
                    self._round82_read(master, output, 0.05)
                    process.poll()
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                text = output.decode("utf-8", "replace")
                self.assertEqual(process.returncode, 0, text)
                self.assertNotIn("Traceback", text)

    def test_round86_reflow_on_long_typed_text_wraps_without_stray_row(self):
        typed = "make it better now please"
        for start_width in (80, 120):
            for level in ("Smart", "MAX"):
                with self.subTest(start_width=start_width, level=level):
                    repo = self.make_round83_repo(
                        f"reflow-long-{start_width}-{level}"
                    )
                    resolved = str(repo.resolve())
                    process, master, _home = self._round82_start_pty(
                        repo, start_width, 24, level, controlling_tty=True,
                    )
                    output = bytearray()
                    prompt_start = theme.render_prompt(
                        level, resolved, color=False, width=start_width
                    )
                    self.assertTrue(
                        self._round82_wait_for(
                            master, output, prompt_start.encode("utf-8"),
                            timeout=25,
                        ),
                        output.decode("utf-8", "replace"),
                    )
                    os.write(master, typed.encode("utf-8"))
                    self.assertTrue(
                        self._round82_wait_for(
                            master, output, b"please", timeout=10
                        ),
                        output.decode("utf-8", "replace"),
                    )
                    old_line = prompt_start + typed
                    self.assertEqual(
                        theme._prompt_screen_rows([old_line], start_width), 1
                    )
                    prompt40 = theme.render_prompt(
                        level, resolved, color=False, width=40
                    )
                    expected40 = theme._wrap_prompt_input_lines(
                        prompt40, typed, 40
                    )
                    self.assertEqual(len(expected40), 2)
                    self.assertTrue(expected40[0].startswith(prompt40))
                    for line in expected40:
                        self.assertLessEqual(theme._display_width(line), 40)
                    old_rows = theme._prompt_screen_rows([old_line], 40)
                    self.assertGreaterEqual(old_rows, 2)
                    clear = (
                        "\r\x1b[2K" + "\x1b[1A\r\x1b[2K" * (old_rows - 1)
                    ).encode("utf-8")
                    offset = len(output)
                    fcntl.ioctl(
                        master, termios.TIOCSWINSZ,
                        struct.pack("HHHH", 24, 40, 0, 0),
                    )
                    self.assertTrue(
                        self._round82_wait_for(
                            master, output, expected40[-1].encode("utf-8"),
                            timeout=10, start=offset,
                        ),
                        output.decode("utf-8", "replace"),
                    )
                    self._round82_read(master, output, 0.1)
                    raw40 = bytes(output[offset:])
                    expected_raw = (
                        clear
                        + expected40[0].encode("utf-8")
                        + b"\r\r\n"
                        + expected40[1].encode("utf-8")
                    )
                    self.assertEqual(raw40, expected_raw)
                    screen = _Round85ReflowScreen(start_width, 24)
                    screen.feed(output[:offset].decode("utf-8", "replace"))
                    screen.resize(40)
                    screen.feed(raw40.decode("utf-8", "replace"))
                    rows = screen.lines()
                    self.assertIn(expected40[0], rows, "\n".join(rows))
                    index = rows.index(expected40[0])
                    self.assertEqual(rows[index:index + 2], expected40)
                    if index + 2 < len(rows):
                        self.assertEqual(rows[index + 2].strip(), "")
                    self.assertEqual(
                        [row for row in rows if row.startswith(prompt40)],
                        [expected40[0]],
                        "\n".join(rows),
                    )
                    self.assertEqual(
                        sum("please" in row for row in rows), 1,
                        "\n".join(rows),
                    )
                    for chunk_start in range(0, len(old_line), 40):
                        chunk = old_line[chunk_start:chunk_start + 40].rstrip()
                        if len(chunk) > 4:
                            self.assertNotIn(chunk, rows, "\n".join(rows))
                    os.write(master, b"\x7f" * len(typed) + b"/exit\n")
                    deadline = time.monotonic() + 20
                    while process.poll() is None and time.monotonic() < deadline:
                        self._round82_read(master, output, 0.05)
                        process.poll()
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=5)
                    text = output.decode("utf-8", "replace")
                    self.assertEqual(process.returncode, 0, text)
                    self.assertNotIn("Traceback", text)

    def test_round86_reflow_setting_sources_and_status_line(self):
        repo = self.make_round83_repo("reflow-setting")
        resolved = str(repo.resolve())
        for level in levels.LEVEL_NAMES:
            for enabled in (True, False):
                with self.subTest(level=level, enabled=enabled):
                    _title, lines = voice.status_panel(
                        level, level_name=level, repo_text=resolved,
                        chosen_text="explicit", state_text="ready",
                        reflow=enabled,
                    )
                    rows = [
                        line for line in lines
                        if line.strip().lower().startswith("reflow:")
                    ]
                    if level == "MAX":
                        expected = "  REFLOW: " + ("ON" if enabled else "OFF")
                    else:
                        expected = "  reflow: " + ("on" if enabled else "off")
                    self.assertEqual(rows, [expected])
        rc, out, _stream, _session = self._collect_chat(
            repo, "Smart", ["/status", "/exit"], plain=True, env={},
        )
        self.assertEqual(rc, 0)
        flat = self._flat_panel_text(out)
        self.assertIn("reflow: on", flat)
        self.assertNotIn("reflow: off", flat)
        state_dir = self.home / ".naroth"
        state_dir.mkdir(mode=0o700, exist_ok=True)
        state_path = state_dir / "state.json"
        state_path.write_text(json.dumps({"terminal_reflow": 0}) + "\n",
                              encoding="utf-8")
        rc, out, _stream, _session = self._collect_chat(
            repo, "Smart", ["/status", "/exit"], plain=True, env={},
        )
        self.assertEqual(rc, 0)
        self.assertIn("reflow: off", self._flat_panel_text(out))
        self.assertIs(chat.load_user_state(self.home).get("terminal_reflow"), False)
        rc, out, _stream, _session = self._collect_chat(
            repo, "MAX", ["/status", "/exit"], plain=True, env={},
        )
        self.assertEqual(rc, 0)
        self.assertIn("REFLOW: OFF", out)
        rc, out, _stream, _session = self._collect_chat(
            repo, "Smart", ["/status", "/exit"], plain=True,
            env={"NAROTH_TERMINAL_REFLOW": "1"},
        )
        self.assertEqual(rc, 0)
        self.assertIn("reflow: on", self._flat_panel_text(out))
        state_path.write_text(
            json.dumps({"NAROTH_TERMINAL_REFLOW": 0}) + "\n", encoding="utf-8"
        )
        rc, out, _stream, _session = self._collect_chat(
            repo, "Smart", ["/status", "/exit"], plain=True, env={},
        )
        self.assertEqual(rc, 0)
        self.assertIn("reflow: off", self._flat_panel_text(out))
        state_path.write_text(json.dumps({"terminal_reflow": 1}) + "\n",
                              encoding="utf-8")
        rc, out, _stream, _session = self._collect_chat(
            repo, "Smart", ["/status", "/exit"], plain=True,
            env={"NAROTH_TERMINAL_REFLOW": "0"},
        )
        self.assertEqual(rc, 0)
        self.assertIn("reflow: off", self._flat_panel_text(out))
        state_path.unlink()
        cfg_path = repo / ".naroth.json"
        base_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        for cfg_key in config.REFLOW_CONFIG_KEYS:
            with self.subTest(cfg_key=cfg_key):
                cfg = dict(base_cfg)
                cfg[cfg_key] = 0
                cfg_path.write_text(json.dumps(cfg) + "\n", encoding="utf-8")
                rc, out, _stream, _session = self._collect_chat(
                    repo, "Smart", ["/status", "/exit"], plain=True, env={},
                )
                self.assertEqual(rc, 0)
                self.assertIn("reflow: off", self._flat_panel_text(out))
                rc, out, _stream, _session = self._collect_chat(
                    repo, "Smart", ["/status", "/exit"], plain=True,
                    env={"NAROTH_TERMINAL_REFLOW": "1"},
                )
                self.assertEqual(rc, 0)
                self.assertIn("reflow: on", self._flat_panel_text(out))
        self.assertEqual(config.load_config(repo)["test"], base_cfg["test"])
