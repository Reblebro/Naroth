"""Read-only evidence navigation over existing waypoint records.
No source scans, inference, execution, edits, or automatic promotion.
All queries in a report use one SQLite read transaction.
"""
import argparse
import contextlib
import json
import sqlite3
from pathlib import Path
import settings

SCOPE = 'Archived evidence only; index currency is not live disk verification. Test results are limited to their recorded suite and engine. Review findings are not confirmed defects or deployment approval.'
REQUIRED = {'topics','topic_roots','topic_links','topic_knowledge','topic_edges','knowledge','knowledge_evidence','topic_checkpoints','revisions','current','blobs'}
OPTIONAL = {'workflows','workflow_events','work_items','work_candidates','work_reviews','behavior_runs','self_audits_v12','self_reviews_v12'}

@contextlib.contextmanager
def snapshot(path):
    # URI escapes punctuation in filenames. Do not create a DB on a read request.
    uri = Path(path).resolve(strict=True).as_uri() + '?mode=ro'
    with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not REQUIRED <= tables:
            raise ValueError('Waypoint database has not been initialized; open an existing topic first')
        yield db, tables


def rows(db, query, args=()):
    return [dict(r) for r in db.execute(query,args)]


def scalar(db, query, args=()):
    return db.execute(query,args).fetchone()[0]


def bound(limit):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError('Limit must be 1–200')
    return limit


def topic_id(db,name):
    row=db.execute('SELECT id FROM topics WHERE name=?',(name,)).fetchone()
    if row is None: raise ValueError('Unknown topic')
    return row[0]

# Membership deliberately does not follow related-topic edges. Explicit source
# links may refer to historical revisions; dynamic roots expose indexed heads.
MEMBERS = '''WITH members AS (
    SELECT topic,revision FROM topic_links
    UNION SELECT tr.topic,c.revision FROM topic_roots tr JOIN current c ON c.root=tr.root
)'''
FRESH = "CASE WHEN r.id IS NULL OR r.digest IS NULL THEN 'missing_evidence' WHEN c.revision=r.id THEN 'current_index' WHEN c.revision IS NULL THEN 'not_currently_indexed' ELSE 'historical_index' END"


def overview(path, limit=50, after=0):
    limit=bound(limit)
    if type(after) is not int or after<0: raise ValueError('Invalid cursor')
    with snapshot(path) as (db,tables):
        result=rows(db,MEMBERS+''', sources AS (
            SELECT m.topic,count(*) AS source_links,count(DISTINCT r.digest) AS unique_source_bodies,
            sum(c.revision=r.id) AS current_sources
            FROM members m JOIN revisions r ON r.id=m.revision AND r.digest IS NOT NULL
            LEFT JOIN current c ON c.root=r.root AND c.path=r.path GROUP BY m.topic),
            notes AS (SELECT topic,count(*) AS knowledge_links FROM topic_knowledge GROUP BY topic),
            cps AS (SELECT topic,count(*) AS checkpoints,max(id) AS latest_checkpoint FROM topic_checkpoints GROUP BY topic)
            SELECT t.id,t.name,coalesce(s.source_links,0) AS source_links,
            coalesce(s.unique_source_bodies,0) AS unique_source_bodies,coalesce(s.current_sources,0) AS current_sources,
            coalesce(n.knowledge_links,0) AS knowledge_links,coalesce(p.checkpoints,0) AS checkpoints,p.latest_checkpoint
            FROM topics t LEFT JOIN sources s ON s.topic=t.id LEFT JOIN notes n ON n.topic=t.id
            LEFT JOIN cps p ON p.topic=t.id WHERE t.id>? ORDER BY t.id LIMIT ?''',(after,limit+1))
        more=len(result)>limit; result=result[:limit]
        shared=scalar(db,MEMBERS+''', shared AS (SELECT r.digest FROM members m JOIN revisions r ON r.id=m.revision WHERE r.digest IS NOT NULL GROUP BY r.digest HAVING count(DISTINCT m.topic)>1) SELECT count(*) FROM shared''')
        counts={k:scalar(db,'SELECT count(*) FROM '+k) for k in sorted((REQUIRED|OPTIONAL)&tables) if k not in {'current','topic_roots','topic_edges','knowledge_evidence'}}
        return {'scope':SCOPE,'topics':result,'totals':counts,'shared_source_bodies':shared,'next_after':result[-1]['id'] if more else None,'available_subsystems':sorted(OPTIONAL&tables)}


# Scope evidence aggregation to the selected topic instead of recalculating
# all candidate relationships in the library. The same rules apply to archived
# candidates AND their behavioral runs, even when candidate rows are truncated.
CANDIDATE_SCOPE = """WITH candidates AS (
    SELECT wc.id,wc.item,wc.knowledge,wc.checkpoint,i.revision,r.path,wc.digest AS candidate_sha256,wc.report,
           c.revision AS indexed_revision
    FROM work_candidates wc JOIN work_items i ON i.id=wc.item JOIN workflows w ON w.id=i.workflow
    JOIN revisions r ON r.id=i.revision LEFT JOIN current c ON c.root=r.root AND c.path=r.path WHERE w.topic=?
), flags AS (
    SELECT q.id,count(e.revision) AS evidence_count,
           max(CASE WHEN e.revision=q.revision THEN 1 ELSE 0 END) AS has_base,
           sum(CASE WHEN r.id IS NULL OR r.digest IS NULL THEN 1 ELSE 0 END) AS missing,
           sum(CASE WHEN r.id IS NULL OR c.revision IS NULL OR c.revision<>r.id THEN 1 ELSE 0 END) AS noncurrent
    FROM candidates q JOIN knowledge_evidence e ON e.knowledge=q.knowledge
    LEFT JOIN revisions r ON r.id=e.revision LEFT JOIN current c ON c.root=r.root AND c.path=r.path GROUP BY q.id
), candidate_state AS (
    SELECT q.*,CASE WHEN coalesce(f.has_base,0)=0 OR f.missing>0 THEN 'missing_evidence'
      WHEN q.indexed_revision IS NULL THEN 'base_not_indexed'
      WHEN q.indexed_revision<>q.revision THEN 'historical_base'
      WHEN f.noncurrent>0 THEN 'reference_not_current' ELSE 'current_index' END AS evidence_status
    FROM candidates q LEFT JOIN flags f ON f.id=q.id
)"""


def candidate_rows(db, tid, limit):
    return rows(db,CANDIDATE_SCOPE+""" SELECT q.id,q.item,q.knowledge,q.checkpoint,q.revision,q.path,q.candidate_sha256,
       json_extract(b.body,'$.verdict') AS verdict,json_extract(b.body,'$.origin.kind') AS origin,q.evidence_status
       FROM candidate_state q JOIN blobs b ON b.digest=q.report ORDER BY q.id DESC LIMIT ?""",(tid,limit))


def topic_report(path,name,limit=50):
    limit=bound(limit)
    with snapshot(path) as (db,tables):
        tid=topic_id(db,name)
        report={'scope':SCOPE,'topic':dict(db.execute('SELECT id,name FROM topics WHERE id=?',(tid,)).fetchone()),'limit_per_section':limit}
        report['related']=rows(db,'SELECT t.id,t.name FROM topic_edges e JOIN topics t ON t.id=e.child WHERE e.parent=? ORDER BY t.id LIMIT ?',(tid,limit))
        report['sources']=rows(db,MEMBERS+f''' SELECT r.id AS revision,r.root,r.path,r.digest AS sha256,{FRESH} AS evidence_status
           FROM members m JOIN revisions r ON r.id=m.revision AND r.digest IS NOT NULL LEFT JOIN current c ON c.root=r.root AND c.path=r.path
           WHERE m.topic=? ORDER BY r.id DESC LIMIT ?''',(tid,limit))
        report['knowledge']=rows(db,'''SELECT k.id,k.kind,k.title,k.digest AS sha256,
          (SELECT count(*) FROM topic_knowledge WHERE knowledge=k.id) AS topic_links,
          (SELECT count(*) FROM knowledge_evidence WHERE knowledge=k.id) AS evidence_links
          FROM topic_knowledge tk JOIN knowledge k ON k.id=tk.knowledge WHERE tk.topic=? ORDER BY k.id DESC LIMIT ?''',(tid,limit))
        report['evidence']=rows(db,f'''SELECT e.knowledge,e.revision,r.path,{FRESH} AS indexed_status
          FROM topic_knowledge tk JOIN knowledge_evidence e ON e.knowledge=tk.knowledge
          LEFT JOIN revisions r ON r.id=e.revision LEFT JOIN current c ON c.root=r.root AND c.path=r.path
          WHERE tk.topic=? ORDER BY e.knowledge DESC,e.revision LIMIT ?''',(tid,limit))
        report['checkpoints']=rows(db,'''SELECT c.id,c.parent,c.created,json_extract(b.body,'$.summary') AS summary,
          json_array_length(b.body,'$.files') AS source_count,json_array_length(b.body,'$.knowledge') AS knowledge_count
          FROM topic_checkpoints c JOIN blobs b ON b.digest=c.digest WHERE c.topic=? ORDER BY c.id DESC LIMIT ?''',(tid,limit))
        report['runtime_measurements']=rows(db,'''SELECT k.id AS knowledge,json_extract(b.body,'$.fingerprint.model_sha256') AS model_sha256,
           json_extract(b.body,'$.selected.backend') AS backend,json_extract(b.body,'$.selected.threads') AS threads,
           json_extract(b.body,'$.selected.median_seconds') AS median_seconds,
           json_extract(b.body,'$.selected.matches_reference') AS matched_reference
           FROM topic_knowledge tk JOIN knowledge k ON k.id=tk.knowledge JOIN blobs b ON b.digest=k.digest
           WHERE tk.topic=? AND k.kind='test' AND k.title='Native inference runtime measurement' AND json_valid(b.body)
           ORDER BY k.id DESC LIMIT ?''',(tid,limit))
        report['workflows']=rows(db,'''SELECT w.id,w.root,w.goal,(SELECT max(id) FROM workflow_events WHERE workflow=w.id) AS last_observation
           FROM workflows w WHERE w.topic=? ORDER BY w.id DESC LIMIT ?''',(tid,limit)) if {'workflows','workflow_events'}<=tables else []
        report['work_items']=rows(db,f'''SELECT i.id,i.workflow,i.observation,i.revision,r.path,i.kind,i.line,i.title,{FRESH} AS indexed_status,
           (SELECT decision FROM work_reviews WHERE item=i.id ORDER BY id DESC LIMIT 1) AS latest_review
           FROM work_items i JOIN workflows w ON w.id=i.workflow JOIN revisions r ON r.id=i.revision
           LEFT JOIN current c ON c.root=r.root AND c.path=r.path WHERE w.topic=? ORDER BY i.id DESC LIMIT ?''',(tid,limit)) if {'work_items','work_reviews','workflows'}<=tables else []
        report['candidates']=candidate_rows(db,tid,limit) if {'work_candidates','work_items','workflows'}<=tables else []
        report['behavior_runs']=rows(db,CANDIDATE_SCOPE+''' SELECT br.id,br.candidate,br.knowledge,br.checkpoint,br.suite AS suite_sha256,br.engine,
           json_extract(b.body,'$.verdict') AS verdict,json_extract(b.body,'$.before.passed') AS baseline_passed,
           json_extract(b.body,'$.after.passed') AS candidate_passed,json_extract(b.body,'$.after.total') AS total,
           json_array_length(b.body,'$.regressions') AS regressions,q.evidence_status
           FROM behavior_runs br JOIN candidate_state q ON q.id=br.candidate JOIN blobs b ON b.digest=br.report
           ORDER BY br.id DESC LIMIT ?''',(tid,limit)) if {'behavior_runs','work_candidates','work_items','workflows'}<=tables else []
        report['self_audits']=rows(db,'''SELECT a.id,a.root,a.engine,a.knowledge,a.checkpoint,
           json_array_length(b.body,'$.review_candidates') AS review_candidates,
           (SELECT count(*) FROM self_audits_v12 newer WHERE newer.root=a.root AND newer.engine=a.engine AND newer.id>a.id)=0 AS latest_for_root_engine
           FROM self_audits_v12 a JOIN topic_knowledge tk ON tk.knowledge=a.knowledge JOIN blobs b ON b.digest=a.snapshot
           WHERE tk.topic=? ORDER BY a.id DESC LIMIT ?''',(tid,limit)) if 'self_audits_v12' in tables else []
        report['self_reviews']=rows(db,'''SELECT sr.id,sr.audit,sr.revision,sr.line,sr.decision,sr.knowledge,sr.checkpoint,r.path
           FROM self_reviews_v12 sr JOIN topic_knowledge tk ON tk.knowledge=sr.knowledge JOIN revisions r ON r.id=sr.revision
           WHERE tk.topic=? ORDER BY sr.id DESC LIMIT ?''',(tid,limit)) if 'self_reviews_v12' in tables else []
        report['notes']=['Sections show at most the requested limit, newest IDs first unless otherwise stated; missing sections may mean older schema or no records.', 'Runtime measurements are archived; current hardware/model applicability is not checked here.', 'Self-audit source revisions may be intentionally pinned without an index head. Their latest audit flag does not establish live disk freshness.']
        return report


def where_used(path,digest,limit=50):
    limit=bound(limit)
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest): raise ValueError('Expected lowercase SHA-256')
    with snapshot(path) as (db,tables):
        if not scalar(db,'SELECT count(*) FROM blobs WHERE digest=?',(digest,)): raise ValueError('Unknown canonical body')
        sources=rows(db,MEMBERS+''' SELECT m.topic,t.name,r.id AS revision,r.root,r.path FROM members m JOIN revisions r ON r.id=m.revision JOIN topics t ON t.id=m.topic WHERE r.digest=? ORDER BY m.topic,r.id LIMIT ?''',(digest,limit))
        notes=rows(db,'''SELECT tk.topic,t.name,k.id AS knowledge,k.title FROM topic_knowledge tk JOIN topics t ON t.id=tk.topic JOIN knowledge k ON k.id=tk.knowledge WHERE k.digest=? ORDER BY tk.topic,k.id LIMIT ?''',(digest,limit))
        # Source revisions not linked into topics are still in the canonical archive.
        revisions=rows(db,'SELECT id AS revision,root,path FROM revisions WHERE digest=? ORDER BY id LIMIT ?',(digest,limit))
        dependent=rows(db,f'''SELECT t.id AS topic,t.name,k.id AS knowledge,k.title,e.revision,r.path,{FRESH} AS indexed_status
          FROM revisions r JOIN knowledge_evidence e ON e.revision=r.id JOIN knowledge k ON k.id=e.knowledge
          JOIN topic_knowledge tk ON tk.knowledge=k.id JOIN topics t ON t.id=tk.topic
          LEFT JOIN current c ON c.root=r.root AND c.path=r.path WHERE r.digest=?
          ORDER BY t.id,k.id,e.revision LIMIT ?''',(digest,limit))
        # Reverse links from immutable checkpoint manifests, rather than using
        # the mutable current index to infer their historical relationships.
        checkpoints=rows(db,'''WITH matching AS (SELECT id FROM revisions WHERE digest=?)
          SELECT cp.id AS checkpoint,t.name,cp.parent,cp.created
          FROM topic_checkpoints cp JOIN topics t ON t.id=cp.topic JOIN blobs b ON b.digest=cp.digest
          WHERE EXISTS (SELECT 1 FROM json_each(b.body,'$.files') j JOIN matching m ON j.value=m.id)
             OR EXISTS (SELECT 1 FROM json_each(b.body,'$.knowledge_evidence') e JOIN json_each(e.value) j JOIN matching m ON j.value=m.id)
          ORDER BY cp.id DESC LIMIT ?''',(digest,limit))
        return {'scope':SCOPE,'sha256':digest,'canonical_bodies':1,'limit_per_section':limit,'source_topic_links':sources,'knowledge_topic_links':notes,'archived_revisions':revisions,'dependent_knowledge':dependent,'source_checkpoint_links':checkpoints}


def checkpoint_delta(path,first,second):
    with snapshot(path) as (db,_):
        def read(cid):
            row=db.execute('SELECT c.topic,b.body FROM topic_checkpoints c JOIN blobs b ON b.digest=c.digest WHERE c.id=?',(cid,)).fetchone()
            if row is None: raise ValueError('Unknown checkpoint')
            return row[0],json.loads(row[1])
        ta,a=read(first);tb,b=read(second)
        if ta!=tb: raise ValueError('Compare checkpoints from the same topic')
        def diff(x,y):return {'added':sorted(y-x),'removed':sorted(x-y),'retained_count':len(x&y)}
        result={k:diff(set(a[k]),set(b[k])) for k in ('files','knowledge','related')}
        def evidence(p):return {(int(k),r) for k,ids in p['knowledge_evidence'].items() for r in ids}
        result['knowledge_evidence']=diff(evidence(a),evidence(b))
        return {'scope':SCOPE,'topic_id':ta,'first':first,'second':second,'delta':result,'summary_before':a['summary'],'summary_after':b['summary']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('atlas');a.add_argument('--limit',type=int,default=50);a.add_argument('--after',type=int,default=0)
    a=s.add_parser('atlas-topic');a.add_argument('name');a.add_argument('--limit',type=int,default=50)
    a=s.add_parser('atlas-where');a.add_argument('sha256');a.add_argument('--limit',type=int,default=50)
    a=s.add_parser('atlas-delta');a.add_argument('first',type=int);a.add_argument('second',type=int)
    a=p.parse_args()
    try:
        if a.cmd=='atlas': r=overview(a.db,a.limit,a.after)
        elif a.cmd=='atlas-topic': r=topic_report(a.db,a.name,a.limit)
        elif a.cmd=='atlas-where': r=where_used(a.db,a.sha256,a.limit)
        else: r=checkpoint_delta(a.db,a.first,a.second)
    except (OSError,ValueError,sqlite3.Error) as e: p.exit(2,f'Atlas: {e}\n')
    print(json.dumps(r,indent=2,ensure_ascii=False))

if __name__=='__main__': main()
