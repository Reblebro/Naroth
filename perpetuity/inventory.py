"""Read-only migration inventory and bounded SQLite backup for owner review.
No host service changes; private receipts stay local and contain no credentials.
"""
import argparse,hashlib,json,os,sqlite3,stat,subprocess,sys,tempfile
from pathlib import Path
import verify as v
def inspect(home):
    paths=[".local/share/seth-updater/release_updater.py",".local/bin/seth-native49",".local/share/seth-native-v49/app/.system-python",".local/share/seth-activation/current",".config/systemd/user/seth-updater.timer",".config/systemd/user/seth-updater.service",".config/systemd/user/seth-managed-updates.service",".config/systemd/user/seth-room.service",".config/systemd/user/seth-mailbox.service"]
    result={}
    for name in paths:
        p=home/name
        if p.is_symlink():result[name]={"kind":"symlink","target":os.readlink(p)}
        elif p.is_file():
            raw=v.read(p,1024*1024);result[name]={"kind":"file","sha256":v.sha(raw),"size":len(raw)}
        elif p.exists():result[name]={"kind":"other"}
    data={}
    for name in (".local/share/seth-native",".local/state/seth-room",".local/state/naroth-perpetuity"):
        root=home/name
        if not root.is_dir() or root.is_symlink():continue
        entries=[]
        for p in root.iterdir():
            if len(entries)>=100:break
            if p.is_file() and not p.is_symlink() and p.suffix in (".sqlite",".json",".pt"):
                entries.append({"name":p.name,"size":p.stat().st_size})
        data[name]=entries
    return {"format":"ascension-inventory-v1","files":result,"data":data,"interpreter":sys.version.split()[0],"host_modified":False}
def backup_sqlite(source,dest):
    v.require(not source.is_symlink() and source.is_file() and source.stat().st_size<=64*1024*1024 and not dest.exists(),"backup bounds")
    with sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True,timeout=2) as old:
        with sqlite3.connect(dest) as new:
            old.backup(new,pages=128);v.require(new.execute("PRAGMA integrity_check").fetchone()[0]=="ok","backup integrity")
    os.chmod(dest,0o600);return {"sha256":v.sha(v.read(dest,64*1024*1024)),"bytes":dest.stat().st_size}
def main():
    p=argparse.ArgumentParser();p.add_argument("--home",type=Path,required=True);p.add_argument("--receipt",type=Path,required=True);a=p.parse_args()
    v.record(a.receipt,inspect(a.home.resolve()))
if __name__=="__main__":main()
