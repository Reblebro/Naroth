"""Create three bounded fixture payloads. No signing or production publication."""
import argparse,sys,time,subprocess
from pathlib import Path
import build,verify as v
def main():
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);q=a.parse_args()
    root=Path(__file__).resolve().parent.parent
    commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip();tree=subprocess.check_output(["git","rev-parse","HEAD^{tree}"],text=True).strip()
    for seq in (201,202,203,204):
        files={n:v.read(root/"perpetuity"/n) for n in ("runtime.py","engine.py")}
        for n in ("native.py","settings.py"):files[n]=v.read(root/n)
        files["dependency-lock.json"]=v.canon({"python_abi":sys.implementation.cache_tag,"torch":"2.6.0+cpu"})
        files["runtime.py"]+=f"\n# fixture variant {seq}\n".encode();files["engine.py"]+=f"\n# fixture engine {seq}\n".encode()
        if seq==204:files["runtime.py"]=files["runtime.py"].replace(b"    a.state.mkdir(exist_ok=True)",b"    raise SystemExit(19)")
        raw,blob=build.build(files,seq,commit,tree,int(time.time()))
        d=q.out/str(seq);d.mkdir(parents=True);v.atomic(d/"bundle.zip",blob);v.atomic(d/"template.json",raw)
if __name__=="__main__":main()
