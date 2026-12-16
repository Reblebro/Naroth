"""Reproducible read-only archive fixture and single-file-change diagnostic measurement."""
import argparse, json, statistics, tempfile, time, zipfile, stat
from pathlib import Path, PurePosixPath
import topics, waypoints, workflow

MAX_ARCHIVE_MEMBERS=10000
MAX_ARCHIVE_FILE=256*1024
MAX_ARCHIVE_TOTAL=64*1024*1024

def extract_archive(archive,root):
    """Extract supported regular files only, with bounded paths and sizes."""
    base=root.resolve();total=0;accepted=[]
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)>MAX_ARCHIVE_MEMBERS:raise ValueError('archive has too many members')
        for info in infos:
            name=info.filename;parts=name.split('/')
            if info.is_dir() and parts and parts[-1]=='':parts=parts[:-1]
            if (not name or '\x00' in name or '\\' in name or PurePosixPath(name).is_absolute()
                    or not parts or any(p in ('','.','..') for p in parts)):
                raise ValueError('unsafe archive path')
            if info.is_dir():continue
            mode=(info.external_attr>>16)&0xFFFF
            if stat.S_IFMT(mode) not in (0,stat.S_IFREG):raise ValueError('unsafe archive member type')
            rel=PurePosixPath(name)
            if not (rel.suffix.lower() in waypoints.EXT or rel.name in waypoints.EXACT):continue
            if info.file_size<0 or info.file_size>MAX_ARCHIVE_FILE:raise ValueError('archive member too large')
            total+=info.file_size
            if total>MAX_ARCHIVE_TOTAL:raise ValueError('archive too large')
            accepted.append((info,parts))
        for info,parts in accepted:
            out=base.joinpath(*parts)
            if out.is_symlink() or not out.resolve(strict=False).is_relative_to(base):raise ValueError('unsafe archive path')
            out.parent.mkdir(parents=True,exist_ok=True);written=0
            with z.open(info) as src,out.open('xb') as dst:
                while True:
                    chunk=src.read(1024*1024)
                    if not chunk:break
                    written+=len(chunk)
                    if written>MAX_ARCHIVE_FILE or written>info.file_size:raise ValueError('archive member too large')
                    dst.write(chunk)

def run(archive):
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp);root=base/'repo';root.mkdir()
        # Fixture archive is the supplied source zip. Extract supported regular files only.
        extract_archive(archive,root)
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
