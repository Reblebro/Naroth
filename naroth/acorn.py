"""Acorn: owner-supplied Python declaration knowledge, no code execution."""
import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
import topics

TOPIC = "Acorn declaration knowledge"
FORMAT = "acorn-declaration-v1"
LIMIT = 65536

def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"))

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def identifier(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", name):
        raise ValueError("invalid identifier")
    return name

def parse(source, mode="exec"):
    if not isinstance(source, str) or len(source.encode("utf-8")) > LIMIT:
        raise ValueError("source limit")
    return ast.parse(source, mode=mode)

def declaration(source, function):
    identifier(function)
    tree = parse(source)
    matches = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function]
    if len(matches) != 1:
        raise ValueError("missing or ambiguous declaration")
    node = matches[0]
    args = node.args
    if node.decorator_list or args.vararg or args.kwarg or args.kwonlyargs:
        raise ValueError("unsupported declaration shape")
    names = [a.arg for a in args.posonlyargs + args.args]
    return dict(line=node.lineno, parameters=names, minimum=len(names)-len(args.defaults), maximum=len(names))

def title(module, function, source_sha):
    return f"{module}.{function}@{source_sha}"

def learn(dbpath, module, function, source, provenance):
    identifier(module)
    identifier(function)
    if not isinstance(provenance, str) or not provenance.strip() or len(provenance) > 512:
        raise ValueError("explicit source provenance required")
    info = declaration(source, function)
    sha = digest(source)
    record = dict(format=FORMAT, module=module, function=function, source_sha256=sha,
                  provenance=provenance, declaration=info, scope="static declaration only")
    body = canonical(record)
    # Keep the observation and checkpoint in one existing Waypoint transaction.
    with topics.dbopen(dbpath, True) as db:
        db.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)", (TOPIC,))
        tid = topics.name_id(db, TOPIC)
        source_digest = topics.put_blob(db, source)
        # Exact historical revision; no project crawling or mutable pointer.
        key = "acorn:owner-supplied:" + module
        row = db.execute("SELECT id FROM revisions WHERE root=? AND path=? AND digest=? ORDER BY id LIMIT 1",
                         (key, module + ".py", source_digest)).fetchone()
        rid = row[0] if row else db.execute("INSERT INTO revisions(root,path,digest) VALUES(?,?,?)",
                         (key, module + ".py", source_digest)).lastrowid
        db.execute("INSERT OR IGNORE INTO topic_links VALUES(?,?)", (tid, rid))
        note_digest = topics.put_blob(db, body)
        name = title(module, function, sha)
        db.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES('finding',?,?)", (name,note_digest))
        kid = db.execute("SELECT id FROM knowledge WHERE kind='finding' AND title=? AND digest=?", (name,note_digest)).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)", (tid,kid))
        db.execute("INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)", (kid,rid))
        cp = topics.checkpoint_in_transaction(db, tid, "Observed " + name, "Reuse only with matching source digest.")
    return dict(knowledge=kid, checkpoint=cp, source_sha256=sha)

def inspect_call(dbpath, module, source_sha, expression):
    identifier(module)
    if not isinstance(source_sha, str) or not re.fullmatch(r"[a-f0-9]{64}", source_sha):
        raise ValueError("exact source digest required")
    node = parse(expression, "eval").body
    if (not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute)
        or not isinstance(node.func.value, ast.Name) or node.func.value.id != module
        or node.keywords or any(isinstance(a, ast.Starred) for a in node.args)):
        return dict(status="unsupported_call", source_executed=False)
    function = identifier(node.func.attr)
    count = len(node.args)
    with topics.dbopen(dbpath) as db:
        rows = db.execute("""SELECT k.id,k.digest,b.body FROM topics t
            JOIN topic_knowledge tk ON tk.topic=t.id JOIN knowledge k ON k.id=tk.knowledge
            JOIN blobs b ON b.digest=k.digest WHERE t.name=? AND k.kind='finding' AND k.title=?
            ORDER BY k.id LIMIT 32""", (TOPIC,title(module,function,source_sha))).fetchall()
        for kid, note_sha, body in rows:
            if digest(body) != note_sha:
                continue
            try:
                record = json.loads(body)
                if (record["format"] != FORMAT or record["module"] != module
                    or record["function"] != function or record["source_sha256"] != source_sha):
                    continue
                evidence = db.execute("""SELECT r.id,b.body FROM knowledge_evidence e
                    JOIN revisions r ON r.id=e.revision JOIN blobs b ON b.digest=r.digest
                    WHERE e.knowledge=? AND r.digest=? LIMIT 1""", (kid,source_sha)).fetchone()
                if not evidence or digest(evidence[1]) != source_sha:
                    continue
                actual = declaration(evidence[1], function)
                if actual != record["declaration"]:
                    continue
            except (ValueError, KeyError, TypeError, SyntaxError):
                continue
            match = actual["minimum"] <= count <= actual["maximum"]
            return dict(status="arity_matches_declaration" if match else "arity_mismatch",
                        knowledge=kid, revision=evidence[0], source_sha256=source_sha,
                        supplied=count, minimum=actual["minimum"], maximum=actual["maximum"],
                        source_executed=False)
    return dict(status="unknown", supplied=count, source_executed=False)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("learn")
    for key in ("module", "function", "provenance"):
        add.add_argument("--"+key, required=True)
    add.add_argument("--source", type=Path, required=True)
    check = sub.add_parser("inspect")
    for key in ("module", "sha", "expression"):
        check.add_argument("--"+key, required=True)
    args = parser.parse_args()
    if args.command == "learn":
        with args.source.open("rb") as f:
            raw = f.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError("source limit")
        result = learn(args.db,args.module,args.function,raw.decode("utf-8"),args.provenance)
    else:
        result = inspect_call(args.db,args.module,args.sha,args.expression)
    print(canonical(result))

if __name__ == "__main__":
    main()
