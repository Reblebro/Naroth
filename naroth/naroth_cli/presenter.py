"""Deterministic live-session presenter for Naroth terminal output.

The presenter drives the level theme during a live chat session. It accepts an
injectable clock and output writer so tests can capture exact start, spinner,
stop, and report output without a real TTY or wall-clock waits.
"""
from __future__ import annotations

import contextlib
import sys
import threading
import time

from . import theme
from .levels import DEFAULT_LEVEL, get_level


class SessionPresenter:
    """Drive level banner, status, prompt, spinner, and report output."""

    def __init__(
        self,
        *,
        level: str = DEFAULT_LEVEL,
        repo=None,
        stream=None,
        writer=None,
        clock=None,
        plain: bool = False,
        force_color: bool = False,
        env=None,
        width: int | None = None,
        animate: bool = True,
        frame_interval: float = 0.08,
        sleep=None,
    ):
        self.stream = sys.stdout if stream is None else stream
        self.level = get_level(level).name
        self.repo = repo
        self.plain = bool(plain)
        self.force_color = bool(force_color)
        self.env = env
        self.width = width
        self.animate = bool(animate)
        self.frame_interval = max(0.001, float(frame_interval))
        self.clock = time.monotonic if clock is None else clock
        self.sleep = time.sleep if sleep is None else sleep
        self._write_fn, self._flush_fn = self._resolve_writer(writer)
        self._write_lock = threading.Lock()
        self._running = False
        self._work_label = ""
        self._work_started = 0.0
        self._last_frame = None
        self._spinner_active = False
        self._spinner_started = False

    def _resolve_writer(self, writer):
        if writer is None:
            flush = getattr(self.stream, "flush", None)
            return self.stream.write, flush if callable(flush) else None
        if callable(writer):
            return writer, None
        write = getattr(writer, "write", None)
        if not callable(write):
            raise TypeError("writer must be callable or have a write method")
        flush = getattr(writer, "flush", None)
        return write, flush if callable(flush) else None

    def _raw_write_locked(self, value: str) -> None:
        self._write_fn(value)
        if self._flush_fn is not None:
            self._flush_fn()

    def _work_width(self) -> int:
        if self.width is not None:
            return max(5, int(self.width))
        return theme._terminal_width()

    def _work_lines(self, label: str) -> list[str]:
        if not theme._stream_is_tty(self.stream):
            return theme.plain_work_lines(label, 10**6)
        return theme.plain_work_lines(label, self._work_width())

    def _frame_fits(self, index: int, label: str) -> bool:
        return theme.spinner_frame_fits(
            self.level, index, label, color=True, width=self._work_width()
        )

    def _stop_spinner_locked(self, *, write_clear: bool = True) -> None:
        started = self._spinner_started
        if started and write_clear:
            self._raw_write_locked("\r\x1b[2K\x1b[?25h")
        self._running = False
        self._spinner_active = False
        self._spinner_started = False
        self._work_label = ""
        self._last_frame = None

    def write(self, text="") -> None:
        """Write one chunk through the injected writer, stopping any spinner first."""
        value = str(text)
        if not value:
            return
        with self._write_lock:
            if self._spinner_active or self._spinner_started:
                self._stop_spinner_locked()
            self._raw_write_locked(value)

    def _tick_locked(self, *, force: bool = False):
        if not self._running or not self._spinner_active:
            return None
        frames = theme.spinner_frames(self.level)
        if not frames:
            return None
        elapsed = max(0.0, self._now() - self._work_started)
        index = int(elapsed / self.frame_interval + 1e-9) % len(frames)
        if not force and index == self._last_frame:
            return None
        width = self._work_width()
        if not self._frame_fits(index, self._work_label):
            self._spinner_started = False
            self._spinner_active = False
            self._last_frame = None
            lines = self._work_lines(self._work_label)
            self._raw_write_locked("\r\x1b[2K\x1b[?25h" + "\n".join(lines) + "\n")
            return None
        text = theme.render_spinner_frame(
            self.level, index, self._work_label, color=True
        )
        self._raw_write_locked("\r" + text + "\x1b[K")
        self._last_frame = index
        return text

    def _modes(self) -> tuple[bool, bool, bool, bool]:
        plain_mode = theme.plain_fallback(
            self.stream, force_color=self.force_color, plain=self.plain, env=self.env
        )
        color = not plain_mode
        spinner = theme.spinner_enabled(
            self.stream, color=color, plain=plain_mode, env=self.env
        )
        animated = self.animate and theme.animation_enabled(
            self.stream, level=self.level, color=color, plain=plain_mode, env=self.env
        )
        return plain_mode, color, spinner, animated

    def color_enabled(self) -> bool:
        """Return True when live output should use color."""
        return not self._modes()[0]

    def set_level(self, level: str) -> None:
        """Change the level used by later presenter calls."""
        self.level = get_level(level).name

    def set_repo(self, repo) -> None:
        """Change the repository shown by later presenter calls."""
        self.repo = repo

    def _now(self) -> float:
        try:
            return float(self.clock())
        except (TypeError, ValueError, OSError):
            return 0.0

    def banner(self, *, animate: bool = True) -> None:
        """Write one static level banner; repeated animation frames are disabled."""
        _plain, color, _spinner, _animated = self._modes()
        self.write(theme.render_banner(self.level, color=color, width=self.width))

    def status(self, state: str = "ready") -> None:
        """Write the level status line."""
        _plain, color, _spinner, _animated = self._modes()
        repo = self.repo if self.repo not in (None, "") else "(none)"
        self.write(
            theme.render_status_line(self.level, repo, state, color=color, width=self.width)
            + "\n"
        )

    def prompt(self) -> str:
        """Return a width-aware level prompt string with its level marker."""
        _plain, color, _spinner, _animated = self._modes()
        width = self.width if self.width is not None else theme._terminal_width()
        return theme.render_prompt(self.level, self.repo, color=color, width=width)

    def start(self, *, animate: bool = True, state: str = "ready") -> None:
        """Write the start banner and status line."""
        self.banner(animate=animate)
        self.write("\n")
        self.status(state)

    def begin_work(self, label: str) -> None:
        """Mark work in progress with a fitting spinner frame or plain line."""
        if self._running:
            self.end_work()
        clean_label = theme.sanitize_text(label)
        with self._write_lock:
            self._running = True
            self._work_label = clean_label
            self._work_started = self._now()
            self._last_frame = None
            _plain, _color, spinner, _animated = self._modes()
            width = self._work_width()
            if spinner and theme.spinner_frame_fits(
                self.level, 0, clean_label, color=True, width=width
            ):
                self._spinner_active = True
                self._spinner_started = True
                self._raw_write_locked("\x1b[?25l")
                self._tick_locked(force=True)
            else:
                self._spinner_active = False
                self._spinner_started = False
                lines = self._work_lines(clean_label)
                self._raw_write_locked("\n".join(lines) + "\n")

    def update_work(self, label: str) -> None:
        """Update the live work label for a real phase without restarting work."""
        clean_label = theme.sanitize_text(label)
        with self._write_lock:
            if not self._running:
                return
            if clean_label == self._work_label:
                return
            self._work_label = clean_label
            if self._spinner_active:
                if not self._frame_fits(0, clean_label):
                    self._spinner_started = False
                    self._spinner_active = False
                    self._last_frame = None
                    lines = self._work_lines(clean_label)
                    self._raw_write_locked("\r\x1b[2K\x1b[?25h" + "\n".join(lines) + "\n")
                    return
                self._last_frame = None
                self._tick_locked(force=True)
            else:
                lines = self._work_lines(clean_label)
                self._raw_write_locked("\n".join(lines) + "\n")

    def tick(self, *, force: bool = False):
        """Advance the spinner from the clock only while work is in progress."""
        with self._write_lock:
            return self._tick_locked(force=force)

    def end_work(self) -> None:
        """Stop the spinner and clear its line; later ticks do nothing."""
        with self._write_lock:
            if not self._running:
                return
            spinner_started = self._spinner_started
            self._running = False
            self._spinner_active = False
            self._spinner_started = False
            self._work_label = ""
            self._last_frame = None
            if spinner_started:
                self._raw_write_locked("\r\x1b[2K\x1b[?25h")

    @contextlib.contextmanager
    def working(self, label: str, *, background: bool = False):
        """Run work with a clock-driven spinner, optionally on a background ticker."""
        self.begin_work(label)
        stop = None
        thread = None
        if background and self._spinner_active:
            stop = threading.Event()

            def tick_loop():
                while not stop.wait(self.frame_interval):
                    try:
                        self.tick()
                    except (OSError, ValueError):
                        return

            thread = threading.Thread(target=tick_loop, daemon=True)
            thread.start()
        try:
            yield self
        finally:
            if stop is not None:
                stop.set()
                if thread is not None:
                    thread.join(timeout=1.0)
            self.end_work()

    def report(self, report: dict, *, include_steps: bool = True,
               include_banner: bool = False) -> None:
        """Write the level task report layout."""
        _plain, color, _spinner, _animated = self._modes()
        self.write(
            theme.render_task_report(
                report,
                level=self.level,
                color=color,
                width=self.width,
                include_steps=include_steps,
                include_banner=include_banner,
            )
        )

    def finish(self, report: dict, *, include_steps: bool = True,
               include_banner: bool = False) -> None:
        """Stop any active work and write the final level task report."""
        self.end_work()
        self.report(
            report, include_steps=include_steps, include_banner=include_banner
        )
