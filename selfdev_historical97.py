"""Use the pinned historical policy for exact historical import."""
import sys,runpy
from pathlib import Path
base=Path(sys.argv.pop(1)).resolve(strict=True);script=Path(sys.argv.pop(1)).resolve(strict=True)
if script.name not in ("selfdev_import97.py","test_selfdev_import97.py"):raise ValueError("unsupported script")
sys.path.insert(0,str(script.parent));sys.path.insert(0,str(base))
sys.argv[0]=str(script)
runpy.run_path(str(script),run_name="__main__")
