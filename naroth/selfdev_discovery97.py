"""Trusted diagnostic contract adapter; derives examples from Python's built-in exception taxonomy.
No candidate source is executed here. The contract is explicit, not inferred correctness.
"""
import builtins

def python_error_cases():
    names=sorted({name for name,value in vars(builtins).items()
        if isinstance(value,type) and issubclass(value,Exception) and name.endswith("Error")})
    # Hold out disjoint exception class spellings, not merely different messages.
    public=names[::3][:8];hidden=[n for n in names if n not in public][:12]
    def rows(group,message):
        return tuple(("project_logs","classify",["",n+": "+message,""],"exception") for n in group)
    return (rows(public,"diagnostic failure")+
            (("project_logs","classify",["","ordinary error: report",""],None),),
            rows(hidden,"another failure")+
            (("project_logs","classify",["","TypeErrorish: not a class",""],None),
             ("project_logs","classify",["","ordinary Error budget",""],None),
             ("project_logs","classify",["","warning: retry",""],"warning")))
