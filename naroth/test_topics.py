import io, json, sys, tempfile, time, unittest, sqlite3, threading, urllib.request, urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import topics as t, waypoints as w, wiki

class Topics(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.db=self.base/'memory.sqlite'
        self.a=self.base/'scale';self.b=self.base/'other';self.a.mkdir();self.b.mkdir()
        self.text='fn witnessPose() { /* skeletal animation */ }\n';(self.a/'game.cpp').write_text(self.text);(self.b/'animation.cpp').write_text(self.text)
        t.create(self.db,'!Scale');t.create(self.db,'Animation');t.register(self.db,'!Scale',self.a)
        self.rid=t.show(self.db,'!Scale')['files'][0]['revision']
    def test_canonical_across_paths(self):
        t.register(self.db,'Animation',self.b);st=t.stats(self.db);self.assertEqual(st['canonical_blobs'],1);self.assertEqual(st['source_revisions'],2)
        t.link_revision(self.db,'Animation',self.rid);self.assertEqual(t.stats(self.db)['canonical_blobs'],1);self.assertEqual(len(t.show(self.db,'Animation')['files']),2)
    def test_cross_topic_notes(self):
        k=t.note(self.db,'!Scale','finding','Animation','Use contact poses',[self.rid]);t.link_note(self.db,'Animation',k)
        self.assertEqual(t.show(self.db,'Animation')['knowledge'][0]['id'],k);self.assertEqual(t.stats(self.db)['knowledge_links'],2);self.assertEqual(t.stats(self.db)['knowledge_records'],1)
    def test_same_content_distinct_titles(self):
        t.note(self.db,'!Scale','note','A','Same');t.note(self.db,'Animation','note','B','Same');self.assertEqual(t.stats(self.db)['canonical_blobs'],2)
    def test_scope_and_cycles(self):
        t.connect_topics(self.db,'!Scale','Animation');t.connect_topics(self.db,'Animation','!Scale');self.assertEqual(t.show(self.db,'!Scale')['related'],['Animation']);self.assertEqual(t.search(self.db,'Animation','witnessPose'),[])
        t.link_revision(self.db,'Animation',self.rid);self.assertEqual(t.search(self.db,'Animation','witnessPose')[0]['revision'],self.rid)
    def test_checkpoints_follow_current_but_keep_history(self):
        a=t.checkpoint(self.db,'!Scale','First','Read code');self.assertEqual(a,t.checkpoint(self.db,'!Scale','First','Read code'))
        (self.a/'game.cpp').write_text('fn witnessPose2() {}');t.refresh(self.db,'!Scale');b=t.checkpoint(self.db,'!Scale','Second','Run tests')
        self.assertEqual(t.read_checkpoint(self.db,b)['parent'],a);self.assertEqual(t.read_checkpoint(self.db,a)['files'],[self.rid]);self.assertEqual(w.revision(self.db,self.rid)['body'],self.text)
        self.assertNotEqual(t.read_checkpoint(self.db,b)['files'],[self.rid]);self.assertTrue(t.verify(self.db)['ok'])
    def test_deleted_source_retains_pin(self):
        t.link_revision(self.db,'!Scale',self.rid);(self.a/'game.cpp').unlink();t.refresh(self.db,'!Scale');self.assertEqual(t.show(self.db,'!Scale')['files'][0]['status'],'removed');self.assertEqual(w.revision(self.db,self.rid)['body'],self.text)
    def test_invalid_refs_and_evidence(self):
        with self.assertRaises(ValueError):t.link_revision(self.db,'!Scale',999)
        with self.assertRaises(ValueError):t.note(self.db,'Animation','test','Test','Result',[self.rid])
        self.assertEqual(t.stats(self.db)['knowledge_records'],0)
    def test_note_evidence_snapshot(self):
        k=t.note(self.db,'!Scale','test','Test','Result',[self.rid]);a=t.checkpoint(self.db,'!Scale','First','Read')
        (self.a/'game.cpp').write_text('fn second() {}');t.refresh(self.db,'!Scale');rid=t.show(self.db,'!Scale')['files'][0]['revision'];t.note(self.db,'!Scale','test','Test','Result',[rid]);self.assertEqual(t.read_checkpoint(self.db,a)['knowledge_evidence'][str(k)],[self.rid]);self.assertEqual(t.read_knowledge(self.db,k)['evidence'],[self.rid,rid])
    def test_corruption_detected(self):
        with sqlite3.connect(self.db) as db:db.execute('UPDATE blobs SET body=?',('corrupt',))
        self.assertFalse(t.verify(self.db)['ok'])
    def test_search_notes(self):
        k=t.note(self.db,'!Scale','failure','Renderer','JNI initialization fails');r=t.search(self.db,'!Scale','JNI');self.assertEqual(r[0]['id'],k);self.assertEqual(r[0]['type'],'knowledge')
    def test_wiki_escape(self):
        k=t.note(self.db,'!Scale','note','<script>','<img src=x onerror=alert(1)>');p=wiki.render(self.db,'knowledge',{'id':[str(k)]},'/secret');self.assertIn('&lt;script&gt;',p);self.assertNotIn('<script>',p);self.assertNotIn('<img src=x',p)
    def test_local_http(self):
        srv,url=wiki.server(self.db,0);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
        try:
            with urllib.request.urlopen(url,timeout=3) as response:
                self.assertIn('!Scale',response.read().decode());self.assertIn("default-src 'none'",response.headers['Content-Security-Policy'])
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(f'http://127.0.0.1:{srv.server_port}/home',timeout=3)
            self.assertEqual(e.exception.code,404)
        finally:srv.shutdown();srv.server_close();th.join()
    def test_existing_store_migration(self):
        db=self.base/'legacy.sqlite';w.index(db,self.a);r=w.search(db,self.a,'witnessPose')[0]['revision'];t.create(db,'!Scale');t.register(db,'!Scale',self.a);self.assertEqual(t.show(db,'!Scale')['files'][0]['revision'],r);self.assertEqual(t.stats(db)['canonical_blobs'],1)
    def test_checkpoint_parent_order_validated(self):
        first=t.checkpoint(self.db,'!Scale','First','Read');second=t.checkpoint(self.db,'!Scale','Second','Read')
        self.assertTrue(t.verify(self.db)['ok'])
        with t.dbopen(self.db,True) as db:db.execute('UPDATE topic_checkpoints SET parent=? WHERE id=?',(second,first))
        result=t.verify(self.db);self.assertFalse(result['ok']);self.assertIn([first,'invalid parent',second],result['checkpoint_errors'])

    def test_local_wiki_serve_wrapper(self):
        original=wiki.server;holder={};errors=[];out=io.StringIO()
        def capture(db,port):
            srv,url=original(db,port);holder['server']=srv;holder['url']=url;return srv,url
        def run():
            try:wiki.serve(self.db,0)
            except BaseException as e:errors.append(e)
        with patch.object(wiki,'server',capture),redirect_stdout(out):
            thread=threading.Thread(target=run,daemon=True);thread.start()
            deadline=time.time()+3
            while 'server' not in holder and time.time()<deadline:time.sleep(.01)
            self.assertIn('server',holder)
            srv=holder['server'];url=holder['url']
            deadline=time.time()+3
            while 'Local read-only wiki:' not in out.getvalue() and time.time()<deadline:time.sleep(.01)
            self.assertIn('Local read-only wiki: '+url,out.getvalue())
            try:
                with urllib.request.urlopen(url,timeout=3) as response:
                    body=response.read().decode()
                    self.assertEqual(response.status,200)
                    self.assertIn('Knowledge topics',body)
                    self.assertIn('!Scale',body)
                with self.assertRaises(urllib.error.HTTPError) as raised:
                    urllib.request.urlopen(f'http://127.0.0.1:{srv.server_port}/home',timeout=3)
                self.assertEqual(raised.exception.code,404)
            finally:
                srv.shutdown();thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors,[])
    def test_topics_cli_local_commands(self):
        db=self.base/'cli.sqlite'
        def run(*args):
            out=io.StringIO()
            with patch.object(sys,'argv',['topics.py','--db',str(db),*args]),redirect_stdout(out):
                t.main()
            return json.loads(out.getvalue())
        self.assertEqual(run('topic-new','CLI Topic'),1)
        indexed=run('topic-add-root','CLI Topic',str(self.a))
        self.assertEqual(indexed['changed'],1)
        shown=run('topic-show','CLI Topic')
        self.assertEqual([f['path'] for f in shown['files']],['game.cpp'])
        rid=shown['files'][0]['revision']
        kid=run('topic-note','CLI Topic','finding','CLI finding','Searchable content','--revision',str(rid))
        found=run('topic-search','CLI Topic','Searchable')
        self.assertEqual(found[0]['title'],'CLI finding')
        self.assertEqual(run('topic-read',str(kid))['body'],'Searchable content')
        cp=run('topic-save','CLI Topic','CLI summary','CLI next')
        read=run('topic-checkpoint',str(cp))
        self.assertEqual((read['summary'],read['next_action']),('CLI summary','CLI next'))
        self.assertIn('CLI Topic',[r['name'] for r in run('topic-list')])
        self.assertEqual(run('topic-stats')['topics'],1)
        self.assertTrue(run('topic-verify')['ok'])

if __name__=='__main__':unittest.main()
