"""Deterministic local level voices for chat small talk.

Each level has a distinct voice built from fixed local text. No external
service, network call, or third-party package is used.
"""
from __future__ import annotations

import re

from . import levels

_EMOTICON = re.compile(r"(?:\s*(?::3|:\)|:-\)|:D|;\)|<3|\^_\^|o_o|uwu|owo))+$", re.I)
_GREETING = re.compile(
    r"^(?:hello|hi|hey|hiya|howdy|yo|sup|good (?:morning|afternoon|evening))"
    r"(?: there)?(?: naroth)?$"
)
_THANKS = re.compile(
    r"^(?:thanks|thank you|thx|ty|cheers|appreciate it|thanks a lot|"
    r"thank you so much|thanks so much)(?: naroth)?$"
)
_IDENTITY = re.compile(
    r"^(?:who are you|who is naroth|what are you|what is naroth|"
    r"what's your name|whats your name|your name|introduce yourself|"
    r"tell me about yourself)(?: naroth)?$"
)
_CAPABILITY = re.compile(
    r"^(?:"
    r"what (?:can|do) (?:you|naroth) (?:do|currently do)(?: for me)?"
    r"|what can i do(?: for me)?"
    r"|what (?:are|is) (?:your|naroth's|naroth) (?:current )?(?:capabilities|skills|features)"
    r"|how can you help(?: me)?"
    r"|how do you work"
    r"|what is this"
    r"|help me understand what (?:you|naroth) (?:do|can do|does)"
    r"|help me understand your (?:current )?(?:capabilities|skills|features)"
    r"|tell me what (?:you|naroth) (?:do|can do)"
    r")(?: naroth)?$"
)
_FAREWELL = re.compile(r"^(?:bye|goodbye|see you|see ya|later|take care)(?: naroth)?$")
_CHECKIN = re.compile(
    r"^(?:how are you|how's it going|hows it going|how are things|"
    r"you ok|you okay|what's up|whats up)(?: naroth)?$"
)

_REPLIES = {
    "Simple": {
        "greeting": "Hello. Naroth is ready. Type /help or give me a task.",
        "thanks": "You're welcome. Send the next task when ready, or type /help.",
        "identity": "I'm Naroth, a local coding CLI. I run tasks in a copy and report the result. Type /help or give me a task.",
        "capability": "I run local coding tasks with tests and diffs. Type /help or give me a task.",
        "farewell": "Goodbye. Your repository stays unchanged unless you ask to apply. Type /help next time.",
        "checkin": "Ready. Give me a task or type /help.",
    },
    "Smart": {
        "greeting": "Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.",
        "thanks": "You're welcome! Happy to help. Send another task whenever you're ready, or type /help.",
        "identity": "I'm Naroth, your local coding helper. I make an isolated copy, run your tests, and show the diff. Type /help or give me a real task.",
        "capability": "I can run local coding tasks, explicit edit plans, narrow free-text repairs, tests, and diffs. Type /help or give me a real task.",
        "farewell": "Goodbye! Your checkout stays untouched unless you ask to apply a patch. Type /help when you return.",
        "checkin": "I'm doing well, thanks! Ready to help with a task or a /help command.",
    },
    "Super": {
        "greeting": "Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.",
        "thanks": "No problem. Send the next task my way whenever you're ready, or check /help.",
        "identity": "I'm Naroth, a local coding CLI with a narrow deterministic planner, isolated work copies, and real test runs. Type /help or hand me a task.",
        "capability": "I handle local coding tasks, explicit edit plans, narrow free-text repairs, tests, and diffs. Type /help or hand me a task.",
        "farewell": "See you around. Your repo stays as it is unless you opt in to apply. Type /help next time.",
        "checkin": "Running sharp and ready. What are we fixing next? Type /help if you want the menu.",
    },
    "Ultra": {
        "greeting": "Hello. Naroth is ready. State the task, or use /help for the available commands.",
        "thanks": "You're welcome. I'll be here when you're ready for the next task or a /help command.",
        "identity": "I'm Naroth, a local deterministic coding CLI. I work in an isolated copy, run configured tests, and report the diff. Use /help or state a concrete task.",
        "capability": "I support explicit edit plans, narrow evidence-backed free-text repairs, isolated test runs, and diffs. Use /help or state a concrete task.",
        "farewell": "Goodbye. The original checkout remains unchanged unless you explicitly apply a patch. Use /help when you return.",
        "checkin": "Steady and ready. Give me a concrete task or type /help.",
    },
    "MAX": {
        "greeting": "MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.",
        "thanks": "YOU'RE WELCOME. BRING THE NEXT TASK AND WE'LL GO FULL SEND AT MAX.",
        "identity": "I'M NAROTH AT MAX: A LOCAL DETERMINISTIC CODING CLI WITH ISOLATED COPIES, REAL TESTS, AND DIFFS. GIVE ME A REAL TASK.",
        "capability": "AT MAX I RUN LOCAL CODING TASKS, EXPLICIT PLANS, NARROW FREE-TEXT REPAIRS, TESTS, AND DIFFS. GIVE ME A REAL TASK.",
        "farewell": "GOODBYE. YOUR REPO STAYS SAFE UNLESS YOU ASK TO APPLY. MAX OUT. NEXT TASK WHEN READY.",
        "checkin": "MAX IS READY. FULL SEND. WHAT ARE WE BUILDING?",
    },
}


def _normalize(text: str) -> str:
    value = " ".join(str(text).strip().lower().split())
    value = value.replace(",", " ")
    value = " ".join(value.split())
    value = value.strip(" \t\r\n.!?,;:~")
    value = _EMOTICON.sub("", value).strip()
    value = value.strip(" \t\r\n.!?,;:~")
    return " ".join(value.split())


def classify_small_talk(text: str) -> str | None:
    """Return a small-talk category for a short social message, else None."""
    if not isinstance(text, str):
        return None
    value = _normalize(text)
    if not value:
        return None
    for category, pattern in (
        ("thanks", _THANKS),
        ("identity", _IDENTITY),
        ("capability", _CAPABILITY),
        ("farewell", _FAREWELL),
        ("checkin", _CHECKIN),
        ("greeting", _GREETING),
    ):
        if pattern.fullmatch(value):
            return category
    return None


def reply(text: str, level: str) -> str | None:
    """Return a deterministic in-character reply for small talk, else None."""
    category = classify_small_talk(text)
    if category is None:
        return None
    spec = levels.get_level(level)
    return _REPLIES[spec.name][category]
