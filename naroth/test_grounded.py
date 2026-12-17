"""Regression tests for local, read-only retrieval and neural context budgeting."""
import ast, io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import grounded, waypoints
from retrieval_curriculum import build

ROOT = Path(__file__).resolve().parent

class Stub:
    config={'context':192}
    def __init__(self):self.seen=[]
    def generate(self,prompt,tokens):self.seen.append((prompt,tokens));return 'x + y\n'

class TestGrounding(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.base=Path(self.t.name);self.root=self.base/'repo';self.root.mkdir();self.db=self.base/'index.sqlite';self.model=Stub()
        self.prompt='def foo(x, y):\n    return '
    def put(self,rel,text):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);return p
    def test_injects_actual_reference(self):
        self.put('src/ref.py','def foo(a,b):\n    return a+b\n')
        r=grounded.complete(self.model,self.db,self.root,self.prompt)
        self.assertEqual(r['completion'],'x + y');self.assertFalse(r['verified']);self.assertTrue(r['syntax_valid'])
        self.assertEqual(self.model.seen[0][0],'def foo(a, b): return a + b\n'+self.prompt)
        self.assertEqual(r['evidence']['path'],'src/ref.py');self.assertEqual(r['evidence']['line'],1)
    def test_ambiguous_is_not_guessed(self):
        self.put('a.py','def foo(a,b): return a+b');self.put('b.py','def foo(a,b): return a-b')
        r=grounded.complete(self.model,self.db,self.root,self.prompt);self.assertEqual(r['status'],'no_reference');self.assertIn('ambiguous',r['reason']);self.assertEqual(self.model.seen,[])
        r=grounded.complete(self.model,self.db,self.root,self.prompt,path='b.py');self.assertEqual(r['evidence']['path'],'b.py')
    def test_missing_reference_no_generation(self):
        self.put('unrelated.py','def bar(a,b): return a+b')
        r=grounded.complete(self.model,self.db,self.root,self.prompt);self.assertEqual(r['status'],'no_reference');self.assertEqual(self.model.seen,[])
    def test_source_not_executed(self):
        p=self.base/'sentinel';self.put('danger.py',f'open({str(p)!r}, "w").write("executed")\ndef foo(a,b): return a+b\n')
        r=grounded.complete(self.model,self.db,self.root,self.prompt);self.assertEqual(r['status'],'experimental_suggestion');self.assertFalse(p.exists())
    def test_project_isolation(self):
        other=self.base/'other';other.mkdir();(other/'ref.py').write_text('def foo(a,b): return a-b')
        waypoints.index(self.db,other)
        self.assertEqual(grounded.complete(self.model,self.db,self.root,self.prompt)['status'],'no_reference')
    def test_revision_refresh(self):
        p=self.put('ref.py','def foo(a,b): return a+b');r1=grounded.complete(self.model,self.db,self.root,self.prompt);p.write_text('def foo(a,b): return a-b');r2=grounded.complete(self.model,self.db,self.root,self.prompt)
        self.assertNotEqual(r1['evidence']['revision'],r2['evidence']['revision']);self.assertIn('a-b',waypoints.revision(self.db,r2['evidence']['revision'])['body'])
        self.assertIn('a+b',waypoints.revision(self.db,r1['evidence']['revision'])['body'])
    def test_budget(self):
        self.put('ref.py','def foo(a,b): return a+b');self.model.config={'context':64};r=grounded.complete(self.model,self.db,self.root,self.prompt)
        self.assertEqual(r['status'],'context_limit');self.assertFalse(self.model.seen)
    def test_reject_non_simple(self):
        for p in ['anything','def foo(*args):\n    return ','def foo(x=1):\n    return ']:
            with self.assertRaises(ValueError):grounded.signature(p)
    def test_curriculum_separation(self):
        train=build(100,381,'learn_');test=build(48,62397,'check_')
        self.assertFalse(set(x['text'] for x in train)&set(x['text'] for x in test));self.assertEqual(train,build(100,381,'learn_'))
        for x in test:ast.parse(x['text'])
    def test_general_evidence(self):
        self.put('src/main.rs','fn distinctive_render() {}');r=grounded.evidence(self.db,self.root,'distinctive_render');self.assertEqual(r['evidence'][0]['path'],'src/main.rs')
    def test_invalid_completion_marks_syntax_invalid(self):
        self.put('ref.py','def foo(a,b): return a+b')
        self.model.generate=lambda prompt,tokens:'x +\n'
        r=grounded.complete(self.model,self.db,self.root,self.prompt)
        self.assertEqual(r['status'],'experimental_suggestion');self.assertFalse(r['syntax_valid'])
    def test_main_ground_and_complete_project_cli(self):
        self.put('src/ref.py','def foo(a,b): return a+b\ndef distinctive_render():\n    return 1\n')
        stdout=io.StringIO()
        argv=['grounded.py','--db',str(self.db),'ground',str(self.root),'distinctive_render']
        with patch.object(sys,'argv',argv),redirect_stdout(stdout):
            grounded.main()
        evidence=json.loads(stdout.getvalue())
        self.assertEqual(evidence['evidence'][0]['path'],'src/ref.py')
        stdout=io.StringIO()
        argv=['grounded.py','--db',str(self.db),'complete-project',str(self.root),self.prompt,'--model',str(ROOT/'seed/best.pt'),'--tokens','4']
        with patch.object(sys,'argv',argv),redirect_stdout(stdout):
            grounded.main()
        result=json.loads(stdout.getvalue())
        self.assertEqual(result['status'],'experimental_suggestion')
        self.assertEqual(result['evidence']['path'],'src/ref.py')
        self.assertIsInstance(result['completion'],str)
        self.assertIsInstance(result['syntax_valid'],bool)
        self.assertFalse(result['verified'])
        self.assertGreater(result['context_bytes'],0)
if __name__=='__main__':unittest.main()
