"""Deterministic unsigned release bundle builder. Approval is a separate step."""
import argparse,io,platform,time,zipfile
from pathlib import Path
import verify as v
def build(files,sequence,commit,tree,now,asset_id=0):
    manifest=dict(format=v.FORMAT,repository=v.REPO,sequence=sequence,commit=commit,tree=tree,platform="Linux",architecture=platform.machine(),verifier=1,not_before=now,expires=now+30*86400,model="preserve-installed",state_schema=1,python_min="3.10",files={k:dict(size=len(raw),sha256=v.sha(raw)) for k,raw in files.items()})
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,raw in sorted(files.items()):
            i=zipfile.ZipInfo(name,(2026,1,1,0,0,0));i.external_attr=0o100600<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,raw)
    data=f.getvalue();manifest["bundle"]=dict(sha256=v.sha(data),size=len(data),asset_id=asset_id)
    v.validate_manifest(manifest,now);return v.canon(manifest),data
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True);p.add_argument("--sequence",type=int,required=True);p.add_argument("--commit",required=True);p.add_argument("--tree",required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--asset-id",type=int,default=0);p.add_argument("--native-source",type=Path);a=p.parse_args()
    files={n:v.read(a.source/n,v.MAX_FILE) for n in ("runtime.py","engine.py")}
    if a.native_source:
        for n in ("native.py","settings.py"):files[n]=v.read(a.native_source/n,v.MAX_FILE)
    raw,data=build(files,a.sequence,a.commit,a.tree,int(time.time()),a.asset_id);a.out.mkdir();v.atomic(a.out/"manifest.json",raw);v.atomic(a.out/"bundle.zip",data)
    print(v.sha(raw),v.sha(data))
if __name__=="__main__":main()
