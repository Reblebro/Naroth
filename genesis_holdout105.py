"""Separate final witness inputs. Not present in planning checkout."""
def rows(key):
    if key=="construction-loop":
        return [["construct",[s],e] for s,e in [
          ("sum values in using\t",["sum",False,6]),("sum values in using  ",["sum",False,6]),
          ("sum values in Using ",["sum",False,6]),("sum values in using using loop",["sum",True,6]),
          ("count values in using ",["count",False,3]),("count values in using using a loop",["count",True,3]),
          ("sum squares of even values in using ",["sum",False,4]),("sum squares of even values in using using a loop",["sum",True,4]),
          ("sum values in items using a loop.",["sum",True,6]),("sum values in items. ",["sum",False,6])]]
    if key=="builtin-shadow":
        return [["composition",[fn,op],None if fn in ("min","max") else {"maximum":7,"minimum":2,"sum":9,"difference":-5,"product":14}[op]] for fn in ("min","max","maximum","f") for op in ("maximum","minimum","sum","difference","product")]
    if key=="arity-contract":
        return [["arity",[a],[sum(a),sum(a)] if len(a)==2 else ["ValueError","ValueError"]] for a in ([],[0],[1],[1,2,3],[-4,8],[10,-8],[-5,-6],[0,1,2,3],[9,0],[4,5,6,7,8])]
    raise ValueError("unknown")
