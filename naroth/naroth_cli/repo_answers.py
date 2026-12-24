"""Read-only repository answers from real inspected files and counts.

This module uses only the Python standard library and Naroth code. It never
edits the repository and never calls an external model service.
"""
from __future__ import annotations

import ast
import difflib
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import stat

SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    "site-packages", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".next",
})
_VCS_DIRS = frozenset({".git", ".hg", ".svn"})
_MAX_HIDDEN_SKIPPED = 100000
MAX_FILES = 600
MAX_READ_BYTES = 256 * 1024
MAX_TOTAL_READ = 4 * 1024 * 1024
MAX_LIST = 20
_TEST_FILE_RE = re.compile(r"(^test_.*\.py$|.*_test\.py$|^tests?/.*\.(?:py|js|ts)$)", re.I)
_FILE_MENTION_RE = re.compile(
    r"(?<![A-Za-z0-9_./\\-])"
    r"((?:\.{1,2}/)*\.?[A-Za-z0-9_][A-Za-z0-9_./\\-]*\."
    r"(?:py|pyw|pyi|md|markdown|txt|text|json|jsonl|toml|ya?ml|js|jsx|mjs|cjs|"
    r"ts|tsx|css|html?|sh|bash|zsh|rs|go|c|h|cc|cpp|cxx|hpp|java|kt|kts|rb|php|"
    r"ini|cfg|conf|rst|xml|sql|lock|bat|ps1|env|patch|diff|csv|tsv|tex))\b",
    re.I,
)
_KNOWN_FILE_EXTENSIONS = frozenset(
    "py pyw pyi md markdown txt text json jsonl toml yaml yml js jsx mjs cjs "
    "ts tsx css html htm sh bash zsh rs go c h cc cpp cxx hpp java kt kts rb "
    "php ini cfg conf rst xml sql lock bat ps1 env patch diff csv tsv tex".split()
)
_CODE_CALL_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\s*\(\)")
_REPO_WORDS = re.compile(
    r"\b(?:repo|repository|project|codebase|code base|folder|directory|directories|"
    r"files?|modules?|functions?|classes?|methods?|tests?|test command|test suite|"
    r"readme|config|configuration|package|packages|imports?|tree|structure|"
    r"source files?|lines of code|defined|definition|implemented)\b",
    re.I,
)
_QUESTION_START = re.compile(
    r"^(?:what|which|where|who|how|when|why|is|are|does|do|did|can|could|"
    r"list|show|find|tell|explain|describe|name|count|give)\b",
    re.I,
)
_TASK_START = re.compile(
    r"^(?:add|fix|make|change|update|remove|rename|refactor|implement|create|"
    r"write|edit|patch|return|set|delete)\b",
    re.I,
)
_TASK_ACTION_RE = re.compile(
    r"\b(?:add|fix|make|change|update|remove|rename|refactor|implement|create|"
    r"write|edit|patch|delete|repair|correct)\b",
    re.I,
)
_STOP_SYMBOLS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for",
    "from", "how", "in", "into", "is", "it", "its", "me", "my", "of", "on",
    "or", "please", "repo", "repository", "project", "file", "files", "show",
    "list", "tell", "find", "where", "which", "what", "who", "when", "why",
    "the", "this", "that", "to", "use", "with", "defined", "define", "function",
    "functions", "class", "classes", "method", "methods", "module", "modules",
    "test", "tests", "code", "line", "lines", "many", "much", "explain",
    "describe", "name", "count", "give", "readme", "config", "tree",
    "structure", "source", "sources", "working", "run", "runs", "can", "could",
    "hi", "hello", "hey", "naroth",
})
_VOICE_PREFIX = {
    "Simple": "Repo check: ",
    "Smart": "I checked the repo: ",
    "Super": "Dug through the repo: ",
    "Ultra": "Repository inspection: ",
    "MAX": "MAX INSPECTED THE REPO: ",
}
_README_NAMES = ("README.md", "README.txt", "README.rst", "README")
_LANGUAGES = {
    "python": ("Python", (".py",)), "py": ("Python", (".py",)),
    "rust": ("Rust", (".rs",)), "rs": ("Rust", (".rs",)),
    "javascript": ("JavaScript", (".js", ".jsx", ".mjs", ".cjs")),
    "js": ("JavaScript", (".js", ".jsx", ".mjs", ".cjs")),
    "typescript": ("TypeScript", (".ts", ".tsx")),
    "ts": ("TypeScript", (".ts", ".tsx")),
    "go": ("Go", (".go",)), "golang": ("Go", (".go",)),
    "c": ("C", (".c", ".h")),
    "c++": ("C++", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")),
    "cpp": ("C++", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")),
    "cxx": ("C++", (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx")),
    "java": ("Java", (".java",)),
    "ruby": ("Ruby", (".rb",)), "rb": ("Ruby", (".rb",)),
    "php": ("PHP", (".php",)),
    "shell": ("Shell", (".sh", ".bash")), "bash": ("Shell", (".sh", ".bash")),
    "sh": ("Shell", (".sh", ".bash")),
    "markdown": ("Markdown", (".md", ".markdown")), "md": ("Markdown", (".md", ".markdown")),
    "json": ("JSON", (".json",)),
    "html": ("HTML", (".html", ".htm")),
    "css": ("CSS", (".css",)),
    "yaml": ("YAML", (".yaml", ".yml")), "yml": ("YAML", (".yaml", ".yml")),
    "toml": ("TOML", (".toml",)), "xml": ("XML", (".xml",)),
    "rst": ("RST", (".rst",)), "restructuredtext": ("RST", (".rst",)),
    "sql": ("SQL", (".sql",)), "kotlin": ("Kotlin", (".kt", ".kts")),
    "swift": ("Swift", (".swift",)), "scala": ("Scala", (".scala",)),
    "haskell": ("Haskell", (".hs",)), "lua": ("Lua", (".lua",)),
    "perl": ("Perl", (".pl", ".pm")), "r": ("R", (".r",)),
    "dart": ("Dart", (".dart",)), "elixir": ("Elixir", (".ex", ".exs")),
    "erlang": ("Erlang", (".erl",)), "clojure": ("Clojure", (".clj", ".cljs")),
    "vue": ("Vue", (".vue",)), "svelte": ("Svelte", (".svelte",)),
    "text": ("Text", (".txt",)),
}
_LANGUAGE_QUESTION = re.compile(
    r"\b(?:how many|count|number of)\s+(?:the\s+)?\.?([a-z][a-z0-9+#]*)\s+files?\b"
)


_RETURN_QUESTION_RE = re.compile(
    r"\bwhat\s+does\s+(?:the\s+)?(?:(?:function|method)\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)"
    r"\s+(?:in\s+[A-Za-z0-9_./-]+\s+)?return\b",
    re.I,
)
_EMPTY_FILE_QUESTION = re.compile(
    r"\bempty\b.*\bfiles?\b|\bfiles?\b.*\bempty\b",
    re.I,
)
_SYMBOL_QUESTION = re.compile(
    r"\b(?:where|defined|definition|find|what does|what is|explain|describe|which file)\b",
    re.I,
)
_CALL_SITE_NAME = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
_CALL_SITE_TARGET_STOP = frozenset({
    "a", "an", "the", "it", "its", "itself", "they", "them", "their",
    "that", "this", "these", "those", "one", "ones", "something", "anything",
    "everything", "nothing", "someone", "anyone", "me", "us", "you", "him",
    "her", "function", "functions", "method", "methods", "class", "classes",
    "file", "files", "module", "modules", "code", "thing", "things", "caller",
    "callers", "call", "calls", "called", "named", "being", "get", "gets",
    "here", "there", "repo", "repository", "project",
})
_CALL_SITE_PATTERNS = (
    re.compile(
        r"\b(?:who|what)\s+(?:is\s+|are\s+)?(?:calling|calls?)\s+"
        r"(?:the\s+)?(?:(?:function|method|class)\s+)?(?P<name>"
        + _CALL_SITE_NAME + r")",
        re.I,
    ),
    re.compile(
        r"\b(?:which|what)\s+(?:files?|functions?|methods?|classes?|modules?|lines?|"
        r"places?|callers?|code)\s+(?:is\s+|are\s+)?(?:calling|calls?)\s+"
        r"(?:the\s+)?(?:(?:function|method|class)\s+)?(?P<name>"
        + _CALL_SITE_NAME + r")",
        re.I,
    ),
    re.compile(
        r"\bcalls?\s+to\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
        r"(?P<name>" + _CALL_SITE_NAME + r")",
        re.I,
    ),
    re.compile(
        r"\b(?:find|list|show|give|name|tell)\s+(?:me\s+)?(?:all\s+|the\s+)?"
        r"(?:callers?|call\s+sites?)\s+(?:of|for|to)\s+"
        r"(?:the\s+)?(?:(?:function|method|class)\s+)?(?P<name>"
        + _CALL_SITE_NAME + r")",
        re.I,
    ),
    re.compile(
        r"\b(?:callers?|call\s+sites?)\s+(?:of|for|to)\s+"
        r"(?:the\s+)?(?:(?:function|method|class)\s+)?(?P<name>"
        + _CALL_SITE_NAME + r")",
        re.I,
    ),
    re.compile(
        r"\bwhere\s+(?:is|are)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
        r"(?P<name>" + _CALL_SITE_NAME + r")(?:\s+(?:function|method))?\s+"
        r"(?:being\s+)?(?:get\s+)?called\b",
        re.I,
    ),
    re.compile(
        r"\bwhere\s+(?:does|do)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
        r"(?P<name>" + _CALL_SITE_NAME + r")\s+(?:being\s+)?(?:get\s+)?called\b",
        re.I,
    ),
)
_FUNCTION_SYMBOL_KINDS = frozenset({"function", "method"})
_CALL_SITE_PRONOUN = (
    r"(?:the\s+same\s+(?:function|method|one)|this\s+(?:function|method|one)|"
    r"that\s+(?:function|method|one)|it|that|this|the\s+same)"
)
_CALL_SITE_PRONOUN_PATTERNS = (
    re.compile(
        r"\bwhere\s+(?:is|are)\s+(?P<pron>" + _CALL_SITE_PRONOUN + r")"
        r"(?:\s+(?:function|method))?\s+(?:being\s+|get\s+)?called\b",
        re.I,
    ),
    re.compile(
        r"\bwhere\s+(?P<pron>" + _CALL_SITE_PRONOUN + r")\s+"
        r"(?:is|are|was|were|gets?)\s+(?:being\s+)?called\b",
        re.I,
    ),
    re.compile(
        r"\bwhere\s+(?:does|do)\s+(?P<pron>" + _CALL_SITE_PRONOUN + r")"
        r"(?:\s+(?:function|method))?\s+(?:being\s+|get\s+)?called\b",
        re.I,
    ),
    re.compile(
        r"\b(?:who|what)\s+(?:is\s+|are\s+)?(?:calling|calls?)\s+"
        r"(?P<pron>" + _CALL_SITE_PRONOUN + r")(?=\s|$|[?!.,])",
        re.I,
    ),
    re.compile(
        r"\b(?:which|what)\s+(?:files?|functions?|methods?|classes?|modules?|"
        r"lines?|places?|callers?|code)\s+(?:is\s+|are\s+)?(?:calling|calls?)\s+"
        r"(?P<pron>" + _CALL_SITE_PRONOUN + r")(?=\s|$|[?!.,])",
        re.I,
    ),
    re.compile(
        r"\bcalls?\s+to\s+(?P<pron>" + _CALL_SITE_PRONOUN + r")(?=\s|$|[?!.,])",
        re.I,
    ),
    re.compile(
        r"\b(?:find|list|show|give|name|tell)\s+(?:me\s+)?(?:all\s+|the\s+)?"
        r"(?:callers?|call\s+sites?)\s+(?:of|for|to)\s+"
        r"(?P<pron>" + _CALL_SITE_PRONOUN + r")(?=\s|$|[?!.,])",
        re.I,
    ),
    re.compile(
        r"\b(?:callers?|call\s+sites?)\s+(?:of|for|to)\s+"
        r"(?P<pron>" + _CALL_SITE_PRONOUN + r")(?=\s|$|[?!.,])",
        re.I,
    ),
    re.compile(r"\b(?:its|their)\s+(?:callers?|call\s+sites?)\b", re.I),
)

_TYPO_REPLACEMENTS = {
    "hwo": "how", "hw": "how", "howw": "how", "meny": "many",
    "manyy": "many",
    "waht": "what", "whta": "what", "whatt": "what", "wha": "what",
    "wich": "which", "whcih": "which", "whihc": "which", "whic": "which",
    "wher": "where", "whre": "where", "whn": "when", "wen": "when",
    "whyy": "why", "wy": "why",
    "functons": "functions", "fucntions": "functions", "funcitons": "functions",
    "funtions": "functions", "fumctions": "functions", "functios": "functions",
    "funcions": "functions", "functioms": "functions", "functionss": "functions",
    "fucntions": "functions", "functon": "function", "funtion": "function",
    "funciton": "function", "fucntion": "function", "funtcion": "function",
    "fuction": "function", "funcion": "function",
    "arguements": "arguments", "argumets": "arguments", "argments": "arguments",
    "agruments": "arguments", "arguemnts": "arguments", "argumnets": "arguments",
    "arguemts": "arguments", "arguement": "argument", "argumet": "argument",
    "arguemnt": "argument",
    "paramters": "parameters", "parmeters": "parameters", "parametes": "parameters",
    "parametres": "parameters", "parametrs": "parameters", "paramter": "parameter",
    "retrun": "return", "retruns": "returns", "reutrn": "return",
    "returne": "return", "retunr": "return", "retrn": "return",
    "retun": "return", "retur": "return", "defiened": "defined",
    "defind": "defined", "defiend": "defined", "defination": "definition",
    "defned": "defined", "definied": "defined", "clases": "classes",
    "clasess": "classes", "classs": "classes", "methdos": "methods",
    "metods": "methods", "mothods": "methods", "methdos": "methods",
    "mthods": "methods", "liens": "lines", "lnies": "lines",
    "linese": "lines", "lins": "lines", "flie": "file", "fiels": "files",
    "fliles": "files", "fils": "files", "direcotry": "directory",
    "directoy": "directory", "directry": "directory", "vlaue": "value",
    "valu": "value",
}

_PRONOUN_SUBJECTS = frozenset({
    "it", "its", "itself", "they", "them", "their", "that", "this", "one",
    "function", "method", "class", "file", "same",
})
_ARGUMENT_WORDS_RE = re.compile(r"\b(?:arguments?|parameters?|params?|args?|signature)\b", re.I)
_ARGUMENT_ACTION_RE = re.compile(
    r"\b(?:take|takes|taking|accept|accepts|expect|expects|need|needs|require|requires|"
    r"have|has|signature)\b", re.I,
)
_PRONOUN_REFERENCE_RE = re.compile(
    r"\b(?:it|its|itself|they|them|their)\b|"
    r"\b(?:that|this)\s+(?:file|function|method|class|symbol|one|module)\b|"
    r"\bthe\s+(?:same\s+)?(?:file|function|method|class|symbol|one|module)\b",
    re.I,
)
_CHOICE_WORD_RE = re.compile(
    r"^(?:the\s+)?(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|"
    r"tenth|last|final|former|latter)(?:\s+(?:one|option|choice|symbol|match|method|function))?$",
    re.I,
)
_ORDINAL_INDEX = {
    "first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2,
    "fourth": 3, "4th": 3, "fifth": 4, "5th": 4, "sixth": 5, "6th": 5,
    "seventh": 6, "7th": 6, "eighth": 7, "8th": 7, "ninth": 8, "9th": 8,
    "tenth": 9, "10th": 9, "last": -1, "final": -1, "former": 0, "latter": 1,
}
_INVALID_CHOICE = object()
_SCOPE_START_RE = re.compile(
    r"^(?:and|also|same|now|what\s+about|how\s+about|what\s+of|for|in|inside|"
    r"under|within|about|of)\b",
    re.I,
)
_FOLLOW_STRIP_RE = (
    r"^and\b[\s,]*", r"^also\b[\s,]*", r"^same\b[\s,]*", r"^now\b[\s,]*",
    r"^what\s+about\b[\s,]*", r"^how\s+about\b[\s,]*", r"^what\s+of\b[\s,]*",
    r"^for\b[\s,]*", r"^in\b[\s,]*", r"^inside\b[\s,]*", r"^under\b[\s,]*",
    r"^within\b[\s,]*", r"^about\b[\s,]*", r"^of\b[\s,]*",
    r"^question\b[\s,]*", r"^thing\b[\s,]*", r"^count\b[\s,]*",
    r"^the\b[\s,]*",
)


def normalize_question_text(text: str) -> str:
    """Fix small common question typos without touching code-shaped names."""
    raw = str(text or "")
    if not raw:
        return ""
    def fix(match):
        word = match.group(0)
        fixed = _TYPO_REPLACEMENTS.get(word.casefold())
        if fixed is None:
            return word
        if word.isupper():
            return fixed.upper()
        if word[:1].isupper():
            return fixed.capitalize()
        return fixed
    return re.sub(r"[A-Za-z]+", fix, raw)


def _is_argument_question(value: str) -> bool:
    if _ARGUMENT_WORDS_RE.search(value):
        return bool(re.search(
            r"\b(?:what|which|show|list|tell|give|name|how many|take|takes|accept|"
            r"accepts|expect|expects|need|needs|require|requires|signature)\b",
            value,
        ))
    if re.search(r"\bwhat\s+(?:does|do)\s+.+\s+(?:take|accept|expect|need|require)\b", value):
        return not re.search(r"\b(?:take|accept|expect|need|require)s?\s+to\b", value)
    return False


def _argument_subject_name(raw_text: str, value: str) -> str | None:
    patterns = (
        r"\bwhat\s+does\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)\s+"
        r"(?:take|takes|accept|accepts|expect|expects|need|needs|require|requires)\b",
        r"\bwhat\s+does\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)\s+"
        r"have\b.*\b(?:arguments?|parameters?|signature)\b",
        r"\bwhat\s+(?:are|is)\s+(?:the\s+)?(?:arguments?|parameters?|signature)\s+"
        r"(?:of|for)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)",
        r"\bwhat\s+(?:are|is)\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)"
        r"(?:'s|\u2019s)?\s+(?:arguments?|parameters?|signature)\b",
        r"\bwhat\s+(?:arguments?|parameters?|signature)\s+(?:does|do)\s+(?:the\s+)?"
        r"(?:(?:function|method)\s+)?(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)\s+"
        r"(?:take|accept|have|expect|need|require)\b",
        r"\b(?:show|list|tell|give|name)\s+(?:me\s+)?(?:the\s+)?(?:arguments?|parameters?|"
        r"signature)\s+(?:of|for)\s+(?:the\s+)?(?:(?:function|method)\s+)?"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)",
        r"\bwhat\s+is\s+the\s+signature\s+of\s+(?:the\s+)?(?:(?:function|method)\s+)?"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)",
    )
    for pattern in patterns:
        match = re.search(pattern, raw_text, re.I)
        if match is None:
            continue
        name = match.group("name")
        key = name.casefold()
        if key in _PRONOUN_SUBJECTS or key in {
            "take", "takes", "accept", "accepts", "expect", "expects", "need",
            "needs", "require", "requires", "have", "has", "return", "returns",
            "do", "does", "is", "are",
        }:
            return None
        return name
    return None


def _is_return_question(value: str) -> bool:
    return bool(re.search(r"\bwhat\s+does\s+.+\s+return\b", value))


def _is_defined_question(value: str) -> bool:
    return bool(re.search(
        r"\bwhere\s+(?:is|are)\s+.+\s+defined\b|\bdefinition\s+of\b|\bwhere\s+is\s+.+\s+located\b",
        value,
    ))


def _looks_like_choice_phrase(text: str) -> bool:
    value = normalize_question_text(text).casefold().strip().rstrip(" ?!.,")
    value = re.sub(
        r"^(?:what\s+about\s+|how\s+about\s+|i\s+mean\s+|i\s+meant\s+|"
        r"pick\s+|choose\s+|select\s+|take\s+)+",
        "", value,
    ).strip()
    if _CHOICE_WORD_RE.fullmatch(value):
        return True
    return bool(re.fullmatch(
        r"(?:the\s+)?(?:number\s+|option\s+|choice\s+|#)?\d+"
        r"(?:\s*(?:st|nd|rd|th))?(?:\s+(?:one|option|choice|symbol|match|method|function))?",
        value,
    ))


def _looks_like_contextual_question(text: str) -> bool:
    value = " ".join(normalize_question_text(text).casefold().split())
    if not value:
        return False
    if _is_argument_question(value) or _is_return_question(value) or _is_defined_question(value):
        return True
    if re.search(r"\b(?:how many|count|number of)\b.*\blines?\b|\blines of code\b|\bline count\b", value) and re.search(
            r"\b(?:it|its|that|this|they|them|the\s+file|the\s+function)\b", value):
        return True
    if re.search(r"\b(?:how many|count|number of)\b.*\b(?:functions?|classes?|methods?|tests?|files?)\b", value) and re.search(
            r"\b(?:it|its|that|this|they|them|the\s+file|the\s+function|the\s+directory|the\s+folder)\b", value):
        return True
    if re.search(r"\bwhat\s+(?:does|do)\s+(?:it|that|this|they|the\s+function|the\s+method|the\s+file)\s+do\b", value):
        return True
    if re.search(r"\bwhat\s+(?:is|'s)\s+in\s+(?:it|that|this|them|the\s+file|the\s+directory|the\s+folder)\b", value):
        return True
    if re.search(r"\bwhat\s+does\s+(?:it|that|this|they)\s+contain\b", value):
        return True
    if re.search(r"\bwhat\s+is\s+(?:it|that|this)\b", value):
        return True
    return False


def _count_unit(value: str) -> str | None:
    if re.search(r"\b(?:how many|count|number of)\b.*\blines?\b|\blines of code\b|\bline count\b", value):
        return "lines"
    for unit, pattern in (
        ("functions", r"\bfunctions?\b"),
        ("classes", r"\bclasses?\b"),
        ("methods", r"\bmethods?\b"),
        ("tests", r"\btests?\b"),
        ("files", r"\b(?:files?|folders?|directories)\b"),
    ):
        if (re.search(r"\b(?:how many|count|number of)\b", value)
                and re.search(pattern, value)):
            return unit
    return None


def _question_files(scan: dict, text: str) -> list[str]:
    matches = _literal_path_matches(text, scan)
    consumed = [(item[0], item[1]) for item in matches]
    rels: list[str] = []
    for _start, _end, kind, rel in matches:
        if kind == "file" and rel not in rels:
            rels.append(rel)
    for match in _FILE_MENTION_RE.finditer(text):
        start, end = match.span(1)
        if any(start < c_end and end > c_start for c_start, c_end in consumed):
            continue
        mention = _clean_path_token(match.group(1))
        rel = _match_repo_file(scan, mention)
        if rel and rel not in rels:
            rels.append(rel)
    return rels


def _question_directory(scan: dict, text: str) -> str | None:
    consumed = [(item[0], item[1]) for item in _literal_path_matches(text, scan)]
    return _find_directory_scope(text, scan, consumed)


def _mask_paths(text: str, scan: dict) -> str:
    spans = [(item[0], item[1]) for item in _literal_path_matches(text, scan)
             if item[2] == "file"]
    spans.extend(match.span(1) for match in _FILE_MENTION_RE.finditer(text))
    chars = list(text)
    for start, end in spans:
        for index in range(max(0, start), min(len(chars), end)):
            chars[index] = " "
    return "".join(chars)


def _question_symbols(scan: dict, inventory: dict[str, dict], text: str,
                      files: list[str] | None = None) -> list[dict]:
    if files is None:
        files = _question_files(scan, text)
    masked = _mask_paths(text, scan)
    return _requested_symbol_matches(inventory, masked, files)


def _strip_voice_prefix(reply: str) -> str:
    text = str(reply or "").strip()
    for prefix in _VOICE_PREFIX.values():
        if text.startswith(prefix):
            return text[len(prefix):].strip()
    return text


def _is_repo_reply(reply: str) -> bool:
    text = str(reply or "").strip()
    if not any(text.startswith(prefix) for prefix in _VOICE_PREFIX.values()):
        return False
    if re.search(r"\b(?:which one do you mean|pick one of these symbols)\?", text, re.I):
        return False
    return True


def _symbol_from_reply(reply: str, inventory: dict[str, dict]) -> dict | None:
    body = _strip_voice_prefix(reply)
    patterns = (
        r"^([A-Za-z_][A-Za-z0-9_.]*)\s+is\s+defined\s+in\s+",
        r"^([A-Za-z_][A-Za-z0-9_.]*)\s+(?:in\s+\S+\s+at\s+line\s+\d+\s+)?returns?\b",
        r"^([A-Za-z_][A-Za-z0-9_.]*)\s+(?:in\s+\S+\s+at\s+line\s+\d+\s+)?takes\b",
    )
    items = _all_symbols(inventory)
    for pattern in patterns:
        match = re.search(pattern, body, re.I)
        if match is None:
            continue
        qual = match.group(1)
        hits = [item for item in items
                if (item.get("qualname") or item["name"]).casefold() == qual.casefold()]
        if not hits and "." not in qual:
            hits = [item for item in items if item["name"].casefold() == qual.casefold()]
        if len(hits) == 1:
            return hits[0]
    return None


def _reply_intent(reply: str) -> str | None:
    lower = _strip_voice_prefix(reply).casefold()
    if re.search(r"\bis defined in\b", lower):
        return "define"
    if re.search(r"\breturns?\b", lower) or "no return statement" in lower:
        return "return"
    if re.search(r"\btakes\b", lower):
        return "arguments"
    return None


def _previous_repo_context(context, scan: dict, inventory: dict[str, dict]):
    if not isinstance(context, dict):
        return None
    turns = context.get("turns")
    if not isinstance(turns, list) or not turns:
        return None
    last = turns[-1]
    if not isinstance(last, dict):
        return None
    if str(last.get("kind") or "chat") != "chat":
        return None
    reply = str(last.get("reply") or "")
    if not _is_repo_reply(reply):
        return None
    raw_question = str(last.get("resolved_question") or last.get("text") or "")
    text = normalize_question_text(raw_question).strip()
    if not text:
        return None
    files = _question_files(scan, text)
    directory = _question_directory(scan, text) if not files else None
    symbols = _question_symbols(scan, inventory, text, files)
    if not symbols:
        from_reply = _symbol_from_reply(reply, inventory)
        if from_reply is not None:
            symbols = [from_reply]
    if not files and not symbols and not directory:
        reply_files = _question_files(scan, reply)
        if len(reply_files) == 1 and (
                _PRONOUN_REFERENCE_RE.search(text)
                or _looks_like_choice_phrase(text)
                or len(text.split()) <= 3):
            files = [reply_files[0]]
    return {"text": text, "reply": reply, "files": files,
            "dir": directory, "symbols": symbols}


def _context_has_previous_repo_turn(context) -> bool:
    if not isinstance(context, dict):
        return False
    turns = context.get("turns")
    if not isinstance(turns, list) or not turns:
        return False
    last = turns[-1]
    if not isinstance(last, dict):
        return False
    if str(last.get("kind") or "chat") != "chat":
        return False
    return _is_repo_reply(str(last.get("reply") or ""))


def _is_pronoun_call_site_question(text: str) -> bool:
    if not isinstance(text, str):
        return False
    plain = " ".join(normalize_question_text(text).replace("`", " ").split())
    if not plain:
        return False
    return any(pattern.search(plain) for pattern in _CALL_SITE_PRONOUN_PATTERNS)


def _function_symbols(items) -> list[dict]:
    return [
        item for item in (items or [])
        if isinstance(item, dict)
        and str(item.get("kind") or "") in _FUNCTION_SYMBOL_KINDS
    ]


def _same_symbol(left: dict, right: dict) -> bool:
    if left is right:
        return True
    left_qual = str(left.get("qualname") or left.get("name") or "").casefold()
    right_qual = str(right.get("qualname") or right.get("name") or "").casefold()
    try:
        left_line = int(left.get("line") or 0)
        right_line = int(right.get("line") or 0)
    except (TypeError, ValueError):
        left_line, right_line = 0, 0
    return (
        str(left.get("rel") or "") == str(right.get("rel") or "")
        and left_line == right_line
        and left_qual == right_qual
    )


def _is_ambiguity_reply(reply: str) -> bool:
    body = _strip_voice_prefix(reply)
    if re.search(r"\b(?:pick one of these symbols|which one do you mean)\b", body, re.I):
        return True
    return bool(re.search(
        r"\bmatches\s+\d+\s+(?:symbols|function definitions)\b", body, re.I,
    ))


def _symbols_from_ambiguity_reply(reply: str, inventory: dict[str, dict]) -> list[dict]:
    body = _strip_voice_prefix(reply)
    items = _all_symbols(inventory)
    found: list[dict] = []
    pattern = re.compile(
        r"(?P<qual>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s+in\s+"
        r"(?P<file>\S+)\s+at\s+line\s+(?P<line>\d+)",
        re.I,
    )
    for match in pattern.finditer(body):
        qual = match.group("qual").casefold()
        rel = match.group("file").replace("\\", "/")
        try:
            line = int(match.group("line"))
        except ValueError:
            continue
        for item in items:
            item_qual = str(item.get("qualname") or item.get("name") or "").casefold()
            try:
                item_line = int(item.get("line") or 0)
            except (TypeError, ValueError):
                item_line = 0
            if (str(item.get("rel") or "") == rel and item_line == line
                    and item_qual == qual and not any(_same_symbol(item, seen) for seen in found)):
                found.append(item)
    return found


def _turn_function_symbols(turn, scan: dict, inventory: dict[str, dict]) -> list[dict]:
    if not isinstance(turn, dict):
        return []
    one_turn_context = {"turns": [turn], "pending_choice": None}
    prev = _previous_repo_context(one_turn_context, scan, inventory)
    if prev is None:
        return []
    return _function_symbols(prev.get("symbols") or [])


def _turn_scope_matches(turn, context) -> bool:
    if not isinstance(turn, dict) or not isinstance(context, dict):
        return False
    turn_level = str(turn.get("level") or "")
    context_level = str(context.get("level") or "")
    if turn_level and context_level and turn_level != context_level:
        return False
    turn_repo = str(turn.get("repo") or "")
    context_repo = str(context.get("repo") or "")
    if turn_repo and context_repo and turn_repo != context_repo:
        return False
    return True


def _resolve_pronoun_call_site(context, scan: dict, inventory: dict[str, dict]) -> dict:
    """Resolve a pronoun call-site question to the remembered function or an ask."""
    if not isinstance(context, dict):
        return {"status": "none"}
    if context.get("topic_reset"):
        return {"status": "none"}
    turns = context.get("turns")
    if not isinstance(turns, list) or not turns:
        return {"status": "none"}
    pending = context.get("pending_choice")
    pending_funcs: list[dict] = []
    if isinstance(pending, dict):
        pending_funcs = _function_symbols(pending.get("matches") or [])
    last = turns[-1]
    if not isinstance(last, dict):
        return {"status": "none"}
    if str(last.get("kind") or "chat") != "chat":
        return {"status": "none"}
    if not _turn_scope_matches(last, context):
        return {"status": "none"}
    reply = str(last.get("reply") or "")
    if not _is_repo_reply(reply):
        if pending_funcs:
            return {
                "status": "ambiguous",
                "items": pending_funcs,
                "name": pending_funcs[0].get("name") or "function",
            }
        if _is_ambiguity_reply(reply):
            funcs = _function_symbols(_symbols_from_ambiguity_reply(reply, inventory))
            if len(funcs) > 1:
                return {
                    "status": "ambiguous",
                    "items": funcs,
                    "name": funcs[0].get("name") or "function",
                }
        return {"status": "none"}
    funcs = _turn_function_symbols(last, scan, inventory)
    if not funcs:
        return {"status": "none"}
    if len(funcs) > 1:
        return {
            "status": "ambiguous",
            "items": funcs,
            "name": funcs[0].get("name") or "function",
        }
    current = funcs[0]
    current_name = str(current.get("name") or "").casefold()
    candidates = [current]
    for older in reversed(turns[:-1]):
        if not isinstance(older, dict):
            break
        if str(older.get("kind") or "chat") != "chat":
            break
        if not _turn_scope_matches(older, context):
            continue
        older_reply = str(older.get("reply") or "")
        if not _is_repo_reply(older_reply):
            break
        older_funcs = _turn_function_symbols(older, scan, inventory)
        if not older_funcs:
            break
        if any(str(item.get("name") or "").casefold() != current_name
               for item in older_funcs):
            break
        for item in older_funcs:
            if not any(_same_symbol(item, seen) for seen in candidates):
                candidates.append(item)
    if len(candidates) > 1:
        return {
            "status": "ambiguous",
            "items": candidates,
            "name": current.get("name") or "function",
        }
    return {"status": "resolved", "item": current}


def _followup_remainder(raw: str) -> str:
    rest = normalize_question_text(raw).strip()
    changed = True
    while changed:
        changed = False
        for pattern in _FOLLOW_STRIP_RE:
            new = re.sub(pattern, "", rest, count=1, flags=re.I).strip()
            if new != rest:
                rest = new
                changed = True
    return rest.rstrip(" ?!.").strip()


def _looks_like_scope_followup(text: str) -> bool:
    value = normalize_question_text(text).strip().casefold()
    if not _SCOPE_START_RE.match(value):
        return False
    return bool(_followup_remainder(text)) or bool(re.search(r"\b(?:it|that|this|them)\b", value))


def _scope_followup_descriptor(raw: str) -> str | None:
    value = normalize_question_text(raw).strip().casefold()
    if not _SCOPE_START_RE.match(value):
        return None
    if _looks_like_choice_phrase(raw):
        return None
    rest = _followup_remainder(raw)
    if not rest:
        return None
    candidate = re.sub(
        r"\b(?:file|files|directory|directories|folder|folders|dir|one|please|"
        r"now|again|then|question|thing|count)\b", " ", rest, flags=re.I,
    )
    candidate = " ".join(candidate.split()).strip(" ?!.,")
    if not candidate:
        return None
    if re.search(
            r"\b(?:what|which|where|who|why|when|does|do|did|is|are|how|many|"
            r"much|number|list|show|find|tell|explain|describe|return|returns|"
            r"defined|definition|argument|arguments|parameter|parameters|signature|"
            r"value|values|lines?|functions?|classes?|methods?)\b",
            candidate, re.I):
        return None
    return candidate


def _extract_followup_target(raw: str, scan: dict) -> str | None:
    text = normalize_question_text(raw).strip()
    literal = _literal_path_matches(text, scan)
    for _start, _end, kind, rel in literal:
        if kind == "file":
            return rel
    for match in _FILE_MENTION_RE.finditer(text):
        token = _clean_path_token(match.group(1))
        if not token:
            continue
        rel = _match_repo_file(scan, token)
        return rel or token
    consumed = [(item[0], item[1]) for item in literal]
    directory = _find_directory_scope(text, scan, consumed)
    if directory is not None:
        return directory
    rest = _followup_remainder(text) or text.strip().rstrip(" ?!.")
    candidate = re.sub(r"^(?:the\s+)+", "", rest.strip(), flags=re.I)
    candidate = re.sub(r"\s+(?:directory|folder|dir)$", "", candidate, flags=re.I).strip()
    candidate = candidate.rstrip("/").strip()
    if not candidate or len(candidate.split()) > 2:
        return None
    token = re.sub(r"\s+file$", "", candidate, flags=re.I).strip()
    if not token:
        return None
    if token.casefold() in {"it", "that", "this", "them", "they", "same", "one"}:
        return None
    for rel in scan.get("dirs", []):
        if token.casefold() in (rel.casefold(), Path(rel).name.casefold()):
            return rel
    for rel in scan.get("files", []):
        if token.casefold() in (rel.casefold(), Path(rel).name.casefold()):
            return rel
    if len(token.split()) == 1 and re.fullmatch(r"[A-Za-z0-9_.()\[\]/-]+", token):
        return token
    return None


def _ensure_question(text: str) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    if not value.endswith(("?", ".", "!")):
        value += "?"
    return value


def _previous_count_unit(text: str) -> str | None:
    value = " ".join(normalize_question_text(text).casefold().split())
    return _count_unit(value)


def _rewrite_previous_with_target(prev: dict, target: str, scan: dict) -> str | None:
    prev_text = prev["text"]
    value = prev_text.casefold()
    question_like = bool(re.match(
        r"^(?:what|which|where|who|how|when|why|is|are|does|do|did|can|could|"
        r"list|show|find|tell|explain|describe|name|count|give)\b",
        value,
    )) or prev_text.strip().endswith("?")
    symbols = prev.get("symbols") or []
    if not question_like and len(symbols) == 1:
        item = symbols[0]
        qual = item.get("qualname") or item["name"]
        intent = _reply_intent(prev["reply"])
        if intent == "define":
            return f"Where is {qual} defined in {target}?"
        if intent == "return":
            return f"What does {qual} return in {target}?"
        if intent == "arguments":
            return f"What does {qual} take as arguments in {target}?"
        return f"What does {qual} do in {target}?"
    for start, end, kind, rel in _literal_path_matches(prev_text, scan):
        if kind == "file" and rel in prev.get("files", []):
            return _ensure_question(prev_text[:start] + target + prev_text[end:])
    for match in _FILE_MENTION_RE.finditer(prev_text):
        start, end = match.span(1)
        if _clean_path_token(match.group(1)):
            return _ensure_question(prev_text[:start] + target + prev_text[end:])
    prev_dir = prev.get("dir")
    if prev_dir:
        candidates = [prev_dir]
        base = prev_dir.rsplit("/", 1)[-1]
        if base not in candidates:
            candidates.append(base)
        for literal_dir in sorted(candidates, key=len, reverse=True):
            pattern = re.compile(
                r"(?<![A-Za-z0-9_./-])" + re.escape(literal_dir)
                + r"(?![A-Za-z0-9_./-])(?:\s+(?:directory|folder|dir))?", re.I,
            )
            match = pattern.search(prev_text)
            if match is not None:
                return _ensure_question(prev_text[:match.start()] + target + prev_text[match.end():])
    if len(symbols) == 1:
        item = symbols[0]
        qual = item.get("qualname") or item["name"]
        if (re.search(r"\bwhere\b.*\bdefined\b|\bdefinition\b", value)
                or (_reply_intent(prev["reply"]) == "define"
                    and _PRONOUN_REFERENCE_RE.search(prev_text))):
            return f"Where is {qual} defined in {target}?"
        if _RETURN_QUESTION_RE.search(prev_text) or re.search(
                r"\bwhat\s+does\s+(?:it|that|this|they|the\s+function|the\s+method)\b.*\breturn\b",
                value):
            return f"What does {qual} return in {target}?"
        if _is_argument_question(value):
            return f"What does {qual} take as arguments in {target}?"
    if not question_like and not (prev.get("files") or prev.get("dir")):
        return None
    base = prev_text.strip().rstrip(" ?!.")
    if not base:
        return f"What is in {target}?"
    return f"{base} in {target}?"


def _clarification_reply(level: str, body: str) -> str:
    text = str(body or "").strip() or "Which file do you mean?"
    if not text.endswith(("?", "!", ".")):
        text += "?"
    text = text[:1].upper() + text[1:]
    from . import levels
    try:
        name = levels.get_level(level).name
    except (ValueError, TypeError):
        name = "Smart"
    if name == "MAX":
        return "MAX ASKS: " + text.upper()
    return text


def _choice_reask_body(pending: dict) -> str:
    matches = pending.get("matches") or []
    shown = "; ".join(
        f"{item.get('qualname') or item.get('name')} in {item.get('rel')} at line {item.get('line')}"
        for item in matches[:6]
    )
    extra = f", and {len(matches) - 6} more" if len(matches) > 6 else ""
    return (f"pick one of these symbols: {shown}{extra}. Which one do you mean?")


def _copy_item(item: dict) -> dict:
    copied = {}
    for key, value in item.items():
        copied[key] = list(value) if isinstance(value, list) else value
    return copied


def _candidate_at(matches: list[dict], index: int):
    if index < 0:
        index = len(matches) + index
    if 0 <= index < len(matches):
        return matches[index]
    return _INVALID_CHOICE


def _select_pending_candidate(raw_text: str, pending: dict):
    matches = pending.get("matches") or []
    if not isinstance(matches, list) or not matches:
        return None
    value = " ".join(normalize_question_text(raw_text).casefold().split())
    value = value.strip().rstrip(" ?!.,")
    if not value:
        return None
    value = re.sub(
        r"^(?:please\s+|i\s+mean\s+|i\s+meant\s+|i\s+want\s+|i'd\s+like\s+|"
        r"i\s+would\s+like\s+|pick\s+|choose\s+|select\s+|take\s+|use\s+|"
        r"go\s+with\s+|let's\s+go\s+with\s+|what\s+about\s+|how\s+about\s+)+",
        "", value,
    ).strip()
    value = re.sub(r"[\s,]+(?:please|now|thanks)\s*$", "", value).strip()
    numeric = re.fullmatch(
        r"(?:the\s+)?(?:number\s+|option\s+|choice\s+|#)?(\d+)"
        r"(?:\s*(?:st|nd|rd|th))?(?:\s+(?:one|option|choice|symbol|match|method|function))?",
        value,
    )
    if numeric is not None:
        return _candidate_at(matches, int(numeric.group(1)) - 1)
    ordinal = _CHOICE_WORD_RE.fullmatch(value)
    if ordinal is not None:
        return _candidate_at(matches, _ORDINAL_INDEX[ordinal.group(1)])
    number_words = {
        "one": 0, "two": 1, "three": 2, "four": 3, "five": 4,
        "six": 5, "seven": 6, "eight": 7, "nine": 8, "ten": 9,
    }
    word_number = re.fullmatch(
        r"(?:the\s+)?(?:number\s+|option\s+|choice\s+)?"
        r"(one|two|three|four|five|six|seven|eight|nine|ten)"
        r"(?:\s+(?:one|option|choice|symbol|match|method|function))?",
        value,
    )
    if word_number is not None:
        return _candidate_at(matches, number_words[word_number.group(1)])
    tokens = re.findall(r"[a-z_][a-z0-9_.]*", value)
    for item in matches:
        qual = str(item.get("qualname") or item.get("name") or "").casefold()
        if qual and "." in qual and re.search(
                r"(?<![a-z0-9_.])" + re.escape(qual) + r"(?![a-z0-9_.])", value):
            return item
    rels = {str(item.get("rel") or "").casefold() for item in matches}
    if len(rels) > 1:
        rel_hits = []
        for item in matches:
            rel = str(item.get("rel") or "").casefold()
            base = rel.rsplit("/", 1)[-1]
            if (rel and re.search(
                    r"(?<![a-z0-9_./-])" + re.escape(rel) + r"(?![a-z0-9_./-])", value)) or (
                    base and re.search(
                        r"(?<![a-z0-9_./-])" + re.escape(base) + r"(?![a-z0-9_./-])", value)):
                rel_hits.append(item)
        unique_hits = []
        for item in rel_hits:
            if item not in unique_hits:
                unique_hits.append(item)
        if len(unique_hits) == 1:
            return unique_hits[0]
        if len(unique_hits) > 1:
            return _INVALID_CHOICE
    ignore_tokens = {"the", "one", "option", "choice", "symbol", "match", "method",
                     "function", "in", "from", "please", "label"}
    class_hits = []
    for item in matches:
        qual = str(item.get("qualname") or item.get("name") or "").casefold()
        parts = qual.split(".")
        if len(parts) < 2:
            continue
        class_parts = set(parts[:-1])
        if any(token in class_parts for token in tokens if token not in ignore_tokens):
            if item not in class_hits:
                class_hits.append(item)
    if len(class_hits) == 1:
        return class_hits[0]
    if len(class_hits) > 1:
        return _INVALID_CHOICE
    short_hits = []
    for item in matches:
        short = str(item.get("name") or "").casefold()
        if short and short in tokens:
            short_hits.append(item)
    if len(short_hits) == 1:
        return short_hits[0]
    if (len(tokens) <= 5 and tokens
            and not re.match(
                r"^(?:what|which|where|who|how|why|when|is|are|does|do|did|can|"
                r"could|list|show|find|tell|explain|describe|name|count|give)\b",
                value)):
        return _INVALID_CHOICE
    return None


def _line_count_body(root: Path, inventory: dict[str, dict], rel: str) -> str:
    info = inventory.get(rel)
    if info is not None:
        return f"{rel} has {info['lines']} lines."
    text = _safe_text(root / rel)
    if text is None:
        return f"{rel} is binary or too large to read as text."
    return f"{rel} has {len(text.splitlines())} lines."


def _item_param_names(item: dict) -> list[str]:
    params = item.get("args")
    if isinstance(params, list):
        return [str(param) for param in params]
    signature = str(item.get("signature") or "")
    match = re.search(r"\(([^)]*)\)", signature)
    if match is None:
        return []
    inner = match.group(1).strip()
    if not inner:
        return []
    return [part.strip() for part in inner.split(",") if part.strip()]


def _arguments_body(item: dict) -> str:
    label = item.get("qualname") or item["name"]
    where = f"{label} in {item['rel']} at line {item['line']}"
    params = _item_param_names(item)
    signature = str(item.get("signature") or "").strip()
    if not params:
        body = f"{where} takes no arguments (0 arguments)"
    else:
        noun = "argument" if len(params) == 1 else "arguments"
        body = f"{where} takes {len(params)} {noun}: {', '.join(params)}"
    if signature:
        body += f". Signature: {signature}"
    if not body.endswith((".", "!", "?", ":")):
        body += "."
    return body


def _symbol_body(item: dict) -> str:
    label = item.get("qualname") or item["name"]
    body = f"{label} is defined in {item['rel']} at line {item['line']}: {item['signature']}"
    if item.get("doc"):
        body += f" Doc: {item['doc']}"
    return body if body.endswith((".", "!", "?")) else body + "."


def _return_body(item: dict) -> str:
    label = item.get("qualname") or item["name"]
    where = f"{label} in {item['rel']} at line {item['line']}"
    returns = item.get("returns") or []
    if not returns:
        return f"{where} has no return statement."
    shown = ", ".join(returns[:5])
    if len(returns) > 5:
        shown += f", +{len(returns) - 5} more"
    return f"{where} returns {shown}."


def _pending_answer(level: str, pending: dict, item: dict) -> str:
    intent = pending.get("intent")
    if intent == "return":
        body = _return_body(item)
    elif intent == "arguments":
        body = _arguments_body(item)
    else:
        body = _symbol_body(item)
    return _format_voice(level, body)


def _resolved_for_pending(pending: dict, item: dict) -> str:
    qual = item.get("qualname") or item["name"]
    intent = pending.get("intent")
    if intent == "return":
        return f"What does {qual} return?"
    if intent == "arguments":
        return f"What does {qual} take as arguments?"
    if intent in ("symbol", "define"):
        return f"Where is {qual} defined?"
    return str(pending.get("question") or f"Where is {qual} defined?")


def _clip(text, limit: int = 180) -> str:
    value = " ".join(str(text or "").replace("\x00", " ").split())
    if len(value) <= limit:
        return value
    if limit <= 3:
        kept = value[:limit]
    else:
        kept = value[: limit - 3].rstrip()
    omitted = len(value) - len(kept)
    if omitted <= 0:
        return kept
    return kept + f"... ({omitted} characters left out)"


def _clip_line(text, limit: int = 140, tail: int = 80) -> str:
    value = " ".join(str(text or "").replace("\x00", " ").split())
    if len(value) <= limit:
        return value
    head_len = max(1, limit - 3)
    head = value[:head_len].rstrip()
    remaining = len(value) - len(head)
    tail_len = min(max(0, tail), max(0, remaining - 1))
    if tail_len <= 0:
        omitted = len(value) - len(head)
        return f"{head}... ({omitted} characters left out at the end)"
    tail_text = value[-tail_len:].lstrip()
    omitted = len(value) - len(head) - len(tail_text)
    if omitted <= 0:
        return value
    return (f"{head}... ({omitted} characters left out in the middle) "
            f"...{tail_text}")


def _safe_text(path: Path, limit: int = MAX_READ_BYTES) -> str | None:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        raw = path.read_bytes()
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    if len(raw) > limit or b"\x00" in raw:
        return None
    return raw.decode("utf-8", "replace")


def _count_skipped_hidden(root: Path, budget: int) -> int:
    """Count real files under one skipped hidden directory, up to a budget."""
    count = 0
    if budget <= 0:
        return 0
    try:
        for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
            dirnames[:] = [name for name in dirnames if name not in _VCS_DIRS]
            for name in filenames:
                try:
                    info = os.lstat(os.path.join(dirpath, name))
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode):
                    count += 1
                    if count >= budget:
                        return count
    except (OSError, RuntimeError, ValueError):
        pass
    return count


def scan_repo(repo) -> dict | None:
    """Return a bounded read-only inventory of real repository files.

    Dot files and hidden directories are counted and readable. VCS metadata is
    always skipped, and files under other skipped hidden directories are
    reported as hidden entries not counted.
    """
    try:
        root = Path(repo).resolve(strict=True)
        if not root.is_dir():
            return None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    files: list[str] = []
    dirs: list[str] = []
    truncated = False
    hidden_skipped = 0
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(dirpath)
        keep_dirs = []
        for name in sorted(dirnames):
            candidate = current / name
            try:
                if candidate.is_symlink():
                    continue
            except OSError:
                continue
            if name in SKIP_DIRS:
                if name.startswith(".") and name not in _VCS_DIRS and hidden_skipped < _MAX_HIDDEN_SKIPPED:
                    hidden_skipped += _count_skipped_hidden(
                        candidate, _MAX_HIDDEN_SKIPPED - hidden_skipped,
                    )
                continue
            keep_dirs.append(name)
            rel_dir = candidate.relative_to(root).as_posix()
            dirs.append(rel_dir)
        dirnames[:] = keep_dirs
        for filename in sorted(filenames):
            if len(files) >= MAX_FILES:
                truncated = True
                break
            candidate = current / filename
            try:
                info = candidate.lstat()
            except OSError:
                continue
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                continue
            files.append(candidate.relative_to(root).as_posix())
        if truncated:
            break
    return {"root": root, "name": root.name or str(root), "files": sorted(files),
            "dirs": sorted(set(dirs)), "truncated": truncated,
            "hidden_skipped": hidden_skipped}


def _return_values(node, text: str) -> list[str]:
    """Return real return literals or source expressions for one function."""
    values: list[str] = []

    def record(expr) -> None:
        if expr is None:
            values.append("None")
            return
        try:
            values.append(repr(ast.literal_eval(expr)))
            return
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            pass
        segment = None
        try:
            segment = ast.get_source_segment(text, expr)
        except (AttributeError, TypeError, ValueError):
            segment = None
        if not segment:
            try:
                segment = ast.unparse(expr)
            except (AttributeError, TypeError, ValueError, RecursionError):
                segment = "an unclear expression"
        values.append(" ".join(segment.split()))

    def visit(body) -> None:
        for child in body:
            if isinstance(child, ast.Return):
                record(child.value)
            elif isinstance(child, ast.If):
                visit(child.body)
                visit(child.orelse)
            elif isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                visit(child.body)
                visit(child.orelse)
            elif isinstance(child, (ast.With, ast.AsyncWith)):
                visit(child.body)
            elif isinstance(child, ast.Try):
                visit(child.body)
                for handler in child.handlers:
                    visit(handler.body)
                visit(child.orelse)
                visit(child.finalbody)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            elif hasattr(child, "body") and isinstance(child.body, list):
                visit(child.body)

    visit(getattr(node, "body", []))
    return values


def _extract_python(rel: str, text: str) -> dict:
    info = {
        "rel": rel, "lines": len(text.splitlines()), "ok": False,
        "top_functions": [], "functions": [], "classes": [], "test_functions": [],
    }
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return info
    source_lines = text.splitlines()
    info["ok"] = True

    def signature(node) -> str:
        if 1 <= node.lineno <= len(source_lines):
            return _clip(source_lines[node.lineno - 1].strip(), 120)
        return node.name

    def doc_first(node) -> str:
        try:
            value = ast.get_docstring(node) or ""
        except (AttributeError, TypeError):
            value = ""
        return _clip(value.splitlines()[0] if value else "", 120)

    def param_names(node) -> list[str]:
        arguments = getattr(node, "args", None)
        if arguments is None:
            return []
        result: list[str] = []
        positional = list(getattr(arguments, "posonlyargs", [])) + list(arguments.args)
        defaults = list(getattr(arguments, "defaults", []))
        default_start = len(positional) - len(defaults)
        for index, arg in enumerate(positional):
            name = arg.arg
            if index >= default_start:
                name += "=..."
            result.append(name)
        vararg = getattr(arguments, "vararg", None)
        if vararg is not None:
            result.append("*" + vararg.arg)
        elif getattr(arguments, "kwonlyargs", None):
            result.append("*")
        for arg, default in zip(getattr(arguments, "kwonlyargs", []),
                                getattr(arguments, "kw_defaults", [])):
            name = arg.arg + ("=..." if default is not None else "")
            result.append(name)
        kwarg = getattr(arguments, "kwarg", None)
        if kwarg is not None:
            result.append("**" + kwarg.arg)
        return result

    def walk(node, prefix="", in_class=False):
        for child in getattr(node, "body", []):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = (prefix + "." if prefix else "") + child.name
                entry = {
                    "name": child.name, "qualname": qual, "line": child.lineno,
                    "signature": signature(child), "doc": doc_first(child),
                    "returns": _return_values(child, text),
                    "args": param_names(child),
                    "rel": rel, "kind": "method" if in_class else "function",
                }
                info["functions"].append(entry)
                if not prefix:
                    info["top_functions"].append(entry)
                if child.name.startswith("test_"):
                    info["test_functions"].append(entry)
                walk(child, qual, False)
            elif isinstance(child, ast.ClassDef):
                qual = (prefix + "." if prefix else "") + child.name
                entry = {
                    "name": child.name, "qualname": qual, "line": child.lineno,
                    "signature": signature(child), "doc": doc_first(child),
                    "rel": rel, "kind": "class",
                }
                info["classes"].append(entry)
                walk(child, qual, True)

    walk(tree)
    return info


def _python_inventory(root: Path, files: list[str]) -> dict[str, dict]:
    inventory: dict[str, dict] = {}
    for rel in files:
        if not rel.endswith(".py"):
            continue
        text = _safe_text(root / rel)
        if text is None:
            continue
        inventory[rel] = _extract_python(rel, text)
    return inventory


def _all_symbols(inventory: dict[str, dict]) -> list[dict]:
    symbols: list[dict] = []
    for info in inventory.values():
        symbols.extend(info.get("functions", []))
        symbols.extend(info.get("classes", []))
    return symbols


def _hidden_note(scan: dict) -> str:
    count = int(scan.get("hidden_skipped") or 0)
    if count <= 0:
        return ""
    return f" {count} hidden entries not counted."


def _near_file_matches(scan: dict, mention: str) -> list[str]:
    """Return existing file names near a missing mention, names only."""
    needle = Path(mention.replace("\\", "/")).name.casefold()
    stem = needle.rsplit(".", 1)[0] if "." in needle else needle
    if len(stem) < 2:
        return []
    needle_tokens = {token for token in re.findall(r"[a-z0-9]+", stem) if len(token) >= 3}
    scored: list[tuple[float, float, str, str]] = []
    seen = {needle}
    for rel in scan["files"]:
        name = Path(rel).name
        folded = name.casefold()
        if folded in seen:
            continue
        other_stem = folded.rsplit(".", 1)[0] if "." in folded else folded
        other_tokens = {token for token in re.findall(r"[a-z0-9]+", other_stem) if len(token) >= 3}
        shared = needle_tokens & other_tokens
        ratio = difflib.SequenceMatcher(None, stem, other_stem).ratio()
        shorter, longer = sorted((len(stem), len(other_stem)))
        substring = (
            shorter >= 2
            and shorter >= 0.6 * longer
            and (stem in other_stem or other_stem in stem)
        )
        strong_shared = len(shared) >= 2 or bool(needle_tokens and shared == needle_tokens)
        if not (substring or strong_shared or ratio >= 0.62):
            continue
        score = (2.0 if substring else 0.0) + float(len(shared)) + ratio
        scored.append((-score, -ratio, folded, name))
        seen.add(folded)
    scored.sort()
    return [item[3] for item in scored[:3]]


def _match_repo_file(scan: dict, mention: str) -> str | None:
    raw = str(mention or "").replace("\\", "/").strip().strip("\"'`")
    if not raw:
        return None
    while raw.startswith("./"):
        raw = raw[2:]
    if raw.startswith("/") or raw == ".." or raw.startswith("../"):
        return None
    if ".." in raw.split("/"):
        raw = posixpath.normpath(raw)
        if raw in (".", "..") or raw.startswith("../") or raw.startswith("/"):
            return None
    needle = raw.casefold()
    files = scan["files"]
    for rel in files:
        if rel.casefold() == needle:
            return rel
    for rel in files:
        if Path(rel).name.casefold() == needle:
            return rel
    for rel in files:
        if rel.casefold().endswith("/" + needle):
            return rel
    return None


def _path_boundaries(text: str, start: int, end: int) -> bool:
    """Return True when [start, end) is a whole path token in text."""
    path_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_./\\-"
    if start > 0 and text[start - 1] in path_chars:
        return False
    if end < len(text):
        after = text[end]
        if after in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_/\\-":
            return False
        if after == "." and end + 1 < len(text) and text[end + 1].isalnum():
            return False
    return True


def _clean_path_token(raw: str) -> str:
    token = str(raw or "").strip()
    token = token.strip("\"'`<>()[]{}")
    token = token.rstrip(",;:!?")
    if token.endswith(".") and len(token) > 1 and not token.endswith("..") and not token.endswith("/."):
        token = token[:-1]
    return token


def _extract_path_tokens(text: str, root: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Return normalized in-repo path tokens and outside path tokens."""
    inside: list[tuple[str, str]] = []
    outside: list[str] = []
    root_posix = root.as_posix().rstrip("/")
    for piece in str(text or "").split():
        token = _clean_path_token(piece)
        if not token or "://" in token:
            continue
        clean = token.replace("\\", "/")
        is_absolute = (clean.startswith("/") or clean.startswith("~")
                       or bool(re.match(r"^[A-Za-z]:/", clean)))
        if is_absolute:
            if clean.startswith("/"):
                normalized = posixpath.normpath(clean)
                if normalized == root_posix or normalized.startswith(root_posix + "/"):
                    rel = "" if normalized == root_posix else normalized[len(root_posix) + 1:]
                    if rel and rel != "." and rel not in {item[1] for item in inside}:
                        inside.append((token, rel))
                elif token not in outside:
                    outside.append(token)
            elif token not in outside:
                outside.append(token)
            continue
        if "/" not in clean and not clean.startswith("..") and clean != "..":
            continue
        parts: list[str] = []
        escaped = False
        for part in clean.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
                else:
                    escaped = True
                    break
            else:
                parts.append(part)
        if escaped or not parts:
            if token not in outside:
                outside.append(token)
            continue
        rel = "/".join(parts)
        if rel not in {item[1] for item in inside}:
            inside.append((token, rel))
    return inside, outside


def _literal_path_matches(text: str, scan: dict, *, include_dirs: bool = False) -> list[tuple[int, int, str, str]]:
    """Find literal real paths in text, longest path first with boundaries."""
    lower_text = str(text or "").lower()
    entries: list[tuple[str, str, str]] = []
    seen_literals: set[str] = set()
    base_groups: dict[str, list[str]] = {}
    for rel in scan["files"]:
        entries.append((rel, "file", rel))
        seen_literals.add(rel.lower())
        base_groups.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
    for base, rels in base_groups.items():
        key = base.lower()
        if key in seen_literals or len(rels) != 1:
            continue
        entries.append((base, "file", rels[0]))
        seen_literals.add(key)
    if include_dirs:
        dir_bases: dict[str, list[str]] = {}
        for rel in scan["dirs"]:
            key = rel.lower()
            if key not in seen_literals:
                entries.append((rel, "dir", rel))
                seen_literals.add(key)
            dir_bases.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
        for base, rels in dir_bases.items():
            key = base.lower()
            if key in seen_literals or len(rels) != 1:
                continue
            entries.append((base, "dir", rels[0]))
            seen_literals.add(key)
    entries.sort(key=lambda item: (-len(item[0]), item[1], item[0]))
    used = [False] * len(lower_text)
    matches: list[tuple[int, int, str, str]] = []
    for literal, kind, rel in entries:
        needle = literal.lower()
        start = 0
        while needle:
            index = lower_text.find(needle, start)
            if index < 0:
                break
            end = index + len(needle)
            if _path_boundaries(lower_text, index, end) and not any(used[index:end]):
                matches.append((index, end, kind, rel))
                for position in range(index, end):
                    used[position] = True
            start = index + 1
    return sorted(matches)


_PHRASE_STOP_WORDS = frozenset(
    "what which where who how when why is are was were does do did can could will would "
    "should shall may might must the a an in on at of for from to with about inside under "
    "into over by as and or but show tell list give name count read open explain describe "
    "file files directory folder dir please me this that these those there it its".split()
)


def _extend_missing_name(text: str, start: int, end: int) -> tuple[str, int]:
    """Extend a loose file mention leftward over filename words, not question words."""
    base_name = text[start:end]
    prefix = text[:start]
    window = re.search(
        r"([A-Za-z0-9_.()\[\]-]+(?:[ \t]+[A-Za-z0-9_.()\[\]-]+){0,4})[ \t]+$", prefix,
    )
    if window is None:
        return base_name, start
    words = list(re.finditer(r"[A-Za-z0-9_.()\[\]-]+", window.group(1)))
    chosen: list[str] = []
    for word_match in reversed(words):
        word = word_match.group(0)
        if word.casefold() in _PHRASE_STOP_WORDS:
            break
        if len(" ".join(chosen + [word, base_name])) > 120:
            break
        chosen.insert(0, word)
    if not chosen:
        return base_name, start
    phrase_start = window.start(1) + words[len(words) - len(chosen)].start()
    return " ".join(chosen + [base_name]), phrase_start


_EXT_LANGUAGE = {}
for _lang_key, _lang_value in _LANGUAGES.items():
    for _lang_ext in _lang_value[1]:
        _EXT_LANGUAGE.setdefault(_lang_ext.lstrip("."), _lang_value)


def _requested_language(value: str):
    """Return the language tuple asked about by an extension or language name."""
    match = _LANGUAGE_QUESTION.search(value)
    if match:
        language = _LANGUAGES.get(match.group(1).casefold())
        if language is not None:
            return language
    keys = sorted(_LANGUAGES, key=len, reverse=True)
    pattern = "|".join(re.escape(key) for key in keys)
    match = re.search(r"(?<![A-Za-z0-9_])\.?(" + pattern + r")\s+files?\b", value, re.I)
    if match:
        language = _LANGUAGES.get(match.group(1).casefold())
        if language is not None:
            return language
    match = re.search(
        r"\bfiles?\s+(?:that\s+)?(?:are|end(?:ing)?\s+(?:in|with)|with(?:\s+extension)?)\s+\.?("
        + pattern + r")\b", value, re.I,
    )
    if match:
        language = _LANGUAGES.get(match.group(1).casefold())
        if language is not None:
            return language
    for extension, language in _EXT_LANGUAGE.items():
        if re.search(
            r"(?<![A-Za-z0-9_.-])\." + re.escape(extension) + r"\b", value, re.I,
        ):
            return language
    return None


def _find_directory_scope(text: str, scan: dict, consumed_spans) -> str | None:
    """Return the real directory a question asks about, if any."""
    candidates = [(rel, rel) for rel in scan["dirs"]]
    base_groups: dict[str, list[str]] = {}
    for rel in scan["dirs"]:
        base_groups.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
    for base, rels in base_groups.items():
        if len(rels) == 1:
            candidates.append((base, rels[0]))
    candidates.sort(key=lambda item: (-len(item[0]), item[0]))
    lower = str(text or "").lower()
    for literal, rel in candidates:
        needle = literal.lower()
        start = 0
        while needle:
            index = lower.find(needle, start)
            if index < 0:
                break
            end = index + len(needle)
            start = index + 1
            if not _path_boundaries(lower, index, end):
                continue
            if any(index < c_end and end > c_start for c_start, c_end in consumed_spans):
                continue
            before = lower[:index]
            after = lower[end:]
            explicit = literal.startswith(".") or "/" in literal
            followed_dir = re.match(
                r"\s*(?:/)?\s*(?:directory|folder|dir)\b", after,
            ) is not None
            preceded_scope = re.search(
                r"\b(?:in|inside|under|within|from|for)\s+(?:the\s+)?[`\"']?$", before,
            ) is not None
            if explicit or followed_dir or preceded_scope:
                return rel
    return None


def _scoped_symbols(inventory: dict[str, dict], mentions) -> list[dict]:
    rels = set(mentions) if mentions else None
    items: list[dict] = []
    for rel, info in inventory.items():
        if rels is not None and rel not in rels:
            continue
        items.extend(info.get("functions", []))
        items.extend(info.get("classes", []))
    return items


def _requested_symbol_matches(inventory: dict[str, dict], raw_text: str, mentions=None) -> list[dict]:
    symbols = _scoped_symbols(inventory, mentions)
    qualified: list[dict] = []
    for item in symbols:
        qual = item.get("qualname") or item["name"]
        if "." not in qual:
            continue
        pattern = r"(?<![A-Za-z0-9_.])" + re.escape(qual) + r"(?![A-Za-z0-9_])"
        if re.search(pattern, raw_text) and item not in qualified:
            qualified.append(item)
    if qualified:
        return qualified
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", raw_text)
    class_tokens = set()
    for item in symbols:
        if item.get("kind") != "class":
            continue
        name = item["name"]
        if name in tokens:
            class_tokens.add(name)
    if class_tokens:
        wanted = {token for token in tokens if token.casefold() not in _STOP_SYMBOLS}
        for cls in sorted(class_tokens):
            hits = [item for item in symbols
                    if (item.get("qualname") or "").startswith(cls + ".")
                    and item["name"] in wanted]
            if hits:
                return hits
    matches: list[dict] = []
    for token in tokens:
        if token.casefold() in _STOP_SYMBOLS or len(token) < 2:
            continue
        for item in symbols:
            if item["name"] == token and item not in matches:
                matches.append(item)
    return matches


def _ambiguity_body(name: str, matches: list[dict]) -> str:
    shown = "; ".join(
        f"{item.get('qualname') or item['name']} in {item['rel']} at line {item['line']}"
        for item in matches[:6]
    )
    extra = f", and {len(matches) - 6} more" if len(matches) > 6 else ""
    return (f"the name {name} matches {len(matches)} symbols: {shown}{extra}. "
            "Which one do you mean?")


def _return_answer(level: str, raw_text: str, inventory: dict[str, dict], mentions,
                   ambiguity: dict | None = None):
    match = _RETURN_QUESTION_RE.search(raw_text)
    if match is None:
        return None
    name = match.group("name")
    short_name = name.rsplit(".", 1)[-1]
    matches = [item for item in _requested_symbol_matches(inventory, raw_text, mentions)
               if item.get("kind") != "class" and item["name"] == short_name]
    if len(matches) > 1:
        if ambiguity is not None:
            ambiguity.clear()
            ambiguity.update({
                "intent": "return", "name": name, "question": raw_text,
                "matches": [_copy_item(item) for item in matches],
            })
        return _format_voice(level, _ambiguity_body(name, matches))
    if not matches:
        if mentions:
            broken = [rel for rel in mentions
                      if rel in inventory and not inventory[rel].get("ok")]
            if broken:
                return _format_voice(
                    level,
                    f"{broken[0]} could not be parsed as Python, so what {name} returns is unclear.",
                )
            return _format_voice(
                level, f"no function named {name} was found in {', '.join(mentions)}.",
            )
        return _format_voice(
            level, f"no function named {name} was found in the repository Python files.",
        )
    item = matches[0]
    return _format_voice(level, _return_body(item))


def _symbol_answer(level: str, raw_text: str, value: str,
                   inventory: dict[str, dict], mentions,
                   ambiguity: dict | None = None):
    if not _SYMBOL_QUESTION.search(value):
        return None
    matches = _requested_symbol_matches(inventory, raw_text, mentions)
    if not matches:
        defined = re.search(
            r"\bwhere\s+(?:is|are)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
            r"(?P<name>[A-Za-z_][A-Za-z0-9_.]*)\s+defined\b",
            raw_text, re.I,
        )
        if defined is not None:
            name = defined.group("name")
            if name.casefold() not in _PRONOUN_SUBJECTS:
                if mentions:
                    return _format_voice(
                        level,
                        f"no function, method, or class named '{name}' was found in "
                        f"{', '.join(mentions)}.",
                    )
                return _format_voice(
                    level,
                    f"no function, method, or class named '{name}' was found in the "
                    "repository Python files.",
                )
        return None
    if len(matches) > 1:
        name = matches[0]["name"]
        if ambiguity is not None:
            ambiguity.clear()
            ambiguity.update({
                "intent": "symbol", "name": name, "question": raw_text,
                "matches": [_copy_item(item) for item in matches],
            })
        return _format_voice(level, _ambiguity_body(name, matches))
    return _format_voice(level, _symbol_body(matches[0]))


def _call_site_target_from_text(raw_text: str) -> str | None:
    tokens = re.findall(r"`([^`]+)`", str(raw_text or ""))
    tokens += re.findall(
        r"[\"']([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)[\"']",
        str(raw_text or ""),
    )
    for token in tokens:
        candidate = token.strip().strip("`'\"")
        if candidate.endswith("()"):
            candidate = candidate[:-2].strip()
        if not re.fullmatch(_CALL_SITE_NAME, candidate):
            continue
        if _FILE_MENTION_RE.search(candidate):
            continue
        if candidate.rsplit(".", 1)[-1].casefold() in _CALL_SITE_TARGET_STOP:
            continue
        return candidate
    return None


def _call_site_question(raw_text: str, scan=None) -> dict | None:
    """Return target function and file scope for a call-site question, or None."""
    if not isinstance(raw_text, str):
        return None
    text = normalize_question_text(raw_text).strip()
    if not text:
        return None
    plain = " ".join(text.replace("`", " ").split())
    if not any(pattern.search(plain) for pattern in _CALL_SITE_PATTERNS):
        return None
    target = _call_site_target_from_text(text)
    if target is None:
        for pattern in _CALL_SITE_PATTERNS:
            match = pattern.search(plain)
            if match is None:
                continue
            candidate = match.group("name")
            if candidate.casefold() in _CALL_SITE_TARGET_STOP:
                continue
            if _FILE_MENTION_RE.search(candidate):
                continue
            target = candidate
            break
    if target is None:
        return None
    simple = target.rsplit(".", 1)[-1]
    if simple.casefold() in _CALL_SITE_TARGET_STOP:
        return None
    files = _question_files(scan, raw_text) if isinstance(scan, dict) else []
    if isinstance(scan, dict) and not files and _FILE_MENTION_RE.search(raw_text):
        return None
    return {"function": target, "simple": simple, "files": files}


def _unresolved_call_text(items: list[dict]) -> str:
    shown = "; ".join(
        f"{item['file']} line {item['line']} in {item['caller']} cannot be resolved "
        f"({item['kind']})"
        for item in items[:12]
    )
    if len(items) > 12:
        shown += f"; and {len(items) - 12} more"
    return shown


def _call_site_answer(level: str, root: Path, scan: dict, query: dict) -> str:
    from . import symbol_graph
    target_label = query["function"]
    simple = query["simple"]
    result = symbol_graph.repo_call_sites(
        root, target_label, files=scan.get("files") or [],
        scope_files=query.get("files") or None,
    )
    definitions = result.get("definitions") or []
    if result.get("ambiguous"):
        shown = "; ".join(
            f"{item['qualname']} in {item['file']} at line {item['line']}"
            for item in definitions[:6]
        )
        extra = f", and {len(definitions) - 6} more" if len(definitions) > 6 else ""
        body = (
            f"{target_label} matches {len(definitions)} function definitions: "
            f"{shown}{extra}. I cannot choose one without guessing; name the file or class."
        )
        return _format_voice(level, body)
    callers = result.get("callers") or []
    unresolved = result.get("unresolved") or []
    if not callers:
        if int(result.get("parsed_files") or 0) == 0:
            body = (
                f"I could not parse any Python files in this repository, so I "
                f"cannot report callers of {simple}."
            )
            return _format_voice(level, body)
        if not definitions:
            body = (
                f"no function named {simple} was found in the scanned Python files, "
                "so there are zero callers I can confirm."
            )
            if unresolved:
                body = (
                    f"no function named {simple} was found in the scanned Python files. "
                    "Unresolved indirect uses are not counted as callers: "
                    + _unresolved_call_text(unresolved) + "."
                )
            return _format_voice(level, body)
        if unresolved:
            body = (
                f"there are zero resolved callers of {simple}. Unresolved indirect "
                "uses are not counted as callers: " + _unresolved_call_text(unresolved) + "."
            )
        else:
            body = f"there are zero callers of {simple} in the scanned Python files."
        return _format_voice(level, body)
    parts = []
    for item in callers:
        rel = item["file"]
        line = item["line"]
        caller = item["caller"]
        kind = item["kind"]
        if kind == "direct call":
            parts.append(f"{rel} line {line} in {caller} calls {simple} ({kind})")
        elif kind == "reference-only use":
            parts.append(
                f"{rel} line {line} in {caller} uses {simple} as a reference only ({kind})"
            )
        elif kind == "string-only use":
            parts.append(
                f"{rel} line {line} in {caller} uses {simple} inside a string ({kind})"
            )
        else:
            parts.append(f"{rel} line {line} in {caller} has a {kind} of {simple}")
    body = f"call sites for {simple}: " + "; ".join(parts) + "."
    if unresolved:
        body += (
            " Unresolved indirect uses are not counted as callers: "
            + _unresolved_call_text(unresolved) + "."
        )
    return _format_voice(level, body)


def _has_symbol(repo, name: str) -> bool:
    try:
        root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError, TypeError):
        return False
    pattern = re.compile(r"(?:def|class)\s+" + re.escape(name) + r"\b")
    checked = 0
    for rel in scan_repo(root)["files"]:
        if not rel.endswith(".py"):
            continue
        checked += 1
        if checked > 300:
            break
        text = _safe_text(root / rel)
        if text and pattern.search(text):
            return True
    return False


def _looks_like_pending_reply(text: str) -> bool:
    raw = normalize_question_text(text).strip()
    if not raw:
        return False
    if _looks_like_choice_phrase(raw):
        return True
    if raw.endswith("?"):
        return _looks_like_contextual_question(raw)
    if re.match(
            r"^(?:what|which|where|who|how|when|why|is|are|does|do|did|can|"
            r"could|list|show|find|tell|explain|describe|name|count|give)\b",
            raw.casefold()):
        return False
    return len(raw.split()) <= 8


def is_repo_question(text: str, repo=None, *, context=None) -> bool:
    """Return True when input asks about repository files, symbols, or counts."""
    if not isinstance(text, str):
        return False
    raw = normalize_question_text(text).strip()
    if not raw:
        return False
    value = " ".join(raw.casefold().split())
    pending = context.get("pending_choice") if isinstance(context, dict) else None
    if isinstance(pending, dict) and pending.get("matches"):
        if _looks_like_pending_reply(raw) or _looks_like_contextual_question(raw):
            return True
    if _looks_like_choice_phrase(raw) and (context is not None or repo is not None):
        return True
    if isinstance(context, dict) and _context_has_previous_repo_turn(context):
        if _looks_like_scope_followup(raw) or _looks_like_contextual_question(raw):
            return True
    if (isinstance(context, dict) and repo is not None
            and re.match(
                r"^(?:and|also|same|now|what\s+about|how\s+about|what\s+of)\b",
                raw, re.I,
            ) and _looks_like_scope_followup(raw)):
        remainder = _followup_remainder(raw)
        if raw.endswith("?") or (
                remainder and len(remainder.split()) <= 3
                and not _TASK_ACTION_RE.search(remainder)):
            return True
    if _looks_like_contextual_question(raw):
        return True
    looks_question = (raw.endswith("?") or bool(_QUESTION_START.match(value))
                      or _call_site_question(raw) is not None)
    if not looks_question:
        return False
    if _TASK_START.match(value) and not _QUESTION_START.match(value):
        return False
    if _is_pronoun_call_site_question(raw) and repo is not None and isinstance(context, dict):
        scan = scan_repo(repo)
        if scan is not None:
            inventory = _python_inventory(scan["root"], scan["files"])
            resolution = _resolve_pronoun_call_site(context, scan, inventory)
            if resolution.get("status") in ("resolved", "ambiguous"):
                return True
    if _call_site_question(raw) is not None:
        return True
    if _REPO_WORDS.search(value) or _FILE_MENTION_RE.search(raw):
        return True
    if re.search(r"\bwhere\s+is\s+[A-Za-z_][A-Za-z0-9_.]*\s+defined\b", value):
        return True
    if re.search(r"\b(?:how many|count|number of)\b.*\blines?\b|\blines of code\b|\bline count\b", value):
        return True
    if repo is not None:
        scan = scan_repo(repo)
        if scan is not None:
            root = scan["root"]
            _inside, outside = _extract_path_tokens(raw, root)
            if outside:
                return True
            literal = _literal_path_matches(raw, scan)
            if literal:
                return True
            consumed = [(item[0], item[1]) for item in literal]
            if _find_directory_scope(raw, scan, consumed) is not None:
                return True
            if _requested_language(value) is not None and re.search(r"\bfiles?\b", value):
                return True
    if re.search(r"(?:^|\s)\.[A-Za-z0-9_][A-Za-z0-9_.-]*", raw):
        return True
    if _requested_language(value) is not None and re.search(r"\bfiles?\b", raw, re.I):
        return True
    return False


def _format_voice(level: str, body: str) -> str:
    from . import levels
    try:
        name = levels.get_level(level).name
    except (ValueError, TypeError):
        name = "Smart"
    if name == "MAX":
        return _VOICE_PREFIX[name] + str(body).upper()
    return _VOICE_PREFIX[name] + body


def _test_command(root: Path) -> tuple[str | None, str]:
    path = root / ".naroth.json"
    text = _safe_text(path, 64 * 1024) if path.exists() else None
    if not text:
        return None, "No .naroth.json test command is configured."
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None, "The .naroth.json file is not valid JSON, so no test command is available."
    command = data.get("test") if isinstance(data, dict) else None
    if (not isinstance(command, list) or not command
            or not all(isinstance(part, str) and part.strip() for part in command)):
        return None, "The .naroth.json file has no usable test command list."
    return shlex.join(command), "Configured test command"


def _file_description(root: Path, rel: str, py_info: dict | None) -> str:
    if py_info is not None:
        functions = py_info.get("top_functions", [])
        classes = py_info.get("classes", [])
        methods = [item for item in py_info.get("functions", [])
                   if item.get("kind") == "method"]
        parts = [f"{rel} has {py_info['lines']} lines"]
        if not py_info.get("ok"):
            parts.append("Python syntax could not be parsed")
        else:
            if functions:
                shown = ", ".join(f"{item['name']} (line {item['line']})" for item in functions[:8])
                if len(functions) > 8:
                    shown += f", +{len(functions) - 8} more"
                parts.append(f"{len(functions)} function(s): {shown}")
            else:
                parts.append("0 top-level functions")
            if classes:
                shown = ", ".join(f"{item['name']} (line {item['line']})" for item in classes[:8])
                parts.append(f"{len(classes)} class(es): {shown}")
            if methods:
                shown = ", ".join(
                    f"{item.get('qualname') or item['name']} (line {item['line']})"
                    for item in methods[:8]
                )
                parts.append(f"{len(methods)} method(s): {shown}")
        return "; ".join(parts) + "."
    text = _safe_text(root / rel)
    if text is None:
        return f"{rel} is binary or too large to read as text."
    lines = text.splitlines()
    first = ""
    for line in lines:
        if line.strip():
            first = _clip_line(line)
            break
    if first:
        return f"{rel} has {len(lines)} lines. First line: {first}"
    return f"{rel} has {len(lines)} lines and is empty."


def _total_text_lines(root: Path, files: list[str]) -> tuple[int, int]:
    total = 0
    read_files = 0
    budget = MAX_TOTAL_READ
    for rel in files:
        if budget <= 0:
            break
        path = root / rel
        try:
            info = path.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_size > min(MAX_READ_BYTES, budget):
            continue
        text = _safe_text(path)
        if text is None:
            continue
        budget -= len(text.encode("utf-8", "replace"))
        total += len(text.splitlines())
        read_files += 1
    return total, read_files


def _flatten_json(value, prefix="") -> list[tuple[str, object]]:
    pairs: list[tuple[str, object]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(item, dict) and item:
                pairs.extend(_flatten_json(item, name))
            else:
                pairs.append((name, item))
    else:
        pairs.append((prefix or "value", value))
    return pairs


def _json_body(raw_text: str, root: Path, rel: str) -> str:
    text = _safe_text(root / rel)
    if text is None:
        return f"{rel} is binary or too large to read as text."
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return f"{rel} is not valid JSON, so its value cannot be read."
    pairs = _flatten_json(data)
    clean = raw_text
    for name in sorted({rel, Path(rel).name}, key=len, reverse=True):
        clean = re.sub(re.escape(name), " ", clean, flags=re.I)
    lowered = clean.casefold()
    tokens = {token.casefold() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", clean)}
    matched: list[tuple[str, object]] = []
    for path, item in pairs:
        leaf = path.rsplit(".", 1)[-1]
        leaf_folded = leaf.casefold()
        pattern = r"(?<![A-Za-z0-9_])" + re.escape(leaf_folded) + r"(?![A-Za-z0-9_])"
        if (path.casefold() in tokens or leaf_folded in tokens
                or re.search(pattern, lowered)):
            if (path, item) not in matched:
                matched.append((path, item))
    def render(items):
        return "; ".join(
            f"{path} = {json.dumps(item, ensure_ascii=False, sort_keys=True)}"
            for path, item in items
        )
    if matched:
        return f"In {rel}: {render(matched)}."
    asked = re.search(
        r"\b(?:value\s+of|key\s+(?:named\s+)?|setting\s+(?:for\s+)?|for)\s+"
        r"[`'\"]?([A-Za-z_][A-Za-z0-9_.-]*)", clean, re.I,
    )
    if asked and asked.group(1).casefold() not in {
            "the", "a", "an", "in", "of", "config", "json", "value"}:
        names = ", ".join(path for path, _item in pairs)
        body = f"In {rel}, no key named {asked.group(1)} was found."
        if names:
            body += f" Available keys: {names}."
        return body
    if pairs:
        raw_value = json.dumps(data, ensure_ascii=False, sort_keys=True)
        return f"In {rel}: {render(pairs)}. JSON: {raw_value}"
    raw_value = json.dumps(data, ensure_ascii=False, sort_keys=True)
    return f"In {rel}: {raw_value}."


def _json_answer(level: str, raw_text: str, root: Path, rel: str):
    return _format_voice(level, _json_body(raw_text, root, rel))


def _markdown_body(raw_text: str, root: Path, rel: str, value: str):
    if not re.search(r"\b(?:heading|headings|section|sections|title|titles)\b", value):
        return None
    text = _safe_text(root / rel)
    if text is None:
        return f"{rel} is binary or too large to read as text."
    headings: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if match:
            title = match.group(2).strip()
            if title:
                headings.append((number, title))
    if not headings:
        return f"{rel} has no Markdown headings."
    clean = raw_text
    for name in sorted({rel, Path(rel).name}, key=len, reverse=True):
        clean = re.sub(re.escape(name), " ", clean, flags=re.I)
    tokens = {token.casefold() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", clean)}
    ignore = {"heading", "headings", "section", "sections", "title", "titles",
              "what", "which", "where", "is", "are", "the", "this", "that",
              "in", "of", "for", "readme", "md", "file", "repo", "repository"}
    matched = []
    for number, title in headings:
        words = {word.casefold() for word in re.findall(r"[A-Za-z0-9_]+", title)}
        wanted = {word for word in words if len(word) >= 2 and word not in ignore}
        if wanted & tokens:
            matched.append((number, title))
    selected = matched or headings
    shown = "; ".join(f"{rel} line {number} heading: {title}" for number, title in selected[:20])
    if len(selected) > 20:
        shown += f", and {len(selected) - 20} more"
    return shown + "."


def _markdown_answer(level: str, raw_text: str, root: Path, rel: str, value: str):
    body = _markdown_body(raw_text, root, rel, value)
    if body is None:
        return None
    return _format_voice(level, body)


def _count_answer(scan: dict, inventory: dict[str, dict], value: str, root: Path,
                  mentions=None) -> str | None:
    files = scan["files"]
    if re.search(r"\b(?:how many|count|number of)\b.*\b(?:lines?|loc)\b", value) or "lines of code" in value:
        total, read_files = _total_text_lines(root, files)
        suffix = " (scan capped)" if scan["truncated"] else ""
        return f"{total} lines in {read_files} readable text file(s){suffix}." + _hidden_note(scan)
    if re.search(r"\b(?:how many|count|number of)\b.*\btests?\b", value) or "test count" in value:
        test_files = [rel for rel in files if _TEST_FILE_RE.search(rel)]
        test_count = sum(len(info.get("test_functions", [])) for info in inventory.values())
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python test functions."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its test functions cannot be counted."
            file_tests = info.get("test_functions", [])
            return (f"{rel} has {len(file_tests)} Python test function(s). "
                    f"Repo-wide: {test_count} Python test function(s) in {len(test_files)} test file(s).")
        names = ", ".join(test_files[:8]) + (f" (+{len(test_files) - 8} more)" if len(test_files) > 8 else "")
        return (f"{len(test_files)} test file(s)"
                + (f" ({names})" if names else "")
                + f" and {test_count} Python test function(s).")
    language = _requested_language(value)
    if language is not None:
        if mentions:
            return None
        display_name, extensions = language
        matched = [rel for rel in files
                   if any(rel.casefold().endswith(ext) for ext in extensions)]
        names = ", ".join(matched[:MAX_LIST])
        if len(matched) > MAX_LIST:
            names += f", +{len(matched) - MAX_LIST} more"
        return (f"{len(matched)} {display_name} file(s)"
                + (f": {names}." if names else ".") + _hidden_note(scan))
    if re.search(r"\b(?:how many|count|number of)\b.*\bmethods?\b", value):
        method_items = [(rel, item) for rel, info in inventory.items()
                        for item in info.get("functions", [])
                        if item.get("kind") == "method"]
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python methods."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its methods cannot be counted."
            file_methods = [item for item in info.get("functions", [])
                            if item.get("kind") == "method"]
            shown = ", ".join(
                f"{item.get('qualname') or item['name']} (line {item['line']})"
                for item in file_methods[:8]
            )
            more = f", +{len(file_methods) - 8} more" if len(file_methods) > 8 else ""
            first = f"{rel} has {len(file_methods)} method(s)"
            if shown:
                first += f": {shown}{more}"
            return first + f". Repo-wide: {len(method_items)} method(s)."
        return f"{len(method_items)} Python method(s)."
    if re.search(r"\b(?:how many|count|number of)\b.*\bfunctions?\b", value):
        top = sum(len(info.get("top_functions", [])) for info in inventory.values())
        every = sum(len(info.get("functions", [])) for info in inventory.values())
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python functions."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its functions cannot be counted."
            file_top = info.get("top_functions", [])
            file_all = info.get("functions", [])
            shown = ", ".join(f"{item['name']} (line {item['line']})" for item in file_top[:8])
            more = f", +{len(file_top) - 8} more" if len(file_top) > 8 else ""
            first = f"{rel} has {len(file_top)} top-level Python function(s)"
            if shown:
                first += f": {shown}{more}"
            first += f"; {len(file_all)} function(s) counting methods."
            return (first + f" Repo-wide: {top} top-level Python function(s) and "
                    f"{every} function(s) counting methods.")
        return f"{top} top-level Python function(s) and {every} function(s) counting methods."
    if re.search(r"\b(?:how many|count|number of)\b.*\bclasses?\b", value):
        count = sum(len(info.get("classes", [])) for info in inventory.values())
        if mentions:
            rel = mentions[0]
            info = inventory.get(rel)
            if info is None:
                return f"{rel} is not a Python file, so it has no Python classes."
            if not info.get("ok"):
                return f"{rel} Python syntax could not be parsed, so its classes cannot be counted."
            file_classes = info.get("classes", [])
            shown = ", ".join(f"{item['name']} (line {item['line']})" for item in file_classes[:8])
            more = f", +{len(file_classes) - 8} more" if len(file_classes) > 8 else ""
            first = f"{rel} has {len(file_classes)} top-level Python class(es)"
            if shown:
                first += f": {shown}{more}"
            return first + f". Repo-wide: {count} top-level Python class(es)."
        return f"{count} top-level Python class(es)."
    if re.search(r"\b(?:how many|count|number of)\b.*\b(?:files?|folders?|directories)\b", value) or "file count" in value:
        if mentions:
            return None
        ext_counts: dict[str, int] = {}
        for rel in files:
            suffix = Path(rel).suffix.lower() or "(no extension)"
            ext_counts[suffix] = ext_counts.get(suffix, 0) + 1
        top = sorted(ext_counts.items(), key=lambda item: (-item[1], item[0]))[:5]
        breakdown = ", ".join(f"{suffix} {count}" for suffix, count in top)
        suffix = " (scan capped)" if scan["truncated"] else ""
        return (f"{len(files)} file(s) in {len(scan['dirs'])} director(y/ies){suffix}"
                + (f"; by extension: {breakdown}" if breakdown else "") + "."
                + _hidden_note(scan))
    return None


def _join_bodies(bodies: list[str]) -> str:
    joined = ""
    for body in bodies:
        text = str(body or "").strip()
        if not text:
            continue
        if joined:
            if not joined.endswith((".", "!", "?")):
                joined += "."
            joined += " "
        joined += text
    return joined


def _directory_answer(scan: dict, inventory: dict[str, dict], rel: str,
                      value: str, root: Path) -> str:
    """Answer a file/count question about one directory and nothing else."""
    prefix = rel.rstrip("/") + "/"
    dir_files = [item for item in scan["files"] if item.startswith(prefix)]
    truncated_note = " (scan capped)" if scan["truncated"] else ""
    hidden_note = _hidden_note(scan)
    if (re.search(r"\b(?:how many|count|number of)\b.*\b(?:lines?|loc)\b", value)
            or "lines of code" in value):
        total, read_files = _total_text_lines(root, dir_files)
        return (f"{total} lines in {read_files} readable text file(s) in {rel}"
                + f"{truncated_note}." + hidden_note)
    if re.search(r"\b(?:how many|count|number of)\b.*\btests?\b", value) or "test count" in value:
        test_files = [item for item in dir_files if _TEST_FILE_RE.search(item)]
        test_count = sum(len(inventory[item].get("test_functions", []))
                         for item in dir_files if item in inventory)
        return (f"{rel} has {len(test_files)} test file(s) and {test_count} "
                f"Python test function(s){truncated_note}." + hidden_note)
    language = _requested_language(value)
    if language is not None:
        display_name, extensions = language
        matched = [item for item in dir_files
                   if any(item.casefold().endswith(ext) for ext in extensions)]
        names = ", ".join(matched[:MAX_LIST])
        if len(matched) > MAX_LIST:
            names += f", +{len(matched) - MAX_LIST} more"
        return (f"{len(matched)} {display_name} file(s) in {rel}"
                + (f": {names}." if names else ".") + hidden_note)
    scoped = [inventory[item] for item in dir_files if item in inventory]
    if re.search(r"\b(?:how many|count|number of)\b.*\bmethods?\b", value):
        count = sum(
            len([item for item in info.get("functions", []) if item.get("kind") == "method"])
            for info in scoped
        )
        return f"{rel} has {count} Python method(s){truncated_note}." + hidden_note
    if re.search(r"\b(?:how many|count|number of)\b.*\bfunctions?\b", value):
        top = sum(len(info.get("top_functions", [])) for info in scoped)
        every = sum(len(info.get("functions", [])) for info in scoped)
        return (f"{rel} has {top} top-level Python function(s) and {every} "
                f"function(s) counting methods{truncated_note}." + hidden_note)
    if re.search(r"\b(?:how many|count|number of)\b.*\bclasses?\b", value):
        count = sum(len(info.get("classes", [])) for info in scoped)
        return f"{rel} has {count} top-level Python class(es){truncated_note}." + hidden_note
    if (re.search(r"\b(?:how many|count|number of)\b.*\b(?:files?|folders?|directories)\b", value)
            or "file count" in value):
        return f"{len(dir_files)} file(s) in {rel}{truncated_note}." + hidden_note
    shown = ", ".join(dir_files[:MAX_LIST])
    if len(dir_files) > MAX_LIST:
        shown += f", +{len(dir_files) - MAX_LIST} more"
    if shown:
        return f"{len(dir_files)} file(s) in {rel}{truncated_note}: {shown}." + hidden_note
    return f"0 file(s) in {rel}{truncated_note}." + hidden_note


def answer_question(repo, text: str, level: str = "Smart", *, context=None) -> str:
    """Answer a repository question from a fresh bounded scan of real files."""
    scan = scan_repo(repo)
    if scan is None:
        return _format_voice(level, "the repository path could not be read.")
    root = scan["root"]
    files = scan["files"]
    dirs = scan["dirs"]
    file_set = set(files)
    dir_set = set(dirs)
    raw_text = normalize_question_text(str(text or "")).strip()
    value = " ".join(raw_text.casefold().split())
    inventory = _python_inventory(root, files)
    if not isinstance(context, dict):
        context = None

    def set_context_answer(answer: str, resolved: str | None = None) -> str:
        if context is not None:
            context["resolved_question"] = resolved
        return answer

    def clarify(question: str) -> str:
        if context is not None:
            context["resolved_question"] = None
        return _clarification_reply(level, question)

    def rewritten(resolved: str) -> str:
        inner = {"turns": [], "pending_choice": None}
        answer = answer_question(repo, resolved, level, context=inner)
        if context is not None:
            context["pending_choice"] = inner.get("pending_choice")
            context["resolved_question"] = inner.get("resolved_question") or resolved
        return answer

    def is_independent_repo_question(raw: str) -> bool:
        if not (raw.endswith("?") or _QUESTION_START.match(raw.casefold())):
            return False
        if _looks_like_scope_followup(raw) or _looks_like_choice_phrase(raw):
            return False
        if _PRONOUN_REFERENCE_RE.search(raw) and _looks_like_contextual_question(raw):
            return False
        if re.search(r"\bwhat\s+does\s+it\b|\bhow\s+many\b.*\bit\b", raw, re.I):
            return False
        if (_question_files(scan, raw) or _question_directory(scan, raw)
                or _FILE_MENTION_RE.search(raw)):
            return True
        if _question_symbols(scan, inventory, raw, []):
            return True
        if _call_site_question(raw, scan) is not None:
            return True
        return bool(_REPO_WORDS.search(" ".join(raw.casefold().split())))

    if context is not None:
        context["resolved_question"] = raw_text

    inside_tokens, outside_tokens = _extract_path_tokens(raw_text, root)
    if outside_tokens:
        if context is not None:
            context["resolved_question"] = None
        from . import voice as voice_mod
        return voice_mod.task_path_outside_reply(level, outside_tokens[0])

    pending = context.get("pending_choice") if context is not None else None
    if isinstance(pending, dict) and pending.get("matches"):
        selection = _select_pending_candidate(raw_text, pending)
        if selection is _INVALID_CHOICE:
            if context is not None:
                context["resolved_question"] = None
            return _format_voice(level, _choice_reask_body(pending))
        if isinstance(selection, dict):
            if context is not None:
                context["pending_choice"] = None
                context["resolved_question"] = _resolved_for_pending(pending, selection)
            return _pending_answer(level, pending, selection)
        if _is_pronoun_call_site_question(raw_text):
            pending_funcs = _function_symbols(pending.get("matches") or [])
            if not pending_funcs:
                if context is not None:
                    context["resolved_question"] = None
                return clarify("which function do you mean?")
        if is_independent_repo_question(raw_text):
            if context is not None:
                context["pending_choice"] = None
        else:
            if context is not None:
                context["resolved_question"] = None
            return _format_voice(level, _choice_reask_body(pending))

    prev = _previous_repo_context(context, scan, inventory)
    descriptor = _scope_followup_descriptor(raw_text)
    count_elliptical = False
    if (descriptor is None and prev is not None
            and _SCOPE_START_RE.match(raw_text.strip())
            and _count_unit(value) is None
            and re.search(r"\b(?:how many|count|number of)\b", value)
            and _previous_count_unit(prev["text"]) is not None):
        count_elliptical = True
    if descriptor is not None or count_elliptical:
        target = _extract_followup_target(raw_text, scan)
        if prev is None:
            question = (f"What should I check in {target}?" if target
                        else "Which file do you mean?")
            return clarify(question)
        if not target and count_elliptical:
            prev_files = prev.get("files") or []
            if len(prev_files) == 1:
                target = prev_files[0]
            elif prev.get("dir"):
                target = prev["dir"]
        if not target:
            return clarify("Which file do you mean?")
        target_text = str(target).replace("\\", "/")
        target_suffix = Path(target_text).suffix.lower().lstrip(".")
        if (target_text not in file_set and target_text not in dir_set
                and target_suffix not in _KNOWN_FILE_EXTENSIONS):
            if context is not None:
                context["resolved_question"] = None
            return _format_voice(
                level, f"the file or directory {target_text} is missing from this repository."
            )
        resolved = _rewrite_previous_with_target(prev, target_text, scan)
        if resolved is None:
            return clarify(f"What should I check in {target_text}?")
        return rewritten(resolved)

    files_current = _question_files(scan, raw_text)
    current_dir = _question_directory(scan, raw_text) if not files_current else None
    current_has_scope = bool(
        files_current or current_dir or _requested_language(value) is not None
    )
    count_unit = _count_unit(value)
    if (prev is None and _looks_like_scope_followup(raw_text)
            and descriptor is None and not files_current and not current_dir
            and count_unit is None and not _looks_like_contextual_question(raw_text)):
        return clarify("which file or function do you mean?")
    pron = bool(_PRONOUN_REFERENCE_RE.search(raw_text))
    follow_ellipsis = bool(prev is not None and _SCOPE_START_RE.match(raw_text.strip()))
    inherit_count = bool(
        prev is not None and not prev.get("symbols")
        and (prev.get("files") or prev.get("dir"))
        and not current_has_scope and count_unit
        and not re.search(r"\b(?:repo|repository|project|codebase)\b", value)
    )
    if count_unit and (pron or (follow_ellipsis and not current_has_scope) or inherit_count):
        prev_symbols = (prev or {}).get("symbols") or []
        prev_files = (prev or {}).get("files") or []
        prev_dir = (prev or {}).get("dir")
        if count_unit == "files":
            if current_dir and not pron:
                return rewritten(f"How many files are in {current_dir}?")
            if prev_dir and not prev_symbols and not files_current and not current_dir:
                return rewritten(f"How many files are in {prev_dir}?")
            if files_current and len(files_current) == 1:
                return rewritten(f"How many files are in {files_current[0]}?")
            return clarify("which directory do you mean?")
        if prev_dir and not prev_symbols and not current_has_scope:
            return rewritten(f"How many {count_unit} are in {prev_dir}?")
        if prev and not prev_symbols and len(prev_files) == 1 and not current_has_scope:
            rel = prev_files[0]
            if count_unit == "lines":
                return set_context_answer(
                    _format_voice(level, _line_count_body(root, inventory, rel)),
                    f"How many lines are in {rel}?",
                )
            return rewritten(f"How many {count_unit} are in {rel}?")
        if len(files_current) == 1 and not prev_symbols:
            rel = files_current[0]
            if count_unit == "lines":
                return set_context_answer(
                    _format_voice(level, _line_count_body(root, inventory, rel)),
                    f"How many lines are in {rel}?",
                )
            return rewritten(f"How many {count_unit} are in {rel}?")
        if prev_symbols:
            return clarify("which file do you mean?")
        if current_dir:
            return rewritten(f"How many {count_unit} are in {current_dir}?")
        return clarify("which file do you mean?")

    if _is_pronoun_call_site_question(raw_text):
        resolution = _resolve_pronoun_call_site(context, scan, inventory)
        if resolution.get("status") == "resolved":
            item = resolution["item"]
            target = str(item.get("qualname") or item["name"])
            query = {
                "function": target,
                "simple": str(item["name"]),
                "files": [str(item.get("rel") or "")],
            }
            answer = _call_site_answer(level, root, scan, query)
            return set_context_answer(answer, f"Where is {target} called?")
        if resolution.get("status") == "ambiguous":
            items = resolution.get("items") or []
            if context is not None:
                context["resolved_question"] = None
            shown = "; ".join(
                f"{item.get('qualname') or item.get('name')} in "
                f"{item.get('rel') or item.get('file')} at line {item.get('line')}"
                for item in items[:6]
            )
            extra = f", and {len(items) - 6} more" if len(items) > 6 else ""
            return _clarification_reply(
                level, f"which one do you mean: {shown}{extra}?"
            )
        return clarify("which function do you mean?")

    call_site = _call_site_question(raw_text, scan)
    if call_site is not None:
        answer = _call_site_answer(level, root, scan, call_site)
        return set_context_answer(answer, raw_text)

    if _is_argument_question(value):
        subject_name = _argument_subject_name(raw_text, value)
        matches = []
        if subject_name:
            short = subject_name.rsplit(".", 1)[-1]
            scoped_items = _scoped_symbols(inventory, files_current)
            if "." in subject_name:
                matches = [item for item in scoped_items
                           if (item.get("qualname") or "").casefold() == subject_name.casefold()]
            else:
                matches = [item for item in scoped_items if item.get("name") == short]
            if not matches:
                if files_current:
                    missing_text = (f"no function named {subject_name} was found in "
                                    f"{', '.join(files_current)}.")
                    resolved = f"What does {subject_name} take as arguments in {files_current[0]}?"
                else:
                    missing_text = (f"no function named {subject_name} was found in the "
                                    "repository Python files.")
                    resolved = f"What does {subject_name} take as arguments?"
                return set_context_answer(_format_voice(level, missing_text), resolved)
        else:
            matches = _question_symbols(scan, inventory, raw_text, files_current)
        non_classes = [item for item in matches if item.get("kind") != "class"]
        if non_classes:
            matches = non_classes
        if matches:
            if len(matches) > 1:
                name = subject_name or matches[0].get("name") or "symbol"
                pending_new = {
                    "intent": "arguments", "name": name, "question": raw_text,
                    "matches": [_copy_item(item) for item in matches],
                }
                if context is not None:
                    context["pending_choice"] = pending_new
                    context["resolved_question"] = None
                return _format_voice(level, _ambiguity_body(name, matches))
            item = matches[0]
            if item.get("kind") == "class":
                init_name = ((item.get("qualname") or item["name"]) + ".__init__").casefold()
                init_items = [candidate for candidate in _all_symbols(inventory)
                              if (candidate.get("qualname") or "").casefold() == init_name]
                if init_items:
                    item = init_items[0]
            qual = item.get("qualname") or item["name"]
            return set_context_answer(
                _format_voice(level, _arguments_body(item)),
                f"What does {qual} take as arguments?",
            )
        prev_symbols = (prev or {}).get("symbols") or []
        if len(prev_symbols) == 1:
            item = prev_symbols[0]
            if item.get("kind") == "class":
                init_name = ((item.get("qualname") or item["name"]) + ".__init__").casefold()
                init_items = [candidate for candidate in _all_symbols(inventory)
                              if (candidate.get("qualname") or "").casefold() == init_name]
                if init_items:
                    item = init_items[0]
            qual = item.get("qualname") or item["name"]
            return set_context_answer(
                _format_voice(level, _arguments_body(item)),
                f"What does {qual} take as arguments?",
            )
        if len(prev_symbols) > 1:
            name = prev_symbols[0].get("name") or "symbol"
            pending_new = {
                "intent": "arguments", "name": name, "question": raw_text,
                "matches": [_copy_item(item) for item in prev_symbols],
            }
            if context is not None:
                context["pending_choice"] = pending_new
                context["resolved_question"] = None
            return _format_voice(level, _ambiguity_body(name, prev_symbols))
        subject_file = None
        if len(files_current) == 1:
            subject_file = files_current[0]
        elif prev and not prev.get("symbols") and len(prev.get("files") or []) == 1:
            subject_file = prev["files"][0]
        question = (f"which function in {subject_file} do you mean?"
                    if subject_file else "which function do you mean?")
        return clarify(question)

    if _looks_like_choice_phrase(raw_text):
        return clarify("which function or file do you mean?")

    return_match = _RETURN_QUESTION_RE.search(raw_text)
    return_pronoun = bool(
        (return_match is not None
         and return_match.group("name").casefold() in _PRONOUN_SUBJECTS)
        or re.search(
            r"\bwhat\s+does\s+(?:the\s+)?(?:function|method|class|same\s+function|"
            r"same\s+method)\s+return\b", value)
        or re.search(r"\bwhat\s+does\s+(?:it|that|this|they)\s+return\b", value)
    )
    if return_pronoun:
        prev_symbols = (prev or {}).get("symbols") or []
        if len(prev_symbols) == 1:
            item = prev_symbols[0]
            qual = item.get("qualname") or item["name"]
            return set_context_answer(
                _format_voice(level, _return_body(item)),
                f"What does {qual} return?",
            )
        if len(prev_symbols) > 1:
            name = prev_symbols[0].get("name") or "symbol"
            pending_new = {
                "intent": "return", "name": name, "question": raw_text,
                "matches": [_copy_item(item) for item in prev_symbols],
            }
            if context is not None:
                context["pending_choice"] = pending_new
                context["resolved_question"] = None
            return _format_voice(level, _ambiguity_body(name, prev_symbols))
        subject_file = None
        if len(files_current) == 1:
            subject_file = files_current[0]
        elif prev and len(prev.get("files") or []) == 1 and not prev.get("symbols"):
            subject_file = prev["files"][0]
        question = (f"which function in {subject_file} do you mean?"
                    if subject_file else "which function do you mean?")
        return clarify(question)

    defined_match = re.search(
        r"\bwhere\s+(?:is|are)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_.]*)\s+defined\b",
        raw_text, re.I,
    )
    defined_pronoun = bool(
        (defined_match is not None
         and defined_match.group("name").casefold() in _PRONOUN_SUBJECTS)
        or re.search(
            r"\bwhere\s+(?:is|are)\s+(?:the\s+)?(?:same\s+)?(?:function|method|class)\s+defined\b",
            value)
        or re.search(r"\bdefinition\s+of\s+(?:it|that|this|the\s+function|the\s+method)\b", value)
    )
    if defined_pronoun:
        prev_symbols = (prev or {}).get("symbols") or []
        if len(prev_symbols) == 1:
            item = prev_symbols[0]
            qual = item.get("qualname") or item["name"]
            return set_context_answer(
                _format_voice(level, _symbol_body(item)),
                f"Where is {qual} defined?",
            )
        if len(prev_symbols) > 1:
            name = prev_symbols[0].get("name") or "symbol"
            pending_new = {
                "intent": "symbol", "name": name, "question": raw_text,
                "matches": [_copy_item(item) for item in prev_symbols],
            }
            if context is not None:
                context["pending_choice"] = pending_new
                context["resolved_question"] = None
            return _format_voice(level, _ambiguity_body(name, prev_symbols))
        subject_file = None
        if len(files_current) == 1:
            subject_file = files_current[0]
        elif prev and len(prev.get("files") or []) == 1 and not prev.get("symbols"):
            subject_file = prev["files"][0]
        question = (f"which function or class in {subject_file} do you mean?"
                    if subject_file else "which function or class do you mean?")
        return clarify(question)

    if re.search(
            r"\bwhat\s+(?:is|'s)\s+in\s+(?:it|that|this|them|the\s+file|the\s+directory|"
            r"the\s+folder)\b|\bwhat\s+does\s+(?:it|that|this|they)\s+contain\b",
            value):
        prev_symbols = (prev or {}).get("symbols") or []
        if prev and not prev_symbols and len(prev.get("files") or []) == 1:
            rel = prev["files"][0]
            return rewritten(f"What is in {rel}?")
        if prev and not prev_symbols and prev.get("dir"):
            return rewritten(f"What files are in {prev['dir']}?")
        if len(files_current) == 1:
            return rewritten(f"What is in {files_current[0]}?")
        return clarify("which file do you mean?")

    if re.search(
            r"\bwhat\s+(?:does|do)\s+(?:it|that|this|they|the\s+function|"
            r"the\s+method|the\s+file)\s+do\b|\bwhat\s+is\s+(?:it|that|this)\b",
            value):
        prev_symbols = (prev or {}).get("symbols") or []
        if len(prev_symbols) == 1:
            item = prev_symbols[0]
            qual = item.get("qualname") or item["name"]
            return set_context_answer(
                _format_voice(level, _symbol_body(item)),
                f"What is {qual}?",
            )
        if prev and not prev_symbols and len(prev.get("files") or []) == 1:
            rel = prev["files"][0]
            return set_context_answer(
                _format_voice(level, _file_description(root, rel, inventory.get(rel))),
                f"What is in {rel}?",
            )
        if len(files_current) == 1:
            rel = files_current[0]
            return set_context_answer(
                _format_voice(level, _file_description(root, rel, inventory.get(rel))),
                f"What is in {rel}?",
            )
        if prev and not prev_symbols and prev.get("dir"):
            return rewritten(f"What files are in {prev['dir']}?")
        return clarify("which file or function do you mean?")

    literal_matches = _literal_path_matches(raw_text, scan)
    consumed = [(item[0], item[1]) for item in literal_matches]
    mentions: list[str] = []
    missing: list[str] = []

    def add_mention(rel: str) -> None:
        if rel and rel not in mentions:
            mentions.append(rel)

    def add_missing(name: str) -> None:
        clean = str(name or "").strip().strip("\"'`")
        if clean and clean not in missing:
            missing.append(clean)

    for _start, _end, _kind, rel in literal_matches:
        add_mention(rel)
    for _token, rel in inside_tokens:
        if rel in file_set:
            add_mention(rel)
        elif rel in dir_set:
            continue
        else:
            base = rel.rsplit("/", 1)[-1]
            extension = base.rsplit(".", 1)[-1].lower() if "." in base else ""
            if extension in _KNOWN_FILE_EXTENSIONS:
                add_missing(rel)
    for match in _FILE_MENTION_RE.finditer(raw_text):
        start, end = match.span(1)
        if any(start < c_end and end > c_start for c_start, c_end in consumed):
            continue
        mention = _clean_path_token(match.group(1))
        if not mention:
            continue
        while mention.startswith("./"):
            mention = mention[2:]
        if mention.startswith("/") or mention == ".." or mention.startswith("../"):
            continue
        if ".." in mention.split("/"):
            normalized = posixpath.normpath(mention)
            if normalized in (".", "..") or normalized.startswith("../") or normalized.startswith("/"):
                continue
            mention = normalized
        rel = _match_repo_file(scan, mention)
        if rel:
            add_mention(rel)
            continue
        phrase, _phrase_start = _extend_missing_name(raw_text, start, end)
        if phrase != mention:
            rel = _match_repo_file(scan, phrase)
            if rel:
                add_mention(rel)
                continue
            add_missing(phrase)
        else:
            add_missing(mention)
    if missing:
        target = missing[0]
        body = f"the file {target} is missing from this repository."
        near = _near_file_matches(scan, target)
        if near:
            body += " Near matches: " + ", ".join(near) + "."
        return _format_voice(level, body)

    directory = _find_directory_scope(raw_text, scan, consumed)
    if directory is not None and not mentions:
        return _format_voice(level, _directory_answer(scan, inventory, directory, value, root))

    ambiguity = {}
    answer = _return_answer(level, raw_text, inventory, mentions, ambiguity=ambiguity)
    if answer is not None:
        if ambiguity and context is not None:
            context["pending_choice"] = ambiguity
            context["resolved_question"] = None
        return answer
    if mentions and re.search(
            r"\b(?:how many|count|number of)\b.*\b(?:lines?|loc)\b|\blines of code\b", value):
        parts = []
        for rel in mentions:
            info = inventory.get(rel)
            if info is not None:
                parts.append(f"{rel} has {info['lines']} lines.")
                continue
            body_text = _safe_text(root / rel)
            if body_text is None:
                parts.append(f"{rel} is binary or too large to read as text.")
            else:
                parts.append(f"{rel} has {len(body_text.splitlines())} lines.")
        return _format_voice(level, " ".join(parts))

    count = _count_answer(scan, inventory, value, root, mentions=mentions)
    if count is not None:
        return _format_voice(level, count)

    if not mentions and _EMPTY_FILE_QUESTION.search(value):
        empties = []
        for rel in files:
            try:
                info = (root / rel).lstat()
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode) and info.st_size == 0:
                empties.append(rel)
        if empties:
            if len(empties) == 1:
                return _format_voice(level, f"{empties[0]} is empty (0 bytes).")
            shown = ", ".join(empties[:MAX_LIST])
            if len(empties) > MAX_LIST:
                shown += f", +{len(empties) - MAX_LIST} more"
            return _format_voice(level, f"{len(empties)} empty file(s): {shown}.")
        return _format_voice(level, "no empty files were found in this repository.")

    if re.search(r"\b(?:test command|how (?:do|are|can) .*tests?.*run|how to run tests?)\b", value):
        command, note = _test_command(root)
        test_files = [rel for rel in files if _TEST_FILE_RE.search(rel)]
        if command:
            body = f"{note}: {command}. {len(test_files)} test file(s) in the repo."
        else:
            body = f"{note} {len(test_files)} test file(s) in the repo."
        return _format_voice(level, body)

    if mentions:
        direct_bodies = []
        for rel in mentions:
            suffix = Path(rel).suffix.lower()
            body = None
            if suffix == ".json":
                body = _json_body(raw_text, root, rel)
            elif suffix in (".md", ".markdown"):
                body = _markdown_body(raw_text, root, rel, value)
            if body is None:
                direct_bodies = []
                break
            direct_bodies.append(body)
        if direct_bodies and len(direct_bodies) == len(mentions):
            return _format_voice(level, _join_bodies(direct_bodies))
    elif re.search(r"\b(?:readme|heading|headings|section|sections|title|titles)\b", value):
        lookup = {Path(rel).name.casefold(): rel for rel in files if "/" not in rel}
        readme_rel = next(
            (lookup[wanted.casefold()] for wanted in _README_NAMES
             if wanted.casefold() in lookup), None,
        )
        if readme_rel:
            markdown = _markdown_answer(level, raw_text, root, readme_rel, value)
            if markdown is not None:
                return markdown

    ambiguity = {}
    symbol = _symbol_answer(level, raw_text, value, inventory, mentions, ambiguity=ambiguity)
    if symbol is not None:
        if ambiguity and context is not None:
            context["pending_choice"] = ambiguity
            context["resolved_question"] = None
        return symbol

    if mentions:
        bodies = []
        for rel in mentions:
            suffix = Path(rel).suffix.lower()
            body = None
            if suffix == ".json":
                body = _json_body(raw_text, root, rel)
            elif suffix in (".md", ".markdown"):
                body = _markdown_body(raw_text, root, rel, value)
            if body is None:
                body = _file_description(root, rel, inventory.get(rel))
            bodies.append(body)
        return _format_voice(level, _join_bodies(bodies))

    top_functions = [item for info in inventory.values() for item in info.get("top_functions", [])]
    classes = [item for info in inventory.values() for item in info.get("classes", [])]
    all_symbols = _all_symbols(inventory)

    if re.search(r"\b(?:list|show|what are|which|name)\b.*\bfunctions?\b", value) and not re.search(
            r"\b(?:where|defined|what does|explain|describe)\b", value):
        if not top_functions:
            return _format_voice(level, "no top-level Python functions were found in the scanned files.")
        shown = ", ".join(f"{item['rel']}: {item['name']} (line {item['line']})" for item in top_functions[:MAX_LIST])
        more = f", +{len(top_functions) - MAX_LIST} more" if len(top_functions) > MAX_LIST else ""
        return _format_voice(level, f"{len(top_functions)} top-level Python function(s): {shown}{more}.")
    if re.search(r"\b(?:list|show|what are|which|name)\b.*\bclasses?\b", value):
        if not classes:
            return _format_voice(level, "no top-level Python classes were found in the scanned files.")
        shown = ", ".join(f"{item['rel']}: {item['name']} (line {item['line']})" for item in classes[:MAX_LIST])
        more = f", +{len(classes) - MAX_LIST} more" if len(classes) > MAX_LIST else ""
        return _format_voice(level, f"{len(classes)} top-level Python class(es): {shown}{more}.")
    if (re.search(r"\b(?:which|what|list|show|name|tell)\b.*\btests?\b", value)
            and not re.search(r"\b(?:how many|count|number|command|run)\b", value)):
        test_items = [item for info in inventory.values() for item in info.get("test_functions", [])]
        if not test_items:
            return _format_voice(
                level, "no Python test functions starting with test_ were found in the scanned files."
            )
        shown = ", ".join(
            f"{item['rel']}: {item['name']} (line {item['line']})" for item in test_items[:MAX_LIST]
        )
        more = f", +{len(test_items) - MAX_LIST} more" if len(test_items) > MAX_LIST else ""
        return _format_voice(level, f"{len(test_items)} Python test function(s): {shown}{more}.")

    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", str(text or ""))
    symbol_hits = []
    raw_text = str(text or "")
    for item in all_symbols:
        qual = item.get("qualname") or item["name"]
        if "." in qual and re.search(
                r"(?<![A-Za-z0-9_])" + re.escape(qual) + r"(?![A-Za-z0-9_])", raw_text):
            if item not in symbol_hits:
                symbol_hits.append(item)
    for token in tokens:
        if token.casefold() in _STOP_SYMBOLS or len(token) < 2:
            continue
        for item in all_symbols:
            if item["name"] == token and item not in symbol_hits:
                symbol_hits.append(item)
    if symbol_hits and re.search(r"\b(?:where|defined|definition|find|what does|what is|explain|describe|which file)\b", value):
        item = symbol_hits[0]
        label = item.get("qualname") or item["name"]
        body = f"{label} is defined in {item['rel']} at line {item['line']}: {item['signature']}"
        if item.get("doc"):
            body += f" Doc: {item['doc']}"
        return _format_voice(level, body if body.endswith((".", "!", "?")) else body + ".")
    if re.search(r"\bwhere\s+(?:is|are)\b", value) and re.search(r"\bdefined\b", value):
        wanted = re.search(r"\bwhere\s+is\s+([A-Za-z_][A-Za-z0-9_]*)\s+defined\b", value)
        name = wanted.group(1) if wanted else "that symbol"
        if mentions:
            return _format_voice(
                level, f"no function, method, or class named '{name}' was found in {mentions[0]}."
            )
        return _format_voice(
            level, f"no function, method, or class named '{name}' was found in the repository Python files."
        )

    if re.search(r"\b(?:readme|what is this (?:repo|repository|project)|describe (?:this|the) (?:repo|repository|project)|what does this (?:repo|repository|project) do)\b", value):
        readme_rel = None
        lookup = {Path(rel).name.casefold(): rel for rel in files if "/" not in rel}
        for wanted in _README_NAMES:
            if wanted.casefold() in lookup:
                readme_rel = lookup[wanted.casefold()]
                break
        if readme_rel:
            text_body = _safe_text(root / readme_rel) or ""
            lines = text_body.splitlines()
            summary = ""
            for index, line in enumerate(lines):
                stripped = line.strip()
                if not stripped or stripped.startswith(("```", "~~~", "---", "===", "![", "[![", "<")):
                    continue
                if stripped.startswith("#"):
                    heading = stripped.lstrip("#").strip()
                    paragraph = ""
                    for follow in lines[index + 1:index + 12]:
                        candidate = follow.strip()
                        if not candidate:
                            if paragraph:
                                break
                            continue
                        if candidate.startswith("#"):
                            break
                        paragraph += (" " if paragraph else "") + candidate
                    summary = heading + (": " + _clip(paragraph, 160) if paragraph else "")
                else:
                    summary = _clip(stripped, 180)
                break
            body = f"{readme_rel} has {len(lines)} lines"
            if summary:
                body += f"; {summary.rstrip('.')}"
            body += f". The repo has {len(files)} file(s) in {len(dirs)} director(y/ies)."
            if scan["truncated"]:
                body += " The scan hit its file cap."
            body += _hidden_note(scan)
            return _format_voice(level, body)
        body = (f"no README file was found. The repo has {len(files)} file(s) in "
                f"{len(dirs)} director(y/ies).")
        if scan["truncated"]:
            body += " The scan hit its file cap."
        body += _hidden_note(scan)
        return _format_voice(level, body)

    if re.search(r"\b(?:what is the )?(?:repo|repository) name\b", value):
        return _format_voice(level, f"the repository name is {scan['name']} and its path is {root}.")

    if re.search(r"\b(?:files?|tree|structure|what is in (?:this|the) (?:repo|repository|project)|what(?:'s| is) in (?:this|the) (?:repo|repository|project))\b", value) or re.search(r"\b(?:list|show)\b", value):
        if re.search(r"\b(?:tree|structure|directories|folders)\b", value):
            dirs_shown = ", ".join(dirs[:MAX_LIST]) + (f", +{len(dirs) - MAX_LIST} more" if len(dirs) > MAX_LIST else "")
            body = (f"{len(files)} file(s) and {len(dirs)} director(y/ies)"
                    + (f"; directories: {dirs_shown}" if dirs_shown else "")
                    + ".")
        else:
            shown = ", ".join(files[:MAX_LIST])
            if len(files) > MAX_LIST:
                shown += f", +{len(files) - MAX_LIST} more"
            body = f"{len(files)} file(s): {shown}." if shown else "0 files were found."
        if scan["truncated"]:
            body += " The scan hit its file cap."
        body += _hidden_note(scan)
        return _format_voice(level, body)

    top_entries = [Path(rel).parts[0] + ("/" if len(Path(rel).parts) > 1 else "")
                   for rel in files]
    seen = []
    for entry in top_entries:
        if entry not in seen:
            seen.append(entry)
    shown = ", ".join(seen[:MAX_LIST])
    if len(seen) > MAX_LIST:
        shown += f", +{len(seen) - MAX_LIST} more"
    body = (f"{scan['name']} at {root} has {len(files)} file(s) and "
            f"{len(dirs)} director(y/ies). Top-level entries: {shown}.")
    if scan["truncated"]:
        body += " The scan hit its file cap."
    body += _hidden_note(scan)
    return _format_voice(level, body)
