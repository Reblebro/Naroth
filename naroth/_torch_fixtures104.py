"""Private deterministic fixtures for torch-backed repair checks.

Every public module function was blocked in the discovery drain only because
the optional torch package was absent.  These builders construct real repo
models, datasets, tokenized rows, source programs and checkpoints for planner
capability calls and for the generated unittest.  The planner still runs the
target function twice in a fresh sandbox process and compares exact normalized
results; nothing here supplies expected outputs.
"""
import hashlib
import io
import json
import random
import tempfile
from pathlib import Path

_REFUSE = {
    "multiplicity99.py:memory_mib": "returns process-specific max RSS; exact cross-process check is not deterministic",
    "repair_demo21.py:paired_timing": "returns wall-clock paired benchmark timings; exact deterministic check is not possible",
    "speed_benchmark11.py:inference": "returns wall-clock benchmark medians; exact deterministic check is not possible",
    "speed_benchmark11.py:storage": "returns wall-clock benchmark medians and process RSS; exact deterministic check is not possible",
    "workflow.py:lock": "returns a context manager holding an OS file lock; exact deterministic return value is not comparable",
}

_ARITY = {
    "approve_language88.py:validate_checkpoint": 1,
    "cognition_eval97.py:check_expr": 2,
    "cognition_proposals97.py:candidate_text": 2,
    "cognition_train97.py:replay_rows": 1,
    "cognition_train97.py:choice_batch": 2,
    "cognition_train97.py:dev_score": 3,
    "context80.py:short": 1,
    "context80.py:context_score": 2,
    "context80.py:evaluate_all": 4,
    "context86.py:valid_key": 1,
    "context86.py:old_context": 2,
    "continue78.py:full": 3,
    "dialogue82.py:tensors": 1,
    "dialogue83.py:features": 1,
    "dialogue84.py:word_model": 1,
    "dialogue84.py:rows_for": 4,
    "dialogue85.py:compact": 1,
    "dialogue85.py:conditional_test": 2,
    "grounded90.py:compact": 1,
    "intelligence.py:evaluate_model": 2,
    "multiplicity_eval99.py:broad": 2,
    "multiplicity_worker99.py:pair_batch": 3,
    "multiplicity99.py:hash_bytes": 1,
    "multiplicity99.py:memory_mib": 0,
    "multiplicity99.py:dev_metrics": 4,
    "multiplicity99.py:split_key": 1,
    "multiplicity99.py:free_score": 2,
    "multiplicity99.py:composite": 1,
    "multiplicity99.py:eval_expr": 2,
    "native_conversation68.py:code_rows": 1,
    "native_conversation68.py:chat_rows": 1,
    "native_conversation68.py:code_check": 1,
    "native_repair92.py:features": 2,
    "native_repair92.py:check_cases": 1,
    "native_repair92.py:save_proposal": 6,
    "native_repair92.py:load_approved": 1,
    "native_repair95.py:action_features": 6,
    "native_repair95.py:templates": 3,
    "native_repair95.py:observe": 3,
    "native_repair95.py:neighbors": 5,
    "parallel_train75.py:make_set": 3,
    "parallel_train75.py:compact": 1,
    "praxis_eval100.py:paired_free": 2,
    "praxis_repair100.py:compiler_patch": 2,
    "praxis_select100.py:compact": 1,
    "praxis100.py:stable": 1,
    "praxis100.py:guard_eval": 2,
    "praxis100.py:guard_row": 3,
    "praxis100.py:code_row": 4,
    "speed_benchmark11.py:inference": 0,
    "transfer79.py:short": 1,
}


def _catalog(source_rel, symbol):
    key = Path(source_rel).as_posix() + ":" + symbol
    if key in _REFUSE:
        return {"refuse": _REFUSE[key]}
    if key == "develop.py:validate":
        return {"args": [[{"__fixture__": "seth_model", "seed": 7, "context": 32,
                           "dim": 8, "heads": 1, "layers": 1},
                          [[1, 2, 3, 4], [5, 6, 7, 8]]]]}
    if key == "multiplicity_eval99.py:validate":
        return {"args": [[{"__fixture__": "module_json", "attr": "RESERVE"}]]}
    if key == "collaboration_mailbox.py:fetch":
        return {"args": [[{"__fixture__": "subprocess_runner", "case": "mailbox_fetch"}]]}
    if key == "release_updater.py:gh_json":
        return {"args": [["repos/demo/releases/latest",
                          {"__fixture__": "subprocess_runner", "case": "gh_json"}]]}
    if key == "local_verification66.py:brain":
        return {"args": [[{"__fixture__": "subprocess_runner", "case": "brain_tests"},
                          {"__fixture__": "monotonic_clock"}]]}
    if key == "collaboration_room.py:local_health":
        return {"args": [[{"__fixture__": "subprocess_runner", "case": "local_health"}]]}
    if key == "collaboration_room.py:serve":
        return {"args": [[{"__fixture__": "path", "dir": True, "name": "room-folder"},
                          {"__fixture__": "path", "name": "room.sqlite", "content": ""},
                          8766, {"__fixture__": "room_server_factory"},
                          {"__fixture__": "health_provider"},
                          {"__fixture__": "monotonic_clock"}, 1]]}
    if key == "wiki.py:serve":
        return {"args": [[None, 8765, {"__fixture__": "wiki_server_factory"}]]}
    if key == "activity_monitor.py:window":
        return {"args": [[{"__fixture__": "path", "name": "activity.sqlite", "content": ""},
                          {"__fixture__": "display_factory"}]]}
    if key not in _ARITY:
        return None
    count = _ARITY[key]
    return {"args": [[{"__fixture__": "torch_catalog", "case": key, "index": i}
                      for i in range(count)]]}


def _repo(mod):
    return Path(mod.__file__).resolve().parent


def _small_seth(seed, context=192, dim=8, heads=1, layers=1):
    import torch
    import native
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    m = native.Seth(context=context, dim=dim, heads=heads, layers=layers)
    m.eval()
    return m


def _repair92_cases():
    return [((1, 2), 3), ((3, 4), 7), ((5, 6), 11), ((7, 8), 15),
            ((2, 2), 4), ((4, 5), 9), ((6, 1), 7), ((8, 3), 11)]


def _repair95_fixture(mod):
    source = "def f(a, b):\n    return a\n"
    cases = [((2, 3), 2), ((-1, 4), -1), ((0, 0), 0), ((5, 1), 5),
             ((3, 9), 3), ((-4, -2), -4), ((7, 0), 7), ((1, 1), 1)]
    p = mod.Program(source)
    return p, p.initial, cases


def _args(key, mod, root):
    root = Path(root)
    if key == "approve_language88.py:validate_checkpoint":
        import torch
        from language87 import Tokenizer, Brain
        tok = Tokenizer.train(["hello hello world", "hello seth"], n=4)
        torch.manual_seed(88)
        m = Brain(len(tok.bytes), 96)
        buf = io.BytesIO()
        torch.save({"weights": m.state_dict(), "merges": tok.merges, "dim": 96}, buf)
        return [buf.getvalue()]
    if key == "cognition_eval97.py:check_expr":
        return ["x * 2 + 1", 4]
    if key == "cognition_proposals97.py:candidate_text":
        symbol = mod.TARGET.symbol
        source = "def %s(fields):\n    if len(fields) >= 2:\n        return True\n    return False\n" % symbol
        return [source, "len(fields) == 2"]
    if key == "cognition_train97.py:replay_rows":
        path = root / "replay.jsonl"
        path.write_text("".join(json.dumps({"text": "sample %d" % (i % 4)}) + "\n" for i in range(193)), encoding="utf-8")
        return [path]
    if key == "cognition_train97.py:choice_batch":
        return [[("hello", 0, 0), ("world", 1, 1)], 16]
    if key == "cognition_train97.py:dev_score":
        return [_small_seth(97, context=64, dim=16, heads=2, layers=1),
                [("hello", 0, 0), ("world", 1, 1)], 16]
    if key == "context80.py:short":
        old = {"levels": {str(i): {"correct": i, "total": 3, "final_correct": i} for i in (1, 2, 3)},
               "trace": 6, "total": 3, "code": 8, "syntax": 8, "chat": 8, "smoke": 4}
        context = {"groups": {k: {"correct": 1, "total": 1} for k in mod.KINDS},
                   "correct": 4, "total": 4, "examples": []}
        return [{"old": old, "context": context, "fresh_chat": 2}]
    if key == "context80.py:context_score":
        import native
        m, _ = native.load(_repo(mod) / "seed" / "best.pt")
        return [m, mod.datasets()[1][:1]]
    if key == "context80.py:evaluate_all":
        import parallel_train75, continue78
        m = _small_seth(80, context=128)
        old = parallel_train75.make_set(75, 1, [])[:1]
        mem = mod.datasets()[0][:1]
        chat = continue78.DEV[:1]
        return [m, old, mem, chat]
    if key == "context86.py:valid_key":
        return ["amber"]
    if key == "context86.py:old_context":
        import torch
        from neural76 import facts
        m = mod.Pointer()
        with torch.no_grad():
            m.match.fill_(12)
            m.mismatch.fill_(-12)
            m.recency.fill_(5)
            m.absent.fill_(7)
        x, y = facts()
        t = {tuple(a): divmod(b, 10) for a, b in zip(x.tolist(), y.tolist())}
        return [m, t]
    if key == "continue78.py:full":
        import parallel_train75
        m = _small_seth(78, context=128)
        cases = parallel_train75.make_set(75, 1, [])[:1]
        return [m, cases, mod.DEV[:1]]
    if key == "dialogue82.py:tensors":
        return [[("hello", 0), ("bye", 1)]]
    if key == "dialogue83.py:features":
        return ["Hello world"]
    if key == "dialogue84.py:word_model":
        return [4]
    if key == "dialogue84.py:rows_for":
        import torch, dialogue82
        torch.set_num_threads(1)
        train, dev = mod.groups()[:2]
        view = mod.WordView(train[:40])
        torch.manual_seed(84)
        char = dialogue82.Dialogue()
        char.eval()
        word = mod.word_model(len(view.vocab))
        word.eval()
        return [char, word, view, dev[:2]]
    if key == "dialogue85.py:compact":
        return [{"correct_answers": 4, "wrong_answers": 1, "unknown_rejected": 2,
                 "abstained": 3, "details": [{"x": 1}]}]
    if key == "dialogue85.py:conditional_test":
        return [_small_seth(85, context=96), [("hello", 0), ("thanks", 1)]]
    if key == "grounded90.py:compact":
        return [{"correct": 3, "total": 4, "abstained": 1, "details": [{"x": 1}]}]
    if key == "intelligence.py:evaluate_model":
        return [_small_seth(14, context=160), {"sample": mod.examples(1, 3, "audit_")}]
    if key == "multiplicity_eval99.py:broad":
        import multiplicity99
        net = _small_seth(99, context=256)
        prompt, answer, group = multiplicity99.datasets()[2][0]
        row = {"id": "dv0", "domain": "math", "family": group, "prompt": prompt, "answer": answer}
        return [net, {"rows": [row], "domains": ["math"]}]
    if key == "multiplicity_worker99.py:pair_batch":
        import multiplicity99
        net = _small_seth(99, context=256)
        rows = [multiplicity99.datasets()[2][0]]
        return [net, rows, random.Random(99)]
    if key == "multiplicity99.py:hash_bytes":
        return [b"sample\n"]
    if key == "multiplicity99.py:dev_metrics":
        import native
        m = _small_seth(99, context=256)
        tr, tf, dv, df = mod.datasets()
        rv = [[native.BOS] + native.encode("hello") + [native.EOS]]
        return [m, dv[:1], df[:1], rv]
    if key == "multiplicity99.py:split_key":
        return [mod.datasets()[2][0]]
    if key == "multiplicity99.py:free_score":
        m = _small_seth(99, context=256)
        return [m, mod.datasets()[3][:1]]
    if key == "multiplicity99.py:composite":
        return [{"choice": {"correct_both": 120}, "free": {"correct": 24}}]
    if key == "multiplicity99.py:eval_expr":
        return ["x * 3 + 2", 4]
    if key == "native_conversation68.py:code_rows":
        (root / "corpus.jsonl").write_text(json.dumps({"text": "def f(x):\n    return x\n"}) + "\n", encoding="utf-8")
        (root / "copy-corpus.jsonl").write_text("", encoding="utf-8")
        return [24]
    if key == "native_conversation68.py:chat_rows":
        return [34]
    if key == "native_conversation68.py:code_check":
        return [_small_seth(68, context=128)]
    if key == "native_repair92.py:features":
        return ["def f(x, y):\n    return x - y\n", _repair92_cases()]
    if key == "native_repair92.py:check_cases":
        return [_repair92_cases()]
    if key == "native_repair92.py:save_proposal":
        import torch
        torch.set_num_threads(1)
        torch.manual_seed(1)
        m = mod.Brain()
        src = "def f(x, y):\n    return x - y\n"
        cases = _repair92_cases()
        holder = tempfile.mkdtemp(dir=str(root), prefix="proposal-")
        return [m, src, cases[:4], cases[4:], Path(holder) / "out", "demo.py"]
    if key == "native_repair92.py:load_approved":
        import torch
        torch.set_num_threads(1)
        torch.manual_seed(92)
        m = mod.Brain()
        buf = io.BytesIO()
        torch.save({"architecture": "repair92", "weights": m.state_dict()}, buf)
        raw = buf.getvalue()
        holder = Path(tempfile.mkdtemp(dir=str(root), prefix="approved-"))
        (holder / "repair.pt").write_bytes(raw)
        report = {"research_gate": True, "architecture": "repair92",
                  "checkpoint_sha256": hashlib.sha256(raw).hexdigest()}
        (holder / "report.json").write_text(json.dumps(report) + "\n", encoding="utf-8")
        return [holder]
    if key == "native_repair95.py:action_features":
        p, sig, cases = _repair95_fixture(mod)
        before = mod.observe(p, sig, cases)
        old = list(sig)
        nxt = (1,) + sig[1:]
        after = mod.observe(p, nxt, cases)
        return [p, old, 0, 1, before, after]
    if key == "native_repair95.py:templates":
        return ["arithmetic", random.Random(95), "test"]
    if key == "native_repair95.py:observe":
        p, sig, cases = _repair95_fixture(mod)
        return [p, sig, cases]
    if key == "native_repair95.py:neighbors":
        p, sig, cases = _repair95_fixture(mod)
        before = mod.observe(p, sig, cases)
        return [p, sig, cases, before, {}]
    if key == "parallel_train75.py:make_set":
        return [75, 1, []]
    if key == "parallel_train75.py:compact":
        return [{"levels": {"1": {"correct": 1}} , "trace": 2, "total": 3, "code": 4, "syntax": 5, "chat": 6, "smoke": 7, "extra": 8}]
    if key == "praxis_eval100.py:paired_free":
        a = {"correct": 1, "total": 2, "details": [{"id": "a", "correct": False}, {"id": "b", "correct": True}]}
        b = {"correct": 2, "total": 2, "details": [{"id": "a", "correct": True}, {"id": "b", "correct": True}]}
        return [a, b]
    if key == "praxis_repair100.py:compiler_patch":
        src = "def classify(s):\n    if 'cannot open include file' in s:\n        return 'compiler'\n    return 'other'\n"
        return [src, "'cannot open source file' in s"]
    if key == "praxis_select100.py:compact":
        return [{"correct": 3, "total": 4, "details": [{"x": 1}]}]
    if key == "praxis100.py:stable":
        return [{"median_seconds": 1.25, "replay_loss": 0.5, "correct": 3, "total": 4, "details": []}]
    if key == "praxis100.py:guard_eval":
        return ["len(fields)>=2 and fields[1]=='v'", {"fields": ["a", "v"]}]
    if key == "praxis100.py:guard_row":
        return ["Check fields", 3, "v"]
    if key == "praxis100.py:code_row":
        return ["Compute", 2, 3, "muladd"]
    if key == "transfer79.py:short":
        old = {"levels": {"1": {"correct": 3, "total": 4, "final_correct": 4},
                          "2": {"correct": 2, "total": 4, "final_correct": 3},
                          "3": {"correct": 1, "total": 4, "final_correct": 2}},
               "trace": 6, "total": 12, "code": 8, "syntax": 8, "chat": 8, "smoke": 4}
        new = {"groups": {"alpha": {"correct": 1, "total": 1}}, "correct": 1, "total": 1}
        return [{"old": old, "new": new, "fresh_chat": 2}]
    raise ValueError("unknown torch fixture: " + key)


def _value(case, index, mod, root):
    args = _args(case, mod, root)
    if not 0 <= index < len(args):
        raise IndexError("torch fixture argument index")
    return args[index]
