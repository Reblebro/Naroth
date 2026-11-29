"""Reproduce audit coverage and comparison on a disposable source copy."""
import tempfile, shutil, json, time, statistics
from pathlib import Path
import self_dossier as sd
import self_review as sr
import topics
import atlas
ROOT=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as t:
    tmp=Path(t); app=tmp/'app';app.mkdir();db=tmp/'waypoints.sqlite'
    for name in sd.MODULES:shutil.copyfile(ROOT/name, app/name)
    old=sr.audit(db,app);new=sd.full_audit(db,app);report=sd.dossier(db,new['id'])
    repeats=[]
    for _ in range(9):
        start=time.perf_counter();r=sd.full_audit(db,app);repeats.append(time.perf_counter()-start)
    target=app/'hardware.py';original=target.read_text();target.write_text('# A comment-only change for the audit demonstration\n'+original)
    comment=sd.full_audit(db,app);diff=sd.delta(db,new['id'],comment['id'])
    target.write_text(original+'\n\ndef demo_added_function():\n    return 1\n');changed=sd.full_audit(db,app);diff2=sd.delta(db,comment['id'],changed['id'])
    target.write_text(original);restored=sd.full_audit(db,app)
    assert restored['snapshot']['files']['hardware.py']['revision']==new['snapshot']['files']['hardware.py']['revision']
    def stats(a):
        files=a['snapshot']['files'];return {'modules':len(files),'functions':sum(len(f['analysis']['functions']) for f in files.values()),'review_hints':len(a['snapshot']['review_candidates'])}
    result={'scope':'Both audit scopes run on the same disposable v0.18 tree. Coverage is a maintenance capability, not intelligence or performance.', 'legacy':stats(old),'expanded':stats(new),'expected_modules':len(sd.MODULES),'categories':report['categories'],'static_import_edges':len(report['dependencies']), 'repeat_cache_hits':r['cache_hits'],'repeat_cache_misses':r['cache_misses'],'repeat_audit_status':r['status'],'median_repeat_seconds':statistics.median(repeats),'comment_only_delta':next(x for x in diff['modules'] if x['path']=='hardware.py'),'added_function_delta':next(x for x in diff2['modules'] if x['path']=='hardware.py'),'restored_revision_reused':True,'integrity_ok':topics.verify(db)['ok'],'atlas_audit_records':len(atlas.topic_report(db,sr.TOPIC)['self_audits'])}
    (ROOT/'self-development-v18.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if not k.endswith('_delta')},indent=2))
