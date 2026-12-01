"""Public behavioral witnesses, not replacement source."""
import genesis_cogs105 as g
CASES={
 "construction-loop":dict(entry=["synthesis65.py","describe"],paths=["synthesis65.py"],goal="Trailing whitespace on identifier using is not a loop request; preserve explicit loop construction.",required=["ordinary request has no For node","explicit using loop has a For node","correct execution"],rows=[
 ["construct",["sum values in using "],["sum",False,6]],
 ["construct",["sum values in using"],["sum",False,6]],
 ["construct",["sum values in items using loop"],["sum",True,6]],
 ["construct",["sum squares of even values in items using a loop"],["sum",True,4]],
 ["construct",["sum values in items"],["sum",False,6]]]),
 "builtin-shadow":dict(entry=["composition63.py","suggest"],paths=["composition63.py"],goal="Reject generated function names shadowing min/max built-ins; avoid recursive self-call.",required=["reject shadowing names","ordinary names retain correct min/max behavior"],rows=[
 ["composition",["min","maximum"],None],["composition",["max","minimum"],None],
 ["composition",["normal","maximum"],7],["composition",["normal","minimum"],2],
 ["composition",["ordinary","sum"],9]]),
 "arity-contract":dict(entry=["repair_review.py","evaluate"],paths=["repair_review.py","behavior.py","calculation_review.py"],goal="Match calculation_review.evaluate arity contract; do not silently ignore surplus input or crash on missing input.",required=["missing and surplus arguments raise ValueError","preserve valid inputs","peer evaluator agrees"],rows=[
 ["arity",[[4,9,10]],["ValueError","ValueError"]],
 ["arity",[[4]],["ValueError","ValueError"]],
 ["arity",[[4,9]],[13,13]],
 ["arity",[[0,0]],[0,0]]])
}
def contract(root,base,key):
    t=CASES[key]
    return g.contract(t["goal"],{p:g.sha(g.read(root,p)) for p in t["paths"]},t["entry"],t["required"],t["rows"],base,24)
