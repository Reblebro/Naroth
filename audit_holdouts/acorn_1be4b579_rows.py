"""Fresh hidden holdout rows and over-refusal checks for Acorn at 1be4b579cea0ee3e2b0bab93149c9f5f226e1865."""

ROWS = []


def add(rid, category, note, source, expected=None, source_hex=None):
    item = {"id": rid, "category": category, "note": note, "expected": expected or {}}
    if source_hex is not None:
        item["source_hex"] = source_hex
    else:
        item["source"] = source
    ROWS.append(item)


CHECKED = lambda n=1: {"status": "checked", "matched_calls": n}
REFUSED_INDIRECT = {
    "status": "unsupported_source",
    "reason": "module name may be rebound through an indirect call",
}

# --- 10 indirect-call plus rebind rows, must refuse with the indirect reason ---

add("R01", "refuse-indirect", "lambda stored in a dict plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
handlers = {"go": lambda: swap()}
handlers["go"]()
sample.f(1)
""", REFUSED_INDIRECT)

add("R02", "refuse-indirect", "staticmethod plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
class Box:
    act = staticmethod(swap)
Box.act()
sample.f(2)
""", REFUSED_INDIRECT)

add("R03", "refuse-indirect", "class attribute holding a function plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
class Registry:
    action = swap
getattr(Registry, "action")()
sample.f(3)
""", REFUSED_INDIRECT)

add("R04", "refuse-indirect", "callback in a set plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
callbacks = {swap}
for callback in callbacks:
    callback()
sample.f(4)
""", REFUSED_INDIRECT)

add("R05", "refuse-indirect", "nested getattr chain plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
class Deep:
    class Inner:
        fn = staticmethod(swap)
getattr(getattr(Deep, "Inner"), "fn")()
sample.f(5)
""", REFUSED_INDIRECT)

add("R06", "refuse-indirect", "partial plus global rebind", """\
import sample
import other
from functools import partial
def swap():
    global sample
    sample = other
run = partial(swap)
run()
sample.f(6)
""", REFUSED_INDIRECT)

add("R07", "refuse-indirect", "operator module call plus global rebind", """\
import sample
import other
import operator
def swap():
    global sample
    sample = other
operator.call(swap)
sample.f(7)
""", REFUSED_INDIRECT)

add("R08", "refuse-indirect", "bound method in a list plus global rebind", """\
import sample
import other
class Switcher:
    def flip(self):
        global sample
        sample = other
box = Switcher()
ops = [box.flip]
ops[0]()
sample.f(8)
""", REFUSED_INDIRECT)

add("R09", "refuse-indirect", "importlib reload and attribute call plus global rebind", """\
import sample
import other
import importlib
def swap():
    global sample
    sample = other
mod = importlib.import_module("sample")
mod = importlib.reload(mod)
mod.f(1)
sample.f(9)
""", REFUSED_INDIRECT)

add("R10", "refuse-indirect", "decorator that rebinds plus global rebind", """\
import sample
import other
def rebinder(fn):
    global sample
    sample = other
    return fn
@rebinder
def work():
    return 1
sample.f(10)
""", REFUSED_INDIRECT)

# --- 10 must-stay-clean rows: indirect calls, no rebind of the audited name ---

add("S01", "clean", "dict dispatch call, audited name never rebound", """\
import sample
def helper():
    return 1
table = {"h": helper}
table["h"]()
sample.f(1)
""", CHECKED(1))

add("S02", "clean", "lambda stored in dict, audited name never rebound", """\
import sample
run = {"go": lambda: 1}
run["go"]()
sample.f(2)
""", CHECKED(1))

add("S03", "clean", "callback in a set, audited name never rebound", """\
import sample
def helper():
    return 1
callbacks = {helper}
for cb in callbacks:
    cb()
sample.f(3)
""", CHECKED(1))

add("S04", "clean", "getattr call, audited name never rebound", """\
import sample
import types
box = types.SimpleNamespace(fn=lambda: 1)
getattr(box, "fn")()
sample.f(4)
""", CHECKED(1))

add("S05", "clean", "function passed as argument, audited name never rebound", """\
import sample
def helper():
    return 1
def call_it(fn):
    fn()
call_it(helper)
sample.f(5)
""", CHECKED(1))

add("S06", "clean", "importlib import_module attribute call, no rebind", """\
import sample
import importlib
mod = importlib.import_module("json")
mod.dumps({})
sample.f(6)
""", CHECKED(1))

add("S07", "clean", "indirect call plus module rebind of a different name", """\
import sample
import other
def swap():
    global spare
    spare = other
spare = None
table = {"swap": swap}
table["swap"]()
sample.f(7)
""", CHECKED(1))

add("S08", "clean", "indirect call plus global rebind of a different alias", """\
import sample as lib
import other as alt
def swap():
    global alt
    alt = None
hooks = [swap]
hooks[0]()
lib.f(8)
""", CHECKED(1))

add("S09", "clean", "staticmethod and operator call plus unrelated module rebind", """\
import sample
import operator
def helper():
    return 1
class Tools:
    act = staticmethod(helper)
operator.call(helper)
other = 5
sample.f(9)
""", CHECKED(1))

add("S10", "clean", "bound method list and partial plus unrelated global rebind", """\
import sample
import other
from functools import partial
class Box:
    def act(self):
        return 1
def reset():
    global scratch
    scratch = other
scratch = None
items = [Box().act]
partial(reset)()
items[0]()
sample.f(10)
""", CHECKED(1))

# --- 5 bad-input rows: must stay a clean acorn error ---

add("X01", "bad-input", "deep parenthesis nesting, new depth", "(" * 3500 + "1" + ")" * 3500 + "\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("X02", "bad-input", "huge unary minus chain, new length", "-" * 45000 + "1\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("X03", "bad-input", "invalid UTF-8 bytes, new payload", None,
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "UTF-8"],
     "stderr_not_contains": ["Traceback (most recent call last)"]},
    source_hex=(b"import sample\nx = '\x80\x81'\nsample.f(1)\n").hex())

add("X04", "bad-input", "null byte in comment", "import sample\n# \x00 note\nsample.f(1)\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "null"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("X05", "bad-input", "very long string line above source limit", "label = '" + "a" * 75000 + "'\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "source limit"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

# --- over-refusal checks: must stay checked when they cannot affect the call ---

OVER_REFUSAL = []


def add_over(rid, note, source):
    OVER_REFUSAL.append({"id": rid, "category": "over-refusal", "note": note, "source": source,
                         "expected": CHECKED(1)})


add_over("O01", "local variable same name in a function plus indirect call", """\
import sample
import other
def local_shadow():
    sample = other
    return sample
handlers = {"go": lambda: 1}
handlers["go"]()
sample.f(1)
""")

add_over("O02", "indirect call inside an unrelated function, no rebind", """\
import sample
def unused():
    table = {"x": lambda: 1}
    table["x"]()
sample.f(2)
""")

add_over("O03", "class attribute same name in an unrelated class plus indirect call", """\
import sample
import other
class Holder:
    sample = other
handlers = {"go": lambda: 1}
handlers["go"]()
sample.f(3)
""")

add_over("O04", "local del same name in a function plus indirect call", """\
import sample
import other
def local_wipe():
    sample = other
    del sample
items = [lambda: 1]
items[0]()
sample.f(4)
""")

add_over("O05", "method name same as module in an unrelated class plus indirect call", """\
import sample
import types
class Holder:
    def sample(self):
        return 0
box = types.SimpleNamespace(fn=lambda: 1)
getattr(box, "fn")()
sample.f(5)
""")

add_over("O06", "local rebind inside never-called function plus global rebind of other", """\
import sample
import other
def local_shadow():
    sample = other
def swap():
    global spare
    spare = other
spare = None
callbacks = [lambda: 1]
callbacks[0]()
sample.f(6)
""")
