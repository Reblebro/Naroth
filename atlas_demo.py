"""Reproduce the read-only Atlas integration demonstration on an explicit ZIP."""
import argparse,json,tempfile,zipfile,time,statistics
from pathlib import Path
import atlas,topics,workflow,development,behavior,self_review


def main():
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        base=Path(folder);root=base/'scale';root.mkdir();db=base/'waypoints.sqlite'
        with zipfile.ZipFile(a.archive) as z:
            for f in z.infolist():
                name=Path(f.filename)
                if f.is_dir() or name.is_absolute() or '..' in name.parts:continue
                if name.suffix not in {'.cpp','.c','.hpp','.md','.sh','.ps1'}:continue
                if f.file_size>256*1024:continue
                out=root/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(z.read(f))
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
