import io,json,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import topics as t,topic_ground as g
ROOT=Path(__file__).resolve().parent
class FakeModel:
    config={'context':192}
    def generate(self,prompt,tokens):
        self.prompt=prompt;return 'x + y\n'
class TopicGroundTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.db=self.root/'mem.db';self.a=self.root/'a';self.b=self.root/'b';self.a.mkdir();self.b.mkdir();self.file=self.a/'math.py';self.file.write_text('def add(a, b):\n    return a + b\n');t.create(self.db,'Math');t.create(self.db,'!Scale');t.register(self.db,'Math',self.a);self.rid=t.show(self.db,'Math')['files'][0]['revision'];self.prompt='def add(x, y):\n    return ';self.model=FakeModel()
    def test_explicit_link_only(self):
        t.connect_topics(self.db,'!Scale','Math');self.assertEqual(g.complete_topic(self.model,self.db,'!Scale',self.prompt)['status'],'no_reference');t.link_revision(self.db,'!Scale',self.rid);r=g.complete_topic(self.model,self.db,'!Scale',self.prompt);self.assertEqual(r['evidence']['revision'],self.rid);self.assertIn('return a + b',self.model.prompt);self.assertEqual(r['completion'],'x + y')
    def test_dedup_and_staleness(self):
        (self.b/'duplicate.py').write_text(self.file.read_text());t.register(self.db,'Math',self.b);self.assertEqual(g.complete_topic(self.model,self.db,'Math',self.prompt)['status'],'experimental_suggestion');t.link_revision(self.db,'!Scale',self.rid);self.file.write_text('def add(a,b): return a-b');t.refresh(self.db,'Math');self.assertEqual(g.complete_topic(self.model,self.db,'!Scale',self.prompt)['status'],'no_reference')
    def test_ambiguity(self):
        (self.b/'different.py').write_text('def add(a,b): return a-b');t.register(self.db,'Math',self.b);self.assertEqual(g.complete_topic(self.model,self.db,'Math',self.prompt)['status'],'no_reference');self.assertEqual(g.complete_topic(self.model,self.db,'Math',self.prompt,'math.py')['evidence']['revision'],self.rid)
    def test_main_prints_grounded_topic_completion(self):
        stdout=io.StringIO()
        argv=['topic_ground.py','Math',self.prompt,'--db',str(self.db),'--model',str(ROOT/'seed/best.pt'),'--tokens','4']
        with patch.object(sys,'argv',argv),redirect_stdout(stdout):
            g.main()
        result=json.loads(stdout.getvalue())
        self.assertEqual(result['status'],'experimental_suggestion')
        self.assertEqual(result['topic'],'Math')
        self.assertEqual(Path(result['evidence']['path']),self.a/'math.py')
        self.assertEqual(result['evidence']['revision'],self.rid)
        self.assertIn('return a + b',result['evidence']['reference'])
        self.assertIsInstance(result['completion'],str)
        self.assertIsInstance(result['syntax_valid'],bool)
        self.assertFalse(result['verified'])
        self.assertGreater(result['context_bytes'],0)
if __name__=='__main__':unittest.main()
