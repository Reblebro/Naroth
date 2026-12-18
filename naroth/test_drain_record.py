import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The finder module is loaded lazily so the helper names in this test file do
# not collide with public source function names in fresh discovery.
sys.path.insert(0, str(ROOT / "naroth"))


def _load_support():
    path = Path(__file__).resolve().parent.parent / "drain-record" / "rebuild_support.py"
    spec = importlib.util.spec_from_file_location("rebuild_support", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RebuildSupportTests(unittest.TestCase):
    def setUp(self):
        self.support = _load_support()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_stage_slices_partition_entries_once_and_are_balanced(self):
        entries = [{"id": f"entry-{i:02d}", "value": i} for i in range(17)]
        seen = []
        for index in range(1, 5):
            part = self.support.stage_slice(entries, index, 4)
            self.assertIn(len(part), (4, 5))
            seen.extend(item["id"] for item in part)
        self.assertEqual(sorted(seen), sorted(item["id"] for item in entries))
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(self.support.stage_slice(entries, 2, 4),
                         self.support.stage_slice(list(reversed(entries)), 2, 4))

    def test_slice_queue_preserves_seen_and_rejects_invalid_stage(self):
        path = self.root / "work-queue.json"
        queue = {"format": "seth-work-queue-v1", "updated_at": 1,
                 "discovery_seen": ["a", "b", "c"],
                 "entries": [{"id": "c"}, {"id": "a"}, {"id": "b"}]}
        path.write_text(json.dumps(queue), encoding="utf-8")
        ids = self.support.slice_queue(path, 2, 2)
        updated = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(ids, ["b"])
        self.assertEqual([entry["id"] for entry in updated["entries"]], ["b"])
        self.assertEqual(updated["discovery_seen"], ["a", "b", "c"])
        self.assertEqual(updated["format"], "seth-work-queue-v1")
        before = path.read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            self.support.slice_queue(path, 3, 2)
        with self.assertRaises(ValueError):
            self.support.slice_queue(path, 0, 2)
        with self.assertRaises(ValueError):
            self.support.slice_queue(path, 1, 0)
        self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_queue_count_and_missing_or_symlink_refused(self):
        path = self.root / "work-queue.json"
        path.write_text(json.dumps({"entries": [{"id": "a"}, {"id": "b"}]}), encoding="utf-8")
        self.assertEqual(self.support.queue_count(path), 2)
        link = self.root / "link.json"
        link.symlink_to(path)
        with self.assertRaises(ValueError):
            self.support.queue_count(link)
        with self.assertRaises(ValueError):
            self.support.slice_queue(self.root / "missing.json", 1, 1)

    def _fresh_clone(self):
        destination = self.root / "fresh-clone"
        bundle = self.root / "head.bundle"
        head = subprocess.check_output(
            ["git", "-c", "safe.directory=*", "-C", str(ROOT), "rev-parse", "HEAD"],
            text=True,
        ).strip()
        result = subprocess.run(
            [
                "git",
                "-c",
                "safe.directory=*",
                "-C",
                str(ROOT),
                "bundle",
                "create",
                str(bundle),
                "HEAD",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(
            ["git", "clone", "--quiet", str(bundle), str(destination)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(
            ["git", "-C", str(destination), "checkout", "--quiet", head],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return destination

    def test_rebuild_script_resolves_bare_python3_from_fresh_clone(self):
        _clone = self._fresh_clone()
        _bin_dir = self.root / "fake-bin"
        _bin_dir.mkdir()
        _fake = _bin_dir / "python3"
        _fake.write_text("#!/bin/sh\necho \"FAKE_PYTHON_CALLED $0\" >&2\nexit 42\n", encoding="utf-8")
        os.chmod(_fake, 0o755)
        _env = dict(os.environ)
        _env["PATH"] = str(_bin_dir) + os.pathsep + _env.get("PATH", "")
        _script = str(_clone / "drain-record" / "rebuild_drain.sh")
        for _args in (["bash", _script, str(self.root / "out-default")],
                      ["bash", _script, str(self.root / "out-arg"), "python3"]):
            _res = subprocess.run(
                _args, cwd=str(_clone), env=_env, capture_output=True, text=True, timeout=30
            )
            self.assertEqual(_res.returncode, 2, _res.stdout + _res.stderr)
            _combined = _res.stdout + _res.stderr
            self.assertIn("cannot import torch", _combined)
            self.assertIn(str(_fake), _combined)
            self.assertNotIn(str(_clone / "python3"), _combined)

    def test_committed_queue_matches_fresh_discovery(self):
        clone = self._fresh_clone()
        fresh_state = self.root / "fresh-state"
        config_path = self.root / "fresh-supervisor.json"
        config_path.write_text(
            json.dumps(
                {
                    "format": "seth-development-supervisor-v1",
                    "enabled": True,
                    "repo": str(clone),
                    "state": str(fresh_state),
                    "profile": "desktop",
                    "session_seconds": 60,
                    "daily_seconds": 18000,
                    "cycles": 1,
                }
            ),
            encoding="utf-8",
        )
        os.chmod(config_path, 0o600)
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(clone / "naroth" / "selfdev_queue100.py"),
                "discover",
                "--state",
                str(fresh_state),
                "--config",
                str(config_path),
                "--local-runner",
                "--limit",
                "200",
                "--tests",
                "--test-module",
                "test_selfdev_import97",
            ],
            cwd=str(clone / "naroth"),
            capture_output=True,
            text=True,
            timeout=240,
        )
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        _fresh = json.loads((fresh_state / "work-queue.json").read_text(encoding="utf-8"))["entries"]
        _committed = json.loads(
            (ROOT / "drain-record" / "state" / "work-queue.json").read_text(encoding="utf-8")
        )["entries"]
        _fresh_targets = {item["target"] for item in _fresh}
        _committed_targets = {item["target"] for item in _committed}
        self.assertEqual(len(_fresh), 200)
        self.assertEqual(len(_committed), 200)
        self.assertEqual(len(_fresh_targets), len(_fresh))
        self.assertEqual(len(_committed_targets), len(_committed))
        self.assertEqual(
            _committed_targets,
            _fresh_targets,
            "missing=" + repr(sorted(_fresh_targets - _committed_targets))
            + " extra=" + repr(sorted(_committed_targets - _fresh_targets)),
        )
        _fresh_ids = {item["target"]: item["id"] for item in _fresh}
        _committed_ids = {item["target"]: item["id"] for item in _committed}
        self.assertEqual(_committed_ids, _fresh_ids)

    def test_full_committed_chain_verifies_from_fresh_clone(self):
        clone = self._fresh_clone()
        result = subprocess.run(
            [sys.executable, "-B", str(clone / "drain-record" / "verify_drain.py")],
            cwd=str(clone),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        self.assertIn("VERIFY_DRAIN PASS", result.stdout)
        self.assertIn("COMMITTED_RECORD_OK", result.stdout)
        _payload = json.loads(result.stdout.split("COMMITTED_RECORD_OK ", 1)[1].splitlines()[0])
        self.assertEqual(_payload["historical_chain_length"], 272)
        self.assertEqual(_payload["historical_chain_signatures_checked"], 272)
        self.assertEqual(_payload["correction_full_chain_length"], 274)
        self.assertEqual(_payload["correction_full_chain_signatures_checked"], 274)
        self.assertEqual(_payload["entry_evidence_records_checked"], 200)
        self.assertFalse(list(clone.rglob("*.key")))

    def test_protected_targets_and_manifest_match_module_scoped_logic(self):
        import selfdev_finder101 as _finder

        def _is_protected_path(path):
            _name = Path(path).name
            return _name in _finder.PROTECTED_NAMES or _name.startswith(
                tuple(_finder.PROTECTED_PREFIXES)
            )

        _queue = json.loads(
            (ROOT / "drain-record" / "state" / "work-queue.json").read_text(encoding="utf-8")
        )["entries"]
        _manifest = json.loads(
            (ROOT / "drain-record" / "manifest.json").read_text(encoding="utf-8")
        )
        _queue_by_id = {item["id"]: item for item in _queue}
        _manifest_entries = _manifest["entries"]
        self.assertEqual(set(_queue_by_id), set(_manifest_entries))
        _states = {}
        _protected = []
        for _ident, _item in _queue_by_id.items():
            _target = _item["target"]
            _path = _target.split(":")[2]
            if _is_protected_path(_path):
                _protected.append(_item)
            _states[_item["state"]] = _states.get(_item["state"], 0) + 1
            _manifest_item = _manifest_entries[_ident]
            self.assertEqual(_manifest_item["target"], _target)
            self.assertEqual(_manifest_item["state"], _item["state"])
            self.assertEqual(_manifest_item["reason"], _item.get("reason"))
            _record_path = (
                ROOT / "drain-record" / "evidence"
                / (_manifest_item["evidence_record_id"] + ".json")
            )
            self.assertTrue(_record_path.is_file(), _record_path)
            _record = json.loads(_record_path.read_text(encoding="utf-8"))
            self.assertEqual(_record["record_id"], _manifest_item["evidence_record_id"])
            self.assertEqual(_record["chain_index"], _manifest_item["evidence_chain_index"])
        self.assertEqual(_states, _manifest["counts"]["queue_states"])
        self.assertEqual(_states, {"done": 157, "blocked": 43})
        self.assertTrue(_protected)
        self.assertEqual(len(_protected), 31)
        for _item in _protected:
            self.assertEqual(_item["state"], "blocked", _item["target"])
            self.assertEqual(
                _item["reason"],
                "repair planner refused: source path is outside repair scope",
                _item["target"],
            )
        _protected_targets = {item["target"] for item in _protected}
        self.assertIn(
            "discovery:uncovered_public_function:self_evolve97.py:publish_status",
            _protected_targets,
        )
        self.assertIn(
            "discovery:uncovered_public_function:self_evolve97.py:observe",
            _protected_targets,
        )
        self.assertNotIn(
            "discovery:uncovered_public_function:self_develop96.py:guarded_local_run",
            _protected_targets,
        )
        _blocked_ids = {item["id"] for item in _queue if item["state"] == "blocked"}
        _manifest_blocked_ids = {item["id"] for item in _manifest["blocked_entries"]}
        self.assertEqual(_blocked_ids, _manifest_blocked_ids)


if __name__ == "__main__":
    unittest.main()
