"""Reproducible local collaboration demonstration, no external service."""
import copy,json,tempfile
from pathlib import Path
import self_dossier as sd,self_plan as sp,self_feedback as f,topics

def main():
    root=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as t:
        db=Path(t)/'waypoints.sqlite';a=sd.full_audit(db,root);p=sp.plan(db,a['id'],'hardware.py');ticket=f.ticket(db,p['knowledge'],'memory_budget');anchor=ticket['handoff']['target']
        note={k:anchor[k] for k in ('file','symbol','excerpt_sha256','first_line','last_line')};note.update(category='question',text='Which boundary inputs are explicitly covered by the existing test?')
        reply=dict(kind='maintenance-review-notes-v1',ticket=ticket['fingerprint'],notes=[note]);before=(root/'hardware.py').read_bytes();result=f.archive(db,ticket,reply);again=f.archive(db,ticket,reply)
        outcomes=[]
        for field,value in [('file','other.py'),('symbol','other'),('excerpt_sha256','0'*64),('first_line',0),('last_line',999999),('category','approved'),('text',''),('text','x'*2049),('first_line',True),('text','\x00')]:
            bad=copy.deepcopy(reply);bad['notes'][0][field]=value
            try:f.check(db,ticket,bad);rejected=False
            except ValueError:rejected=True
            outcomes.append(dict(field=field,rejected=rejected))
        for variant in ('wrong_ticket','extra_field','duplicate_note','altered_ticket_rehashed'):
            bad=copy.deepcopy(reply);tick=copy.deepcopy(ticket)
            if variant=='wrong_ticket':bad['ticket']='0'*64
            elif variant=='extra_field':bad['apply']=True
            elif variant=='duplicate_note':bad['notes']*=2
            else:
                tick['handoff']['target']['source']+='\n# altered';tick['fingerprint']=f.fingerprint({k:v for k,v in tick.items() if k!='fingerprint'});bad['ticket']=tick['fingerprint']
            try:f.check(db,tick,bad);rejected=False
            except ValueError:rejected=True
            outcomes.append(dict(field=variant,rejected=rejected))
        with topics.dbopen(db) as conn:
            integrity=conn.execute('PRAGMA integrity_check').fetchone()[0];links=conn.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(result['knowledge'],)).fetchall()
        summary=dict(scope='One real maintenance plan; simulated reviewer question and 14 invalid input variations. Not an external AI conversation, runtime test or correctness claim.',valid_notes=len(result['notes']),invalid_rejected=sum(x['rejected'] for x in outcomes),invalid_total=len(outcomes),cases=outcomes,archive_reused=not again['created'] and again['knowledge']==result['knowledge'],revision_links=len(links),source_unchanged=before==(root/'hardware.py').read_bytes(),integrity=integrity,claims_verified=False,live_edits=0)
        for name,value in [('feedback-ticket-v27.json',ticket),('feedback-reply-v27.json',reply),('feedback-review-v27.json',result),('self-development-v27.json',summary)]:Path(name).write_text(json.dumps(value,indent=2)+'\n')
        print(summary)
if __name__=='__main__':main()
