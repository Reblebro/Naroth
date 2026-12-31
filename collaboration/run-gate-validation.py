import sys, os, tempfile
sys.path.insert(0, "naroth-cli")
import regression_gate as g
from pathlib import Path
pd = g._probe_data()
tmp = Path(tempfile.mkdtemp())
env = os.environ.copy()
env["HOME"] = str(tmp/"home")
(tmp/"home").mkdir()
env["PYTHONPATH"] = "/workspace/chats/147123c55f72b1ba486b61d2/naroth"
ok, detail = g._check_audit(tmp, env)
print("AUDIT-55:", ok, detail, flush=True)
spec = pd["real"]
ok, detail = g._check_probe("real", spec, tmp, env)
print("REAL-PROBE-36:", ok, detail, flush=True)
ok, detail = g._check_probe("generalization", pd["gen"], tmp, env)
print("GEN-PROBE-30:", ok, detail, flush=True)
