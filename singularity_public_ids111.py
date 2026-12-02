"""Independent public scenario replay for exact revision provenance.
No repair construction or worker imports. Only fixed disposable API calls.
"""
import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,"/work")
import waypoints,task_memory
APIS={("waypoints","index"):waypoints.index,("waypoints","revision"):waypoints.revision,
      ("task_memory","create"):task_memory.create,("task_memory","save"):task_memory.save,
      ("task_memory","show"):task_memory.show}
def run(row):
    doc=row["args"][0]
    with tempfile.TemporaryDirectory(prefix="naroth-public-id-") as t:
        root=Path(t);values=[]
        assert doc["dirs"]==[] and set(doc["files"])=={"project/source.py"}
        (root/"project").mkdir()
        (root/"project/source.py").write_text(doc["files"]["project/source.py"],encoding="utf-8")
        def project(ref):
            x=values[ref[0]]
            for k in ref[1:]:x=x[k]
            return x
        def arg(x):
            if type(x) is dict:
                if set(x)=={"path"}:
                    assert x["path"] in ("index.db","tasks.db","project")
                    return root/x["path"]
                assert set(x)=={"ref"}
                return project(x["ref"])
            if type(x) is list:return [arg(y) for y in x]
            return x
        for step in doc["steps"]:
            fn=APIS[(step["module"],step["api"])]
            try:result=fn(*[arg(x) for x in step["args"]])
            except Exception as exc:result={"error":type(exc).__name__}
            values.append(result)
        try:observed=[project(q) for q in doc["result"]]
        except (KeyError,IndexError,TypeError):return False
        return json.dumps(observed,sort_keys=True)==json.dumps(row["expected"],sort_keys=True)
def main():
    spec=json.loads(Path("/checks/public.json").read_text())
    # JSON must preserve integer versus float aliases; otherwise the diagnostic
    # silently becomes a valid duplicate-ID case.
    assert type(spec["public"][0]["args"][0]["steps"][2]["args"][1]) is float
    assert type(spec["public"][1]["args"][0]["steps"][3]["args"][5][1]) is float
    mask=[run(row) for row in spec["public"]]
    print("W3_REVISION_PROVENANCE "+json.dumps(dict(mask=mask,passed=sum(mask),total=len(mask),public_only=True)),flush=True)
    assert mask==[False,False,True,True],"unexpected baseline or broken controls"
if __name__=="__main__":main()
