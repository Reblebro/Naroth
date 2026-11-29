import json,tempfile
from pathlib import Path
import self_dossier as sd,self_plan as sp,self_handoff as h,self_verify as sv,atlas

def main():
    root=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as t:
        db=Path(t)/'waypoints.sqlite';a=sd.full_audit(db,root);p=sp.plan(db,a['id'],'hardware.py');k=p['knowledge']
        r=h.export(db,k,'memory_budget')
        with atlas.snapshot(db) as (conn,_):
            plan,bodies=sv.load_plan(conn,k)
        names={p['target']}|{x['test'] for x in p['selected_tests'] if x['test'] in bodies}
        full=sum(len(bodies[x].encode()) for x in names)
        payload=len(json.dumps(r,ensure_ascii=False,indent=2).encode())
        summary=dict(scope='One actual hardware.py maintenance plan; old full source and related test-file contents vs new scoped JSON handoff. Not equivalent information or runtime benchmark.',full_source_bytes=full,focused_source_bytes=r['source_bytes'],handoff_json_bytes=payload,full_file_count=len(names),matched_tests=r['matched_test_count'],included_tests=len(r['included_tests']),payload_reduction_percent=(1-payload/full)*100,source_reduction_percent=(1-r['source_bytes']/full)*100,tests_executed=0,live_edits=0)
        Path('handoff-example-v26.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');Path('self-development-v26.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
