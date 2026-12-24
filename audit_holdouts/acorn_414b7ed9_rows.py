"""50 fresh hidden holdout rows for Acorn at 414b7ed9e659f3ccbad29b644b214a66a1c5b0b2."""

ROWS = []


def add(rid, category, note, source, expected=None, source_hex=None):
    item = {"id": rid, "category": category, "note": note, "expected": expected or {}}
    if source_hex is not None:
        item["source_hex"] = source_hex
    else:
        item["source"] = source
    ROWS.append(item)


CHECKED = lambda n=1: {"status": "checked", "matched_calls": n}
REFUSED = {"status": "unsupported_source", "reason_nonempty": True}

# --- 20 rows: the two fixed shapes, generalised ---

add("A01", "flow", "module-level if/elif/else all import", """\
if first:
    import sample
elif second:
    import sample
else:
    import sample
sample.f(3)
""", CHECKED(1))

add("A02", "flow", "module-level if/elif with empty else leaves path unbound", """\
if alpha:
    import sample
elif beta:
    import sample
else:
    pass
sample.f(4)
""", REFUSED)

add("A03", "flow", "try/except/else all paths import", """\
try:
    import sample
except ValueError:
    import sample
else:
    import sample
sample.f(5)
""", CHECKED(1))

add("A04", "flow", "try/except/finally with finally import", """\
try:
    work()
except Exception:
    pass
finally:
    import sample
sample.f(6)
""", CHECKED(1))

add("A05", "flow", "try/except/finally without all-path import", """\
try:
    import sample
except Exception:
    pass
finally:
    cleanup()
sample.f(7)
""", REFUSED)

add("A06", "flow", "for body import with break path", """\
for item in items:
    import sample
    if item == 9:
        break
sample.f(8)
""", REFUSED)

add("A07", "flow", "while body and else both import without break", """\
count = 0
while count < limit:
    import sample
    count += 1
else:
    import sample
sample.f(9)
""", CHECKED(1))

add("A08", "flow", "while break before import leaves path unbound", """\
while ready:
    if stop:
        break
    import sample
sample.f(10)
""", REFUSED)

add("A09", "flow", "with body import", """\
with open(path) as handle, lock:
    import sample
sample.f(11)
""", CHECKED(1))

add("A10", "flow", "match exhaustive wildcard cases all import", """\
match kind:
    case "a":
        import sample
    case _:
        import sample
sample.f(12)
""", CHECKED(1))

add("A11", "flow", "match guarded wildcard is not exhaustive", """\
match kind:
    case "a":
        import sample
    case _ if flag:
        import sample
sample.f(13)
""", REFUSED)

add("A12", "flow", "match irrefutable capture case all import", """\
match value:
    case 1:
        import sample
    case other:
        import sample
sample.f(14)
""", CHECKED(1))

add("A13", "rebind", "global rebind through two wrapper calls", """\
import sample
import other
def mutate():
    global sample
    sample = other
def inner():
    mutate()
def outer():
    inner()
outer()
sample.f(15)
""", REFUSED)

add("A14", "rebind", "global del through two wrapper calls", """\
import sample
def erase():
    global sample
    del sample
def middle():
    erase()
def start():
    middle()
start()
sample.f(16)
""", REFUSED)

add("A15", "rebind", "alias global rebind through two wrappers", """\
import sample as lib
import other
def swap():
    global lib
    lib = other
def one():
    swap()
def two():
    one()
two()
lib.f(17)
""", REFUSED)

add("A16", "rebind", "module-level del after import", """\
import sample
unrelated = 1
del sample
sample.f(18)
""", REFUSED)

add("A17", "rebind", "module-level rebind before later import", """\
sample = build()
import sample
sample.f(19)
""", REFUSED)

add("A18", "rebind", "module-level tuple rebind after import", """\
import sample
import other
(sample, spare) = (other, None)
sample.f(20)
""", REFUSED)

add("A19", "rebind", "class body method shadows name before class-body call", """\
import sample
class Holder:
    def sample(self):
        return 0
    outcome = sample.f(22)
""", REFUSED)

add("A20", "rebind", "class body global rebind before top-level call", """\
import sample
import other
class Switch:
    global sample
    sample = other
sample.f(23)
""", REFUSED)

# --- 15 rows: the three shapes Acorn Dev says it does not prove ---

add("B01", "limit-alias", "conditionally bound alias in if", """\
if flag:
    import sample as lib
lib.f(1)
""", REFUSED)

add("B02", "limit-alias", "conditionally bound alias in try/except", """\
try:
    import sample as lib
except Exception:
    import sample as lib
lib.f(2)
""", REFUSED)

add("B03", "limit-alias", "conditionally bound alias in with", """\
with ctx():
    import sample as lib
lib.f(3)
""", REFUSED)

add("B04", "limit-alias", "conditionally bound alias in loop", """\
for item in items:
    import sample as lib
lib.f(4)
""", REFUSED)

add("B05", "limit-alias", "alias imported inside function", """\
def make():
    import sample as lib
    return lib
make()
lib.f(5)
""", REFUSED)

add("B06", "limit-dynamic", "rebind called through dict dispatch", """\
import sample
import other
def swap():
    global sample
    sample = other
table = {"swap": swap}
table["swap"]()
sample.f(10)
""", REFUSED)

add("B07", "limit-dynamic", "rebind called through stored callback list", """\
import sample
import other
def swap():
    global sample
    sample = other
hooks = [swap]
hooks[0]()
sample.f(11)
""", REFUSED)

add("B08", "limit-dynamic", "rebind called through getattr on namespace", """\
import sample
import other
import types
def swap():
    global sample
    sample = other
box = types.SimpleNamespace(fn=swap)
getattr(box, "fn")()
sample.f(12)
""", REFUSED)

add("B09", "limit-dynamic", "rebind passed as callback to wrapper", """\
import sample
import other
def swap():
    global sample
    sample = other
def call_later(callback):
    callback()
call_later(swap)
sample.f(13)
""", REFUSED)

add("B10", "limit-dynamic", "rebind called through importlib module lookup", """\
import sample
import other
def swap():
    global sample
    sample = other
import importlib
mod = importlib.import_module("__main__")
try:
    mod.swap()
except AttributeError:
    pass
sample.f(14)
""", REFUSED)

add("B11", "limit-deferred", "lambda created under wildcard, called after import", """\
from other import *
late = lambda: sample.f(1)
import sample
late()
""", REFUSED)

add("B12", "limit-deferred", "generator body under wildcard, iterated after import", """\
from other import *
def gen():
    yield sample.f(2)
import sample
list(gen())
""", REFUSED)

add("B13", "limit-deferred", "comprehension under wildcard before import", """\
from other import *
values = [sample.f(n) for n in range(3)]
import sample
""", REFUSED)

add("B14", "limit-deferred", "nested wildcard inside function with comprehension", """\
import sample
def helper():
    from other import *
    return [sample.f(1) for _ in range(1)]
helper()
""", REFUSED)

add("B15", "limit-deferred", "lambda under wildcard called before import", """\
from other import *
reader = lambda: sample.f(3)
reader()
import sample
""", REFUSED)

# --- 10 must-be-clean rows ---

add("C01", "clean", "plain top-level import", """\
import sample
sample.f(1)
""", CHECKED(1))

add("C02", "clean", "top-level alias", """\
import sample as lib
lib.f(1)
""", CHECKED(1))

add("C03", "clean", "star import then explicit import", """\
from other import *
import sample
sample.f(2)
""", CHECKED(1))

add("C04", "clean", "function-local import binds direct call", """\
def run():
    import sample
    return sample.f(3)
""", CHECKED(1))

add("C05", "clean", "global rebind function never called", """\
import sample
import other
def swap():
    global sample
    sample = other
sample.f(4)
""", CHECKED(1))

add("C06", "clean", "class attribute in unrelated class does not block", """\
import sample
import other
class Container:
    sample = other
sample.f(5)
""", CHECKED(1))

add("C07", "clean", "if/else both import", """\
if flag:
    import sample
else:
    import sample
sample.f(6)
""", CHECKED(1))

add("C08", "clean", "type parameter in unrelated function does not block", """\
import sample
def helper[sample]():
    return 0
sample.f(7)
""", CHECKED(1))

add("C09", "clean", "two bound top-level calls", """\
import sample
sample.f(1)
sample.f(2)
""", CHECKED(2))

add("C10", "clean", "star import then explicit alias import", """\
from other import *
import sample as lib
lib.f(10)
""", CHECKED(1))

# --- 5 bad-input rows ---

add("D01", "bad-input", "deep parenthesis nesting", "(" * 3000 + "1" + ")" * 3000 + "\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("D02", "bad-input", "huge unary minus chain", "-" * 40000 + "1\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("D03", "bad-input", "invalid UTF-8 bytes", None,
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "UTF-8"],
     "stderr_not_contains": ["Traceback (most recent call last)"]},
    source_hex=(b"import sample\n# \xff\xfe bad\nsample.f(1)\n").hex())

add("D04", "bad-input", "null byte in source", "import sample\nsample.\x00f(1)\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "null"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})

add("D05", "bad-input", "very long line above source limit", "#" * 70000 + "\n",
    {"exit": 2, "stdout_empty": True, "stderr_contains": ["acorn error:", "source limit"],
     "stderr_not_contains": ["Traceback (most recent call last)"]})
