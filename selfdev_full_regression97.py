import json,os,sys,unittest
from pathlib import Path
os.dup2(1,2)
sys.path.insert(0,"/work")
groups={
"brain":("test_synthesis65","test_chat65","test_exploration_chat","test_release_updater","test_code_gate69","test_project_triage70","test_project_patch71","test_boundary72","test_native_reason81"),
"development":("test_self_evolve97","test_self_develop96","test_selfdev_rollback96","test_seth_code91"),
"diagnostics":("test_project_logs44","test_build_report49","test_project_review")}
profile=(Path(__file__).parent/'profile.txt').read_text()
if profile=='current':groups['operations']=('test_hardware_refactor','test_selfdev_supervisor97')
elif profile!='historical':raise ValueError('unknown regression profile')
counts={};ok=True
for name,modules in groups.items():
    result=unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromNames(modules))
    counts[name]=result.testsRun;ok=ok and result.wasSuccessful() and not result.skipped
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=ok,counts=counts)),flush=True)
raise SystemExit(not ok)
