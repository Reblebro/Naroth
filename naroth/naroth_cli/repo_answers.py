"""Read-only repository answers from real inspected files and counts.

This module uses only the Python standard library and Naroth code. It never
edits the repository and never calls an external model service.

Scanning, formatting, and question routing live in repo_scan.py,
repo_format.py, and this module. All public and private names stay importable
from here through re-exports.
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

from .repo_scan import (
    SKIP_DIRS, _VCS_DIRS, _MAX_HIDDEN_SKIPPED, MAX_FILES, MAX_READ_BYTES,
    MAX_TOTAL_READ, MAX_LIST, _TEST_FILE_RE, _FILE_MENTION_RE, _KNOWN_FILE_EXTENSIONS,
    _STOP_SYMBOLS, _LANGUAGES, _LANGUAGE_QUESTION, _clip, _clip_line, _safe_text,
    _count_skipped_hidden, scan_repo, _return_values, _extract_python,
    _python_inventory, _all_symbols, _hidden_note, _near_file_matches,
    _match_repo_file, _path_boundaries, _clean_path_token, _extract_path_tokens,
    _literal_path_matches, _PHRASE_STOP_WORDS, _extend_missing_name, _EXT_LANGUAGE,
    _requested_language, _find_directory_scope, _scoped_symbols,
    _requested_symbol_matches, _has_symbol
)
from .repo_format import (
    _VOICE_PREFIX, _format_voice, _clarification_reply, _line_count_body,
    _item_param_names, _arguments_body, _symbol_body, _return_body, _pending_answer,
    _resolved_for_pending, _ambiguity_body, _unresolved_call_text, _call_site_answer,
    _test_command, _file_description, _total_text_lines, _flatten_json, _json_body,
    _json_answer, _markdown_body, _markdown_answer, _count_answer, _join_bodies,
    _directory_answer
)

"""Read-only repository answers from real inspected files and counts.

This module uses only the Python standard library and Naroth code. It never
edits the repository and never calls an external model service.
"""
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
_README_NAMES = ("README.md", "README.txt", "README.rst", "README")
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
    r"\b(?:where|defined|definition|find|what does|what is|explain|describe|which file|is there)\b",
    re.I,
)
_CALL_SITE_NAME = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
_CALL_SITE_TARGET_STOP = frozenset(
    "a an the it its itself they them their that this these those one ones "
    "something anything everything nothing someone anyone me us you him her "
    "function functions method methods class classes file files module modules "
    "code thing things caller callers call calls called named being get gets "
    "here there repo repository project".split()
)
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
_DEAD_CODE_RE = re.compile(
    r"(?:\b(?:dead\s+code|never\s+(?:called|used)|not\s+(?:called|used)|"
    r"uncalled|(?:zero|no)\s+callers?|unused\s+(?:function|functions|method|"
    r"methods|code))\b|\bfunctions?\b[^?]*\bunused\b)",
    re.I,
)
_TEST_COVERAGE_RE = re.compile(
    r"\b(?:have\s+(?:no\s+)?tests?|has\s+(?:no\s+)?tests?|tested|"
    r"untested|test\s+coverage|coverage|covered\s+by\s+tests?|no\s+tests?)\b",
    re.I,
)
_RUNTIME_LIMIT_RE = re.compile(
    r"\b(?:slow(?:er|est)?|fast(?:er|est)?|speed|performance|bottleneck|latency|"
    r"throughput|profiling)\b|\bat\s+runtime\b|\brun\s+time\b|"
    r"\bruntime\s+(?:speed|cost|performance|behavio(?:u)?r)\b|"
    r"\b(?:the\s+runtime\s+of|what\s+is\s+the\s+runtime|runtime\s+of)\b|"
    r"\bhow\s+long\b[^?]*\b(?:take|takes|taking|run|runs|running|execute|executes|executing)\b|"
    r"\b(?:take|takes|taking|run|runs|running|execute|executes|executing)\b[^?]*\bhow\s+long\b|"
    r"\bhow\s+many\s+seconds\b|\bhow\s+much\s+time\b|"
    r"\b(?:most|least|more|less)\s+memory\b|\bmemory\s+(?:use|usage|footprint|cost|consumption)\b|"
    r"\bhow\s+much\s+memory\b",
    re.I,
)
_RUNTIME_STOP_ID = r"(?!(?:the|a|an|this|that|these|those|it|its|me|us|there|any|some|no|all|my|our|your)\b)"
_RUNTIME_LOOKUP_RE = re.compile(
    r"\bwhich\s+(?:file|files|module|function|method|class)\s+"
    r"(?:defines?|contains?|has|have|includes?|is|are)\s+"
    + _RUNTIME_STOP_ID + r"[A-Za-z_]"
    r"|\bwhat\s+does\s+" + _RUNTIME_STOP_ID
    + r"[A-Za-z_][A-Za-z0-9_.]*\s+(?:do|mean)\b"
    r"|\bwhere\s+(?:is|are)\s+" + _RUNTIME_STOP_ID
    + r"[A-Za-z_][A-Za-z0-9_.]*\s+defined\b"
    r"|\bis\s+" + _RUNTIME_STOP_ID + r"[A-Za-z_][A-Za-z0-9_.]*\s+defined\b"
    r"|\bis\s+there\s+(?:a|an|any)\s+" + _RUNTIME_STOP_ID
    + r"[A-Za-z_][A-Za-z0-9_.]*\b"
    r"|\bwhat\s+(?:is|are)\s+" + _RUNTIME_STOP_ID + r"[A-Za-z_][A-Za-z0-9_.]*\b"
    r"|\b(?:explain|describe|define)\s+" + _RUNTIME_STOP_ID
    + r"[A-Za-z_][A-Za-z0-9_.]*\b",
    re.I,
)
_DEAD_WORDS = frozenset(
    "dead unused never called uncalled zero callers caller clean delete remove "
    "refactor exists exist any has have present symbol symbols really actually "
    "exactly up there here still live no not used removed".split()
)
_TYPO_REPLACEMENTS = dict(
    pair.split(":") for pair in (
        "hwo:how hw:how howw:how meny:many manyy:many "
        "waht:what whta:what whatt:what wha:what "
        "wich:which whcih:which whihc:which whic:which "
        "wher:where whre:where whn:when wen:when whyy:why wy:why "
        "functons:functions fucntions:functions funcitons:functions "
        "funtions:functions fumctions:functions functios:functions "
        "funcions:functions functioms:functions functionss:functions "
        "functon:function funtion:function funciton:function "
        "fucntion:function funtcion:function fuction:function funcion:function "
        "arguements:arguments argumets:arguments argments:arguments "
        "agruments:arguments arguemnts:arguments argumnets:arguments "
        "arguemts:arguments arguement:argument argumet:argument arguemnt:argument "
        "paramters:parameters parmeters:parameters parametes:parameters "
        "parametres:parameters parametrs:parameters paramter:parameter "
        "retrun:return retruns:returns reutrn:return returne:return "
        "retunr:return retrn:return retun:return retur:return "
        "defiened:defined defind:defined defiend:defined defination:definition "
        "defned:defined definied:defined clases:classes clasess:classes "
        "classs:classes methdos:methods metods:methods mothods:methods "
        "mthods:methods liens:lines lnies:lines linese:lines lins:lines "
        "flie:file fiels:files fliles:files fils:files "
        "direcotry:directory directoy:directory directry:directory "
        "vlaue:value valu:value"
    ).split()
)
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
        if defined is None and re.search(r"\bis\s+there\b.*\b(?:function|method|class)\b", raw_text, re.I):
            defined = re.search(
                r"\bis\s+there\s+(?:a|an|any)\s+(?:(?:function|method|class)\s+)?"
                r"(?:(?:called|named)\s+)?(?P<name>[A-Za-z_][A-Za-z0-9_.]*)\b",
                raw_text, re.I,
            )
        if defined is not None:
            name = defined.group("name")
            if name.casefold() not in _PRONOUN_SUBJECTS:
                label = ", ".join(mentions) if mentions else "the repository Python files"
                return _format_voice(
                    level,
                    f"no function, method, or class named '{name}' was found in {label}.",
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
                if isinstance(scan, dict):
                    files_for_target = _question_files(scan, raw_text)
                    rel_target = _match_repo_file(scan, candidate)
                    if rel_target is None and len(files_for_target) == 1:
                        rel_target = files_for_target[0]
                    if rel_target:
                        return {
                            "file_target": rel_target,
                            "function": rel_target,
                            "simple": rel_target,
                            "files": [],
                        }
                    continue
                return {
                    "file_target": candidate,
                    "function": candidate,
                    "simple": candidate,
                    "files": [],
                }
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
def _files_for_scope(inventory: dict[str, dict], files_current,
                     current_dir) -> list[str]:
    if files_current:
        return list(files_current)
    if current_dir:
        prefix = str(current_dir).rstrip("/") + "/"
        return [rel for rel in inventory if rel.startswith(prefix)]
    return list(inventory)

def _callers_for_function(root: Path, scan: dict, item: dict) -> list[dict]:
    from . import symbol_graph
    qual = str(item.get("qualname") or item.get("name") or "")
    if not qual:
        return []
    rel = str(item.get("rel") or "")
    result = symbol_graph.repo_call_sites(
        root, qual, files=scan.get("files") or [],
        scope_files=[rel] if rel else None,
    )
    return list(result.get("callers") or [])

def _file_call_site_answer(level: str, root: Path, scan: dict,
                           inventory: dict[str, dict], rel: str) -> str:
    from . import symbol_graph
    info = inventory.get(rel)
    if info is None:
        text = _safe_text(root / rel)
        if text is None:
            return _format_voice(
                level,
                f"{rel} is binary or too large to read as text, so I cannot "
                f"report callers of its functions.",
            )
        info = _extract_python(rel, text)
    functions = list(info.get("functions") or [])
    if not functions:
        return _format_voice(
            level, f"no functions are defined in {rel}, so no file calls a function in it."
        )
    entries = []
    seen = set()
    for item in functions:
        name = str(item.get("name") or "")
        qual = str(item.get("qualname") or name)
        if not name:
            continue
        result = symbol_graph.repo_call_sites(
            root, qual, files=scan.get("files") or [], scope_files=[rel],
        )
        for caller in result.get("callers") or []:
            key = (
                str(caller.get("file") or ""), int(caller.get("line") or 0),
                str(caller.get("caller") or ""), str(caller.get("kind") or ""), name,
            )
            if key in seen:
                continue
            seen.add(key)
            entries.append((name, caller))
    if not entries:
        return _format_voice(
            level, f"no files call any function defined in {rel}."
        )
    entries.sort(key=lambda pair: (
        str(pair[1].get("file") or ""), int(pair[1].get("line") or 0),
        str(pair[1].get("caller") or ""), pair[0],
    ))
    module_label = Path(rel).stem
    parts = []
    for name, caller in entries:
        file_name = caller.get("file")
        line = caller.get("line")
        caller_name = caller.get("caller")
        kind = caller.get("kind")
        target_label = f"{module_label}.{name}"
        if kind == "direct call":
            action = f"calls {target_label}"
        elif kind == "reference-only use":
            action = f"uses {target_label} as a reference only"
        elif kind == "string-only use":
            action = f"uses {target_label} inside a string"
        else:
            action = f"has a {kind} of {target_label}"
        parts.append(
            f"{file_name} line {line} in {caller_name} {action} ({kind})"
        )
    shown = "; ".join(parts[:MAX_LIST])
    body = f"files that call {rel}: {shown}."
    if len(parts) > MAX_LIST:
        body += f" +{len(parts) - MAX_LIST} more."
    return _format_voice(level, body)

def _dead_code_answer(level: str, root: Path, scan: dict,
                      inventory: dict[str, dict], raw_text: str,
                      files_current, current_dir) -> str:
    scope_rels = _files_for_scope(inventory, files_current, current_dir)
    masked = _mask_paths(raw_text, scan)
    matched = _requested_symbol_matches(
        inventory, masked,
        scope_rels if (files_current or current_dir) else None,
    )
    requested = [item for item in matched
                 if str(item.get("kind") or "") in _FUNCTION_SYMBOL_KINDS]
    if requested:
        parts = []
        for item in requested[:MAX_LIST]:
            name = item.get("name") or "function"
            rel = item.get("rel") or "the repository"
            callers = _callers_for_function(root, scan, item)
            state = (
                f"has {len(callers)} caller(s), so it is not dead code" if callers
                else "has zero callers and is never called, so it is dead code"
            )
            parts.append(f"{name} in {rel} {state}")
        return _format_voice(level, "; ".join(parts) + ".")
    label = (scope_rels[0] if len(scope_rels) == 1 else
             current_dir or "the repository Python files")
    if matched:
        item = matched[0]
        return _format_voice(
            level, f"{item.get('name')} in {item.get('rel')} is a {item.get('kind')}, not a function."
        )
    missing = [
        token for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", masked)
        if len(token) > 1 and token.casefold() not in _STOP_SYMBOLS
        and token.casefold() not in _DEAD_WORDS
    ]
    if missing:
        return _format_voice(level, f"{missing[0]} is not defined in {label}.")
    functions = []
    for rel in scope_rels:
        info = inventory.get(rel)
        if info:
            functions.extend(info.get("functions") or [])
    if not functions:
        return _format_voice(level, f"no functions were found in {label}.")
    zero = [item for item in functions
            if not _callers_for_function(root, scan, item)]
    if not zero:
        return _format_voice(
            level, f"no function in {label} has zero callers; every function is called."
        )
    if len(zero) == 1:
        item = zero[0]
        return _format_voice(
            level,
            f"{item.get('name')} in {item.get('rel')} has zero callers and is never called.",
        )
    names = ", ".join(
        f"{item.get('name')} in {item.get('rel')}" for item in zero[:MAX_LIST]
    )
    return _format_voice(
        level, f"functions with zero callers: {names}. They are never called."
    )

def _test_coverage_answer(level: str, root: Path, scan: dict,
                          inventory: dict[str, dict], value: str,
                          files_current, current_dir) -> str:
    scope_rels = _files_for_scope(inventory, files_current, current_dir)
    negative = bool(re.search(
        r"\b(?:no\s+tests?|untested|not\s+tested|without\s+tests?|"
        r"never\s+tested|uncovered)\b", value,
    ))
    tested = []
    untested = []
    any_functions = False
    for rel in scope_rels:
        info = inventory.get(rel)
        if not info:
            continue
        for item in info.get("functions") or []:
            any_functions = True
            callers = _callers_for_function(root, scan, item)
            tested_here = any(
                _TEST_FILE_RE.search(str(caller.get("file") or ""))
                for caller in callers
            )
            (tested if tested_here else untested).append((rel, item))
    label = (scope_rels[0] if len(scope_rels) == 1 else
             current_dir or "the repository Python files")
    if not any_functions:
        return _format_voice(level, f"no functions were found in {label}.")

    def entry_names(entries):
        if len({rel for rel, _item in entries}) == 1:
            return ", ".join(
                str(item.get("name") or "") for _rel, item in entries[:MAX_LIST]
            )
        return ", ".join(
            f"{item.get('name')} in {rel}" for rel, item in entries[:MAX_LIST]
        )

    if negative:
        if not untested:
            return _format_voice(level, f"all functions in {label} have tests.")
        return _format_voice(
            level, f"functions in {label} with no tests: {entry_names(untested)}."
        )
    if tested:
        return _format_voice(
            level, f"functions in {label} with tests: {entry_names(tested)}."
        )
    return _format_voice(
        level,
        f"none of the functions in {label} have tests; "
        f"{entry_names(untested)} are not tested.",
    )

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
    if _DEAD_CODE_RE.search(value):
        return True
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
            inventory = _python_inventory(root, scan["files"])
            if (re.search(
                    r"\bwhat\s+does\s+(?:the\s+)?[A-Za-z_][A-Za-z0-9_.]*"
                    r"(?:\s+(?:function|method|class))?\s+(?:do|mean)\b",
                    raw, re.I)
                    and _requested_symbol_matches(inventory, raw, [])):
                return True
    if re.search(r"(?:^|\s)\.[A-Za-z0-9_][A-Za-z0-9_.-]*", raw):
        return True
    if _requested_language(value) is not None and re.search(r"\bfiles?\b", raw, re.I):
        return True
    return False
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

    runtime_text = _mask_paths(raw_text, scan)
    if _RUNTIME_LIMIT_RE.search(runtime_text):
        if context is not None:
            context["resolved_question"] = raw_text
        return _format_voice(
            level,
            "I cannot tell runtime speed or memory use without running or profiling the code.",
        )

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
        if call_site.get("file_target"):
            answer = _file_call_site_answer(
                level, root, scan, inventory, str(call_site["file_target"]),
            )
        else:
            answer = _call_site_answer(level, root, scan, call_site)
        return set_context_answer(answer, raw_text)

    if _DEAD_CODE_RE.search(value):
        answer = _dead_code_answer(
            level, root, scan, inventory, raw_text, files_current, current_dir,
        )
        return set_context_answer(answer, raw_text)

    if _TEST_COVERAGE_RE.search(value):
        answer = _test_coverage_answer(
            level, root, scan, inventory, value, files_current, current_dir,
        )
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
