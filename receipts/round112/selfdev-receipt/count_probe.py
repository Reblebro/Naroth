import json
import os
import sys

repo_root = sys.argv[1]
caller = sys.argv[2]
module_name = sys.argv[3]
function_name = sys.argv[4]
sys.path.insert(0, os.path.join(repo_root, "naroth"))
from naroth_cli import gap_discovery

base = os.path.join(repo_root, "naroth")
result, error = gap_discovery._run_unittest_count(
    base, [caller], module_name, function_name,
)
if not isinstance(result, dict):
    result = {"ok": False, "ran": 0, "count": 0, "error": error, "output": ""}
result["run_id"] = os.environ.get("NAROTH_RECEIPT_RUN_ID", "")
result["caller"] = caller
result["module"] = module_name
result["function"] = function_name
result["error"] = result.get("error") or error
print(json.dumps(result, sort_keys=True))
