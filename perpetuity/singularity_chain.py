"""Bounded, external two-transition fixture authority.

Run only in a trusted controller process, outside the installed runtime's UID
and mount namespace. Never expose this object, its key directory, or its input
channel to candidate code. No network, publication, owner trust or command
execution. The independent observer and judge keys must be pinned externally.
A caller must actually observe the installed runtime; a signed observation
is not independent proof that a compromised observer told the truth.
"""
import copy
import os
import secrets
import stat
import time
from pathlib import Path
from . import verify as v, convergence_approval as a
from . import synchrony_review as review, synchrony_signer_bridge as bridge

OBS_FORMAT="naroth-fixture-activation-observation-v1"
PIN_FIELDS={"manifest_sha256","verdict_sha256","judge_sha256","plan_sha256","patch_sha256"}
OBS_FIELDS={"format","target","challenge","sequence","commit","tree","manifest_sha256",
            "previous_manifest_sha256","model_sha256","ready","state_preserved",
            "next_plan_sha256","next_task","checked","fixture_only","production_authorized"}


class FixtureChain:
    """Retain ONE independently held test key for at most two signed transitions.

    The trusted orchestrator pins each verdict/manifest; an independent decision
    authority signs the resulting review record. A separately pinned observer
    signs the actual healthy activation and next runtime-origin plan identity.
    The runtime cannot submit trusted pins or mint either receipt. No automatic
    retries or alternate ancestry after a signature is issued.
    """
    def __init__(self, *, private_key, release_public_key, decision_public_key,
                 observer_public_key, instance, parent_manifest, parent_signature,
                 parent_bundle, dependencies, migration, model_sha256,
                 first_pins, lifetime_seconds=900):
        self._private=Path(private_key)
        st=self._private.lstat(); ds=self._private.parent.lstat()
        v.require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid()
                  and not st.st_mode&0o077 and stat.S_ISDIR(ds.st_mode)
                  and ds.st_uid==os.getuid() and not ds.st_mode&0o077,
                  "private signer key directory/permissions")
        v.require(type(lifetime_seconds) is int and 30<=lifetime_seconds<=1800,
                  "bounded fixture session")
        v.require(all(type(k) is bytes and 0<len(k)<=8192 for k in
                  (release_public_key,decision_public_key,observer_public_key))
                  and len({v.sha(k) for k in (release_public_key,decision_public_key,observer_public_key)})==3,
                  "independent release, decision and observer keys")
        v.require(a.hexid(instance) and a.hexid(model_sha256),"fixture identities")
        review.canonical_object(dependencies);review.canonical_object(migration)
        self._pub=release_public_key;self._decision=decision_public_key;self._observer=observer_public_key
        self._instance=instance;self._model=model_sha256;self._dep=dependencies;self._migration=migration
        self._parent=(parent_manifest,parent_signature,parent_bundle)
        pm=review.canonical_object(parent_manifest)
        # Verify the already signed genesis with the exact fixture public key.
        review.judge_signature(parent_manifest,parent_signature,self._pub,v.sha(self._pub))
        v.validate_manifest(pm,int(time.time()))
        v.require(pm["format"]==v.FORMAT and pm["bundle"]["asset_id"]==0,"fixture genesis")
        review.verify_bundle(pm,parent_bundle)
        self._pm=pm;self._genesis=pm["commit"];self._pins=self._validate_pins(first_pins)
        self._end=time.monotonic()+lifetime_seconds;self._pending=None
        self._count=0;self._history=[];self._last_obs=None;self._closed=False
        self._revoked_decisions=set();self._revoked_keys=set()

    @property
    def target(self):
        return bridge.fixture_target(self._pub,self._instance)

    def _live(self):
        v.require(not self._closed and time.monotonic()<self._end,"fixture authority closed or expired")

    def _validate_pins(self,pins):
        v.require(type(pins) is dict and set(pins)==PIN_FIELDS and all(a.hexid(x) for x in pins.values()),
                  "trusted candidate pins")
        v.require(pins["judge_sha256"] not in {v.sha(self._pub),v.sha(self._decision),v.sha(self._observer)},
                  "independent judge")
        return dict(pins)

    def revoke(self, *, decisions=(), keys=()):
        """Trusted controller may revoke but cannot remove prior revocations."""
        self._live()
        v.require(all(a.hexid(x) for x in (*decisions,*keys)),"revocation identity")
        self._revoked_decisions.update(decisions);self._revoked_keys.update(keys)

    def pin_successor(self,pins):
        """Trusted operator/judge handoff only, after real A health observation."""
        self._live()
        v.require(self._count==1 and self._pending is None and self._last_obs is not None
                  and self._pins is None,"successor cannot be pinned yet")
        p=self._validate_pins(pins)
        v.require(p["plan_sha256"]==self._last_obs["next_plan_sha256"]
                  and p["patch_sha256"]!=self._history[0]["patch_sha256"],
                  "successor must be the distinct observed runtime proposal")
        self._pins=p

    def _review(self,manifest,bundle,plan,verdict,verdict_signature,judge_public_key):
        self._live()
        v.require(self._count<2 and self._pending is None and self._pins is not None,
                  "no eligible transition")
        p=self._pins
        v.require(v.sha(manifest)==p["manifest_sha256"] and v.sha(verdict)==p["verdict_sha256"]
                  and v.sha(plan)==p["plan_sha256"] and v.sha(judge_public_key)==p["judge_sha256"]
                  and p["judge_sha256"] not in self._revoked_keys
                  and v.sha(self._pub) not in self._revoked_keys
                  and v.sha(self._observer) not in self._revoked_keys,"externally pinned transition")
        q=review.canonical_object(verdict)
        v.require(q["patch_sha256"]==p["patch_sha256"] and q["plan_sha256"]==p["plan_sha256"],
                  "patch/plan binding")
        plan_obj=review.canonical_object(plan,2*1024*1024)
        pm=self._pm
        v.require(plan_obj.get("format")=="continuance-plan-v1" and
                  plan_obj.get("source")==pm["commit"] and plan_obj.get("tree")==pm["tree"] and
                  plan_obj.get("manifest_sha256")==v.sha(self._parent[0]) and
                  plan_obj.get("slot")==v.slotname(pm,self._parent[0]) and
                  plan_obj.get("production_authorized") is False and
                  plan_obj.get("phase")=="awaiting_review" and a.hexid(plan_obj.get("task")),
                  "runtime plan provenance")
        if self._count:
            v.require(plan_obj["task"]==self._last_obs["next_task"]
                      and plan_obj["task"]!=self._history[0]["task"]
                      and q["candidate"] not in (self._genesis, self._history[0]["commit"]),
                      "distinct installed successor")
        policy=dict(format=review.POLICY_FORMAT,parent=pm["commit"],parent_tree=pm["tree"],
                    active_sequence=pm["sequence"],target=self.target,authority=v.sha(self._decision),
                    judge=p["judge_sha256"],model_sha256=self._model,
                    dependencies_sha256=v.sha(self._dep),migration_sha256=v.sha(self._migration),
                    revoked_judges=sorted(self._revoked_keys),channel="isolated-test")
        now=int(time.time())
        record=review.checked_review(policy,manifest,bundle,self._dep,self._migration,
                                     verdict,verdict_signature,judge_public_key,now)
        v.require(record["sequence"]==pm["sequence"]+1,"exact next sequence")
        return policy,record,plan_obj

    def review_candidate(self,**evidence):
        """Return the exact independent review for a separate decision signer."""
        return self._review(**evidence)[1]

    def sign_next(self, *, decision, decision_signature, **evidence):
        policy,record,plan=self._review(**evidence)
        raw,sig,bundle=self._parent
        anchor=dict(format="naroth-fixture-anchor-v1",instance=self._instance,
                    release_key_sha256=v.sha(self._pub),parent_manifest_sha256=v.sha(raw),
                    parent_bundle_sha256=v.sha(bundle),sequence=self._pm["sequence"],
                    fixture_only=True,production_authorized=False)
        signature,receipt=bridge.sign_transition(policy=policy,anchor=anchor,parent_manifest=raw,
                    parent_signature=sig,parent_bundle=bundle,candidate_manifest=evidence["manifest"],
                    candidate_bundle=evidence["bundle"],dependencies=self._dep,migration=self._migration,
                    verdict=evidence["verdict"],verdict_signature=evidence["verdict_signature"],
                    judge_public_key=evidence["judge_public_key"],decision=decision,
                    decision_signature=decision_signature,decision_public_key=self._decision,
                    release_public_key=self._pub,release_private_key=self._private,
                    revoked_decisions=self._revoked_decisions,revoked_authorities=self._revoked_keys,
                    now=int(time.time()))
        challenge=secrets.token_hex(32)
        self._pending=dict(manifest=evidence["manifest"],bundle=evidence["bundle"],signature=signature,
                           receipt=receipt,task=plan["task"],patch_sha256=self._pins["patch_sha256"],
                           challenge=challenge,issued=int(time.time()))
        self._pins=None
        return signature,copy.deepcopy(receipt),challenge

    def accept_activation(self,raw,signature):
        """Advance only on an independent, fresh, exact installed health witness."""
        self._live()
        v.require(self._pending is not None,"no pending signed transition")
        p=self._pending;now=int(time.time())
        v.require(v.sha(self._observer) not in self._revoked_keys and
                  v.sha(self._pub) not in self._revoked_keys,"observer or release key revoked")
        review.judge_signature(raw,signature,self._observer,v.sha(self._observer))
        q=review.canonical_object(raw,8192);m=v.parse(p["manifest"])
        v.require(set(q)==OBS_FIELDS and q["format"]==OBS_FORMAT and q["target"]==self.target
                  and q["challenge"]==p["challenge"] and type(q["checked"]) is int
                  and p["issued"]<=q["checked"]<=now and now-q["checked"]<=60,
                  "fresh independently observed activation")
        v.require(type(q["sequence"]) is int and q["sequence"]==m["sequence"]
                  and q["commit"]==m["commit"] and q["tree"]==m["tree"]
                  and q["manifest_sha256"]==v.sha(p["manifest"])
                  and q["previous_manifest_sha256"]==v.sha(self._parent[0])
                  and q["model_sha256"]==self._model and q["ready"] is True
                  and q["state_preserved"] is True and q["fixture_only"] is True
                  and q["production_authorized"] is False,"exact healthy fixture activation")
        if self._count==0:
            v.require(a.hexid(q["next_plan_sha256"]) and a.hexid(q["next_task"])
                      and q["next_task"]!=p["task"],"distinct runtime-origin next task required")
        else:
            v.require((q["next_plan_sha256"] is None and q["next_task"] is None) or
                      (a.hexid(q["next_plan_sha256"]) and a.hexid(q["next_task"])),"next observation")
        self._history.append(dict(commit=m["commit"],sequence=m["sequence"],
                  task=p["task"],patch_sha256=p["patch_sha256"],observation_sha256=v.sha(raw),
                  signature_sha256=v.sha(p["signature"]),release_key_sha256=v.sha(self._pub)))
        self._parent=(p["manifest"],p["signature"],p["bundle"]);self._pm=m
        self._last_obs=copy.deepcopy(q);self._pending=None;self._count+=1
        if self._count==2:self._closed=True
        return self.receipt()

    def receipt(self):
        return dict(format="naroth-bounded-fixture-chain-v1",target=self.target,
                    release_key_sha256=v.sha(self._pub),genesis=self._genesis,
                    transitions=copy.deepcopy(self._history),complete=self._count==2,
                    fixture_only=True,production_authorized=False,
                    authority_closed=self._closed)

    def close(self):
        """Disable controller. Caller destroys private key/isolated environment."""
        self._closed=True;self._pins=None;self._pending=None
