"""Omnivareth terminal theme using only terminal escape codes and stdlib.

Palette: deep purple, crimson, and gold accents. The static layout is identical
with and without color; color wraps lines with ANSI truecolor SGR codes only.
Plain fallback is used when color is off or the terminal cannot color/animate.
Only level MAX animates, and only on a color TTY; otherwise the full static
banner is printed. JSON mode never calls this module.
"""
from __future__ import annotations

import os
import re
import sys
import time

from .levels import DEFAULT_LEVEL, get_level

THEME_NAME = "omnivareth"
DEEP_PURPLE = (58, 16, 92)
CRIMSON = (190, 24, 62)
GOLD = (236, 188, 72)
BRIGHT_GOLD = (255, 222, 128)
RESET = "\x1b[0m"
_SGR = re.compile(r"\x1b\[[0-9;]*m")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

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


def _banner_lines(level: str, color: bool, frame=None) -> list[str]:
    spec = get_level(level)
    lines: list[str] = []
    if spec.effects == "quiet" and level == "Simple":
        lines.append(_paint("OMNIVARETH", GOLD, color, bold=True))
        return lines
    if spec.effects == "quiet":
        for index, row in enumerate(_ECLIPSE_COMPACT):
            rgb = GOLD if index == 1 else CRIMSON
            lines.append(_paint(row, rgb, color, bold=(index == 1)))
        lines.append(_paint("OMNIVARETH", GOLD, color, bold=True))
        return lines
    rows = _ECLIPSE_FRAMES[frame if frame is not None else len(_ECLIPSE_FRAMES) - 1]
    for index, row in enumerate(rows):
        rgb = GOLD if index in (0, 1) else CRIMSON
        lines.append(_paint(row, rgb, color, bold=(index in (0, 1, 4))))
    lines.append(_paint("OMNIVARETH // local coding eclipse", GOLD, color, bold=True,
                        background=DEEP_PURPLE if color else None))
    if level in ("Ultra", "MAX"):
        for row in block_wordmark():
            lines.append(_paint(row, BRIGHT_GOLD, color, bold=True))
    if level == "Ultra":
        rule = "=" * 64
        lines.append(_paint(rule, GOLD, color, bold=True))
    elif level == "MAX":
        rule = "#" * 64
        lines.append(_paint(rule, GOLD, color, bold=True, background=DEEP_PURPLE if color else None))
    elif level == "Super":
        rule = "-" * 40
        lines.append(_paint(rule, CRIMSON, color, bold=True))
    return lines


def render_banner(level: str = DEFAULT_LEVEL, *, color: bool = False) -> str:
    """Render only the Omnivareth banner for a level."""
    spec = get_level(level)
    return "\n".join(_banner_lines(spec.name, color)) + "\n"


def emit_banner(stream=None, *, level: str = DEFAULT_LEVEL, force_color: bool = False,
                plain: bool = False, animate: bool = False, sleep=time.sleep) -> None:
    """Write the banner for interactive level changes; animate only MAX on a color TTY."""
    stream = sys.stdout if stream is None else stream
    spec = get_level(level)
    color = color_enabled(stream, force_color=force_color, plain=plain)
    if animate and animation_enabled(stream, level=spec.name, color=color, plain=plain):
        frames = animation_frames(spec.name, color=True)
        if frames:
            height = frames[0].rstrip("\n").count("\n") + 1
            stream.write("\x1b[?25l")
            for frame in frames:
                stream.write(frame.replace("\n", "\r\n"))
                stream.flush()
                sleep(0.07)
                stream.write(f"\x1b[{height}A\r")
            stream.write("\x1b[?25h")
    stream.write(render_banner(spec.name, color=color))
    stream.flush()


def animation_frames(level: str, *, color=True) -> list[str]:
    """Return MAX banner animation frames. Other levels never animate."""
    spec = get_level(level)
    if not spec.animation:
        return []
    frames = []
    for frame in range(len(_ECLIPSE_FRAMES)):
        banner = "\n".join(_banner_lines("MAX", color, frame=frame)) + "\n"
        frames.append(banner)
    return frames


def _diff_line(line: str, level: str, color: bool) -> str:
    line = sanitize_text(line)
    spec = get_level(level)
    if not color:
        return line
    if spec.effects in ("quiet",):
        return line
    if spec.effects == "accent":
        if line.startswith("diff --git") or line.startswith("---") or line.startswith("+++") or line.startswith("@@"):
            return _paint(line, GOLD, color, bold=True)
        return line
    if line.startswith("+") and not line.startswith("+++"):
        return _paint(line, GOLD, color, bold=True)
    if line.startswith("-") and not line.startswith("---"):
        return _paint(line, CRIMSON, color, bold=True)
    if line.startswith("diff --git") or line.startswith("---") or line.startswith("+++") or line.startswith("@@"):
        return _paint(line, GOLD, color, bold=True, background=DEEP_PURPLE)
    return line


def render_human(report: dict, *, level=None, color=False) -> str:
    """Render the readable Omnivareth report. Colored output strips to plain."""
    chosen = level or report.get("level") or DEFAULT_LEVEL
    spec = get_level(chosen)
    label_rgb = GOLD if spec.effects != "quiet" else BRIGHT_GOLD
    value_rgb = BRIGHT_GOLD

    def row(label: str, value: str) -> str:
        return _paint(
            sanitize_text(label + ": " + str(value)),
            label_rgb, color, bold=(spec.effects in ("strong", "full")),
        )

    lines = _banner_lines(chosen, color)
    lines.append("")

    tests = report.get("tests") or {}
    baseline = tests.get("baseline") or {}
    after = tests.get("after") or {}
    planner = report.get("planner") or {}
    full_access = report.get("full_access") or {}
    apply_info = report.get("apply") or {}
    artifacts = report.get("artifacts") or {}

    if spec.effects in ("strong", "full"):
        bar = " " + f"OMNIVARETH  //  LEVEL {spec.name}  //  EFFECTS {spec.effects.upper()} " + " "
        lines.append(_paint(bar, GOLD, color, bold=True, background=DEEP_PURPLE if color else None))
    lines.append(row("level", spec.name))
    lines.append(row("effects", spec.effects))
    lines.append(row("status", report.get("status")))
    lines.append(row("goal", report.get("goal")))
    lines.append(row("repo", report.get("repo")))
    lines.append(row("run dir", report.get("run_dir")))
    lines.append(row("work copy", report.get("work_copy")))
    lines.append(row("work branch", report.get("work_branch")))
    planner_kind = str(planner.get("kind"))
    if planner_kind == "native-naroth-planner":
        planner_text = planner_kind + " (deterministic, no external service)"
    else:
        planner_text = planner_kind + " (explicit edit plan)"
    lines.append(row("planner", planner_text))
    access_text = "enabled (opt-in)" if full_access.get("enabled") else "off (default limited)"
    if full_access.get("enabled"):
        access_text += "; run tests as root: " + ("yes" if full_access.get("run_as_root") else "no")
    lines.append(row("full access", access_text))
    if report.get("error"):
        lines.append(row("error", report.get("error")))
    outside = full_access.get("outside_edits") or []
    if outside:
        lines.append(row("outside edits", ", ".join(str(item.get("path")) for item in outside if isinstance(item, dict))))
    changed = report.get("changed_files") or []
    lines.append(row("changed files", ", ".join(changed) if changed else "(none)"))
    diff = report.get("diff") or ""
    if diff:
        lines.append(row("diff", ""))
        for diff_line in diff.rstrip("\n").splitlines():
            lines.append(_diff_line(diff_line, chosen, color))
    else:
        lines.append(row("diff", "(empty)"))
    if outside:
        lines.append(row("outside diff", ""))
        for item in outside:
            if isinstance(item, dict) and item.get("diff"):
                for diff_line in str(item["diff"]).rstrip("\n").splitlines():
                    lines.append(_diff_line(diff_line, chosen, color))
    lines.append(row(
        "tests",
        "runner={} sandbox={} baseline={} after={}".format(
            tests.get("runner", "not_selected"), tests.get("sandbox", "none"),
            baseline.get("status", "not_run"), after.get("status", "not_run"),
        ),
    ))
    if tests.get("reason"):
        lines.append(row("tests note", tests["reason"]))
    if tests.get("warning"):
        lines.append(row("warning", tests["warning"]))
    lines.append(row("patch", artifacts.get("changes_patch")))
    if full_access.get("enabled") or artifacts.get("outside_patch"):
        lines.append(row("outside patch", artifacts.get("outside_patch")))
    lines.append(row("report", artifacts.get("report")))
    if apply_info.get("requested"):
        lines.append(row("apply", apply_info.get("status") + (": " + str(apply_info["reason"]) if apply_info.get("reason") else "")))
    result_text = sanitize_text(str(report.get("status", "error")).upper())
    if color:
        result_rgb = GOLD if report.get("status") == "passed" else CRIMSON
        result_line = _paint("result: " + result_text, result_rgb, color, bold=True)
        if spec.effects in ("strong", "full"):
            result_line = _paint("result: " + result_text, result_rgb, color, bold=True, background=DEEP_PURPLE)
    else:
        result_line = "result: " + result_text
    lines.append(result_line)
    return "\n".join(lines) + "\n"


def emit_human(report: dict, stream=None, *, force_color=False, plain=False, sleep=time.sleep) -> None:
    """Write the human report. Animate only MAX on a color TTY; else static."""
    stream = sys.stdout if stream is None else stream
    color = color_enabled(stream, force_color=force_color, plain=plain)
    level = report.get("level") or DEFAULT_LEVEL
    animate = animation_enabled(stream, level=level, color=color, plain=plain)
    if animate:
        frames = animation_frames(level, color=True)
        if frames:
            height = frames[0].rstrip("\n").count("\n") + 1
            stream.write("\x1b[?25l")
            for frame in frames:
                stream.write(frame.replace("\n", "\r\n"))
                stream.flush()
                sleep(0.07)
                stream.write(f"\x1b[{height}A\r")
            stream.write("\x1b[?25h")
    stream.write(render_human(report, level=level, color=color))
    stream.flush()
