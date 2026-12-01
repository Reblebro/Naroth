"""Replaceable retrieval engine. It proposes bytes, never decides approval."""
import argparse,base64,json,os,re,resource,subprocess,sys,tempfile
from pathlib import Path
MAX=32*1024*1024
REPO="repos/Reblebro/Naroth"
def gh(endpoint,limit,raw=False):
    cmd=["gh","api","--hostname","github.com","--method","GET","-H","Accept: "+("application/octet-stream" if raw else "application/vnd.github.raw+json"),REPO+"/"+endpoint]
    def bound():resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))
    with tempfile.TemporaryFile() as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.DEVNULL,timeout=90,check=True,preexec_fn=bound,cwd=Path.home())
        f.seek(0);out=f.read(limit+1)
    if len(out)>limit:raise ValueError("download limit")
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["selftest","offer","bundle"]);p.add_argument("--channel",required=True);p.add_argument("--out",type=Path);p.add_argument("--digest");p.add_argument("--asset",type=int);a=p.parse_args()
    if a.action=="selftest":print(json.dumps(dict(protocol=1,engine="perpetuity")));return
    if a.channel=="github":
        if a.action=="offer":
            raw=gh("contents/collaboration/perpetuity-approved.json?ref=main",262144);sig=gh("contents/collaboration/perpetuity-approved.sig?ref=main",64)
        else:
            if not a.asset or a.asset<=0:raise ValueError("asset")
            raw=gh("releases/assets/"+str(a.asset),MAX,True)
    else:
        root=Path(a.channel).resolve(strict=True)
        if a.action=="offer":raw=(root/"approved.json").read_bytes();sig=(root/"approved.sig").read_bytes()
        else:
            if not re.fullmatch("[a-f0-9]{64}",a.digest or ""):raise ValueError("digest")
            f=root/(a.digest+".zip")
            if f.stat().st_size>MAX:raise ValueError("size")
            raw=f.read_bytes()
    if a.action=="offer":
        if len(raw)>262144 or len(sig)!=64:raise ValueError("offer size")
        print(json.dumps(dict(manifest=base64.b64encode(raw).decode(),signature=base64.b64encode(sig).decode())))
    else:
        if len(raw)>MAX or not a.out:raise ValueError("asset size")
        a.out.write_bytes(raw)
if __name__=="__main__":main()
