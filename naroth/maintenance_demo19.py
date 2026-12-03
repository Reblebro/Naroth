"""Compare direct-only test matching with transitive import tracing on a disposable copy."""
import json
import shutil
import tempfile
import time
from pathlib import Path
import self_plan as sp
import self_dossier as sd
import topics
ROOT=Path(__file__).resolve().parent

def run():
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp);root=base/'app';root.mkdir();db=base/'knowledge.sqlite'
        for n in sd.MODULES+sp.TESTS+sp.HELPERS:shutil.copyfile(ROOT/n,root/n)
        a=sd.full_audit(db,root);bodies,_=sp.capture(root,sd.MODULES+sp.TESTS+sp.HELPERS)
        graph={n:sp.imports(b,bodies) or [] for n,b in bodies.items()}
        rows=[]
        for name in sd.MODULES:
            paths=sp.impact(graph,name)
            direct=[n for n in sp.TESTS if name in graph[n]]
            linked=sorted(set(sp.TESTS)&paths.keys())
            rows.append({'module':name,'direct_tests':len(direct),'transitive_tests':len(linked),'additional_test_links':len(linked)-len(direct),'impacted_modules_including_target':len(set(sd.MODULES)&paths.keys())})
        start=time.perf_counter();p=sp.plan(db,a['id'],'hardware.py');elapsed=time.perf_counter()-start
        reused=sp.plan(db,a['id'],'hardware.py')
        unchanged=sp.check(db,p['knowledge'])
        file=root/'hardware.py';original=file.read_text();file.write_text(original+'\n# disposable demonstration edit\n')
        candidate=sd.full_audit(db,root);review=sp.review_delta(db,p['knowledge'],candidate['id'])
        # Also verify unrelated changes and test drift are visible.
        (root/'settings.py').write_text((root/'settings.py').read_text()+'\n# unrelated demo edit\n')
        (root/'test_runtime.py').write_text((root/'test_runtime.py').read_text()+'\n# test drift demo\n')
        candidate2=sd.full_audit(db,root);review2=sp.review_delta(db,p['knowledge'],candidate2['id'])
        direct=sum(r['direct_tests'] for r in rows);linked=sum(r['transitive_tests'] for r in rows)
        return {'scope':'Same source tree; direct-import-only heuristic vs transitive static import tracing, not measured runtime test coverage or actual v0.18 test selector (none existed). Tests not run by planner.', 'modules':len(sd.MODULES),'test_files':len(sp.TESTS),'helper_files':len(sp.HELPERS),'direct_module_test_pairs':direct,'transitive_module_test_pairs':linked,'relative_pair_increase_percent':100*(linked-direct)/direct,'rows':rows,'hardware_plan':p,'plan_seconds':elapsed,'repeat_plan_reused':reused['knowledge']==p['knowledge'] and reused['status']=='reused','unchanged_check':unchanged,'candidate_review':review,'extra_change_review':review2,'integrity_ok':topics.verify(db)['ok']}
if __name__=='__main__':
    result=run();(ROOT/'self-development-v19.json').write_text(json.dumps(result,indent=2)); print(json.dumps({k:v for k,v in result.items() if k not in ('hardware_plan','candidate_review','extra_change_review','rows','unchanged_check')},indent=2));print('hardware direct/transitive',next(r for r in result['rows'] if r['module']=='hardware.py'));print('extra changes',result['extra_change_review']['other_changed_modules'],result['extra_change_review']['test_scope_drift'])
