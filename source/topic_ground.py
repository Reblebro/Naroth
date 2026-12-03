"""Use an explicitly linked topic to select a native code reference."""
import argparse,json
from pathlib import Path
import topics,grounded,settings

def select_topic_reference(db,name,prompt,path=None):
    with topics.dbopen(db,True) as conn:
        tid=topics.name_id(conn,name);members=topics.member_revisions(conn,tid)
        # A pinned historical revision remains available via topic browsing, but is
        # not silently supplied as a current code example.
        rows=[];seen=set()
        for rid,root,rel,digest,status in members:
            if status!='current' or not rel.endswith('.py'):continue
            qualified=str(Path(root)/rel)
            if path is not None and path not in (qualified,rel):continue
            if digest in seen:continue
            seen.add(digest);rows.append((qualified,rid,digest))
        ref,reason=grounded.choose_indexed_reference(conn,rows,prompt)
    return ref,reason

def complete_topic(model,db,name,prompt,path=None,tokens=48):
    ref,reason=select_topic_reference(db,name,prompt,path)
    result=grounded.complete_reference(model,prompt,ref,reason,tokens)
    result['topic']=name;result['source_policy']='current indexed sources explicitly linked to topic; refresh first'
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('name');p.add_argument('prompt');p.add_argument('--path');p.add_argument('--tokens',type=int,default=48);p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');p.add_argument('--model',type=Path,default=settings.HOME/'development-v49'/'best.pt');a=p.parse_args()
    from runtime_profile import load_for_inference
    m,_=load_for_inference(a.model);print(json.dumps(complete_topic(m,a.db,a.name,a.prompt,a.path,a.tokens),indent=2,ensure_ascii=False))
if __name__=='__main__':main()
