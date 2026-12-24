"""Read-only local wiki. Source content is escaped and served from canonical storage."""
import html, secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, urlencode
import topics, waypoints, workflow, development, behavior, atlas

def esc(s):return html.escape(str(s),quote=True)

def render(db,route,params,base):
    with waypoints.readonly():
        return _render(db,route,params,base)

def _render(db,route,params,base):
    def url(route,**kw):return base+'/'+route+('?' + urlencode(kw) if kw else '')
    def link(label,route,**kw):return f'<a href="{esc(url(route,**kw))}">{esc(label)}</a>'
    def field(k):return params.get(k,[''])[0]
    def items(values):return '<ul>'+''.join('<li>'+v+'</li>' for v in values)+'</ul>' if values else '<p class="muted">No entries.</p>'
    def pre(s):return '<pre>'+esc(s)+'</pre>'
    def filelink(r):return link(r['path'],'revision',id=r['revision'])+' <small>'+esc(r['status'])+' · '+esc(r['root'])+'</small>'
    title='Seth · Waypoints';body=''
    if route in ('','home'):
        body='<h1>Knowledge topics</h1><p>'+link('Evidence Atlas','atlas')+'</p>'+items([link(r['name'],'topic',name=r['name']) for r in topics.list_topics(db)])
        body+='<h2>Project workflows</h2>'+items([link(w['topic']+': '+w['goal'],'workflow',id=w['id']) for w in workflow.list_workflows(db)])
        st=topics.stats(db);body+='<h2>Canonical store</h2>'+items([esc(f'{k.replace("_"," ")}: {v:,}') for k,v in st.items()])
    elif route=='topic':
        name=field('name');t=topics.show(db,name);title=t['name'];body='<h1>'+esc(title)+'</h1>'
        body+=f'<form action="{esc(url("search"))}" method="get"><input type="hidden" name="name" value="{esc(name)}"><input name="q" placeholder="Search this topic" required><button>Search</button></form>'
        body+='<p>'+link('Evidence Atlas for this topic','atlas-topic',name=name)+'</p>'
        body+='<h2>Project workflows</h2>'+items([link(w['goal'],'workflow',id=w['id']) for w in workflow.list_workflows(db) if w['topic_id']==t['id']])
        body+='<h2>Related topics</h2>'+items([link(n,'topic',name=n) for n in t['related']])
        body+='<h2>Knowledge</h2>'+items([link(k['title'],'knowledge',id=k['id'])+' <small>'+esc(k['kind'])+'</small>' for k in t['knowledge']])
        body+='<h2>Checkpoints</h2>'+items([link('Checkpoint '+str(c['id']),'checkpoint',id=c['id'])+' <small>'+esc(c['created'])+'</small>' for c in t['checkpoints']])
        body+='<h2>Source links</h2>'+items([filelink(r) for r in t['files']])
    elif route=='atlas':
        after=int(field('after') or 0);a=atlas.overview(db,50,after);title='Evidence Atlas';body='<h1>'+esc(title)+'</h1><p>'+esc(a['scope'])+'</p>'
        body+='<h2>Shared canonical source bodies</h2><p>'+esc(a['shared_source_bodies'])+'</p><h2>Topics</h2>'+items([link(t['name'],'atlas-topic',name=t['name'])+' · '+esc(f"{t['source_links']} source links, {t['knowledge_links']} knowledge links, {t['checkpoints']} checkpoints") for t in a['topics']])
        if a['next_after'] is not None:body+='<p>'+link('Next topics','atlas',after=a['next_after'])+'</p>'
        body+='<h2>Archive totals</h2>'+items([esc(k.replace('_',' ')+': '+str(v)) for k,v in a['totals'].items()])
    elif route=='atlas-topic':
        a=atlas.topic_report(db,field('name'));title=a['topic']['name']+' · Evidence Atlas';body='<h1>'+esc(title)+'</h1><p>'+link('Topic','topic',name=a['topic']['name'])+'</p><p>'+esc(a['scope'])+'</p>'
        body+='<h2>Source revisions</h2>'+items([link(r['path'],'revision',id=r['revision'])+' · '+esc(r['evidence_status'])+' · '+link('Where used','atlas-where',sha256=r['sha256']) for r in a['sources']])
        body+='<h2>Knowledge and provenance</h2>'+items([link(r['title'],'knowledge',id=r['id'])+' · '+esc(f"{r['topic_links']} topic links; {r['evidence_links']} evidence links")+' · '+link('Where used','atlas-where',sha256=r['sha256']) for r in a['knowledge']])
        body+='<h2>Evidence currency</h2>'+items([link('Knowledge '+str(r['knowledge']),'knowledge',id=r['knowledge'])+' · '+link(r['path'] or 'Missing revision','revision',id=r['revision'])+' · '+esc(r['indexed_status']) for r in a['evidence']])
        body+='<h2>Project workflows</h2>'+items([link(r['goal'],'workflow',id=r['id']) for r in a['workflows']])
        body+='<h2>Development items</h2>'+items([link(r['path']+': '+r['kind'],'work',id=r['id'])+' · '+esc(r['indexed_status'])+' · '+esc(r['latest_review'] or 'unreviewed') for r in a['work_items']])
        body+='<h2>Archived candidates</h2>'+items([link('Candidate '+str(r['id']),'candidate',id=r['id'])+' · '+esc(r['verdict'])+' · '+esc(r['evidence_status']) for r in a['candidates']])
        body+='<h2>Bounded behavioral runs</h2>'+items([link('Run '+str(r['id']),'knowledge',id=r['knowledge'])+' · '+link('Candidate '+str(r['candidate']),'candidate',id=r['candidate'])+' · '+esc(f"{r['verdict']}, {r['candidate_passed']}/{r['total']}, {r['regressions']} regressions; {r['evidence_status']}") for r in a['behavior_runs']])
        body+='<h2>Self-audits</h2>'+items([link('Audit '+str(r['id']),'knowledge',id=r['knowledge'])+' · '+esc(f"{r['review_candidates']} maintainability hints; "+('latest for root/engine' if r['latest_for_root_engine'] else 'historical')) for r in a['self_audits']])
        body+='<h2>Self-review history</h2>'+items([link(r['path']+': '+r['decision'],'knowledge',id=r['knowledge']) for r in a['self_reviews']])
        body+='<h2>Archived runtime measurements</h2>'+items([link('Measurement '+str(r['knowledge']),'knowledge',id=r['knowledge'])+' · '+esc(f"{r['backend']}, {r['threads']} threads, {r['median_seconds']} s") for r in a['runtime_measurements']])
        body+='<h2>Checkpoints</h2>'+items([link('Checkpoint '+str(r['id']),'checkpoint',id=r['id'])+' · '+esc(r['summary'])+(' · '+link('Compare with parent','atlas-delta',first=r['parent'],second=r['id']) if r['parent'] else '') for r in a['checkpoints']])
        body+=items([esc(n) for n in a['notes']])
    elif route=='atlas-where':
        a=atlas.where_used(db,field('sha256'));title='Where used';body='<h1>'+esc(title)+'</h1><p>One canonical archived body: '+esc(a['sha256'])+'</p><h2>Source topic links</h2>'+items([link(r['name'],'atlas-topic',name=r['name'])+' · '+link(r['path'],'revision',id=r['revision']) for r in a['source_topic_links']])
        body+='<h2>Knowledge topic links</h2>'+items([link(r['name'],'atlas-topic',name=r['name'])+' · '+link(r['title'],'knowledge',id=r['knowledge']) for r in a['knowledge_topic_links']])
        body+='<h2>Archived source revisions</h2>'+items([link(r['path'],'revision',id=r['revision'])+' · '+esc(r['root']) for r in a['archived_revisions']])
        body+='<h2>Knowledge depending on this source</h2>'+items([link(r['name'],'atlas-topic',name=r['name'])+' · '+link(r['title'],'knowledge',id=r['knowledge'])+' · '+esc(r['indexed_status']) for r in a['dependent_knowledge']])
        body+='<h2>Historical source checkpoint links</h2>'+items([link('Checkpoint '+str(r['checkpoint']),'checkpoint',id=r['checkpoint'])+' · '+esc(r['name']) for r in a['source_checkpoint_links']])
    elif route=='atlas-delta':
        a=atlas.checkpoint_delta(db,int(field('first')),int(field('second')));title='Checkpoint comparison';body='<h1>'+esc(title)+'</h1><p>'+link('Before','checkpoint',id=a['first'])+' · '+link('After','checkpoint',id=a['second'])+'</p>'+pre(a['summary_before'])+pre(a['summary_after'])
        body+=items([esc(f"{k}: {len(v['added'])} added, {len(v['removed'])} removed, {v['retained_count']} retained") for k,v in a['delta'].items()])
    elif route=='workflow':
        w=workflow.show(db,int(field('id')));info=w['workflow'];title=info['goal'];body='<h1>'+esc(title)+'</h1><p>'+link(info['topic'],'topic',name=info['topic'])+'</p><p>'+esc(info['root'])+'</p><p>Read-only project observations. An existing workflow does not mean a watcher is currently running.</p>'
        body+='<h2>Recent observations</h2>'+items([link('Checkpoint '+str(e['checkpoint']),'checkpoint',id=e['checkpoint'])+' · '+link('Findings','knowledge',id=e['knowledge'])+' <small>'+esc(e['created'])+'</small>' for e in w['events']])
        body+='<h2>Development work items</h2>'+items([link(f'{i["kind"]}: {i["path"]}', 'work', id=i['id'])+' <small>'+esc(i['status'])+'</small>' for i in development.list_items(db,info['id'])])
        if w['latest']:
            manifest=w['latest']['manifest'];body+='<h2>Last indexed snapshot</h2>'+items([link(p,'revision',id=r) for p,r in manifest['files'].items()]);body+='<h2>Unavailable files</h2>'+items([esc(p) for p in manifest['unavailable']])
    elif route=='work':
        i=development.show(db,int(field('id')));title='Work item '+str(i['id']);body='<h1>'+esc(title)+'</h1><p>'+link('Project workflow','workflow',id=i['workflow'])+'</p><p>'+esc(i['title'])+'</p><p>'+link(i['path'],'revision',id=i['revision'])+' · '+esc(i['evidence_status'])+'</p><p>Evidence status refers to the index, not a live filesystem check.</p><h2>Candidate evaluations</h2>'+items([link(str(c['id'])+': '+c['verdict'],'candidate',id=c['id']) for c in i['candidates']]);body+='<h2>User review history</h2>'+items([link(r['decision'],'knowledge',id=r['knowledge']) for r in i['reviews']])
    elif route=='candidate':
        c=development.candidate(db,int(field('id')),True);title='Candidate '+str(c['id']);body='<h1>'+esc(title)+'</h1><p>'+link('Work item','work',id=c['item'])+' · '+link('Evidence record','knowledge',id=c['knowledge'])+' · '+link('Checkpoint','checkpoint',id=c['checkpoint'])+'</p><h2>Static evaluation</h2>'+pre(c['scope'])+pre(str(c['before'])+' → '+str(c['after']))+'<h2>Proposed changes</h2>'+pre(c['diff'])
        body+='<h2>Bounded behavioral checks</h2>'+items([link(str(r['id'])+': '+r['verdict'],'knowledge',id=r['knowledge'])+' · '+link('Checkpoint','checkpoint',id=r['checkpoint']) for r in behavior.list_runs(db,c['id'])])
    elif route=='search':
        name=field('name');body='<h1>Search: '+esc(field('q'))+'</h1><p>'+link(name,'topic',name=name)+'</p>'
        body+=items([(filelink(r) if r['type']=='source' else link(r['title'],'knowledge',id=r['id']))+f' <small>Line {r["start_line"]}</small>'+pre(r['excerpt']) for r in topics.search(db,name,field('q'))])
    elif route=='revision':
        r=waypoints.revision(db,int(field('id')));title=r['path'];body='<h1>'+esc(title)+'</h1><p>'+esc(r['root'])+'</p><small>SHA-256 '+esc(r['sha256'])+'</small>'+pre(r['body'])
    elif route=='knowledge':
        k=topics.read_knowledge(db,int(field('id')));title=k['title'];body='<h1>'+esc(title)+'</h1><small>'+esc(k['kind'])+' · '+esc(k['sha256'])+'</small>'+pre(k['body'])+'<h2>Evidence</h2>'+items([link(waypoints.revision(db,r)['path'],'revision',id=r) for r in k['evidence']])
    elif route=='checkpoint':
        c=topics.read_checkpoint(db,int(field('id')));title='Checkpoint '+str(c['id']);body='<h1>'+esc(title)+'</h1><p>'+link(c['topic'],'topic',name=c['topic'])+'</p>'
        if c['parent']:body+='<p>'+link('Previous checkpoint','checkpoint',id=c['parent'])+'</p>'
        body+='<h2>Summary</h2>'+pre(c['summary'])+'<h2>Next action</h2>'+pre(c['next_action'])+'<h2>Historical file references</h2>'+items([link(waypoints.revision(db,r)['path'],'revision',id=r) for r in c['files']])+'<h2>Knowledge references</h2>'+items([link(topics.read_knowledge(db,k)['title'],'knowledge',id=k) for k in c['knowledge']])
        if c.get('knowledge_evidence'):body+='<h2>Evidence at checkpoint time</h2>'+items([link(waypoints.revision(db,r)['path'],'revision',id=r) for r in sorted({r for e in c['knowledge_evidence'].values() for r in e})])
    else:raise KeyError('Page not found')
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+'</title><style>body{font:16px system-ui,sans-serif;background:#16171b;color:#ececf0;max-width:1000px;margin:0 auto;padding:22px}a{color:#b8a7ff}a:hover{color:white}nav{padding:12px 0;border-bottom:1px solid #45454e}h2{margin-top:32px}li{padding:5px;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#22242b;padding:14px;border-radius:8px}small,.muted{color:#a8aab7}input,button{font:inherit;padding:9px;background:#25262d;color:#fff;border:1px solid #60616a;border-radius:6px;margin:2px}input{max-width:65%}</style><nav>'+link('Seth / All topics','home')+'</nav><main>'+body+'</main></html>'

def server(db,port=8765):
    base='/'+secrets.token_urlsafe(24)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass # avoid leaking access token
        def do_GET(self):
            valid={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') not in valid:
                self.send_error(403);return
            parts=urlsplit(self.path)
            if not parts.path.startswith(base+'/'):
                self.send_error(404);return
            try:page=render(db,parts.path[len(base)+1:],parse_qs(parts.query),base);status=200
            except (ValueError,KeyError,IndexError):page='Page not found';status=404
            except Exception:page='Unable to read local knowledge';status=500
            raw=page.encode();self.send_response(status);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(raw)
    httpd=ThreadingHTTPServer(('127.0.0.1',port),Handler);return httpd,f'http://127.0.0.1:{httpd.server_port}{base}/home'

def serve(db,port=8765):
    httpd,url=server(db,port);print('Local read-only wiki: '+url,flush=True)
    try:httpd.serve_forever()
    except KeyboardInterrupt:pass
    finally:httpd.server_close()
