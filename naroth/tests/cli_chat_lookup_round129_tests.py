"""Round 129: chat-answer lookup rows from Worker 1's open card.

These cover the 11 rows where a normal question about a repo symbol went to a
clarify question, a refusal, or the "I did not catch a task" fallback.
"""
import tempfile
import unittest
from pathlib import Path

from naroth_cli import repo_answers


class ChatLookupR129Tests(unittest.TestCase):
    def make_lookup_repo(self, name, files):
        base = Path(tempfile.mkdtemp(prefix="r129-" + name + "-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(base, ignore_errors=True))
        for rel, body in files.items():
            path = base / rel
            path.write_text(body, encoding="utf-8")
        return base

    def ask(self, files, text, level="Simple"):
        repo = self.make_lookup_repo("ask", files)
        self.assertTrue(repo_answers.is_repo_question(text, repo))
        return repo_answers.answer_question(repo, text, level)

    def test_stopword_class_that_is_resolved(self):
        reply = self.ask({"pipeline.py": "class that:\n    def step(self):\n        return 1\n"},
                         "Where is that defined?")
        self.assertIn("that is defined in pipeline.py at line 1", reply)
        self.assertNotIn("Which function or class", reply)

    def test_stopword_method_one_is_resolved(self):
        reply = self.ask({"orders.py": "class Docket:\n    def one(self):\n        return 7\n"},
                         "Where is one defined?")
        self.assertIn("Docket.one is defined in orders.py at line 2", reply)

    def test_stopword_class_there_is_resolved(self):
        reply = self.ask({"journey.py": "class there:\n    def step(self):\n        return 1\n"},
                         "Where is there defined?")
        self.assertIn("there is defined in journey.py at line 1", reply)
        self.assertNotIn("that symbol", reply)

    def test_stopword_method_its_is_resolved(self):
        reply = self.ask({"rates.py": "class Meter:\n    def its(self):\n        return 3\n"},
                         "Where is its defined?")
        self.assertIn("Meter.its is defined in rates.py at line 2", reply)

    def test_class_ask_on_a_function_names_the_real_kind(self):
        reply = self.ask({"checks.py": "def any(value):\n    return value\n"},
                         "Is there a class named any?")
        self.assertIn("no class named 'any'", reply)
        self.assertIn("'any' is a function", reply)

    def test_function_ask_on_a_class_names_the_real_kind(self):
        reply = self.ask({"models.py": "class k:\n    pass\n"},
                         "Is there a function named k?")
        self.assertIn("no function named 'k'", reply)
        self.assertIn("'k' is a class", reply)

    INGEST = {"ingest.py": "def trim(text):\n    return text.strip()\n"}

    def test_explain_without_period_answers_from_the_repo(self):
        reply = self.ask(self.INGEST, "Explain trim")
        self.assertIn("trim is defined in ingest.py at line 1", reply)

    def test_find_with_period_answers_from_the_repo(self):
        reply = self.ask(self.INGEST, "Find trim.")
        self.assertIn("trim is defined in ingest.py at line 1", reply)

    def test_can_you_explain_answers_from_the_repo(self):
        reply = self.ask(self.INGEST, "Can you explain trim.")
        self.assertIn("trim is defined in ingest.py at line 1", reply)

    def test_what_is_symbol_answers_from_the_repo(self):
        reply = self.ask(self.INGEST, "What is trim?")
        self.assertIn("trim is defined in ingest.py at line 1", reply)

    def test_where_is_symbol_answers_from_the_repo(self):
        reply = self.ask(self.INGEST, "Where is trim?")
        self.assertIn("trim is defined in ingest.py at line 1", reply)

    def test_max_level_gives_the_same_facts(self):
        reply = self.ask(self.INGEST, "Where is trim?", level="MAX")
        self.assertIn("trim is defined in ingest.py at line 1", reply.casefold())

    def test_show_is_still_a_task(self):
        repo = self.make_lookup_repo("show", {"hello.py": "def add():\n    return 1\n"})
        reply = repo_answers.answer_question(repo, "Show add.", "Simple")
        self.assertNotIn("is defined in", reply)

    def test_unknown_symbol_stays_an_honest_refusal(self):
        repo = self.make_lookup_repo("missing", self.INGEST)
        reply = repo_answers.answer_question(repo, "Where is missingpart defined?", "Simple")
        self.assertIn("no function, method, or class named 'missingpart'", reply)


if __name__ == "__main__":
    unittest.main()
