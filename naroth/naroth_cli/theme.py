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
        columns = shutil.get_terminal_size(fallback=(80, 24)).columns
    except (OSError, ValueError):
        columns = 80
    try:
        columns = int(columns)
    except (TypeError, ValueError):
        columns = 80
    return max(5, columns)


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
        wrapped_content.extend(_wrap_ansi_line(line, inner))
    out = [top]
    for line in wrapped_content:
        padded = _pad_visible(line, inner)
        if color:
            left = _paint(BOX_V, border_rgb, True, bold=True)
            right = _paint(BOX_V, border_rgb, True, bold=True)
            out.append(left + " " + padded + " " + right)
        else:
            out.append(BOX_V + " " + padded + " " + BOX_V)
    out.append(bottom)
    return out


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
        return "\n".join(
            left + " " + _pad_visible(line, inner) + " " + right for line in wrapped
        )
    wrapped = _wrap_plain_text(plain_inner, inner)
    return "\n".join(
        BOX_V + " " + _pad_visible(line, inner) + " " + BOX_V for line in wrapped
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
        self.enabled = False

    def _frame_text(self, index: int) -> str:
        text = render_spinner_frame(self.level, index, self.label, color=self.color)
        return "\r" + text + "\x1b[K"

    def _run(self) -> None:
        index = 1
        while not self._stop.wait(self.interval):
            try:
                self.stream.write(self._frame_text(index))
                self.stream.flush()
            except (OSError, ValueError):
                return
            index += 1

    def __enter__(self):
        self.enabled = True
        try:
            self.stream.write("\x1b[?25l" + self._frame_text(0))
            self.stream.flush()
        except (OSError, ValueError):
            self.enabled = False
            return self
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        if not self.enabled:
            return False
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        try:
            self.stream.write("\r\x1b[2K\x1b[?25h")
            self.stream.flush()
        except (OSError, ValueError):
            pass
        return False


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


def _banner_content_lines(level: str, color: bool, frame=None) -> list[str]:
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
    content = _banner_content_lines(spec.name, color, frame=frame)
    return render_panel(f"OMNIVARETH // LEVEL {spec.name}", content, color=color,
                        level=spec.name, width=width)


def render_banner(level: str = DEFAULT_LEVEL, *, color: bool = False,
                  width: int | None = None) -> str:
    """Render only the Omnivareth banner for a level."""
    spec = get_level(level)
    return "\n".join(_banner_lines(spec.name, color, width=width)) + "\n"


def emit_banner(stream=None, *, level: str = DEFAULT_LEVEL, force_color: bool = False,
                plain: bool = False, animate: bool = False, sleep=time.sleep,
                width: int | None = None) -> None:
    """Write the banner for interactive level changes; animate only MAX on a color TTY."""
    stream = sys.stdout if stream is None else stream
    spec = get_level(level)
    plain_mode = plain_fallback(stream, force_color=force_color, plain=plain)
    color = not plain_mode
    panel_width = _terminal_width() if width is None else max(5, int(width))
    if animate and animation_enabled(stream, level=spec.name, color=color, plain=plain_mode):
        frames = animation_frames(spec.name, color=True, width=panel_width)
        if frames:
            height = frames[0].rstrip("\n").count("\n") + 1
            stream.write("\x1b[?25l")
            for frame in frames:
                stream.write(frame.replace("\n", "\r\n"))
                stream.flush()
                sleep(0.07)
                stream.write(f"\x1b[{height}A\r")
            stream.write("\x1b[?25h")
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
        edit_count = planner.get("edit_count")
        if isinstance(edit_count, int) and not isinstance(edit_count, bool):
            plan_bits.append(f"{edit_count} edit" + ("" if edit_count == 1 else "s"))
        planner_status = _clean_step_value(planner.get("status"))
        if planner_status == "unsupported":
            plan_bits.append("could not plan")
        plan = _clip_visible(", ".join(plan_bits))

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
        result = _clip_visible(result + " - " + _clean_step_value(error), 88)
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
        "task_rejected": "refused",
        "no_patch": "no files changed",
        "tests_failed": "tests failed",
        "tests_not_run": "tests not run",
        "not_run": "not run",
    }
    return mapping.get(text, _display_status(text).replace("_", " "))


def render_step_lines(report: dict, *, level: str | None = None,
                      color: bool = False) -> list[str]:
    """Render scan, plan, edit, test, and result lines for a report."""
    data = report if isinstance(report, dict) else {}
    passed = _clean_step_value(data.get("status") or "").lower() in (
        "passed_verified", "passed_unverified"
    )
    return [
        render_step_line(label, value, color=color, level=level, success=passed)
        for label, value in step_rows(data)
    ]


def _render_prompt_base(level: str = DEFAULT_LEVEL, repo=None, *, color: bool = False) -> str:
    """Render a prompt line that shows the target repo, level, and Omnivareth name."""
    spec = get_level(level)
    repo_text = sanitize_text(repo if repo not in (None, "") else "(none)")
    prompt = f"repo {repo_text} {BOX_V} OMNIVARETH [{spec.name}] > "
    if color:
        return _paint(prompt, GOLD, True, bold=True)
    return prompt


def render_prompt(level: str = DEFAULT_LEVEL, repo=None, *, color: bool = False) -> str:
    """Render a level-specific prompt line with target repo, level, and Omnivareth name."""
    spec = get_level(level)
    prompt = f"{prompt_marker(spec.name)} {_render_prompt_base(spec.name, repo, color=False)}"
    if color:
        background = DEEP_PURPLE if spec.effects == "full" else None
        return _paint(prompt, _accent(spec.name), True,
                      bold=spec.effects in ("strong", "full"), background=background)
    return prompt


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
            "RUN STEPS", render_step_lines(report, level=chosen, color=color),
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
    animate = include_banner and animation_enabled(stream, level=level, color=color, plain=plain_mode)
    if animate:
        frames = animation_frames(level, color=True, width=panel_width)
        if frames:
            height = frames[0].rstrip("\n").count("\n") + 1
            stream.write("\x1b[?25l")
            for frame in frames:
                stream.write(frame.replace("\n", "\r\n"))
                stream.flush()
                sleep(0.07)
                stream.write(f"\x1b[{height}A\r")
            stream.write("\x1b[?25h")
    stream.write(render_task_report(report, level=level, color=color, width=panel_width,
                                    include_steps=include_steps, include_banner=include_banner))
    stream.flush()
