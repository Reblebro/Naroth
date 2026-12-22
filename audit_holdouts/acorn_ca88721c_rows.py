"""Fresh rows for Acorn at ca88721ccf5f6443bb00aef77b097dbab4e64477."""

ROWS = []


def add(rid, category, note, source, expected):
    ROWS.append({"id": rid, "category": category, "note": note,
                 "source": source, "expected": expected})


CHECKED = {"status": "checked", "matched_calls": 1}
REFUSED_INDIRECT = {
    "status": "unsupported_source",
    "reason": "module name may be rebound through an indirect call",
}

# --- 8 new indirect-call plus rebind rows, must refuse ---

add("N01", "refuse-indirect", "frozenset of functions plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
callbacks = frozenset([swap])
for cb in callbacks:
    cb()
sample.f(1)
""", REFUSED_INDIRECT)

add("N02", "refuse-indirect", "generator expression yielding a function plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
callbacks = (swap for _ in range(1))
for cb in callbacks:
    cb()
sample.f(2)
""", REFUSED_INDIRECT)

add("N03", "refuse-indirect", "attribute call on an object defined in the file plus global rebind", """\
import sample
import other
class Worker:
    def run(self):
        return 1
worker = Worker()
def swap():
    global sample
    sample = other
worker.run()
sample.f(3)
""", REFUSED_INDIRECT)

add("N04", "refuse-indirect", "eval with walrus assignment can rebind the module name", """\
import sample
import other
eval("(sample := other)")
sample.f(4)
""", REFUSED_INDIRECT)

add("N05", "refuse-indirect", "locals() call plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
def snapshot():
    return dict(locals())
snapshot()
sample.f(5)
""", REFUSED_INDIRECT)

add("N06", "refuse-indirect", "compile call plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
code = compile("sample = other", "x", "exec")
sample.f(6)
""", REFUSED_INDIRECT)

add("N07", "refuse-indirect", "setattr call plus global rebind", """\
import sample
import other
def swap():
    global sample
    sample = other
setattr(object(), "sample", other)
sample.f(7)
""", REFUSED_INDIRECT)

add("N08", "refuse-indirect", "from-import import_module alias plus attribute call and global rebind", """\
import sample
import other
from importlib import import_module
def swap():
    global sample
    sample = other
mod = import_module("json")
mod.dumps({})
sample.f(8)
""", REFUSED_INDIRECT)

# --- 7 must-stay-clean rows ---

add("C01", "clean", "class attribute same name as module", """\
import sample
import other
class Box:
    sample = other
box = Box()
box.sample
sample.f(1)
""", CHECKED)

add("C02", "clean", "method name same as module, called on a file object with no rebind", """\
import sample
class Box:
    def sample(self):
        return 1
box = Box()
box.sample()
sample.f(2)
""", CHECKED)

add("C03", "clean", "locals() in a function that does not touch the module", """\
import sample
def peek():
    value = 1
    return locals()
peek()
sample.f(3)
""", CHECKED)

add("C04", "clean", "tuple of strings plus subscript call", """\
import sample
labels = ("a", "b")
table = {"go": lambda: 1}
table["go"]()
sample.f(4)
""", CHECKED)

add("C05", "clean", "indirect call with no rebind", """\
import sample
def helper():
    return 1
handlers = [lambda: helper()]
handlers[0]()
sample.f(5)
""", CHECKED)

add("C06", "clean", "decorator that does not rebind", """\
import sample
def trace(fn):
    return fn
@trace
def work():
    return 1
sample.f(6)
""", CHECKED)

add("C07", "clean", "import followed by a direct call", """\
import sample
import json
data = json.dumps({"a": 1})
sample.f(7)
""", CHECKED)
