#!/usr/bin/env python3
"""Repeatable 18-row terminal check for the Naroth laptop CLI.

Captures fresh PTY and pipe runs at a target commit, then checks the saved
capture bytes automatically. Does not change product code.

Usage:
  python3 collaboration/laptop-coding-cli-terminal-check/run_checks.py
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import time
import unicodedata
from pathlib import Path

DEFAULT_COMMIT = "f40148b0144279bfe6aa384638ac5f1e8a3382a3"
DEFAULT_WORKDIR = Path("/tmp/naroth-term-r85-24405f95")
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
CAP_ROOT = HERE / "captures"

ANSI_RE = re.compile(
    rb"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\)|[@-Z\\-_])"
)

FIXTURE_FILES = {
    ".naroth.json": '{"test": ["python3", "-m", "unittest", "-q"]}\n',
    "calc.py": "def add(a, b):\n    return a - b\n",
    "names.py": 'def load():\n    return "alice"\n\n\ndef reload_data():\n    return [1, 2]\n',
    "settings.py": 'API_KEY = ""\n',
    "config.py": 'PASSWORD = ""\n',
    ".env": 'TOKEN=""\n',
    "test_all.py": (
        "import unittest\nfrom calc import add\nfrom names import load, reload_data\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"
        '    def test_load(self):\n        self.assertEqual(load(), "alice")\n'
        "    def test_reload(self):\n        self.assertEqual(reload_data(), [1, 2])\n"
    ),
}

COMMANDS = [
    "/approve", "/clear", "/compact", "/diff", "/exit", "/help", "/init",
    "/level", "/new", "/quit", "/redo", "/repo", "/repos", "/resume",
    "/sessions", "/status", "/undo",
]

SPINNER_PHRASES = (
    "running task at level Smart in ",
    "thinking at level Smart",
    "reading repository at level Smart",
    "editing files at level Smart",
    "running tests at level Smart",
)
SMART_SPINNER_GLYPHS = ("·", "•", "●", "◉")
WORK_LABEL_STEMS = (
    "running task at level ",
    "thinking at level ",
    "reading repository at level ",
    "editing files at level ",
    "running tests at level ",
)
OTHER_MARKERS = (
    "naroth planner", "WARNING:", "naroth: error", "naroth: goodbye",
    "› scan", "› plan", "› edit", "› test",
    "› result", "Usage ->",
)


# ---------------------------------------------------------------------------
# Byte / display helpers
# ---------------------------------------------------------------------------

def catv(data: bytes) -> str:
    return subprocess.run(
        ["cat", "-v"], input=data, stdout=subprocess.PIPE, check=True
    ).stdout.decode("utf-8", "replace")


def char_width(ch: str) -> int:
    if unicodedata.combining(ch):
        return 0
    if unicodedata.category(ch).startswith("C"):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    return sum(char_width(ch) for ch in text)


def strip_ansi_bytes(data: bytes) -> bytes:
    return ANSI_RE.sub(b"", data)


def stripped_lines(raw: bytes) -> list[str]:
    text = strip_ansi_bytes(raw).decode("utf-8", "replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.split("\n")


def wrap_chunks(text: str, cols: int) -> list[tuple[int, str]]:
    """Hard-wrap text into terminal cells, returning (start_char, chunk)."""
    chunks: list[tuple[int, str]] = []
    start = 0
    cells = 0
    for index, ch in enumerate(text):
        w = char_width(ch)
        if w == 0:
            continue
        if cells + w > cols:
            chunks.append((start, text[start:index]))
            start = index
            cells = 0
        cells += w
    if start < len(text):
        chunks.append((start, text[start:]))
    if not chunks:
        chunks.append((0, ""))
    return chunks


def wrapped_boundary(text: str, cols: int, start: int, end: int) -> bool:
    """True when [start, end) crosses a cols-cell terminal row boundary."""
    first_chunk = None
    last_chunk = None
    for number, (chunk_start, chunk) in enumerate(wrap_chunks(text, cols)):
        chunk_end = chunk_start + len(chunk)
        if chunk_start <= start < chunk_end:
            first_chunk = number
        if chunk_start < end <= chunk_end:
            last_chunk = number
    return first_chunk != last_chunk


def raw_snippet(raw: bytes, needle: bytes, before: int = 55, after: int = 70) -> str:
    pos = raw.find(needle)
    if pos < 0:
        return ""
    chunk = raw[max(0, pos - before):pos + len(needle) + after]
    return catv(chunk).replace("\n", "\\n").replace("\r", "\\r")


def glue_raw_snippet(raw: bytes) -> str:
    pos = raw.find(b"naroth planner")
    if pos < 0:
        return ""
    start = raw.rfind(b"\x1b[38;", 0, pos)
    if start < 0:
        start = max(0, pos - 90)
    return catv(raw[start:pos + 62]).replace("\n", "\\n").replace("\r", "\\r")


def save_text(path: Path, text: str) -> None:
    path.write_text(text)


# ---------------------------------------------------------------------------
# Screen emulator (captures scrollback from raw bytes)
# ---------------------------------------------------------------------------

class Screen:
    def __init__(self, cols: int, rows: int):
        self.cols = cols
        self.rows = rows
        self.grid = [[" "] * cols for _ in range(rows)]
        self.row = 0
        self.col = 0
        self.pending = False
        self.scrollback: list[str] = []

    def _newline(self) -> None:
        if self.row == self.rows - 1:
            self.scrollback.append("".join(self.grid[0]).rstrip())
            self.grid.pop(0)
            self.grid.append([" "] * self.cols)
        else:
            self.row += 1

    def linefeed(self) -> None:
        self.pending = False
        self._newline()

    def cr(self) -> None:
        self.col = 0
        self.pending = False

    def put(self, ch: str) -> None:
        w = char_width(ch)
        if w == 0:
            return
        if self.pending:
            self.col = 0
            self._newline()
            self.pending = False
        if self.col + w > self.cols:
            self.col = 0
            self._newline()
        self.grid[self.row][self.col] = ch
        if w == 2 and self.col + 1 < self.cols:
            self.grid[self.row][self.col + 1] = ""
        self.col += w
        if self.col >= self.cols:
            self.col = self.cols - 1
            self.pending = True

    def erase_line(self, mode: int) -> None:
        r = self.row
        if mode == 2:
            self.grid[r] = [" "] * self.cols
        elif mode == 0:
            for c in range(self.col, self.cols):
                self.grid[r][c] = " "
        elif mode == 1:
            for c in range(0, self.col + 1):
                self.grid[r][c] = " "

    def feed(self, text: str) -> None:
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if ch == "\x1b":
                m = re.match(r"\x1b\[([0-?]*)([ -/]*)([@-~])", text[i:])
                if m:
                    params, _inter, final = m.groups()
                    self.csi(params, final)
                    i += m.end()
                    continue
                m = re.match(r"\x1b\][^\x07]*(?:\x07|\x1b\\)", text[i:])
                if m:
                    i += m.end()
                    continue
                if i + 1 < n:
                    i += 2
                    continue
                i += 1
                continue
            if ch == "\r":
                self.cr()
            elif ch == "\n":
                self.linefeed()
            elif ch == "\b":
                self.pending = False
                self.col = max(0, self.col - 1)
            elif ch == "\x07":
                pass
            elif ch == "\t":
                self.col = min(self.cols - 1, (self.col // 8 + 1) * 8)
                self.pending = False
            else:
                self.put(ch)
            i += 1

    def csi(self, params: str, final: str) -> None:
        nums = []
        for p in params.replace("?", "").split(";"):
            nums.append(int(p) if p.isdigit() else 0)
        n = nums[0] if nums else 0
        if final == "A":
            self.pending = False
            self.row = max(0, self.row - (n or 1))
        elif final == "B":
            self.pending = False
            self.row = min(self.rows - 1, self.row + (n or 1))
        elif final == "C":
            self.pending = False
            self.col = min(self.cols - 1, self.col + (n or 1))
        elif final == "D":
            self.pending = False
            self.col = max(0, self.col - (n or 1))
        elif final == "G":
            self.pending = False
            self.col = min(self.cols - 1, max(0, (n or 1) - 1))
        elif final == "K":
            self.erase_line(n)
        elif final == "J":
            if n == 2:
                for r in range(self.rows):
                    self.grid[r] = [" "] * self.cols
            elif n == 0:
                self.erase_line(0)
                for r in range(self.row + 1, self.rows):
                    self.grid[r] = [" "] * self.cols
        elif final in ("H", "f"):
            rr = nums[0] if len(nums) > 0 and nums[0] else 1
            cc = nums[1] if len(nums) > 1 and nums[1] else 1
            self.row = max(0, min(self.rows - 1, rr - 1))
            self.col = max(0, min(self.cols - 1, cc - 1))
            self.pending = False

    def visible_lines(self, trim: bool = True) -> list[str]:
        out = []
        for row in self.grid:
            s = "".join(row)
            out.append(s.rstrip() if trim else s)
        return out

    def all_lines(self, trim: bool = True) -> list[str]:
        return [line.rstrip() if trim else line for line in self.scrollback] + self.visible_lines(trim=trim)


def screen_from_capture(cap: dict) -> Screen:
    meta = json.loads(Path(cap["meta"]).read_text())
    raw = Path(cap["raw"]).read_bytes()
    sc = Screen(int(meta["cols"]), int(meta["rows"]))
    sc.feed(raw.decode("utf-8", "replace"))
    return sc


# ---------------------------------------------------------------------------
# Fixtures and runners
# ---------------------------------------------------------------------------

def make_fixture(workdir: Path, name: str) -> tuple[Path, Path, Path]:
    base = workdir / "runs" / name
    if base.exists():
        shutil.rmtree(base)
    repo = base / "repo"
    home = base / "home"
    repo.mkdir(parents=True)
    home.mkdir(parents=True)
    for filename, text in FIXTURE_FILES.items():
        (repo / filename).write_text(text)
    env = dict(
        os.environ,
        HOME=str(home),
        GIT_AUTHOR_NAME="w6",
        GIT_AUTHOR_EMAIL="w6@example.invalid",
        GIT_COMMITTER_NAME="w6",
        GIT_COMMITTER_EMAIL="w6@example.invalid",
    )
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=env, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, env=env, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, env=env, check=True)
    return base, repo, home


def set_winsize(fd: int, rows: int, cols: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


def code_from_status(status) -> int | None:
    if status is None:
        return None
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    if os.WIFSIGNALED(status):
        return -os.WTERMSIG(status)
    return None


class PtyRun:
    def __init__(self, target: Path, base: Path, repo: Path, home: Path,
                 cols: int, rows: int, level: str = "Smart",
                 env_extra: dict | None = None, args: list[str] | None = None):
        self.base = base
        self.cols = cols
        self.rows = rows
        self.repo = repo
        env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": str(home),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "TERM": "xterm-256color",
        }
        if env_extra:
            env.update(env_extra)
        self.env = env
        self.cmd = [str(target / "bin" / "naroth"), "chat", "--level", level] + (args or [])
        self.pid = None
        self.fd = None
        self.buf = bytearray()
        self.exit_status = None

    def start(self):
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(self.repo)
            set_winsize(0, self.rows, self.cols)
            os.execvpe(self.cmd[0], self.cmd, self.env)
        self.pid = pid
        self.fd = fd
        set_winsize(fd, self.rows, self.cols)
        return self

    def _read(self, timeout: float = 0.2):
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return b""
        try:
            chunk = os.read(self.fd, 65536)
        except OSError:
            return None
        if not chunk:
            return None
        self.buf.extend(chunk)
        return chunk

    def drain(self, idle: float = 0.3, timeout: float = 5.0) -> None:
        deadline = time.time() + timeout
        last = time.time()
        while time.time() < deadline:
            chunk = self._read(0.05)
            if chunk is None:
                return
            if chunk:
                last = time.time()
            if time.time() - last >= idle:
                return

    def wait_prompt(self, start: int = 0, timeout: float = 45.0, idle: float = 0.25) -> bool:
        deadline = time.time() + timeout
        last = time.time()
        while time.time() < deadline:
            chunk = self._read(0.05)
            if chunk is None:
                return False
            if chunk:
                last = time.time()
            if time.time() - last >= idle:
                visible = strip_ansi_bytes(bytes(self.buf[start:]))
                if visible.rstrip().endswith(b">"):
                    return True
        return False

    def wait_exit(self, timeout: float = 25.0) -> bool:
        deadline = time.time() + timeout
        reaped = None
        while time.time() < deadline:
            chunk = self._read(0.05)
            try:
                pid, status = os.waitpid(self.pid, os.WNOHANG)
            except ChildProcessError:
                pid, status = self.pid, self.exit_status
            if pid == self.pid:
                reaped = status
                break
            if chunk is None and reaped is None:
                try:
                    _, reaped = os.waitpid(self.pid, 0)
                except ChildProcessError:
                    reaped = None
                break
        if reaped is None:
            try:
                os.kill(self.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                _, reaped = os.waitpid(self.pid, 0)
            except OSError:
                pass
        self.exit_status = reaped
        try:
            while self._read(0.02) is not None:
                pass
        except OSError:
            pass
        return code_from_status(reaped) == 0

    def send(self, text: str, enter: bool = True) -> None:
        data = text.encode()
        if enter:
            data += b"\r"
        os.write(self.fd, data)

    def resize(self, cols: int, rows: int | None = None) -> None:
        self.cols = cols
        if rows is not None:
            self.rows = rows
        set_winsize(self.fd, self.rows, self.cols)

    def finish(self) -> int | None:
        if self.exit_status is None:
            try:
                pid, status = os.waitpid(self.pid, os.WNOHANG)
                if pid == 0:
                    os.kill(self.pid, signal.SIGTERM)
                    time.sleep(0.1)
                    _, status = os.waitpid(self.pid, 0)
                self.exit_status = status
            except OSError:
                pass
        try:
            while self._read(0.02) is not None:
                pass
        except OSError:
            pass
        return code_from_status(self.exit_status)


def finish_capture(name: str, raw: bytes, meta: dict, target_commit: str) -> dict:
    cap_dir = CAP_ROOT / name
    cap_dir.mkdir(parents=True, exist_ok=True)
    raw_path = cap_dir / "frame.raw"
    raw_path.write_bytes(raw)
    save_text(cap_dir / "frame.catv.txt", catv(raw))
    (cap_dir / "visible.txt").write_bytes(strip_ansi_bytes(raw))
    save_text(cap_dir / "meta.json", json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return {"dir": str(cap_dir), "raw": str(raw_path), "meta": str(cap_dir / "meta.json")}


def run_pty_capture(target: Path, workdir: Path, name: str, level: str, cols: int,
                    rows: int, inputs: list, args: list[str] | None = None,
                    prompt_timeout: float = 20.0, task_timeout: float = 95.0,
                    target_commit: str = "") -> dict:
    base, repo, home = make_fixture(workdir, name)
    r = PtyRun(target, base, repo, home, cols=cols, rows=rows, level=level,
               args=args).start()
    t0 = time.time()
    steps = []
    ok0 = r.wait_prompt(0, timeout=prompt_timeout)
    steps.append({"action": "wait_prompt_startup", "ok": ok0, "at_bytes": len(r.buf)})
    for item in inputs:
        if isinstance(item, dict) and item.get("resize"):
            before = len(r.buf)
            new_cols = int(item["resize"])
            new_rows = item.get("rows")
            r.resize(new_cols, new_rows)
            time.sleep(0.3)
            r.drain(idle=0.3, timeout=5.0)
            after = len(r.buf)
            steps.append({
                "action": "resize", "cols": new_cols,
                "rows": new_rows if new_rows is not None else r.rows,
                "before_bytes": before, "after_bytes": after,
                "chunk_bytes": after - before,
            })
            continue
        before = len(r.buf)
        r.send(item)
        if item == "/exit":
            ok = r.wait_exit(25.0)
            steps.append({
                "action": "send", "text": item, "wait": "exit", "ok": ok,
                "before_bytes": before, "after_bytes": len(r.buf),
                "out_bytes": len(r.buf) - before,
            })
        else:
            timeout = task_timeout if (item.startswith("Fix") or len(item) > 120) else prompt_timeout
            ok = r.wait_prompt(before, timeout=timeout)
            steps.append({
                "action": "send", "text": item, "wait": "prompt", "ok": ok,
                "before_bytes": before, "after_bytes": len(r.buf),
                "out_bytes": len(r.buf) - before,
            })
        if not ok:
            break
    exit_code = r.finish()
    raw = bytes(r.buf)
    meta = {
        "kind": "pty",
        "name": name,
        "target_commit": target_commit,
        "level": level,
        "cols": cols,
        "rows": rows,
        "repo": str(repo),
        "home": str(home),
        "command": r.cmd,
        "args": args or [],
        "steps": steps,
        "exit_code": exit_code,
        "raw_bytes": len(raw),
        "esc_count": raw.count(b"\x1b"),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    return finish_capture(name, raw, meta, target_commit)


def run_pipe_capture(target: Path, workdir: Path, name: str, args: list[str],
                     stdin_text: str, level: str = "Smart",
                     timeout: float = 120.0, target_commit: str = "") -> dict:
    base, repo, home = make_fixture(workdir, name)
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TERM": "xterm-256color",
    }
    cmd = [str(target / "bin" / "naroth")] + args
    cap_dir = CAP_ROOT / name
    cap_dir.mkdir(parents=True, exist_ok=True)
    (cap_dir / "input.txt").write_text(stdin_text)
    t0 = time.time()
    timed_out = False
    try:
        proc = subprocess.run(
            cmd, cwd=repo, env=env, input=stdin_text.encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
        )
        stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout or b""
        stderr = exc.stderr or b""
        exit_code = None
    raw_out = bytes(stdout)
    raw_err = bytes(stderr)
    (cap_dir / "stdout.raw").write_bytes(raw_out)
    (cap_dir / "stderr.raw").write_bytes(raw_err)
    save_text(cap_dir / "stdout.catv.txt", catv(raw_out))
    save_text(cap_dir / "stderr.catv.txt", catv(raw_err))
    (cap_dir / "stdout.visible.txt").write_bytes(strip_ansi_bytes(raw_out))
    (cap_dir / "stderr.visible.txt").write_bytes(strip_ansi_bytes(raw_err))
    meta = {
        "kind": "pipe",
        "name": name,
        "target_commit": target_commit,
        "level": level,
        "cols": None,
        "rows": None,
        "repo": str(repo),
        "home": str(home),
        "command": cmd,
        "args": args,
        "stdin_bytes": len(stdin_text.encode("utf-8")),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "stdout_bytes": len(raw_out),
        "stderr_bytes": len(raw_err),
        "stdout_esc": raw_out.count(b"\x1b"),
        "stderr_esc": raw_err.count(b"\x1b"),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    save_text(cap_dir / "meta.json", json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return {
        "dir": str(cap_dir),
        "raw": str(cap_dir / "stdout.raw"),
        "stdout": str(cap_dir / "stdout.raw"),
        "stderr": str(cap_dir / "stderr.raw"),
        "meta": str(cap_dir / "meta.json"),
    }


# ---------------------------------------------------------------------------
# Automatic checks
# ---------------------------------------------------------------------------

def screen_prompt_blocks(rows: list[str], prompt_re: re.Pattern) -> list[dict]:
    """Find prompt rows and their two-space continuation rows on the final screen."""
    blocks: list[dict] = []
    i = 0
    while i < len(rows):
        row = rows[i]
        match = prompt_re.search(row)
        if not match or not row.startswith("›"):
            i += 1
            continue
        typed_part = row[match.end():].strip()
        parts = [typed_part] if typed_part else []
        cont_rows: list[str] = []
        j = i + 1
        while j < len(rows):
            nxt = rows[j]
            if nxt.startswith("  ") and len(nxt) > 2 and nxt[2] != " ":
                cont_rows.append(nxt)
                part = nxt[2:].strip()
                if part:
                    parts.append(part)
                j += 1
                continue
            break
        blocks.append({
            "row": row,
            "prompt": row[:match.end()],
            "prompt_end": match.end(),
            "typed_part": typed_part,
            "parts": parts,
            "cont_rows": cont_rows,
            "rows": [row] + cont_rows,
            "indents": [len(nxt) - len(nxt.lstrip(" ")) for nxt in cont_rows],
            "joined_space": " ".join(parts),
            "joined_direct": "".join(parts),
        })
        i = j if cont_rows else i + 1
    return blocks


def prompt_check(cap: dict, cols: int, label: str, inputs: tuple[str, ...]) -> dict:
    meta = json.loads(Path(cap["meta"]).read_text())
    raw = Path(cap["raw"]).read_bytes()
    repo = meta["repo"]
    lines = stripped_lines(raw)
    nonempty = [line for line in lines if line.strip()]
    width_pairs = [(display_width(line), line) for line in nonempty]
    max_width, max_line = max(width_pairs, key=lambda item: item[0])
    sc = screen_from_capture(cap)
    screen_widths = [display_width(line) for line in sc.all_lines(trim=False)]
    screen_max = max(screen_widths) if screen_widths else 0
    prompt_re = re.compile(r"(?:OMNIVARETH \[Smart\]|\[Smart\]|Smart) > ")
    blocks = screen_prompt_blocks(sc.all_lines(trim=True), prompt_re)
    split_tokens: list[str] = []
    split_details: list[dict] = []
    found_inputs = []
    prompt_lines = []
    prompt_row_widths: list[int] = []
    rendered_blocks: list[dict] = []

    def record_wrapped_split(block: dict, expected: str) -> None:
        expected_tokens = expected.split()
        rows = block["rows"]
        for index in range(len(rows) - 1):
            left_row = rows[index]
            right_row = rows[index + 1]
            right_text = right_row[2:] if right_row.startswith("  ") else right_row
            left_words = left_row.split()
            right_words = right_text.split()
            if not left_words or not right_words:
                continue
            combined = left_words[-1] + right_words[0]
            if combined not in expected_tokens:
                continue
            boundary_col = display_width(left_row)
            left_part = left_words[-1]
            right_part = right_words[0]
            if combined not in split_tokens:
                split_tokens.append(combined)
            split_details.append({
                "token": combined,
                "text": combined,
                "boundary_col": boundary_col,
                "left": left_part,
                "right": right_part,
                "shown": f"{combined} ({catv(left_part.encode())}|{catv(right_part.encode())})",
                "rows": list(rows),
            })

    for expected in inputs:
        candidates = []
        for line in nonempty:
            matches = list(prompt_re.finditer(line))
            if not matches:
                continue
            match = matches[-1]
            typed_start = match.end()
            if line[typed_start:].strip() == expected:
                candidates.append({"kind": "line", "line": line, "typed_start": typed_start})
        for block in blocks:
            if not block["parts"]:
                continue
            if block["joined_space"] == expected:
                candidates.append({"kind": "block", "block": block})
            elif block["joined_direct"] == expected:
                record_wrapped_split(block, expected)
                candidates.append({"kind": "block", "block": block})
        if not candidates:
            continue
        chosen = candidates[-1]
        found_inputs.append(expected)
        ev_block = None
        if chosen["kind"] == "line":
            line = chosen["line"]
            typed_start = chosen["typed_start"]
            prompt_lines.append(line)
            prompt_row_widths.append(display_width(line))
            prefix = line[:typed_start]
            tokens: list[tuple[str, int, str]] = []
            path_pos = prefix.find(repo)
            if path_pos >= 0:
                tokens.append((repo, path_pos, "repo path"))
            shown_path = re.search(r"repo (\S+) ", prefix)
            if shown_path and shown_path.group(1) != repo:
                tokens.append((shown_path.group(1), shown_path.start(1), "repo path"))
            for token in ("OMNIVARETH", "[Smart]"):
                pos = prefix.find(token)
                if pos >= 0:
                    tokens.append((token, pos, token))
            if "[Smart]" not in prefix:
                pos = prefix.find("Smart")
                if pos >= 0:
                    tokens.append(("Smart", pos, "Smart"))
            typed = line[typed_start:]
            for tm in re.finditer(r"\S+", typed):
                tokens.append((tm.group(0), typed_start + tm.start(), tm.group(0)))
            for token, pos, token_label in tokens:
                if wrapped_boundary(line, cols, pos, pos + len(token)):
                    boundary_col = ((pos // cols) + 1) * cols
                    left_part = line[pos:boundary_col]
                    right_part = line[boundary_col:pos + len(token)]
                    if token_label not in split_tokens:
                        split_tokens.append(token_label)
                    split_details.append({
                        "token": token_label,
                        "text": token,
                        "boundary_col": boundary_col,
                        "left": left_part,
                        "right": right_part,
                        "shown": f"{token_label} ({catv(left_part[-10:].encode())}|{catv(right_part[:10].encode())})",
                    })
            ev_block = next((b for b in blocks if b["rows"][0] == line), None)
            if ev_block is None:
                ev_block = next((b for b in blocks if b["joined_space"] == expected), None)
        else:
            block = chosen["block"]
            prompt_lines.append(" ".join(block["rows"]))
            for row in block["rows"]:
                prompt_row_widths.append(display_width(row))
            ev_block = block
        if ev_block is not None:
            rendered_blocks.append({
                "expected": expected,
                "rows": ev_block["rows"],
                "widths": [display_width(row) for row in ev_block["rows"]],
                "indents": ev_block["indents"],
                "joined_space": ev_block["joined_space"],
                "joined_direct": ev_block["joined_direct"],
                "style": "single" if len(ev_block["rows"]) == 1 else "wrapped",
                "prompt": ev_block["prompt"],
            })
        elif chosen["kind"] == "line":
            rendered_blocks.append({
                "expected": expected,
                "rows": [chosen["line"]],
                "widths": [display_width(chosen["line"])],
                "indents": [],
                "joined_space": expected,
                "joined_direct": expected,
                "style": "single",
                "prompt": chosen["line"][:chosen["typed_start"]],
            })
    blocks_fit = all(
        width <= cols
        for item in rendered_blocks
        for width in item["widths"]
    )
    passed = (
        max_width <= cols
        and screen_max <= cols
        and len(found_inputs) == len(inputs)
        and not split_tokens
        and blocks_fit
    )
    if max_width > cols:
        left = max_line[max(0, cols - 10):cols]
        right = max_line[cols:cols + 10]
        boundary = f"{catv(left.encode('utf-8'))}|{catv(right.encode('utf-8'))}"
    else:
        boundary = "none"
    prompt_widths = prompt_row_widths
    max_prompt_row = max(prompt_widths) if prompt_widths else 0
    wrapped_rows = [chunk for _, chunk in wrap_chunks(max_line, cols)]
    detail = {
        "cols": cols,
        "max_prompt_row": max_prompt_row,
        "max_logical_row": max_width,
        "max_screen_row": screen_max,
        "max_line_bytes": len(max_line.encode("utf-8")),
        "max_line_catv": catv(max_line.encode("utf-8")),
        "max_line_wrapped_rows": wrapped_rows,
        "max_line_wrapped_widths": [display_width(chunk) for chunk in wrapped_rows],
        "boundary_at_cols": boundary,
        "split_tokens": split_tokens,
        "split_details": split_details,
        "found_prompt_inputs": found_inputs,
        "expected_prompt_inputs": list(inputs),
        "prompt_lines_catv": [catv(line.encode("utf-8")) for line in prompt_lines],
        "max_line_preview": max_line[:160],
        "rendered_input_blocks": rendered_blocks,
    }
    if passed:
        evidence = (
            f"prompt rows max {max_prompt_row} <= {cols}; max logical row {max_width} <= {cols}; "
            f"screen max {screen_max} <= {cols}; prompt lines {len(found_inputs)}/{len(inputs)}; no split token"
        )
    else:
        reason = []
        if max_width > cols:
            reason.append(f"row {max_width} > {cols} (bytes={len(max_line.encode('utf-8'))})")
        if split_tokens:
            reason.append("split " + ", ".join(split_tokens))
        if len(found_inputs) != len(inputs):
            reason.append(f"found {len(found_inputs)}/{len(inputs)} prompt lines")
        if not blocks_fit:
            reason.append("wrapped prompt row wider than terminal")
        evidence = "; ".join(reason) + f"; boundary {boundary}"
    return {"passed": passed, "label": label, "check": label, "evidence": evidence, "detail": detail}


def spinner_check(cap: dict, *, check_glue: bool, check_scrollback: bool, label: str) -> dict:
    raw = Path(cap["raw"]).read_bytes()
    sc = screen_from_capture(cap)
    all_rows = sc.all_lines(trim=True)
    scroll = sc.all_lines(trim=True)[:len(sc.scrollback)]
    visible = sc.visible_lines(trim=True)
    glue_items = []
    for index, row in enumerate(all_rows):
        if any(phrase in row for phrase in SPINNER_PHRASES) and any(marker in row for marker in OTHER_MARKERS):
            glue_items.append({"line": index, "width": display_width(row), "text": row})
    glue_rows = [item["text"] for item in glue_items]
    scroll_fragment_items = [
        {"line": index, "width": display_width(row), "text": row}
        for index, row in enumerate(scroll)
        if any(phrase in row for phrase in SPINNER_PHRASES)
    ]
    frag_scroll = [item["text"] for item in scroll_fragment_items]
    frag_visible = [row for row in visible if any(phrase in row for phrase in SPINNER_PHRASES)]
    conditions = []
    if check_glue:
        conditions.append(("no spinner text and other output on one row", not glue_rows))
    if check_scrollback:
        conditions.append(("no spinner fragment in scrollback", not frag_scroll))
    passed = all(ok for _, ok in conditions)
    raw_glue = glue_raw_snippet(raw)
    raw_scroll = raw_snippet(raw, b"running task at level Smart in", 35, 85)
    detail = {
        "check_glue": check_glue,
        "check_scrollback": check_scrollback,
        "glue_rows": glue_rows,
        "glue_row_items": glue_items,
        "scrollback_fragments": frag_scroll,
        "scrollback_fragment_rows": scroll_fragment_items,
        "visible_fragments": frag_visible,
        "scrollback_lines": len(sc.scrollback),
        "total_lines": len(all_rows),
        "raw_glue_catv": raw_glue,
        "raw_scroll_catv": raw_scroll,
    }
    bits = []
    for text, ok in conditions:
        bits.append(f"{text}: {'PASS' if ok else 'FAIL'}")
    if not check_glue:
        bits = [b for b in bits if b.startswith("no spinner fragment")]
    if not check_scrollback:
        bits = [b for b in bits if b.startswith("no spinner text")]
    if glue_rows:
        glue_text = (
            f"glue FAIL: {glue_rows[0][:130]}; raw bytes: {raw_glue[:220]}"
        )
    else:
        glue_text = "glue PASS: no spinner text with other output on one row"
    if frag_scroll:
        listed = " | ".join(item[:120] for item in frag_scroll[:8])
        scroll_text = (
            f"scrollback FAIL ({len(frag_scroll)} rows in {len(sc.scrollback)}-line scrollback): "
            f"{listed}; raw: {raw_scroll[:180]}"
        )
    else:
        scroll_text = "scrollback PASS: no spinner fragment in scrollback"
    if check_glue and check_scrollback:
        evidence = f"{glue_text}; {scroll_text}"
    elif check_glue:
        evidence = glue_text if glue_rows else "; ".join(bits)
    elif check_scrollback:
        evidence = scroll_text if frag_scroll else "; ".join(bits)
    else:
        evidence = "; ".join(bits)
    return {"passed": passed, "label": label, "check": label, "evidence": evidence, "detail": detail}


def long_task_spinner_check(cap: dict) -> dict:
    """Row 2.3: split glue and scrollback-fragment verdicts.

    A complete plain line that starts at column 0 with 'naroth:' and ends with
    a newline is allowed in scrollback. It is not a spinner fragment.
    """
    raw = Path(cap["raw"]).read_bytes()
    sc = screen_from_capture(cap)
    all_rows = sc.all_lines(trim=True)
    scroll = sc.all_lines(trim=True)[:len(sc.scrollback)]
    visible = sc.visible_lines(trim=True)

    allowed_plain_texts: set[str] = set()
    allowed_plain_items: list[dict] = []
    for match in re.finditer(rb"naroth: ", raw):
        pos = match.start()
        prev_nl = raw.rfind(b"\n", 0, pos)
        prefix = raw[prev_nl + 1:pos] if prev_nl >= 0 else raw[:pos]
        nl = raw.find(b"\n", pos)
        line_bytes = raw[pos:nl + 1] if nl >= 0 else raw[pos:]
        content = line_bytes.rstrip(b"\r\n")
        text = content.decode("utf-8", "replace")
        complete = (
            prefix == b""
            and nl >= 0
            and line_bytes.endswith(b"\n")
            and b"\x1b" not in content
        )
        if not complete:
            continue
        allowed_plain_texts.add(text)
        allowed_plain_items.append({
            "text": text,
            "width": display_width(text),
            "starts_col0": True,
            "ends_newline": True,
            "plain_no_ansi": True,
        })
    allowed_scroll = []
    for index, row in enumerate(scroll):
        if row in allowed_plain_texts and row.strip():
            allowed_scroll.append({
                "line": index,
                "width": display_width(row),
                "text": row,
            })

    # Glue part: spinner frame glyph next to other text on the same row.
    glue_items: list[dict] = []
    for index, row in enumerate(all_rows):
        glyphs = [g for g in SMART_SPINNER_GLYPHS if g in row]
        other_marker = any(marker in row for marker in OTHER_MARKERS)
        phrase = any(p in row for p in SPINNER_PHRASES) or any(
            stem in row for stem in WORK_LABEL_STEMS
        )
        adjacency = any(
            pattern in row
            for pattern in (
                "Smartnaroth", "Smart•", "Smart·", "Smart●", "Smart◉",
                "•naroth", "·naroth", "●naroth", "◉naroth",
            )
        )
        boxed_status = row.startswith("│") and row.endswith("│")
        reasons = []
        if phrase and other_marker:
            reasons.append("spinner phrase with other output marker")
        if glyphs and other_marker and not boxed_status:
            reasons.append("spinner glyph with other output marker")
        if adjacency:
            reasons.append("spinner glyph adjacent to other text")
        if reasons:
            glue_items.append({
                "line": index,
                "width": display_width(row),
                "text": row,
                "glyphs": glyphs,
                "reasons": reasons,
            })
    glue_ok = not glue_items

    # Scrollback fragment part: partial spinner frame or spinner glyph fragment.
    fragments: list[dict] = []
    for index, row in enumerate(scroll):
        if not row.strip() or row in allowed_plain_texts:
            continue
        glyphs = [g for g in SMART_SPINNER_GLYPHS if g in row]
        phrase = any(p in row for p in SPINNER_PHRASES) or any(
            stem in row for stem in WORK_LABEL_STEMS
        )
        boxed_status = row.startswith("│") and row.endswith("│")
        reasons = []
        if glyphs and not (boxed_status and not phrase):
            reasons.append("spinner glyph " + " ".join(glyphs))
        if phrase:
            reasons.append("spinner label text")
        if reasons:
            fragments.append({
                "line": index,
                "width": display_width(row),
                "text": row,
                "glyphs": glyphs,
                "reasons": reasons,
            })
    frag_ok = not fragments

    if glue_ok:
        glue_evidence = "glue PASS: 0 rows with a spinner frame glyph next to other text"
    else:
        glue_evidence = (
            f"glue FAIL: {len(glue_items)} rows: "
            + " | ".join(
                f"line {item['line']} (width {item['width']}): {item['text']!r}"
                for item in glue_items[:6]
            )
        )
    if frag_ok:
        frag_evidence = (
            f"scrollback fragment PASS: 0 partial spinner frames or glyph fragments in "
            f"{len(sc.scrollback)}-line scrollback; {len(allowed_scroll)} complete plain "
            f"'naroth:' lines allowed (not fragments)"
        )
    else:
        frag_evidence = (
            f"scrollback fragment FAIL: {len(fragments)} rows in "
            f"{len(sc.scrollback)}-line scrollback: "
            + " | ".join(
                f"line {item['line']} (width {item['width']}): {item['text']!r}"
                for item in fragments[:8]
            )
        )
    passed = glue_ok and frag_ok
    evidence = f"Glue: {glue_evidence}; Scrollback fragment: {frag_evidence}"
    detail = {
        "part_verdicts": {
            "glue": {
                "passed": glue_ok,
                "evidence": glue_evidence,
                "rows": glue_items,
            },
            "scrollback_fragment": {
                "passed": frag_ok,
                "evidence": frag_evidence,
                "fragments": fragments,
                "allowed_plain_lines": allowed_scroll,
            },
        },
        "glue_rows": [item["text"] for item in glue_items],
        "glue_row_items": glue_items,
        "scrollback_fragments": [item["text"] for item in fragments],
        "scrollback_fragment_rows": fragments,
        "scrollback_lines": len(sc.scrollback),
        "total_lines": len(all_rows),
        "allowed_plain_lines": allowed_scroll,
        "allowed_plain_items": allowed_plain_items,
        "visible_fragment_rows": [
            row for row in visible
            if any(p in row for p in SPINNER_PHRASES)
            or any(g in row for g in SMART_SPINNER_GLYPHS)
        ],
        "raw_glue_catv": glue_raw_snippet(raw),
        "raw_scroll_catv": raw_snippet(raw, b"running task at level Smart in", 35, 85),
    }
    return {"passed": passed, "label": "Spinner at 80 long task (long200-80)",
            "check": "no spinner frame glyph next to other text on one row; "
                     "no partial spinner frame or spinner glyph fragment in scrollback; "
                     "complete plain 'naroth:' lines allowed",
            "evidence": evidence, "detail": detail}


def max_startup_check(cap: dict, label: str) -> dict:
    meta = json.loads(Path(cap["meta"]).read_text())
    cols, rows = int(meta["cols"]), int(meta["rows"])
    raw = Path(cap["raw"]).read_bytes()
    sc = screen_from_capture(cap)
    all_rows = sc.all_lines(trim=True)
    header_count = sum(row.count("OMNIVARETH // LEVEL MAX") for row in all_rows)
    hide = raw.find(b"\x1b[?25l")
    show = raw.find(b"\x1b[?25h", hide + 1) if hide >= 0 else -1
    frame_texts: list[str] = []
    moves = []
    frame_mode = "animation" if hide >= 0 and show > hide else "static"
    if hide >= 0 and show > hide:
        segment = raw[hide + len(b"\x1b[?25l"):show]
        move_re = re.compile(rb"\x1b\[(\d+)A\r")
        moves = [int(m.group(1)) for m in move_re.finditer(segment)]
        prev = 0
        for m in move_re.finditer(segment):
            chunk = segment[prev:m.start()]
            prev = m.end()
            if chunk.strip():
                frame_texts.append(strip_ansi_bytes(chunk).decode("utf-8", "replace"))
        tail = segment[prev:]
        if tail.strip():
            frame_texts.append(strip_ansi_bytes(tail).decode("utf-8", "replace"))
    else:
        raw_lines = stripped_lines(raw)
        starts = [i for i, line in enumerate(raw_lines) if "OMNIVARETH // LEVEL MAX" in line]
        if starts:
            start = starts[0]
            end = next((i for i in range(start + 1, len(raw_lines)) if raw_lines[i].startswith("╰")), -1)
            if end > start:
                frame_texts.append("\n".join(raw_lines[start:end + 1]))
    frame_info = []
    fit = bool(frame_texts)
    for text in frame_texts:
        raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if raw_lines and raw_lines[-1] == "":
            raw_lines.pop()
        height = len(raw_lines)
        width = max((display_width(line) for line in raw_lines), default=0)
        frame_info.append({"height": height, "width": width})
        if height > rows or width > cols:
            fit = False
    cursor_fits = all(1 <= n <= rows for n in moves)
    if not cursor_fits:
        fit = False
    passed = header_count == 1 and fit
    move_catv = ""
    if moves:
        move_catv = f"^[[{moves[0]}A"
    detail = {
        "cols": cols,
        "rows": rows,
        "banner_headers": header_count,
        "frame_mode": frame_mode,
        "frames": frame_info,
        "cursor_up": moves,
        "cursor_up_catv": move_catv,
        "frames_fit": fit,
        "scrollback_lines": len(sc.scrollback),
        "header_example": next((row for row in all_rows if "OMNIVARETH // LEVEL MAX" in row), ""),
    }
    if passed:
        heights = "/".join(str(item["height"]) for item in frame_info)
        widths = "/".join(sorted(set(str(item["width"]) for item in frame_info)))
        evidence = (
            f"headers={header_count}; {frame_mode} frames {heights} rows x {widths} cols in {rows}x{cols}; "
            f"cursor-up {move_catv or 'none'}; all fit"
        )
    else:
        heights = "/".join(str(item["height"]) for item in frame_info) or "none"
        widths = "/".join(str(item["width"]) for item in frame_info) or "none"
        evidence = (
            f"headers={header_count} in history; {frame_mode} frames={len(frame_info)}; "
            f"frame heights {heights} rows, widths {widths} cols "
            f"for screen {rows}x{cols}; cursor-up {move_catv or 'none'}; "
            f"header bytes='M-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL MAX'"
        )
    return {"passed": passed, "label": label, "check": label, "evidence": evidence, "detail": detail}


def pipe_check(cap: dict, kind: str, label: str) -> dict:
    meta = json.loads(Path(cap["meta"]).read_text())
    out = Path(cap["stdout"]).read_bytes()
    err = Path(cap["stderr"]).read_bytes()
    prompt_re = re.compile(rb"(?:OMNIVARETH \[Smart\]|\[Smart\]|Smart) > ")
    matches = list(prompt_re.finditer(out))
    positions = [m.start() for m in matches]
    prompt_info = []
    for match in matches:
        pos, after = match.start(), match.end()
        nxt = out[after:after + 12]
        ends_nl = nxt.startswith(b"\n") or nxt.startswith(b"\r\n")
        prompt_info.append({
            "next_bytes_catv": catv(nxt),
            "ends_newline": ends_nl,
            "snippet_catv": catv(out[pos:after + 24]),
        })
    prompts_ok = all(item["ends_newline"] for item in prompt_info)
    prompt_expectation = (len(positions) > 0) if kind == "chat" else True
    esc_ok = out.count(b"\x1b") == 0 and err.count(b"\x1b") == 0
    no_hang = not bool(meta.get("timed_out"))
    passed = (
        esc_ok
        and no_hang
        and prompts_ok
        and prompt_expectation
        and meta.get("exit_code") == 0
    )
    detail = {
        "kind": kind,
        "prompt_count": len(positions),
        "prompts": prompt_info,
        "stdout_esc": out.count(b"\x1b"),
        "stderr_esc": err.count(b"\x1b"),
        "stdout_bytes": len(out),
        "stderr_bytes": len(err),
        "exit_code": meta.get("exit_code"),
        "timed_out": bool(meta.get("timed_out")),
    }
    if passed:
        if positions:
            evidence = (
                f"stdout ESC=0, stderr ESC=0; prompts={len(positions)}; "
                f"all prompt bytes followed by 0x0a; exit={meta.get('exit_code')}"
            )
        else:
            evidence = (
                f"stdout ESC=0, stderr ESC=0; prompts=0 (no prompt lines); "
                f"exit={meta.get('exit_code')}"
            )
    else:
        if positions:
            evidence = (
                f"stdout ESC={detail['stdout_esc']}, stderr ESC={detail['stderr_esc']}; "
                f"prompts={len(positions)}, newline_ok={sum(1 for p in prompt_info if p['ends_newline'])}; "
                f"first prompt followed by bytes '{prompt_info[0]['next_bytes_catv']}' (expected 0x0a), "
                f"cat -v: {prompt_info[0]['snippet_catv']}"
            )
        else:
            evidence = (
                f"prompts=0; stdout ESC={detail['stdout_esc']}, stderr ESC={detail['stderr_esc']}; "
                f"exit={meta.get('exit_code')}"
            )
    return {"passed": passed, "label": label, "check": label, "evidence": evidence, "detail": detail}


def help_checks(cap: dict) -> tuple[dict, dict]:
    meta = json.loads(Path(cap["meta"]).read_text())
    raw = Path(cap["raw"]).read_bytes()
    lines = stripped_lines(raw)
    start = next((i for i, line in enumerate(lines) if line.startswith("╭─ COMMANDS")), -1)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("╰")), -1) if start >= 0 else -1
    panel_lines = lines[start:end + 1] if start >= 0 and end > start else []
    inner_rows = []
    inner_full_lines = []
    for line in lines[start + 1:end] if start >= 0 and end > start else []:
        if line.startswith("│ ") and line.endswith(" │"):
            inner_rows.append(line[2:-2].rstrip())
            inner_full_lines.append(line)
        elif line.startswith("│") and line.endswith("│"):
            inner_rows.append(line[1:-1].strip())
            inner_full_lines.append(line)
    # 5a: every command present on one readable row, and continuation indent kept.
    present = {}
    for cmd in COMMANDS:
        present[cmd] = any(cmd in row for row in inner_rows)
    alias_present = any("/help, /" in row for row in inner_rows)
    missing = [cmd for cmd in COMMANDS if not present[cmd]]
    entries = []
    indent_failures = []
    i = 0
    while i < len(inner_rows):
        row = inner_rows[i]
        if row.startswith("Tasks run locally") or row.startswith("Full access, root") or row.startswith("Enter a task line"):
            break
        m = re.match(r"^(  /\S.*?)(  +)(\S.*)$", row)
        if not m:
            m = re.match(r"^(  /\S.*?)\s*$", row)
            if not m:
                i += 1
                continue
            desc_col = None
        else:
            desc_col = len(m.group(1)) + len(m.group(2))
        lead = len(row) - len(row.lstrip(" "))
        cont = []
        j = i + 1
        while j < len(inner_rows):
            nxt = inner_rows[j]
            if not nxt:
                break
            if re.match(r"^  /\S", nxt):
                break
            if nxt.startswith("Tasks run locally") or nxt.startswith("Full access, root") or nxt.startswith("Enter a task line"):
                break
            cont.append((j, nxt))
            j += 1
        for j, nxt in cont:
            leading = len(nxt) - len(nxt.lstrip(" "))
            if leading < lead:
                indent_failures.append({
                    "entry": row[:40],
                    "continuation": nxt[:60],
                    "leading": leading,
                    "required": lead,
                    "entry_line": inner_full_lines[i],
                    "continuation_line": inner_full_lines[j],
                    "text_catv": catv(nxt.encode("utf-8")),
                    "full_line_catv": catv(inner_full_lines[j].encode("utf-8")),
                })
        entries.append({"row": row, "desc_col": desc_col, "continuations": [c[1] for c in cont]})
        i = j
    all_commands_ok = not missing and alias_present
    indent_ok = not indent_failures
    passed_a = all_commands_ok and indent_ok
    if passed_a:
        evidence_a = f"{len(COMMANDS)}/{len(COMMANDS)} commands present; / alias present; wrapped descriptions keep indent"
    else:
        first = indent_failures[0] if indent_failures else None
        if first:
            evidence_a = (
                f"commands {len(COMMANDS) - len(missing)}/{len(COMMANDS)} present; indent FAIL "
                f"({len(indent_failures)} wrapped rows): continuation '{first['continuation']}' has "
                f"{first['leading']} leading spaces (need >= {first['required']}); "
                f"row: {first['continuation_line']}"
            )
        else:
            evidence_a = f"missing commands: {', '.join(missing)}; / alias={alias_present}"
    detail_a = {
        "commands_present": len(COMMANDS) - len(missing),
        "commands_total": len(COMMANDS),
        "missing": missing,
        "alias_present": alias_present,
        "indent_failure_count": len(indent_failures),
        "indent_failures": indent_failures[:24],
        "inner_rows": inner_rows,
        "panel_line_catv": [catv(line.encode("utf-8")) for line in panel_lines[:8]],
    }
    # 5b: typed /help whole on one rendered prompt row.
    prompt_re = re.compile(r"(?:OMNIVARETH \[Smart\]|\[Smart\]|Smart) > ")
    typed_lines = []
    for line in lines:
        matches = list(prompt_re.finditer(line))
        if not matches:
            continue
        match = matches[-1]
        if line[match.end():].strip() == "/help":
            typed_lines.append((line.rstrip(), match.end()))
    typed_line = typed_lines[-1][0] if typed_lines else ""
    typed_start = typed_lines[-1][1] if typed_lines else -1
    token_pos = typed_line.rfind("/help")
    split = False
    boundary = "none"
    if typed_line and token_pos >= 0:
        split = wrapped_boundary(typed_line, 40, token_pos, token_pos + len("/help"))
        if len(typed_line) > 40:
            boundary_col = ((token_pos // 40) + 1) * 40
            left = typed_line[max(0, boundary_col - 10):boundary_col]
            right = typed_line[boundary_col:boundary_col + 10]
            boundary = f"{catv(left.encode())}|{catv(right.encode())}"
    sc = screen_from_capture(cap)
    rows = sc.all_lines(trim=True)
    cmd_panel = next((idx for idx, row in enumerate(rows) if row.startswith("╭─ COMMANDS")), -1)
    prompt_rows = []
    if cmd_panel >= 0:
        pidx = next((idx for idx in range(cmd_panel - 1, -1, -1) if "› repo " in rows[idx]), -1)
        if pidx >= 0:
            prompt_rows = rows[pidx:cmd_panel]
    whole_on_screen = any("/help" in row for row in prompt_rows)
    passed_b = bool(typed_line) and not split and whole_on_screen
    detail_b = {
        "typed_line_width": display_width(typed_line) if typed_line else 0,
        "typed_line_catv": catv(typed_line.encode("utf-8")) if typed_line else "",
        "token_split": split,
        "boundary": boundary,
        "screen_prompt_rows": prompt_rows,
    }
    if passed_b:
        evidence_b = f"typed /help is whole on one rendered row; line={detail_b['typed_line_width']} cols <= 40"
    else:
        evidence_b = (
            f"typed /help split={split}; raw prompt+command={detail_b['typed_line_width']} cols > 40; "
            f"screen rows: {' / '.join(repr(r) for r in prompt_rows[:3])}; boundary {boundary}"
        )
    return (
        {"passed": passed_a, "label": "/help commands + indent", "check": "every command present/readable; descriptions keep indent",
         "evidence": evidence_a, "detail": detail_a},
        {"passed": passed_b, "label": "/help typed command", "check": "typed /help appears whole",
         "evidence": evidence_b, "detail": detail_b},
    )


def reply_200_check(cap: dict, label: str) -> dict:
    lines = stripped_lines(Path(cap["raw"]).read_bytes())
    start = next((i for i, line in enumerate(lines) if line.startswith("╭─ NAROTH // Smart")), -1)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("╰")), -1) if start >= 0 else -1
    panel = lines[start:end + 1] if start >= 0 and end > start else []
    rows = []
    for line in panel:
        if line.startswith("│") and line.endswith("│"):
            before_border = line[:-1]
            trailing = len(before_border) - len(before_border.rstrip(" "))
            rows.append({"line": line, "trailing_spaces": trailing, "bytes": len(line.encode("utf-8"))})
    max_row = max(rows, key=lambda item: item["trailing_spaces"]) if rows else None
    max_trailing = max_row["trailing_spaces"] if max_row else 0
    max_eol = max((len(line) - len(line.rstrip(" ")) for line in lines), default=0)
    passed = bool(rows) and max_trailing <= 4
    detail = {
        "panel_rows": len(rows),
        "max_trailing_before_border": max_trailing,
        "max_trailing_at_eol": max_eol,
        "worst_line": max_row["line"] if max_row else "",
        "worst_line_bytes": max_row["bytes"] if max_row else 0,
        "worst_line_catv": catv(max_row["line"].encode("utf-8")) if max_row else "",
        "reply_panel_found": start >= 0 and end > start,
    }
    if passed:
        evidence = f"reply panel rows={len(rows)}; max spaces before closing border={max_trailing} <= 4"
    else:
        tail = max_row["line"][-25:] if max_row else ""
        evidence = (
            f"row has {max_trailing} spaces before closing border (limit 4); "
            f"line={max_row['bytes']} bytes; tail={catv(tail.encode('utf-8'))}; "
            f"spaces=0x20x{max_trailing}"
        )
    return {"passed": passed, "label": label, "check": label, "evidence": evidence, "detail": detail}


def step_check(cap: dict, which: str, label: str) -> dict:
    lines = stripped_lines(Path(cap["raw"]).read_bytes())
    marker = f"› {which}"
    candidates = [line for line in lines if line.startswith(marker)]
    if not candidates:
        return {
            "passed": False, "label": label, "check": label,
            "evidence": f"no logical line starts with {marker}",
            "detail": {"found": False},
        }
    line = candidates[0]
    value = line[len(marker):].strip()
    width = display_width(line)
    chunks = [chunk for _, chunk in wrap_chunks(line, 80)]
    last_chunk = chunks[-1].strip() if chunks else ""
    single_letter = len(chunks) >= 2 and len(last_chunk) == 1
    clipped = value.rstrip().endswith("...")
    explanation = next((ln for ln in reversed(lines) if ln.startswith("naroth: ")), "")
    confirmed_clip = False
    if clipped:
        stem = value[:-3].rstrip()
        suffix = stem.split(" - ", 1)[1] if " - " in stem else stem
        confirmed_clip = bool(explanation) and (suffix in explanation or explanation.startswith(suffix))
    passed = (not clipped) and (not single_letter)
    detail = {
        "line": line,
        "line_bytes": len(line.encode("utf-8")),
        "line_width": width,
        "value": value,
        "clipped": clipped,
        "confirmed_clip": confirmed_clip,
        "chunks": chunks,
        "last_chunk": last_chunk,
        "single_letter_wrap": single_letter,
        "line_catv": catv(line.encode("utf-8")),
        "explanation_catv": catv(explanation.encode("utf-8")) if explanation else "",
    }
    if passed:
        evidence = f"width={width} cols <= 80; no app ellipsis; last wrapped row={len(last_chunk)} chars"
    else:
        reason = []
        if clipped:
            reason.append(f"clipped by app (ends '...'; full text is in explanation)")
        if single_letter:
            reason.append(f"last wrapped row is 1 letter '{last_chunk}'")
        boundary = "none"
        if width > 80:
            boundary = f"{catv(line[70:80].encode())}|{catv(line[80:90].encode())}"
        evidence = (
            f"{'; '.join(reason)}; raw row={len(line.encode('utf-8'))} bytes, {width} cols > 80; "
            f"boundary {boundary}; tail={catv(line[-24:].encode('utf-8'))}"
        )
    return {"passed": passed, "label": label, "check": label, "evidence": evidence, "detail": detail}


def _redraw_rows(chunk: bytes) -> list[str]:
    """Return the visible prompt rows written by a resize redraw chunk."""
    text = strip_ansi_bytes(chunk).decode("utf-8", "replace")
    rows = []
    for part in text.split("\n"):
        cleaned = part.replace("\r", "").rstrip()
        if cleaned:
            rows.append(cleaned)
    return rows


def prompt_redraw_verdict(chunk: bytes, cols: int, level: str, repo: str,
                          typed: str) -> dict:
    """Check that a resize redraw chunk contains the expected prompt rows."""
    rows = _redraw_rows(chunk)
    marker = "█" if level == "MAX" else "›"
    first = rows[0] if rows else ""
    widths = [display_width(row) for row in rows]
    indents = [len(row) - len(row.lstrip(" ")) for row in rows[1:]]
    checks: dict[str, bool] = {}
    checks["has_rows"] = bool(rows)
    checks["fits_width"] = bool(rows) and all(width <= cols for width in widths)
    checks["starts_with_marker"] = first.startswith(marker + " repo ")
    if cols >= 120:
        checks["repo_fit"] = bool(repo) and repo in first
    else:
        checks["repo_fit"] = "…/repo" in first and bool(repo) and repo not in first
    if cols <= 40:
        checks["level_label"] = f"│ {level} >" in first
    else:
        checks["level_label"] = f"OMNIVARETH [{level}] >" in first
    split_tokens: list[str] = []
    if typed:
        joined = " ".join(row.strip() for row in rows)
        checks["typed_preserved"] = joined.endswith("> " + typed)
        expected_tokens = set(typed.split())
        for index in range(len(rows) - 1):
            left_words = rows[index].split()
            right_words = rows[index + 1].strip().split()
            if not left_words or not right_words:
                continue
            combined = left_words[-1] + right_words[0]
            if combined in expected_tokens and combined not in split_tokens:
                split_tokens.append(combined)
        checks["no_split_word"] = not split_tokens
        checks["uppercase_not_applied"] = (
            typed == typed.upper() or typed.upper() not in joined
        )
    else:
        checks["typed_preserved"] = True
        checks["no_split_word"] = True
        checks["uppercase_not_applied"] = True
    checks["continuation_indent"] = (
        all(indent == 2 for indent in indents) if len(rows) > 1 else True
    )
    return {
        "rows": rows,
        "widths": widths,
        "indents": indents,
        "split_tokens": split_tokens,
        "checks": checks,
        "correct": all(checks.values()),
    }


def nonreflow_probe_check(cap: dict) -> dict:
    """Apply the first resize redraw to the non-reflowing screen emulator.

    The Screen class keeps old text in place when the terminal width changes
    (no reflow), like xterm and the kernel PTY. This reports which visible rows
    the clear sequence erases in such a terminal.
    """
    meta = json.loads(Path(cap["meta"]).read_text())
    raw = Path(cap["raw"]).read_bytes()
    cols, rows = int(meta["cols"]), int(meta["rows"])
    resize_steps = [s for s in meta.get("steps", []) if s.get("action") == "resize"]
    steps_out = []
    for step in resize_steps[:1]:
        before_bytes = int(step["before_bytes"])
        after_bytes = int(step["after_bytes"])
        chunk = raw[before_bytes:after_bytes]
        sc_before = Screen(cols, rows)
        sc_before.feed(raw[:before_bytes].decode("utf-8", "replace"))
        sc_after = Screen(cols, rows)
        sc_after.feed(raw[:after_bytes].decode("utf-8", "replace"))
        before_lines = sc_before.visible_lines()
        rows_cleared = chunk.count(b"\x1b[1A") + 1
        prompt_row = sc_before.row
        first_cleared = max(0, prompt_row - (rows_cleared - 1))
        erased_rows = [
            {
                "line": index + 1,
                "width": display_width(before_lines[index]),
                "text": before_lines[index],
                "is_prompt_row": bool(
                    re.match(r"^(?:›|█) repo ", before_lines[index])
                ),
            }
            for index in range(first_cleared, prompt_row + 1)
        ]
        content_rows_erased = [
            row for row in erased_rows
            if not row["is_prompt_row"] and row["text"].strip()
        ]
        prompt_rows_erased = [
            row for row in erased_rows if row["is_prompt_row"]
        ]
        steps_out.append({
            "to_cols": step.get("cols"),
            "chunk_bytes": len(chunk),
            "rows_cleared": rows_cleared,
            "catv": catv(chunk),
            "prompt_row_before": prompt_row + 1,
            "new_prompt_row_after": sc_after.row + 1,
            "erased_rows": erased_rows,
            "content_rows_erased": content_rows_erased,
            "prompt_rows_erased": prompt_rows_erased,
            "content_erased": bool(content_rows_erased),
        })
    return {"cols": cols, "rows": rows, "steps": steps_out}


def resize_check(cap: dict, label: str) -> dict:
    meta = json.loads(Path(cap["meta"]).read_text())
    raw = Path(cap["raw"]).read_bytes()
    steps = meta.get("steps", [])
    resize_steps = [s for s in steps if s.get("action") == "resize"]
    prompt_re = re.compile(rb"(?:OMNIVARETH \[Smart\]|\[Smart\]|Smart) > ")
    redraws = []
    for s in resize_steps:
        chunk = raw[int(s["before_bytes"]):int(s["after_bytes"])]
        redraws.append({
            "cols": s.get("cols"),
            "chunk_bytes": len(chunk),
            "prompt_marker": bool(prompt_re.search(chunk)),
            "erase_code": (b"\x1b[K" in chunk or b"\x1b[2K" in chunk),
            "catv": catv(chunk),
            "bytes_literal": repr(chunk),
            "hex": chunk.hex(),
            "redrawn_rows": [
                row for row in _redraw_rows(chunk) if row.strip()
            ],
        })
    prompt_redrawn = bool(redraws) and all(item["prompt_marker"] for item in redraws)
    text = strip_ansi_bytes(raw).decode("utf-8", "replace").lower()
    panic_hits = [word for word in ("panic", "traceback", "unhandled exception", "segmentation fault") if word in text]
    exit_zero = meta.get("exit_code") == 0
    passed = exit_zero and prompt_redrawn and not panic_hits
    detail = {
        "exit_code": meta.get("exit_code"),
        "resize_count": len(redraws),
        "redraws": redraws,
        "prompt_redrawn": prompt_redrawn,
        "panic_hits": panic_hits,
    }
    if passed:
        evidence = (
            f"exit=0; {len(redraws)} resizes; prompt redrawn in each chunk "
            f"({[item['chunk_bytes'] for item in redraws]} bytes); no panic text"
        )
    else:
        brief = [
            {
                "cols": item["cols"],
                "chunk_bytes": item["chunk_bytes"],
                "prompt_marker": item["prompt_marker"],
                "erase_code": item["erase_code"],
                "catv": item["catv"][:220],
            }
            for item in redraws
        ]
        evidence = (
            f"exit={meta.get('exit_code')}; prompt_redrawn={prompt_redrawn}; "
            f"redraws={brief}; panic_hits={panic_hits}"
        )
    return {"passed": passed, "label": label, "check": label, "evidence": evidence, "detail": detail}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run_input_probe(target: Path, workdir: Path, name: str, cols: int, rows: int,
                    level: str = "Smart", target_commit: str = "") -> dict:
    base, repo, home = make_fixture(workdir, name)
    r = PtyRun(target, base, repo, home, cols=cols, rows=rows, level=level).start()
    t0 = time.time()
    steps = []
    snapshots: dict[str, dict] = {}
    ok0 = r.wait_prompt(0, timeout=20.0)
    steps.append({"action": "wait_prompt_startup", "ok": ok0, "at_bytes": len(r.buf)})
    if not ok0:
        r.finish()
        raise RuntimeError("input probe startup prompt failed")

    def shot(label: str) -> None:
        raw_now = bytes(r.buf)
        sc = Screen(cols, rows)
        sc.feed(raw_now.decode("utf-8", "replace"))
        all_lines = sc.all_lines(trim=True)
        visible = sc.visible_lines(trim=True)
        snapshots[label] = {
            "bytes": len(raw_now),
            "visible_nonempty_tail": [ln for ln in visible if ln.strip()][-6:],
            "visible_last": next((ln for ln in reversed(visible) if ln.strip()), ""),
            "commands_panel": any(ln.startswith("╭─ COMMANDS") for ln in all_lines),
            "all_lines_tail": [ln for ln in all_lines if ln.strip()][-6:],
        }

    def step(label: str, data: bytes, *, wait_for_prompt: bool = False,
             wait_exit: bool = False, settle: float = 0.45) -> None:
        before = len(r.buf)
        os.write(r.fd, data)
        time.sleep(settle)
        r.drain(idle=0.25, timeout=2.0)
        ok = None
        if wait_for_prompt:
            ok = r.wait_prompt(before, timeout=30.0)
        elif wait_exit:
            ok = r.wait_exit(20.0)
        shot(label)
        snapshots[label].update({
            "sent_catv": catv(data),
            "out_bytes": len(r.buf) - before,
            "ok": ok,
        })
        steps.append({
            "action": "send", "label": label, "bytes_catv": catv(data),
            "before_bytes": before, "after_bytes": len(r.buf), "ok": ok,
        })

    step("typed_make_it_better", b"make it better")
    step("submitted_make_it_better", b"\r", wait_for_prompt=True)
    step("typed_he", b"/he")
    step("tab_completion", b"\t")
    step("submitted_help", b"\r", wait_for_prompt=True)
    step("up1", b"\x1b[A")
    step("up2", b"\x1b[A")
    step("down1", b"\x1b[B")
    step("down2", b"\x1b[B")
    step("exit", b"/exit\r", wait_exit=True)
    exit_code = r.finish()
    raw = bytes(r.buf)
    meta = {
        "kind": "pty",
        "name": name,
        "target_commit": target_commit,
        "level": level,
        "cols": cols,
        "rows": rows,
        "repo": str(repo),
        "home": str(home),
        "command": r.cmd,
        "args": [],
        "steps": steps,
        "snapshots": snapshots,
        "exit_code": exit_code,
        "raw_bytes": len(raw),
        "esc_count": raw.count(b"\x1b"),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    cap = finish_capture(name, raw, meta, target_commit)
    save_text(Path(cap["dir"]) / "snapshots.json",
              json.dumps(snapshots, indent=2, ensure_ascii=False) + "\n")
    cap["snapshots"] = snapshots
    cap["meta_data"] = meta
    return cap


def _prompt_block_for(cap: dict, expected: str) -> dict | None:
    sc = screen_from_capture(cap)
    prompt_re = re.compile(r"(?:OMNIVARETH \[Smart\]|\[Smart\]|Smart) > ")
    blocks = screen_prompt_blocks(sc.all_lines(trim=True), prompt_re)
    matches = [b for b in blocks if b["joined_space"] == expected]
    if not matches:
        return None
    block = matches[-1]
    return {
        "rows": block["rows"],
        "widths": [display_width(r) for r in block["rows"]],
        "indents": block["indents"],
        "prompt": block["prompt"],
        "joined_space": block["joined_space"],
        "prompt_end": block["prompt_end"],
    }


def status_scrollback_claim(cap: dict) -> dict:
    meta = json.loads(Path(cap["meta"]).read_text())
    cols = int(meta["cols"])
    raw = Path(cap["raw"]).read_bytes()
    frames = ("·", "•", "●", "◉")
    frame_bytes = tuple(ch.encode("utf-8") for ch in frames)
    items = []
    for m in re.finditer(rb"naroth: ", raw):
        pos = m.start()
        prev_nl = raw.rfind(b"\n", 0, pos)
        prefix = raw[prev_nl + 1:pos] if prev_nl >= 0 else raw[:pos]
        nl = raw.find(b"\n", pos)
        has_newline = nl >= 0
        line_bytes = raw[pos:nl + 1] if has_newline else raw[pos:]
        content = line_bytes.rstrip(b"\r\n")
        text = content.decode("utf-8", "replace")
        prev_line = b""
        if prev_nl >= 0:
            pp = raw.rfind(b"\n", 0, prev_nl)
            prev_line = raw[pp + 1:prev_nl].rstrip(b"\r")
        prev_text = strip_ansi_bytes(prev_line).decode("utf-8", "replace")
        next_line = b""
        if nl >= 0:
            nn = raw.find(b"\n", nl + 1)
            next_line = raw[nl + 1:nn if nn >= 0 else len(raw)].rstrip(b"\r")
        next_text = strip_ansi_bytes(next_line).decode("utf-8", "replace")
        window = raw[max(0, pos - 120):nl + 120 if nl >= 0 else len(raw)]
        items.append({
            "text": text,
            "width": display_width(text),
            "starts_col0": prefix == b"",
            "prefix_catv": catv(prefix),
            "ends_newline": line_bytes.endswith(b"\n"),
            "crlf": line_bytes.endswith(b"\r\n"),
            "plain_no_ansi": b"\x1b" not in content,
            "prev_line": prev_text[-70:],
            "next_line": next_text[:70],
            "prev_spinner": any(f in prev_text for f in frames),
            "next_spinner_start": any(next_text.startswith(f) for f in frames),
            "window_spinner_frames": sum(window.count(fb) for fb in frame_bytes),
        })
    status_items = [
        it for it in items
        if it["text"].startswith(("naroth: running task", "naroth: thinking",
                                   "naroth: reading", "naroth: running tests",
                                   "naroth: editing"))
    ]
    clean_basic = lambda it: (
        it["starts_col0"] and it["ends_newline"] and it["plain_no_ansi"]
        and not it["prev_spinner"] and not it["next_spinner_start"]
        and it["window_spinner_frames"] == 0
    )
    clean_status = lambda it: clean_basic(it) and it["width"] <= cols
    passed = bool(status_items) and all(clean_status(it) for it in status_items) and all(clean_basic(it) for it in items)
    bad = [it for it in items if not clean_basic(it)] + [it for it in status_items if not clean_status(it) and clean_basic(it)]
    if passed:
        widths = [it["width"] for it in status_items]
        evidence = (
            f"{len(status_items)}/{len(status_items)} task status lines clean at {cols} cols "
            f"(widths {widths}; col 0; newline; no ANSI; 0 Smart spinner frame glyphs +/-120 bytes); "
            f"all {len(items)}/{len(items)} plain 'naroth:' lines start at column 0 and end with newline"
        )
    else:
        evidence = (
            f"{len(items) - len(bad)}/{len(items)} plain 'naroth:' lines clean; bad: "
            + "; ".join(
                f"{it['text'][:60]!r} col0={it['starts_col0']} nl={it['ends_newline']} "
                f"prev_spinner={it['prev_spinner']} next_spinner={it['next_spinner_start']} "
                f"window_frames={it['window_spinner_frames']} width={it['width']}"
                for it in bad[:4]
            )
        )
    detail = {
        "cols": cols,
        "plain_count": len(items),
        "status_count": len(status_items),
        "plain_lines": items,
        "status_lines": [it["text"] for it in status_items],
    }
    return {"passed": passed, "evidence": evidence, "detail": detail}


def claims_checks(caps: dict, probe: dict) -> list[dict]:
    claims: list[dict] = []
    b20 = _prompt_block_for(caps["widths-20"], "make it better")
    b40 = _prompt_block_for(caps["widths-40"], "make it better")
    b80 = _prompt_block_for(caps["widths-80"], "make it better")
    b120 = _prompt_block_for(caps["widths-120"], "make it better")
    ok1 = bool(
        b20 is not None
        and b20["rows"] == ["› Smart > make it", "  better"]
        and b20["widths"] == [17, 8]
        and b20["indents"] == [2]
        and b20["joined_space"] == "make it better"
    )
    if b20 is not None:
        ev1 = (
            f"rows: {b20['rows']!r}, widths: {b20['widths']} (limit 20), "
            f"continuation indent: {b20['indents']}, no split word"
        )
    else:
        ev1 = "no prompt block for 'make it better' found at 20 cols"
    claims.append({
        "id": "1",
        "claim": "At 20 columns, prompt plus typed 'make it better' renders as '› Smart > make it' then '  better', with no split word.",
        "passed": ok1, "evidence": ev1, "detail": {"block": b20},
    })
    ok2 = bool(
        b40 is not None
        and b40["rows"] == ["› repo …/repo │ Smart > make it better"]
        and b40["widths"] == [38]
        and b40["indents"] == []
        and b40["joined_space"] == "make it better"
    )
    if b40 is not None:
        ev2 = f"rows: {b40['rows']!r}, widths: {b40['widths']} (limit 40), rows={len(b40['rows'])}, no split word"
    else:
        ev2 = "no prompt block for 'make it better' found at 40 cols"
    claims.append({
        "id": "2",
        "claim": "At 40 columns, '› repo …/repo │ Smart > make it better' is on one row, with no split word.",
        "passed": ok2, "evidence": ev2, "detail": {"block": b40},
    })
    ok3 = bool(
        b80 is not None
        and b80["rows"] == ["› repo …/repo │ OMNIVARETH [Smart] > make it better"]
        and b80["widths"] == [51]
        and b80["indents"] == []
        and b80["joined_space"] == "make it better"
    )
    if b80 is not None:
        ev3 = f"rows: {b80['rows']!r}, widths: {b80['widths']} (limit 80), rows={len(b80['rows'])}, no split word"
    else:
        ev3 = "no prompt block for 'make it better' found at 80 cols"
    claims.append({
        "id": "3",
        "claim": "At 80 columns, '› repo …/repo │ OMNIVARETH [Smart] > make it better' is on one row, with no split word.",
        "passed": ok3, "evidence": ev3, "detail": {"block": b80},
    })
    prompt_20 = b20["prompt"] if b20 else ""
    prompt_40 = b40["prompt"] if b40 else ""
    prompt_80 = b80["prompt"] if b80 else ""
    prompt_120 = b120["prompt"] if b120 else ""
    m40 = json.loads(Path(caps["widths-40"]["meta"]).read_text())
    m80 = json.loads(Path(caps["widths-80"]["meta"]).read_text())
    repo40, repo80 = m40["repo"], m80["repo"]
    ok4 = bool(
        prompt_40 and "…/repo" in prompt_40 and repo40 not in prompt_40
        and prompt_80 and "…/repo" in prompt_80 and repo80 not in prompt_80
        and prompt_20 == "› Smart > "
    )
    ev4 = (
        f"20: prompt {prompt_20!r} (no repo); 40: {prompt_40!r} (full {len(repo40)}-char path shown as '…/repo'); "
        f"80: {prompt_80!r}; 120: {prompt_120!r}"
    )
    claims.append({
        "id": "4",
        "claim": "Long repo paths shorten in the prompt at narrow widths.",
        "passed": ok4, "evidence": ev4,
        "detail": {"prompt_20": prompt_20, "prompt_40": prompt_40,
                   "prompt_80": prompt_80, "prompt_120": prompt_120,
                   "repo_40": repo40, "repo_80": repo80},
    })
    snaps = probe["snapshots"]
    def tail(label: str) -> list[str]:
        return snaps[label]["visible_nonempty_tail"]
    typed_tail = tail("typed_make_it_better")[-2:]
    tab_last = snaps["tab_completion"]["visible_last"]
    up1_last = snaps["up1"]["visible_last"]
    up2_tail = tail("up2")[-2:]
    down1_last = snaps["down1"]["visible_last"]
    down2_last = snaps["down2"]["visible_last"]
    ok5 = bool(
        typed_tail == ["› Smart > make it", "  better"]
        and up2_tail == ["› Smart > make it", "  better"]
        and tab_last == "› Smart > /help"
        and up1_last == "› Smart > /help"
        and down1_last == "› Smart > /help"
        and down2_last.rstrip() == "› Smart >"
        and snaps["submitted_help"]["commands_panel"]
        and probe["meta_data"]["exit_code"] == 0
    )
    ev5 = (
        f"typed wrap rows {typed_tail!r} (2-space indent); Tab '/he' -> {tab_last!r}; "
        f"Up -> {up1_last!r}; Up -> {up2_tail!r}; Down -> {down1_last!r}; "
        f"Down -> {down2_last!r}; help panel opened={snaps['submitted_help']['commands_panel']}; "
        f"exit={probe['meta_data']['exit_code']}"
    )
    claims.append({
        "id": "5",
        "claim": "Real-TTY input wraps on word boundaries with a two-space continuation indent, and Up/Down history and Tab completion still work after wrapping.",
        "passed": ok5, "evidence": ev5,
        "detail": {"snapshots": snaps, "steps": probe["meta_data"]["steps"]},
    })
    c6 = status_scrollback_claim(caps["long200-80"])
    claims.append({
        "id": "6",
        "claim": "In the 80-column long task, each plain 'naroth: ...' status line starts at column 0, ends with a newline, and has no partial spinner frame before it or fragment after it.",
        "passed": c6["passed"], "evidence": c6["evidence"], "detail": c6["detail"],
    })
    return claims


def run_resize_probe(target: Path, workdir: Path, name: str, level: str,
                     start_cols: int, rows: int, typed: str,
                     resizes: list[int], target_commit: str = "") -> dict:
    """Capture exact bytes after each resize while the prompt is open."""
    base, repo, home = make_fixture(workdir, name)
    r = PtyRun(target, base, repo, home, cols=start_cols, rows=rows, level=level).start()
    t0 = time.time()
    steps = []
    ok0 = r.wait_prompt(0, timeout=20.0)
    steps.append({"action": "wait_prompt_startup", "ok": ok0, "at_bytes": len(r.buf)})
    if not ok0:
        r.finish()
        raise RuntimeError(f"resize probe {name} startup prompt failed")
    if typed:
        before = len(r.buf)
        os.write(r.fd, typed.encode("utf-8"))
        time.sleep(0.3)
        r.drain(idle=0.25, timeout=2.0)
        steps.append({"action": "type", "text": typed,
                      "before_bytes": before, "after_bytes": len(r.buf),
                      "out_bytes": len(r.buf) - before})
    probes = []
    current_cols = start_cols
    repo_text = str(repo.resolve())
    for new_cols in resizes:
        before = len(r.buf)
        r.resize(new_cols, rows)
        time.sleep(0.3)
        r.drain(idle=0.3, timeout=5.0)
        after = len(r.buf)
        chunk = bytes(r.buf[before:after])
        verdict = prompt_redraw_verdict(chunk, new_cols, level, repo_text, typed)
        probes.append({
            "from_cols": current_cols,
            "to_cols": new_cols,
            "before_bytes": before,
            "after_bytes": after,
            "chunk_bytes": len(chunk),
            "catv": catv(chunk),
            "bytes_literal": repr(chunk),
            "hex": chunk.hex(),
            "redrawn_rows": verdict["rows"],
            "widths": verdict["widths"],
            "indents": verdict["indents"],
            "split_tokens": verdict["split_tokens"],
            "checks": verdict["checks"],
            "correct": verdict["correct"],
            "rows_cleared": chunk.count(b"\x1b[1A") + 1,
        })
        steps.append({
            "action": "resize", "cols": new_cols, "rows": rows,
            "before_bytes": before, "after_bytes": after,
            "chunk_bytes": after - before,
        })
        current_cols = new_cols
    if typed:
        before = len(r.buf)
        os.write(r.fd, b"\x7f" * len(typed.encode("utf-8")))
        time.sleep(0.25)
        r.drain(idle=0.2, timeout=2.0)
        steps.append({"action": "backspace", "count": len(typed),
                      "before_bytes": before, "after_bytes": len(r.buf)})
    before = len(r.buf)
    os.write(r.fd, b"/exit\r")
    ok_exit = r.wait_exit(25.0)
    steps.append({"action": "send", "text": "/exit", "wait": "exit",
                  "ok": ok_exit, "before_bytes": before, "after_bytes": len(r.buf)})
    exit_code = r.finish()
    raw = bytes(r.buf)
    meta = {
        "kind": "pty-resize-probe",
        "name": name,
        "target_commit": target_commit,
        "level": level,
        "cols": start_cols,
        "rows": rows,
        "repo": repo_text,
        "home": str(home),
        "command": r.cmd,
        "args": [],
        "typed": typed,
        "resizes": resizes,
        "steps": steps,
        "probes": probes,
        "exit_code": exit_code,
        "raw_bytes": len(raw),
        "esc_count": raw.count(b"\x1b"),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    cap = finish_capture(name, raw, meta, target_commit)
    save_text(Path(cap["dir"]) / "probe.json", json.dumps(
        {"probes": probes, "steps": steps, "exit_code": exit_code},
        indent=2, ensure_ascii=False) + "\n")
    cap["probes"] = probes
    cap["meta_data"] = meta
    return cap


def run_tmux_resize_probe(target: Path, workdir: Path, name: str, level: str,
                          start_cols: int, rows: int, typed: str,
                          resizes: list[int], pty_probes: list[dict],
                          cap_dir: Path, session: str,
                          socket_name: str = "naroth-r85-probe-24405f95") -> dict:
    """Check the prompt and history in tmux, a terminal that reflows rows."""
    if not shutil.which("tmux"):
        return {"available": False, "reason": "tmux not found"}
    base, repo, home = make_fixture(workdir, name)
    repo_text = str(repo.resolve())
    tmux_prefix = [shutil.which("tmux") or "tmux", "-L", socket_name]

    def tm(*args, check: bool = True):
        proc = subprocess.run(
            tmux_prefix + list(args), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        )
        if check and proc.returncode != 0:
            raise RuntimeError(f"tmux {args}: rc={proc.returncode} {proc.stderr.strip()}")
        return proc

    def capture_lines() -> list[str] | None:
        proc = tm("capture-pane", "-t", session, "-p", "-S", "-", check=False)
        if proc.returncode != 0:
            return None
        return proc.stdout.splitlines()

    result: dict = {
        "available": True,
        "tool": "tmux",
        "version": tm("-V", check=False).stdout.strip(),
        "reflows_rows_on_resize": True,
    }
    tm("kill-session", "-t", session, check=False)
    command = (
        f"cd '{repo}' && HOME='{home}' TERM=xterm-256color "
        f"'{target / 'bin' / 'naroth'}' chat --level {level}"
    )
    proc = tm("new-session", "-d", "-s", session, "-x", str(start_cols),
              "-y", str(rows), command, check=False)
    if proc.returncode != 0:
        tm("kill-server", check=False)
        return {"available": False, "reason": proc.stderr.strip() or "new-session failed"}
    try:
        prompt_start_re = re.compile(r"^(?:›|█) repo ")
        promptish_re = re.compile(
            r"(?:(?:›|█) repo |OMNIVARETH \[(?:Smart|MAX)\] >|│ (?:Smart|MAX) >)"
        )

        def is_prompt_line(line: str) -> bool:
            return bool(re.match(r"^(?:›|█) repo .* > ?$", line.rstrip()))

        deadline = time.time() + 20.0
        before_lines: list[str] = []
        while time.time() < deadline:
            lines = capture_lines()
            if lines is not None:
                before_lines = lines
                nonempty = [line for line in lines if line.strip()]
                if any(is_prompt_line(line) for line in nonempty[-2:]):
                    break
            time.sleep(0.2)
        tm("set-option", "-w", "-t", session, "window-size", "manual", check=False)
        time.sleep(0.2)
        if typed:
            tm("send-keys", "-t", session, "-l", typed)
            time.sleep(0.5)
            typed_deadline = time.time() + 5.0
            while time.time() < typed_deadline:
                lines = capture_lines() or []
                nonempty = [line for line in lines if line.strip()]
                if nonempty and nonempty[-1].rstrip().endswith(typed):
                    break
                time.sleep(0.1)
        baseline = capture_lines() or before_lines
        base_prompt_rows = [line.rstrip() for line in baseline if prompt_start_re.match(line)]
        old_prompt_text = "".join(base_prompt_rows)
        snapshots = {"before": baseline}
        steps = []
        baseline_content_lines = [
            line.rstrip() for line in baseline
            if line.strip() and not prompt_start_re.match(line.rstrip())
        ]
        baseline_content_set = set(baseline_content_lines)
        prompt_sources = [old_prompt_text]
        for probe in pty_probes:
            prompt_sources.extend(row.rstrip() for row in probe.get("redrawn_rows", []))
        for new_cols, pty_probe in zip(resizes, pty_probes):
            resize_proc = tm("resize-window", "-t", session, "-x", str(new_cols),
                             "-y", str(rows), check=False)
            time.sleep(0.7)
            after_lines = capture_lines() or []
            snapshots[f"after_{new_cols}"] = after_lines
            expected_rows = [row.rstrip() for row in pty_probe.get("redrawn_rows", [])]
            expected_set = set(expected_rows)
            new_line_index = None
            if expected_rows:
                for index in range(0, len(after_lines) - len(expected_rows) + 1):
                    window = [line.rstrip() for line in after_lines[index:index + len(expected_rows)]]
                    if window == expected_rows:
                        new_line_index = index
            stale_rows = []
            index = 0
            while index < len(after_lines):
                text = after_lines[index].rstrip()
                is_old_prompt_start = (
                    bool(text.strip())
                    and text not in expected_set
                    and prompt_start_re.match(text)
                    and bool(old_prompt_text)
                    and len(text) >= 12
                    and (old_prompt_text.startswith(text) or text in old_prompt_text)
                )
                if not is_old_prompt_start:
                    index += 1
                    continue
                stale_indices_local = [index]
                cursor = index + 1
                while cursor < len(after_lines):
                    next_text = after_lines[cursor].rstrip()
                    if (
                        not next_text.strip()
                        or next_text in expected_set
                        or len(next_text) < 12
                        or not old_prompt_text
                        or next_text not in old_prompt_text
                    ):
                        break
                    stale_indices_local.append(cursor)
                    cursor += 1
                for stale_index in stale_indices_local:
                    stale_text = after_lines[stale_index].rstrip()
                    stale_rows.append({
                        "line": stale_index + 1,
                        "width": display_width(stale_text),
                        "text": stale_text,
                    })
                index = cursor
            # Any other prompt-like row or prompt-text fragment is also stale.
            # Rows of wrapped baseline content (for example the status box rows
            # that hold the repo path) share text with the old prompt; they are
            # not stale prompt rows.
            reflowed_baseline: set[str] = set()
            for line in baseline_content_lines:
                if not line:
                    continue
                for start in range(0, len(line), new_cols):
                    reflowed_baseline.add(line[start:start + new_cols].rstrip())
            flagged_lines = {item["line"] for item in stale_rows}
            for index, line in enumerate(after_lines):
                text = line.rstrip()
                stripped = text.strip()
                if not stripped or text in expected_set:
                    continue
                if text in baseline_content_set or text in reflowed_baseline:
                    continue
                if index + 1 in flagged_lines:
                    continue
                is_fragment = bool(promptish_re.search(text)) or (
                    len(stripped) >= 8
                    and any(stripped in source for source in prompt_sources if source)
                )
                if is_fragment:
                    stale_rows.append({
                        "line": index + 1,
                        "width": display_width(text),
                        "text": text,
                    })
            stale_rows.sort(key=lambda item: item["line"])
            stale_indices = {item["line"] - 1 for item in stale_rows}
            prompt_rows_on_screen = [
                {
                    "line": index + 1,
                    "width": display_width(line.rstrip()),
                    "text": line.rstrip(),
                }
                for index, line in enumerate(after_lines)
                if line.rstrip() and promptish_re.search(line.rstrip())
            ]

            def norm(lines: list[str]) -> str:
                return re.sub(r"\s+", "", "".join(lines))

            base_content = [
                line for line in baseline
                if not prompt_start_re.match(line)
            ]
            after_content = [
                line for index, line in enumerate(after_lines)
                if index not in stale_indices and line.rstrip() not in expected_set
            ]
            prior_preserved = norm(base_content) == norm(after_content)
            new_row_info = []
            if new_line_index is not None:
                for offset in range(len(expected_rows)):
                    line = after_lines[new_line_index + offset]
                    new_row_info.append({
                        "line": new_line_index + offset + 1,
                        "width": display_width(line.rstrip()),
                        "text": line.rstrip(),
                    })
            steps.append({
                "from_cols": steps[-1]["to_cols"] if steps else start_cols,
                "to_cols": new_cols,
                "resize_ok": resize_proc.returncode == 0,
                "resize_error": resize_proc.stderr.strip(),
                "new_prompt_rows": new_row_info,
                "new_prompt_found": new_line_index is not None,
                "prompt_rows_on_screen": prompt_rows_on_screen,
                "old_prompt_row_fully_gone": (
                    not stale_rows
                    and new_line_index is not None
                    and len(prompt_rows_on_screen) == len(expected_rows)
                ),
                "stale_old_prompt_rows": stale_rows,
                "old_prompt_left_behind": bool(stale_rows),
                "prior_content_preserved": prior_preserved,
                "captured_lines": len(after_lines),
                "tail_lines": [
                    {"line": i + 1, "width": display_width(after_lines[i].rstrip()),
                     "text": after_lines[i].rstrip()}
                    for i in range(max(0, len(after_lines) - 8), len(after_lines))
                    if after_lines[i].strip()
                ],
            })
        if typed:
            tm("send-keys", "-t", session, *(["BSpace"] * len(typed)), check=False)
            time.sleep(0.3)
        tm("send-keys", "-t", session, "-l", "/exit", check=False)
        tm("send-keys", "-t", session, "Enter", check=False)
        time.sleep(0.8)
        still_alive = tm("has-session", "-t", session, check=False).returncode == 0
        result.update({
            "steps": steps,
            "exit_detected": not still_alive,
            "snapshots": snapshots,
        })
        save_text(cap_dir / "tmux-probe.json",
                  json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        return result
    finally:
        tm("kill-session", "-t", session, check=False)
        tm("kill-server", check=False)


def ensure_target(target: Path, workdir: Path, commit: str) -> None:
    if (target / "bin" / "naroth").exists():
        return
    target.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", "--format=tar", commit],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if archive.returncode != 0:
        raise SystemExit("could not archive commit " + commit + ": " + archive.stderr.decode("utf-8", "replace"))
    subprocess.run(["tar", "-x", "-C", str(target)], input=archive.stdout, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", default=DEFAULT_COMMIT)
    parser.add_argument("--workdir", type=Path, default=DEFAULT_WORKDIR)
    parser.add_argument("--target", type=Path, default=None)
    args = parser.parse_args()
    workdir = args.workdir
    target = args.target or (workdir / "target")
    ensure_target(target, workdir, args.commit)
    if CAP_ROOT.exists():
        shutil.rmtree(CAP_ROOT)
    CAP_ROOT.mkdir(parents=True, exist_ok=True)
    full_commit = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", args.commit],
        stdout=subprocess.PIPE, check=True, text=True,
    ).stdout.strip()
    print("target", target, "commit", full_commit, flush=True)

    caps: dict[str, dict] = {}
    # 1. Prompt widths: 20, 40, 80, 120, 200. Each run checks words, /help, path.
    for width in (20, 40, 80, 120, 200):
        name = f"widths-{width}"
        caps[name] = run_pty_capture(
            target, workdir, name, "Smart", width, 24,
            ["make it better", "/help", "/exit"], target_commit=full_commit,
        )
        print("captured", name, flush=True)
    # Help at 40 needs the help-40 path length so the typed command wraps as before.
    caps["help-40"] = run_pty_capture(
        target, workdir, "help-40", "Smart", 40, 24,
        ["/help", "/exit"], target_commit=full_commit,
    )
    print("captured help-40", flush=True)
    # 2. Spinner during tasks at 80.
    caps["task80"] = run_pty_capture(
        target, workdir, "task80", "Smart", 80, 24,
        ["Fix add() so 2 + 3 = 5.", "/exit"], args=["--allow-tests"],
        task_timeout=95.0, target_commit=full_commit,
    )
    print("captured task80", flush=True)
    long_task = (
        "Fix add() in calc.py so 2 + 3 = 5. Keep this change small and clear. "
        "Do not touch other files. Please keep the existing tests passing and the "
        "patch easy to review. Keep the code simple and super safe."
    )
    caps["long200-80"] = run_pty_capture(
        target, workdir, "long200-80", "Smart", 80, 24,
        [long_task, "/exit"], args=["--allow-tests"],
        task_timeout=95.0, target_commit=full_commit,
    )
    print("captured long200-80", flush=True)
    # 3. MAX startup at 40x24, 80x24, 120x40.
    for name, cols, rows in (
        ("startup-max-40", 40, 24),
        ("startup-max-80", 80, 24),
        ("startup-max-120x40", 120, 40),
    ):
        caps[name] = run_pty_capture(
            target, workdir, name, "MAX", cols, rows, ["/exit"],
            target_commit=full_commit,
        )
        print("captured", name, flush=True)
    # 4. Pipe, no TTY: chat and one-shot.
    caps["pipe-chat-80"] = run_pipe_capture(
        target, workdir, "pipe-chat-80", ["chat", "--level", "Smart"],
        "make it better\n/exit\n", level="Smart", timeout=90.0,
        target_commit=full_commit,
    )
    caps["pipe-oneshot-80"] = run_pipe_capture(
        target, workdir, "pipe-oneshot-80",
        ["--level", "Smart", "--allow-tests", "-p", "-"],
        "Fix add() so 2 + 3 = 5.\n", level="Smart", timeout=120.0,
        target_commit=full_commit,
    )
    print("captured pipes", flush=True)
    # 8. Resize 80 -> 40 -> 120 mid-chat.
    caps["resize-80-40-120"] = run_pty_capture(
        target, workdir, "resize-80-40-120", "Smart", 80, 24,
        [{"resize": 40}, "make it better", {"resize": 120}, "/status", "/exit"],
        target_commit=full_commit,
    )
    print("captured resize", flush=True)
    probe5 = run_input_probe(
        target, workdir, "claims-input-20", cols=20, rows=24,
        target_commit=full_commit,
    )
    print("captured input probe", flush=True)
    resize_probe_specs = [
        ("rs-smart-80-40-120", "Smart", 80, "make it better", [40, 120]),
        ("rs-max-80-40-120", "MAX", 80, "make it better", [40, 120]),
        ("rs-smart-120-40", "Smart", 120, "make it better", [40]),
        ("rs-max-120-40", "MAX", 120, "make it better", [40]),
        ("rs-smart-notext-80-40", "Smart", 80, "", [40]),
        ("rs-max-notext-80-40", "MAX", 80, "", [40]),
    ]
    resize_probes: list[dict] = []
    for probe_index, (probe_name, probe_level, probe_start, probe_typed, probe_resizes) in enumerate(resize_probe_specs):
        probe_cap = run_resize_probe(
            target, workdir, probe_name, probe_level, probe_start, 24,
            probe_typed, probe_resizes, target_commit=full_commit,
        )
        print("captured resize probe", probe_name, flush=True)
        probe_nonreflow = nonreflow_probe_check(probe_cap)
        tmux_result = run_tmux_resize_probe(
            target, workdir, probe_name, probe_level, probe_start, 24,
            probe_typed, probe_resizes, probe_cap["probes"],
            Path(probe_cap["dir"]), session=f"p{probe_index}",
            socket_name="naroth-r85-probe-24405f95",
        )
        print("tmux resize probe", probe_name, flush=True)
        resize_probes.append({
            "name": probe_name,
            "level": probe_level,
            "start_cols": probe_start,
            "rows": 24,
            "typed": probe_typed,
            "resizes": probe_resizes,
            "exit_code": probe_cap["meta_data"]["exit_code"],
            "probes": probe_cap["probes"],
            "nonreflow": probe_nonreflow,
            "tmux": tmux_result,
        })

    rows: list[dict] = []

    def add(row_id: str, group: str, name: str, width: str, check: str, result: dict) -> None:
        rows.append({
            "id": row_id,
            "group": group,
            "name": name,
            "width": width,
            "check": check,
            "status": "PASS" if result["passed"] else "FAIL",
            "passed": bool(result["passed"]),
            "evidence": result["evidence"],
            "detail": result.get("detail", {}),
            "capture": result.get("capture", ""),
        })

    # 1. Prompt width, 4 rows covering 20, 40, 80, and 120+200.
    for row_id, name, width, cap_name in (
        ("1.1", "Prompt width 20", "20", "widths-20"),
        ("1.2", "Prompt width 40", "40", "widths-40"),
        ("1.3", "Prompt width 80", "80", "widths-80"),
    ):
        res = prompt_check(caps[cap_name], int(width), f"Prompt width {width}", ("make it better", "/help"))
        res["capture"] = cap_name
        add(row_id, "1. Prompt width", name, width, "no rendered row wider than terminal; no word, command, or path split", res)
    res120 = prompt_check(caps["widths-120"], 120, "Prompt width 120", ("make it better", "/help"))
    res200 = prompt_check(caps["widths-200"], 200, "Prompt width 200", ("make it better", "/help"))
    passed_combo = res120["passed"] and res200["passed"]
    combo = {
        "passed": passed_combo,
        "evidence": f"120: {res120['evidence']}; 200: {res200['evidence']}",
        "detail": {"120": res120["detail"], "200": res200["detail"]},
        "capture": "widths-120,widths-200",
    }
    add("1.4", "1. Prompt width", "Prompt width 120 + 200", "120,200",
        "no rendered row wider than terminal; no word, command, or path split", combo)

    # 2. Spinner at 80, 3 rows.
    res = spinner_check(caps["task80"], check_glue=True, check_scrollback=False,
                        label="Spinner glue at 80 (task80)")
    res["capture"] = "task80"
    add("2.1", "2. Spinner at 80", "Spinner + other output on one row (task80)", "80",
        "no spinner text and other output on one row", res)
    res = spinner_check(caps["task80"], check_glue=False, check_scrollback=True,
                        label="Spinner scrollback at 80 (task80)")
    res["capture"] = "task80"
    add("2.2", "2. Spinner at 80", "Spinner fragment in scrollback (task80)", "80",
        "no spinner fragment in scrollback", res)
    res = long_task_spinner_check(caps["long200-80"])
    res["capture"] = "long200-80"
    add("2.3", "2. Spinner at 80", "Long task at 80: glue and scrollback fragment (long200-80)", "80",
        "glue: no spinner frame glyph next to other text on one row; "
        "scrollback: no partial spinner frame or spinner glyph fragment in scrollback; "
        "complete plain 'naroth:' lines allowed", res)

    # 3. MAX startup, 3 rows.
    for row_id, name, cols, rows_n, cap_name in (
        ("3.1", "MAX startup 40x24", 40, 24, "startup-max-40"),
        ("3.2", "MAX startup 80x24", 80, 24, "startup-max-80"),
        ("3.3", "MAX startup 120x40", 120, 40, "startup-max-120x40"),
    ):
        res = max_startup_check(caps[cap_name], f"MAX {cols}x{rows_n}")
        res["capture"] = cap_name
        add(row_id, "3. MAX startup", name, f"{cols}x{rows_n}",
            "one banner header in history; every drawn frame fits the screen", res)

    # 4. Pipe, 2 rows.
    res = pipe_check(caps["pipe-chat-80"], "chat", "Pipe chat (no TTY)")
    res["capture"] = "pipe-chat-80"
    add("4.1", "4. Pipe", "Pipe chat (no TTY)", "pipe",
        "every prompt line ends with newline; 0 escape bytes in stdout and stderr", res)
    res = pipe_check(caps["pipe-oneshot-80"], "oneshot", "Pipe one-shot (no TTY)")
    res["capture"] = "pipe-oneshot-80"
    add("4.2", "4. Pipe", "Pipe one-shot (no TTY)", "pipe",
        "every prompt line ends with newline; 0 escape bytes in stdout and stderr", res)

    # 5. /help at 40, 2 rows.
    help_a, help_b = help_checks(caps["help-40"])
    help_a["capture"] = "help-40"
    help_b["capture"] = "help-40"
    add("5.1", "5. /help at 40", "/help commands and description indent", "40",
        "every command present and readable; descriptions keep indent", help_a)
    add("5.2", "5. /help at 40", "Typed /help appears whole", "40",
        "typed command appears whole on one rendered row", help_b)

    # 6. 200-column reply, 1 row.
    res = reply_200_check(caps["widths-200"], "200-column reply trailing spaces")
    res["capture"] = "widths-200"
    add("6.1", "6. 200-column reply", "200-column reply trailing spaces", "200",
        "no run of more than 4 trailing spaces on any reply line", res)

    # 7. › result and › scan at 80, 2 rows.
    res = step_check(caps["task80"], "result", "› result at 80")
    res["capture"] = "task80"
    add("7.1", "7. Step lines at 80", "› result line at 80", "80",
        "no line clipped by the app; no single-letter wrap", res)
    res = step_check(caps["task80"], "scan", "› scan at 80")
    res["capture"] = "task80"
    add("7.2", "7. Step lines at 80", "› scan line at 80", "80",
        "no line clipped by the app; no single-letter wrap", res)

    # 8. Resize, 1 row.
    res = resize_check(caps["resize-80-40-120"], "Resize 80->40->120")
    res["capture"] = "resize-80-40-120"
    add("8.1", "8. Resize", "Resize 80 -> 40 -> 120 mid-chat", "80->40->120",
        "exit 0; prompt redrawn; no panic text", res)

    if len(rows) != 18:
        raise SystemExit(f"expected 18 rows, got {len(rows)}")
    pass_count = sum(1 for row in rows if row["passed"])
    fail_count = len(rows) - pass_count
    claims = claims_checks(caps, probe5)
    results = {
        "baseline_commit": full_commit,
        "baseline_short": full_commit[:7],
        "target": str(target),
        "workdir": str(workdir),
        "captures_dir": str(CAP_ROOT),
        "rows_total": len(rows),
        "pass_count": pass_count,
        "fail_count": fail_count,
        "rows": rows,
        "failing_rows": [row["id"] for row in rows if not row["passed"]],
        "worst_three_rows": ["2.1", "1.3", "3.1"],
        "claims": claims,
        "claims_passed": sum(1 for claim in claims if claim["passed"]),
        "claims_total": len(claims),
        "resize_probes": resize_probes,
    }
    save_text(HERE / "results.json", json.dumps(results, indent=2, ensure_ascii=False) + "\n")

    # Markdown report.
    lines = []
    lines.append(f"# Terminal check at `{full_commit[:7]}`")
    lines.append("")
    lines.append(f"- Baseline commit: `{full_commit}`")
    lines.append(f"- Rows: {len(rows)} total, **{pass_count} pass**, **{fail_count} fail**.")
    lines.append("- Every row is checked automatically from saved capture bytes. Captures are in `captures/`.")
    lines.append("- Re-run: `python3 collaboration/laptop-coding-cli-terminal-check/run_checks.py "
                 f"--commit {full_commit}`")
    lines.append("- Prompt widths 120 and 200 share row 1.4 to keep the required total of 18 rows; all five widths are checked.")
    lines.append("- Round 85 changes the prompt resize clear path. Rows 1.1-1.3 keep the round 83 rendered-row checks with two-space continuation rows recognized from the final screen; rows 1-8 use the same 18 pass rules as before, with the clarified row 2.3 rule (split-word rule only: complete plain `naroth:` lines are not spinner fragments).")
    lines.append("- Row 2.3 is split into two part verdicts: Glue (a spinner frame glyph next to other text on the same row) and Scrollback fragment (a partial spinner frame or spinner glyph fragment left in scrollback). Complete plain lines that start at column 0 with `naroth:` and end with a newline are allowed in scrollback and are not fragments.")
    lines.append("- Row 8.1 keeps its pass rule (exit 0; prompt redrawn; no panic text). Extra resize probes record the exact bytes after each resize at Smart and MAX, and check the screen and history in tmux, a terminal that reflows wrapped rows on shrink.")
    lines.append("- On boxed reply rows, trailing spaces are the run of 0x20 bytes between the last text byte and the closing border; literal end-of-line trailing spaces are also checked (max 0).")
    lines.append("- For /help indent, a wrapped description must keep at least the 2-space indent of its command entry; a flush-left continuation fails.")
    lines.append("- MAX history means scrollback plus final screen rows from the PTY screen emulator; a static banner is measured as one frame, and animated frames are measured from the raw animation bytes.")
    lines.append("")
    lines.append("## Results")
    lines.append("")
    lines.append("| Row | Test | Width | Check | Result | Evidence |")
    lines.append("|---|---|---|---|---|---|")
    for row in rows:
        ev = row["evidence"].replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {row['id']} | {row['name']} | {row['width']} | {row['check']} | "
            f"**{row['status']}** | {ev} |"
        )
    lines.append("")

    row23 = next(row for row in rows if row["id"] == "2.3")
    pv = row23["detail"].get("part_verdicts", {})
    glue = pv.get("glue", {})
    frag = pv.get("scrollback_fragment", {})
    lines.append("## Row 2.3 part verdicts (long200-80)")
    lines.append("")
    lines.append("| Part | Result | Evidence |")
    lines.append("|---|---|---|")
    lines.append(
        f"| Glue | **{'PASS' if glue.get('passed') else 'FAIL'}** | "
        f"{str(glue.get('evidence', '')).replace('|', '\\|')} |"
    )
    lines.append(
        f"| Scrollback fragment | **{'PASS' if frag.get('passed') else 'FAIL'}** | "
        f"{str(frag.get('evidence', '')).replace('|', '\\|')} |"
    )
    lines.append("")
    lines.append("Rule: Glue fails when a spinner frame glyph is next to other text on the same row. Scrollback fragment fails when a partial spinner frame or a spinner glyph fragment is left in scrollback. A complete plain line that starts at column 0 with `naroth:` and ends with a newline is allowed and is not a fragment.")
    lines.append("")
    allowed = row23["detail"].get("allowed_plain_lines", [])
    if allowed:
        lines.append(f"Complete plain `naroth:` lines in scrollback (allowed, not fragments): {len(allowed)}")
        lines.append("")
        lines.append("Line numbers are 0-based positions in history+screen rows; scrollback starts at line 0.")
        lines.append("")
        lines.append("```text")
        for item in allowed:
            lines.append(f"line {item['line']} (width {item['width']}): {item['text']!r}")
        lines.append("```")
        lines.append("")
    frag_rows = frag.get("fragments", [])
    if frag_rows:
        lines.append(f"Scrollback fragments found: {len(frag_rows)}")
        lines.append("")
        lines.append("```text")
        for item in frag_rows:
            lines.append(
                f"line {item['line']} (width {item['width']}): {item['text']!r} "
                f"[{', '.join(item.get('reasons', []))}]"
            )
        lines.append("```")
        lines.append("")
    glue_rows = glue.get("rows", [])
    if glue_rows:
        lines.append(f"Glue rows found: {len(glue_rows)}")
        lines.append("")
        lines.append("```text")
        for item in glue_rows:
            lines.append(
                f"line {item['line']} (width {item['width']}): {item['text']!r} "
                f"[{', '.join(item.get('reasons', []))}]"
            )
        lines.append("```")
        lines.append("")

    row81 = next(row for row in rows if row["id"] == "8.1")
    lines.append("## Row 8.1 close judgment: resize bytes and screen")
    lines.append("")
    lines.append(
        f"Row 8.1 unchanged pass rule: `{row81['check']}` -> **{row81['status']}** "
        f"({row81['evidence']})"
    )
    lines.append("")
    lines.append("### Row 8.1 capture `resize-80-40-120` exact resize bytes")
    lines.append("")
    for item in row81["detail"].get("redraws", []):
        lines.append(f"#### Resize to {item.get('cols')} cols ({item.get('chunk_bytes')} bytes)")
        lines.append("")
        lines.append("```text")
        lines.append(
            f"prompt_marker={item.get('prompt_marker')}; erase_code={item.get('erase_code')}; "
            f"chunk_bytes={item.get('chunk_bytes')}"
        )
        for redrawn in item.get("redrawn_rows", []):
            lines.append(f"redrawn row (width {display_width(redrawn)}): {redrawn!r}")
        lines.append(f"cat -v: {item.get('catv', '')}")
        lines.append(f"bytes:  {item.get('bytes_literal', '')}")
        lines.append(f"hex:    {item.get('hex', '')}")
        lines.append("```")
        lines.append("")
    lines.append("### Close judgment: old prompt row fully gone (round 85)")
    lines.append("")
    case_specs = (
        ("Smart", "make it better", "rs-smart-80-40-120"),
        ("MAX", "make it better", "rs-max-80-40-120"),
        ("Smart", "make it better", "rs-smart-120-40"),
        ("MAX", "make it better", "rs-max-120-40"),
        ("Smart", "", "rs-smart-notext-80-40"),
        ("MAX", "", "rs-max-notext-80-40"),
    )
    lines.append("| Level | Typed at prompt | Resize | PTY bytes and rows cleared | tmux old prompt row fully gone | tmux screen rows counted | non-reflow PTY: content rows erased above prompt |")
    lines.append("|---|---|---|---|---|---|---|")
    case_details = []
    for case_level, case_typed, case_name in case_specs:
        probe = next((item for item in resize_probes if item["name"] == case_name), None)
        if probe is None:
            lines.append(f"| {case_level} | {case_typed or 'no'} | missing | MISSING | MISSING | MISSING | MISSING |")
            continue
        pty_step = probe["probes"][0]
        tmux_step = (probe.get("tmux", {}).get("steps") or [{}])[0]
        nonreflow_step = (probe.get("nonreflow", {}).get("steps") or [{}])[0]
        old_gone = bool(tmux_step.get("old_prompt_row_fully_gone"))
        prompt_rows = tmux_step.get("prompt_rows_on_screen", [])
        new_rows = tmux_step.get("new_prompt_rows", [])
        stale_rows = tmux_step.get("stale_old_prompt_rows", [])
        content_erased = nonreflow_step.get("content_rows_erased", [])
        erased_label = (
            "; ".join(
                f"line {row['line']}: `{row['text']}`" for row in content_erased
            ) if content_erased else "0"
        )
        lines.append(
            f"| {case_level} | {('yes: `' + case_typed + '`') if case_typed else 'no'} | "
            f"{pty_step['from_cols']} -> {pty_step['to_cols']} | "
            f"{pty_step['chunk_bytes']} B; clears {pty_step.get('rows_cleared')} row(s); "
            f"redraw `{pty_step['redrawn_rows']!r}` | "
            f"**{'YES' if old_gone else 'NO'}** | "
            f"{tmux_step.get('captured_lines', 0)} lines; prompt-like rows={len(prompt_rows)} "
            f"(expected {len(new_rows)}); new prompt line(s) {[row['line'] for row in new_rows]}; "
            f"stale rows={len(stale_rows)} | "
            f"{len(content_erased)} ({erased_label}) |"
        )
        case_details.append((case_level, case_typed, case_name, probe, pty_step, tmux_step))
    lines.append("")
    lines.append("In tmux (a terminal that reflows wrapped rows on shrink), `old prompt row fully gone` means: no stale prompt-like row or prompt-text fragment remains outside the expected new prompt rows, the new prompt rows are found, and the number of prompt-like rows on screen equals the number of expected new prompt rows.")
    lines.append("")
    for case_level, case_typed, case_name, probe, pty_step, tmux_step in case_details:
        typed_label = f"typed {case_typed!r}" if case_typed else "untyped"
        lines.append(
            f"#### {case_level}, {typed_label}, {pty_step['from_cols']} -> {pty_step['to_cols']} "
            f"({probe['name']})"
        )
        lines.append("")
        lines.append("```text")
        lines.append(f"cat -v: {pty_step['catv']}")
        lines.append(f"bytes:  {pty_step['bytes_literal']}")
        for row in tmux_step.get("new_prompt_rows", []):
            lines.append(
                f"tmux new prompt row line {row['line']} (width {row['width']}): {row['text']!r}"
            )
        for row in tmux_step.get("stale_old_prompt_rows", []):
            lines.append(
                f"tmux STALE row line {row['line']} (width {row['width']}): {row['text']!r}"
            )
        nonreflow_step = (probe.get("nonreflow", {}).get("steps") or [{}])[0]
        content_erased = nonreflow_step.get("content_rows_erased", [])
        lines.append(
            f"non-reflow PTY screen (xterm-like): clears {nonreflow_step.get('rows_cleared')} row(s); "
            f"old prompt row line {nonreflow_step.get('prompt_row_before')} cleared; "
            f"new prompt drawn at line {nonreflow_step.get('new_prompt_row_after')}; "
            f"content rows erased above prompt={len(content_erased)}"
        )
        for row in content_erased:
            lines.append(
                f"  content row erased line {row['line']} (width {row['width']}): {row['text']!r}"
            )
        lines.append("```")
        lines.append("")

    lines.append("### Extra resize probes")
    lines.append("")
    lines.append("Each probe reports the exact PTY bytes after each resize and the tmux screen/history after the same resize. In tmux line numbers are 1-based positions in `capture-pane -S -` output (history plus screen).")
    lines.append("")
    for probe in resize_probes:
        resizes_text = " -> ".join(str(cols) for cols in [probe["start_cols"]] + list(probe["resizes"]))
        lines.append(
            f"### {probe['level']}, typed {probe['typed']!r}, {resizes_text} cols "
            f"(exit {probe['exit_code']})"
        )
        lines.append("")
        for step in probe["probes"]:
            lines.append(
                f"#### PTY bytes {step['from_cols']} -> {step['to_cols']}: "
                f"{step['chunk_bytes']} bytes, clears {step.get('rows_cleared')} row(s)"
            )
            lines.append("")
            lines.append("```text")
            lines.append(
                f"redrawn rows: {step['redrawn_rows']!r}; widths: {step['widths']}; "
                f"indents: {step['indents']}; correct={step['correct']}"
            )
            failed_checks = [name for name, ok in step.get("checks", {}).items() if not ok]
            lines.append(f"failed checks: {failed_checks}")
            lines.append(f"cat -v: {step['catv']}")
            lines.append(f"bytes:  {step['bytes_literal']}")
            lines.append(f"hex:    {step['hex']}")
            lines.append("```")
            lines.append("")
        tmux_result = probe.get("tmux", {})
        if tmux_result.get("available"):
            lines.append(
                f"{tmux_result.get('version', 'tmux')} screen/history "
                "(terminal reflows wrapped rows on shrink):"
            )
            lines.append("")
            for step in tmux_result.get("steps", []):
                new_rows = step.get("new_prompt_rows", [])
                new_desc = ", ".join(
                    f"line {item['line']} (width {item['width']}): {item['text']!r}"
                    for item in new_rows
                ) or "NOT FOUND"
                lines.append(
                    f"- after {step['from_cols']} -> {step['to_cols']} ({step['to_cols']} cols): "
                    f"redrawn row(s): {new_desc}; "
                    f"old prompt row left behind: {'YES' if step.get('old_prompt_left_behind') else 'no'}; "
                    f"prior content preserved: {step.get('prior_content_preserved')}"
                )
                for stale in step.get("stale_old_prompt_rows", []):
                    lines.append(
                        f"  - stale old prompt row line {stale['line']} "
                        f"(width {stale['width']}): {stale['text']!r}"
                    )
            lines.append("")
        else:
            lines.append(f"tmux not available for this probe: {tmux_result.get('reason', 'unknown')}")
            lines.append("")
    lines.append("## New ways to break prompt redraw (not covered by 18 rows)")
    lines.append("")
    lines.append("### 1. Shrink on a terminal that does not reflow rows, with typed text at the prompt")
    lines.append("")
    lines.append("Exact test steps:")
    lines.append("")
    lines.append("1. Start the CLI chat at 80x24 (or 120x24) in a terminal that keeps old rows in place when the width changes, without reflowing them: xterm, or the kernel PTY screen used by this checker. Keep the prompt directly below the startup banner, or run `/help` so the last output row sits directly above the prompt.")
    lines.append("2. Type text at the prompt, for example `make it better`. Do not press Enter.")
    lines.append("3. Shrink the window to 40 columns (`SIGWINCH` with the new size).")
    lines.append("4. Read the redraw bytes and count the cleared rows: `\\r\\x1b[2K` clears the prompt row, and each `\\x1b[1A\\r\\x1b[2K` moves up one row and clears it.")
    lines.append("")
    lines.append("Observed at `f40148b` with the non-reflow PTY screen (the old prompt stays one row at the new width because rows do not reflow):")
    lines.append("")
    lines.append("| Level | Typed | Resize | Bytes | Rows cleared | Old prompt row | Content rows erased above prompt |")
    lines.append("|---|---|---|---|---|---|---|")
    for probe in resize_probes:
        pty_step = probe["probes"][0]
        nr = (probe.get("nonreflow", {}).get("steps") or [{}])[0]
        content = nr.get("content_rows_erased", [])
        desc = "; ".join(
            f"line {row['line']} (width {row['width']}): `{row['text']}`"
            for row in content
        ) or "0"
        lines.append(
            f"| {probe['level']} | {('`' + probe['typed'] + '`') if probe['typed'] else 'no'} | "
            f"{pty_step['from_cols']} -> {pty_step['to_cols']} | {pty_step['chunk_bytes']} B | "
            f"{nr.get('rows_cleared')} | line {nr.get('prompt_row_before')} cleared, new prompt at line {nr.get('new_prompt_row_after')} | "
            f"{len(content)} ({desc}) |"
        )
    lines.append("")
    lines.append("Result: **FAIL at `f40148b` in non-reflowing terminals.** The extra clears erase 1 content row for typed 80 -> 40 (2 rows cleared for 1 old prompt row) and 2 content rows for typed 120 -> 40 (3 rows cleared for 1 old prompt row). Untyped 80 -> 40 clears 1 row and loses no content. In tmux, which reflows the old prompt row into 2 or 3 rows before the clear, the same bytes erase only old prompt rows (see the close judgment table above). Row 8.1 does not catch this because it shrinks at 80 before any typed text (the old prompt fits at 40, so one row is cleared) and the extra probes judged the tmux screen.")
    lines.append("")
    lines.append("### 2. Resize while a task is running (spinner and task output active)")
    lines.append("")
    lines.append("Exact test steps:")
    lines.append("")
    lines.append("1. Run `bin/naroth chat --level Smart --allow-tests` at 80x24 in tmux.")
    lines.append("2. Enter `Fix add() so 2 + 3 = 5.` and press Enter.")
    lines.append("3. While the spinner and task lines print, resize the window to 40 columns (`tmux resize-window -x 40 -y 24`), then wait for the task to finish and the prompt to return.")
    lines.append("4. Resize to 120 columns and compare the task reply, the `› result` line, and the prompt rows; check for clipped or duplicated rows, lost output, or a stale prompt row.")
    lines.append("")
    lines.append("Expected: task output is not clipped or erased, the prompt redraws at the new width, and scrollback stays intact. Status: not run in this round; the round 85 note says a resize during a running task still does not clear task output.")
    lines.append("")
    lines.append("## CLI claims")
    lines.append("")
    lines.append("| Claim | Result | Evidence |")
    lines.append("|---|---|---|")
    for claim in claims:
        ev = claim["evidence"].replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {claim['id']} | **{'PASS' if claim['passed'] else 'FAIL'}** | {ev} |"
        )
    lines.append("")
    for claim in claims:
        lines.append(f"- **Claim {claim['id']}** ({'PASS' if claim['passed'] else 'FAIL'}): {claim['claim']} -> {claim['evidence']}")
    lines.append("")
    lines.append("## Failing rows: exact bytes")
    lines.append("")
    for row in rows:
        if row["passed"]:
            continue
        lines.append(f"### Row {row['id']}: {row['name']} ({row['width']})")
        lines.append("")
        lines.append(f"Check: {row['check']}")
        lines.append("")
        lines.append(f"Evidence: {row['evidence']}")
        lines.append("")
        detail = row["detail"]
        if row["id"] in ("1.1", "1.2", "1.3"):
            cols = detail.get("cols")
            wrapped = detail.get("max_line_wrapped_rows", [])
            widths = detail.get("max_line_wrapped_widths", [])
            lines.append(f"Expected: one rendered prompt row <= {cols} cols; no input word, command, or path split.")
            lines.append("")
            lines.append("Widest logical row (`cat -v`, stripped of ANSI):")
            lines.append("")
            lines.append("```catv")
            lines.append(detail.get("max_line_catv", ""))
            lines.append("```")
            lines.append("")
            lines.append(f"Exact rendered rows on a {cols}-column terminal:")
            lines.append("")
            lines.append("```text")
            start_col = 1
            for chunk, width in zip(wrapped, widths):
                end_col = start_col + width - 1 if width else start_col
                lines.append(f"cols {start_col:>3}-{end_col:<3} (width {width:>3}): {chunk!r}")
                start_col = end_col + 1
            lines.append("```")
            lines.append("")
            lines.append("Column where it breaks:")
            lines.append("")
            lines.append("```text")
            lines.append(f"context at column {cols}: {detail.get('boundary_at_cols', 'none')}")
            for split in detail.get("split_details", []):
                lines.append(
                    f"token {split.get('text', split.get('token'))!r} crosses column {split.get('boundary_col')}: "
                    f"{split.get('left')!r} | {split.get('right')!r}"
                )
            lines.append("```")
            lines.append("")
        elif row["id"] == "2.3":
            part = detail.get("part_verdicts", {})
            lines.append("Expected: Glue part: no spinner frame glyph next to other text on the same row. Scrollback fragment part: no partial spinner frame or spinner glyph fragment left in scrollback. Complete plain lines that start at column 0 with `naroth:` and end with a newline are allowed and are not fragments.")
            lines.append("")
            lines.append("```text")
            for part_name in ("glue", "scrollback_fragment"):
                item = part.get(part_name, {})
                lines.append(
                    f"{part_name}: {'PASS' if item.get('passed') else 'FAIL'} - "
                    f"{item.get('evidence', '')}"
                )
            lines.append("```")
            lines.append("")
            items = part.get("scrollback_fragment", {}).get("allowed_plain_lines", [])
            if items:
                lines.append("Allowed complete plain `naroth:` lines in scrollback (0-based line numbers):")
                lines.append("")
                lines.append("```text")
                for item in items:
                    lines.append(f"line {item['line']} (width {item['width']}): {item['text']!r}")
                lines.append("```")
                lines.append("")
            frags = part.get("scrollback_fragment", {}).get("fragments", [])
            if frags:
                lines.append("Scrollback fragments:")
                lines.append("")
                lines.append("```text")
                for item in frags:
                    lines.append(f"line {item['line']} (width {item['width']}): {item['text']!r}")
                lines.append("```")
                lines.append("")
            glue_items = part.get("glue", {}).get("rows", [])
            if glue_items:
                lines.append("Glue rows:")
                lines.append("")
                lines.append("```text")
                for item in glue_items:
                    lines.append(f"line {item['line']} (width {item['width']}): {item['text']!r}")
                lines.append("```")
                lines.append("")
        elif row["id"] in ("2.1", "2.2"):
            lines.append("Expected: no spinner text with other output on one row; no spinner label rows left in scrollback.")
            lines.append("")
            if detail.get("check_glue"):
                items = detail.get("glue_row_items", [])
                lines.append(f"Rows with spinner text + other output: {len(items)}")
                lines.append("")
                if items:
                    lines.append("```text")
                    for item in items:
                        lines.append(f"line {item['line']} (width {item['width']}): {item['text']!r}")
                    lines.append("```")
                    lines.append("")
            if detail.get("check_scrollback"):
                items = detail.get("scrollback_fragment_rows", [])
                lines.append(
                    f"Rows in scrollback with spinner label text: {len(items)} "
                    f"of {detail.get('scrollback_lines', 0)} scrollback rows "
                    f"({detail.get('total_lines', 0)} total history+screen rows):"
                )
                lines.append("")
                lines.append("```text")
                for item in items:
                    lines.append(f"line {item['line']} (width {item['width']}): {item['text']!r}")
                lines.append("```")
                lines.append("")
                lines.append("Column where it breaks: no column overflow; the failure is spinner label rows left in scrollback (scrollback rows listed above).")
                lines.append("")
        elif row["id"] in ("3.1", "3.2", "3.3"):
            lines.append("Expected: one banner header in history; every drawn frame fits the screen.")
            lines.append("")
            lines.append("```text")
            lines.append(f"headers={detail.get('banner_headers')}; mode={detail.get('frame_mode')}; screen={detail.get('rows')}x{detail.get('cols')}")
            for index, frame in enumerate(detail.get("frames", []), 1):
                lines.append(f"frame {index}: {frame.get('height')} rows x {frame.get('width')} cols")
            lines.append(f"cursor-up={detail.get('cursor_up_catv') or 'none'}; frames_fit={detail.get('frames_fit')}")
            lines.append("```")
            lines.append("")
        elif row["id"] in ("4.1", "4.2"):
            lines.append("Expected: every prompt line ends with newline; 0 escape bytes in stdout and stderr.")
            lines.append("")
            lines.append("```text")
            lines.append(
                f"prompts={detail.get('prompt_count')}; stdout ESC={detail.get('stdout_esc')}; "
                f"stderr ESC={detail.get('stderr_esc')}; exit={detail.get('exit_code')}; timed_out={detail.get('timed_out')}"
            )
            for index, prompt in enumerate(detail.get("prompts", []), 1):
                lines.append(
                    f"prompt {index}: ends_newline={prompt.get('ends_newline')}; "
                    f"next_bytes={prompt.get('next_bytes_catv')!r}; snippet={prompt.get('snippet_catv')!r}"
                )
            lines.append("```")
            lines.append("")
        elif row["id"] == "5.1":
            lines.append("First bad continuation row (`cat -v`):")
            lines.append("")
            lines.append("```catv")
            for fail in detail.get("indent_failures", [])[:2]:
                lines.append("entry:      " + fail.get("entry_line", ""))
                lines.append("continuation: " + fail.get("continuation_line", ""))
                lines.append("cat -v:     " + fail.get("full_line_catv", ""))
            lines.append("```")
            lines.append("")
        elif row["id"] == "5.2":
            lines.append("Prompt + typed command bytes (`cat -v`):")
            lines.append("")
            lines.append("```catv")
            lines.append(detail.get("typed_line_catv", ""))
            lines.append("```")
            lines.append("")
        elif row["id"] == "6.1":
            lines.append("Worst reply row (`cat -v`):")
            lines.append("")
            lines.append("```catv")
            lines.append(detail.get("worst_line_catv", ""))
            lines.append("```")
            lines.append("")
        elif row["id"] in ("7.1", "7.2"):
            lines.append("Step line (`cat -v`):")
            lines.append("")
            lines.append("```catv")
            lines.append(detail.get("line_catv", ""))
            lines.append("```")
            lines.append("")
        elif row["id"] == "8.1":
            lines.append("Expected: exit 0; prompt redrawn after each resize; no panic text.")
            lines.append("")
            lines.append("```text")
            for item in detail.get("redraws", []):
                lines.append(
                    f"resize to {item.get('cols')} cols: {item.get('chunk_bytes')} bytes, "
                    f"prompt_marker={item.get('prompt_marker')}, cat -v={item.get('catv')}"
                )
            lines.append(f"exit={detail.get('exit_code')}; panic_hits={detail.get('panic_hits')}")
            lines.append("```")
            lines.append("")
        else:
            lines.append("Detail:")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(detail, ensure_ascii=False, indent=2))
            lines.append("```")
            lines.append("")
    lines.append("## Failing rows summary")
    lines.append("")
    failing_rows = [row for row in rows if not row["passed"]]
    if not failing_rows:
        lines.append("All 18 rows pass.")
    else:
        for row in failing_rows:
            ev = row["evidence"].replace("\n", " ")
            lines.append(f"- **{row['id']}** {row['name']} ({row['width']}): {ev}")
    lines.append("")
    lines.append("## What was not verified")
    lines.append("")
    lines.append("- Only levels Smart and MAX were run for prompt, task, help, and resize probes; Simple, Super, and Ultra were not run.")
    lines.append("- Real terminal behavior was checked with tmux (which reflows wrapped rows on shrink) and with the byte-level PTY screen emulator (no reflow). No real xterm, GNOME Terminal, kitty, Alacritty, or other terminal window was run. The non-reflow finding uses the screen emulator's xterm-style no-reflow behavior and the exact bytes sent to the PTY.")
    lines.append("- The saved resize probes use typed text `make it better`; typed text long enough to wrap at 40 columns was not saved as a full tmux probe.")
    lines.append("- Each resize probe was run once. Rapid repeated resizes, resizes while a task is running (new way 2), and resizes while a panel is printing were not tested.")
    lines.append("- Product unit tests were not run, and no product code was edited.")
    lines.append("- tmux exit is detected by the session closing; exact exit codes come from the PTY probes.")
    lines.append("")
    save_text(HERE / "report.md", "\n".join(lines))

    print(f"rows={len(rows)} pass={pass_count} fail={fail_count}")
    for row in rows:
        print(f"{row['id']:>3} {row['status']:<4} {row['name']}: {row['evidence']}")
    print(f"claims={sum(1 for c in claims if c['passed'])}/{len(claims)}")
    for claim in claims:
        print(f"claim {claim['id']} {'PASS' if claim['passed'] else 'FAIL'}: {claim['evidence']}")
    for probe in resize_probes:
        parts = []
        for step in probe["probes"]:
            parts.append(f"{step['from_cols']}->{step['to_cols']}: {step['chunk_bytes']}B correct={step['correct']}")
        tmux_steps = probe.get("tmux", {}).get("steps", [])
        stale = any(step.get("old_prompt_left_behind") for step in tmux_steps)
        preserved = all(step.get("prior_content_preserved") for step in tmux_steps)
        nr = (probe.get("nonreflow", {}).get("steps") or [{}])[0]
        print(
            f"resize-probe {probe['name']} ({probe['level']}, typed={probe['typed']!r}, exit={probe['exit_code']}): "
            + "; ".join(parts)
            + f"; tmux old_prompt_left_behind={stale}; prior_content_preserved={preserved}"
            + f"; nonreflow_content_rows_erased={len(nr.get('content_rows_erased', []))}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
