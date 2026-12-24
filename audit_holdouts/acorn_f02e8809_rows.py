"""Fresh hidden rows for Acorn at f02e8809f022bc3c72cbfd71982411f825d9166d."""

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

# --- 8 new indirect-call plus rebind rows, must refuse ---

add("N01", "refuse-indirect", "decorator factory call with arguments plus global rebind", """\
import sample
import other
def factory(tag):
    def inner(fn):
        return fn
    return inner
def swap():
    global sample
    sample = other
@factory("x")
def work():
    return 1
sample.f(1)
""", REFUSED_INDIRECT)

add("N02", "refuse-indirect", "functools.wraps decorator plus global rebind", """\
import sample
import other
from functools import wraps
def rebinder(fn):
    global sample
    sample = other
    @wraps(fn)
    def inner(*args, **kwargs):
        return fn(*args, **kwargs)
    return inner
@rebinder
def work():
    return 1
sample.f(2)
""", REFUSED_INDIRECT)

add("N03", "refuse-indirect", "decorator on a class plus global rebind", """\
import sample
import other
def tag(cls):
    return cls
def swap():
    global sample
    sample = other
@tag
class Box:
    pass
sample.f(3)
""", REFUSED_INDIRECT)

add("N04", "refuse-indirect", "staticmethod inside a decorator plus global rebind", """\
import sample
import other
def deco(fn):
    global sample
    sample = other
    return staticmethod(fn)
class Box:
    @deco
    def act():
        return 1
sample.f(4)
""", REFUSED_INDIRECT)

add("N05", "refuse-indirect", "exec of a rebinding string plus subscript call", """\
import sample
import other
handlers = {"go": lambda: 1}
handlers["go"]()
exec("sample = other")
sample.f(5)
""", REFUSED_INDIRECT)

add("N06", "refuse-indirect", "function object in a tuple plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
callbacks = (swap,)
for cb in callbacks:
    cb()
sample.f(6)
""", REFUSED_INDIRECT)

add("N07", "refuse-indirect", "class attribute holding a function called directly plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
class Box:
    action = swap
Box.action()
sample.f(7)
""", REFUSED_INDIRECT)

add("N08", "refuse-indirect", "class-body global rebind after call plus decorator factory", """\
import sample
import other
def factory(tag):
    return lambda fn: fn
@factory("x")
def work():
    return 1
sample.f(8)
class Switch:
    global sample
    sample = other
""", REFUSED_INDIRECT)

# --- 8 must-stay-clean rows ---

add("C01", "clean", "class attribute same name plus dict lambda call", """\
import sample
import other
class Holder:
    sample = other
    nick = "x"
handlers = {"go": lambda: 1}
handlers["go"]()
sample.f(1)
""", CHECKED(1))

add("C02", "clean", "method name same as module plus list lambda call", """\
import sample
class Holder:
    def sample(self):
        return 1
run = [lambda: 1]
run[0]()
sample.f(2)
""", CHECKED(1))

add("C03", "clean", "function parameter named sample plus dict lambda call", """\
import sample
def local_only(sample):
    return sample
handlers = {"go": lambda: 1}
handlers["go"]()
sample.f(3)
""", CHECKED(1))

add("C04", "clean", "decorator that does not rebind", """\
import sample
def deco(fn):
    return fn
@deco
def work():
    return 1
sample.f(4)
""", CHECKED(1))

add("C05", "clean", "decorator factory with arguments that does not rebind", """\
import sample
def factory(tag):
    def deco(fn):
        return fn
    return deco
@factory("x")
def work():
    return 1
sample.f(5)
""", CHECKED(1))

add("C06", "clean", "bare global declaration without assignment plus callback list", """\
import sample
def announce():
    global sample
callbacks = [lambda: 1]
callbacks[0]()
sample.f(6)
""", CHECKED(1))

add("C07", "clean", "staticmethod in a class called through getattr, no rebind", """\
import sample
def helper():
    return 1
class Box:
    act = staticmethod(helper)
getattr(Box, "act")()
sample.f(7)
""", CHECKED(1))

add("C08", "clean", "decorated class with method named sample, no rebind", """\
import sample
def tag(cls):
    return cls
@tag
class Box:
    def sample(self):
        return 1
sample.f(8)
""", CHECKED(1))

# --- 4 bad-input rows: must stay a clean acorn error ---

add("X01", "bad-input", "invalid function syntax", "import sample\ndef broken(:\n    pass\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("X02", "bad-input", "deep parenthesis nesting, new depth", "(" * 4200 + "1" + ")" * 4200 + "\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("X03", "bad-input", "invalid UTF-8 bytes, new payload", None,
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "UTF-8"],
     "stderr_not_contains": ["Traceback (most recent call last)"]},
    source_hex=(b"import sample\nx = '\xff'\nsample.f(1)\n").hex())

add("X04", "bad-input", "null byte in code line", "import sample\nx = 1\x00\nsample.f(1)\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "null"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})
