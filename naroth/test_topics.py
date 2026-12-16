import tempfile, unittest, sqlite3, threading, urllib.request, urllib.error
from pathlib import Path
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
        k=t.note(self.db,'!Scale','note','<script>','<img src=x onerror=alert(1)>');p=wiki.render(self.db,'knowledge',{'id':[str(k)]},'/secret');self.assertIn('&lt;script&gt;',p);self.assertNotIn('<img src=x',p)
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
    def test_task_memory_database_private(self):
        import task_memory as tm
        nested=self.base/'tasks'/'memory.sqlite'
        tm.connect(nested).close()
        self.assertEqual(nested.parent.stat().st_mode&0o077,0)
        self.assertEqual(nested.stat().st_mode&0o077,0)
        nested.chmod(0o644)
        with self.assertRaises(ValueError):tm.connect(nested)
        link=self.base/'tasks-link.sqlite';link.symlink_to(nested)
        with self.assertRaises(ValueError):tm.connect(link)
    def test_wiki_host_allowlist(self):
        srv,url=wiki.server(self.db,0);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'Host':'evil.example'}),timeout=3) as response:
                self.fail('unexpected response')
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code,403)
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'Host':f'127.0.0.1:{srv.server_port}'}),timeout=3) as response:
                self.assertEqual(response.status,200);self.assertIn('!Scale',response.read().decode())
        finally:srv.shutdown();srv.server_close();th.join()
    def test_database_permissions_private(self):
        nested=self.base/'private'/'memory.sqlite'
        w.index(nested,self.a)
        self.assertEqual(nested.parent.stat().st_mode&0o077,0)
        self.assertEqual(nested.stat().st_mode&0o077,0)
        link=self.base/'linked.sqlite';link.symlink_to(nested)
        with self.assertRaises(ValueError):w.connect(link)
        nested.chmod(0o644)
        with self.assertRaises(ValueError):w.connect(nested)
        with self.assertRaises(ValueError):
            with w.readonly(): w.connect(nested)
    def test_wiki_read_only_and_no_new_database(self):
        before=self.db.read_bytes();page=wiki.render(self.db,'home',{},'/token')
        self.assertIn('!Scale',page);self.assertEqual(self.db.read_bytes(),before)
        missing=self.base/'missing.sqlite'
        with self.assertRaises(FileNotFoundError):wiki.render(missing,'home',{},'/token')
        self.assertFalse(missing.exists())
        legacy=self.base/'legacy.sqlite';w.index(legacy,self.a);before=legacy.read_bytes()
        with self.assertRaises(sqlite3.OperationalError):wiki.render(legacy,'home',{},'/token')
        self.assertEqual(legacy.read_bytes(),before)
        with sqlite3.connect(legacy) as db:self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='topics'").fetchone())
        srv,url=wiki.server(self.db,0);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
        try:
            before=self.db.read_bytes()
            with urllib.request.urlopen(url,timeout=3) as response:self.assertIn('!Scale',response.read().decode())
            self.assertEqual(self.db.read_bytes(),before)
        finally:srv.shutdown();srv.server_close();th.join()

if __name__=='__main__':unittest.main()
