"""Package structural checks; not behavioral candidate acceptance."""
import io,json,platform,time,unittest,zipfile
import test_continuance109_judge as identity_fixtures
from continuance_judge109 import verify_candidate,sha,Refused
from continuance_package110 import verify_package, package_source
from perpetuity.verify import canon

class PackageTests(unittest.TestCase):
    def setUp(self):
        self.f=identity_fixtures.IdentityTests("test_valid_two_file")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        frozen,patch=self.f.candidate()
        self.identity=verify_candidate(self.f.repo,frozen,patch,self.f.plan)
        self.paths={"runtime.py":"a.py","engine.py":"b.py"}
        self.generated={"dependency-lock.json":b"{}"}
        self.data={"runtime.py":b"value = 2\n","engine.py":b"value = 2\n",**self.generated}
        self.now=1800000000
    def artifact(self,data=None,alter=None):
        data=self.data if data is None else data
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            for name,raw in data.items():
                z.writestr(name,raw)
        bundle=out.getvalue()
        m=dict(format="naroth-release-v1",repository="Reblebro/Naroth",sequence=402,
               commit=self.identity["candidate"],tree=self.identity["candidate_tree"],
               platform="Linux",architecture=platform.machine(),verifier=1,
               not_before=self.now-1,expires=self.now+100,model="preserve-installed",
               state_schema=1,python_min="3.10",
               bundle=dict(sha256=sha(bundle),size=len(bundle),asset_id=0),
               files={n:dict(sha256=sha(b),size=len(b)) for n,b in data.items()})
        if alter: m.update(alter)
        return canon(m),bundle
    def verify(self,raw,bundle,paths=None,generated=None):
        return verify_package(self.f.repo,self.identity,raw,bundle,
                              self.paths if paths is None else paths,
                              self.generated if generated is None else generated,self.now)
    def test_valid(self):
        r=self.verify(*self.artifact())
        self.assertTrue(r["package_verified"])
        self.assertFalse(r["semantic_verified"])
        self.assertFalse(r["production_authorized"])
    def test_source_drift(self):
        for field in ("commit","tree"):
            with self.subTest(field=field),self.assertRaises(Refused):
                self.verify(*self.artifact(alter={field:"0"*40}))
    def test_mutated_bundle(self):
        raw,bundle=self.artifact()
        with self.assertRaises(Refused):self.verify(raw,bundle+b"x")
    def test_wrong_source_with_matching_manifest(self):
        with self.assertRaises(Refused):
            self.verify(*self.artifact(dict(self.data,**{"runtime.py":b"value = 3\n"})))
    def test_protected_asset(self):
        data=dict(self.data,**{"holdout.json":b"{}"})
        with self.assertRaises(Refused):
            self.verify(*self.artifact(data),generated=dict(self.generated,**{"holdout.json":b"{}"}))
    def test_unchanged_native_executable_only(self):
        # This exception is for trusted package source, not candidate edit scope.
        native=self.f.repo/"native.py"
        native.write_bytes(b"unchanged\n");native.chmod(0o755)
        self.f.git("add","native.py");self.f.git("commit","-qm","trusted native source")
        parent=self.f.git("rev-parse","HEAD").decode().strip()
        self.assertEqual(package_source(self.f.repo,parent,parent,"native.py"),b"unchanged\n")
        native.write_bytes(b"changed\n")
        self.f.git("add","native.py");self.f.git("commit","-qm","changed native source")
        candidate=self.f.git("rev-parse","HEAD").decode().strip()
        with self.assertRaises(Refused):
            package_source(self.f.repo,parent,candidate,"native.py")
    def test_partial_scope(self):
        with self.assertRaises(Refused):
            self.verify(*self.artifact(),paths={"runtime.py":"a.py","engine.py":"a.py"})

if __name__=="__main__":unittest.main()
