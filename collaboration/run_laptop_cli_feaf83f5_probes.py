#!/usr/bin/env python3
"""Run the three requested extra probes for Round 98 (feaf83f5) read-only.

The CLI is extracted from the pinned commit with git archive. No product code
is changed, and neither the work/laptop-coding-cli nor the work/accuracy-auditor
worktree is opened. Probe 1 and probe 3 use the unchanged holdout fixture.
Probe 2 uses a small separate probe fixture with a string-only use. The
explicit call-site runs at the end are supporting diagnostics, not scored.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_laptop_cli_holdout as holdout  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "collaboration" / "laptop-cli-holdout-cases.json"
OUT_RAW = ROOT / "collaboration" / "laptop-cli-feaf83f5-probes-raw.json"
OUT_MD = ROOT / "collaboration" / "laptop-cli-feaf83f5-probes.md"
NEW_COMMIT = "feaf83f5f7ff445086f7169792c81c3e99760214"
OLD_COMMIT = "2ceb8aefaccc010dc16660b45298a90bf93007c4"
REFUSAL_RE = re.compile(
    r"(?:don'?t\s+know|won'?t\s+guess|will\s+not\s+guess|has\s+no\s+facts|"
    r"have\s+no\s+facts|can'?t\s+answer|cannot\s+answer)",
    re.I,
)
STRING_ONLY_FIXTURE = {
    "names.py": (
        "def show(text):\n"
        "    return \"Hello, \" + text\n"
    ),
    "use_text.py": (
        "from names import show\n"
        "\n"
        "def build_text():\n"
        "    return \"show('Ada')\"\n"
    ),
}


def voice_ok(level: str, reply: str) -> bool:
    if level == "Simple":
        return reply.startswith("Repo check: ") and reply != reply.upper()
    if level == "MAX":
        return reply.startswith("MAX INSPECTED THE REPO: ") and reply == reply.upper()
    return False


def run_one(cli_root: Path, repo: Path, home: Path, level: str,
            inputs: list[str]) -> dict:
    record = holdout.run_session(cli_root, repo, home, level, inputs, 120)
    replies = [reply for turn in record["turns"] for reply in turn["replies"]]
    return {
        "exit_code": record["exit_code"],
        "stderr": record["stderr"],
        "turns": record["turns"],
        "replies": replies,
        "reply_text": " / ".join(replies),
    }


def main() -> int:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    # Keep the fixture repo path short: a long path clips the plain prompt
    # below the 80-column border and hides the level marker.
    temp = Path(tempfile.mkdtemp(prefix="naroth-cli-probe-"))
    try:
        new_root = holdout.extract_baseline(NEW_COMMIT, temp / "new-source")
        old_root = holdout.extract_baseline(OLD_COMMIT, temp / "old-source")
        main_repo = temp / "repo"
        holdout.make_fixture_repo(main_repo, cases["fixture"])
        text_repo = temp / "repo2"
        holdout.make_fixture_repo(text_repo, STRING_ONLY_FIXTURE)

        runs: dict[str, list[dict]] = {}

        def run_case(probe: str, cli_root: Path, repo: Path, level: str,
                     inputs: list[str], commit: str) -> dict:
            index = len(runs.get(probe, []))
            home = temp / "homes" / f"{index}-{probe}-{commit[:8]}-{level}"
            result = run_one(cli_root, repo, home, level, inputs)
            result.update({
                "probe": probe,
                "commit": commit,
                "level": level,
                "inputs": inputs,
                "repo": repo.name,
            })
            runs.setdefault(probe, []).append(result)
            return result

        # Probe 1: existing function with no callers.
        p1_q = ["Who calls reload_data in names.py?"]
        for level in ("Simple", "MAX"):
            run_case("probe1_zero_callers", new_root, main_repo, level,
                     p1_q, NEW_COMMIT)

        # Probe 2: function used only inside a string.
        p2_q = ["Who calls show?"]
        for level in ("Simple", "MAX"):
            run_case("probe2_string_only", new_root, text_repo, level,
                     p2_q, NEW_COMMIT)

        # Probe 3: normal repo question, run at both old and new commits.
        p3_q = ["Which file defines class Alpha?"]
        for commit, root in ((NEW_COMMIT, new_root), (OLD_COMMIT, old_root)):
            for level in ("Simple", "MAX"):
                run_case("probe3_normal_old_path", root, main_repo, level,
                         p3_q, commit)

        # Supporting diagnostics: explicit call-site questions at new commit.
        for question in (
            "Who calls load in names.py?",
            "Who calls add in maths.py?",
            "Where is slugify called?",
        ):
            for level in ("Simple", "MAX"):
                run_case("diagnostic_explicit_call_sites", new_root, main_repo,
                         level, [question], NEW_COMMIT)

        def common_ok(item: dict) -> bool:
            return (
                item["exit_code"] == 0
                and item["stderr"] == ""
                and voice_ok(item["level"], item["reply_text"])
            )

        # Probe verdicts.
        probe1_ok = True
        for item in runs["probe1_zero_callers"]:
            low = item["reply_text"].lower()
            ok = (
                common_ok(item)
                and "zero callers" in low
                and "reload_data" in low
                and REFUSAL_RE.search(item["reply_text"]) is None
            )
            item["pass"] = ok
            probe1_ok = probe1_ok and ok

        probe2_ok = True
        for item in runs["probe2_string_only"]:
            low = item["reply_text"].lower()
            ok = (
                common_ok(item)
                and "use_text.py line 4" in low
                and "in build_text" in low
                and "string-only use" in low
                and "inside a string" in low
                and "direct call" not in low
                and REFUSAL_RE.search(item["reply_text"]) is None
            )
            item["pass"] = ok
            probe2_ok = probe2_ok and ok

        new_p3 = {
            item["level"]: item for item in runs["probe3_normal_old_path"]
            if item["commit"] == NEW_COMMIT
        }
        old_p3 = {
            item["level"]: item for item in runs["probe3_normal_old_path"]
            if item["commit"] == OLD_COMMIT
        }
        probe3_ok = True
        for item in runs["probe3_normal_old_path"]:
            low = item["reply_text"].lower()
            ok = (
                common_ok(item)
                and "alpha is defined in scopes.py at line 1" in low
                and "call site" not in low
                and "direct call" not in low
                and "caller" not in low
                and REFUSAL_RE.search(item["reply_text"]) is None
            )
            if item["commit"] == NEW_COMMIT:
                peer = old_p3.get(item["level"])
                ok = ok and peer is not None and peer["reply_text"] == item["reply_text"]
            item["pass"] = ok
            probe3_ok = probe3_ok and ok
        assert all(
            new_p3[level]["reply_text"] == old_p3[level]["reply_text"]
            for level in ("Simple", "MAX")
        )

        # Diagnostics are compared to the real fixture call sites.
        diag_expect = {
            "load": ("use_names.py line 5 in show", "calls load (direct call)"),
            "add": ("use_maths.py line 5 in total", "calls add (direct call)"),
            "slugify": ("utils.py line 14 in safe_slug", "calls slugify (direct call)"),
        }
        diag_ok = True
        for item in runs["diagnostic_explicit_call_sites"]:
            low = item["reply_text"].lower()
            target = next((name for name in diag_expect if name in low), None)
            ok = common_ok(item) and target is not None
            if target:
                where, kind = diag_expect[target]
                ok = ok and where in low and kind in low
                ok = ok and REFUSAL_RE.search(item["reply_text"]) is None
            # No invented caller files for these targets.
            allowed = {"use_names.py", "use_maths.py", "utils.py"}
            mentioned = set(re.findall(r"[a-z_][a-z0-9_]*\.py", low))
            ok = ok and mentioned <= allowed
            item["pass"] = ok
            diag_ok = diag_ok and ok

        verdicts = {
            "probe1_zero_callers": "PASS" if probe1_ok else "FAIL",
            "probe2_string_only": "PASS" if probe2_ok else "FAIL",
            "probe3_normal_old_path": "PASS" if probe3_ok else "FAIL",
            "diagnostic_explicit_call_sites": "PASS" if diag_ok else "FAIL",
        }
        output = {
            "new_commit": NEW_COMMIT,
            "old_commit": OLD_COMMIT,
            "cases_commit": cases["commit"],
            "fixture_string_only": STRING_ONLY_FIXTURE,
            "verdicts": verdicts,
            "runs": runs,
        }
        OUT_RAW.write_text(
            json.dumps(output, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        lines = [
            "# Round 98 extra probes at feaf83f5",
            "",
            f"New commit: `{NEW_COMMIT}`. Old commit for probe 3 comparison: "
            f"`{OLD_COMMIT}`. Holdout fixture and cases pin: `{cases['commit']}` "
            "(unchanged). CLI extracted read-only with `git archive`; fresh empty "
            "`HOME` per session; no product code changed.",
            "",
            "Probe 2 uses a separate probe repo with these files (the holdout fixture "
            "has no string-only use):",
            "",
            "```",
            "names.py:",
            "\n".join("  " + line for line in STRING_ONLY_FIXTURE["names.py"].splitlines()),
            "use_text.py:",
            "\n".join("  " + line for line in STRING_ONLY_FIXTURE["use_text.py"].splitlines()),
            "```",
            "",
            "## Verdicts",
            "",
            "| Probe | Verdict |",
            "| --- | --- |",
            f"| 1. Function with no callers | {verdicts['probe1_zero_callers']} |",
            f"| 2. Function used only as a string | {verdicts['probe2_string_only']} |",
            f"| 3. Normal repo question on old path | {verdicts['probe3_normal_old_path']} |",
            "",
        ]
        titles = {
            "probe1_zero_callers": "Probe 1: zero callers",
            "probe2_string_only": "Probe 2: string-only use",
            "probe3_normal_old_path": "Probe 3: normal repo question (old path)",
            "diagnostic_explicit_call_sites": "Supporting diagnostic: explicit call-site questions (not scored)",
        }
        for probe in (
            "probe1_zero_callers",
            "probe2_string_only",
            "probe3_normal_old_path",
            "diagnostic_explicit_call_sites",
        ):
            lines.extend([f"## {titles[probe]}", ""])
            lines.append("| Level | Commit | Input | Exit | Exact reply | Run pass |")
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for item in runs[probe]:
                inputs = " / ".join(item["inputs"]).replace("|", "\\|")
                reply = item["reply_text"].replace("|", "\\|")
                lines.append(
                    f"| {item['level']} | `{item['commit'][:8]}` | {inputs} | "
                    f"{item['exit_code']} | {reply} | "
                    f"{'PASS' if item['pass'] else 'FAIL'} |"
                )
            lines.append("")
            if probe == "probe1_zero_callers":
                lines.extend([
                    "Check: reply says zero callers for `reload_data`, names the function, "
                    "is in the level voice, exits 0 with empty stderr, and is not a refusal.",
                    "",
                ])
            elif probe == "probe2_string_only":
                lines.extend([
                    "Check: reply names `use_text.py line 4` in `build_text`, says "
                    "`string-only use` and `inside a string`, does not say `direct call`, "
                    "is in the level voice, and is not a refusal.",
                    "",
                ])
            elif probe == "probe3_normal_old_path":
                lines.extend([
                    "Check: reply matches the exact reply at `2ceb8aef` for the same level, "
                    "names `Alpha` in `scopes.py` at line 1, has no call-site wording, "
                    "is in the level voice, and is not a refusal.",
                    "",
                ])
            else:
                lines.extend([
                    "These are extra evidence for the P6/P7/P8 check. They are not part of "
                    "the 60-run score and not one of the three required probes. They show "
                    "that explicit call-site questions give the real site, calling function, "
                    "and `direct call` kind at both levels.",
                    "",
                ])
        OUT_MD.write_text("\n".join(lines), encoding="utf-8")
        print(json.dumps(verdicts, indent=2))
        for probe in ("probe1_zero_callers", "probe2_string_only",
                      "probe3_normal_old_path", "diagnostic_explicit_call_sites"):
            print(f"== {probe}")
            for item in runs[probe]:
                print(f" {item['level']} {item['commit'][:8]} "
                      f"pass={item['pass']} reply={item['reply_text']}")
        return 0
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
