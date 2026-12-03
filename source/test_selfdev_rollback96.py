import contextlib,io,tempfile,unittest
from pathlib import Path
import self_develop96 as d

class RealGitRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name);self.source=root/"source";self.source.mkdir()
        d.git(self.source,"init")
        (self.source/"hardware.py").write_text("def value():\n    return 1\n")
        d.git(self.source,"add","hardware.py")
        d.git(self.source,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","original")
        self.old=d.oid(self.source)
        self.state=root/"state";self.state.mkdir()
        self.base=self.state/"experimental-repo";d.make_clone(self.source,self.base)
        self.candidate=root/"candidate";d.make_clone(self.base,self.candidate)
        (self.candidate/"hardware.py").write_text("def value():\n    return 2\n")
        d.git(self.candidate,"add","hardware.py")
        d.git(self.candidate,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","candidate")
        self.new=d.oid(self.candidate)
        self.bundle=root/"candidate.bundle"
        d.git(self.candidate,"bundle","create",str(self.bundle),"HEAD","^"+self.old)
        d.git(self.base,"bundle","verify",str(self.bundle))
        d.git(self.base,"fetch","--no-tags","--",str(self.bundle),"HEAD")
        self.ident="a"*32
    def promote(self):
        d.atomic(self.state/"pending-promotion.json",dict(id=self.ident,baseline=self.old,candidate=self.new))
        d.git(self.base,"checkout","--detach",self.new)
    def unchanged(self):
        self.assertEqual(d.oid(self.source),self.old)
        self.assertEqual((self.source/"hardware.py").read_text(),"def value():\n    return 1\n")
        self.assertTrue(d.clean(self.source))
        self.assertFalse(d.git(self.base,"remote"))
    def test_interrupted_real_promotion_rolls_back(self):
        self.promote();self.assertEqual(d.recover(self.base,self.state),"rolled_back")
        self.assertEqual(d.oid(self.base),self.old)
        self.assertEqual(d.previous(self.state/"waypoints.sqlite")["status"],"interrupted_promotion_rolled_back")
        self.assertFalse((self.state/"pending-promotion.json").exists());self.unchanged()
    def test_completed_promotion_is_retained(self):
        self.promote()
        d.atomic(self.state/"last.json",dict(id=self.ident,status="verified_candidate",candidate_commit=self.new))
        self.assertEqual(d.recover(self.base,self.state),"completed")
        self.assertEqual(d.oid(self.base),self.new);self.unchanged()
    def test_explicit_rollback_from_bundle(self):
        self.promote();(self.state/"pending-promotion.json").unlink()
        folder=self.state/"runs"/self.ident;folder.mkdir(parents=True)
        d.atomic(folder/"report.json",dict(id=self.ident,status="verified_candidate",candidate_commit=self.new,rollback_commit=self.old))
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(d.rollback(self.base,self.state,self.ident),0)
        self.assertEqual(d.oid(self.base),self.old);self.assertEqual(d.previous(self.state/"waypoints.sqlite")["status"],"experimental_rollback")
        self.unchanged()
        with self.assertRaises(ValueError):d.rollback(self.base,self.state,self.ident)
    def test_outside_scope_patch_rejected(self):
        (self.candidate/"other.py").write_text("print(1)\n")
        d.git(self.candidate,"add","other.py")
        raw=d.code.git(self.candidate,"diff","--cached","HEAD")
        # A staged addition is forbidden even though the patch itself is valid.
        with self.assertRaises(ValueError):d.checked_patch(self.base,self.base,raw)
        self.unchanged()
if __name__=="__main__":unittest.main()
