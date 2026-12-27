#!/usr/bin/env python3
"""Decode a probe fixture from regression_gate.py, apply a text replacement, re-encode.

Usage:
  python3 collaboration/tools/probe_fixture_edit.py <VAR_NAME> <OLD> <NEW> [--apply]

VAR_NAME is the constant name, e.g. FOR_LOOP_PROBE_DATA_B64.
OLD and NEW are literal substrings to replace inside the decoded JSON text.
--apply writes the change back to regression_gate.py.
"""
import base64, zlib, json, re, sys, difflib

GATE = "naroth-cli/regression_gate.py"

def load_var(src, varname):
    m = re.search(rf'{varname} = \(\s*((?:"[^"]*"\s*)+)\)', src)
    if not m:
        raise SystemExit(f"variable {varname} not found")
    chunks = re.findall(r'"([^"]*)"', m.group(1))
    return m, "".join(chunks), m.group(0)

def main():
    if len(sys.argv) < 4:
        print(__doc__); sys.exit(2)
    varname = sys.argv[1]
    old = sys.argv[2]
    new = sys.argv[3]
    apply = "--apply" in sys.argv
    src = open(GATE).read()
    m, b64, full = load_var(src, varname)
    raw = zlib.decompress(base64.b64decode(b64))
    text = raw.decode("utf-8")
    if old not in text:
        print("OLD not found in decoded fixture"); sys.exit(1)
    new_text = text.replace(old, new, 1)
    # verify JSON
    json.loads(new_text)
    diff = difflib.unified_diff(text.splitlines(), new_text.splitlines(), lineterm="", fromfile="before", tofile="after")
    print("\n".join(diff))
    if apply:
        new_b64 = base64.b64encode(zlib.compress(new_text.encode("utf-8"))).decode("ascii")
        # rebuild the multi-line string block
        width = 76
        lines = [new_b64[i:i+width] for i in range(0, len(new_b64), width)]
        block = varname + " = (\n" + "".join('    "' + l + '"\n' for l in lines) + ")"
        new_src = src.replace(full, block, 1)
        open(GATE, "w").write(new_src)
        print("\nAPPLIED to", GATE)

if __name__ == "__main__":
    main()
PY
echo done