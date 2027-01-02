"""Answer formatting for repository questions.

This module turns real scan and inventory results into short text bodies.
It uses only the Python standard library and Naroth code.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import shlex
import stat

from .repo_scan import (
    MAX_LIST, MAX_READ_BYTES, MAX_TOTAL_READ, _TEST_FILE_RE, _clip_line,
    _hidden_note, _requested_language, _safe_text, _all_symbols,
    _requested_symbol_matches, _scoped_symbols, _FILE_MENTION_RE,
    _literal_path_matches,
)

_VOICE_PREFIX = {
    "Simple": "Repo check: ",
    "Smart": "I checked the repo: ",
    "Super": "Dug through the repo: ",
    "Ultra": "Repository inspection: ",
    "MAX": "MAX INSPECTED THE REPO: ",
}
_RETURN_QUESTION_RE = re.compile(
    r"\bwhat\s+does\s+(?:the\s+)?(?:(?:function|method)\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)"
    r"\s+(?:in\s+[A-Za-z0-9_./-]+\s+)?return\b",
    re.I,
)
_SYMBOL_QUESTION = re.compile(
    r"\b(?:where|defined|definition|find|what does|what is|explain|describe|define|which file|is there)\b",
    re.I,
)
_PRONOUN_SUBJECTS = frozenset({
    "it", "its", "itself", "they", "them", "their", "that", "this", "one",
    "function", "method", "class", "file", "same",
})
_SYMBOL_CAPTURE_STOP = frozenset(
    "in for any the a of with to on at that this it and or named called "
    "function method class defined".split()
)
_RELATION_BOUNDARY_RE = re.compile(
    r"\b(?:for|with|using|by|about|in|at|to|from)\b", re.I,
)
_SYNTAX_SYMBOL_WORDS = frozenset(
    "any called named function method class defined there is a an the in for "
    "with using by about at to from do does what where which one it".split()
)
_SYMBOL_NOUNS = frozenset({"function", "method", "class"})
_GENERIC_ASK_NOUNS = _SYMBOL_NOUNS | frozenset({
    "code", "file", "repo", "repository", "project", "program", "script",
    "module", "thing",
})
_GENERIC_ASK_PRONOUNS = frozenset({
    "this", "that", "these", "those", "my", "your", "our", "his", "her",
    "its", "their", "one",
})
_PRIVATE_ASK = frozenset({
    "it", "its", "itself", "they", "them", "their", "that", "this", "one",
    "the function", "the method", "the class", "the file",
    "the same function", "the same method", "the same class",
})
_ARTICLE_NOUN_ASKS = frozenset({"the function", "the method", "the class"})
def _pick_asked_name(text: str) -> str | None:
    raw = " ".join(str(text or "").split()).strip().rstrip(" ?!.,")
    if not raw:
        return None
    if raw.casefold() in _PRIVATE_ASK and raw.casefold() not in _ARTICLE_NOUN_ASKS:
        return None
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", raw)
    if not tokens:
        return None
    index = 0
    if tokens[index].casefold() in ("the", "a", "an") and len(tokens) > 1:
        index += 1
    if (tokens[index].casefold() in _SYMBOL_NOUNS
            and len(tokens) > index + 1
            and tokens[index + 1].casefold() in _SYMBOL_NOUNS):
        return None
    if (tokens[index].casefold() in _SYMBOL_NOUNS
            and len(tokens) > index + 1):
        if any(tok.casefold() not in ("called", "named")
               for tok in tokens[index + 1:]):
            index += 1
    if (index < len(tokens)
            and tokens[index].casefold() in ("called", "named")
            and len(tokens) > index + 1):
        index += 1
    if (index < len(tokens) and tokens[index].casefold() in _SYMBOL_NOUNS
            and len(tokens) > index + 1):
        index += 1
    if index >= len(tokens):
        return None
    return tokens[index]
_ASK_REST_PATTERNS = (
    r"\b(?:define|describe|explain)\s+(?P<rest>[^?!.,]+)",
    r"\bwhat\s+does\s+(?P<rest>.+?)\s+(?:do|mean)\b",
    r"\bwhere\s+(?:is|are)\s+(?P<rest>.+?)\s+defined\b",
    r"\bwhich\s+file\s+defines?\s+(?P<rest>[^?!.,]+)",
    r"\bis\s+(?P<rest>.+?)\s+defined\b",
)
def _asked_generic_noun(raw_text: str) -> bool:
    text = str(raw_text or "")
    for pattern in _ASK_REST_PATTERNS:
        match = re.search(pattern, text, re.I)
        if match is None:
            continue
        rest = match.group("rest")
        if re.match(r"^\s*there(?:\s|$)", rest, re.I):
            continue
        tokens = [tok.casefold()
                  for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", rest)]
        if not tokens:
            return False
        if tokens[0] in _GENERIC_ASK_PRONOUNS:
            return True
        if all(tok in ("the", "a", "an") for tok in tokens):
            return True
        if (tokens[0] in ("the", "a", "an") and len(tokens) == 2
                and tokens[1] in _GENERIC_ASK_NOUNS):
            return True
        if len(tokens) == 1 and tokens[0] in _GENERIC_ASK_NOUNS:
            return True
        return False
    return False
def _asked_symbol_name(raw_text: str) -> str | None:
    text = str(raw_text or "")
    patterns = _ASK_REST_PATTERNS
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match is None:
            continue
        rest = match.group("rest")
        if re.match(r"^\s*there\s+\S", rest, re.I):
            continue
        name = _pick_asked_name(rest)
        if name is not None:
            return name
    for pattern in (
        r"\bwhich\s+(?:function|method|class)\s+is\s+(?:called|named)\s+"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)",
        r"\bwhat\s+is\s+(?:the\s+|a\s+|an\s+)?(?:function|method|class)\s+"
        r"(?:called|named)\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)",
    ):
        match = re.search(pattern, text, re.I)
        if match is not None:
            return match.group("name")
    return None
def _is_there_symbol_name(raw_text: str) -> str | None:
    match = re.search(r"\bis\s+there\s+(?P<rest>[^?!.,]+)", str(raw_text or ""), re.I)
    if match is None:
        return None
    rest = match.group("rest")
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", rest)
    if not tokens:
        return None
    index = 0
    determiner = ""
    if tokens[index].casefold() in ("a", "an", "any"):
        determiner = tokens[index].casefold()
        index += 1
    if index >= len(tokens):
        return None
    token = tokens[index].casefold()
    if token in ("called", "named") and len(tokens) > index + 1:
        if tokens[index + 1].casefold() in _SYMBOL_NOUNS:
            return None
        return tokens[index + 1]
    if token in _SYMBOL_NOUNS:
        if ("/" in rest and len(tokens) > index + 1
                and tokens[index + 1].casefold() in _SYMBOL_NOUNS):
            return None
        if (len(tokens) > index + 2
                and tokens[index + 1].casefold() in ("called", "named")):
            return tokens[index + 2]
        if len(tokens) > index + 1 and tokens[index + 1].casefold() in _SYMBOL_NOUNS:
            return tokens[index]
        return None
    if token in ("defined", "called", "named", "it", "its", "itself",
                 "they", "them", "their", "that", "this", "one", "there"):
        return None
    if determiner == "any" and token in _SYNTAX_SYMBOL_WORDS:
        return None
    return tokens[index]
def _explicit_symbol_names(raw_text: str) -> set[str]:
    names: set[str] = set()
    for name in (_asked_symbol_name(raw_text), _is_there_symbol_name(raw_text)):
        if name:
            names.add(name.casefold())
    for match in re.finditer(
            r"\b(?:function|method|class)\s+(?:called|named)\s+"
            r"([A-Za-z_][A-Za-z0-9_]*)", raw_text, re.I):
        names.add(match.group(1).casefold())
    return names
def _symbol_candidates(inventory: dict[str, dict], raw_text: str,
                       mentions=None) -> list[dict]:
    symbols = _scoped_symbols(inventory, mentions)
    explicit = _explicit_symbol_names(raw_text)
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
    tokens = [
        token for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", raw_text)
        if token.casefold() not in _SYNTAX_SYMBOL_WORDS
        or token.casefold() in explicit
    ]
    class_tokens = {
        item["name"] for item in symbols
        if item.get("kind") == "class" and item["name"] in tokens
    }
    for cls in sorted(class_tokens):
        hits = [
            item for item in symbols
            if (item.get("qualname") or "").startswith(cls + ".")
            and item["name"] in tokens
        ]
        if hits:
            return hits
    matches: list[dict] = []
    for token in tokens:
        if len(token) < 2 and token.casefold() not in explicit:
            continue
        for item in symbols:
            if item["name"] == token and item not in matches:
                matches.append(item)
    return matches
def _subject_symbol_candidates(inventory: dict[str, dict], raw_text: str,
                               mentions=None) -> list[dict]:
    boundary = _RELATION_BOUNDARY_RE.search(raw_text)
    if boundary is not None:
        subject_text = raw_text[:boundary.start()]
        matches = _symbol_candidates(inventory, subject_text, mentions)
        if matches:
            return matches
    return _symbol_candidates(inventory, raw_text, mentions)
def _mask_paths(text: str, scan: dict) -> str:
    spans = [(item[0], item[1]) for item in _literal_path_matches(text, scan)
             if item[2] == "file"]
    spans.extend(match.span(1) for match in _FILE_MENTION_RE.finditer(text))
    chars = list(text)
    for start, end in spans:
        for index in range(max(0, start), min(len(chars), end)):
            chars[index] = " "
    return "".join(chars)
_RUNTIME_LIMIT_RE = re.compile(
    r"\b(?:slow(?:er|est)?|fast(?:er|est)?|speed|performance|bottleneck|latency|"
    r"throughput|profiling)\b|\bat\s+runtime\b|\brun\s+time\b|"
    r"\bruntime\s+(?:speed|cost|performance|behavio(?:u)?r)\b|"
    r"\b(?:the\s+runtime\s+of|what\s+is\s+the\s+runtime|runtime\s+of)\b|"
    r"\bhow\s+long\b[^?]*\b(?:take|takes|taking|run|runs|running|execute|executes|executing)\b|"
    r"\b(?:take|takes|taking|run|runs|running|execute|executes|executing)\b[^?]*\bhow\s+long\b|"
    r"\bhow\s+many\s+seconds\b|\bhow\s+much\s+time\b|"
    r"\b(?:most|least|more|less)\s+memory\b|\bmemory\s+(?:use|used|usage|footprint|cost|consumption)\b|"
    r"\bhow\s+much\s+memory\b",
    re.I,
)
_RUNTIME_DEFINED_RE = re.compile(
    r"\bwhere\s+(?:is|are)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_.]*)\s+defined\b",
    re.I,
)
_RUNTIME_CONTEXT_RE = re.compile(
    r"\bat\s+runtime\b|\brun\s+time\b|"
    r"\bhow\s+(?:long|fast|slow|many\s+seconds|much\s+time|much\s+memory)\b|"
    r"\b(?:most|least|more|less)\s+memory\b|"
    r"\bmemory\s+(?:use|used|usage|footprint|cost|consumption)\b|"
    r"\bruntime\s+(?:speed|cost|performance|behavio(?:u)?r)\b|"
    r"\b(?:the\s+)?runtime\s+of\b|\bwhat\s+is\s+the\s+runtime\b|"
    r"\b(?:fast|slow)(?:er|est)?\s+than\b",
    re.I,
)
_RUNTIME_WORD_RE = re.compile(
    r"\b(?:slow(?:er|est)?|fast(?:er|est)?|speed|performance|bottleneck|"
    r"latency|throughput|profiling)\b",
    re.I,
)
_RUNTIME_MEASURE_RE = re.compile(
    r"\b(?:speed|performance|latency|throughput|profiling|runtime|time|"
    r"memory(?:\s+(?:use|usage|footprint|cost|consumption))?)\s+(?:of|for)\b"
    r"|\bhow\s+(?:fast|slow)\b|\b(?:fast|slow)(?:er|est)\s+than\b",
    re.I,
)
_RUNTIME_MODIFIER_RE = re.compile(
    r"^\s*(?:for|with|using|by|about|in|at|to|from)\s+"
    r"(?:(?:the|a|an)\s+)?"
    r"(?:slow(?:er|est)?|fast(?:er|est)?|speed|performance|bottleneck|"
    r"latency|throughput|profiling|runtime|memory)\s*[?!.,]*$",
    re.I,
)
def _runtime_refuses(scan: dict, inventory: dict[str, dict], raw_text: str) -> bool:
    runtime_text = _mask_paths(raw_text, scan)
    if not _RUNTIME_LIMIT_RE.search(runtime_text):
        return False
    if _RUNTIME_MEASURE_RE.search(runtime_text):
        return True
    defined = _RUNTIME_DEFINED_RE.search(runtime_text)
    if defined is not None:
        leftover = re.sub(
            r"\b" + re.escape(defined.group("name")) + r"\b", " ",
            runtime_text, flags=re.I,
        )
        if (not _RUNTIME_LIMIT_RE.search(leftover)
                and not _RUNTIME_MEASURE_RE.search(leftover)):
            return False
    if _RUNTIME_CONTEXT_RE.search(runtime_text):
        return True
    boundary = _RELATION_BOUNDARY_RE.search(runtime_text)
    if boundary is not None:
        subject_text = runtime_text[:boundary.start()]
        subject_symbols = _symbol_candidates(inventory, subject_text)
        if subject_symbols:
            modifier = runtime_text[boundary.start():]
            if (_RUNTIME_LIMIT_RE.search(modifier)
                    and not _RUNTIME_MODIFIER_RE.match(modifier)):
                return True
            names = {str(item.get("name") or "").casefold()
                     for item in subject_symbols}
            leftover = subject_text
            for name in sorted(names, key=len, reverse=True):
                leftover = re.sub(
                    r"\b" + re.escape(name) + r"\b", " ", leftover, flags=re.I,
                )
            return bool(_RUNTIME_LIMIT_RE.search(leftover))
    symbols = _symbol_candidates(inventory, runtime_text)
    names = {str(item.get("name") or "").casefold() for item in symbols}
    words = {m.group(0).casefold() for m in _RUNTIME_WORD_RE.finditer(runtime_text)}
    if not names or not words or not (names & words):
        return True
    leftover = raw_text
    for name in sorted(names & words, key=len, reverse=True):
        leftover = re.sub(r"\b" + re.escape(name) + r"\b", " ", leftover, flags=re.I)
    leftover = _mask_paths(leftover, scan)
    return bool(_RUNTIME_LIMIT_RE.search(leftover))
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
def _strip_voice_prefix(reply: str) -> str:
    text = str(reply or "").strip()
    for prefix in _VOICE_PREFIX.values():
        if text.startswith(prefix):
            return text[len(prefix) + 1:].strip()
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
def _copy_item(item: dict) -> dict:
    copied = {}
    for key, value in item.items():
        copied[key] = list(value) if isinstance(value, list) else value
    return copied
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
def _asked_symbol_kind(raw_text: str) -> str | None:
    match = re.search(
        r"\b(?:is|are)\s+there\s+(?:a|an|the)\s+(?P<kind>function|method|class)\b",
        str(raw_text or ""), re.I,
    )
    if match is not None:
        return match.group("kind").casefold()
    match = re.search(
        r"\b(?P<kind>function|method|class)\s+(?:named|called)\b",
        str(raw_text or ""), re.I,
    )
    if match is not None and re.search(r"\bis\s+there\b", str(raw_text or ""), re.I):
        return match.group("kind").casefold()
    return None
def _symbol_kind_fits(kind: str | None, requested: str) -> bool:
    actual = str(kind or "").casefold()
    if requested == "class":
        return actual == "class"
    return actual in ("function", "method")
def _symbol_answer(level: str, raw_text: str, value: str,
                   inventory: dict[str, dict], mentions,
                   ambiguity: dict | None = None):
    if not _SYMBOL_QUESTION.search(value):
        return None
    matches = _subject_symbol_candidates(inventory, raw_text, mentions)
    if not matches:
        name = None
        if re.search(r"\bwhere\s+(?:is|are)\b.*\bdefined\b", raw_text, re.I):
            name = _asked_symbol_name(raw_text)
        elif re.search(r"\bis\s+there\b.*\b(?:function|method|class)\b", raw_text, re.I):
            name = _is_there_symbol_name(raw_text)
        if name is not None and name.casefold() not in _PRONOUN_SUBJECTS:
            label = ", ".join(mentions) if mentions else "the repository Python files"
            return _format_voice(
                level,
                f"no function, method, or class named '{name}' was found in {label}.",
            )
        return None
    requested_kind = _asked_symbol_kind(raw_text)
    if requested_kind is not None:
        wanted = [item for item in matches
                  if _symbol_kind_fits(item.get("kind"), requested_kind)]
        if not wanted:
            item = matches[0]
            label = item.get("qualname") or item["name"]
            real = item.get("kind") or "symbol"
            return _format_voice(
                level,
                f"no {requested_kind} named '{label}' was found in the repository "
                f"Python files. '{label}' is a {real} in {item['rel']} at line "
                f"{item['line']}: {item['signature']}.",
            )
        matches = wanted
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
def _ambiguity_body(name: str, matches: list[dict]) -> str:
    shown = "; ".join(
        f"{item.get('qualname') or item['name']} in {item['rel']} at line {item['line']}"
        for item in matches[:6]
    )
    extra = f", and {len(matches) - 6} more" if len(matches) > 6 else ""
    return (f"the name {name} matches {len(matches)} symbols: {shown}{extra}. "
            "Which one do you mean?")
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
