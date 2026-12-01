"""One-time owner migration preparation. No unit enable or legacy overwrite.
Install fixed control files and signed initial diagnostic runtime in an isolated root.
The owner must review real legacy consumers before switching an existing service.
"""
import argparse,os,shutil,sys
from pathlib import Path
import bootstrap as b,verify as v
SOURCE=Path(__file__).resolve().parent
def install(home,raw,sig,bundle,key,channel,interval=300,model_contract=None,fixture_mode=False,expected_fingerprint=None):
    home=home.resolve(strict=True);v.require(home.is_dir() and home.stat().st_uid==os.getuid(),"home owner")
    root=home/".local/share/naroth-perpetuity";state=home/".local/state/naroth-perpetuity"
    control=root/"control";control.mkdir(parents=True,mode=0o700,exist_ok=True);state.mkdir(parents=True,mode=0o700,exist_ok=True)
    v.require(not root.is_symlink() and not state.is_symlink() and not control.is_symlink(),"root symlink")
    for name in ("bootstrap.py","verify.py","client.py","task_queue.py","node_status.py","inventory.py","continuance.py"):
        target=control/name;data=v.read(SOURCE/name)
        if target.exists():v.require(v.read(target)==data,"bootstrap replacement requires independent migration")
        else:v.atomic(target,data)
    trust=control/"owner.pub";pub=v.read(key,8192)
    if channel=="github" or channel.startswith("github-fixture:"):v.require(expected_fingerprint==v.sha(pub),"explicit trust fingerprint required")
    v.require(fixture_mode==channel.startswith("github-fixture:"),"fixture policy")
    if trust.exists():v.require(v.read(trust)==pub,"trust root replacement denied")
    else:v.atomic(trust,pub)
    model_digest=None
    if model_contract is not None:
        data=v.canon(model_contract);model_digest=v.sha(data)
        target=control/"model.json"
        if target.exists():v.require(v.read(target)==data,"model policy replacement denied")
        else:v.atomic(target,data)
    config=dict(format="perpetuity-install-v1",channel=channel,interval=interval,root=str(root),state=str(state),python=sys.executable,trust_sha256=v.sha(pub),model_contract_sha256=model_digest,fixture_mode=fixture_mode)
    conf=control/"install.json"
    if conf.exists():v.require(v.get(conf)==config,"installed policy changed")
    else:v.record(conf,config)
    # Detect legacy consumers; never disable them or claim migration completed.
    units=home/".config/systemd/user";legacy=[n for n in ("seth-updater.service","seth-updater.timer","seth-managed-updates.service","seth-managed-updates.timer","seth-room.service","seth-mailbox.service") if (units/n).exists()]
    layout=dict(download_only=(home/".local/share/seth-updater/release_updater.py").is_file(),legacy_app=(home/".local/share/seth-native-v49/app").is_dir(),legacy_state=(home/".local/share/seth-native").is_dir(),managed_pointer=(home/".local/share/seth-activation/current").is_symlink(),legacy_units=legacy,legacy_preserved=True,production_migration=False)
    v.model_contract(root)
    name=b.initial(root,state,raw,sig,bundle,trust)
    def quote(s):
        v.require("\n" not in s and "\r" not in s and "\x00" not in s,"unit argument")
        return '"'+s.replace("\\","\\\\").replace('"','\\"').replace("%","%%").replace("$","$$")+'"'
    args=[sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(root),"--state",str(state),"--key",str(trust),"--channel",channel,"--interval",str(interval)]
    unit="[Unit]\nDescription=Naroth Perpetuity review service\nStartLimitIntervalSec=300\nStartLimitBurst=3\n[Service]\nType=simple\nExecStart="+" ".join(quote(s) for s in args)+"\nRestart=on-failure\nRestartSec=30\nUMask=0077\nNoNewPrivileges=true\nNice=10\n[Install]\nWantedBy=default.target\n"
    v.atomic(control/"naroth-perpetuity.service",unit.encode())
    result=dict(format="perpetuity-migration-review-v1",initial=name,layout=layout,unit_prepared=True,unit_enabled=False,physical_activation=False)
    v.record(root/"migration.json",result);return result
def main():
    p=argparse.ArgumentParser()
    for k in ("home","manifest","signature","bundle","key"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--channel",required=True);p.add_argument("--model-contract",type=Path);p.add_argument("--fingerprint");a=p.parse_args()
    print(v.canon(install(a.home,v.read(a.manifest,262144),v.read(a.signature,64),v.read(a.bundle),a.key,a.channel,model_contract=v.get(a.model_contract) if a.model_contract else None,expected_fingerprint=a.fingerprint)).decode(),end="")
if __name__=="__main__":main()
