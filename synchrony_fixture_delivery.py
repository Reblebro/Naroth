"""Disposable hosted witness: independent signer, artifact consumer, legacy
backup and restore. Never runs candidate code or targets an owner installation.
The signed fixture is deliberately synthetic, not a Naroth-generated repair.
"""
import argparse
import contextlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import build
from perpetuity import verify as v, inventory


def sign_fixture(out):
    out.mkdir()
    now=int(time.time())
    with tempfile.TemporaryDirectory(prefix="synchrony-test-authority-") as tmp:
        key=Path(tmp)/"private.pem"
        msg=Path(tmp)/"message"
        sig=Path(tmp)/"signature"
        subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True)
        pub=out/"public.pem"
        subprocess.run(["/usr/bin/openssl","pkey","-in",str(key),"-pubout","-out",str(pub)],check=True)
        for name,sequence,commit,tree,engine in (
            ("parent",401,"a"*40,"b"*40",b"VALUE = 1\n"),
            ("candidate",402,"c"*40,"d"*40",b"VALUE = 2\n")):
            files={"runtime.py":b"pass\n","engine.py":engine}
            raw,bundle=build.build(files,sequence,commit,tree,now)
            v.require((raw,bundle)==build.build(files,sequence,commit,tree,now),"reproducible fixture")
            msg.write_bytes(raw)
            subprocess.run(["/usr/bin/openssl","pkeyutl","-sign","-rawin","-inkey",str(key),
                            "-in",str(msg),"-out",str(sig)],check=True)
            v.verify(raw,sig.read_bytes(),pub,now)
            d=out/name
            d.mkdir()
            for filename,data in (("manifest.json",raw),("signature.bin",sig.read_bytes()),("bundle.zip",bundle)):
                (d/filename).write_bytes(data)
    # The archive includes neither a signing key nor any actual owner data.
    files={p.relative_to(out).as_posix():dict(sha256=v.sha(p.read_bytes()),size=p.stat().st_size)
           for p in sorted(out.rglob("*")) if p.is_file()}
    v.record(out/"receipt.json",dict(format="synchrony-signed-fixture-v1",files=files,
        fixture_only=True,production_authorized=False,private_key_exported=False,
        source="synthetic fixture; not a runtime repair"))


def consume_fixture(source,out):
    receipt=v.get(source/"receipt.json")
    v.require(receipt["format"]=="synchrony-signed-fixture-v1" and
              receipt["fixture_only"] is True and receipt["production_authorized"] is False,
              "fixture receipt")
    names={"public.pem"}|{f"{d}/{n}" for d in ("parent","candidate")
                          for n in ("manifest.json","signature.bin","bundle.zip")}
    v.require(set(receipt["files"])==names and
              {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}==
              names|{"receipt.json"},"fixture inventory")
    for name,meta in receipt["files"].items():
        raw=v.read(source/name)
        v.require(v.sha(raw)==meta["sha256"] and len(raw)==meta["size"],"artifact digest")
    pub=source/"public.pem"
    def signed(name):
        p=source/name
        raw,sig,bundle=(v.read(p/n) for n in ("manifest.json","signature.bin","bundle.zip"))
        m=v.verify(raw,sig,pub)
        v.require(v.sha(bundle)==m["bundle"]["sha256"],"signed bundle")
        return raw,sig,bundle
    def refusal(fn):
        try:fn()
        except ValueError:return
        raise AssertionError("expected fail-closed refusal")
    with tempfile.TemporaryDirectory(prefix="synchrony-delivery-") as tmp:
        root=Path(tmp)
        store=root/"store"
        (store/"slots").mkdir(parents=True)
        parent=v.stage(store,*signed("parent"),pub)
        v.set_pointer(store,"current",parent.name)
        raw,sig,bundle=signed("candidate")
        refusal(lambda:v.stage(store,raw,sig,bundle[:-1],pub))
        refusal(lambda:v.stage(store,raw,b"\0"*64,bundle,pub))
        candidate=v.stage(store,raw,sig,bundle,pub)
        v.require(v.pointer(store,"current")==parent.name,"staging cannot activate")
        v.require(v.installed(store,parent.name,pub)[1]["sequence"]==401 and
                  v.installed(store,candidate.name,pub)[1]["sequence"]==402,"verified slots")
        # Isolated realistic legacy directory layout, not actual owner files.
        home=root/"legacy"
        data=home/".local/share/seth-native"
        state=home/".local/state/seth-room"
        service=home/".config/systemd/user/seth-room.service"
        for p in (data,state,service.parent):p.mkdir(parents=True,exist_ok=True)
        service.write_bytes(b"[Service]\nExecStart=/fixture/launcher\n")
        paths=[data/"history.sqlite",state/"tasks.sqlite",state/"waypoints.sqlite"]
        for n,p in enumerate(paths):
            with contextlib.closing(sqlite3.connect(p)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("CREATE TABLE fixture_records(id INTEGER PRIMARY KEY,body TEXT)")
                db.execute("INSERT INTO fixture_records VALUES(?,?)",(n,"fixture-"+str(n)))
                db.commit()
        others=[state/"conversation.json",data/"model.pt",state/"config.json",service]
        for p,raw in zip(others,[b'{"messages":["fixture"]}\n',b"synthetic checkpoint, not v98",
                                 b'{"mode":"review-only"}\n',service.read_bytes()]):p.write_bytes(raw)
        before=inventory.inspect(home)
        backup=root/"backup"
        backup.mkdir()
        records={}
        for p in paths+others:
            rel=p.relative_to(home)
            target=backup/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            if p in paths:
                inventory.backup_sqlite(p,target)
            else:
                shutil.copyfile(p,target)
            records[str(rel)]=dict(sha256=v.sha(v.read(target)),size=target.stat().st_size)
        # Restore into a fresh directory; never overwrite a live tree.
        restored=root/"restored"
        shutil.copytree(backup,restored)
        for name,meta in records.items():
            p=restored/name
            v.require(v.sha(v.read(p))==meta["sha256"] and p.stat().st_size==meta["size"],
                      "restored identity")
        for n,p in enumerate(paths):
            with contextlib.closing(sqlite3.connect(restored/p.relative_to(home))) as db:
                v.require(db.execute("PRAGMA integrity_check").fetchone()==("ok",),"restored database")
                v.require(db.execute("SELECT id,body FROM fixture_records").fetchall()==
                          [(n,"fixture-"+str(n))],"restored semantics")
        v.require(before==inventory.inspect(home),"source inventory changed")
        v.require(v.pointer(store,"current")==parent.name,"previous slot retained")
        out.mkdir()
        v.record(out/"delivery.json",dict(format="synchrony-delivery-witness-v1",
            source_receipt_sha256=v.sha(v.read(source/"receipt.json")),files=receipt["files"],
            parent_manifest_sha256=v.sha(signed("parent")[0]),candidate_manifest_sha256=v.sha(signed("candidate")[0]),
            staged_sequence=402,retained_sequence=401,truncation_refused=True,signature_refused=True,
            legacy_restore=records,restored_databases=3,source_inventory_unchanged=True,
            fixture_only=True,production_authorized=False,owner_activated=False,
            runtime_activation_tested=False,actual_v98_tested=False,
            migration_scope="isolated synthetic historical paths; no owner migration"))
        print("SYNCHRONY_DELIVERY",v.canon(v.get(out/"delivery.json")).decode(),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["sign","consume"])
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--source",type=Path)
    args=parser.parse_args()
    if args.mode=="sign":sign_fixture(args.out)
    else:consume_fixture(args.source,args.out)
