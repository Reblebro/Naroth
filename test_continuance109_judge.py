"""Public structural tests only; these are not natural repair holdouts."""
import copy
import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from continuance_judge109 import verify_candidate, Refused, sha

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@invalid")
        for name in ("a.py", "b.py", "evaluator.py"):
            (self.repo / name).write_text("value = 1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.parent = self.git("rev-parse", "HEAD").decode().strip()
        self.pt = self.git("rev-parse", "HEAD^{tree}").decode().strip()
        self.plan = b'{"fixture":true}'
        self.scope = {"a.py": sha(b"value = 1\n"), "b.py": sha(b"value = 1\n")}
    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args])
    def candidate(self, names=("a.py", "b.py"), mode=False):
        for name in names:
            (self.repo / name).write_text("value = 2\n")
        if mode:
            (self.repo / "a.py").chmod(0o755)
        self.git("add", ".")
        self.git("commit", "-qm", "candidate")
        cand = self.git("rev-parse", "HEAD").decode().strip()
        ct = self.git("rev-parse", "HEAD^{tree}").decode().strip()
        patch = self.git("diff", "--binary", "--full-index", self.parent, cand)
        frozen = dict(parent=self.parent, parent_tree=self.pt, candidate=cand,
                      candidate_tree=ct, scope=self.scope.copy(),
                      patch_sha256=sha(patch), plan_sha256=sha(self.plan))
        return frozen, patch
    def test_valid_two_file(self):
        f, p = self.candidate()
        r = verify_candidate(self.repo, f, p, self.plan)
        self.assertTrue(r["structural_verified"])
        self.assertFalse(r["semantic_verified"])
        self.assertFalse(r["production_authorized"])
    def test_partial(self):
        f, p = self.candidate(("a.py",))
        with self.assertRaises(Refused):
            verify_candidate(self.repo, f, p, self.plan)
    def test_extra_evaluator(self):
        f, p = self.candidate(("a.py", "b.py", "evaluator.py"))
        with self.assertRaises(Refused):
            verify_candidate(self.repo, f, p, self.plan)
    def test_mode(self):
        f, p = self.candidate(mode=True)
        with self.assertRaises(Refused):
            verify_candidate(self.repo, f, p, self.plan)
    def test_invalid_frozen_fields(self):
        f, p = self.candidate()
        cases = [dict(parent_tree="0"*40), dict(candidate_tree="0"*40),
                 dict(plan_sha256="0"*64), dict(patch_sha256="0"*64),
                 dict(scope={"a.py":"0"*64,"b.py":self.scope["b.py"]}),
                 dict(scope={"../a.py":self.scope["a.py"]}),
                 dict(production_authorized=True), dict(parent=self.pt),
                 dict(candidate=f["parent"])]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(Refused):
                verify_candidate(self.repo, dict(f, **changes), p, self.plan)
    def test_changed_bytes_even_with_new_digest(self):
        f, p = self.candidate()
        wrong = p.replace(b"+value = 2", b"+value = 3")
        with self.assertRaises(Refused):
            verify_candidate(self.repo, dict(f,patch_sha256=sha(wrong)), wrong, self.plan)
    def test_tampered_plan(self):
        f, p = self.candidate()
        with self.assertRaises(Refused):
            verify_candidate(self.repo, f, p, b"other")
    def test_stale_parent(self):
        f, p = self.candidate()
        (self.repo / "a.py").write_text("value = 3\n")
        self.git("add", ".")
        self.git("commit", "-qm", "later")
        f["candidate"] = self.git("rev-parse", "HEAD").decode().strip()
        f["candidate_tree"] = self.git("rev-parse", "HEAD^{tree}").decode().strip()
        with self.assertRaises(Refused):
            verify_candidate(self.repo, f, p, self.plan)

if __name__ == "__main__":
    unittest.main()
