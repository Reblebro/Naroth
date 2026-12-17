"""Build review-only migration control package with a manifest of exact source bytes."""
import hashlib,json,subprocess,sys,zipfile
from pathlib import Path
import verify as v
def main():
    out=Path(sys.argv[1]);out.mkdir(parents=True)
    root=Path(__file__).resolve().parent
    names=("bootstrap.py","verify.py","install_review.py","inventory.py","client.py","node_status.py","task_queue.py")
    files={n:v.read(root/n) for n in names}
    files["REVIEW.md"]=v.read(root/"ASCENSION-REVIEW.md")
    manifest=dict(format="ascension-migration-review-v1",commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),tree=subprocess.check_output(["git","rev-parse","HEAD^{tree}"],text=True).strip(),files={n:dict(size=len(x),sha256=v.sha(x)) for n,x in files.items()},owner_approved=False)
    files["SHA256-manifest.json"]=v.canon(manifest)
    with zipfile.ZipFile(out/"Naroth-Ascension-Migration-REVIEW.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            i=zipfile.ZipInfo(name,(2026,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,data)
    digest=v.sha(v.read(out/"Naroth-Ascension-Migration-REVIEW.zip"));v.record(out/"review-digest.json",dict(sha256=digest,source=manifest["commit"],tree=manifest["tree"],owner_approved=False));print("ASCENSION_MIGRATION",digest)
if __name__=="__main__":main()
