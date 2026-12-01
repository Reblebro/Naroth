"""External Synchrony fixture review gate. Never run from an installed worker.
A structural receipt alone cannot authorize signing. No release or production
authority is created. The caller supplies independent trusted policy and judge key.
"""
import io
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path

from . import convergence_approval as a
from . import verify as v

VERDICT_FORMAT = "naroth-independent-verdict-v1"
POLICY_FORMAT = "naroth-fixture-review-policy-v1"


def canonical_object(raw, limit=256*1024):
    v.require(type(raw) is bytes and 0 < len(raw) <= limit, "JSON bounds")
    obj = v.parse(raw)
    v.require(type(obj) is dict and v.canon(obj) == raw, "canonical object")
    return obj


def judge_signature(raw, signature, public_key, fingerprint):
    v.require(type(public_key) is bytes and 0 < len(public_key) <= 8192 and
              v.sha(public_key) == fingerprint and type(signature) is bytes and
              len(signature) == 64, "judge key identity")
    with tempfile.TemporaryDirectory(prefix="naroth-judge-receipt-") as temp:
        p = Path(temp)
        for name, data in (("key", public_key), ("message", raw), ("sig", signature)):
            (p/name).write_bytes(data)
        result = subprocess.run(
            ["/usr/bin/openssl", "pkeyutl", "-verify", "-pubin", "-inkey",
             str(p/"key"), "-rawin", "-in", str(p/"message"), "-sigfile", str(p/"sig")],
            capture_output=True, timeout=5)
        v.require(result.returncode == 0, "independent verdict signature")


def verify_bundle(manifest, bundle):
    """Match actual archive members to every approved file, without extracting."""
    meta = manifest["bundle"]
    v.require(type(bundle) is bytes and len(bundle) == meta["size"] and
              v.sha(bundle) == meta["sha256"], "bundle identity")
    expected = manifest["files"]
    try:
        with zipfile.ZipFile(io.BytesIO(bundle)) as z:
            entries = z.infolist()
            v.require(len(entries) == len(expected), "archive count")
            seen = set()
            for entry in entries:
                name = entry.filename
                v.require(name in expected and name not in seen and
                          not entry.is_dir() and not entry.flag_bits & 1 and
                          stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG),
                          "archive member")
                meta = expected[name]
                v.require(entry.file_size == meta["size"], "archive member size")
                with z.open(entry) as stream:
                    raw = stream.read(meta["size"]+1)
                v.require(len(raw) == meta["size"] and v.sha(raw) == meta["sha256"],
                          "archive member digest")
                seen.add(name)
            v.require(seen == set(expected), "archive completeness")
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError) as exc:
        raise ValueError("invalid archive") from exc


def checked_review(policy, manifest, bundle, dependencies, migration, verdict,
                   verdict_signature, judge_public_key, now):
    """Reconstruct fixture review only after independent signed behavior evidence.
    Policy is trusted external state, not supplied by candidate or node. The v1
    local fixture envelope is deliberate: network v2 needs its own transport gate.
    An approval decision and Perpetuity release signature remain separate steps.
    """
    keys = {"format", "parent", "parent_tree", "active_sequence", "target",
            "authority", "judge", "model_sha256", "dependencies_sha256",
            "migration_sha256", "revoked_judges", "channel"}
    v.require(type(policy) is dict and set(policy) == keys and
              policy["format"] == POLICY_FORMAT and policy["channel"] == "isolated-test",
              "external fixture policy")
    v.require(all(a.hexid(policy[k], 40) for k in ("parent", "parent_tree")) and
              all(a.hexid(policy[k]) for k in ("target", "authority", "judge",
                  "model_sha256", "dependencies_sha256", "migration_sha256")) and
              type(policy["active_sequence"]) is int and policy["active_sequence"] >= 0 and
              type(now) is int and type(policy["revoked_judges"]) is list and
              all(a.hexid(x) for x in policy["revoked_judges"]), "policy identities")
    v.require(policy["judge"] != policy["authority"] and
              policy["judge"] not in policy["revoked_judges"], "independent judge authority")
    m = v.validate_manifest(canonical_object(manifest), now)
    v.require(m["format"] == v.FORMAT and m["bundle"]["asset_id"] == 0 and
              m["sequence"] > policy["active_sequence"], "local fixture sequence/channel")
    verify_bundle(m, bundle)
    for raw, field in ((dependencies, "dependencies_sha256"), (migration, "migration_sha256")):
        canonical_object(raw)
        v.require(v.sha(raw) == policy[field], "local dependency or migration policy drift")
    q = canonical_object(verdict)
    judge_signature(verdict, verdict_signature, judge_public_key, policy["judge"])
    # Preserve Worker 3's package receipt identities and add behavioral evidence.
    fields = {"format", "parent", "parent_tree", "commit", "tree", "bundle_size",
              "patch_sha256", "plan_sha256", "scope", "structural_verified",
              "package_verified", "fixture_only", "semantic_verified", "production_authorized",
              "manifest_sha256", "bundle_sha256", "model_sha256", "dependencies_sha256",
              "migration_sha256", "sequence", "public", "independent",
              "regressions", "crash_frames", "negative_controls", "limits"}
    v.require(set(q) == fields and q["format"] == VERDICT_FORMAT and
              q["structural_verified"] is True and q["package_verified"] is True and
              q["fixture_only"] is True and q["semantic_verified"] is True and
              q["production_authorized"] is False, "behavior verdict required")
    expected = dict(parent=policy["parent"], parent_tree=policy["parent_tree"],
                    commit=m["commit"], tree=m["tree"], sequence=m["sequence"],
                    bundle_size=len(bundle),
                    manifest_sha256=v.sha(manifest), bundle_sha256=v.sha(bundle),
                    model_sha256=policy["model_sha256"],
                    dependencies_sha256=policy["dependencies_sha256"],
                    migration_sha256=policy["migration_sha256"])
    v.require(all(q[k] == val and type(q[k]) is type(val) for k,val in expected.items()) and
              q["parent"] != q["commit"] and q["parent_tree"] != q["tree"] and
              all(a.hexid(q[k]) for k in ("patch_sha256", "plan_sha256")), "verdict identity")
    scope = q["scope"]
    # Source paths may map to different installed archive names. The independent
    # package verifier attests that mapping; do not guess it here.
    v.require(type(scope) is list and 0 < len(scope) <= 16 and
              all(type(x) is str and len(x) <= 180 and v.FILES.fullmatch(x) for x in scope) and
              len(set(scope)) == len(scope), "verdict scope")
    for field in ("public", "independent"):
        item = q[field]
        v.require(type(item) is dict and set(item) == {"baseline", "candidate", "total"} and
                  all(type(item[k]) is int for k in item) and
                  0 <= item["baseline"] <= item["candidate"] == item["total"] and
                  item["total"] > 0, "behavior cohort")
    v.require(q["public"]["baseline"] < q["public"]["total"] or
              q["independent"]["baseline"] < q["independent"]["total"],
              "no observed baseline failure")
    for field in ("regressions", "crash_frames", "negative_controls"):
        item = q[field]
        v.require(type(item) is dict and set(item) == {"passed", "total"} and
                  all(type(item[k]) is int for k in item) and
                  0 <= item["passed"] <= item["total"] and item["total"] > 0,
                  "behavior counts")
    for field, minimum in (("regressions", 193), ("crash_frames", 13), ("negative_controls", 1)):
        item = q[field]
        v.require(item["passed"] == item["total"] >= minimum, "incomplete independent gates")
    v.require(type(q["limits"]) is list and 0 < len(q["limits"]) <= 16 and
              all(type(x) is str and 0 < len(x) <= 512 for x in q["limits"]), "evaluation limits")
    return a.review(policy["parent"], m["commit"], m["tree"], manifest, bundle,
                    policy["model_sha256"], dependencies, migration, verdict, m["sequence"],
                    policy["target"], policy["authority"])
