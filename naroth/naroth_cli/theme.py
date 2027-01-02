"""Omnivareth terminal theme using only terminal escape codes and stdlib.

Palette: deep purple, crimson, gold, and jade success accents. Each level has
pure text renderers for its banner, prompt marker, status line, spinner frames,
and task-report layout. The visible text is identical with and without color;
color wraps lines with ANSI truecolor SGR codes only. A clean plain fallback is
used when color is off, output is not a TTY, or NO_COLOR/TERM=dumb is set. Only
level MAX animates, and only on a color TTY; otherwise the full static banner is
printed. JSON mode never calls this module.
"""
from __future__ import annotations

from collections.abc import Mapping
import os
import re
import shutil
import sys
import threading
import time
import unicodedata

from . import __version__
from .levels import DEFAULT_LEVEL, get_level

THEME_NAME = "omnivareth"
DEEP_PURPLE = (58, 16, 92)
CRIMSON = (190, 24, 62)
GOLD = (236, 188, 72)
BRIGHT_GOLD = (255, 222, 128)
JADE = (104, 214, 156)
VIOLET = (178, 132, 255)
LEVEL_ACCENTS = {
    "Simple": JADE,
    "Smart": GOLD,
    "Super": CRIMSON,
    "Ultra": VIOLET,
    "MAX": BRIGHT_GOLD,
}
VERSION = __version__
RESET = "\x1b[0m"
_SGR = re.compile(r"\x1b\[[0-9;]*m")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
BOX_TL = "╭"
BOX_TR = "╮"
BOX_BL = "╰"
BOX_BR = "╯"
BOX_H = "─"
BOX_V = "│"
SPINNER_FRAMES_BY_LEVEL = {
    "Simple": ("|", "/", "-", "\\"),
    "Smart": ("·", "•", "●", "◉"),
    "Super": ("◐", "◓", "◑", "◒"),
    "Ultra": ("◇", "◆", "◈", "✦", "✧", "◈"),
    "MAX": ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"),
}
SPINNER_FRAMES = SPINNER_FRAMES_BY_LEVEL["MAX"]
_PROMPT_MARKERS = {
    "Simple": "$", "Smart": "›", "Super": "»", "Ultra": "✦", "MAX": "█",
}
_STATUS_MARKERS = {
    "Simple": "·", "Smart": "›", "Super": "▸", "Ultra": "◆", "MAX": "▣",
}
_STATUS_SEPARATORS = {
    "Simple": " | ", "Smart": " · ", "Super": " │ ", "Ultra": " ┃ ", "MAX": " █ ",
}
_REPORT_STYLES = {
    "Simple": "style: simple compact report",
    "Smart": "style: smart focused report",
    "Super": "style: super accented report",
    "Ultra": "style: ultra strong report",
    "MAX": "STYLE: MAX FULL-EFFECTS REPORT",
}
_TASK_REPORT_LAYOUTS = {
    "Simple": ("RUN STEPS", "TASK RESULT", "TEST SUMMARY", "DIFF"),
    "Smart": ("RUN STEPS", "TASK RESULT", "DIFF", "TEST SUMMARY"),
    "Super": ("LEVEL PROFILE", "RUN STEPS", "TASK RESULT", "TEST SUMMARY", "DIFF"),
    "Ultra": ("ULTRA FOCUS", "RUN STEPS", "DIFF", "TASK RESULT", "TEST SUMMARY"),
    "MAX": ("MAX PROFILE", "RUN STEPS", "TASK RESULT", "DIFF", "TEST SUMMARY",
            "MAX SIGNALS"),
}

_GLYPHS = {
    "O": [" ### ", "#   #", "#   #", "#   #", " ### "],
    "M": ["#   #", "## ##", "# # #", "#   #", "#   #"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #"],
    "I": [" ### ", "  #  ", "  #  ", "  #  ", " ### "],
    "V": ["#   #", "#   #", "#   #", " # # ", "  #  "],
    "A": [" ### ", "#   #", "#####", "#   #", "#   #"],
    "R": ["#### ", "#   #", "#### ", "#  # ", "#   #"],
    "E": ["#####", "#    ", "#### ", "#    ", "#####"],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  "],
    "H": ["#   #", "#   #", "#####", "#   #", "#   #"],
}

_ECLIPSE_COMPACT = [
    "   .-~~~-.   ",
    "  (  (o)  )  ",
    "   `-...-'   ",
]

_ECLIPSE_FRAMES = [
    [
        "             *          .          *                    ",
        "           .-''''''''''''''''''-.                     ",
        "        .-'    .-'''''''''-.    '-.          *        ",
        "       /      /   .-~~~~~~~-.   \\      \\              ",
        "      |      |   (   ( o )   )   |      |    .        ",
        "       \\      \\   `-~~~~~~~-'   /      /              ",
        "        '-.    '-...........-'    .-'        *       ",
        "           '-'''''''''''''''''-'                     ",
    ],
    [
        "          *             .             *               ",
        "           .-''''''''''''''''''-.                     ",
        "        .-'    .-'''''''''-.    '-.   *              ",
        "       /      /   .-~~~~~~~-.   \\      \\             ",
        "      |      |   (   ( o )   )   |      |  .         ",
        "       \\      \\   `-~~~~~~~-'   /      /             ",
        "        '-.    '-...........-'    .-'   *            ",
        "           '-'''''''''''''''''-'                     ",
    ],
    [
        "                 .          *          .               ",
        "           .-''''''''''''''''''-.                     ",
        "        .-'    .-'''''''''-.    '-.          *        ",
        "       /      /   .-~~~~~~~-.   \\      \\             ",
        "      |      |   (   ( o )   )   |      |    .       ",
        "       \\      \\   `-~~~~~~~-'   /      /             ",
        "        '-.    '-...........-'    .-'        *       ",
        "           '-'''''''''''''''''-'                     ",
    ],
]


def _fg(rgb, bright=False):
    prefix = "\x1b[1m" if bright else ""
    return prefix + f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def _bg(rgb):
    return f"\x1b[48;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def _accent(level: str):
    return LEVEL_ACCENTS[get_level(level).name]


def _paint(text, rgb, color, *, bold=False, background=None):
    if not color:
        return text
    start = _bg(background) if background is not None else ""
    start += _fg(rgb, bold)
    return start + text + RESET


def strip_ansi(text: str) -> str:
    return _SGR.sub("", text)


def sanitize_text(value) -> str:
    """Escape terminal control bytes so report data cannot inject escape codes."""
    return _CONTROL.sub(lambda match: f"\\x{ord(match.group(0)):02x}", str(value))


def _char_width(char: str) -> int:
    if unicodedata.combining(char):
        return 0
    if unicodedata.category(char).startswith("C"):
        return 0
    if unicodedata.east_asian_width(char) in ("W", "F"):
        return 2
    return 1


def _display_width(text: str) -> int:
    return sum(_char_width(char) for char in text)


def _visible_len(text: str) -> int:
    return _display_width(strip_ansi(str(text)))


def _pad_visible(text: str, width: int) -> str:
    return text + " " * max(0, width - _visible_len(text))


def _terminal_width() -> int:
    try:
        size = os.get_terminal_size(sys.__stdout__.fileno())
        if int(size.columns) > 0:
            return max(5, int(size.columns))
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    try:
        columns = shutil.get_terminal_size(fallback=(80, 24)).columns
    except (OSError, ValueError):
        columns = 80
    try:
        columns = int(columns)
    except (TypeError, ValueError):
        columns = 80
    return max(5, columns)


def _terminal_rows() -> int:
    try:
        rows = shutil.get_terminal_size(fallback=(80, 24)).lines
    except (OSError, ValueError):
        rows = 24
    try:
        rows = int(rows)
    except (TypeError, ValueError):
        rows = 24
    return max(4, rows)


def _wrap_visible_ranges(text: str, width: int) -> list[tuple[int, int]]:
    """Return visible-text ranges wrapped to display width, breaking long words."""
    if width <= 0:
        return [(0, len(text))]
    ranges: list[tuple[int, int]] = []
    base = 0
    for segment in text.split("\n"):
        n = len(segment)
        if n == 0 or not segment.strip():
            ranges.append((base, base))
            base += n + 1
            continue
        start = 0
        while start < n:
            limit = start
            cells = 0
            while limit < n:
                char_cells = _char_width(segment[limit])
                if cells + char_cells > width and limit > start:
                    break
                cells += char_cells
                limit += 1
            if limit >= n:
                ranges.append((base + start, base + n))
                break
            break_at = None
            if segment[limit].isspace():
                break_at = limit
            else:
                for index in range(limit - 1, start - 1, -1):
                    if segment[index].isspace():
                        break_at = index
                        break
            if break_at is not None and break_at > start and segment[start:break_at].strip():
                end = break_at
                while end > start and segment[end - 1].isspace():
                    end -= 1
                if end > start:
                    ranges.append((base + start, base + end))
                next_start = break_at
                while next_start < n and segment[next_start].isspace():
                    next_start += 1
                start = next_start
                continue
            if limit <= start:
                limit = start + 1
            ranges.append((base + start, base + limit))
            start = limit
        base += n + 1
    return ranges


def _ansi_parts(text: str):
    visible: list[str] = []
    prefixes: list[str] = []
    active_before: list[str] = []
    active = ""
    pending = ""
    pos = 0
    for match in _SGR.finditer(text):
        for char in text[pos:match.start()]:
            prefixes.append(pending)
            pending = ""
            visible.append(char)
            active_before.append(active)
        sequence = match.group(0)
        pending += sequence
        if sequence in ("\x1b[0m", "\x1b[m"):
            active = ""
        else:
            active += sequence
        pos = match.end()
    for char in text[pos:]:
        prefixes.append(pending)
        pending = ""
        visible.append(char)
        active_before.append(active)
    prefixes.append(pending)
    return "".join(visible), prefixes, active_before


def _render_ansi_range(visible: str, prefixes: list[str], active_before: list[str],
                       start: int, end: int) -> str:
    if start >= end:
        return ""
    out = active_before[start] if start < len(active_before) else ""
    for index in range(start, end):
        if index > start:
            out += prefixes[index]
        out += visible[index]
    if end == len(visible):
        out += prefixes[len(visible)]
    if "\x1b[" in out and not out.endswith(RESET):
        out += RESET
    return out


def _wrap_ansi_line(text: str, width: int) -> list[str]:
    visible, prefixes, active_before = _ansi_parts(text)
    ranges = _wrap_visible_ranges(visible, width)
    return [
        _render_ansi_range(visible, prefixes, active_before, start, end)
        for start, end in ranges
    ]


def _wrap_plain_text(text: str, width: int) -> list[str]:
    return [text[start:end] for start, end in _wrap_visible_ranges(text, width)]


def render_panel(title: str, lines: list[str], *, color: bool = False,
                 level: str | None = None, width: int | None = None) -> list[str]:
    """Return rounded box lines wrapped and padded to the terminal or given width."""
    spec = get_level(level or DEFAULT_LEVEL)
    accent = _accent(spec.name)
    border_rgb = accent
    title_rgb = accent
    clean_title = sanitize_text(title)
    content = [str(line) for line in lines]
    if not color:
        content = [sanitize_text(line) for line in content]
    total_width = _terminal_width() if width is None else max(5, int(width))
    inner = total_width - 4
    title_chunks = _wrap_plain_text(clean_title, max(1, inner - 2)) if clean_title else []
    if title_chunks and inner >= 3:
        first = title_chunks[0]
        fill = max(0, inner - 2 - _visible_len(first))
        top = BOX_TL + BOX_H + " " + first + " " + BOX_H * fill + BOX_H + BOX_TR
        extra_title = title_chunks[1:]
    else:
        top = BOX_TL + BOX_H * (inner + 2) + BOX_TR
        extra_title = title_chunks
    bottom = BOX_BL + BOX_H * (inner + 2) + BOX_BR
    if color:
        top = _paint(top, title_rgb, True, bold=True,
                     background=DEEP_PURPLE if spec.effects == "full" else None)
        bottom = _paint(bottom, border_rgb, True, bold=True)
        if extra_title:
            extra_title = [_paint(chunk, title_rgb, True, bold=True) for chunk in extra_title]
    wrapped_content: list[str] = list(extra_title)
    for line in content:
        wrapped_content.extend(_wrap_panel_content_line(line, inner))
    pad_content = total_width <= 120
    out = [top]
    for line in wrapped_content:
        padded = _pad_visible(line, inner) if pad_content else line
        if color:
            left = _paint(BOX_V, border_rgb, True, bold=True)
            right = _paint(BOX_V, border_rgb, True, bold=True)
            out.append(left + " " + padded + " " + right)
        else:
            out.append(BOX_V + " " + padded + " " + BOX_V)
    out.append(bottom)
    return out


def _wrap_plain_hanging(text: str, width: int, hang: int = 0) -> list[str]:
    width = max(1, int(width))
    hang = max(0, min(int(hang), max(0, width - 1)))
    tokens = re.findall(r"\s+|\S+", text)
    if not tokens:
        return [""]
    lines: list[str] = []
    current = ""

    def flush_line() -> None:
        nonlocal current
        lines.append(current.rstrip())
        current = " " * hang

    index = 0
    if tokens[0].isspace():
        current = tokens[0]
        index = 1
    for token in tokens[index:]:
        if token.isspace():
            current += token
            continue
        if _visible_len(current) + _display_width(token) <= width:
            current += token
            continue
        if current.strip():
            flush_line()
        available = max(1, width - _visible_len(current))
        while _display_width(token) > available:
            cut = ""
            cells = 0
            for char in token:
                char_cells = _char_width(char)
                if cells + char_cells > available and cut:
                    break
                cut += char
                cells += char_cells
            if not cut:
                cut = token[0]
            current += cut
            token = token[len(cut):]
            flush_line()
            available = max(1, width - _visible_len(current))
        current += token
    if current.strip() or not lines:
        lines.append(current.rstrip())
    return [line for line in lines if line] or [""]


def _shorten_path(path, max_len: int) -> str:
    text = sanitize_text(path if path not in (None, "") else "(none)")
    max_len = max(0, int(max_len))
    if _display_width(text) <= max_len:
        return text
    if max_len <= 1:
        return "…" if max_len == 1 else ""
    stripped = text.rstrip("/")
    parts = [part for part in stripped.split("/") if part]
    name = parts[-1] if parts else stripped or text
    if _display_width("…/" + name) <= max_len:
        best = "…/" + name
        for count in range(2, len(parts) + 1):
            candidate = "…/" + "/".join(parts[-count:])
            if _display_width(candidate) <= max_len:
                best = candidate
            else:
                break
        return best
    tail_budget = max(0, max_len - 2)
    if tail_budget > 0:
        return "…/" + name[-tail_budget:]
    return text[:max_len - 1] + "…"


def _wrap_panel_content_line(line: str, width: int) -> list[str]:
    if "\x1b[" not in line:
        stripped = line.lstrip(" ")
        if len(line) - len(stripped) >= 2 and stripped.startswith("/"):
            match = re.match(r"^(\s*\S.*?)(\s{2,})(\S.*)$", line)
            if match:
                desc_col = len(match.group(1)) + len(match.group(2))
                hang = min(desc_col, max(2, min(17, width - 8)))
                return _wrap_plain_hanging(line, width, hang)
    return _wrap_ansi_line(line, width)


def render_status_line(level: str, repo, state, *, color: bool = False,
                       width: int | None = None) -> str:
    """Return a width-aware level-specific status line with level, repo, and state."""
    spec = get_level(level)
    repo_text = sanitize_text(repo if repo not in (None, "") else "(none)")
    state_text = sanitize_text(state if state not in (None, "") else "unknown")
    parts = [
        f"{_STATUS_MARKERS[spec.name]} LEVEL {spec.name}",
        f"REPO {repo_text}",
        f"STATE {state_text}",
    ]
    separator = _STATUS_SEPARATORS[spec.name]
    total_width = _terminal_width() if width is None else max(5, int(width))
    inner = total_width - 4
    plain_inner = separator.join(parts)
    if color:
        background = DEEP_PURPLE if spec.effects == "full" else None
        strong = spec.effects in ("strong", "full")
        accent = _accent(spec.name)
        sep = _paint(separator, BRIGHT_GOLD if spec.effects == "full" else CRIMSON,
                     True, bold=True, background=background)
        level_part = _paint(parts[0], accent, True, bold=True, background=background)
        repo_part = _paint(parts[1], BRIGHT_GOLD, True, bold=strong, background=background)
        state_part = _paint(parts[2], accent, True, bold=True, background=background)
        colored_inner = level_part + sep + repo_part + sep + state_part
        border_rgb = accent
        left = _paint(BOX_V, border_rgb, True, bold=True, background=background)
        right = _paint(BOX_V, border_rgb, True, bold=True, background=background)
        wrapped = _wrap_ansi_line(colored_inner, inner)
        pad_content = total_width <= 120
        return "\n".join(
            left + " " + (_pad_visible(line, inner) if pad_content else line) + " " + right for line in wrapped
        )
    wrapped = _wrap_plain_text(plain_inner, inner)
    pad_content = total_width <= 120
    return "\n".join(
        BOX_V + " " + (_pad_visible(line, inner) if pad_content else line) + " " + BOX_V for line in wrapped
    )


def render_status_bar(level: str, repo, state, *, color: bool = False,
                      width: int | None = None) -> str:
    """Compatibility wrapper for render_status_line."""
    return render_status_line(level, repo, state, color=color, width=width)


def spinner_frames(level: str = DEFAULT_LEVEL) -> tuple[str, ...]:
    """Return the pure spinner frame tuple for a level."""
    return SPINNER_FRAMES_BY_LEVEL[get_level(level).name]


def render_spinner_frame(level: str, index: int, label: str, *,
                         color: bool = False) -> str:
    """Return one pure spinner line for a level without carriage or clear codes."""
    spec = get_level(level)
    frames = spinner_frames(spec.name)
    frame = frames[index % len(frames)]
    text = f"{frame} {sanitize_text(label)}"
    if not color:
        return text
    background = DEEP_PURPLE if spec.effects == "full" else None
    return _paint(text, _accent(spec.name), True,
                  bold=spec.effects in ("strong", "full"), background=background)


def spinner_enabled(stream, *, color: bool, plain: bool = False, env=None) -> bool:
    """Enable the progress spinner only on a color TTY outside plain mode."""
    if plain or not color:
        return False
    environment = os.environ if env is None else env
    if "NO_COLOR" in environment or environment.get("TERM") == "dumb":
        return False
    try:
        return bool(stream.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def spinner_frame_fits(level: str, index: int, label: str, *, color: bool = True,
                       width: int | None = None) -> bool:
    """Return True when one spinner frame fits on a single terminal row."""
    columns = _terminal_width() if width is None else max(5, int(width))
    text = render_spinner_frame(level, index, label, color=color)
    return _visible_len(text) <= max(1, columns - 1)


def plain_work_lines(label, width: int | None = None) -> list[str]:
    """Return one clean plain work line (or wrapped lines) that fit the width."""
    columns = _terminal_width() if width is None else max(5, int(width))
    clean = sanitize_text(" ".join(str(label).replace("\r", " ").replace("\n", " ").split()))
    prefix = "naroth: "
    full = prefix + clean
    if _visible_len(full) <= columns:
        return [full]
    if " in " in clean:
        head, tail = clean.rsplit(" in ", 1)
        compact_head = head.replace("running task at level ", "task level ")
        for candidate_head in (head, compact_head):
            fixed = prefix + candidate_head + " in "
            available = columns - _visible_len(fixed)
            if available >= 4:
                candidate = fixed + _shorten_path(tail, available)
                if _visible_len(candidate) <= columns:
                    return [candidate]
    hang = min(len(prefix), max(0, columns - 8))
    return _wrap_plain_hanging(full, columns, hang)


class Spinner:
    """Small TTY progress spinner; disabled for plain, NO_COLOR, and non-TTY."""

    def __init__(self, stream, label: str, *, color: bool = True, interval: float = 0.08,
                 level: str = DEFAULT_LEVEL):
        self.stream = stream
        self.label = sanitize_text(label)
        self.color = color
        self.interval = interval
        self.level = get_level(level).name
        self._stop = threading.Event()
        self._thread = None
        self._write_lock = threading.Lock()
        self.enabled = False

    def _frame_text(self, index: int) -> str:
        text = render_spinner_frame(self.level, index, self.label, color=self.color)
        return "\r" + text + "\x1b[K"

    def _run(self) -> None:
        index = 1
        while not self._stop.wait(self.interval):
            with self._write_lock:
                if not self.enabled:
                    return
                try:
                    self.stream.write(self._frame_text(index))
                    self.stream.flush()
                except (OSError, ValueError):
                    return
            index += 1

    def __enter__(self):
        columns = _terminal_width()
        if not spinner_frame_fits(self.level, 0, self.label, color=self.color, width=columns):
            self.enabled = False
            try:
                for line in plain_work_lines(self.label, columns):
                    self.stream.write(line + "\n")
                self.stream.flush()
            except (OSError, ValueError):
                pass
            return self
        self.enabled = True
        try:
            with self._write_lock:
                self.stream.write("\x1b[?25l" + self._frame_text(0))
                self.stream.flush()
        except (OSError, ValueError):
            self.enabled = False
            return self
        global _ACTIVE_SPINNER
        _ACTIVE_SPINNER = self
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _stop_and_clear(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        clear = False
        with self._write_lock:
            if self.enabled:
                self.enabled = False
                clear = True
                try:
                    self.stream.write("\r\x1b[2K\x1b[?25h")
                    self.stream.flush()
                except (OSError, ValueError):
                    pass
        global _ACTIVE_SPINNER
        if _ACTIVE_SPINNER is self:
            _ACTIVE_SPINNER = None
        return clear

    def __exit__(self, exc_type, exc, tb):
        self._stop_and_clear()
        return False


_ACTIVE_SPINNER = None


def clear_active_spinner() -> None:
    """Stop and clear any active one-shot spinner before other output."""
    spinner = _ACTIVE_SPINNER
    if spinner is not None:
        try:
            spinner._stop_and_clear()
        except (OSError, ValueError, RuntimeError):
            pass


def color_enabled(stream, *, force_color=False, plain=False, env=None) -> bool:
    if plain:
        return False
    if force_color:
        return True
    environment = os.environ if env is None else env
    if "NO_COLOR" in environment or environment.get("TERM") == "dumb":
        return False
    try:
        return bool(stream.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def plain_fallback(stream, *, force_color=False, plain=False, env=None) -> bool:
    """Return True when output should use the clean plain fallback."""
    return not color_enabled(stream, force_color=force_color, plain=plain, env=env)


def animation_enabled(stream, *, level: str, color: bool, plain=False, env=None) -> bool:
    """Animate only MAX on a color TTY; otherwise use the static full banner."""
    if plain or not color or level != "MAX":
        return False
    environment = os.environ if env is None else env
    if "NO_COLOR" in environment or environment.get("TERM") == "dumb":
        return False
    try:
        return bool(stream.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def block_wordmark() -> list[str]:
    rows = ["  ".join(_GLYPHS[ch][row] for ch in "OMNIVARETH") for row in range(5)]
    return rows


def _version_tag(text: str = "local coding CLI") -> str:
    return f"{text} v{VERSION}"


def _banner_content_lines(level: str, color: bool, frame=None, *,
                          compact: bool = False, wordmark: bool = True) -> list[str]:
    spec = get_level(level)
    lines: list[str] = []
    version_line = _version_tag()
    if spec.effects == "quiet" and level == "Simple":
        accent = _accent(spec.name)
        lines.append(_paint("OMNIVARETH", accent, color, bold=True))
        lines.append(_paint(version_line, BRIGHT_GOLD, color))
        return lines
    if spec.effects == "quiet":
        accent = _accent(spec.name)
        for index, row in enumerate(_ECLIPSE_COMPACT):
            rgb = GOLD if index == 1 else CRIMSON
            lines.append(_paint(row, rgb, color, bold=(index == 1)))
        lines.append(_paint("OMNIVARETH", accent, color, bold=True))
        lines.append(_paint(version_line, BRIGHT_GOLD, color))
        return lines
    accent = _accent(spec.name)
    background = DEEP_PURPLE if level == "MAX" and color else None
    if compact:
        for index, row in enumerate(_ECLIPSE_COMPACT):
            rgb = accent if index == 1 else CRIMSON
            lines.append(_paint(row, rgb, color, bold=(index == 1), background=background))
        lines.append(_paint("OMNIVARETH // local coding eclipse", accent, color,
                            bold=True, background=background))
        lines.append(_paint(version_line, BRIGHT_GOLD if level == "MAX" else accent, color,
                            bold=level == "MAX", background=background))
        if wordmark and level in ("Ultra", "MAX"):
            for row in block_wordmark():
                lines.append(_paint(row, accent, color, bold=True, background=background))
        if level == "Ultra":
            lines.append(_paint("=" * 64, accent, color, bold=True))
        elif level == "MAX":
            lines.append(_paint("#" * 64, accent, color, bold=True, background=background))
        elif level == "Super":
            lines.append(_paint("-" * 40, accent, color, bold=True))
        return lines
    rows = _ECLIPSE_FRAMES[frame if frame is not None else len(_ECLIPSE_FRAMES) - 1]
    for index, row in enumerate(rows):
        rgb = accent if index in (0, 1, 4) else CRIMSON
        lines.append(_paint(row, rgb, color, bold=(index in (0, 1, 4))))
    lines.append(_paint("OMNIVARETH // local coding eclipse", accent, color, bold=True,
                        background=DEEP_PURPLE if level == "MAX" and color else None))
    lines.append(_paint(version_line, BRIGHT_GOLD if level == "MAX" else accent, color,
                        bold=level == "MAX",
                        background=DEEP_PURPLE if level == "MAX" and color else None))
    if level in ("Ultra", "MAX"):
        for row in block_wordmark():
            lines.append(_paint(row, accent, color, bold=True,
                                background=DEEP_PURPLE if level == "MAX" and color else None))
    if level == "Ultra":
        rule = "=" * 64
        lines.append(_paint(rule, accent, color, bold=True))
    elif level == "MAX":
        rule = "#" * 64
        lines.append(_paint(rule, accent, color, bold=True, background=DEEP_PURPLE if color else None))
    elif level == "Super":
        rule = "-" * 40
        lines.append(_paint(rule, accent, color, bold=True))
    return lines


def _banner_lines(level: str, color: bool, frame=None, width: int | None = None) -> list[str]:
    spec = get_level(level)
    total_width = _terminal_width() if width is None else max(5, int(width))
    content = _banner_content_lines(spec.name, color, frame=frame)
    panel = render_panel(f"OMNIVARETH // LEVEL {spec.name}", content, color=color,
                         level=spec.name, width=total_width)
    available_rows = _terminal_rows()
    if len(panel) <= available_rows:
        return panel
    compact = _banner_content_lines(spec.name, color, frame=frame, compact=True,
                                    wordmark=True)
    compact_panel = render_panel(f"OMNIVARETH // LEVEL {spec.name}", compact,
                                 color=color, level=spec.name, width=total_width)
    if len(compact_panel) <= available_rows:
        return compact_panel
    compact_plain = _banner_content_lines(spec.name, color, frame=frame, compact=True,
                                          wordmark=False)
    return render_panel(f"OMNIVARETH // LEVEL {spec.name}", compact_plain,
                        color=color, level=spec.name, width=total_width)


def render_banner(level: str = DEFAULT_LEVEL, *, color: bool = False,
                  width: int | None = None) -> str:
    """Render only the Omnivareth banner for a level."""
    spec = get_level(level)
    return "\n".join(_banner_lines(spec.name, color, width=width)) + "\n"


def emit_banner(stream=None, *, level: str = DEFAULT_LEVEL, force_color: bool = False,
                plain: bool = False, animate: bool = False, sleep=time.sleep,
                width: int | None = None) -> None:
    """Write one static banner for interactive level changes."""
    stream = sys.stdout if stream is None else stream
    spec = get_level(level)
    plain_mode = plain_fallback(stream, force_color=force_color, plain=plain)
    color = not plain_mode
    panel_width = _terminal_width() if width is None else max(5, int(width))
    stream.write(render_banner(spec.name, color=color, width=panel_width))
    stream.flush()


def animation_frames(level: str, *, color=True, width: int | None = None) -> list[str]:
    """Return MAX banner animation frames. Other levels never animate."""
    spec = get_level(level)
    if not spec.animation:
        return []
    panel_width = _terminal_width() if width is None else max(5, int(width))
    frames = []
    for frame in range(len(_ECLIPSE_FRAMES)):
        banner = "\n".join(_banner_lines("MAX", color, frame=frame, width=panel_width)) + "\n"
        frames.append(banner)
    return frames


def _diff_line(line: str, level: str, color: bool) -> str:
    line = sanitize_text(line)
    spec = get_level(level)
    if not color:
        return line
    accent = _accent(spec.name)
    strong = spec.effects in ("strong", "full")
    background = DEEP_PURPLE if spec.effects == "full" else None
    if line.startswith("+") and not line.startswith("+++"):
        return _paint(line, JADE, color, bold=strong, background=background)
    if line.startswith("-") and not line.startswith("---"):
        return _paint(line, CRIMSON, color, bold=strong, background=background)
    if line.startswith("diff --git") or line.startswith("---") or line.startswith("+++") or line.startswith("@@"):
        return _paint(line, accent, color, bold=strong, background=background)
    return line


def _clean_step_value(value) -> str:
    text = " ".join(str(value).replace("\r", " ").replace("\n", " ").split())
    return sanitize_text(text)


def _clip_visible(text: str, limit: int = 96) -> str:
    if limit <= 3 or _display_width(text) <= limit:
        return text
    kept: list[str] = []
    cells = 0
    for char in text:
        char_cells = _char_width(char)
        if cells + char_cells > limit - 3:
            break
        kept.append(char)
        cells += char_cells
    return "".join(kept).rstrip() + "..."


def step_rows(report: dict) -> list[tuple[str, str]]:
    """Return real scan, plan, edit, test, and result rows derived from a report."""
    data = report if isinstance(report, dict) else {}
    repo = _clip_visible(_clean_step_value(data.get("repo") or "(none)"))
    status = _clean_step_value(data.get("status") or "unknown")
    planner = data.get("planner") if isinstance(data.get("planner"), dict) else {}
    tests = data.get("tests") if isinstance(data.get("tests"), dict) else {}
    baseline = tests.get("baseline") if isinstance(tests.get("baseline"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    evidence = planner.get("evidence") if isinstance(planner.get("evidence"), dict) else {}

    scanned = evidence.get("steps_scanned")
    if isinstance(scanned, int) and not isinstance(scanned, bool) and scanned >= 0:
        noun = "file" if scanned == 1 else "files"
        scan = f"scanned {scanned} source {noun} in {repo}"
        if evidence.get("scan_limit_hit"):
            cap_count = evidence.get("cap_skipped_count") or 0
            cap_files = [str(item) for item in (evidence.get("cap_skipped_files") or [])]
            shown = ", ".join(cap_files[:6])
            if cap_count > min(len(cap_files), 6):
                shown += (", " if shown else "") + f"+{cap_count - min(len(cap_files), 6)} more"
            scan += (
                f" (scan cap {evidence.get('scan_limit', 400)} hit; skipped {cap_count} file(s)"
                + (": " + shown if shown else "") + ")"
            )
        skipped_count = evidence.get("skipped_count") or 0
        if skipped_count:
            bits = []
            for item in (evidence.get("skipped_files") or [])[:6]:
                if isinstance(item, dict):
                    bits.append(f"{item.get('path')} ({item.get('reason')})")
            shown = ", ".join(bits)
            if skipped_count > min(len(evidence.get("skipped_files") or []), 6):
                shown += (", " if shown else "") + f"+{skipped_count - min(len(evidence.get('skipped_files') or []), 6)} more"
            scan += f" (skipped {skipped_count} invalid/unsafe: {shown})"
    else:
        scan = f"verified repository {repo}"

    kind = _clean_step_value(planner.get("kind") or "planner")
    if kind == "test-run":
        plan = "test-run"
    else:
        plan_bits = [kind]
        strategy = planner.get("strategy")
        if strategy:
            plan_bits.append("strategy=" + _clean_step_value(strategy))
        callers_raw = planner.get("callers")
        caller_names: list[str] = []
        if isinstance(callers_raw, (list, tuple)):
            for item in callers_raw:
                if not isinstance(item, str) or not item.strip():
                    continue
                cleaned = _clean_step_value(item)
                if cleaned and cleaned not in caller_names:
                    caller_names.append(cleaned)
        if caller_names:
            shown_callers = ", ".join(caller_names[:3])
            if len(caller_names) > 3:
                shown_callers += f" (+{len(caller_names) - 3} more)"
            plan_bits.append("callers: " + shown_callers)
        edit_count = planner.get("edit_count")
        if isinstance(edit_count, int) and not isinstance(edit_count, bool):
            plan_bits.append(f"{edit_count} edit" + ("" if edit_count == 1 else "s"))
        step_cap = planner.get("step_cap")
        if isinstance(step_cap, int) and not isinstance(step_cap, bool) and step_cap > 0:
            plan_bits.append(f"step cap={step_cap}")
        planner_status = _clean_step_value(planner.get("status"))
        if planner_status == "unsupported":
            plan_bits.append("could not plan")
        plan = _clip_visible(", ".join(plan_bits), limit=300)

    changed_raw = data.get("changed_files")
    changed = []
    if isinstance(changed_raw, (list, tuple)):
        changed = [_clean_step_value(item) for item in changed_raw if str(item).strip()]
    diff = data.get("diff") or ""
    added = 0
    removed = 0
    if isinstance(diff, str):
        for line in diff.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                added += 1
            elif line.startswith("-") and not line.startswith("---"):
                removed += 1
    if changed:
        shown = ", ".join(changed[:3])
        if len(changed) > 3:
            shown += f" +{len(changed) - 3} more"
        noun = "file" if len(changed) == 1 else "files"
        edit = _clip_visible(f"{len(changed)} {noun}: {shown} (+{added}/-{removed})")
    elif added or removed:
        edit = f"no files changed (+{added}/-{removed})"
    else:
        edit = "no files changed"

    runner = _clean_step_value(tests.get("runner") or "not_selected")
    baseline_status = _plain_status(baseline.get("status") or "not_run")
    after_status = _plain_status(after.get("status") or "not_run")
    if kind == "test-run":
        if runner == "skipped" or after_status == "not_run":
            test = "test run not run (runner skipped)"
        else:
            test = _clip_visible(f"test run {after_status} ({runner})")
    elif runner == "not_selected" and baseline_status == "not_run" and after_status == "not_run":
        test = "not run (tests disabled or not selected)"
    else:
        test = _clip_visible(
            f"baseline {baseline_status} -> after {after_status} ({runner})"
        )

    result = _display_status(status).upper()
    error = data.get("error")
    if error:
        result = result + " - " + _clean_step_value(error)
    return [
        ("scan", scan),
        ("plan", plan),
        ("edit", edit),
        ("test", test),
        ("result", result),
    ]


def step_marker(level: str = DEFAULT_LEVEL) -> str:
    """Return a level-specific step marker, keeping Ultra quieter than MAX."""
    spec = get_level(level)
    return {
        "Simple": "·",
        "Smart": "›",
        "Super": "▸",
        "Ultra": "◆",
        "MAX": "▣",
    }[spec.name]


def prompt_marker(level: str = DEFAULT_LEVEL) -> str:
    """Return a level-specific prompt marker."""
    return _PROMPT_MARKERS[get_level(level).name]


def task_report_layout(level: str = DEFAULT_LEVEL) -> tuple[str, ...]:
    """Return the ordered task-report section keys for a level."""
    return _TASK_REPORT_LAYOUTS[get_level(level).name]


def render_step_line(label: str, value, *, color: bool = False,
                     level: str | None = None, success: bool | None = None) -> str:
    """Render one aligned, sanitized step line with optional truecolor accent."""
    spec = get_level(level or DEFAULT_LEVEL)
    clean_label = sanitize_text(label)
    clean_value = _clean_step_value(value)
    line = f"{step_marker(spec.name)} {clean_label:<6}  {clean_value}"
    if not color:
        return line
    if clean_label == "result" and success is not None:
        rgb = JADE if success else CRIMSON
    else:
        rgb = _accent(spec.name)
    return _paint(line, rgb, color, bold=(spec.effects in ("strong", "full")),
                  background=DEEP_PURPLE if spec.effects == "full" else None)


def _display_status(value) -> str:
    text = str(value or "")
    mapping = {
        "passed_untrusted": "not_verified",
        "planner_failed": "not_planned",
        "no_defect": "nothing_to_change",
        "refused": "refused",
        "task_rejected": "refused",
    }
    return mapping.get(text, text)


def _plain_status(value) -> str:
    text = str(value or "")
    mapping = {
        "passed_verified": "passed, verified",
        "passed_unverified": "passed, not verified",
        "passed_untrusted": "reported pass, not verified",
        "planner_failed": "could not plan",
        "no_defect": "no defect; nothing needs to change",
        "refused": "refused",
        "task_rejected": "refused",
        "no_patch": "no files changed",
        "tests_failed": "tests failed",
        "tests_not_run": "tests not run",
        "not_run": "not run",
    }
    return mapping.get(text, _display_status(text).replace("_", " "))


def render_step_lines(report: dict, *, level: str | None = None,
                      color: bool = False, width: int | None = None) -> list[str]:
    """Render scan, plan, edit, test, and result lines wrapped cleanly."""
    data = report if isinstance(report, dict) else {}
    columns = _terminal_width() if width is None else max(10, int(width))
    spec = get_level(level or data.get("level") or DEFAULT_LEVEL)
    passed = _clean_step_value(data.get("status") or "").lower() in (
        "passed_verified", "passed_unverified"
    )
    rendered: list[str] = []
    token_limit = max(8, columns - 10)
    for label, value in step_rows(data):
        line = render_step_line(label, value, color=False, level=spec.name,
                                success=passed)
        line = re.sub(
            r"\S+",
            lambda match: (
                _shorten_path(match.group(0), token_limit)
                if "/" in match.group(0)
                and _display_width(match.group(0)) > token_limit
                else match.group(0)
            ),
            line,
        )
        pieces = _wrap_plain_hanging(line, columns, 10)
        if not color:
            rendered.extend(pieces)
            continue
        if label == "result" and passed is not None:
            rgb = JADE if passed else CRIMSON
        else:
            rgb = _accent(spec.name)
        background = DEEP_PURPLE if spec.effects == "full" else None
        rendered.extend(
            _paint(piece, rgb, color, bold=(spec.effects in ("strong", "full")),
                   background=background)
            for piece in pieces
        )
    return rendered


def _fit_prompt_text(level: str, repo, width: int | None = None) -> str:
    spec = get_level(level)
    repo_text = sanitize_text(repo if repo not in (None, "") else "(none)")
    columns = _terminal_width() if width is None else max(5, int(width))
    available = max(5, columns - 6)
    marker = prompt_marker(spec.name)
    full_prefix = f"{marker} repo "
    full_suffix = f" {BOX_V} OMNIVARETH [{spec.name}] > "
    full = f"{marker} {_render_prompt_base(spec.name, repo, color=False)}"
    if _visible_len(full) <= available:
        return full
    compact_prefix = f"{marker} repo "
    compact_suffix = f" {BOX_V} {spec.name} > "
    stripped_repo = repo_text.rstrip("/")
    repo_name = stripped_repo.rsplit("/", 1)[-1] if "/" in stripped_repo else stripped_repo
    leaf = f"…/{repo_name}" if repo_name and "/" in stripped_repo else repo_text
    shorten_more = _visible_len(full) - available >= 4
    if shorten_more and _visible_len(leaf) < _visible_len(repo_text):
        candidate = full_prefix + leaf + full_suffix
        if _visible_len(candidate) <= available:
            return candidate
    compact = compact_prefix + repo_text + compact_suffix
    if _visible_len(compact) <= available:
        return compact
    path_budget = available - _visible_len(full_prefix + full_suffix)
    if path_budget >= 6:
        shortened = _shorten_path(repo_text, path_budget)
        candidate = full_prefix + shortened + full_suffix
        if _visible_len(candidate) <= available:
            return candidate
    path_budget = available - _visible_len(compact_prefix + compact_suffix)
    if path_budget >= 3:
        if shorten_more and _visible_len(leaf) < _visible_len(repo_text):
            candidate = compact_prefix + leaf + compact_suffix
            if _visible_len(candidate) <= available:
                return candidate
        shortened = _shorten_path(repo_text, path_budget)
        candidate = compact_prefix + shortened + compact_suffix
        if _visible_len(candidate) <= available:
            return candidate
    minimal = f"{marker} {spec.name} > "
    if _visible_len(minimal) <= available:
        return minimal
    return f"{marker} > " if _visible_len(f"{marker} > ") <= available else marker


def _render_prompt_base(level: str = DEFAULT_LEVEL, repo=None, *, color: bool = False) -> str:
    """Render a prompt line that shows the target repo, level, and Omnivareth name."""
    spec = get_level(level)
    repo_text = sanitize_text(repo if repo not in (None, "") else "(none)")
    prompt = f"repo {repo_text} {BOX_V} OMNIVARETH [{spec.name}] > "
    if color:
        return _paint(prompt, GOLD, True, bold=True)
    return prompt


def render_prompt(level: str = DEFAULT_LEVEL, repo=None, *, color: bool = False,
                  width: int | None = None) -> str:
    """Render a width-aware level prompt that never exceeds the terminal row."""
    spec = get_level(level)
    prompt = _fit_prompt_text(spec.name, repo, width=width)
    if color:
        background = DEEP_PURPLE if spec.effects == "full" else None
        return _paint(prompt, _accent(spec.name), True,
                      bold=spec.effects in ("strong", "full"), background=background)
    return prompt


def _stream_is_tty(stream) -> bool:
    try:
        return bool(stream.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def read_prompt_line(presenter, stream, prompt: str, *,
                     reflow: bool | None = None) -> str:
    """Read one prompt line, with a newline-safe clean pipe path."""
    if stream is sys.stdout and _stream_is_tty(sys.stdin) and _stream_is_tty(stream):
        return _read_tty_prompt_line(presenter, stream, prompt, reflow=reflow)
    output_tty = _stream_is_tty(stream)
    safe_prompt = prompt if output_tty else strip_ansi(prompt)
    presenter.write(safe_prompt + "\n")
    line = sys.stdin.readline()
    if line == "":
        raise EOFError
    return line.rstrip("\n")


def _wrap_prompt_input_lines(prompt: str, typed: str, width: int) -> list[str]:
    """Wrap the prompt and typed text on word boundaries with a continuation indent."""
    effective = max(1, int(width) - 1)
    hang = min(2, max(0, effective - 1))
    words = re.findall(r"\S+", typed)
    if not words:
        return [prompt]
    lines: list[str] = []
    current = prompt
    first = True
    for word in words:
        if first:
            sep = "" if current.endswith(" ") or not current else " "
        else:
            sep = " "
        if _display_width(current) + _display_width(sep) + _display_width(word) <= effective:
            current += sep + word
            first = False
            continue
        if current.strip():
            lines.append(current.rstrip())
        hang_prefix = " " * hang
        row = hang_prefix
        remaining = word
        while remaining:
            available = effective - _display_width(row)
            if available <= 0:
                lines.append(row.rstrip())
                row = hang_prefix
                available = effective - _display_width(row)
            cut = ""
            cells = 0
            for char in remaining:
                char_cells = _char_width(char)
                if cut and cells + char_cells > available:
                    break
                if not cut and char_cells > available:
                    cut = char
                    break
                cut += char
                cells += char_cells
            row += cut
            remaining = remaining[len(cut):]
            if remaining:
                lines.append(row.rstrip())
                row = hang_prefix
        current = row
        first = False
    lines.append(current if current.strip() or not lines else " " * hang)
    return lines


def _prompt_screen_rows(lines: list[str], width: int) -> int:
    """Return the larger of stored rows and rows the old lines need at width."""
    columns = max(1, int(width))
    total = 0
    for line in lines:
        cells = 0
        rows = 1
        for char in strip_ansi(str(line)):
            char_width = _char_width(char)
            if char_width <= 0:
                continue
            if cells > 0 and cells + char_width > columns:
                rows += 1
                cells = 0
            cells += char_width
        total += rows
    return max(total, len(lines))


TERMINAL_REFLOW_ENV = "NAROTH_TERMINAL_REFLOW"
TERMINAL_REFLOW_KEYS = (TERMINAL_REFLOW_ENV, "terminal_reflow")


def parse_terminal_reflow(value) -> bool | None:
    """Return True for 1, False for 0, or None for any other value."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip()
        if text == "1":
            return True
        if text == "0":
            return False
    return None


def terminal_reflow_enabled(env=None, *more_sources) -> bool:
    """Return the terminal reflow mode; default on, env var wins, 0 is off."""
    environment = os.environ if env is None else env
    for source in (environment,) + more_sources:
        if not isinstance(source, Mapping):
            continue
        for key in TERMINAL_REFLOW_KEYS:
            if key in source:
                parsed = parse_terminal_reflow(source[key])
                if parsed is not None:
                    return parsed
    return False


def state_terminal_reflow_clean(state) -> dict:
    """Return the clean user-state entry for the saved terminal reflow mode."""
    if not isinstance(state, Mapping):
        return {}
    for key in TERMINAL_REFLOW_KEYS:
        if key in state:
            parsed = parse_terminal_reflow(state[key])
            if parsed is not None:
                return {"terminal_reflow": parsed}
    return {}


def with_state_reflow(clean, state) -> dict:
    """Add the saved terminal reflow entry to a clean user-state dict."""
    clean.update(state_terminal_reflow_clean(state))
    return clean


def session_terminal_reflow(session) -> bool:
    """Return the reflow mode from env, repo config, and saved user state."""
    from .chat import load_user_state
    from .config import terminal_reflow_values

    env = getattr(session, "env", None)
    repo = getattr(session, "repo", None)
    home = getattr(session, "home", None)
    environment = os.environ if env is None else env
    repo_values = terminal_reflow_values(repo) if repo is not None else {}
    state = load_user_state(home) if home is not None else {}
    return terminal_reflow_enabled(environment, repo_values, state)


def _read_tty_prompt_line(presenter, stream, prompt: str, *,
                          reflow: bool | None = None) -> str:
    """Read one TTY line in cbreak mode so typed words wrap without splitting."""
    import codecs
    import select
    import signal
    import termios

    display_prompt = strip_ansi(prompt)
    fd = sys.stdin.fileno()
    original = termios.tcgetattr(fd)
    mode = list(original)
    mode[3] = int(mode[3]) & ~(termios.ECHO | termios.ICANON)
    mode[6] = list(mode[6])
    mode[6][termios.VMIN] = 1
    mode[6][termios.VTIME] = 0
    decoder = codecs.getincrementaldecoder("utf-8")("ignore")
    typed = ""
    start_width = _terminal_width()
    level = getattr(presenter, "level", None)
    repo = getattr(presenter, "repo", None)
    if reflow is None:
        reflow = getattr(presenter, "terminal_reflow", None)
    if reflow is None:
        reflow = terminal_reflow_enabled(
            getattr(presenter, "env", None),
            getattr(presenter, "state", None),
        )
    reflow_enabled = bool(reflow)

    def prompt_at_width(width: int) -> str:
        if not level:
            return display_prompt
        try:
            return strip_ansi(render_prompt(level, repo, color=False, width=width))
        except (AttributeError, TypeError, ValueError):
            return display_prompt

    prompt_follows_width = prompt_at_width(start_width) == display_prompt
    last_width = start_width
    prev_lines = [display_prompt]
    escape_buffer = None
    history_module = sys.modules.get("readline")
    history_position = None
    history_draft = ""
    resize_pending = False

    def current_prompt(width: int) -> str:
        if prompt_follows_width:
            return prompt_at_width(width)
        return display_prompt

    def on_resize(_signum, _frame) -> None:
        nonlocal resize_pending
        resize_pending = True

    previous_winch = None
    winch_installed = False
    try:
        previous_winch = signal.getsignal(signal.SIGWINCH)
        signal.signal(signal.SIGWINCH, on_resize)
        winch_installed = True
    except (AttributeError, OSError, ValueError):
        winch_installed = False

    def write_raw(text: str) -> None:
        stream.write(text)
        stream.flush()

    def history_count() -> int:
        if history_module is None:
            return 0
        try:
            getter = getattr(history_module, "get_current_history_length", None)
            return int(getter()) if callable(getter) else 0
        except (AttributeError, OSError, TypeError, ValueError, RuntimeError):
            return 0

    def history_item(index: int):
        if history_module is None:
            return None
        try:
            getter = getattr(history_module, "get_history_item", None)
            item = getter(index) if callable(getter) else None
            return item if isinstance(item, str) else None
        except (AttributeError, OSError, TypeError, ValueError, RuntimeError):
            return None

    def recall_history(direction: int) -> None:
        nonlocal typed, history_position, history_draft
        count = history_count()
        if count <= 0:
            return
        if direction < 0:
            if history_position is None:
                history_draft = typed
                history_position = count + 1
            target = history_position - 1
            if target < 1:
                return
            item = history_item(target)
            if item is None:
                return
            history_position = target
        else:
            if history_position is None:
                return
            target = history_position + 1
            if target > count:
                history_position = None
                typed = history_draft
                redraw_typed()
                return
            item = history_item(target)
            if item is None:
                return
            history_position = target
        typed = item
        redraw_typed()

    def complete_tab() -> None:
        nonlocal typed, history_position, history_draft
        if history_module is None or not typed:
            return
        try:
            getter = getattr(history_module, "get_completer", None)
            completer = getter() if callable(getter) else None
        except (AttributeError, OSError, TypeError, ValueError, RuntimeError):
            completer = None
        if not callable(completer):
            return
        matches: list[str] = []
        for state in range(64):
            try:
                item = completer(typed, state)
            except (AttributeError, OSError, TypeError, ValueError, RuntimeError):
                break
            if item is None:
                break
            if isinstance(item, str) and item not in matches:
                matches.append(item)
        if not matches:
            return
        completed = matches[0] if len(matches) == 1 else os.path.commonprefix(matches)
        if completed and completed != typed:
            typed = completed
            history_position = None
            history_draft = ""
            redraw_typed()

    def redraw(new_lines: list[str], *, force: bool = False,
               old_rows: int | None = None) -> None:
        nonlocal prev_lines
        if not force and new_lines == prev_lines:
            return
        if (
            not force
            and len(new_lines) == len(prev_lines)
            and new_lines[:-1] == prev_lines[:-1]
            and new_lines[-1].startswith(prev_lines[-1])
        ):
            write_raw(new_lines[-1][len(prev_lines[-1]):])
            prev_lines = new_lines
            return
        rows_to_clear = len(prev_lines)
        if old_rows is not None and old_rows > rows_to_clear:
            rows_to_clear = old_rows
        sequence = "\r\x1b[2K"
        for _ in range(rows_to_clear - 1):
            sequence += "\x1b[1A\r\x1b[2K"
        sequence += new_lines[0]
        for line in new_lines[1:]:
            sequence += "\r\n" + line
        write_raw(sequence)
        prev_lines = new_lines

    def redraw_typed() -> None:
        nonlocal last_width
        width = _terminal_width()
        last_width = width
        redraw(_wrap_prompt_input_lines(current_prompt(width), typed, width))

    def sync_resize() -> None:
        nonlocal last_width, resize_pending
        width = _terminal_width()
        if width != last_width:
            lines = _wrap_prompt_input_lines(current_prompt(width), typed, width)
            if reflow_enabled:
                old_rows = max(len(prev_lines), _prompt_screen_rows(prev_lines, width))
            else:
                old_rows = len(prev_lines)
            redraw(lines, force=True, old_rows=old_rows)
            last_width = width
        elif resize_pending:
            lines = _wrap_prompt_input_lines(current_prompt(width), typed, width)
            redraw(lines)
        resize_pending = False

    try:
        termios.tcsetattr(fd, termios.TCSANOW, mode)
        presenter.write(display_prompt)
        while True:
            if resize_pending or _terminal_width() != last_width:
                sync_resize()
            try:
                ready, _, _ = select.select([fd], [], [], 0.02)
            except InterruptedError:
                continue
            if not ready:
                continue
            try:
                data = os.read(fd, 1)
            except InterruptedError:
                continue
            if not data:
                raise EOFError
            if resize_pending or _terminal_width() != last_width:
                sync_resize()
            for char in decoder.decode(data):
                if escape_buffer is not None:
                    escape_buffer += char
                    if char.isalpha() or char == "~":
                        sequence = escape_buffer
                        escape_buffer = None
                        if sequence == "[A":
                            recall_history(-1)
                        elif sequence == "[B":
                            recall_history(1)
                    continue
                if char == "\x1b":
                    escape_buffer = ""
                    continue
                if char in ("\r", "\n"):
                    if typed and history_module is not None:
                        try:
                            add = getattr(history_module, "add_history", None)
                            if callable(add):
                                add(typed)
                        except (AttributeError, OSError, TypeError, ValueError, RuntimeError):
                            pass
                    write_raw("\r\n")
                    return typed
                if char in ("\x7f", "\x08"):
                    if typed:
                        typed = typed[:-1]
                        history_position = None
                        history_draft = ""
                        redraw_typed()
                    continue
                if char == "\t":
                    complete_tab()
                    continue
                if char == "\x03":
                    raise KeyboardInterrupt
                if char == "\x04":
                    if not typed:
                        raise EOFError
                    continue
                if ord(char) < 32:
                    continue
                typed += char
                history_position = None
                history_draft = ""
                redraw_typed()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, original)
        if winch_installed:
            try:
                signal.signal(signal.SIGWINCH, previous_winch)
            except (AttributeError, OSError, ValueError):
                pass


def render_task_report(report: dict, *, level=None, color=False, width: int | None = None,
                       include_steps: bool = True, include_banner: bool = True) -> str:
    """Render a level-specific readable task report. Colored output strips to plain."""
    chosen = level or report.get("level") or DEFAULT_LEVEL
    spec = get_level(chosen)
    label_rgb = _accent(spec.name)
    panel_width = _terminal_width() if width is None else max(5, int(width))

    def row(label: str, value: str) -> str:
        from . import session_resume
        if isinstance(value, str):
            value = session_resume.scrub_text(value)
        return _paint(
            sanitize_text(label + ": " + str(value)),
            label_rgb, color, bold=(spec.effects in ("strong", "full")),
            background=DEEP_PURPLE if color and spec.effects == "full" else None,
        )

    tests = report.get("tests") or {}
    baseline = tests.get("baseline") or {}
    after = tests.get("after") or {}
    planner = report.get("planner") or {}
    full_access = report.get("full_access") or {}
    apply_info = report.get("apply") or {}
    artifacts = report.get("artifacts") or {}

    lines: list[str] = []
    if include_banner:
        lines.extend(_banner_lines(chosen, color, width=panel_width))
        lines.append("")
    lines.append(render_status_line(spec.name, report.get("repo"), _plain_status(report.get("status")),
                                    color=color, width=panel_width))
    lines.append("")

    style_text = _REPORT_STYLES[spec.name]
    if color:
        style_rgb = _accent(spec.name)
        style_painted = _paint(
            style_text, style_rgb, True,
            bold=spec.effects in ("strong", "full"),
            background=DEEP_PURPLE if spec.effects == "full" else None,
        )
        lines.extend(_wrap_ansi_line(style_painted, panel_width))
    else:
        lines.extend(_wrap_plain_text(style_text, panel_width))
    lines.append("")

    blocks: dict[str, list[str]] = {
        "RUN STEPS": render_panel(
            "RUN STEPS", render_step_lines(report, level=chosen, color=color,
                                           width=max(10, panel_width - 4)),
            color=color, level=chosen, width=panel_width,
        ),
    }

    result_rows: list[str] = []
    if spec.effects in ("strong", "full"):
        bar = " " + f"OMNIVARETH  //  LEVEL {spec.name}  //  EFFECTS {spec.effects.upper()} " + " "
        result_rows.append(_paint(bar, GOLD, color, bold=True, background=DEEP_PURPLE if color else None))
    result_rows.append(row("level", spec.name))
    result_rows.append(row("effects", spec.effects))
    result_rows.append(row("status", _plain_status(report.get("status"))))
    result_rows.append(row("goal", report.get("goal")))
    result_rows.append(row("repo", report.get("repo")))
    result_rows.append(row("run dir", report.get("run_dir")))
    result_rows.append(row("work copy", report.get("work_copy")))
    result_rows.append(row("work branch", report.get("work_branch")))
    planner_kind = str(planner.get("kind"))
    if planner_kind == "test-run":
        planner_text = "test-run (configured tests only, no edit plan)"
    elif planner_kind == "native-naroth-planner":
        planner_text = planner_kind + " (deterministic, no external service)"
    else:
        planner_text = planner_kind + " (explicit edit plan)"
    result_rows.append(row("planner", planner_text))
    plan_callers = planner.get("callers")
    if isinstance(plan_callers, (list, tuple)):
        caller_names = [
            str(item) for item in plan_callers
            if isinstance(item, str) and item.strip()
        ]
        if caller_names:
            result_rows.append(row("callers", ", ".join(caller_names)))
    attempts_value = planner.get("attempts")
    steps_value = planner.get("steps")
    attempts_text = (
        str(attempts_value)
        if isinstance(attempts_value, int) and not isinstance(attempts_value, bool)
        else "none"
    )
    steps_text = (
        str(steps_value)
        if isinstance(steps_value, int) and not isinstance(steps_value, bool)
        else "0"
    )
    result_rows.append(row("attempts", attempts_text))
    result_rows.append(row("steps", steps_text))
    step_cap_value = planner.get("step_cap")
    if isinstance(step_cap_value, int) and not isinstance(step_cap_value, bool):
        result_rows.append(row("step cap", str(step_cap_value)))
    access_text = "enabled (opt-in)" if full_access.get("enabled") else "off (default limited)"
    if full_access.get("enabled"):
        access_text += "; run tests as root: " + ("yes" if full_access.get("run_as_root") else "no")
    result_rows.append(row("full access", access_text))
    if report.get("error"):
        result_rows.append(row("error", report.get("error")))
    outside = full_access.get("outside_edits") or []
    if outside:
        result_rows.append(row("outside edits", ", ".join(str(item.get("path")) for item in outside if isinstance(item, dict))))
    changed = report.get("changed_files") or []
    result_rows.append(row("changed files", ", ".join(changed) if changed else "(none)"))
    result_rows.append(row("patch", artifacts.get("changes_patch")))
    if full_access.get("enabled") or artifacts.get("outside_patch"):
        result_rows.append(row("outside patch", artifacts.get("outside_patch")))
    result_rows.append(row("report", artifacts.get("report")))
    if apply_info.get("requested"):
        result_rows.append(row("apply", apply_info.get("status") + (": " + str(apply_info["reason"]) if apply_info.get("reason") else "")))
    result_text = sanitize_text(_display_status(report.get("status", "error")).upper())
    if color:
        result_rgb = JADE if report.get("status") in ("passed_verified", "passed_unverified") else CRIMSON
        result_line = _paint("result: " + result_text, result_rgb, color, bold=True)
        if spec.effects in ("strong", "full"):
            result_line = _paint("result: " + result_text, result_rgb, color, bold=True, background=DEEP_PURPLE)
    else:
        result_line = "result: " + result_text
    result_rows.append(result_line)
    blocks["TASK RESULT"] = render_panel("TASK RESULT", result_rows, color=color, level=chosen,
                                        width=panel_width)

    diff = report.get("diff") or ""
    diff_rows: list[str] = []
    if diff:
        for diff_line in diff.rstrip("\n").splitlines():
            diff_rows.append(_diff_line(diff_line, chosen, color))
    else:
        diff_rows.append(row("diff", "(empty)"))
    if outside:
        diff_rows.append(row("outside diff", ""))
        for item in outside:
            if isinstance(item, dict) and item.get("diff"):
                for diff_line in str(item["diff"]).rstrip("\n").splitlines():
                    diff_rows.append(_diff_line(diff_line, chosen, color))
    blocks["DIFF"] = render_panel("diff: (+ added, - removed)", diff_rows, color=color,
                                   level=chosen, width=panel_width)

    if tests.get("mode") == "test-only":
        test_rows = [row(
            "tests",
            "mode=test-only runner={} sandbox={} result={}".format(
                tests.get("runner", "not_selected"), tests.get("sandbox", "none"),
                _plain_status(after.get("status", "not_run")),
            ),
        )]
    else:
        test_rows = [
            row(
                "tests",
                "runner={} sandbox={} baseline={} after={}".format(
                    tests.get("runner", "not_selected"), tests.get("sandbox", "none"),
                    _plain_status(baseline.get("status", "not_run")),
                    _plain_status(after.get("status", "not_run")),
                ),
            )
        ]
    if tests.get("reason"):
        test_rows.append(row("tests note", tests["reason"]))
    if tests.get("warning"):
        test_rows.append(row("warning", tests["warning"]))
    after_command = tests.get("configured_command") or after.get("command")
    if not after_command:
        after_command = (after.get("unittest") or {}).get("command")
    if isinstance(after_command, (list, tuple)) and after_command:
        shown_command = " ".join(str(part) for part in after_command)
    elif isinstance(after_command, str) and after_command.strip():
        shown_command = after_command.strip()
    else:
        shown_command = "(not run)"
    test_rows.append(row("command", shown_command))
    test_rows.append(row("exit code", after.get("exit_code") if after.get("exit_code") is not None else "not run"))
    raw_output = after.get("output") if isinstance(after.get("output"), str) else ""
    tail_lines = [line.rstrip() for line in raw_output.splitlines() if line.strip()][-5:]
    test_rows.append(row("last lines", " | ".join(tail_lines) if tail_lines else "(none)"))
    blocks["TEST SUMMARY"] = render_panel("TEST SUMMARY", test_rows, color=color, level=chosen,
                                          width=panel_width)

    if spec.name in ("Super", "Ultra", "MAX"):
        background = DEEP_PURPLE if color and spec.effects == "full" else None
        strong = spec.effects in ("strong", "full")
        if spec.name == "MAX":
            profile_title = "MAX PROFILE"
            profile_rows = [
                _paint(f"LEVEL={spec.name}", BRIGHT_GOLD, color, bold=True, background=background),
                _paint(f"EFFECTS={spec.effects.upper()}", BRIGHT_GOLD, color, bold=True, background=background),
                _paint(f"EDIT BUDGET={spec.edit_budget}", BRIGHT_GOLD, color, bold=True, background=background),
                _paint(f"ROUND BUDGET={spec.round_budget}", BRIGHT_GOLD, color, bold=True, background=background),
                _paint(f"RETRY BUDGET={spec.retry_budget}", BRIGHT_GOLD, color, bold=True, background=background),
                _paint(f"TEST TIMEOUT={spec.default_timeout}/{spec.timeout_cap}", BRIGHT_GOLD, color, bold=True, background=background),
                _paint("ANIMATION=" + ("ON" if spec.animation else "OFF"), BRIGHT_GOLD, color, bold=True, background=background),
            ]
        elif spec.name == "Ultra":
            profile_title = "ULTRA FOCUS"
            profile_rows = [
                _paint(f"level={spec.name}", label_rgb, color, bold=strong),
                _paint(f"effects={spec.effects}", label_rgb, color, bold=strong),
                _paint(f"edit_budget={spec.edit_budget}", label_rgb, color, bold=strong),
                _paint(f"round_budget={spec.round_budget}", label_rgb, color, bold=strong),
                _paint(f"retry_budget={spec.retry_budget}", label_rgb, color, bold=strong),
                _paint(f"timeout={spec.default_timeout}s/{spec.timeout_cap}s", label_rgb, color, bold=strong),
                _paint("animation=" + ("on" if spec.animation else "off"), label_rgb, color, bold=strong),
            ]
        else:
            profile_title = "LEVEL PROFILE"
            profile_rows = [
                _paint(f"level={spec.name}", label_rgb, color, bold=strong),
                _paint(f"effects={spec.effects}", label_rgb, color, bold=strong),
                _paint(f"edit_budget={spec.edit_budget}", label_rgb, color, bold=strong),
                _paint(f"round_budget={spec.round_budget}", label_rgb, color, bold=strong),
                _paint(f"retry_budget={spec.retry_budget}", label_rgb, color, bold=strong),
                _paint(f"timeout={spec.default_timeout}s/{spec.timeout_cap}s", label_rgb, color, bold=strong),
                _paint("animation=" + ("on" if spec.animation else "off"), label_rgb, color, bold=strong),
            ]
        blocks[profile_title] = render_panel(profile_title, profile_rows, color=color,
                                              level=chosen, width=panel_width)

    if spec.name == "MAX":
        background = DEEP_PURPLE if color else None
        changed_count = len(changed) if isinstance(changed, (list, tuple)) else 0
        signal_rows = [
            _paint(sanitize_text(f"STATUS {_display_status(report.get('status') or 'unknown').upper()}"),
                   BRIGHT_GOLD, color, bold=True, background=background),
            _paint(sanitize_text(
                f"STRATEGY {str(planner.get('strategy') or planner.get('kind') or 'none').upper()}"),
                BRIGHT_GOLD, color, bold=True, background=background),
            _paint(sanitize_text(f"CHANGED {changed_count}"), BRIGHT_GOLD, color, bold=True,
                   background=background),
            _paint(
                sanitize_text(
                    f"TESTS {_display_status(baseline.get('status') or 'not_run').upper()} -> "
                    f"{_display_status(after.get('status') or 'not_run').upper()}"
                ),
                BRIGHT_GOLD, color, bold=True, background=background,
            ),
        ]
        blocks["MAX SIGNALS"] = render_panel("MAX SIGNALS", signal_rows, color=color,
                                              level=chosen, width=panel_width)

    for key in _TASK_REPORT_LAYOUTS[spec.name]:
        if key == "RUN STEPS" and not include_steps:
            continue
        lines.extend(blocks[key])
        lines.append("")
    while lines and lines[-1] == "":
        lines.pop()
    from . import voice as _voice
    usage_text = sanitize_text(_voice.usage_line(spec.name, report))
    usage_chunks: list[str] = []
    usage_current = ""
    for index, field in enumerate(usage_text.split("|")):
        piece = field if index == 0 else "|" + field
        if usage_current and _display_width(usage_current) + _display_width(piece) > panel_width:
            usage_chunks.extend(_wrap_plain_text(usage_current, panel_width))
            usage_current = piece
        else:
            usage_current += piece
    if usage_current:
        usage_chunks.extend(_wrap_plain_text(usage_current, panel_width))
    if color:
        usage_rgb = _accent(spec.name)
        usage_chunks = [
            _paint(
                chunk, usage_rgb, True,
                bold=spec.effects in ("strong", "full"),
                background=DEEP_PURPLE if spec.effects == "full" else None,
            )
            for chunk in usage_chunks
        ]
    lines.append("")
    lines.extend(usage_chunks)
    return "\n".join(lines) + "\n"


def render_human(report: dict, *, level=None, color=False, width: int | None = None,
                 include_steps: bool = True, include_banner: bool = True) -> str:
    """Compatibility wrapper for the pure render_task_report function."""
    return render_task_report(
        report, level=level, color=color, width=width,
        include_steps=include_steps, include_banner=include_banner,
    )


def emit_human(report: dict, stream=None, *, force_color=False, plain=False,
               sleep=time.sleep, width: int | None = None,
               include_steps: bool = True, include_banner: bool = True) -> None:
    """Write the human report. Animate only MAX on a color TTY; else plain static."""
    stream = sys.stdout if stream is None else stream
    plain_mode = plain_fallback(stream, force_color=force_color, plain=plain)
    color = not plain_mode
    level = report.get("level") or DEFAULT_LEVEL
    panel_width = _terminal_width() if width is None else max(5, int(width))
    stream.write(render_task_report(report, level=level, color=color, width=panel_width,
                                    include_steps=include_steps, include_banner=include_banner))
    stream.flush()
