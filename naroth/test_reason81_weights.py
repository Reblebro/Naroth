import hashlib,os,random,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import native_reason81 as r
import native_chat_adapter as adapter
from transfer79 import problem
SCRIPT=Path(__file__).resolve().with_name("neural76.py")
class ActualWeights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        out=Path(cls.tmp.name)/"trained76"
        subprocess.run([sys.executable,"-B",str(SCRIPT),"--threads","2","--steps","2500","--out",str(out)],cwd=SCRIPT.parent,check=True,capture_output=True,text=True,timeout=120)
        p=(out/"digit-brain.pt").resolve()
        cls._old_env={k:os.environ.get(k) for k in ("SETH_NEURAL_DIGIT_MODEL","SETH_NEURAL_DIGIT_SHA256")}
        cls._old_cache=r.CACHE
        def restore():
            for k,v in cls._old_env.items():
                if v is None:os.environ.pop(k,None)
                else:os.environ[k]=v
            r.CACHE=cls._old_cache
        cls.addClassCleanup(restore)
        os.environ["SETH_NEURAL_DIGIT_MODEL"]=str(p)
        os.environ["SETH_NEURAL_DIGIT_SHA256"]=hashlib.sha256(p.read_bytes()).hexdigest()
    def test_unseen_conditional_and_long_traces(self):
        rng=random.Random(8103);n=0
        for kind in (4,5,6,7):
            for _ in range(125):
                p,a=problem(rng,kind)
                got=adapter.reply(p)
                self.assertEqual(got["answer"],a.strip(),p)
                self.assertTrue(got["verified"]);self.assertGreater(got["neural_transitions"],0)
                n+=1
        print("PASS native chat route",n,"unseen exact traces")
    def test_corrupted_prediction_rejected(self):
        t,sha=r.load_verified();corrupted=dict(t);corrupted[(0,1,1,0)]=(0,9)
        with patch.object(r,"load_verified",return_value=(corrupted,sha)):
            rejected=adapter.reply("Start 1. Add 1.")
        self.assertEqual(rejected["status"],"abstained")
        self.assertFalse(rejected["verified"]);self.assertFalse(rejected["neural"])
        self.assertEqual(adapter.reply("Start 1. Add 1.")["status"],"ok")
    def test_digest_mismatch(self):
        with patch.dict(os.environ,{"SETH_NEURAL_DIGIT_SHA256":"0"*64}):
            rejected=adapter.reply("Start 1. Add 1.")
        self.assertEqual(rejected["status"],"abstained")
        self.assertFalse(rejected["verified"]);self.assertFalse(rejected["neural"])
        self.assertEqual(adapter.reply("Start 1. Add 1.")["status"],"ok")
if __name__=="__main__":unittest.main()
