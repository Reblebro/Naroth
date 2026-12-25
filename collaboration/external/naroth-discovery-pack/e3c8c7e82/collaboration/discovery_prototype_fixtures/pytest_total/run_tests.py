"""Small stdlib runner with pytest-style failure output for the experiment."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    failures = []
    passed = 0
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        relative = path.relative_to(ROOT).as_posix()
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[path.stem] = module
        spec.loader.exec_module(module)
        for name in sorted(vars(module)):
            function = getattr(module, name)
            if not (callable(function) and name.startswith("test_") and getattr(function, "__module__", "") == module.__name__):
                continue
            try:
                function()
                passed += 1
            except Exception as exc:
                frames = traceback.extract_tb(sys.exc_info()[2])
                frame = next((item for item in reversed(frames) if Path(item.filename).resolve() == path.resolve()), frames[-1])
                source_line = ""
                try:
                    source_line = path.read_text(encoding="utf-8").splitlines()[frame.lineno - 1].strip()
                except (OSError, IndexError, UnicodeError):
                    pass
                failures.append((relative, name, frame.lineno, source_line, f"{type(exc).__name__}: {exc}"))
    print("============================= test session starts ==============================")
    if not failures:
        print(f"{passed} passed in 0.00s")
        return 0
    print("=================================== FAILURES ===================================")
    for relative, name, line, source_line, error in failures:
        print(f"________________________________ {name} ________________________________")
        print(f"{relative}:{line}: in {name}")
        print(f"    {source_line}")
        print(f"E   {error}")
    print("=========================== short test summary info ============================")
    for relative, name, _line, _source_line, error in failures:
        print(f"FAILED {relative}::{name} - {error}")
    print(f"{len(failures)} failed, {passed} passed in 0.00s")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
