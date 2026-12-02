"""Independent post-freeze behavioral observations; no claim of secret holdout."""
import json, os, re, sqlite3, sys, tempfile
from pathlib import Path
sys.path.insert(0,"/work")
import waypoints as w
sys.path.insert(0,"/checks")
from continuance_public110 import observe

def fs_case(names):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/"root";root.mkdir();db=Path(tmp)/"db.sqlite"
        good=root/"regular.py";good.write_text("oldmarker = 1\n")
        assert w.index(db,root)["changed"]==1
        old=w.search(db,root,"oldmarker")[0]["revision"]
        for name in names:
            path=os.fsencode(root)+b"/"+name
            os.makedirs(os.path.dirname(path),exist_ok=True)
            with open(path,"wb") as f:f.write(b"badmarker = 2\n")
        good.write_text("newmarker = 2\n")
        (root/"caf\u00e9.py").write_text("validmarker = 3\n")
        (root/"symlink.py").symlink_to(good)
        try:
            r=w.index(db,root)
            again=w.index(db,root)
            with sqlite3.connect(db) as c:
                integrity=c.execute("PRAGMA integrity_check").fetchone()[0]
            return (r["changed"]==2 and r["skipped_unreadable_or_large"]==len(names)
                    and again["changed"]==0 and again["skipped_unreadable_or_large"]==len(names)
                    and not w.search(db,root,"oldmarker")
                    and [x["path"] for x in w.search(db,root,"newmarker")]==["regular.py"]
                    and [x["path"] for x in w.search(db,root,"validmarker")]==["caf\u00e9.py"]
                    and w.revision(db,old)["body"]=="oldmarker = 1\n"
                    and integrity=="ok")
        except UnicodeError:return False

def lexical_reference(q):
    tokens=re.findall(r"\w+",q.casefold(),flags=re.UNICODE)
    accepted=[]
    for token in tokens:
        if token not in accepted:
            accepted.append(token)
            if len(accepted)==16:break
    allowed=[token for token in accepted if len(token)<=128]
    out=allowed[:]
    for i in range(len(tokens)-1):
        a,b=tokens[i:i+2]
        if a in allowed and b in allowed and len(a+b)<=128 and a+b not in out:out.append(a+b)
    return out

def main():
    public_a=bool(observe()["passed"])
    spec=json.loads(Path("/checks/public-discovery110.json").read_text())
    public_b=[w.query_terms(*row["args"])==row["expected"] for row in spec["public"]]
    a=[fs_case(names) for names in ([b"z\xfe.py"],[b"dir\x80/nested.py"],[b"x\xfd.py",b"y\xfc.py"],[])]
    queries=["oak ash oak elm", "a a a", "rain sun rain sun wind",
             "Stra\u00dfe K\u00c4SE Stra\u00dfe Baum", "a "+"x"*129+" b",
             " ".join("t"+str(i) for i in range(20))+" t0 t1",
             "t0 t1 "+" ".join("t"+str(i) for i in range(2,20))+" t1 t0",
             "one-two THREE", "word", "  \t "]
    public_inputs={r["args"][0] for r in spec["public"]}
    assert len(set(queries))==len(queries) and not set(queries)&public_inputs
    b=[w.query_terms(q)==lexical_reference(q) for q in queries]
    print("W3_OBS "+json.dumps(dict(public_a=[public_a],public_b=public_b,independent_a=a,independent_b=b),sort_keys=True),flush=True)
if __name__=="__main__":main()
