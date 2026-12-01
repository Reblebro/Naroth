"""Independent review decision binding. Does not sign or activate anything.
Use in an owner-side, separately trusted lane. The service cannot consume it
as an activation authorization: Perpetuity's independent signature gate still applies.
"""
import re,time
from pathlib import Path
import verify as v
def request(record,channel,target,expires,now=None):
    now=int(time.time()) if now is None else now
    v.require(record["format"]=="continuance-approval-review-v1" and record["decision"]=="pending_owner_review" and record["production_authorized"] is False,"not review evidence")
    v.require(channel=="isolated-test" and re.fullmatch("[a-f0-9]{64}",target),"review fixture target")
    v.require(type(expires) is int and now<expires<=now+86400,"approval validity")
    return dict(format="continuance-decision-v1",review_sha256=v.sha(v.canon(record)),parent=record["parent"],commit=record["commit"],manifest_sha256=record["manifest_sha256"],bundle_sha256=record["bundle_sha256"],sequence=record["sequence"],channel=channel,target=target,expires=expires,decision="approve_test_only")
def check(decision,record,manifest,bundle,active_parent,channel,target,revoked,now=None):
    now=int(time.time()) if now is None else now
    v.require(type(decision) is dict and decision==request(record,channel,target,decision.get("expires"),now),"exact approval binding")
    v.require(v.sha(v.canon(decision)) not in revoked,"revoked decision")
    v.require(active_parent==record["parent"],"stale parent")
    v.require(v.sha(manifest)==record["manifest_sha256"] and v.sha(bundle)==record["bundle_sha256"],"candidate content drift")
    m=v.validate_manifest(v.parse(manifest),now)
    v.require(m["commit"]==record["commit"] and m["tree"]==record["tree"] and m["sequence"]==record["sequence"] and m["bundle"]["sha256"]==record["bundle_sha256"] and len(bundle)==m["bundle"]["size"],"candidate manifest binding")
    return dict(format="continuance-decision-check-v1",candidate=record["commit"],decision_sha256=v.sha(v.canon(decision)),fixture_only=True,production_authorized=False)
