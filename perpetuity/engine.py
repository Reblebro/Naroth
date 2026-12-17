"""Bounded GitHub read-only transport. Fixture approval files are local; actual
fixture assets come from immutable private Actions artifact IDs. Production
assets come only from exact signed release/tag/asset identities.
"""
import argparse,base64,hashlib,io,json,os,re,subprocess,time,urllib.error,urllib.parse,urllib.request,zipfile
from pathlib import Path
MAX=32*1024*1024
REPO="Reblebro/Naroth"
API="https://api.github.com/repos/"+REPO+"/"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(x):return hashlib.sha256(x).hexdigest()
def token():
    r=subprocess.run(["gh","auth","token","--hostname","github.com"],capture_output=True,timeout=8,check=True)
    t=r.stdout.decode().strip();need(0<len(t)<=1024 and not any(c.isspace() for c in t),"credential format");return t
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
def allowed(url):
    u=urllib.parse.urlsplit(url);h=u.hostname or ""
    return u.scheme=="https" and u.port in (None,443) and not u.username and not u.password and not u.fragment and (h in ("api.github.com","release-assets.githubusercontent.com","objects.githubusercontent.com","github-releases.githubusercontent.com") or h.endswith(".blob.core.windows.net") or h.endswith(".actions.githubusercontent.com"))
def fetch(endpoint,limit,accept="application/vnd.github+json"):
    need(not endpoint.startswith("/") and "://" not in endpoint and 0<limit<=MAX+1024*1024,"endpoint")
    t=token();url=API+endpoint;deadline=time.monotonic()+65
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    for i in range(5):
        need(allowed(url) and time.monotonic()<deadline,"redirect/deadline")
        headers={"Accept":accept,"User-Agent":"Naroth-Ascension/1","X-GitHub-Api-Version":"2022-11-28"}
        if urllib.parse.urlsplit(url).hostname=="api.github.com":headers["Authorization"]="Bearer "+t
        try:
            r=opener.open(urllib.request.Request(url,headers=headers),timeout=15)
        except urllib.error.HTTPError as e:
            with e:
                if e.code in (301,302,303,307,308):
                    url=urllib.parse.urljoin(url,e.headers.get("Location",""));continue
                raise ValueError("github_http_"+str(e.code)) from None
        except (OSError,urllib.error.URLError):raise ValueError("github_unavailable") from None
        with r:
            length=r.headers.get("Content-Length")
            need(length is None or 0<=int(length)<=limit,"response length")
            data=bytearray()
            while True:
                need(time.monotonic()<deadline,"download deadline")
                chunk=r.read(min(65536,limit+1-len(data)))
                if not chunk:break
                data.extend(chunk);need(len(data)<=limit,"response limit")
            return bytes(data)
    raise ValueError("redirect limit")
def meta(endpoint):return json.loads(fetch(endpoint,1024*1024))
def release_bytes(m):
    d=m["delivery"];b=m["bundle"];asset=b["asset_id"]
    r=meta("releases/"+str(d["release_id"]))
    need(r["id"]==d["release_id"] and r["tag_name"]==d["tag"] and r["draft"] is False and r["prerelease"] is False,"release metadata")
    matches=[x for x in r["assets"] if x["id"]==asset]
    need(len(matches)==1,"asset membership")
    x=matches[0];need(x["name"]==d["name"] and x["size"]==b["size"] and x.get("digest")=="sha256:"+b["sha256"] and x["state"]=="uploaded","asset metadata")
    ref=meta("git/ref/tags/"+urllib.parse.quote(d["tag"],safe=""))
    obj=ref["object"]
    for _ in range(3):
        if obj["type"]!="tag":break
        obj=meta("git/tags/"+obj["sha"])["object"]
    need(obj["type"]=="commit" and obj["sha"]==m["commit"],"tag source")
    c=meta("git/commits/"+m["commit"]);need(c["sha"]==m["commit"] and c["tree"]["sha"]==m["tree"],"tree identity")
    return fetch("releases/assets/"+str(asset),b["size"],"application/octet-stream")
def fixture_bytes(m):
    d=m["delivery"];b=m["bundle"];asset=b["asset_id"]
    a=meta("actions/artifacts/"+str(asset))
    need(a["id"]==asset and a["name"]==d["name"] and a["expired"] is False and a["digest"]=="sha256:"+d["archive_sha256"] and a["size_in_bytes"]==d["archive_size"],"fixture asset identity")
    w=a["workflow_run"];need(w["id"]==d["run_id"] and w["head_sha"]==m["commit"],"fixture run identity")
    raw=fetch("actions/artifacts/"+str(asset)+"/zip",d["archive_size"],"application/vnd.github+json")
    need(len(raw)==d["archive_size"] and sha(raw)==d["archive_sha256"],"fixture archive digest")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(z.namelist()==["bundle.zip"] and z.getinfo("bundle.zip").file_size==b["size"],"fixture archive shape")
        with z.open("bundle.zip") as f:return f.read(b["size"]+1)
def local(p,limit):
    with p.open("rb") as f:r=f.read(limit+1)
    need(len(r)<=limit,"local bounds");return r
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["selftest","offer","bundle"]);p.add_argument("--channel",required=True);p.add_argument("--out",type=Path);p.add_argument("--digest");p.add_argument("--asset",type=int);p.add_argument("--manifest",type=Path);a=p.parse_args()
    if a.action=="selftest":print(json.dumps(dict(protocol=1,engine="perpetuity")));return
    fixture=a.channel.startswith("github-fixture:")
    if a.action=="offer":
        if a.channel=="github":
            raw=fetch("contents/collaboration/perpetuity-approved.json?ref=main",262144,"application/vnd.github.raw+json")
            sig=fetch("contents/collaboration/perpetuity-approved.sig?ref=main",64,"application/vnd.github.raw+json")
        else:
            root=Path(a.channel.split(":",1)[1] if fixture else a.channel).resolve(strict=True)
            raw=local(root/"approved.json",262144);sig=local(root/"approved.sig",64)
        need(len(sig)==64,"signature size")
        print(json.dumps(dict(manifest=base64.b64encode(raw).decode(),signature=base64.b64encode(sig).decode())));return
    need(a.out and re.fullmatch("[a-f0-9]{64}",a.digest or ""),"bundle arguments")
    if a.channel=="github" or fixture:
        m=json.loads(local(a.manifest,262144));need(m["bundle"]["asset_id"]==a.asset and m["bundle"]["sha256"]==a.digest,"request identity")
        need(m["delivery"]["kind"]==("actions-fixture" if fixture else "release"),"delivery kind")
        raw=fixture_bytes(m) if fixture else release_bytes(m)
    else:raw=local(Path(a.channel)/(a.digest+".zip"),MAX)
    need(sha(raw)==a.digest and len(raw)<=MAX,"bundle digest");a.out.write_bytes(raw)
if __name__=="__main__":main()
