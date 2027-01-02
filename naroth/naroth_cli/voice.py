"""Deterministic local level voices for chat small talk and chat replies.

Each level has a distinct voice built from fixed local text. No external
service, network call, or third-party package is used.
"""
from __future__ import annotations

import os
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
_HELP = re.compile(
    r"^(?:help|help me(?: please)?|please help(?: me)?|help naroth|i need help|"
    r"need help|can you help(?: me)?|help a bruh out)(?: naroth)?$"
)
_FAREWELL = re.compile(r"^(?:bye|goodbye|see you|see ya|later|take care)(?: naroth)?$")
_CHECKIN = re.compile(
    r"^(?:how are you|how's it going|hows it going|how are things|"
    r"you ok|you okay|what's up|whats up)(?: naroth)?$"
)
_ACK = re.compile(
    r"^(?:bruh|bro|dude|mate|wow|whoa|huh|hm+|hmm+|ok|okay|k|cool|nice|"
    r"alright|sure|yes|yeah|yep|no|nope|nah|whatever|lol|lmao|rofl)(?: naroth)?$"
)
_QUESTION = re.compile(
    r"^(?:(?:and|but|so|wait|um|uh|well|bruh|bro|dude)[ ,]+)*"
    r"(?:what|why|how|when|where|who|which|whose|is|are|am|was|were|do|does|did|"
    r"can|could|would|should|will|may|might|have|has)\b"
)
_TASK_VERBS = (
    r"fix|repair|correct|change|update|modify|edit|alter|adjust|replace|rename|"
    r"rewrite|refactor|implement|add|remove|delete|create|write|make|build|set|ensure|prevent|"
    r"avoid|allow|enable|disable|handle|support|move|copy|clean|simplify|improve|"
    r"patch|return|use|keep|stop|start|run|execute|apply|have|let|debug|test|"
    r"check|print|show|import|extract|guard|switch|swap"
)
_FILE_TOKEN = (
    r"[A-Za-z0-9_./\\-]+\.(?:py|pyw|js|jsx|ts|tsx|json|ya?ml|toml|ini|cfg|conf|"
    r"sh|bash|zsh|rb|go|rs|java|kt|kts|c|cc|cpp|cxx|h|hpp|cs|php|html?|css|scss|"
    r"sql|md|rst|xml|lock)\b"
)
_TASK_REQUEST = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)[,:\s]+)*"
    r"(?:" + _TASK_VERBS + r")\b",
    re.I,
)
_TASK_VERB_NAMES = frozenset(_TASK_VERBS.split("|"))
_RETURN_LEAD_VERBS = "|".join(sorted(_TASK_VERB_NAMES - {"return"}))
_REPAIR_VERBS = (
    r"fix|repair|patch|correct|update|change|modify|edit|adjust|replace|"
    r"rename|refactor"
)
_REPAIR_LEAD = re.compile(r"^(?:" + _REPAIR_VERBS + r")\b", re.I)
_CONTEXT_START = r"(?=(?:" + _TASK_VERBS + r"|can|could|would|will)\b)"
_TASK_PREFIX = re.compile(
    r"^(?:"
    r"(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)[,:\s]+"
    r"|(?:i\s+(?:need|want|would\s+like)\s+you\s+to|i\s+need\s+to|i\s+want\s+to)\s+"
    r"|(?:go(?:\s+and)?|just|quickly|kindly)\s+"
    r"|(?:can|could|would|will)\s+(?:you|u)(?:\s+please)?(?:\s+help\s+me(?:\s+to)?)?\s+"
    r"|(?:please\s+)?help\s+me(?:\s+to)?\s+"
    r"|(?:in|for|on|inside|within)\s+"
    r"(?:(?:the\s+)?(?:file|repo|repository|module|script|program)\s+)?"
    + _FILE_TOKEN + r"\s+(?:please\s+)?" + _CONTEXT_START +
    r"|" + _FILE_TOKEN + r"\s*(?:(?:[,;:–—-]\s*)?(?:please\s+)?)" + _CONTEXT_START +
    r"|(?:in|for|on|inside|within)\s+[^,;:?!\-–—]{1,120}\s*[,;:–—-]\s*"
    r")",
    re.I,
)
_CONTEXT_DESCRIPTION = re.compile(
    r"^(?:the|this|that|a|an|my|our)\s+[^,;?!]{0,60}?\b"
    r"(?:function|method|class|module|file|repo|repository|script|program|code|test)\b"
    r"\s+(?=(?:" + _TASK_VERBS + r")\b)",
    re.I,
)
_CLAUSE_PREFIX = re.compile(
    r"^(?!(?:" + _TASK_VERBS + r")\b)[^,;:?!–—]{1,120}\s*[,;:–—]\s*",
    re.I,
)
_FUNCTION_CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)(\s*)\(([^()\n]{0,120})\)")
_CODE_ARG = r"(?:[A-Za-z_][A-Za-z0-9_.\[\]]*|[-+]?\d+(?:\.\d+)?|\"[^\"\n]*\"|'[^'\n]*')"
_CODE_ARGS = re.compile(r"\s*" + _CODE_ARG + r"(?:\s*,\s*" + _CODE_ARG + r")*\s*\Z")
_QUOTED_ARG = re.compile(r"""(?:"[^"\n]*"|'[^'\n]*')""")
_ARTICLE_CALL_PREFIX = re.compile(
    r"(?:\b(?:a|an|the|some|my|our|your|his|her|their|its)\s+)$", re.I
)
_CREATIVE_STOP = (
    r"(?:for|to|that|which|of|in|on|with|using|and|or|from|by|about|at|into|"
    r"so|the|a|an)\b"
)
_CREATIVE_PROSE = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)[:,\s]+)*"
    r"(?:write|make|create|build|draw|paint|compose|tell)\s+"
    r"(?:(?:me|us)\s+)?"
    r"(?:(?:a|an|the|some|my|our|your|his|her|their)\s+)?"
    r"(?:(?!" + _CREATIVE_STOP + r")[A-Za-z][A-Za-z'-]*\s+){0,4}"
    r"(?!" + _CREATIVE_STOP + r")(?P<object>[A-Za-z][A-Za-z'-]*)",
    re.I,
)
_PLACEHOLDER_FUNCTION_NAMES = frozenset({
    "foo", "bar", "baz", "qux", "quux", "quuz", "corge", "grault", "garply",
    "waldo", "fred", "plugh", "xyzzy", "thud", "foobar", "fizz", "buzz",
    "func", "fn",
})
_AMBIGUOUS_CREATIVE_WORK_TERMS = frozenset({
    "script", "scripts", "program", "programs",
})
_USING_PHRASE = re.compile(r"\b(?:using|uses?)\b[^.;?!]*", re.I)
_CODE_LANGUAGE = (
    r"(?:python3?|javascript|typescript|node(?:\.js)?|js|ts|java|c\+\+|c#|go|"
    r"rust|ruby|php|perl|bash|shell|sql|database|databases|sqlite|"
    r"postgres(?:ql)?|mysql|redis|html|css|react|django|flask|fastapi|"
    r"numpy|pandas|pytest|unittest|git|docker|api|json|yaml|xml|regex|"
    r"kotlin|swift|scala|elixir|haskell|lua)"
)
_USING_CODE = re.compile(
    r"\busing\s+(?:a\s+|an\s+|the\s+)?" + _CODE_LANGUAGE + r"(?![A-Za-z0-9_])",
    re.I,
)
_HEAD_CODE_LANGUAGE = re.compile(
    r"\b" + _CODE_LANGUAGE + r"(?![A-Za-z0-9_])", re.I
)
_AFTER_WORK_CODE = re.compile(
    r"^\s*(?:(?:in|with|using)\s+(?:a\s+|an\s+|the\s+)?" + _CODE_LANGUAGE +
    r"|that\s+uses?\s+(?:a\s+|an\s+|the\s+)?" + _CODE_LANGUAGE +
    r")(?![A-Za-z0-9_])",
    re.I,
)
_PROSE_ARG_WORDS = frozenset({
    "please", "pls", "thanks", "thank", "you", "spring", "summer", "autumn",
    "winter", "book", "books", "sandwich", "sandwiches", "poem", "poems",
    "library", "shop", "store", "cake", "cookie", "song", "story", "letter",
    "message", "email", "note", "gift", "present", "about", "around", "without",
    "today", "tomorrow", "yesterday", "again", "soon",
})
_NON_CODE_CALL_NAMES = frozenset({
    "poem", "poems", "sandwich", "sandwiches", "story", "stories", "song",
    "songs", "book", "books", "letter", "letters", "cake", "cakes",
    "cookie", "cookies", "coffee", "tea", "lunch", "dinner", "breakfast",
    "essay", "essays", "novel", "novels", "haiku", "haikus", "verse",
    "verses", "lyric", "lyrics", "melody", "melodies", "tune", "tunes",
    "recipe", "recipes", "joke", "jokes", "speech", "speeches", "article",
    "articles", "report", "reports", "painting", "paintings", "drawing",
    "drawings", "movie", "movies", "film", "films", "chapter", "chapters",
    "paragraph", "paragraphs", "limerick", "limericks", "fable", "fables",
    "caption", "captions", "post", "posts", "note", "notes", "summary",
    "summaries", "menu", "menus", "kitchen", "kitchens", "room", "rooms",
})
_NON_CODE_PLAIN_WORDS = frozenset({
    "mom", "mum", "dad", "mother", "father", "sister", "brother", "friend",
    "teacher", "student", "office", "team", "server", "printer", "scanner",
    "website", "class", "copy", "update", "set", "change", "handle", "return",
    "car", "bike", "road", "menu", "answer", "kitchen", "room", "door",
    "house", "home", "garden", "yard", "table", "chair", "desk", "bed",
    "lamp", "light", "phone", "computer", "screen", "book", "books",
    "paper", "papers", "post", "posts", "note", "notes", "summary",
    "summaries", "window", "wall", "floor", "roof", "tree", "plant",
    "flower", "shirt", "dress", "shoe", "shoes", "coat", "hat", "food",
    "meal", "bread", "cake", "cookie", "letter", "card", "ticket",
    "bag", "box", "bottle", "cup", "plate", "spoon", "fork", "knife",
    "dog", "cat", "bird", "fish", "child", "children",
    "user", "users", "item", "items", "balance", "customer", "client",
    "guest", "patient", "driver", "worker", "manager", "boss", "player",
    "reader", "viewer", "buyer", "seller", "sender", "owner", "member",
    "person", "man", "woman", "boy", "girl", "kid", "baby", "animal",
    "pet", "oil", "tire", "tyre", "brake", "brakes", "engine", "battery",
    "bulb", "fuse", "pipe", "drain", "sink", "faucet", "toilet", "fridge",
    "oven", "stove", "heater", "boiler", "gutter", "mailbox", "fence",
    "gate", "lawn", "driveway", "garage", "paint", "wallpaper", "carpet",
    "weather", "wifi", "groceries",
    "curtain", "shelf", "cabinet", "drawer", "channel", "subject", "topic",
    "plan", "date", "time", "address", "route", "schedule", "order",
    "booking", "reservation", "appointment",
})
_CODE_SYNTAX = re.compile(
    r"""(?x)
    \b[A-Za-z_][A-Za-z0-9_]*\.(?i:py|pyw|js|jsx|ts|tsx|json|ya?ml|toml|ini|cfg|conf|
        sh|bash|zsh|rb|go|rs|java|kt|kts|c|cc|cpp|cxx|h|hpp|cs|php|html?|css|scss|
        sql|md|rst|xml|lock)\b
    |\b[A-Za-z_][A-Za-z0-9_]*_[A-Za-z0-9_]+\b
    |\b[a-z]+[A-Z][A-Za-z0-9]*\b
    |(?<![\w])(?:\d+|[A-Za-z])\s*(?:==|!=|<=|>=|[+\-*/%=<>])\s*(?:\d+|[A-Za-z])(?![\w])
    |->|=>|::|`[^`]+`
    """
)
_CODE_TERMS = re.compile(
    r"""(?ix)\b(?:
    function|functions|method|methods|module|modules|file|files|
    repo|repos|repository|repositories|code|codebase|unittest|pytest|
    bug|bugs|error|errors|exception|exceptions|traceback|stack\s+trace|import|imports|
    export|exports|variable|variables|argument|arguments|
    parameter|parameters|api|endpoint|endpoints|route|routes|database|databases|
    query|queries|sql|json|yaml|config|configuration|cli|git|commit|branch|patch|diff|
    refactor|debug|regex|parser|compiler|lint|docstring|script|scripts|program|
    programs|package|packages|framework|component|components|
    backend|frontend|algorithm|loop|array|dict|dictionary|syntax|snippet|
    readme|docs|documentation|logic|handler|handlers|helper|helpers|validation|schema|migration|
    migrations|socket|protocol|thread|callback|hook|plugin|template|render|stdout|
    stderr|localhost|http|https|url|uri|uuid|ast|xml|csv|directory|directories|
    folder|folders|filename|pathname|docstrings?|type\s+hints?|nameerror|typeerror|valueerror|keyerror|indexerror|attributeerror|importerror|zerodivisionerror|syntaxerror|division\s+by\s+zero|divide\s+by\s+zero|dividing\s+by\s+zero|zero\s+(?:divisor|division|denominator)|divisor|denominator
    )\b"""
)
_RETURN_CONTEXT = re.compile(
    r"""(?ix)
    \b(?:return|returns|returning|returned)\b\s+
    (?:
        (?:(?:the|a|an|its|their|our|my|your|some)\s+)?
        (?:[A-Za-z][A-Za-z'-]*\s+){0,3}[A-Za-z][A-Za-z0-9_]*\b
      | (?:true|false|none|null)\b
      | -?\d+(?:\.\d+)?\b
    )
    """
)
_CODE_CONTEXT = re.compile(
    r"\b(?:tests?|testing|tested|fails?|failing|failed|broken|breaks?|"
    r"asserts?|assertion|assertions?|passes|passing|passed)\b",
    re.I,
)
_TEST_TASK = re.compile(
    r"""(?ix)
    ^(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)[,:\s]+)*
    (?:add|write|create|implement|fix|update|remove|delete|repair|improve|run|
       start|execute|enable|disable|support|keep|ensure|make)\s+
    (?:(?:me|us)\s+)?
    (?:(?:a|an|the|some|my|our|your|his|her|their|its|all|new|missing|failing|
          broken|unit|integration|regression|more|better)\s+){0,5}
    (?:(?:python|javascript|typescript|js)\s+)?
    tests?\b
    """
)
_TOPIC_ABOUT = re.compile(r"\b(?:about|regarding)\b[^.;?!]*", re.I)
_TOPIC_WITH = re.compile(
    r"\bwith\b(?!\s+(?:(?:a|an|the)\s+)?" + _CODE_LANGUAGE +
    r"(?![A-Za-z0-9_]))"
    r"(?!\s+[+*/%-](?:\s|$))[^.;?!]*",
    re.I,
)
_NEGATED_TOPIC = re.compile(
    r",\s*(?:not|instead\s+of|rather\s+than)\b[^.;?!]*"
    r"|\b(?:instead\s+of|rather\s+than)\b[^.;?!]*"
    r"|\s+not\s+(?:the|a|an|my|our|your|their|his|her|its|some)\b[^.;?!]*",
    re.I,
)
_NEGATED_BARE_TOPIC = re.compile(
    r"\s+not\s+(?!(?:" + _TASK_VERBS +
    r"|fail(?:s|ing)?|crash(?:es|ing)?|break(?:s|ing)?|error(?:s)?)\b)"
    r"[A-Za-z_]\w*\b[^.;?!]*",
    re.I,
)
_WITHOUT_RESULT = re.compile(
    r"\b(?:work(?:s|ing)?|run(?:s|ning)?|pass(?:es|ing)?)\s+without\s+"
    r"(?:crash(?:ing|es)?|fail(?:ing|s|ed)?|break(?:ing|s)?|error(?:s)?)\b",
    re.I,
)
_PASS_TESTS_TASK = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)[:,\s]+)*"
    r"(?:" + _TASK_VERBS + r")\s+"
    r"(?!(?:the|a|an|some|my|our|your|his|her|their|its)\b)"
    r"[A-Za-z_][A-Za-z0-9_]*\s+"
    r"(?:pass(?:es|ing)?|work(?:s|ing)?)\s+"
    r"(?:with\s+)?(?:(?:the|all)\s+){0,2}tests?\b",
    re.I,
)
_SUBJECT_FUNCTION = re.compile(
    r"^(?:(?:the|this|that)\s+)?(?:function\s+|method\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s+"
    r"(?:function\s+|method\s+)?"
    r"(?:should|must|needs?\s+to|has\s+to|returns?|gives?|outputs?|"
    r"is\s+(?:wrong|broken|incorrect|buggy|faulty|not\s+working|not\s+right|"
    r"not\s+correct|not\s+adding|not\s+returning|failing|off)|"
    r"isn'?t\s+(?:working|right|correct|adding|returning)|"
    r"(?:does\s+not|doesn'?t)\s+(?:work|add|sum|return|handle|run)|"
    r"(?:gives?|returns?|outputs?)\s+(?:the\s+)?(?:wrong|bad|incorrect))\b",
    re.I,
)
_GENERIC_TARGET_NAMES = frozenset({
    "function", "functions", "method", "methods", "thing", "things", "stuff",
    "something", "anything", "everything", "nothing",
})
_SUBJECT_DEFECT = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|plz|pls|now|ok|okay|bruh|bro|dude)"
    r"[:,\s]+)*"
    r"(?:(?:the|this|that|my|our|your)\s+)?(?:function\s+|method\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s+"
    r"(?:function\s+|method\s+)?"
    r"(?:"
    r"is\s+(?:wrong|broken|incorrect|buggy|faulty|not\s+working|not\s+right|"
    r"not\s+correct|not\s+adding|not\s+summing|not\s+returning|failing|off)"
    r"|isn'?t\s+(?:working|right|correct|adding|returning)"
    r"|(?:does\s+not|doesn'?t)\s+(?:work|add|sum|return|handle|run)"
    r"|(?:gives?|returns?|outputs?)\s+(?:the\s+)?(?:wrong|bad|incorrect)"
    r"|(?:should|must|needs?\s+to)\s+use\b"
    r"|fails?\b"
    r")",
    re.I,
)
_WANT_SUBJECT_TASK = re.compile(
    r"^(?:please\s+|pls\s+|plz\s+)?"
    r"i\s+(?:really\s+)?(?:want|need|would\s+like|'d\s+like)\s+"
    r"(?:you\s+to\s+)?(?:(?:the|my|our|your|this|that)\s+)?"
    r"(?:(?:function|method)\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s+"
    r"(?:to\s+)?"
    r"(?:work|working|fixed|fix|corrected|correct|right|pass|passing|"
    r"succeed|return|returns|add|adding|sum|calculate|compute|produce|output|"
    r"give|handle|use)\b",
    re.I,
)
_BUG_REPORT_TASK = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|plz|pls|now|ok|okay|bruh|bro|dude)"
    r"[:,\s]+)*"
    r"(?:there'?s|there\s+is|there\s+are|i\s+(?:found|see|have|hit|got|noticed))\s+"
    r"(?:a\s+|an\s+|the\s+|some\s+)?"
    r"(?:(?:small|big|weird|new|real|little|nasty|strange)\s+)?"
    r"(?:bug|bugs|problem|problems|issue|issues|error|errors|defect|crash)"
    r"\s+(?:in|with|on|inside)\s+"
    r"(?:(?:the|my|our|your|this|that)\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\b",
    re.I,
)
_OPERATOR_SIGNAL = re.compile(
    r"(?:\b(?:use|uses|using|with|to|for|from|of|instead\s+of)\s+[+*/%](?=\s|$)"
    r"|\boperator\b|\b(?:plus|minus)\s+(?:sign|symbol|operator)\b)",
    re.I,
)
_MAKE_TEST_PASS = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|plz|pls|now|ok|okay|bruh|bro|dude)"
    r"[:,\s]+)*"
    r"(?:make|get|ensure|have|let|help|see|watch)\s+"
    r"(?:(?:the|my|our|your|this|that|a|an)\s+)?"
    r"(?:[A-Za-z_][A-Za-z0-9_.]*\s+){0,3}tests?\s+"
    r"(?:pass(?:es|ing)?|work(?:s|ing)?|succeed(?:s)?|go\s+green)\b",
    re.I,
)
_SUBJECT_OUTCOME_TASK = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)"
    r"[:,\s]+)*"
    r"(?:(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+)?)?"
    r"(?:make|have|let|get|help|keep|ensure)\s+"
    r"(?:(?:the|my|our|your|his|her|their|its|this|that)\s+)?"
    r"(?!(?:the|a|an|my|our|your|his|her|their|its|this|that)\b)"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s+"
    r"(?:"
    r"(?:work|works|working|pass|passes|passing|succeed|succeeds)\b"
    r"|(?:correct|right|valid|functional|proper|properly|correctly|faster|good)\b"
    r"|as\s+expected\b"
    r"|(?:handle|handles|sum|sums|add|adds|calculate|calculates|compute|computes"
    r"|produce|produces|output|outputs|give|gives|return|use|uses)\b"
    r"|to\s+(?:work|pass|succeed|return|add|sum|calculate|compute|produce|"
    r"output|give|use|handle)\b"
    r")",
    re.I,
)
_RETURN_SUBJECT = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)"
    r"[:,\s]+)*"
    r"(?:" + _RETURN_LEAD_VERBS + r")\s+"
    r"(?:(?P<article>the|a|an|my|our|your|his|her|their|its|some)\s+)?"
    r"(?P<subject>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\b",
    re.I,
)
_BARE_REPAIR_TASK = re.compile(
    r"^(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)"
    r"[:,\s]+)*"
    r"(?:" + _REPAIR_VERBS + r")\s+"
    r"(?:(?P<article>the|a|an|my|our|your|his|her|their|its|some)\s+)?"
    r"(?P<target>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)"
    r"(?:'s)?\b"
    r"(?:\s*\(\s*\))?(?:\s+.*|[.!?]?)$",
    re.I,
)
_OPERATOR_TARGET = re.compile(
    r"\b(?:in|inside|on|for)\s+"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s*\(?\s*\)?\s*[.!?]?$",
    re.I,
)
_BARE_PROSE_TARGETS = frozenset({
    "a", "an", "the", "me", "us", "you", "it", "this", "that", "them", "him",
    "her", "these", "those", "my", "our", "your", "his", "their", "some",
    "everything", "nothing", "something", "anything", "everybody", "nobody",
    "somebody", "anybody", "everyone", "someone", "anyone", "myself",
    "yourself", "itself", "ourselves", "themselves",
})

_REPLIES = {
    "Simple": {
        "greeting": "Hello. Naroth is ready. Type /help or give me a task.",
        "thanks": "You're welcome. Send the next task when ready, or type /help.",
        "identity": "I'm Naroth, a local coding CLI. I run tasks in a copy and report the result. Type /help or give me a task.",
        "capability": "I run local coding tasks with tests and diffs. Type /help or give me a task.",
        "farewell": "Goodbye. Your repository stays unchanged unless you ask to apply. Type /help next time.",
        "checkin": "Ready. Give me a task or type /help.",
        "help": "Tell me a task in one line, or type /help for commands. Use /level to change my voice.",
        "ack": "Hello. Naroth is here. Give me a task or type /help.",
        "question": "I don't know that from the repo or a real run, and I won't guess.",
        "unclear": "I did not catch a task. Tell me what to fix in a repo, or type /help.",
    },
    "Smart": {
        "greeting": "Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.",
        "thanks": "You're welcome! Happy to help. Send another task whenever you're ready, or type /help.",
        "identity": "I'm Naroth, your local coding helper. I make an isolated copy, run your tests, and show the diff. Type /help or give me a real task.",
        "capability": "I can run local coding tasks, explicit edit plans, narrow free-text repairs, tests, and diffs. Type /help or give me a real task.",
        "farewell": "Goodbye! Your checkout stays untouched unless you ask to apply a patch. Type /help when you return.",
        "checkin": "I'm doing well, thanks! Ready to help with a task or a /help command.",
        "help": "Happy to help! Describe the code fix you want, or type /help for the command list. /level changes my voice.",
        "ack": "Hey, I hear you! Give me a task when ready, or type /help for commands.",
        "question": "I can't answer that from the repo or a real run, and I won't guess.",
        "unclear": "I'm not sure what you want yet. Tell me what to fix, or type /help and I'll show the commands.",
    },
    "Super": {
        "greeting": "Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.",
        "thanks": "No problem. Send the next task my way whenever you're ready, or check /help.",
        "identity": "I'm Naroth, a local coding CLI with a narrow deterministic planner, isolated work copies, and real test runs. Type /help or hand me a task.",
        "capability": "I handle local coding tasks, explicit edit plans, narrow free-text repairs, tests, and diffs. Type /help or hand me a task.",
        "farewell": "See you around. Your repo stays as it is unless you opt in to apply. Type /help next time.",
        "checkin": "Running sharp and ready. What are we fixing next? Type /help if you want the menu.",
        "help": "Tell me the fix and I'll dig in. Hit /help for commands, or /level to switch my voice.",
        "ack": "Yo, I'm here. What are we fixing? Hit /help if you want the menu.",
        "question": "No repo fact or real run backs that up, so I won't guess.",
        "unclear": "That didn't land as a task. Give me the fix in one line, or hit /help for commands.",
    },
    "Ultra": {
        "greeting": "Hello. Naroth is ready. State the task, or use /help for the available commands.",
        "thanks": "You're welcome. I'll be here when you're ready for the next task or a /help command.",
        "identity": "I'm Naroth, a local deterministic coding CLI. I work in an isolated copy, run configured tests, and report the diff. Use /help or state a concrete task.",
        "capability": "I support explicit edit plans, narrow evidence-backed free-text repairs, isolated test runs, and diffs. Use /help or state a concrete task.",
        "farewell": "Goodbye. The original checkout remains unchanged unless you explicitly apply a patch. Use /help when you return.",
        "checkin": "Steady and ready. Give me a concrete task or type /help.",
        "help": "State the code task in one line. Use /help for commands, or /level to change the voice.",
        "ack": "I heard you. State the task when ready, or use /help for the command list.",
        "question": "That is outside the repo and real runs; I have no facts, so I will not guess.",
        "unclear": "I could not parse that as a task. State the fix you want, or use /help for commands.",
    },
    "MAX": {
        "greeting": "MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.",
        "thanks": "YOU'RE WELCOME. BRING THE NEXT TASK AND WE'LL GO FULL SEND AT MAX.",
        "identity": "I'M NAROTH AT MAX: A LOCAL DETERMINISTIC CODING CLI WITH ISOLATED COPIES, REAL TESTS, AND DIFFS. GIVE ME A REAL TASK.",
        "capability": "AT MAX I RUN LOCAL CODING TASKS, EXPLICIT PLANS, NARROW FREE-TEXT REPAIRS, TESTS, AND DIFFS. GIVE ME A REAL TASK.",
        "farewell": "GOODBYE. YOUR REPO STAYS SAFE UNLESS YOU ASK TO APPLY. MAX OUT. NEXT TASK WHEN READY.",
        "checkin": "MAX IS READY. FULL SEND. WHAT ARE WE BUILDING?",
        "help": "MAX IS READY TO HELP. GIVE MAX THE CODE TASK OR TYPE /HELP FOR COMMANDS. /LEVEL CHANGES THE VOICE.",
        "ack": "MAX HEARD YOU. GIVE MAX THE TASK OR TYPE /HELP FOR COMMANDS.",
        "question": "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.",
        "unclear": "MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.",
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
    """Return a conversational category for social or non-task input, else None."""
    if not isinstance(text, str):
        return None
    value = _normalize(text)
    if not value:
        return None
    for category, pattern in (
        ("thanks", _THANKS),
        ("identity", _IDENTITY),
        ("capability", _CAPABILITY),
        ("help", _HELP),
        ("farewell", _FAREWELL),
        ("checkin", _CHECKIN),
        ("greeting", _GREETING),
        ("ack", _ACK),
    ):
        if pattern.fullmatch(value):
            return category
    if str(text).strip().endswith("?") or _QUESTION.match(value):
        return "question"
    return None


def _split_task_prefixes(value: str) -> tuple[str, str]:
    """Return the leading context and the remaining task clause."""
    current = value
    context_parts = []
    for _ in range(8):
        match = _TASK_PREFIX.match(current)
        if match is None or match.end() == 0:
            match = _CONTEXT_DESCRIPTION.match(current)
        if match is None or match.end() == 0:
            match = _CLAUSE_PREFIX.match(current)
        if match is None or match.end() == 0:
            break
        context_parts.append(current[:match.end()])
        current = current[match.end():].lstrip()
        if not current:
            break
    return " ".join(context_parts), current


def _strip_task_prefixes(value: str) -> str:
    """Remove greeting, polite request, and leading context wrappers."""
    return _split_task_prefixes(value)[1]


def _is_code_shaped(name: str) -> bool:
    """Return True for identifier shapes with dots, underscores, digits, or camelCase."""
    if not name:
        return False
    base = name.rsplit(".", 1)[-1]
    if not base:
        return False
    if "." in name or "_" in base:
        return True
    if any(char.isdigit() for char in base):
        return True
    return bool(re.search(r"[a-z][A-Z]", base))


def _is_placeholder_name(name: str) -> bool:
    """Return True for common placeholder function names such as foo."""
    return name.casefold() in _PLACEHOLDER_FUNCTION_NAMES


def _is_prose_word(name: str) -> bool:
    """Return True for words that read as prose objects or actors."""
    folded = name.casefold()
    return (
        folded in _BARE_PROSE_TARGETS
        or folded in _NON_CODE_PLAIN_WORDS
        or folded in _NON_CODE_CALL_NAMES
        or folded in _PROSE_ARG_WORDS
    )


def _looks_like_code_name(name: str) -> bool:
    """Return True when a word is code-shaped, a placeholder, a code term, or a task verb."""
    if _is_code_shaped(name) or _is_placeholder_name(name):
        return True
    folded = name.casefold()
    return folded in _TASK_VERB_NAMES or bool(_CODE_TERMS.search(folded))


def _has_code_context(text: str) -> bool:
    """Return True when text has code terms, syntax, or test wording."""
    return bool(
        _CODE_SYNTAX.search(text)
        or _CODE_TERMS.search(text)
        or _TEST_TASK.search(text)
        or _CODE_CONTEXT.search(text)
    )


def _has_code_call(text: str) -> bool:
    """Return True for a code-shaped call, not a prose parenthetical."""
    creative = _CREATIVE_PROSE.match(text)
    for match in _FUNCTION_CALL.finditer(text):
        name = match.group(1)
        args = match.group(3).strip()
        prefix = text[:match.start()]
        if name.casefold() in _NON_CODE_CALL_NAMES:
            continue
        if _ARTICLE_CALL_PREFIX.search(prefix) and not _looks_like_code_name(name):
            if not (_REPAIR_LEAD.match(text) and not _is_prose_word(name)):
                continue
        if (creative and not _looks_like_code_name(name)
                and not _has_code_context(text) and not _RETURN_CONTEXT.search(text)
                and not _REPAIR_LEAD.match(text)):
            continue
        code_call = bool(
            _looks_like_code_name(name) or _has_code_context(text)
            or _RETURN_CONTEXT.search(text) or _REPAIR_LEAD.match(text)
        )
        if not args:
            if code_call:
                return True
            continue
        if not _CODE_ARGS.fullmatch(args):
            continue
        if _QUOTED_ARG.fullmatch(args):
            if code_call:
                return True
            continue
        tokens = [part.strip() for part in args.split(",")]
        if all(token.casefold() in _PROSE_ARG_WORDS for token in tokens):
            continue
        if len(tokens) > 1:
            if code_call:
                return True
            continue
        if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", tokens[0]):
            if code_call:
                return True
            continue
        if (_looks_like_code_name(name) or _has_code_context(text)
                or _RETURN_CONTEXT.search(text)):
            return True
    return False


def _has_return_signal(text: str) -> bool:
    """Return True for return-value wording about a code subject."""
    if _RETURN_CONTEXT.search(text) is None:
        return False
    match = _RETURN_SUBJECT.match(text)
    if match is None:
        return False
    subject = match.group("subject")
    if match.group("article"):
        if _is_code_shaped(subject) or _is_placeholder_name(subject):
            return True
        if subject.casefold() in _TASK_VERB_NAMES or _is_prose_word(subject):
            return False
        return True
    if _looks_like_code_name(subject):
        return True
    if _is_prose_word(subject):
        return False
    return True


def _has_coding_signal(text: str) -> bool:
    """Return True when the task clause contains code syntax or software context."""
    focus = _TOPIC_ABOUT.sub(" ", text)
    focus = _TOPIC_WITH.sub(" ", focus)
    code_focus = _NEGATED_TOPIC.sub(" ", focus)
    code_focus = _NEGATED_BARE_TOPIC.sub(" ", code_focus)
    if _has_return_signal(focus):
        return True
    if _WITHOUT_RESULT.search(code_focus):
        outcome = _SUBJECT_OUTCOME_TASK.match(code_focus)
        if outcome is None or not _is_prose_word(outcome.group("name")):
            return True
    if _TEST_TASK.search(text) or _PASS_TESTS_TASK.search(text):
        return True
    if _MAKE_TEST_PASS.search(text):
        return True
    if _OPERATOR_SIGNAL.search(code_focus):
        return True
    if _has_code_call(code_focus) or _CODE_SYNTAX.search(code_focus):
        return True
    if _CODE_TERMS.search(code_focus):
        verb_match = re.match(
            r"\s*(?:(?:hey|hi|hello|yo|naroth|please|pls|now|ok|okay|bruh|bro|dude)[,:\s]+)*([A-Za-z_]\w*)\b",
            code_focus, re.I,
        )
        if verb_match:
            leading = verb_match.group(1).casefold()
            terms = list(_CODE_TERMS.finditer(code_focus))
            if (leading in _TASK_VERB_NAMES and _CODE_TERMS.fullmatch(leading)
                    and len(terms) == 1 and terms[0].group(0).casefold() == leading):
                rest_words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", code_focus[verb_match.end():])
                skip_words = {"the", "a", "an", "my", "our", "your", "his", "her", "their", "its", "some", "to", "and", "or", "for", "of", "in", "on", "with"}
                if any(_is_prose_word(word) for word in rest_words if word.casefold() not in skip_words):
                    return False
        creative = _CREATIVE_PROSE.match(code_focus)
        if creative:
            head = creative.group("object").split()[-1]
            if not _looks_like_code_name(head):
                return False
            if head.casefold() in _AMBIGUOUS_CREATIVE_WORK_TERMS:
                if _USING_CODE.search(code_focus):
                    return True
                if _HEAD_CODE_LANGUAGE.search(creative.group(0)):
                    return True
                rest = code_focus[creative.end():]
                if _AFTER_WORK_CODE.match(rest):
                    return True
                rest = _USING_PHRASE.sub(" ", rest)
                if re.search(
                    r"\bthat\s+(?:adds?|subtracts?|multiplies?|divides?|sums?|counts?|"
                    r"calculates?|computes?|averages?|sorts?|filters?|searches?|finds?|"
                    r"converts?|parses?|validates?|formats?|prints?|returns?|reads?|writes?)\b",
                    rest, re.I,
                ):
                    return True
                if not _CODE_TERMS.search(rest):
                    return False
        return True
    return False


def is_task_request(text: str) -> bool:
    """Return True only for a clear imperative coding task."""
    if not isinstance(text, str):
        return False
    value = text.strip()
    if not value:
        return False
    if len(re.findall(r"[a-z0-9]+", value, re.I)) < 2:
        return False
    category = classify_small_talk(value)
    if category is not None and category != "question":
        return False
    task_text = _strip_task_prefixes(value)
    if not task_text:
        return False
    descriptive = _SUBJECT_FUNCTION.match(task_text)
    if descriptive is not None:
        name = descriptive.group("name")
        if _has_coding_signal(task_text):
            return True
        if not _is_prose_word(name) and name.casefold() not in _GENERIC_TARGET_NAMES:
            return True
    defect = _SUBJECT_DEFECT.match(task_text)
    if defect is not None:
        name = defect.group("name")
        if not _is_prose_word(name) and name.casefold() not in _GENERIC_TARGET_NAMES:
            return True
    want = _WANT_SUBJECT_TASK.match(task_text)
    if want is not None:
        name = want.group("name")
        if not _is_prose_word(name) and name.casefold() not in _GENERIC_TARGET_NAMES:
            return True
    bug = _BUG_REPORT_TASK.match(task_text)
    if bug is not None:
        name = bug.group("name")
        if _looks_like_code_name(name) and not _is_prose_word(name):
            return True
    outcome = _SUBJECT_OUTCOME_TASK.match(task_text)
    if outcome is not None:
        name = outcome.group("name")
        if not _is_prose_word(name) and name.casefold() not in _GENERIC_TARGET_NAMES:
            return True
    if not _TASK_REQUEST.match(task_text) and _MAKE_TEST_PASS.match(task_text) is None:
        return False
    if _has_coding_signal(task_text):
        return True
    match = _BARE_REPAIR_TASK.match(task_text)
    if match is None:
        return False
    if match.group("article"):
        target = match.group("target")
        if _is_code_shaped(target) or _is_placeholder_name(target):
            return True
        if target.casefold() in _TASK_VERB_NAMES or _is_prose_word(target):
            return False
        return match.group("article").casefold() in {"the", "a", "an"}
    return match.group("target").casefold() not in _BARE_PROSE_TARGETS


def candidate_target_name(text: str) -> str | None:
    """Return the single identifier a short repair or return prompt targets."""
    if not isinstance(text, str) or not text.strip():
        return None
    task_text = _strip_task_prefixes(text.strip())
    if not task_text:
        return None
    descriptive = _SUBJECT_FUNCTION.match(task_text)
    if descriptive is not None:
        return descriptive.group("name").rsplit(".", 1)[-1]
    defect = _SUBJECT_DEFECT.match(task_text)
    if defect is not None:
        return defect.group("name").rsplit(".", 1)[-1]
    want = _WANT_SUBJECT_TASK.match(task_text)
    if want is not None:
        return want.group("name").rsplit(".", 1)[-1]
    bug = _BUG_REPORT_TASK.match(task_text)
    if bug is not None:
        return bug.group("name").rsplit(".", 1)[-1]
    outcome = _SUBJECT_OUTCOME_TASK.match(task_text)
    if outcome is not None:
        return outcome.group("name").rsplit(".", 1)[-1]
    if not _TASK_REQUEST.match(task_text):
        return None
    match = _BARE_REPAIR_TASK.match(task_text)
    if match is not None:
        return match.group("target").rsplit(".", 1)[-1]
    match = _RETURN_SUBJECT.match(task_text)
    if match is not None:
        return match.group("subject").rsplit(".", 1)[-1]
    match = _FUNCTION_CALL.search(task_text)
    if match is not None:
        return match.group(1)
    match = _OPERATOR_TARGET.search(task_text)
    if match is not None:
        return match.group("name").rsplit(".", 1)[-1]
    return None


def reply(text: str, level: str) -> str | None:
    """Return a deterministic in-character reply for any non-empty chat input."""
    if not isinstance(text, str) or not text.strip():
        return None
    category = classify_small_talk(text) or "unclear"
    spec = levels.get_level(level)
    return _REPLIES[spec.name][category]


def general_question_reply(level: str) -> str:
    """Return one clear line for a general question Naroth cannot answer."""
    spec = levels.get_level(level)
    return _REPLIES[spec.name]["question"]


def config_required_reply(level: str, path) -> str:
    """Return one level-voice line that a task needs a usable config at path."""
    spec = levels.get_level(level)
    templates = {
        "Simple": "This task needs a usable .naroth.json, but it is missing at {path}. Add one at the repo root and try again.",
        "Smart": "I can't run that task without a usable .naroth.json, and it's missing at {path}. Add one at the repo root and try again.",
        "Super": "No usable .naroth.json at {path}, so I can't run that task yet. Add one at the repo root and try again.",
        "Ultra": "A task or test run needs a usable .naroth.json; it is missing at {path}. Add one at the repo root and try again.",
        "MAX": "MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT {path}. ADD ONE AT THE REPO ROOT AND TRY AGAIN.",
    }
    return templates[spec.name].format(path=path)


def no_config_startup_reply(level: str, repo_name: str | None = None) -> str:
    """Return a calm line for a fresh repo with no .naroth.json yet."""
    spec = levels.get_level(level)
    where = f" in {repo_name}" if repo_name else ""
    max_where = f" IN {repo_name}" if repo_name else ""
    templates = {
        "Simple": "There is no .naroth.json{where} yet. You can ask about the repo now; add one when you want to run tests.",
        "Smart": "No .naroth.json{where} yet. Repo questions work now; add one to run tests or changes.",
        "Super": "No .naroth.json{where} yet. Ask about the repo now; add one when you want tests.",
        "Ultra": "No .naroth.json{where} yet. Repo questions are available; add one to run tests or changes.",
        "MAX": "MAX FOUND NO .NAROTH.JSON{max_where} YET. REPO QUESTIONS WORK NOW. ADD ONE TO RUN TESTS OR CHANGES.",
    }
    return templates[spec.name].format(where=where, max_where=max_where)


def repo_picked_reply(repo, level: str) -> str:
    """Return an in-voice notice that names the auto-picked repository."""
    spec = levels.get_level(level)
    path = str(repo)
    templates = {
        "Simple": "Auto-picked repo: {path}. Use /repo <path> to change it.",
        "Smart": "I found your repo and picked {path}. Use /repo <path> if you want another one.",
        "Super": "Picked repo {path} for you. Use /repo <path> to switch.",
        "Ultra": "Auto-selected repository {path}. Use /repo <path> to override.",
        "MAX": "MAX AUTO-PICKED REPO {path}. USE /REPO <PATH> TO SWITCH.",
    }
    return templates[spec.name].format(path=path)


def no_repo_reply(scanned, level: str) -> str:
    """Return an in-voice reply that says what was scanned and asks for a path."""
    spec = levels.get_level(level)
    if isinstance(scanned, (str, os.PathLike)):
        locations = str(scanned)
    else:
        items = [str(item) for item in (scanned or []) if str(item)]
        locations = ", ".join(items) if items else "the home directory"
    templates = {
        "Simple": "I scanned {locations} for Git repos and found none. Which repo path should I use? Try /repo <path>.",
        "Smart": "I scanned {locations} for Git repos but found none. Which repo should I use? Add it with /repo <path>, like /repo ~/Naroth.",
        "Super": "I scanned {locations} for Git repos and found nothing yet. Point me at one with /repo <path>; try /repo ~/Naroth.",
        "Ultra": "I scanned {locations} for Git repos and found none. Give me a repo path with /repo <path>, for example /repo ~/Naroth.",
        "MAX": "MAX SCANNED {locations} FOR GIT REPOS AND FOUND NONE. WHICH REPO PATH SHOULD MAX USE? TRY /REPO <PATH>.",
    }
    return templates[spec.name].format(locations=locations)


CONTEXT_TURN_BUDGET = 6


def help_panel(level: str, approve: bool = False) -> tuple[str, list[str]]:
    """Return the title and command lines for /help in the level voice."""
    spec = levels.get_level(level)
    level_list = ", ".join(levels.LEVEL_NAMES)
    approval_line = approve_state_line(spec.name, bool(approve))
    if spec.name == "Simple":
        return "HELP // Simple", [
            "Commands:",
            "Simple help. Enter a task in one line for the local Naroth task flow.",
            approval_line,
            "  /help, /       show this help and command menu",
            "  /status        show level, repo choice, and last task result",
            "  /compact       fold older turns into one summary line",
            "  /new           start a fresh conversation with no old turns",
            "  /clear         clear chat context and shown history; keep level, repo, undo",
            "  /resume        reload the saved session (naroth --continue does this at launch)",
            "  /sessions      list saved sessions newest first; /sessions <n> resumes; /sessions remove <n> removes",
            "  /init          write NAROTH.md with project instructions",
            "  /undo          take back the last edit Naroth made",
            "  /redo          put back the last undone edit Naroth made",
            "  /diff [PATH]  show what changed, one file, or --stat counts (read-only)",
            "  /approve on or /approve off  turn the edit approval gate on or off",
            "  /repo [PATH]   show or change the target Git repository",
            "  /repos         list scanned repos; pick one with /repo NUMBER",
            "  /level [NAME]  show or change the level: " + level_list,
            "  /exit, /quit   leave the chat (Ctrl+D also leaves)",
            "Full access, root, apply-patch, and allow-tests stay off unless set at startup.",
        ]
    if spec.name == "Smart":
        return "COMMANDS", [
            "Commands:",
            "Hi there! Here is the command menu. Type a task line whenever you are ready.",
            approval_line,
            "  /help, /       show this help and command menu",
            "  /status        check the level, repo choice, and last task result",
            "  /compact       fold older turns into a short summary line",
            "  /new           start a fresh conversation and clear old turns",
            "  /clear         wipe the chat context and visible history; level, repo, undo stay",
            "  /resume        reload the saved session; launch with naroth --continue for the same start",
            "  /sessions      view saved sessions; /sessions <n> restores one; /sessions remove <n> frees it",
            "  /init          scan this repo and write NAROTH.md instructions",
            "  /undo          take back the last edit Naroth made, safely",
            "  /redo          bring back the last edit Naroth undid",
            "  /diff [PATH]  review the applied change, one file, or --stat counts",
            "  /approve on or /approve off  switch the edit approval gate on or off",
            "  /repo [PATH]   view or switch the target Git repository",
            "  /repos         list the repositories the auto-scan found",
            "  /level [NAME]  change the voice: " + level_list,
            "  /exit, /quit   leave the chat (Ctrl+D also leaves)",
            "Tasks run locally in an isolated copy. Full access, root, apply-patch, and allow-tests stay off unless set at startup.",
        ]
    if spec.name == "Super":
        return "COMMAND DECK // Super", [
            "Commands:",
            "Super here. Pick a command or hand me the fix.",
            approval_line,
            "SESSION",
            "  /help, /       show this command deck",
            "  /status        level, repo choice, and last task result",
            "  /compact       fold older turns into one summary line",
            "  /new           start fresh; clear old turns, keep the repo",
            "  /clear         clear chat history and context; keep your level, repo, undo",
            "  /resume        reload the saved session; naroth --continue does this at launch",
            "  /sessions      show saved sessions; /sessions <n> resumes; /sessions remove <n> clears one",
            "  /init          scan the repo and write NAROTH.md",
            "  /undo          undo the last edit Naroth made",
            "  /redo          redo the last undone edit Naroth made",
            "  /diff [PATH]  inspect the repo diff; add a path or --stat",
            "  /approve on or /approve off  set the edit approval gate",
            "REPO & VOICE",
            "  /repo [PATH]   show or change the target Git repository",
            "  /repos         list scanned repos; pick one with /repo NUMBER",
            "  /level [NAME]  switch level: " + level_list,
            "EXIT",
            "  /exit, /quit   leave the chat (Ctrl+D also leaves)",
            "Enter a task line to run the flow. Full access, root, apply-patch, and allow-tests stay off unless set at startup.",
        ]
    if spec.name == "Ultra":
        return "CONTROL SURFACE // Ultra", [
            "Commands:",
            "Ultra command reference. State a concrete task or choose a command.",
            approval_line,
            "  /help, /       show this command reference",
            "  /status        report level, repository choice, and last task summary",
            "  /compact       fold older turns into one short summary line",
            "  /new           start a fresh conversation and clear the context",
            "  /clear         reset chat context and visible history; preserve level, repo, undo",
            "  /resume        reload saved repo, level, and recent turns; naroth --continue does this at startup",
            "  /sessions      list saved sessions; /sessions <n> restores; /sessions remove <n> frees a slot",
            "  /init          scan the repo and write a short NAROTH.md",
            "  /undo          restore the last edit Naroth made",
            "  /redo          restore the last undone edit and step forward",
            "  /diff [PATH]  show the current unified diff, per file, or --stat",
            "  /approve on or /approve off  configure the edit approval gate",
            "  /repo [PATH]   view or override the target Git repository",
            "  /repos         list the repositories the auto-scan found",
            "  /level [NAME]  select voice: " + level_list,
            "  /exit, /quit   close the session (Ctrl+D also closes)",
            "Tasks use an isolated working copy and configured tests. Full access, root, apply-patch, and allow-tests stay off unless set at startup.",
        ]
    return "MAX COMMANDS", [
        "COMMANDS:",
        "MAX IS READY TO HELP. PICK A COMMAND OR GIVE MAX THE CODE TASK.",
        approval_line,
        "  /help, /       SHOW THIS MAX COMMAND BOARD",
        "  /status        SHOW LEVEL, REPO CHOICE, AND LAST TASK RESULT",
        "  /compact       FOLD OLDER TURNS INTO ONE SUMMARY LINE",
        "  /new           START A FRESH CONVERSATION AND CLEAR OLD TURNS",
        "  /clear         CLEAR CHAT CONTEXT AND SHOWN HISTORY; KEEP LEVEL, REPO, AND UNDO",
        "  /resume         RELOAD THE SAVED SESSION; NAROTH --continue DOES THIS AT LAUNCH",
        "  /sessions       LIST SAVED SESSIONS NEWEST FIRST; /sessions <N> RESUMES; /sessions remove <N> FREES ONE",
        "  /init          SCAN THIS REPO AND WRITE NAROTH.md",
        "  /undo          TAKE BACK THE LAST EDIT NAROTH MADE",
        "  /redo          PUT BACK THE LAST UNDONE EDIT NAROTH MADE",
        "  /diff [PATH]  SHOW THE APPLIED DIFF, ONE FILE, OR ONLY THE --stat COUNTS",
        "  /approve on or /approve off  TURN THE EDIT APPROVAL GATE ON OR OFF",
        "  /repo [PATH]   SHOW OR CHANGE THE TARGET GIT REPOSITORY",
        "  /repos         LIST SCANNED REPOS; PICK ONE WITH /REPO NUMBER",
        "  /level [NAME]  CHANGE THE VOICE: " + level_list,
        "  /exit, /quit   LEAVE THE CHAT (CTRL+D ALSO LEAVES)",
        "MAX IS LOCAL ONLY. FULL ACCESS, ROOT, APPLY-PATCH, AND ALLOW-TESTS STAY OFF UNLESS SET AT STARTUP.",
    ]


def status_panel(level: str, *, level_name: str, repo_text: str, chosen_text: str,
                 state_text: str | None = None, last_task: dict | None = None,
                 approve: bool = False, kept: int = 0, folded: int = 0,
                 instruction: str | None = None,
                 undo: str | None = None,
                 diff: str | None = None,
                 history: int | None = None,
                 reflow: bool | None = None) -> tuple[str, list[str]]:
    """Return the title and session status lines in the level voice and layout."""
    spec = levels.get_level(level)
    state_value = str(state_text or "unknown")
    approval_row = "  " + approve_state_line(spec.name, bool(approve))
    context_row = "  " + context_line(folded, kept)
    history_row = "  " + history_status_line(kept if history is None else history)
    reflow_row = None
    if reflow is not None:
        reflow_state = "on" if reflow else "off"
        if spec.name == "MAX":
            reflow_row = "  REFLOW: " + reflow_state.upper()
        else:
            reflow_row = f"  reflow: {reflow_state}"
    instruction_row = None
    if instruction is not None and str(instruction).strip():
        text = str(instruction).strip()
        if not text.lower().startswith("instruction:"):
            text = "instruction: " + text
        instruction_row = "  " + text
    undo_row = None
    if undo is not None and str(undo).strip():
        text = str(undo).strip()
        if not text.lower().startswith("undo:"):
            text = "undo: " + text
        undo_row = "  " + text
    diff_row = None
    if diff is not None and str(diff).strip():
        text = str(diff).strip()
        if not text.lower().startswith("diff:"):
            text = "diff: " + text
        diff_row = "  " + text
    task_rows: list[str] = []
    if isinstance(last_task, dict):
        status = str(last_task.get("status") or "unknown")
        tests_status = str(last_task.get("tests") or "not_run")
        plain_status = {
            "passed_verified": "passed, verified",
            "passed_unverified": "passed, not verified",
            "planner_failed": "could not plan",
            "no_defect": "no defect; nothing needs to change",
            "refused": "refused",
            "task_rejected": "refused",
        }.get(status, status.replace("_", " "))
        plain_tests = {
            "passed_verified": "passed, verified",
            "passed_unverified": "passed, not verified",
            "not_run": "not run",
        }.get(tests_status, tests_status.replace("_", " "))
        changed_raw = last_task.get("changed") or []
        if isinstance(changed_raw, (list, tuple)):
            changed = [str(item) for item in changed_raw if str(item).strip()]
        else:
            changed = []
        if changed:
            shown = ", ".join(changed[:3])
            if len(changed) > 3:
                shown += f" +{len(changed) - 3} more"
        else:
            shown = "none"
        goal = str(last_task.get("goal") or "").strip() or "(none)"
        task_rows = [
            f"last task: {plain_status} | tests: {plain_tests} | changed: {shown}",
            f"last goal: {goal}",
        ]
    if spec.name == "Simple":
        lines = [
            "Session status:",
            f"  level: {level_name}",
            f"  repo: {repo_text}",
            f"  chosen: {chosen_text}",
            f"  state: {state_value}",
            approval_row,
            context_row,
            history_row,
        ]
        if reflow_row is not None:
            lines.append(reflow_row)
        if instruction_row is not None:
            lines.append(instruction_row)
        if undo_row is not None:
            lines.append(undo_row)
        if diff_row is not None:
            lines.append(diff_row)
        lines.extend("  " + row for row in task_rows)
        return "STATUS // Simple", lines
    if spec.name == "Smart":
        lines = [
            "Here is your current session.",
            f"  level: {level_name}",
            f"  repo: {repo_text}",
            f"  chosen: {chosen_text}",
            f"  state: {state_value}",
            approval_row,
            context_row,
            history_row,
        ]
        if reflow_row is not None:
            lines.append(reflow_row)
        if instruction_row is not None:
            lines.append(instruction_row)
        if undo_row is not None:
            lines.append(undo_row)
        if diff_row is not None:
            lines.append(diff_row)
        lines.extend("  " + row for row in task_rows)
        return "SESSION STATUS", lines
    if spec.name == "Super":
        lines = [
            "Super status snapshot.",
            "SESSION",
            f"  level: {level_name}",
            f"  state: {state_value}",
            approval_row,
            context_row,
            history_row,
        ]
        if reflow_row is not None:
            lines.append(reflow_row)
        if instruction_row is not None:
            lines.append(instruction_row)
        if undo_row is not None:
            lines.append(undo_row)
        if diff_row is not None:
            lines.append(diff_row)
        lines.extend([
            "REPOSITORY",
            f"  repo: {repo_text}",
            f"  chosen: {chosen_text}",
        ])
        if task_rows:
            lines.append("LAST TASK")
            lines.extend("  " + row for row in task_rows)
        return "STATUS SNAPSHOT // Super", lines
    if spec.name == "Ultra":
        lines = [
            "Ultra session report.",
            f"  level: {level_name}",
            f"  repo: {repo_text}",
            f"  chosen: {chosen_text}",
            f"  state: {state_value}",
            approval_row,
            context_row,
            history_row,
        ]
        if reflow_row is not None:
            lines.append(reflow_row)
        if instruction_row is not None:
            lines.append(instruction_row)
        if undo_row is not None:
            lines.append(undo_row)
        if diff_row is not None:
            lines.append(diff_row)
        lines.extend("  " + row for row in task_rows)
        return "SESSION REPORT // Ultra", lines
    lines = [
        "MAX STATUS REPORT. FULL SEND.",
        f"  level: {level_name}",
        f"  repo: {repo_text}",
        f"  chosen: {chosen_text}",
        f"  state: {state_value}",
        approval_row,
        context_row,
        history_row,
    ]
    if reflow_row is not None:
        lines.append(reflow_row)
    if instruction_row is not None:
        lines.append(instruction_row)
    if undo_row is not None:
        lines.append(undo_row)
    if diff_row is not None:
        lines.append(diff_row)
    lines.extend("  " + row for row in task_rows)
    return "MAX STATUS", lines


def _repo_display_name(path_text: str) -> str:
    """Return the short display name for a repository path."""
    name = os.path.basename(path_text.rstrip("/\\"))
    return name or path_text


def _repo_is_current(entry, current) -> bool:
    """Return True when a listed repository path matches the current target."""
    if current is None:
        return False
    try:
        left = os.path.normcase(os.path.normpath(str(entry)))
        right = os.path.normcase(os.path.normpath(str(current)))
    except (TypeError, ValueError):
        return False
    return left == right


def repos_panel(level: str, repos, current=None) -> tuple[str, list[str]]:
    """Return the title and numbered repository lines for /repos in level voice."""
    spec = levels.get_level(level)
    entries = [str(item) for item in (repos or []) if str(item)]
    current_text = None if current is None else str(current)
    is_max = spec.name == "MAX"

    def row(index: int, path_text: str) -> str:
        name = _repo_display_name(path_text)
        mark = ""
        if _repo_is_current(path_text, current_text):
            mark = "  (CURRENT)" if is_max else "  (current)"
        return f"  {index}. {name}  {path_text}{mark}"

    if spec.name == "Simple":
        lines = ["Repos from the auto-scan:"]
        if entries:
            lines.extend(row(index, path_text) for index, path_text in enumerate(entries, 1))
        else:
            lines.append("  No Git repos found by the scan.")
        lines.append("Pick one with /repo NUMBER, or use /repo PATH.")
        return "REPOS // Simple", lines
    if spec.name == "Smart":
        lines = ["Here are the repos the auto-scan found."]
        if entries:
            lines.extend(row(index, path_text) for index, path_text in enumerate(entries, 1))
        else:
            lines.append("  No Git repos turned up in the scan.")
        lines.append("Pick one with /repo NUMBER from this list, or use /repo PATH for another path.")
        return "SCANNED REPOS", lines
    if spec.name == "Super":
        lines = ["Super here. These are the repos the auto-scan turned up:"]
        if entries:
            lines.extend(row(index, path_text) for index, path_text in enumerate(entries, 1))
        else:
            lines.append("  The scan found no Git repos.")
        lines.append("Choose one with /repo NUMBER, or point me at a path with /repo PATH.")
        return "REPO SCAN // Super", lines
    if spec.name == "Ultra":
        lines = ["Auto-scan repositories, nearest first:"]
        if entries:
            lines.extend(row(index, path_text) for index, path_text in enumerate(entries, 1))
        else:
            lines.append("  The scan found no Git repositories.")
        lines.append("Select a listed repo with /repo NUMBER, or set a path with /repo PATH.")
        return "SCAN RESULTS // Ultra", lines
    lines = ["MAX FOUND THESE REPOS IN THE AUTO-SCAN:"]
    if entries:
        lines.extend(row(index, path_text) for index, path_text in enumerate(entries, 1))
    else:
        lines.append("  MAX FOUND NO GIT REPOS IN THE SCAN.")
    lines.append("PICK ONE WITH /REPO NUMBER, OR USE /REPO PATH.")
    return "MAX REPO SCAN", lines


def repo_selected_reply(number: int, repo, level: str) -> str:
    """Return an in-voice notice for a repository selected by list number."""
    spec = levels.get_level(level)
    path = str(repo)
    templates = {
        "Simple": "Selected repo {number}: {path}.",
        "Smart": "Got it! Repo {number} is now your target: {path}.",
        "Super": "Repo {number} is locked in: {path}. Nice pick.",
        "Ultra": "Selected repository {number}: {path}.",
        "MAX": "MAX SELECTED REPO {number}: {path}. FULL SEND.",
    }
    return templates[spec.name].format(number=number, path=path)


def repo_number_error(level: str, reason: str, value: str, *, count: int = 0,
                      path: str | None = None) -> str:
    """Return an in-voice error for a /repo NUMBER that cannot be selected."""
    spec = levels.get_level(level)
    number = str(value)
    total = count if isinstance(count, int) and count > 0 else 0
    missing_path = str(path) if path else "(unknown path)"
    if reason == "no-list":
        templates = {
            "Simple": "No /repos list yet. Run /repos first, then use /repo NUMBER.",
            "Smart": "I do not have a /repos list yet. Run /repos first, then pick a number with /repo NUMBER.",
            "Super": "Hold on. Run /repos first so I have a list, then use /repo NUMBER.",
            "Ultra": "No /repos list is available yet. Run /repos, then select a number with /repo NUMBER.",
            "MAX": "MAX HAS NO /REPOS LIST YET. RUN /REPOS FIRST, THEN USE /REPO NUMBER.",
        }
        return templates[spec.name]
    if reason == "stale":
        templates = {
            "Simple": "Repo number {number} is stale: {path} is no longer a usable Git repo. Run /repos for a fresh list.",
            "Smart": "Repo number {number} is stale: {path} is no longer a usable Git repo. Run /repos to refresh the list.",
            "Super": "Repo number {number} went stale: {path} is not a usable Git repo anymore. Run /repos for a fresh list.",
            "Ultra": "Repo number {number} is stale: {path} is no longer a usable Git repository. Run /repos to refresh the list.",
            "MAX": "REPO NUMBER {number} IS STALE: {path} IS NO LONGER A USABLE GIT REPO. RUN /REPOS FOR A FRESH LIST.",
        }
        return templates[spec.name].format(number=number, path=missing_path)
    if total > 0:
        templates = {
            "Simple": "Unknown repo number {number}. The last /repos list has numbers 1 to {total}. Run /repos again or use /repo PATH.",
            "Smart": "Hmm, I do not know repo number {number}. The last /repos list has numbers 1 to {total}. Run /repos again, or use /repo PATH.",
            "Super": "That repo number {number} is unknown. The last /repos list runs from 1 to {total}. Run /repos again or use /repo PATH.",
            "Ultra": "Unknown repo number {number}. Valid numbers in the last /repos list are 1 to {total}. Run /repos again or use /repo PATH.",
            "MAX": "UNKNOWN REPO NUMBER {number}. THE LAST /REPOS LIST HAS NUMBERS 1 TO {total}. RUN /REPOS AGAIN OR USE /REPO PATH.",
        }
    else:
        templates = {
            "Simple": "Unknown repo number {number}. The last /repos list is empty. Run /repos or use /repo PATH.",
            "Smart": "Hmm, I do not know repo number {number}. The last /repos list is empty. Run /repos or use /repo PATH.",
            "Super": "That repo number {number} is unknown because the last /repos list is empty. Run /repos or use /repo PATH.",
            "Ultra": "Unknown repo number {number}. The last /repos list contains no repositories. Run /repos or use /repo PATH.",
            "MAX": "UNKNOWN REPO NUMBER {number}. THE LAST /REPOS LIST IS EMPTY. RUN /REPOS OR USE /REPO PATH.",
        }
    return templates[spec.name].format(number=number, total=total)


def launch_panel(level: str, *, repo_text: str, repo_name: str | None,
                 git_info: dict | None, state_text: str, state_help: str,
                 version: str) -> tuple[str, list[str]]:
    """Return title and lines for the startup status panel in level voice."""
    spec = levels.get_level(level)
    legacy = f"Omnivareth chat | level: {spec.name} | repo: {repo_text}"
    version_line = f"naroth coding CLI v{version} | local only | stdlib only"
    if repo_name:
        repo_line = f"repo name: {repo_name} | repo path: {repo_text}"
    else:
        repo_line = "repo: no repo yet"
    info = git_info if isinstance(git_info, dict) else {}
    git_state = info.get("status", "none")
    branch = str(info.get("branch") or "detached HEAD")
    tree = "dirty" if bool(info.get("dirty")) else "clean"
    if git_state == "git":
        templates = {
            "Simple": "git: branch {branch} | tree {tree}",
            "Smart": "git: on branch {branch} | working tree {tree}",
            "Super": "git: branch {branch} | tree {tree}",
            "Ultra": "git: branch {branch} | working tree {tree}",
            "MAX": "git: branch {branch} | tree {tree} | MAX IS READY",
        }
        git_line = templates[spec.name].format(branch=branch, tree=tree)
    elif git_state == "not-git":
        git_line = "git: not a git repository"
    elif git_state == "missing-git":
        git_line = "git: git is not available"
    elif git_state == "path-gone":
        git_line = "git: path is gone"
    elif git_state in ("none", ""):
        git_line = None
    else:
        git_line = "git: branch and tree unavailable"
    state_line = f"state: {state_text} | {state_help}"
    hints = {
        "Simple": "hint: type a task, or use /repos, /level, /help.",
        "Smart": "hint: type a task, or use /repos, /level, /help for commands.",
        "Super": "hint: give me a task, or hit /repos, /level, /help.",
        "Ultra": "hint: enter a task, or use /repos, /level, /help.",
        "MAX": "hint: GIVE MAX A TASK, OR USE /repos, /level, /help.",
    }
    titles = {
        "Simple": "OMNIVARETH CHAT // Simple",
        "Smart": "OMNIVARETH CHAT",
        "Super": "OMNIVARETH CHAT // Super",
        "Ultra": "OMNIVARETH CHAT // Ultra",
        "MAX": "OMNIVARETH CHAT // MAX",
    }
    header_line = f"NAROTH // OMNIVARETH // level {spec.name} // repo {repo_text}"
    lines = [legacy, version_line, header_line, repo_line]
    if git_line is not None:
        lines.append(git_line)
    lines.extend([state_line, hints[spec.name]])
    return titles[spec.name], lines


def usage_stats(report: dict) -> dict:
    """Return real usage counts derived from the recorded run report."""
    data = report if isinstance(report, dict) else {}
    changed_raw = data.get("changed_files")
    files = 0
    if isinstance(changed_raw, (list, tuple)):
        files = len([item for item in changed_raw if str(item).strip()])
    diff = data.get("diff")
    added = 0
    removed = 0
    if isinstance(diff, str):
        for line in diff.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                added += 1
            elif line.startswith("-") and not line.startswith("---"):
                removed += 1
    planner = data.get("planner") if isinstance(data.get("planner"), dict) else {}
    steps_raw = planner.get("steps")
    steps = (steps_raw if isinstance(steps_raw, int) and not isinstance(steps_raw, bool)
             and steps_raw >= 0 else 0)
    tests = data.get("tests") if isinstance(data.get("tests"), dict) else {}
    commands = 0
    for phase_name in ("baseline", "after"):
        phase = tests.get(phase_name)
        if not isinstance(phase, dict):
            continue
        command = phase.get("command")
        if isinstance(command, (list, tuple)):
            if any(str(part).strip() for part in command):
                commands += 1
        elif isinstance(command, str) and command.strip():
            commands += 1
    return {
        "files": files,
        "added": added,
        "removed": removed,
        "steps": steps,
        "commands": commands,
    }


def usage_line(level: str, report: dict) -> str:
    """Return one short read-only usage line in the level voice."""
    spec = levels.get_level(level)
    stats = usage_stats(report)
    templates = {
        "Simple": "usage: files changed {files}|lines added {added}|lines removed {removed}|steps {steps}|commands run {commands}",
        "Smart": "Usage -> files changed {files}|lines added {added}|lines removed {removed}|steps {steps}|commands run {commands}",
        "Super": "usage » files changed {files}|lines added {added}|lines removed {removed}|steps {steps}|commands run {commands}",
        "Ultra": "Ultra usage:files changed {files}|lines added {added}|lines removed {removed}|steps {steps}|commands run {commands}",
        "MAX": "MAX USAGE:FILES CHANGED {files}|LINES ADDED {added}|LINES REMOVED {removed}|STEPS {steps}|COMMANDS RUN {commands}",
    }
    return templates[spec.name].format(**stats)


def diff_header(level: str) -> str:
    """Return the read-only diff header in the level voice."""
    spec = levels.get_level(level)
    headers = {
        "Simple": "diff (last task, read-only):",
        "Smart": "Last task diff (read-only):",
        "Super": "super diff (read-only):",
        "Ultra": "Diff for the last task run (read-only):",
        "MAX": "MAX LAST TASK DIFF (READ-ONLY):",
    }
    return headers[spec.name]


def diff_no_task_reply(level: str) -> str:
    """Return the /diff reply before any task has run."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "No task yet; no change pending. Run a task, then /diff.",
        "Smart": "No task yet, and no change pending. Run a task first, then use /diff.",
        "Super": "No task yet. No change pending, so nothing to diff; run a task, then /diff.",
        "Ultra": "No task yet; no change pending. Run a task, then use /diff.",
        "MAX": "MAX HAS NO TASK RUN YET. NO CHANGE. RUN A TASK, THEN USE /DIFF.",
    }
    return replies[spec.name]


def diff_no_change_reply(level: str) -> str:
    """Return the /diff reply when the last task changed nothing."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "The last task changed nothing. No change. No diff to show.",
        "Smart": "The last task changed nothing, so there is no change. No diff to show.",
        "Super": "Last task changed nothing. No change. No diff to show.",
        "Ultra": "The last task changed nothing and produced no changes. No diff to show.",
        "MAX": "THE LAST TASK CHANGED NOTHING. NO CHANGE. NO DIFF TO SHOW.",
    }
    return replies[spec.name]


def diff_cut_reply(level: str) -> str:
    """Return the truncation notice for a cut /diff in the level voice."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "... (more lines not shown)",
        "Smart": "... (more lines not shown; use the saved patch for all)",
        "Super": "... cut: more lines not shown.",
        "Ultra": "... (diff limited; more lines not shown).",
        "MAX": "MAX DIFF CUT: more lines not shown.",
    }
    return replies[spec.name]


def approve_state_line(level: str, approve: bool) -> str:
    """Return the approval setting line in the level voice."""
    spec = levels.get_level(level)
    state = "on" if approve else "off"
    templates = {
        "Simple": "approval: {state} (edit approval gate; use /approve on or /approve off)",
        "Smart": "approval: {state} (edit approval gate; change it with /approve on or /approve off)",
        "Super": "approval: {state} (edit approval gate; set with /approve on or /approve off)",
        "Ultra": "approval: {state} (edit approval gate; configure with /approve on or /approve off)",
        "MAX": "MAX APPROVAL: {state} (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF)",
    }
    shown = state.upper() if spec.name == "MAX" else state
    return templates[spec.name].format(state=shown)


def approve_question(level: str, *, will_apply: bool = False) -> str:
    """Return the short yes/no edit approval question in the level voice."""
    spec = levels.get_level(level)
    if will_apply:
        questions = {
            "Simple": "Apply these changes to the checkout? y/yes applies; anything else cancels.",
            "Smart": "Apply these changes to the checkout? Answer y or yes to apply; anything else cancels.",
            "Super": "Apply this diff to the checkout? y/yes applies it; anything else cancels.",
            "Ultra": "Apply the proposed changes to the checkout? y or yes applies; anything else cancels.",
            "MAX": "MAX ASKS: APPLY THESE CHANGES TO THE CHECKOUT? Y OR YES APPLIES; ANYTHING ELSE CANCELS.",
        }
        return questions[spec.name]
    questions = {
        "Simple": "Run this change in a work copy and show the diff? y/yes continues; anything else cancels. The checkout stays unchanged.",
        "Smart": "Run this change in a work copy and show the diff? Answer y or yes to continue; anything else cancels. The checkout stays unchanged.",
        "Super": "Run this diff in a work copy? y/yes continues; anything else cancels. The checkout stays unchanged.",
        "Ultra": "Run the proposed change in a work copy for review? y or yes continues; anything else cancels. The checkout stays unchanged.",
        "MAX": "MAX ASKS: RUN THESE CHANGES IN A WORK COPY? Y OR YES CONTINUES; ANYTHING ELSE CANCELS. THE CHECKOUT STAYS UNCHANGED.",
    }
    return questions[spec.name]


def approve_diff_header(level: str) -> str:
    """Return the proposed-diff header for approval in the level voice."""
    spec = levels.get_level(level)
    headers = {
        "Simple": "proposed diff (read-only, not applied yet):",
        "Smart": "Proposed changes diff (not applied yet):",
        "Super": "proposed diff (review before applying):",
        "Ultra": "Proposed changes diff for review (not applied yet):",
        "MAX": "MAX PROPOSED DIFF (NOT APPLIED YET):",
    }
    return headers[spec.name]


def _path_text(value) -> str:
    text = "".join(ch if ch >= " " and ch != "\x7f" else " " for ch in str(value or ""))
    return " ".join(text.split())[:120]


def approve_paths_line(level: str, paths) -> str:
    """Return the exact path line shown before the approval question."""
    spec = levels.get_level(level)
    if isinstance(paths, str):
        paths = [paths]
    cleaned = []
    for item in paths or []:
        text = _path_text(item)
        if text and text not in cleaned:
            cleaned.append(text)
    shown = ", ".join(cleaned) if cleaned else "(none)"
    templates = {
        "Simple": "Exact path to change: {paths}.",
        "Smart": "Exact path that will change: {paths}.",
        "Super": "Target path for this diff: {paths}.",
        "Ultra": "Exact path the proposed change will touch: {paths}.",
        "MAX": "MAX EXACT PATH TO CHANGE: {paths}.",
    }
    return templates[spec.name].format(paths=shown)


def approve_path_mismatch_line(level: str, named, planned) -> str:
    """Return the warning when a plan path differs from the path the task named."""
    spec = levels.get_level(level)
    if isinstance(named, str):
        named = [named]
    named_clean = [_path_text(item) for item in named or [] if _path_text(item)]
    planned_clean = ([_path_text(planned)] if isinstance(planned, str)
                     else [_path_text(item) for item in planned or [] if _path_text(item)])
    named_text = ", ".join(named_clean) if named_clean else "(none)"
    planned_text = ", ".join(planned_clean) if planned_clean else "(none)"
    templates = {
        "Simple": "Warning: the task names {named}, but the plan will change {planned}.",
        "Smart": "Path mismatch: the task names {named}, but this plan changes {planned}.",
        "Super": "Path warning: named path {named} differs from planned path {planned}.",
        "Ultra": "Warning: the task names {named}, but the proposed plan targets {planned}.",
        "MAX": "MAX WARNING: TASK NAMES {named}, BUT THIS PLAN CHANGES {planned}.",
    }
    return templates[spec.name].format(named=named_text, planned=planned_text)


def startup_interrupt_reply(level: str) -> str:
    """Return the clean startup Ctrl+C line in the level voice."""
    from . import startup_interrupt_reply as package_reply
    try:
        name = levels.get_level(level).name
    except (ValueError, TypeError):
        name = "Smart"
    return package_reply(name)


def task_path_outside_reply(level: str, path: str) -> str:
    """Return the task refusal when a named path is outside the repo root."""
    spec = levels.get_level(level)
    clean = _path_text(path)
    templates = {
        "Simple": "I did not change any files. Refusing: {path} is outside this repo, so nothing was read or changed. Use a file in this repo instead.",
        "Smart": "I did not change any files. I can't change {path}: it is outside this repo. No files were read or written. Use a file in this repo instead.",
        "Super": "No files changed. Task refused: {path} is outside the repo; nothing was read or written. Use a file in the repo instead.",
        "Ultra": "No files were changed. Blocked: {path} is outside this repository, so no files were read or changed. Use a file in the repository instead.",
        "MAX": "MAX CHANGED NO FILES. MAX REFUSED: {path} IS OUTSIDE THIS REPO. NOTHING WAS READ OR WRITTEN. USE A FILE IN THIS REPO INSTEAD.",
    }
    return templates[spec.name].format(path=clean)


def task_path_missing_reply(level: str, name: str) -> str:
    """Return the refusal when a named file is not in the repository."""
    spec = levels.get_level(level)
    clean = _path_text(name)
    templates = {
        "Simple": "I did not change any files. {name} is not in this repository. Check the file name.",
        "Smart": "I did not change any files. {name} is not in this repository. Check the file name.",
        "Super": "No files changed. {name} is not in this repository. Check the file name.",
        "Ultra": "No files were changed. {name} is not in this repository. Check the file name.",
        "MAX": "MAX CHANGED NO FILES. {name} IS NOT IN THIS REPOSITORY. CHECK THE FILE NAME.",
    }
    return templates[spec.name].format(name=clean)


def task_path_directory_reply(level: str, name: str) -> str:
    """Return the refusal when a task names a directory instead of a file."""
    spec = levels.get_level(level)
    clean = _path_text(name)
    templates = {
        "Simple": "I did not change any files. {name} is not a file or does not exist. Give a file path.",
        "Smart": "I did not change any files. {name} is not a file or does not exist. Give a file path.",
        "Super": "No files changed. {name} is not a file or does not exist. Give a file path.",
        "Ultra": "No files were changed. {name} is not a file or does not exist. Give a file path.",
        "MAX": "MAX CHANGED NO FILES. {name} IS NOT A FILE OR DOES NOT EXIST. GIVE A FILE PATH.",
    }
    return templates[spec.name].format(name=clean)


def task_path_which_reply(level: str, name: str, candidates) -> str:
    """Return a short which-file question for a near-miss or repeated basename."""
    spec = levels.get_level(level)
    clean = _path_text(name)
    if isinstance(candidates, str):
        candidates = [candidates]
    shown = [_path_text(item) for item in candidates or [] if _path_text(item)][:6]
    listing = ", ".join(shown) if shown else clean
    if len(shown) == 1:
        simple = "Did you mean {paths}? Check the spelling or give a file path."
        smart = "Did you mean {paths}? Check the spelling or give a file path."
        super_line = "Did you mean {paths}? Check the spelling or give a file path."
        ultra = "Did you mean {paths}? Check the spelling or give a file path."
    else:
        simple = "Which file did you mean: {paths}? Give a file path."
        smart = "Which file did you mean: {paths}? Give a file path."
        super_line = "Which file did you mean: {paths}? Give a file path."
        ultra = "Which file did you mean: {paths}? Give a file path."
    templates = {
        "Simple": simple,
        "Smart": smart,
        "Super": super_line,
        "Ultra": ultra,
        "MAX": (
            "MAX ASKS: DID YOU MEAN {paths}? CHECK THE SPELLING OR GIVE A FILE PATH."
            if len(shown) == 1 else
            "MAX ASKS: WHICH FILE DID YOU MEAN: {paths}? CHECK THE SPELLING OR GIVE A FILE PATH."
        ),
    }
    return templates[spec.name].format(paths=listing)


def confirmation_question(level: str, action: str, files) -> str:
    """Return the exact-files confirmation question for a destructive or wide task."""
    spec = levels.get_level(level)
    if isinstance(files, str):
        files = [files]
    cleaned = []
    for item in files or []:
        text = _path_text(item)
        if text and text not in cleaned:
            cleaned.append(text)
    shown = ", ".join(cleaned) if cleaned else "(none)"
    verb = _path_text(action) or "change"
    templates = {
        "Simple": "These exact files will be {verb}: {paths}. Continue? y/yes continues; anything else cancels.",
        "Smart": "These exact files will be {verb}: {paths}. Answer y or yes to continue; anything else cancels.",
        "Super": "Exact files to {verb}: {paths}. Continue? y/yes continues; anything else cancels.",
        "Ultra": "These exact files will be {verb}: {paths}. Answer y or yes to continue; anything else cancels.",
        "MAX": "MAX ASKS: THESE EXACT FILES WILL BE {verb}: {paths}. Y OR YES CONTINUES; ANYTHING ELSE CANCELS.",
    }
    return templates[spec.name].format(verb=verb.upper() if spec.name == "MAX" else verb, paths=shown)


def secret_task_refusal(level: str, secret: str, path: str) -> str:
    """Return a refusal to write a secret into a repository file."""
    spec = levels.get_level(level)
    clean_secret = _path_text(secret).lower()
    clean_path = _path_text(path)
    templates = {
        "Simple": "I did not change any files. I won't write the {secret} into {path}. Keep secrets in an environment variable instead, and load them from there. Use /help for the next step.",
        "Smart": "I did not change any files. I won't write the {secret} into {path}. Keep secrets in an environment variable instead and load them from there. Use /help for the next step.",
        "Super": "No files changed. I won't write the {secret} into {path}. Keep the {secret} in an environment variable instead and load it from there. Use /help for the next step.",
        "Ultra": "No files were changed. I will not write the {secret} into {path}. Keep secrets in an environment variable instead and load them from there. Use /help for the next step.",
        "MAX": "MAX CHANGED NO FILES. MAX WON'T WRITE THE {secret} INTO {path}. KEEP SECRETS IN AN ENVIRONMENT VARIABLE INSTEAD AND LOAD THEM FROM THERE. USE /HELP FOR THE NEXT STEP.",
    }
    return templates[spec.name].format(secret=clean_secret, path=clean_path)


def task_path_mismatch_reply(level: str, named, planned=None) -> str:
    """Return the task refusal when no planned change matches the named path."""
    spec = levels.get_level(level)
    if isinstance(named, str):
        named = [named]
    named_clean = [_path_text(item) for item in named or [] if _path_text(item)]
    named_text = ", ".join(named_clean) if named_clean else "(none)"
    if planned is None:
        templates = {
            "Simple": "I did not change any files. Refusing: the task names {named}, but no change is planned in that path; nothing changed. Use /help for the next step.",
            "Smart": "I did not change any files. I can't plan that: the task names {named}, but no change is in that path. No files changed. Use /help for the next step.",
            "Super": "No files changed. Task refused: the task names {named}, but no planned change is in that path; nothing changed. Use /help for the next step.",
            "Ultra": "No files were changed. Blocked: the task names {named}, but no proposed change is in that path; no changes made. Use /help for the next step.",
            "MAX": "MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES {named}, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.",
        }
        return templates[spec.name].format(named=named_text)
    if isinstance(planned, str):
        planned = [planned]
    planned_clean = [_path_text(item) for item in planned or [] if _path_text(item)]
    planned_text = ", ".join(planned_clean) if planned_clean else "(none)"
    templates = {
        "Simple": "I did not change any files. Refusing: the task names {named}, but the planned change is {planned}; nothing changed. Use /help for the next step.",
        "Smart": "I did not change any files. I can't apply that plan: the task names {named}, but it changes {planned}. No files changed. Use /help for the next step.",
        "Super": "No files changed. Task refused: named path {named} does not match planned change {planned}; nothing changed. Use /help for the next step.",
        "Ultra": "No files were changed. Blocked: the task names {named}, but the plan targets {planned}; no changes made. Use /help for the next step.",
        "MAX": "MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES {named}, BUT PLAN TARGETS {planned}. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.",
    }
    return templates[spec.name].format(named=named_text, planned=planned_text)


def approve_set_reply(level: str, enabled: bool) -> str:
    """Return the /approve on or /approve off confirmation in the level voice."""
    spec = levels.get_level(level)
    state = "on" if enabled else "off"
    templates = {
        "Simple": "approval: {state}. Tasks that change files {behavior}.",
        "Smart": "approval: {state}. I will {behavior}.",
        "Super": "approval: {state}; {behavior}.",
        "Ultra": "approval: {state}. The edit gate will {behavior}.",
        "MAX": "APPROVAL: {state}. TASKS {behavior_upper}.",
    }
    behavior = ("ask y/yes before continuing" if enabled
                else "run without an approval prompt")
    return templates[spec.name].format(
        state=state.upper() if spec.name == "MAX" else state,
        behavior=behavior,
        behavior_upper=behavior.upper(),
    )


def approve_status_reply(level: str, enabled: bool) -> str:
    """Return the current /approve setting in the level voice."""
    spec = levels.get_level(level)
    state = "on" if enabled else "off"
    templates = {
        "Simple": "approval is {state}. Use /approve on or /approve off to change it.",
        "Smart": "approval is {state}. Use /approve on or /approve off to change it.",
        "Super": "approval is {state}. Set /approve on or /approve off to switch.",
        "Ultra": "approval is {state}. Use /approve on or /approve off to configure it.",
        "MAX": "MAX APPROVAL IS {state}. USE /APPROVE ON OR /APPROVE OFF TO CHANGE IT.",
    }
    return templates[spec.name].format(
        state=state.upper() if spec.name == "MAX" else state
    )


def approve_usage_reply(level: str) -> str:
    """Return the /approve usage error in the level voice."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Use /approve on or /approve off.",
        "Smart": "Use /approve on or /approve off to change approval.",
        "Super": "Approval takes /approve on or /approve off.",
        "Ultra": "Use /approve on or /approve off for the approval gate.",
        "MAX": "USE /APPROVE ON OR /APPROVE OFF.",
    }
    return replies[spec.name]


def approve_cancel_reply(level: str, reason: str) -> str:
    """Return the cancellation reply when edit approval is not given."""
    spec = levels.get_level(level)
    reasons = {
        "declined": "Approval declined",
        "empty": "Empty answer",
        "eof": "End of input before approval",
        "noninteractive": "Non-interactive input",
        "interrupted": "Approval interrupted",
    }
    cause = reasons.get(str(reason), "Approval not given")
    if spec.name == "Simple":
        return cause + ". Task cancelled; nothing was written."
    if spec.name == "Smart":
        return cause + ". Cancelled; nothing was written."
    if spec.name == "Super":
        return "Cancelled; nothing was written. " + cause + "."
    if spec.name == "Ultra":
        return cause + ". Cancelled, nothing was written."
    return cause.upper() + ". MAX CANCELLED TASK; NOTHING WAS WRITTEN."


def context_line(folded: int, kept: int, budget: int | None = None) -> str:
    """Return the explicit context turn budget line shown after compaction."""
    target = CONTEXT_TURN_BUDGET if budget is None else int(budget)
    return (f"context: {int(folded)} folded, {int(kept)} kept "
            f"(turn budget target: keep newest {target})")


def history_status_line(count: int) -> str:
    """Return the short /status row with the shown chat history count."""
    value = max(0, int(count))
    return f"history: {value} turn(s)"


def compact_summary_line(folded: int, folded_total: int, tasks: int,
                         chats: int, last_status: str | None = None) -> str:
    """Return one short summary line for turns folded by /compact."""
    status = str(last_status or "none")
    folded = int(folded)
    folded_total = int(folded_total)
    details = (f"{int(tasks)} tasks, {int(chats)} chat, status {status}"
               if folded == folded_total else
               f"total {folded_total}; {int(tasks)} tasks, {int(chats)} chat, status {status}")
    return f"Summary: folded {folded} turns into one line ({details})."


def compact_reply(level: str, folded: int, kept: int, budget: int | None = None) -> str:
    """Return the /compact fold message in the level voice."""
    spec = levels.get_level(level)
    target = CONTEXT_TURN_BUDGET if budget is None else int(budget)
    n = int(folded)
    k = int(kept)
    b = int(target)
    templates = {
        "Simple": "Compacted: folded {n} older turns, kept {k} (budget {b}).",
        "Smart": "Compacted. Folded {n} older turns; kept the newest {k} (budget {b}).",
        "Super": "Compacted! Folded {n} older turns; newest {k} kept. Budget: {b} turns.",
        "Ultra": "Compaction complete: folded {n} older turns, kept {k} (turn budget {b}).",
        "MAX": "MAX COMPACTED: FOLDED {n} OLDER TURNS, KEPT {k} (TURN BUDGET {b}).",
    }
    return templates[spec.name].format(n=n, k=k, b=b)


def compact_nothing_reply(level: str, kept: int, budget: int | None = None) -> str:
    """Return the /compact reply when no older turns need folding."""
    spec = levels.get_level(level)
    target = CONTEXT_TURN_BUDGET if budget is None else int(budget)
    k = int(kept)
    b = int(target)
    templates = {
        "Simple": "Nothing to fold: {k} turns fit in the {b}-turn budget.",
        "Smart": "Nothing to fold yet; {k} turns fit within the {b}-turn budget.",
        "Super": "Nothing to fold here. {k} turns are within the {b}-turn budget.",
        "Ultra": "Nothing to fold: {k} turns stay within the {b}-turn budget.",
        "MAX": "MAX HAS NOTHING TO FOLD: {k} TURNS FIT WITHIN THE {b}-TURN BUDGET.",
    }
    return templates[spec.name].format(k=k, b=b)


def new_reply(level: str) -> str:
    """Return the fresh-conversation reply in the level voice."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "New conversation. Old turns cleared; level and repo stay.",
        "Smart": "Fresh conversation started; old turns cleared. Level and repo stay.",
        "Super": "Fresh start! Old turns cleared; same level, same repo.",
        "Ultra": "New conversation initialized: context cleared, level and repo kept.",
        "MAX": "fresh board. same tools. go.",
    }
    return replies[spec.name]


def new_nothing_reply(level: str) -> str:
    """Return the /new reply when there is no conversation to clear."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "No conversation yet. Nothing to clear; board already fresh.",
        "Smart": "No conversation yet; nothing to clear, this board is already fresh.",
        "Super": "No conversation yet. Nothing to clear here; board already fresh.",
        "Ultra": "No conversation yet. Nothing to clear; the board is already fresh.",
        "MAX": "no conversation yet. nothing to clear. fresh board. go.",
    }
    return replies[spec.name]


def project_instruction_line(filename: str = "NAROTH.md", line_count: int = 0) -> str:
    """Return the status/startup line for a loaded project instruction file."""
    count = max(0, int(line_count))
    unit = "line" if count == 1 else "lines"
    return (f"instruction: {filename} loaded as session context "
            f"({count} {unit})")


def init_written_reply(level: str, filename: str = "NAROTH.md") -> str:
    """Return the /init creation reply in the level voice."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Wrote {name} with project instructions.",
        "Smart": "Done. I scanned the repo and wrote {name}.",
        "Super": "{name} written. Repo instructions are ready.",
        "Ultra": "Project instructions written to {name}.",
        "MAX": "MAX WROTE {name}. REPO INSTRUCTIONS READY.",
    }
    return replies[spec.name].format(name=filename)


def init_updated_reply(level: str, filename: str = "NAROTH.md") -> str:
    """Return the /init overwrite confirmation in the level voice."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Updated {name} with fresh project instructions.",
        "Smart": "Overwrote {name} with fresh project instructions.",
        "Super": "{name} refreshed; project instructions updated.",
        "Ultra": "{name} overwritten with updated project instructions.",
        "MAX": "MAX UPDATED {name}. PROJECT INSTRUCTIONS REFRESHED.",
    }
    return replies[spec.name].format(name=filename)


def init_overwrite_question(level: str, filename: str = "NAROTH.md") -> str:
    """Return the yes/no overwrite question for /init in the level voice."""
    spec = levels.get_level(level)
    questions = {
        "Simple": "{name} exists. Overwrite? y/yes overwrites; anything else keeps it.",
        "Smart": "{name} already exists. Overwrite it? Answer y or yes to replace it; anything else keeps it.",
        "Super": "{name} is already here. Overwrite? y/yes replaces; anything else keeps it.",
        "Ultra": "{name} already exists. Overwrite with a fresh file? y or yes overwrites; anything else keeps it.",
        "MAX": "MAX ASKS: {name} EXISTS. OVERWRITE? Y OR YES OVERWRITES; ANYTHING ELSE KEEPS IT.",
    }
    return questions[spec.name].format(name=filename)


def init_cancel_reply(level: str, reason: str, filename: str = "NAROTH.md") -> str:
    """Return the /init reply when an existing file is left untouched."""
    spec = levels.get_level(level)
    causes = {
        "declined": "Overwrite declined",
        "empty": "Empty answer",
        "eof": "End of input",
        "noninteractive": "Non-interactive input",
        "interrupted": "Prompt interrupted",
    }
    cause = causes.get(str(reason), "Overwrite not given")
    if spec.name == "Simple":
        return cause + ". {name} left untouched and unchanged.".format(name=filename)
    if spec.name == "Smart":
        return cause + ". I left {name} untouched; it is unchanged.".format(name=filename)
    if spec.name == "Super":
        return cause + ". No overwrite; {name} stays untouched and unchanged.".format(name=filename)
    if spec.name == "Ultra":
        return cause + "; {name} remains untouched and unchanged.".format(name=filename)
    return cause.upper() + ". {name} UNTOUCHED AND UNCHANGED.".format(name=filename)


def init_no_repo_reply(level: str) -> str:
    """Return the /init reply when no repository is selected."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "No repo yet. Use /repo <path> before /init.",
        "Smart": "No repository yet; choose one with /repo <path> before /init.",
        "Super": "No repo selected. Pick one with /repo <path>, then run /init.",
        "Ultra": "No repository selected. Use /repo <path> before /init.",
        "MAX": "NO REPO YET. USE /REPO <PATH> BEFORE /INIT.",
    }
    return replies[spec.name]


def init_error_reply(level: str, detail: str) -> str:
    """Return the /init error reply in the level voice."""
    spec = levels.get_level(level)
    clean = str(detail).replace("\r", " ").replace("\n", " ").strip()[:160]
    replies = {
        "Simple": "Could not write NAROTH.md: {detail}.",
        "Smart": "I could not update NAROTH.md: {detail}.",
        "Super": "NAROTH.md write failed: {detail}.",
        "Ultra": "Unable to write NAROTH.md: {detail}.",
        "MAX": "MAX COULD NOT WRITE NAROTH.md: {detail}.",
    }
    return replies[spec.name].format(detail=clean or "unknown error")


def _undo_clean(value, limit: int = 180) -> str:
    text = "".join(ch for ch in str(value) if ch >= " " and ch != "\x7f")
    return " ".join(text.split())[:limit] or "unknown path"


def undo_status_line(count: int, redo_count: int = 0) -> str:
    """Return the /status row that shows available undo and redo steps."""
    undo_value = max(0, int(count))
    redo_value = max(0, int(redo_count))
    return f"undo: {undo_value}  redo: {redo_value}"


def undo_no_repo_reply(level: str) -> str:
    """Return the /undo reply when no repository is selected."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "No repo yet. Use /repo <path> before /undo.",
        "Smart": "No repository yet; choose one with /repo <path> before /undo.",
        "Super": "No repo selected. Pick one with /repo <path>, then run /undo.",
        "Ultra": "No repository selected. Use /repo <path> before /undo.",
        "MAX": "NO REPO YET. USE /REPO <PATH> BEFORE /UNDO.",
    }
    return replies[spec.name]


def undo_empty_reply(level: str) -> str:
    """Return the /undo reply when the undo journal is empty."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Nothing to undo: the undo journal is empty.",
        "Smart": "There is nothing to undo yet; the undo journal is empty.",
        "Super": "Undo journal is empty. Nothing to take back.",
        "Ultra": "No undo steps are available; the journal is empty.",
        "MAX": "NOTHING TO UNDO. THE UNDO JOURNAL IS EMPTY.",
    }
    return replies[spec.name]


def undo_too_old_reply(level: str) -> str:
    """Return the /undo reply when the turn is too old to have a journal."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "That turn is too old to have an undo journal; the journal is empty, so nothing changed.",
        "Smart": "That turn is too old to have an undo journal; its journal is empty, so I left everything unchanged.",
        "Super": "Too old to undo: no journal exists for that turn (journal empty). Nothing changed.",
        "Ultra": "The last turn is too old to have a journal; its journal is empty and no files changed.",
        "MAX": "THAT TURN IS TOO OLD TO HAVE AN UNDO JOURNAL. JOURNAL EMPTY. NOTHING CHANGED.",
    }
    return replies[spec.name]


def undo_outside_repo_reply(level: str, path: str) -> str:
    """Return the /undo refusal when a path is outside the current repo."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Refusing undo: {path} is outside this repo, so nothing changed.",
        "Smart": "I can't undo that: {path} is outside this repo. No files changed.",
        "Super": "Undo refused: {path} is outside the repo; nothing was touched.",
        "Ultra": "Undo blocked because {path} is outside this repository; no changes made.",
        "MAX": "UNDO REFUSED: {path} IS OUTSIDE THIS REPO. NOTHING CHANGED.",
    }
    return replies[spec.name].format(path=clean)


def undo_protected_reply(level: str, path: str) -> str:
    """Return the /undo refusal when a path is protected."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Refusing undo: {path} is a protected path, so nothing changed.",
        "Smart": "I won't touch {path}: it is a protected path. No files changed.",
        "Super": "Undo refused: {path} is protected. Nothing was touched.",
        "Ultra": "Undo blocked because {path} is a protected path; no changes made.",
        "MAX": "UNDO REFUSED: {path} IS PROTECTED. NOTHING CHANGED.",
    }
    return replies[spec.name].format(path=clean)


def undo_error_reply(level: str, detail: str) -> str:
    """Return the /undo error reply in the level voice."""
    spec = levels.get_level(level)
    clean = _undo_clean(detail)
    replies = {
        "Simple": "Could not undo: {detail}.",
        "Smart": "I could not undo the last edit: {detail}.",
        "Super": "Undo failed: {detail}.",
        "Ultra": "Unable to undo the last edit: {detail}.",
        "MAX": "MAX COULD NOT UNDO: {detail}.",
    }
    return replies[spec.name].format(detail=clean)


def undo_header_reply(level: str, count: int) -> str:
    """Return the /undo header when files were restored."""
    spec = levels.get_level(level)
    value = max(0, int(count))
    unit = "file" if value == 1 else "files"
    replies = {
        "Simple": "Undid the last turn ({count} {unit} restored):",
        "Smart": "Undo complete for the last turn ({count} {unit} restored):",
        "Super": "Last turn undone ({count} {unit} restored):",
        "Ultra": "Undo summary for the last turn ({count} {unit} restored):",
        "MAX": "MAX UNDID THE LAST TURN ({count} {unit} RESTORED):",
    }
    return replies[spec.name].format(count=value, unit=unit)


def undo_restored_line(level: str, path: str, line_count: int) -> str:
    """Return the per-file /undo restore line with the line count."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    count = max(0, int(line_count))
    replies = {
        "Simple": "restored {path}: {count} lines put back",
        "Smart": "Restored {path}: {count} lines put back.",
        "Super": "{path} restored: {count} lines put back.",
        "Ultra": "Restored {path} with {count} lines put back.",
        "MAX": "MAX RESTORED {path}: {count} lines put back.",
    }
    return replies[spec.name].format(path=clean, count=count)


def undo_skip_changed_reply(level: str, path: str) -> str:
    """Return the /undo skip line for a file edited after Naroth wrote it."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Skipped {path}: it changed since Naroth wrote it and was left untouched.",
        "Smart": "Skipped {path}: the file changed since Naroth wrote it, so I left it untouched.",
        "Super": "{path} skipped: it changed since Naroth wrote it and stays untouched.",
        "Ultra": "Skipped {path} because it changed since Naroth wrote it; it remains untouched.",
        "MAX": "MAX SKIPPED {path}: IT CHANGED SINCE NAROTH WROTE IT. UNTOUCHED.",
    }
    return replies[spec.name].format(path=clean)


def undo_skip_missing_reply(level: str, path: str) -> str:
    """Return the /undo skip line for a file that is missing from disk."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Skipped {path}: the file is missing, so it was left untouched.",
        "Smart": "Skipped {path}; the file is missing, so I left it alone.",
        "Super": "{path} skipped: it is missing from disk and left untouched.",
        "Ultra": "Skipped {path} because the file is missing from disk; it remains untouched.",
        "MAX": "MAX SKIPPED {path}: FILE IS MISSING. UNTOUCHED.",
    }
    return replies[spec.name].format(path=clean)


def undo_skip_created_reply(level: str, path: str) -> str:
    """Return the /undo skip line for a file Naroth created."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Skipped {path}: it did not exist before this edit, and undo never deletes files.",
        "Smart": "Skipped {path}; Naroth created it, and undo never deletes files.",
        "Super": "{path} skipped: undo never deletes files, so it stays untouched.",
        "Ultra": "Skipped {path}: undo restores old bytes and never deletes files.",
        "MAX": "MAX SKIPPED {path}: UNDO NEVER DELETES FILES. UNTOUCHED.",
    }
    return replies[spec.name].format(path=clean)


def undo_skip_not_regular_reply(level: str, path: str) -> str:
    """Return the /undo skip line for a path that is not a regular file."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Skipped {path}: it is not a regular file, so undo left it untouched.",
        "Smart": "Skipped {path}; it is not a regular file and stays untouched.",
        "Super": "{path} skipped: not a regular file, left untouched.",
        "Ultra": "Skipped {path}: undo only restores regular files; it remains untouched.",
        "MAX": "MAX SKIPPED {path}: NOT A REGULAR FILE. UNTOUCHED.",
    }
    return replies[spec.name].format(path=clean)


def undo_skip_write_error_reply(level: str, path: str) -> str:
    """Return the /undo line when a file could not be restored."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Skipped {path}: the restore write failed.",
        "Smart": "I could not restore {path}; the write failed.",
        "Super": "{path} restore failed; file left untouched.",
        "Ultra": "Unable to restore {path}: write failed; file untouched.",
        "MAX": "MAX COULD NOT RESTORE {path}: WRITE FAILED. UNTOUCHED.",
    }
    return replies[spec.name].format(path=clean)


def redo_no_repo_reply(level: str) -> str:
    """Return the /redo reply when no repository is selected."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "No repo yet. Use /repo <path> before /redo.",
        "Smart": "No repository yet; choose one with /repo <path> before /redo.",
        "Super": "No repo selected. Pick one with /repo <path>, then run /redo.",
        "Ultra": "No repository selected. Use /repo <path> before /redo.",
        "MAX": "NO REPO YET. USE /REPO <PATH> BEFORE /REDO.",
    }
    return replies[spec.name]


def redo_empty_reply(level: str) -> str:
    """Return the /redo reply when there are no undone turns."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Nothing to redo: there are no undone turns.",
        "Smart": "Nothing to redo; no turns have been undone yet.",
        "Super": "Nothing to redo: the redo stack is empty.",
        "Ultra": "Nothing to redo: no undone turns are available.",
        "MAX": "NOTHING TO REDO. NO UNDONE TURNS.",
    }
    return replies[spec.name]


def redo_changed_reply(level: str, path: str) -> str:
    """Return the /redo refusal when a file changed since the undo."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Refusing redo: {path} changed since the undo, so nothing changed.",
        "Smart": "I can't redo that: {path} changed since the undo. No files changed.",
        "Super": "Redo refused: {path} changed since the undo; nothing was touched.",
        "Ultra": "Redo blocked because {path} changed since the undo; no changes made.",
        "MAX": "REDO REFUSED: {path} CHANGED SINCE THE UNDO. NOTHING CHANGED.",
    }
    return replies[spec.name].format(path=clean)


def redo_outside_repo_reply(level: str, path: str) -> str:
    """Return the /redo refusal when a path is outside the current repo."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Refusing redo: {path} is outside this repo, so nothing changed.",
        "Smart": "I can't redo that: {path} is outside this repo. No files changed.",
        "Super": "Redo refused: {path} is outside the repo; nothing was touched.",
        "Ultra": "Redo blocked because {path} is outside this repository; no changes made.",
        "MAX": "REDO REFUSED: {path} IS OUTSIDE THIS REPO. NOTHING CHANGED.",
    }
    return replies[spec.name].format(path=clean)


def redo_protected_reply(level: str, path: str) -> str:
    """Return the /redo refusal when a path is protected."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Refusing redo: {path} is a protected path, so nothing changed.",
        "Smart": "I won't redo {path}: it is a protected path. No files changed.",
        "Super": "Redo refused: {path} is protected. Nothing was touched.",
        "Ultra": "Redo blocked because {path} is a protected path; no changes made.",
        "MAX": "REDO REFUSED: {path} IS PROTECTED. NOTHING CHANGED.",
    }
    return replies[spec.name].format(path=clean)


def redo_error_reply(level: str, detail: str) -> str:
    """Return the /redo error reply in the level voice."""
    spec = levels.get_level(level)
    clean = _undo_clean(detail)
    replies = {
        "Simple": "Could not redo: {detail}.",
        "Smart": "I could not redo the last undone edit: {detail}.",
        "Super": "Redo failed: {detail}.",
        "Ultra": "Unable to redo the last undone edit: {detail}.",
        "MAX": "MAX COULD NOT REDO: {detail}.",
    }
    return replies[spec.name].format(detail=clean)


def redo_header_reply(level: str, count: int) -> str:
    """Return the /redo header when files were put back."""
    spec = levels.get_level(level)
    value = max(0, int(count))
    unit = "file" if value == 1 else "files"
    replies = {
        "Simple": "Redid the last undone turn ({count} {unit} restored):",
        "Smart": "Redo complete for the last undone turn ({count} {unit} restored):",
        "Super": "Last undone turn redone ({count} {unit} restored):",
        "Ultra": "Redo summary for the last undone turn ({count} {unit} restored):",
        "MAX": "MAX REDID THE LAST UNDONE TURN ({count} {unit} RESTORED):",
    }
    return replies[spec.name].format(count=value, unit=unit)


def redo_restored_line(level: str, path: str, line_count: int) -> str:
    """Return the per-file /redo restore line with the line count."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    count = max(0, int(line_count))
    replies = {
        "Simple": "redid {path}: {count} lines put back",
        "Smart": "Redid {path}: {count} lines put back.",
        "Super": "{path} redone: {count} lines put back.",
        "Ultra": "Redid {path} with {count} lines put back.",
        "MAX": "MAX REDID {path}: {count} lines put back.",
    }
    return replies[spec.name].format(path=clean, count=count)


def diff_status_line(count: int) -> str:
    """Return the short /status diff row with the changed file count."""
    value = max(0, int(count))
    return f"diff: {value} file(s)"


def diff_no_repo_reply(level: str) -> str:
    """Return the /diff refusal when no repository is selected."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "No repo selected and not a git repo. Use /repo <path>; no diff shown.",
        "Smart": "No repository selected; not a git repo. Use /repo <path>; no diff shown.",
        "Super": "No repo yet; not a git repo. Pick /repo <path> first; no diff shown.",
        "Ultra": "No repo selected; not a git repo. Use /repo <path>; no diff shown.",
        "MAX": "NO REPO YET; NOT A GIT REPO. USE /REPO <PATH>; NO DIFF SHOWN.",
    }
    return replies[spec.name]


def diff_not_git_reply(level: str) -> str:
    """Return the /diff refusal when the target is not a git repository."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "This is not a git repo, so /diff cannot compare changes. No diff shown.",
        "Smart": "This folder is not a git repo; /diff needs Git history. No diff shown.",
        "Super": "Not a git repo. /diff has nothing to compare. No diff shown.",
        "Ultra": "Refused: this is not a git repository, so /diff cannot compare changes. No diff shown.",
        "MAX": "NOT A GIT REPO. /DIFF CANNOT COMPARE CHANGES. NO DIFF SHOWN.",
    }
    return replies[spec.name]


def diff_no_base_reply(level: str) -> str:
    """Return the /diff refusal when Naroth has no base commit to compare with."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Naroth has no base commit to compare with. No diff shown.",
        "Smart": "Naroth has no base commit to compare with, so there is no diff to show.",
        "Super": "No base commit to compare with. /diff stays quiet.",
        "Ultra": "Refused: Naroth has no base commit to compare with. No diff shown.",
        "MAX": "NO BASE COMMIT TO COMPARE WITH. NO DIFF SHOWN.",
    }
    return replies[spec.name]


def diff_outside_repo_reply(level: str, path: str) -> str:
    """Return the /diff refusal when a path is outside the current repo."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Refusing /diff: {path} is outside this repo. No diff shown.",
        "Smart": "I can't diff {path}: it is outside this repo. No diff shown.",
        "Super": "/diff refused: {path} is outside the repo. No diff shown.",
        "Ultra": "Refused: {path} is outside this repository, so no diff is shown.",
        "MAX": "DIFF REFUSED: {path} IS OUTSIDE THIS REPO. NO DIFF SHOWN.",
    }
    return replies[spec.name].format(path=clean)


def diff_protected_reply(level: str, path: str) -> str:
    """Return the /diff refusal when a path is protected."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "Refusing /diff: {path} is a protected path. No diff shown.",
        "Smart": "I won't diff {path}: it is a protected path. No diff shown.",
        "Super": "/diff refused: {path} is protected. No diff shown.",
        "Ultra": "Refused: {path} is a protected path, so no diff is shown.",
        "MAX": "DIFF REFUSED: {path} IS PROTECTED. NO DIFF SHOWN.",
    }
    return replies[spec.name].format(path=clean)


def diff_path_no_change_reply(level: str, path: str) -> str:
    """Return the /diff reply when the named file has no change to show."""
    spec = levels.get_level(level)
    clean = _undo_clean(path)
    replies = {
        "Simple": "No change in {path}. No diff to show.",
        "Smart": "There is no change in {path}, so no diff is shown.",
        "Super": "No change for {path}. No diff to show.",
        "Ultra": "No change is pending or applied for {path}; no diff shown.",
        "MAX": "NO CHANGE FOR {path}. NO DIFF TO SHOW.",
    }
    return replies[spec.name].format(path=clean)


def diff_usage_reply(level: str) -> str:
    """Return the /diff usage line for an unsupported argument."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Use /diff, /diff <path>, or /diff --stat.",
        "Smart": "Use /diff, /diff <path> to check one file, or /diff --stat for counts.",
        "Super": "/diff takes an optional path or --stat. Try /diff --stat.",
        "Ultra": "Usage: /diff [PATH] or /diff --stat. No diff shown.",
        "MAX": "USE /DIFF [PATH] OR /DIFF --STAT. NO DIFF SHOWN.",
    }
    return replies[spec.name]


def diff_error_reply(level: str, detail: str) -> str:
    """Return a clear /diff error line in the level voice."""
    spec = levels.get_level(level)
    clean = _undo_clean(detail)
    replies = {
        "Simple": "Could not read the diff: {detail}. No diff shown.",
        "Smart": "I could not read the diff: {detail}. No diff shown.",
        "Super": "/diff failed: {detail}. No diff shown.",
        "Ultra": "Unable to read the diff: {detail}. No diff shown.",
        "MAX": "MAX COULD NOT READ THE DIFF: {detail}. NO DIFF SHOWN.",
    }
    return replies[spec.name].format(detail=clean)


def resume_reply(level: str, repo) -> str:
    """Return the one-line session-resume message in the level voice."""
    spec = levels.get_level(level)
    raw = str(repo)
    path = "".join(ch if ch >= " " and ch != "\x7f" else " " for ch in raw)
    path = path.strip()[:1000] or "unknown repo"
    replies = {
        "Simple": "Resumed session: repo {path} at level {level}.",
        "Smart": "Resumed your last session: repo {path}, level {level}.",
        "Super": "Session resumed! Repo {path}, level {level}.",
        "Ultra": "Session resumed: repository {path}, level {level}.",
        "MAX": "MAX RESUMED SESSION: REPO {path}, LEVEL {level}.",
    }
    return replies[spec.name].format(path=path, level=spec.name)


def clear_reply(level: str) -> str:
    """Return the /clear confirmation in the level voice."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Chat history cleared. Level, repo, and undo stay.",
        "Smart": "Chat context and shown history cleared. Level, repo, undo stay.",
        "Super": "Chat wiped clean: history and context cleared; level, repo, undo stay.",
        "Ultra": "Chat context and visible history cleared; level, repo, undo preserved.",
        "MAX": "MAX CLEARED CHAT CONTEXT AND SHOWN HISTORY. LEVEL, REPO, UNDO STAY.",
    }
    return replies[spec.name]


def clear_usage_reply(level: str) -> str:
    """Return the /clear refusal when extra arguments are given."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "/clear takes no extra arguments. Nothing cleared.",
        "Smart": "/clear does not take extra arguments. Nothing was cleared.",
        "Super": "No extras for /clear. Use it alone; nothing cleared.",
        "Ultra": "Refused: /clear takes no arguments or extra text. Nothing cleared.",
        "MAX": "REFUSED: /CLEAR TAKES NO ARGUMENTS OR EXTRA TEXT. NOTHING CLEARED.",
    }
    return replies[spec.name]


def clear_approval_waiting_reply(level: str) -> str:
    """Return the /clear refusal while an approval prompt is pending."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Approval is waiting. Answer it before /clear; nothing cleared.",
        "Smart": "An approval is waiting. Finish that prompt before /clear; nothing cleared.",
        "Super": "Hold on: approval is waiting. Answer it first; nothing cleared.",
        "Ultra": "Refused: approval is pending. Resolve it before /clear; nothing cleared.",
        "MAX": "REFUSED: APPROVAL IS WAITING. ANSWER IT BEFORE /CLEAR. NOTHING CLEARED.",
    }
    return replies[spec.name]


def clear_command_running_reply(level: str) -> str:
    """Return the /clear refusal while a command or task is still running."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "A command is still running. Wait, then /clear; nothing cleared.",
        "Smart": "A command is still running, so nothing was cleared. Wait, then /clear.",
        "Super": "Easy: a command is still running. Let it finish; nothing cleared.",
        "Ultra": "Refused: a command is still running. Wait before /clear; nothing cleared.",
        "MAX": "REFUSED: A COMMAND IS STILL RUNNING. WAIT BEFORE /CLEAR. NOTHING CLEARED.",
    }
    return replies[spec.name]


def sessions_line(level: str, number: int, session_level: str,
                  repo_name: str, prompt: str) -> str:
    """Return one /sessions list line in the current level voice."""
    spec = levels.get_level(level)
    values = {
        "number": number,
        "session_level": str(session_level),
        "repo_name": str(repo_name),
        "prompt": str(prompt),
    }
    templates = {
        "Simple": "Session {number}: level {session_level}, repo {repo_name} - {prompt}",
        "Smart": "#{number} [{session_level}] {repo_name}: {prompt}",
        "Super": "Session {number} | level {session_level} | repo {repo_name} | {prompt}",
        "Ultra": "session {number} :: {session_level} :: {repo_name} :: {prompt}",
        "MAX": "SESSION {number} | LEVEL {session_level} | REPO {repo_name} | {prompt}",
    }
    return templates[spec.name].format(**values)


def sessions_empty_reply(level: str) -> str:
    """Return the /sessions reply when no saved sessions exist."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "No saved sessions yet.",
        "Smart": "You have no saved sessions yet.",
        "Super": "No saved sessions on the board yet.",
        "Ultra": "No saved sessions are available.",
        "MAX": "MAX HAS NO SAVED SESSIONS YET.",
    }
    return replies[spec.name]


def sessions_removed_reply(level: str, number: int) -> str:
    """Return the /sessions remove confirmation in the level voice."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Removed session {number}.",
        "Smart": "Session {number} was removed.",
        "Super": "Session {number} cleared out.",
        "Ultra": "Session {number} removed from storage.",
        "MAX": "MAX REMOVED SESSION {number}.",
    }
    return replies[spec.name].format(number=number)


def sessions_in_use_reply(level: str, number: int) -> str:
    """Return the plain refusal when removing the session in use."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Session {number} is in use and cannot be removed. Switch sessions first.",
        "Smart": "Session {number} is in use, so it stays. Switch to another session first.",
        "Super": "Session {number} is in use. Can't remove it; switch sessions first.",
        "Ultra": "Refused: session {number} is in use and cannot be removed. Switch sessions first.",
        "MAX": "REFUSED: SESSION {number} IS IN USE AND CANNOT BE REMOVED. SWITCH SESSIONS FIRST.",
    }
    return replies[spec.name].format(number=number)


def sessions_missing_reply(level: str, number: int) -> str:
    """Return the plain refusal when a numbered session does not exist."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Session {number} does not exist; nothing removed.",
        "Smart": "I could not find session {number}; nothing was removed.",
        "Super": "No session {number} here; nothing removed.",
        "Ultra": "Session {number} was not found; nothing removed.",
        "MAX": "MAX COULD NOT FIND SESSION {number}; NOTHING REMOVED.",
    }
    return replies[spec.name].format(number=number)


def sessions_limit_reply(level: str, free_number: int) -> str:
    """Return the plain refusal when the 20-session cap is reached."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Session limit 20 reached; session not saved. Run /sessions remove {free} to free a slot.",
        "Smart": "The 20-session limit is full, so this session was not saved. Run /sessions remove {free} to free a slot.",
        "Super": "20 sessions is the cap. Free one with /sessions remove {free}, then try again.",
        "Ultra": "Saved session limit reached (20). Run /sessions remove {free} to free a numbered slot.",
        "MAX": "MAX HIT THE 20-SESSION LIMIT; THIS SESSION WAS NOT SAVED. RUN /SESSIONS REMOVE {free} TO FREE A SLOT.",
    }
    return replies[spec.name].format(free=free_number)


def sessions_usage_reply(level: str) -> str:
    """Return plain usage for /sessions commands."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "Use /sessions to list, /sessions <n> to resume, or /sessions remove <n> to remove.",
        "Smart": "Try /sessions, /sessions <n>, or /sessions remove <n> with a positive session number.",
        "Super": "Usage: /sessions, /sessions <n>, or /sessions remove <n>.",
        "Ultra": "Command syntax: /sessions | /sessions <n> | /sessions remove <n>.",
        "MAX": "USE /SESSIONS, /SESSIONS <N>, OR /SESSIONS REMOVE <N> WITH A POSITIVE SESSION NUMBER.",
    }
    return replies[spec.name]


def sessions_pending_reply(level: str) -> str:
    """Return the refusal while an approval or command is still active."""
    spec = levels.get_level(level)
    replies = {
        "Simple": "A task or approval is still active. Finish it before changing sessions; current chat unchanged.",
        "Smart": "An approval or command is still active. Finish it before changing sessions; current chat unchanged.",
        "Super": "Hold on: work is still active. Finish it before changing sessions; current chat unchanged.",
        "Ultra": "Refused: an approval or command is pending. Resolve it before changing sessions; current chat unchanged.",
        "MAX": "REFUSED: AN APPROVAL OR COMMAND IS PENDING. RESOLVE IT BEFORE CHANGING SESSIONS. CURRENT CHAT UNCHANGED.",
    }
    return replies[spec.name]


def one_shot_summary_line(level: str, *, status: str, changed_files=None,
                          tests_run: int = 0, tests_passed: int = 0,
                          tests_failed: int = 0, message: str = "") -> str:
    """Return one level-voice summary line for a one-shot prompt run."""
    spec = levels.get_level(level)

    def clean(value, limit: int = 160) -> str:
        text = "".join(ch if ch >= " " and ch != "\x7f" else " " for ch in str(value or ""))
        text = " ".join(text.split())
        return text[:limit].rstrip()

    status_text = clean(status) or "unknown"
    if status_text == "passed_untrusted":
        status_text = "not_verified"
    changed = []
    if isinstance(changed_files, (list, tuple)):
        changed = [clean(item) for item in changed_files if str(item).strip()]
    if not changed:
        changed_text = "none"
    else:
        changed_text = ", ".join(changed[:3])
        if len(changed) > 3:
            changed_text += f" +{len(changed) - 3} more"
    run = max(0, int(tests_run))
    passed = max(0, int(tests_passed))
    failed = max(0, int(tests_failed))
    msg = clean(message, 240)
    values = {
        "status": status_text,
        "STATUS": status_text.upper(),
        "changed": changed_text,
        "run": run,
        "passed": passed,
        "failed": failed,
        "message": msg,
    }
    templates = {
        "Simple": "Task {status}: changed {changed}; tests {passed} passed, {failed} failed, {run} run.",
        "Smart": "One-shot result: {status} | changed: {changed} | tests: {run} run, {passed} passed, {failed} failed.",
        "Super": "Super one-shot {status} > changed {changed} > tests {passed}/{run} passed, {failed} failed.",
        "Ultra": "Ultra one-shot summary: status {status}; changed {changed}; tests run {run}, passed {passed}, failed {failed}.",
        "MAX": "MAX ONE-SHOT RESULT: {STATUS}; CHANGED {changed}; TESTS {run} RUN, {passed} PASSED, {failed} FAILED.",
    }
    if status_text == "not_verified":
        templates = {
            "Simple": "Task not_verified: changed {changed}; tests reported a pass, but the run is not verified.",
            "Smart": "One-shot result: not_verified | changed: {changed} | tests reported a pass, but the run is not verified.",
            "Super": "Super one-shot not_verified > changed {changed} > tests reported a pass, but the run is not verified.",
            "Ultra": "Ultra one-shot summary: status not_verified; changed {changed}; tests reported a pass, but the run is not verified.",
            "MAX": "MAX ONE-SHOT RESULT: NOT_VERIFIED; CHANGED {changed}; TESTS REPORTED A PASS, BUT THE RUN IS NOT VERIFIED.",
        }
    line = templates[spec.name].format(**values)
    if msg:
        line += " " + (msg.upper() if spec.name == "MAX" else msg)
    return line
