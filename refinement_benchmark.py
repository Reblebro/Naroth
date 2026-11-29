"""Reproducible read-only archive fixture and single-file-change diagnostic measurement."""
import argparse, json, statistics, tempfile, time, zipfile
from pathlib import Path
import topics, waypoints, workflow

def run(archive):
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp);root=base/'repo';root.mkdir()
        # Fixture archive is the supplied source zip. Extract supported regular files only.
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                rel=Path(info.filename)
                if info.is_dir() or rel.is_absolute() or '..' in rel.parts or not (rel.suffix.lower() in waypoints.EXT or rel.name in waypoints.EXACT):continue
                if info.file_size>256*1024:continue
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(info))
        db=base/'state.sqlite';wid=workflow.create(db,'!Scale',root,'Investigate witness pose animation');a=workflow.step(db,wid)
        sample=root/'src'/'game-expedition.cpp';original=sample.read_bytes();sample.write_bytes(original+b'\n// temporary measurement fixture\n');b=workflow.step(db,wid)
        sample.write_bytes(original);c=workflow.step(db,wid)
        with workflow.open_db(db,True) as conn:
            files=dict(conn.execute('SELECT path,revision FROM current WHERE root=?',(str(root),)))
            cold=[];warm=[]
            for i in range(9):
                conn.execute('DELETE FROM diagnostic_cache_v09')
                t=time.perf_counter();x=workflow.diagnose(conn,files);cold.append(time.perf_counter()-t)
                t=time.perf_counter();y=workflow.diagnose(conn,files);warm.append(time.perf_counter()-t)
                assert x['findings']==y['findings'] and x['file_types']==y['file_types']
        return {'indexed':a['indexed'],'initial_cache':a['report']['diagnostic_cache'],'single_edit_cache':b['report']['diagnostic_cache'],'restored_cache':c['report']['diagnostic_cache'],'goal_links':a['report']['goal_source_links'],'search_spaced_identifier':[r['path'] for r in waypoints.search(db,root,'witness pose',5)],'historical_checkpoint_count':len(workflow.show(db,wid)['events']),'integrity':topics.verify(db)['ok'],'cold_diagnostics_median_ms':round(statistics.median(cold)*1000,3),'warm_diagnostics_median_ms':round(statistics.median(warm)*1000,3),'scope':'Temporary source archive copy. Diagnostic phase only, not whole workflow or energy use. Nine paired repeats in this environment.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);print(json.dumps(run(p.parse_args().archive),indent=2))
