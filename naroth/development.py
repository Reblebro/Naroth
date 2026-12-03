"""Revision-bound development workbench. Static checks only; no execution or live edits."""
import argparse, ast, difflib, hashlib, json, re
from pathlib import Path
import settings, topics

MAX_BYTES=256*1024
CHECK_VERSION='static-v2'

def schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS work_items(
        id INTEGER PRIMARY KEY, workflow INTEGER NOT NULL REFERENCES workflows(id),
        observation INTEGER NOT NULL REFERENCES workflow_events(id),
        revision INTEGER NOT NULL REFERENCES revisions(id), kind TEXT NOT NULL,
        line INTEGER NOT NULL, title TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(workflow,revision,kind,line));
    CREATE TABLE IF NOT EXISTS work_candidates(
        id INTEGER PRIMARY KEY, item INTEGER NOT NULL REFERENCES work_items(id),
        digest TEXT NOT NULL REFERENCES blobs(digest), report TEXT NOT NULL REFERENCES blobs(digest),
        knowledge INTEGER NOT NULL REFERENCES knowledge(id), checkpoint INTEGER REFERENCES topic_checkpoints(id),
        validator TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(item,digest,validator));
    CREATE TABLE IF NOT EXISTS work_reviews(
        id INTEGER PRIMARY KEY, item INTEGER NOT NULL REFERENCES work_items(id),
        candidate INTEGER REFERENCES work_candidates(id), decision TEXT NOT NULL,
        digest TEXT NOT NULL REFERENCES blobs(digest), knowledge INTEGER NOT NULL REFERENCES knowledge(id),
        checkpoint INTEGER REFERENCES topic_checkpoints(id), created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX IF NOT EXISTS reviews_by_item ON work_reviews(item,id);
    CREATE INDEX IF NOT EXISTS work_by_workflow ON work_items(workflow,id);
    CREATE INDEX IF NOT EXISTS candidates_by_item ON work_candidates(item,id);
    ''')

def plan_in_transaction(db,wid,event):
    """Derive work items only from the recorded manifest and observation report."""
    row=db.execute('''SELECT e.workflow,m.body,b.body FROM workflow_events e
        JOIN blobs m ON e.manifest=m.digest JOIN knowledge k ON e.knowledge=k.id
        JOIN blobs b ON k.digest=b.digest WHERE e.id=?''',(event,)).fetchone()
    if not row or row[0]!=wid:raise ValueError('Observation is not part of this workflow')
    manifest=json.loads(row[1])['files'];report=json.loads(row[2]);items=[]
    for f in report.get('findings',[]):
        items.append((f['path'],f['revision'],f['kind'],int(f.get('line') or 0),f['message']))
    for f in report.get('goal_source_links',[]):
        items.append((f['path'],f['revision'],'goal_review',int(f.get('start_line') or 0),'Review relevance to project goal; no defect established.'))
    ids=[];created=0
    for name,rid,kind,line,title in items:
        if manifest.get(name)!=rid:raise ValueError('Work evidence is outside observation snapshot')
        cur=db.execute('INSERT OR IGNORE INTO work_items(workflow,observation,revision,kind,line,title) VALUES(?,?,?,?,?,?)',(wid,event,rid,kind,line,title));created+=cur.rowcount
        ids.append(db.execute('SELECT id FROM work_items WHERE workflow=? AND revision=? AND kind=? AND line=?',(wid,rid,kind,line)).fetchone()[0])
    return dict(created=created,items=sorted(set(ids)))

def plan(path,wid):
    import workflow
    with workflow.lock(path),workflow.open_db(path,True) as db:
        workflow.get(db,wid);last=workflow.latest(db,wid)
        if not last:raise ValueError('No recorded observation; run workflow-step first')
        return plan_in_transaction(db,wid,last['id'])

def item_info(db,iid):
    r=db.execute('''SELECT i.id,i.workflow,i.observation,i.revision,i.kind,i.line,i.title,i.created,
        r.path,r.root,r.digest,w.topic,w.goal,c.revision,cr.digest
        FROM work_items i JOIN revisions r ON r.id=i.revision JOIN workflows w ON w.id=i.workflow
        LEFT JOIN current c ON c.root=r.root AND c.path=r.path
        LEFT JOIN revisions cr ON cr.id=c.revision WHERE i.id=?''',(iid,)).fetchone()
    if not r:raise ValueError('Unknown work item')
    result=dict(zip(('id','workflow','observation','revision','kind','line','title','created','path','root','sha256','topic_id','goal','indexed_revision','indexed_sha256'),r))
    # Compare exact source identity. A restored byte-identical version is still a distinct observation.
    result['evidence_status']='current_index' if r[13]==r[3] else ('unavailable_or_removed' if r[13] is None else 'stale_index')
    result['candidates']=[dict(id=a,digest=b,verdict=json.loads(c)['verdict'],knowledge=d,checkpoint=e,created=f) for a,b,c,d,e,f in db.execute('''SELECT c.id,c.digest,b.body,c.knowledge,c.checkpoint,c.created FROM work_candidates c JOIN blobs b ON c.report=b.digest WHERE c.item=? ORDER BY c.id DESC''',(iid,))]
    result['reviews']=[dict(id=a,candidate=b,decision=c,knowledge=d,checkpoint=e,created=f) for a,b,c,d,e,f in db.execute('SELECT id,candidate,decision,knowledge,checkpoint,created FROM work_reviews WHERE item=? ORDER BY id DESC',(iid,))]
    latest=result['reviews'][0] if result['reviews'] else None
    # A ready-for-test review can lose relevance when its linked reference changes.
    if latest and latest['decision']=='ready_for_external_test' and latest['candidate'] is not None:
        current={r[0] for r in topics.member_revisions(db,result['topic_id']) if r[4]=='current'}
        refs={r[0] for r in db.execute('SELECT ke.revision FROM knowledge_evidence ke JOIN work_candidates wc ON wc.knowledge=ke.knowledge WHERE wc.id=?',(latest['candidate'],))}
        result['review_evidence_current']=refs<=current
    else:result['review_evidence_current']=None
    result['status']='historical' if result['evidence_status']!='current_index' else (latest['decision'] if latest else 'needs_review')
    if result['status']=='ready_for_external_test' and result['review_evidence_current'] is False:result['status']='needs_review'
    return result

def list_items(path,wid,current_only=False):
    import workflow
    with workflow.open_db(path) as db:
        workflow.get(db,wid)
        items=[item_info(db,r[0]) for r in db.execute('SELECT id FROM work_items WHERE workflow=? ORDER BY id',(wid,))]
        if current_only:items=[i for i in items if i['evidence_status']=='current_index']
        return sorted(items,key=lambda i:(i['status']=='historical',i['status'] in ('reviewed','dismissed'),i['kind']=='goal_review',i['id']))

def show(path,iid):
    import workflow
    with workflow.open_db(path) as db:return item_info(db,iid)

def static_check(name,body):
    """Never run source. Python compile creates a code object but does not execute it."""
    if len(body.encode('utf-8'))>MAX_BYTES or '\x00' in body:raise ValueError('Candidate must be UTF-8 text <= 256 KiB without NUL')
    checks=[]
    def check(label,fn):
        try:fn();checks.append(dict(check=label,status='pass'))
        except (SyntaxError,ValueError,RecursionError) as e:checks.append(dict(check=label,status='fail',line=getattr(e,'lineno',None),message=str(getattr(e,'msg',e))))
    def conflicts():
        if re.search(r'(?m)^<<<<<<< ',body) and re.search(r'(?m)^=======$',body) and re.search(r'(?m)^>>>>>>> ',body):raise ValueError('Possible unresolved merge markers')
    check('merge_markers',conflicts)
    if Path(name).suffix.lower()=='.py':check('python_compile',lambda:compile(body,name,'exec',dont_inherit=True))
    elif Path(name).suffix.lower()=='.json':check('json_parse',lambda:json.loads(body))
    else:checks.append(dict(check='language_syntax',status='not_supported'))
    return checks

def check_candidate(path,iid,body,origin=None,expected_revision=None):
    import workflow
    with workflow.lock(path),workflow.open_db(path,True) as db:
        item=item_info(db,iid)
        if item['evidence_status']!='current_index':raise ValueError('Evidence is stale; observe again and choose a current item')
        if expected_revision is not None and item['revision']!=expected_revision:raise ValueError('Candidate base changed')
        provenance=origin or {'kind':'user_supplied'}
        evidence={item['revision']}
        if provenance.get('kind') in ('native_suggestion','symbolic_reference'):
            ref=provenance['reference']['revision']
            current={r[0] for r in topics.member_revisions(db,item['topic_id']) if r[4]=='current'}
            if ref not in current:raise ValueError('Neural reference is no longer current in this topic')
            evidence.add(ref)
        validator=CHECK_VERSION+':'+hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest()
        # Validate against the last indexed revision, not an assumption about live disk contents.
        old=db.execute('SELECT body FROM blobs WHERE digest=?',(item['sha256'],)).fetchone()[0]
        checks=static_check(item['path'],body);before=static_check(item['path'],old)
        if provenance.get('kind') in ('native_suggestion','symbolic_reference') and 'prompt' in provenance and 'completion' in provenance:
            checks.append(reference_check(provenance['prompt'],provenance['reference']['reference'],provenance['completion']))
        digest=topics.put_blob(db,body)
        existing=db.execute('SELECT id FROM work_candidates WHERE item=? AND digest=? AND validator=?',(iid,digest,validator)).fetchone()
        if existing:return candidate_in_db(db,existing[0])
        failed=any(c['status']=='fail' for c in checks);unsupported=any(c['status']=='not_supported' for c in checks)
        verdict='unchanged' if old==body else ('static_failed' if failed else ('partial_static_only' if unsupported else 'static_pass'))
        report=dict(item=iid,base_revision=item['revision'],base_sha256=item['sha256'],candidate_sha256=digest,path=item['path'],before=before,after=checks,verdict=verdict,validator=CHECK_VERSION,origin=provenance,scope='Static comparison of archived text only. No source execution, behavioral tests, live changes, or proof of repair.')
        report_body=json.dumps(report,sort_keys=True,ensure_ascii=False,indent=2);rd=topics.put_blob(db,report_body);title=f'Candidate evaluation for work item {iid}'
        db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('test',title,rd));kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('test',title,rd)).fetchone()[0]
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(item['topic_id'],kid));db.executemany('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',[(kid,r) for r in sorted(evidence)])
        cid=db.execute('INSERT INTO work_candidates(item,digest,report,knowledge,validator) VALUES(?,?,?,?,?)',(iid,digest,rd,kid,validator)).lastrowid
        cp=topics.checkpoint_in_transaction(db,item['topic_id'],f'Work item {iid}: candidate {cid} — {verdict}','Review archived candidate and verify behavior separately; live project unchanged.')
        db.execute('UPDATE work_candidates SET checkpoint=? WHERE id=?',(cp,cid))
        return candidate_in_db(db,cid)

def candidate_in_db(db,cid):
    row=db.execute('''SELECT c.id,c.item,c.knowledge,c.checkpoint,b.body FROM work_candidates c JOIN blobs b ON c.report=b.digest WHERE c.id=?''',(cid,)).fetchone()
    if not row:raise ValueError('Unknown candidate')
    result=json.loads(row[4]);result.update(id=row[0],knowledge=row[2],checkpoint=row[3]);return result

def candidate(path,cid,diff=False,body=False):
    import workflow
    with workflow.open_db(path) as db:
        r=candidate_in_db(db,cid)
        if body:r['candidate_body']=db.execute('SELECT body FROM blobs WHERE digest=?',(r['candidate_sha256'],)).fetchone()[0]
        if diff:
            old=db.execute('SELECT body FROM blobs WHERE digest=?',(r['base_sha256'],)).fetchone()[0];new=db.execute('SELECT body FROM blobs WHERE digest=?',(r['candidate_sha256'],)).fetchone()[0]
            # Keep line endings, including an absent trailing newline, unambiguous in JSON.
            r['diff']=''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='archived/'+r['path'],tofile='candidate/'+r['path']))
        return r

DECISIONS={'reviewed','needs_changes','ready_for_external_test','dismissed','needs_review'}

def review(path,iid,decision,note,candidate_id=None):
    """User-supplied disposition; never asserts a behavioral test or applies a patch."""
    import workflow
    note=note.strip()
    if decision not in DECISIONS or not note or len(note.encode('utf-8'))>16000:raise ValueError('Valid review decision and nonempty note (<=16 KB) required')
    with workflow.lock(path),workflow.open_db(path,True) as db:
        item=item_info(db,iid)
        if item['evidence_status']!='current_index':raise ValueError('Choose a current work item for review')
        evidence={item['revision']}
        if candidate_id is not None:
            c=candidate_in_db(db,candidate_id)
            if c['item']!=iid:raise ValueError('Candidate belongs to a different work item')
            if decision=='ready_for_external_test' and c['verdict'] not in ('static_pass','partial_static_only'):raise ValueError('Candidate has not passed available static checks')
            evidence.update(r[0] for r in db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(c['knowledge'],)))
            current={r[0] for r in topics.member_revisions(db,item['topic_id']) if r[4]=='current'}
            if decision=='ready_for_external_test' and not evidence<=current:raise ValueError('Candidate reference evidence is stale')
        elif decision=='ready_for_external_test':raise ValueError('Select a specific candidate for external testing')
        payload=dict(item=iid,base_revision=item['revision'],candidate=candidate_id,decision=decision,note=note,scope='User-supplied review disposition, not a test result or permission to execute/apply code.')
        digest=topics.put_blob(db,json.dumps(payload,sort_keys=True,ensure_ascii=False,indent=2))
        prior=db.execute('SELECT id,digest,knowledge,checkpoint FROM work_reviews WHERE item=? ORDER BY id DESC LIMIT 1',(iid,)).fetchone()
        if prior and prior[1]==digest:return dict(id=prior[0],knowledge=prior[2],checkpoint=prior[3],**payload)
        title=f'User review of work item {iid}'
        db.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('note',title,digest));kid=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('note',title,digest)).fetchone()[0]
        db.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(item['topic_id'],kid));db.executemany('INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)',[(kid,r) for r in sorted(evidence)])
        rid=db.execute('INSERT INTO work_reviews(item,candidate,decision,digest,knowledge) VALUES(?,?,?,?,?)',(iid,candidate_id,decision,digest,kid)).lastrowid
        cp=topics.checkpoint_in_transaction(db,item['topic_id'],f'Work item {iid}: user review {rid} — {decision}','Consult user review and relevant evidence; no live source changes or test execution authorized by this record.')
        db.execute('UPDATE work_reviews SET checkpoint=? WHERE id=?',(cp,rid));return dict(id=rid,knowledge=kid,checkpoint=cp,**payload)

def renamed_reference(prompt,reference):
    """Shared bounded static reference adaptation; never runs project code."""
    from reference_transfer import transfer
    return transfer(prompt,reference)[0]

def reference_check(prompt,reference,completion):
    expected=renamed_reference(prompt,reference)
    if expected is None:return dict(check='reference_ast_match',status='not_supported',message='Reference outside the supported static adaptation subset')
    try:match=ast.dump(ast.parse(completion,mode='eval'))==ast.dump(ast.parse(expected,mode='eval'))
    except (SyntaxError,ValueError,RecursionError,TypeError):match=False
    return dict(check='reference_ast_match',status='pass' if match else 'fail',expected_expression=expected,message='Structural comparison against the explicitly selected reference after parameter renaming; not a runtime or independent semantic test.')

def suggest(path,iid,model_path,reference_path=None,tokens=48):
    """Only a single simple Python return-expression placeholder; explicit invocation."""
    import workflow, grounded, topic_ground
    from runtime_profile import load_for_inference
    with workflow.open_db(path) as db:
        item=item_info(db,iid)
        if item['evidence_status']!='current_index' or Path(item['path']).suffix!='.py':raise ValueError('Choose a current indexed Python work item')
        base=db.execute('SELECT body FROM blobs WHERE digest=?',(item['sha256'],)).fetchone()[0]
        topic=db.execute('SELECT name FROM topics WHERE id=?',(item['topic_id'],)).fetchone()[0]
    # Do not overwrite existing statements, or attempt multi-function/multi-line generation.
    stripped=base.rstrip()
    if not stripped.endswith('return'):raise ValueError('Only a file containing a single unfinished return function is supported')
    prompt=stripped+' ';grounded.signature(prompt)
    # Preserve attribution to an exact model checkpoint. Inference does not run project code.
    model_path=Path(model_path)
    def model_digest():
        with model_path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    digest=model_digest();model,_=load_for_inference(model_path)
    result=topic_ground.complete_topic(model,path,topic,prompt,reference_path,tokens)
    if digest!=model_digest():raise ValueError('Model file changed during inference; retry')
    if result.get('status')!='experimental_suggestion':return dict(status='no_candidate',reason=result.get('reason','No native suggestion'),inference=result)
    origin=dict(kind='native_suggestion',model_sha256=digest,reference=result['evidence'],prompt=prompt,completion=result['completion'],requested_bytes=tokens)
    evaluated=check_candidate(path,iid,prompt+result['completion']+'\n',origin,item['revision'])
    response=dict(status='candidate_archived',candidate=evaluated,inference=result)
    expected=renamed_reference(prompt,result['evidence']['reference'])
    if expected is not None and any(c['check']=='reference_ast_match' and c['status']=='fail' for c in evaluated['after']):
        # A separate explicitly attributed candidate, never described as generated by the neural model.
        symbolic=dict(kind='symbolic_reference',reference=result['evidence'],prompt=prompt,completion=expected,method='bounded AST reference substitution')
        response['symbolic_candidate']=check_candidate(path,iid,prompt+expected+'\n',symbolic,item['revision'])
    return response

def resolve(path,iid,reference_path=None,tokens=48):
    """Explicitly reuse a selected reference and archive a static-only candidate."""
    import workflow,reference_transfer
    with workflow.open_db(path) as db:
        item=item_info(db,iid)
        if item['evidence_status']!='current_index' or Path(item['path']).suffix!='.py':raise ValueError('Choose a current indexed Python work item')
        base=db.execute('SELECT body FROM blobs WHERE digest=?',(item['sha256'],)).fetchone()[0]
        topic=db.execute('SELECT name FROM topics WHERE id=?',(item['topic_id'],)).fetchone()[0]
    prompt=base.rstrip()+' '
    reference_transfer.target_function(prompt)
    result=reference_transfer.resolve_topic(path,topic,prompt,reference_path,tokens)
    if result['status']!='reference_adapted':return dict(status='no_candidate',resolution=result)
    origin=dict(kind='symbolic_reference',reference=result['evidence'],prompt=prompt,completion=result['completion'],method=reference_transfer.VERSION,requested_bytes=tokens)
    candidate=check_candidate(path,iid,prompt+result['completion']+'\n',origin,item['revision'])
    return dict(status='candidate_archived',candidate=candidate,resolution=result)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');s=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('work-plan','work-list','work-show','work-check','work-candidate','work-suggest','work-resolve','work-review'):
        a=s.add_parser(cmd);a.add_argument('id',type=int)
        if cmd=='work-list':a.add_argument('--current',action='store_true')
        if cmd=='work-review':a.add_argument('decision',choices=sorted(DECISIONS));a.add_argument('note');a.add_argument('--candidate',type=int)
        if cmd=='work-check':a.add_argument('candidate_file',type=Path)
        if cmd=='work-candidate':a.add_argument('--diff',action='store_true');a.add_argument('--body',action='store_true')
        if cmd=='work-suggest':a.add_argument('--model',type=Path,default=settings.HOME/'development-v49'/'best.pt');a.add_argument('--reference-path');a.add_argument('--tokens',type=int,default=48)
        if cmd=='work-resolve':a.add_argument('--reference-path');a.add_argument('--tokens',type=int,default=48)
    a=p.parse_args()
    if a.cmd=='work-plan':r=plan(a.db,a.id)
    elif a.cmd=='work-list':r=list_items(a.db,a.id,a.current)
    elif a.cmd=='work-show':r=show(a.db,a.id)
    elif a.cmd=='work-check':
        if not a.candidate_file.is_file():p.error('Candidate must be a regular file')
        with a.candidate_file.open('rb') as f:raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:p.error('Candidate exceeds size limit')
        r=check_candidate(a.db,a.id,raw.decode('utf-8'))
    elif a.cmd=='work-review':r=review(a.db,a.id,a.decision,a.note,a.candidate)
    elif a.cmd=='work-suggest':r=suggest(a.db,a.id,a.model,a.reference_path,a.tokens)
    elif a.cmd=='work-resolve':r=resolve(a.db,a.id,a.reference_path,a.tokens)
    else:r=candidate(a.db,a.id,a.diff,a.body)
    print(json.dumps(r,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
