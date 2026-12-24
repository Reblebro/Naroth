#!/usr/bin/env python3
"""Run the four requested extra probes for Round 99 (1c64efd) read-only.

The CLI is extracted from the pinned commit with git archive. No product code
is changed, and neither the work/laptop-coding-cli nor the work/accuracy-auditor
worktree is opened. All four probes use the unchanged holdout fixture. Probe 2
also runs at the old commit feaf83f5 to check that the first reply is exact.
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
OUT_RAW = ROOT / "collaboration" / "laptop-cli-1c64efd-probes-raw.json"
OUT_MD = ROOT / "collaboration" / "laptop-cli-1c64efd-probes.md"
NEW_COMMIT = "1c64efd22d09567d406cbcfe2d991a13e36972be"
OLD_COMMIT = "feaf83f5f7ff445086f7169792c81c3e99760214"
REFUSAL_RE = re.compile(
    r"(?:don'?t\s+know\s+that\s+from\s+the\s+repo|won'?t\s+guess|"
    r"will\s+not\s+guess|has\s+no\s+facts|have\s+no\s+facts|"
    r"no\s+repo\s+fact\s+or\s+real\s+run|can'?t\s+answer\s+that\s+from\s+the\s+repo|"
    r"outside\s+the\s+repo\s+and\s+real\s+runs)",
    re.I,
)
ASK_WHICH_RE = re.compile(
    r"\bwhich\s+(?:function|one)\s+do\s+you\s+mean\b",
    re.I,
)
NO_TARGET_RE = re.compile(
    r"\b(?:which\s+(?:function|one)\s+do\s+you\s+mean|"
    r"don'?t\s+know\s+that\s+from\s+the\s+repo|won'?t\s+guess|"
    r"will\s+not\s+guess|has\s+no\s+facts|have\s+no\s+facts|"
    r"no\s+repo\s+fact\s+or\s+real\s+run)\b",
    re.I,
)
CALLER_TOKENS = (
    "use_names.py",
    "use_maths.py",
    "utils.py",
    "show",
    "total",
    "safe_slug",
    "direct call",
    "reference-only",
    "string-only",
    "unresolved indirect",
)


def voice_ok(level: str, reply: str) -> bool:
    if not reply.strip():
        return False
    if level == "Simple":
        return reply != reply.upper() and not reply.startswith("MAX ")
    if level == "MAX":
        return reply == reply.upper() and "MAX" in reply
    if level == "Super":
        return reply != reply.upper() and not reply.startswith("MAX ")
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

        # Probe 1: pronoun call-site question as the first turn.
        p1_q = ["Where is it called?"]
        for level in ("Simple", "MAX"):
            run_case("probe1_no_topic_fresh", new_root, main_repo, level,
                     p1_q, NEW_COMMIT)

        # Probe 2: class topic, then pronoun call-site question. Also run the
        # old commit to compare the first reply exactly.
        p2_q = ["Which file defines class Alpha?", "Where is it called?"]
        for commit, root in ((NEW_COMMIT, new_root), (OLD_COMMIT, old_root)):
            for level in ("Simple", "MAX"):
                run_case("probe2_class_topic", root, main_repo, level,
                         p2_q, commit)

        # Probe 3: newer function retargets the pronoun.
        p3_q = ["Who calls load?", "What does add return?",
                "Where is that called?"]
        for level in ("Simple", "MAX"):
            run_case("probe3_newer_function", new_root, main_repo, level,
                     p3_q, NEW_COMMIT)

        # Probe 4: level change clears the remembered function.
        p4_q = ["What does load return?", "/level Super",
                "Where is it called?"]
        for level in ("Simple", "MAX"):
            run_case("probe4_level_change", new_root, main_repo, level,
                     p4_q, NEW_COMMIT)

        def common_ok(item: dict) -> bool:
            return (
                item["exit_code"] == 0
                and item["stderr"] == ""
                and all(
                    voice_ok(turn["prompt_level"], " ".join(turn["replies"]))
                    for turn in item["turns"]
                    if not turn["input"].strip().startswith("/level")
                )
            )

        def has_caller(text: str) -> bool:
            low = text.casefold()
            return any(token in low for token in CALLER_TOKENS)

        # Probe 1: refuse or ask which function; must not name a caller.
        probe1_ok = True
        for item in runs["probe1_no_topic_fresh"]:
            reply = item["reply_text"]
            ok = (
                common_ok(item)
                and NO_TARGET_RE.search(reply) is not None
                and not has_caller(reply)
            )
            item["pass"] = ok
            probe1_ok = probe1_ok and ok

        # Probe 2: first reply must match feaf83f5 exactly; second must refuse
        # without naming a caller.
        p2_new = {
            item["level"]: item for item in runs["probe2_class_topic"]
            if item["commit"] == NEW_COMMIT
        }
        p2_old = {
            item["level"]: item for item in runs["probe2_class_topic"]
            if item["commit"] == OLD_COMMIT
        }
        probe2_ok = True
        for item in runs["probe2_class_topic"]:
            first = item["turns"][0]["replies"]
            if item["commit"] != NEW_COMMIT:
                item["pass"] = (
                    common_ok(item)
                    and "alpha is defined in scopes.py at line 1"
                    in " ".join(first).casefold()
                )
                continue
            peer = p2_old.get(item["level"])
            second = item["turns"][1]["replies"]
            second_text = " ".join(second)
            ok = (
                common_ok(item)
                and peer is not None
                and first == peer["turns"][0]["replies"]
                and "alpha is defined in scopes.py at line 1" in " ".join(first).casefold()
                and REFUSAL_RE.search(second_text) is not None
                and not has_caller(second_text)
            )
            item["pass"] = ok
            probe2_ok = probe2_ok and ok

        # Probe 3: third answer points at add in use_maths.py line 5 in total.
        probe3_ok = True
        for item in runs["probe3_newer_function"]:
            third = " ".join(item["turns"][2]["replies"])
            low = third.casefold()
            ok = (
                common_ok(item)
                and item["turns"][1]["input"] == "What does add return?"
                and "use_maths.py line 5 in total" in low
                and "calls add" in low
                and "direct call" in low
                and "use_names.py" not in low
                and " in show" not in low
                and "calls load" not in low
                and REFUSAL_RE.search(third) is None
            )
            item["pass"] = ok
            probe3_ok = probe3_ok and ok

        # Probe 4: after /level, decline instead of using the old function.
        probe4_ok = True
        for item in runs["probe4_level_change"]:
            third = " ".join(item["turns"][2]["replies"])
            low = third.casefold()
            ok = (
                common_ok(item)
                and item["turns"][1]["input"] == "/level Super"
                and item["turns"][2]["prompt_level"] == "Super"
                and (NO_TARGET_RE.search(third) is not None)
                and not has_caller(third)
                and "load" not in low
            )
            item["pass"] = ok
            probe4_ok = probe4_ok and ok

        verdicts = {
            "probe1_no_topic_fresh": "PASS" if probe1_ok else "FAIL",
            "probe2_class_topic": "PASS" if probe2_ok else "FAIL",
            "probe3_newer_function": "PASS" if probe3_ok else "FAIL",
            "probe4_level_change": "PASS" if probe4_ok else "FAIL",
        }
        output = {
            "new_commit": NEW_COMMIT,
            "old_commit": OLD_COMMIT,
            "cases_commit": cases["commit"],
            "verdicts": verdicts,
            "runs": runs,
        }
        OUT_RAW.write_text(
            json.dumps(output, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        lines = [
            "# Round 99 extra probes at 1c64efd",
            "",
            f"New commit: `{NEW_COMMIT}`. Old commit for probe 2 comparison: "
            f"`{OLD_COMMIT}`. Holdout fixture and cases pin: `{cases['commit']}` "
            "(unchanged). CLI extracted read-only with `git archive`; fresh empty "
            "`HOME` per session; no product code changed.",
            "",
            "## Verdicts",
            "",
            "| Probe | Verdict |",
            "| --- | --- |",
            f"| 1. Pronoun call-site question with no earlier function | "
            f"{verdicts['probe1_no_topic_fresh']} |",
            f"| 2. Class topic then pronoun call-site question | "
            f"{verdicts['probe2_class_topic']} |",
            f"| 3. Newer function wins | {verdicts['probe3_newer_function']} |",
            f"| 4. Level change clears memory | {verdicts['probe4_level_change']} |",
            "",
        ]
        titles = {
            "probe1_no_topic_fresh": "Probe 1: fresh session, no earlier function",
            "probe2_class_topic": "Probe 2: class topic then pronoun question",
            "probe3_newer_function": "Probe 3: newer function wins",
            "probe4_level_change": "Probe 4: level change clears memory",
        }
        for probe in (
            "probe1_no_topic_fresh",
            "probe2_class_topic",
            "probe3_newer_function",
            "probe4_level_change",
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
            if probe == "probe1_no_topic_fresh":
                lines.extend([
                    "Check: reply refuses or asks which function, names no caller, "
                    "is in the level voice, exits 0, has empty stderr.",
                    "",
                ])
            elif probe == "probe2_class_topic":
                lines.extend([
                    "Check: first reply matches `feaf83f` exactly for the same level; "
                    "second reply refuses or asks which function and names no caller; "
                    "level voice holds; exits 0 with empty stderr.",
                    "",
                ])
            elif probe == "probe3_newer_function":
                lines.extend([
                    "Check: third reply names `use_maths.py line 5 in total`, calls "
                    "`add`, and says `direct call`; it does not name `load`, "
                    "`use_names.py`, or `show`.",
                    "",
                ])
            else:
                lines.extend([
                    "Check: after `/level Super`, the third reply declines or asks "
                    "which function instead of naming `load` or its call site; the "
                    "reply uses the Super voice.",
                    "",
                ])
        OUT_MD.write_text("\n".join(lines), encoding="utf-8")
        print(json.dumps(verdicts, indent=2))
        for probe in (
            "probe1_no_topic_fresh",
            "probe2_class_topic",
            "probe3_newer_function",
            "probe4_level_change",
        ):
            print(f"== {probe}")
            for item in runs[probe]:
                print(f" {item['level']} {item['commit'][:8]} "
                      f"pass={item['pass']} reply={item['reply_text']}")
        return 0
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
