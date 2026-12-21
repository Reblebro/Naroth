"""Generate the short NAROTH.md instruction file for a repository.

The generator lives outside chat.py so chat.py stays below the repository
inventory AST node limit. It delegates scanning and config parsing back to
chat.py helpers.
"""
from __future__ import annotations


def generate_project_instruction(repo) -> str:
    """Scan a repository read-only and return a short fixed-shape NAROTH.md."""
    from . import chat as _chat

    Path = _chat.Path
    shlex = _chat.shlex
    load_config = _chat.load_config
    CliError = _chat.CliError
    _scan_init_files = _chat._scan_init_files
    _clean_init_line = _chat._clean_init_line
    _init_readme_description = _chat._init_readme_description
    _init_manifest_name = _chat._init_manifest_name
    _SOURCE_LANGUAGES = _chat._SOURCE_LANGUAGES
    _ENTRY_POINT_NAMES = _chat._ENTRY_POINT_NAMES
    _INIT_COMMON_FILES = _chat._INIT_COMMON_FILES
    _INIT_LAYOUT_DIRS = _chat._INIT_LAYOUT_DIRS
    MAX_INIT_LINES = _chat.MAX_INIT_LINES

    repo_path = Path(repo)
    try:
        resolved = repo_path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        resolved = repo_path
    files, dirs, _truncated = _scan_init_files(resolved)
    root_files = [rel for rel in files if "/" not in rel]
    root_lookup = {name.casefold(): name for name in root_files}

    readme_desc, readme_name = _init_readme_description(resolved, root_files)
    manifest_name, manifest_file = _init_manifest_name(resolved, root_files)
    language_counts: dict[str, int] = {}
    for rel in files:
        suffix = Path(rel).suffix.lower()
        language = _SOURCE_LANGUAGES.get(suffix)
        if language:
            language_counts[language] = language_counts.get(language, 0) + 1
    languages = sorted(language_counts.items(), key=lambda item: (-item[1], item[0]))
    source_total = sum(language_counts.values())

    if readme_desc:
        description = readme_desc + (f" (from {readme_name})" if readme_name else "")
    elif manifest_name:
        lang_text = (f" — {languages[0][0]} project ({source_total} source files)"
                     if languages else "")
        description = manifest_name + lang_text + f" (from {manifest_file})"
    elif languages:
        description = (
            "Not detected: could not detect a README or manifest description; "
            f"inferred a {languages[0][0]} project from {source_total} source files."
        )
    else:
        description = (
            "Not detected: could not detect a README, manifest, or source language "
            "for this project."
        )
    description = _clean_init_line(description, 200)

    entry_points = []
    for rel in files:
        if rel.rsplit("/", 1)[-1] in _ENTRY_POINT_NAMES:
            entry_points.append(rel)
    entry_points = sorted(entry_points, key=lambda item: (item.count("/"), item))[:5]

    test_command = None
    try:
        config_data = load_config(resolved, allow_implicit=False)
    except (CliError, ValueError, RuntimeError, OSError, TypeError):
        config_data = None
    if isinstance(config_data, dict):
        argv = config_data.get("test")
        if isinstance(argv, list) and argv:
            try:
                test_command = " ".join(shlex.quote(str(token)) for token in argv)
            except (TypeError, ValueError):
                test_command = None
    if test_command:
        test_command = _clean_init_line(test_command, 240)

    test_files = [rel for rel in files
                  if (rel.rsplit("/", 1)[-1].startswith("test_")
                      or rel.rsplit("/", 1)[-1].endswith("_test.py")
                      or ".test." in rel.rsplit("/", 1)[-1])]
    has_tests_dir = any(rel == "tests" or rel.startswith("tests/") for rel in dirs)
    conventions = []
    if languages:
        shown = ", ".join(f"{language} ({count})" for language, count in languages[:3])
        conventions.append(f"Main languages: {shown}.")
    else:
        conventions.append("Not detected: could not detect a source language.")
    if has_tests_dir and test_files:
        conventions.append(f"Tests live under tests/ and use test file names ({len(test_files)} found).")
    elif has_tests_dir:
        conventions.append("Tests live under tests/.")
    elif test_files:
        conventions.append(f"Test files use test naming ({len(test_files)} found).")
    else:
        conventions.append("Not detected: could not detect a test file layout.")
    present = [name for name in _INIT_COMMON_FILES if name.casefold() in root_lookup]
    if present:
        conventions.append("Repo files present: " + ", ".join(present[:6]) + ".")
    layout_dirs = [name for name in _INIT_LAYOUT_DIRS
                   if name in dirs or any(rel.startswith(name + "/") for rel in dirs)]
    if layout_dirs:
        conventions.append("Top-level folders include " + ", ".join(layout_dirs[:5]) + ".")
    conventions = conventions[:5]

    lines = [
        "# Project instructions",
        "",
        "## What this project is",
        description or "Not detected: could not detect what this project is.",
        "",
        "## Entry points",
    ]
    if entry_points:
        lines.extend(f"- `{_clean_init_line(entry, 160)}`" for entry in entry_points)
    else:
        lines.append("Not detected: could not detect a common entry-point file.")
    lines.extend(["", "## How to run the tests"])
    if test_command:
        lines.append(f"- `{test_command}`")
    else:
        lines.append("Not detected: could not detect a runnable test command in .naroth.json.")
    lines.extend(["", "## Conventions"])
    lines.extend(f"- {bullet}" for bullet in conventions)
    content = "\n".join(lines).rstrip() + "\n"
    if len(content.splitlines()) > MAX_INIT_LINES - 1:
        kept = content.splitlines()[:MAX_INIT_LINES - 1]
        content = "\n".join(kept).rstrip() + "\n"
    return content
