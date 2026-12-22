"""Memory and verified-ledger fixture helpers for CLI tests."""
import json
import os

from naroth_cli import selfdev


class CliMemoryFixturesMixin:
    def _write_state(self, home, data, ledger=None):
        folder = home / "Naroth"
        folder.mkdir(parents=True, exist_ok=True)
        if ledger is not None:
            lf = folder / "verified-evidence.json"
            lf.write_text(json.dumps({"version": 1, "receipts": {ledger[0]: {
                "id": ledger[0], "kind": ledger[1], "type": ledger[2],
                "status": "passed_verified"}}}) + "\n", encoding="utf-8")
            os.chmod(lf, 0o600)
        mf = folder / "self-development.json"
        mf.write_text(json.dumps(data) + "\n", encoding="utf-8")
        return mf

    def _write_skill(self, home, name, ref, kind="test-run", successes=2):
        folder = home / "Naroth"
        folder.mkdir(parents=True, exist_ok=True)
        lf = folder / "verified-evidence.json"
        lf.write_text(json.dumps({"version": 1, "receipts": {ref: {
            "id": ref, "kind": kind, "type": name, "successes": successes,
            "status": "passed_verified"}}}) + "\n", encoding="utf-8")
        os.chmod(lf, 0o600)
        mf = folder / "self-development.json"
        mf.write_text(json.dumps({"version": 1, "runs": [], "failures": {},
            "skills": {name: {"successes": successes, "known": True,
                "evidence": "passed_verified", "last_success": "g",
                "evidence_ref": ref}}}) + "\n", encoding="utf-8")

    def _write_verified_run(self, home, kind, type_name, ref):
        return self._write_state(home, {
            "version": 1, "skills": {}, "failures": {},
            "runs": [{"kind": kind, "type": type_name, "goal": "forged run",
                      "status": "passed_verified", "evidence": "passed_verified",
                      "passed": True, "evidence_ref": ref}]},
            ledger=(ref, kind, type_name))

    def _prep_run(self, home, kind, type_name, ref):
        return selfdev._prepare_verified_ledger({"version": 1, "skills": {},
            "failures": {}, "runs": [{"kind": kind, "type": type_name,
            "status": "passed_verified", "evidence": "passed_verified",
            "evidence_ref": ref}]}, home=home)

    def _assert_unbacked_run(self, home, memory_file, kind, type_name, mint_ref):
        state = selfdev.load_memory(home)
        run = state["runs"][0]
        self.assertEqual((run["evidence"], run["status"], run["passed"]),
                         ("passed_unverified",) * 2 + (False,))
        self.assertNotIn("evidence_ref", run)
        self.assertEqual(state["skills"], {})
        first_bytes = memory_file.read_bytes()
        written = json.loads(first_bytes.decode("utf-8"))["runs"][0]
        self.assertEqual((written["evidence"], written["passed"]),
                         ("passed_unverified", False))
        self.assertEqual(selfdev.load_memory(home), state)
        self.assertEqual(memory_file.read_bytes(), first_bytes)
        prepared, changed = self._prep_run(home, kind, type_name, mint_ref)
        self.assertFalse(changed)
        self.assertNotIn(mint_ref, prepared)
