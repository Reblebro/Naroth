"""Reproduce the read-only Atlas integration demonstration on an explicit ZIP."""
import argparse,json,tempfile,zipfile,time,statistics,stat
from pathlib import Path,PurePosixPath
import atlas,topics,workflow,development,behavior,self_review

MAX_ARCHIVE_MEMBERS=10000
MAX_ARCHIVE_FILE=256*1024
MAX_ARCHIVE_TOTAL=64*1024*1024
ALLOWED={'.cpp','.c','.hpp','.md','.sh','.ps1'}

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
            if rel.suffix not in ALLOWED:continue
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


def main():
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        base=Path(folder);root=base/'scale';root.mkdir();db=base/'waypoints.sqlite'
        extract_archive(a.archive,root)
        w=workflow.create(db,'!Scale',root,'Investigate witnessPose animation');workflow.step(db,w)
        src=topics.show(db,'!Scale')['files'];r=next(x for x in src if x['path']=='src/game-expedition.cpp')
        for name in ('god.','Animation'):
            topics.create(db,name);topics.link_revision(db,name,r['revision']);topics.connect_topics(db,'!Scale',name)
        k=topics.note(db,'!Scale','finding','Witness pose source','Archived source location for pose investigation.',[r['revision']]);topics.link_note(db,'Animation',k)
        cp=topics.checkpoint(db,'!Scale','Linked witness pose reference','Review the exact source revision')
        before=atlas.where_used(db,r['sha256']);start=atlas.topic_report(db,'!Scale');o=atlas.overview(db)
        # Only change a disposable fixture, not the actual archive.
        f=root/r['path'];f.write_bytes(f.read_bytes()+b'\n// Atlas fixture change\n');workflow.step(db,w)
        after=atlas.where_used(db,r['sha256']);last=atlas.topic_report(db,'!Scale');delta=atlas.checkpoint_delta(db,cp,last['checkpoints'][0]['id'])
        # Separate supported behavior demonstration, not game repair.
        math=base/'math';math.mkdir();(math/'add.py').write_text('def add(x,y): return x-y\n');wid=workflow.create(db,'Arithmetic example',math,'Investigate add');workflow.step(db,wid)
        item=development.list_items(db,wid)[0];candidate=development.check_candidate(db,item['id'],'def add(x,y): return x+y\n');behavior.run(db,candidate['id'],{'function':'add','cases':[{'args':[2,0],'expected':2},{'args':[2,3],'expected':5},{'args':[-4,2],'expected':-2}]})
        audit=self_review.audit(db,Path(__file__).resolve().parent)
        times=[]
        for _ in range(15):
            t=time.perf_counter();atlas.topic_report(db,'!Scale');times.append((time.perf_counter()-t)*1000)
        result={'indexed_scale_files':len(src),'shared_before':before,'shared_after':after,'scale_overview':next(x for x in o['topics'] if x['name']=='!Scale'),'original_work_items':len(start['work_items']),'checkpoint_delta':delta,'arithmetic':atlas.topic_report(db,'Arithmetic example')['behavior_runs'],'self_audit':{'modules':len(audit['snapshot']['files']),'review_candidates':len(audit['snapshot']['review_candidates'])},'median_scale_atlas_ms':statistics.median(times),'timing_repeats':15,'integrity':topics.verify(db)['ok'],'scope':'Temporary source copies; no source execution or live project changes. Arithmetic behavior demonstration is separate from !Scale. Report timings are not a v0.12 speed comparison.'}
        print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
