"""External review contract; never signs, installs or grants production authority."""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'),
                       ensure_ascii=True, allow_nan=False) + '\n').encode()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def hexid(value, length=64):
    return type(value) is str and re.fullmatch('[0-9a-f]{%d}' % length, value) is not None


def review(parent, commit, tree, manifest, bundle, model, dependencies, migration,
           verdict, sequence, target, authority):
    """Bind exact bytes, independent verdict and preserved model identity."""
    require(all(hexid(x, 40) for x in (parent, commit, tree)), 'source identity')
    require(parent != commit, 'unchanged source')
    require(all(hexid(x) for x in (model, target, authority)), 'local identity')
    require(type(sequence) is int and 0 < sequence < 10**9, 'sequence')
    for raw in (manifest, bundle, dependencies, migration, verdict):
        require(type(raw) is bytes and 0 < len(raw) <= 32*1024*1024, 'artifact bounds')
    return dict(format='naroth-review-v1', parent=parent, commit=commit, tree=tree,
                manifest_sha256=digest(manifest), bundle_sha256=digest(bundle),
                bundle_size=len(bundle), model_sha256=model,
                dependencies_sha256=digest(dependencies), migration_sha256=digest(migration),
                verdict_sha256=digest(verdict), sequence=sequence, target=target,
                authority=authority, channel='isolated-test', production_authorized=False)


def decision(record, disposition, issued, expires):
    require(record.get('format') == 'naroth-review-v1' and
            record.get('channel') == 'isolated-test' and
            record.get('production_authorized') is False, 'fixture review only')
    require(disposition in ('approved', 'rejected'), 'decision disposition')
    require(type(issued) is int and type(expires) is int and
            0 < expires-issued <= 86400, 'decision validity')
    return dict(format='naroth-owner-decision-v1', review_sha256=digest(canonical(record)),
                disposition=disposition, issued=issued, expires=expires,
                authority=record['authority'], target=record['target'],
                channel='isolated-test', production_authorized=False)


def verify_decision(record, signed, signature, public_key, expected_authority,
                    expected_target, active_parent, active_sequence, now,
                    revoked_decisions, revoked_keys):
    """Verify external signed receipt. A positive receipt is NOT a release signature.
    Caller reconstructs record from independently verified artifacts, and provides
    trusted current policy/revocation snapshots. Never consumes worker authority.
    """
    require(type(public_key) is bytes and 0 < len(public_key) <= 8192 and
            type(signature) is bytes and len(signature) == 64, 'signature bounds')
    require(digest(public_key) == expected_authority == record.get('authority') and
            expected_authority not in revoked_keys, 'authority mismatch or revoked')
    require(record.get('target') == expected_target, 'wrong target')
    require(type(signed) is bytes and 0 < len(signed) <= 8192, 'decision bounds')
    try:
        parsed = json.loads(signed)
        require(type(parsed) is dict and signed == canonical(parsed), 'noncanonical decision')
        require(parsed == decision(record, parsed.get('disposition'), parsed.get('issued'),
                                   parsed.get('expires')), 'decision binding')
    except (TypeError, KeyError, UnicodeError) as exc:
        raise ValueError('malformed decision') from exc
    with tempfile.TemporaryDirectory() as temp:
        p = Path(temp)
        for name, raw in [('key', public_key), ('message', signed), ('signature', signature)]:
            (p/name).write_bytes(raw)
        result = subprocess.run(['/usr/bin/openssl', 'pkeyutl', '-verify', '-pubin',
                                 '-inkey', str(p/'key'), '-rawin', '-in', str(p/'message'),
                                 '-sigfile', str(p/'signature')], capture_output=True, timeout=5)
        require(result.returncode == 0, 'invalid decision signature')
    identity = digest(signed)
    if identity in revoked_decisions:
        state = 'revoked'
    elif not parsed['issued'] <= now < parsed['expires']:
        state = 'expired' if now >= parsed['expires'] else 'not_yet_valid'
    elif record['parent'] != active_parent or type(active_sequence) is not int or record['sequence'] <= active_sequence:
        state = 'stale'
    else:
        state = parsed['disposition']
    return dict(format='naroth-decision-receipt-v1', state=state,
                review_sha256=parsed['review_sha256'], decision_sha256=identity,
                parent=record['parent'], commit=record['commit'], tree=record['tree'],
                fixture_only=True, production_authorized=False)
